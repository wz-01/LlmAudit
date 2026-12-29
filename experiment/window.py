"""实验窗口内的只读测量：Jaeger 链路、错误日志、Pod 清单与就绪。口径对齐 new-sesora
collectors/runtime/jaeger_collector.window_stats、oracle_runner.measure_* 与 recovery_manager。

Prometheus spanmetrics 抓取间隔为 60 秒，无法分辨 45 秒基线窗，窗口统计以 Jaeger 链路为准。
"""
import math
import time

from .cluster import LIVE, KubeError, belongs
from .collect import ERROR_WORDS, error_span, owner_of

TRACE_LIMIT = 1500


def p99(values):
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(int(len(ordered) * 0.99), len(ordered) - 1)], 1)


def kind_of(span):
    return next((t["value"] for t in span.get("tags", []) if t["key"] == "span.kind"), "")


def traces(kube, config, service, start, end):
    """取 [start, end] 内含该服务 Span 的链路，丢弃同名但属于其他系统的进程。"""
    otel = config["service_mapping"][service].get("otel_name") or service
    rows = kube.jaeger("/traces", service=otel, limit=TRACE_LIMIT, start=int(start * 1e6),
                       end=int(end * 1e6), lookback="custom")
    names = {m.get("otel_name") or s: s for s, m in config["service_mapping"].items()}
    kept = []
    for tr in rows:
        procs = {}
        for pid, p in tr.get("processes", {}).items():
            tags = {t["key"]: t["value"] for t in p.get("tags", [])}
            name = p.get("serviceName")
            ok = name in names and belongs(config["system_id"], name, tags.get("k8s.namespace.name"))
            procs[pid] = names[name] if ok else None
        if otel in names and any(v == service for v in procs.values()):
            kept.append((tr, procs))
    return kept, len(rows) >= TRACE_LIMIT


def peers(kube, config):
    """Service ClusterIP、Service 名和 gRPC 服务名到画像服务的映射，用于识别客户端 Span 的对端。"""
    out = {}
    labels = {}
    for item in kube.items("deployments,statefulsets", config["namespace"]):
        subject = config["aliases"].get(item["metadata"]["name"])
        if subject:
            labels[subject] = (item["spec"].get("template") or {}).get("metadata", {}).get("labels") or {}
    for svc in kube.items("services", config["namespace"]):
        selector = (svc.get("spec") or {}).get("selector") or {}
        owners = [s for s, l in labels.items() if selector and selector.items() <= l.items()]
        if len(owners) == 1:
            out[svc["spec"].get("clusterIP")] = owners[0]
            out[svc["metadata"]["name"]] = owners[0]
    for subject in config["service_mapping"]:
        key = subject.replace("-", "").replace("service", "")
        out["grpc:" + key] = subject
    return out


def peer_of(span, table):
    tags = {t["key"]: str(t["value"]) for t in span.get("tags", [])}
    for key in ("net.peer.name", "server.address", "net.sock.peer.addr", "peer.service", "net.peer.ip"):
        value = tags.get(key, "").split(":")[0]
        if value in table:
            return table[value]
    grpc = (tags.get("rpc.service") or span.get("operationName", "").split("/")[0]).split(".")[-1]
    return table.get("grpc:" + grpc.lower().replace("service", "")) if grpc else None


def window(kube, config, observe, fault, start, end, table=None):
    """观测对象服务端与观测对象到故障对象调用边的窗口统计。

    调用边取观测对象的客户端 Span，对端由 ClusterIP、主机名或 gRPC 服务名解析为故障对象；
    部分链路的被调方 Span 未关联到父 Span，不能只依赖父子关系。
    """
    table = table if table is not None else peers(kube, config)
    rows, truncated = traces(kube, config, observe, start, end)
    server, server_err, edge, edge_err, errors_by = [], 0, [], 0, {}
    broken = total = 0
    lo, hi = start * 1e6, end * 1e6
    for tr, procs in rows:
        spans = {s["spanID"]: s for s in tr.get("spans", [])}
        owner = {sid: procs.get(s.get("processID")) for sid, s in spans.items()}
        total += 1
        missing = False
        for sid, s in spans.items():
            if not lo <= s["startTime"] <= hi:
                continue
            svc, err = owner[sid], error_span(s)
            if err and svc:
                errors_by[svc] = errors_by.get(svc, 0) + 1
            parents = [r["spanID"] for r in s.get("references", []) if r.get("refType") == "CHILD_OF"]
            if any(p not in spans for p in parents):
                missing = True
            if svc == observe and (kind_of(s) in ("server", "consumer")
                                   or (kind_of(s) == "internal" and not any(p in spans for p in parents))):
                # 部分服务（如 otel checkout）缺少服务端 Span，入口以无父的内部 Span 代替。
                server.append(s["duration"] / 1000)
                server_err += err
            if (fault != observe and svc == observe and kind_of(s) in ("client", "producer")
                    and peer_of(s, table) == fault):
                edge.append(s["duration"] / 1000)
                edge_err += err
        broken += missing
    seconds = max(end - start, 1e-6)
    all_errors = sum(errors_by.values())
    return dict(span_count=len(server), request_count=len(server), error_count=server_err,
                error_rate=round(server_err / len(server), 5) if server else None,
                p99_latency_ms=p99(server), throughput_rps=round(len(server) / seconds, 4),
                edge_hits=len(edge), edge_p99_ms=p99(edge), edge_errors=edge_err,
                traces=total, truncated=truncated,
                broken_trace_ratio=round(broken / total, 4) if total else None,
                error_spans=all_errors,
                localization_accuracy=round(errors_by.get(fault, 0) / all_errors, 4) if all_errors else None)


def service_rate(kube, config, service, start, end):
    """故障对象自身服务端吞吐，用于下游请求放大比。"""
    rows, _ = traces(kube, config, service, start, end)
    lo, hi = start * 1e6, end * 1e6
    count = 0
    for tr, procs in rows:
        ids = {s["spanID"] for s in tr.get("spans", [])}
        for s in tr.get("spans", []):
            parents = [r["spanID"] for r in s.get("references", []) if r.get("refType") == "CHILD_OF"]
            entry = kind_of(s) in ("server", "consumer") or (kind_of(s) == "internal" and not any(p in ids for p in parents))
            count += procs.get(s.get("processID")) == service and entry and lo <= s["startTime"] <= hi
    return round(count / max(end - start, 1e-6), 4)


def pods(kube, config, service):
    """服务所属 Pod 的名称、就绪和重启次数。"""
    workload = config["service_mapping"].get(service, {}).get("deployment") or service
    out = {}
    for pod in kube.items("pods", config["namespace"]):
        if owner_of(pod) != workload or pod["metadata"].get("deletionTimestamp"):
            continue
        statuses = (pod.get("status") or {}).get("containerStatuses") or []
        out[pod["metadata"]["name"]] = dict(
            ready=bool(statuses) and all(s.get("ready") for s in statuses),
            restarts=sum(s.get("restartCount", 0) for s in statuses))
    return out


def workload_ready(kube, config, service):
    workload = config["service_mapping"].get(service, {}).get("deployment") or service
    for kind in ("deployment", "statefulset"):
        try:
            item = kube.json("get", kind, workload, "-n", config["namespace"], "-o", "json")
        except KubeError:
            continue
        want = item["spec"].get("replicas", 1)
        status = item.get("status") or {}
        return (status.get("readyReplicas") or 0) >= want and (status.get("updatedReplicas", want) or 0) >= want
    return False


def wait_replaced(kube, config, service, before, since, timeout=300):
    """等待出现不在原清单中的新 Pod 且工作负载就绪，返回 (是否恢复, 自故障起的秒数, 新 Pod)。"""
    deadline = since + timeout
    while time.time() < deadline:
        now = pods(kube, config, service)
        new = sorted(set(now) - set(before))
        if new and all(now[p]["ready"] for p in now) and workload_ready(kube, config, service):
            return True, round(time.time() - since, 1), new
        time.sleep(2)
    return False, round(time.time() - since, 1), sorted(set(pods(kube, config, service)) - set(before))


def wait_ready(kube, config, service, timeout=240):
    start = time.time()
    while time.time() - start < timeout:
        if workload_ready(kube, config, service):
            return True, round(time.time() - start, 1)
        time.sleep(3)
    return False, round(time.time() - start, 1)


def error_logs(kube, config, service, seconds):
    """窗口内错误级日志行数。采集失败返回 None，表示未测量而非零。"""
    try:
        names = list(pods(kube, config, service))
        total = 0
        for name in names:
            text = kube.run("logs", name, "-n", config["namespace"], "--all-containers=true",
                            f"--since={max(int(math.ceil(seconds)), 1)}s")
            total += sum(any(w in line.lower() for w in ERROR_WORDS) for line in text.splitlines())
        return total if names else None
    except KubeError:
        return None
