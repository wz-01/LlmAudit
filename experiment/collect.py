"""只读采集真实集群证据。配置来自 Kubernetes API，运行观测来自 Prometheus、Jaeger、metrics-server 和日志。

字段口径对齐 new-sesora collectors/deployment/_extract.py 与 collectors/runtime/*。
环境变量只保留名称和 host:port 形式的地址，不落盘其他取值。
"""
import hashlib
import math
import re
import time
from collections import defaultdict
from datetime import datetime

from profiles import encode
from profiles.evidence import ADDRESS, quantity
from .cluster import LIVE, KubeError, belongs

ERROR_WORDS = ("error", "exception", "failed", "panic")


def stamp(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() if text else None


def owner_of(pod):
    for ref in pod["metadata"].get("ownerReferences") or []:
        if ref["kind"] == "ReplicaSet":
            return ref["name"].rsplit("-", 1)[0]
        if ref["kind"] in ("StatefulSet", "DaemonSet"):
            return ref["name"]
    return None


class Recorder:
    def __init__(self, config, now):
        self.config, self.now = config, now
        self.items, self.unmapped = [], set()

    def add(self, subject, kind, value, source, location, samples=1, scenario="config", start=None, end=None):
        if subject not in self.config["targets"]:
            self.unmapped.add(subject)
            return
        self.items.append(dict(subject=subject, kind=kind, value=value, source=source,
                               scenario_id=scenario, window="snapshot",
                               start=round(start if start is not None else self.now, 3),
                               end=round(end if end is not None else self.now, 3), unit="structured", samples=samples,
                               quality="ok", location=location))


def containers(template):
    spec = template.get("spec") or {}
    tagged = [(c, "app") for c in spec.get("containers") or []]
    tagged += [(c, "sidecar" if c.get("restartPolicy") == "Always" else "init")
               for c in spec.get("initContainers") or []]
    return spec, tagged


def workload(rec, item, subject):
    kind, name = item["kind"], item["metadata"]["name"]
    loc = f"{kind.lower()}/{name}"
    spec, status = item.get("spec") or {}, item.get("status") or {}
    if kind == "DaemonSet":
        replicas, ready = status.get("desiredNumberScheduled"), status.get("numberReady")
        strategy = spec.get("updateStrategy") or {}
    else:
        replicas, ready = spec.get("replicas", 1), status.get("readyReplicas") or 0
        strategy = spec.get("strategy") or spec.get("updateStrategy") or {}
    rec.add(subject, "replica_count", dict(replicas=replicas, ready_replicas=ready, workload_kind=kind,
                                           workload=name), "k8s_api", loc)
    rec.add(subject, "update_strategy", dict(type=strategy.get("type", "RollingUpdate"),
                                             rolling_update=strategy.get("rollingUpdate") or {}),
            "k8s_api", loc)
    template = spec.get("template") or {}
    pod, tagged = containers(template)
    rec.add(subject, "termination_configuration",
            dict(grace_period_s=pod.get("terminationGracePeriodSeconds", 30)), "k8s_api", loc)
    rec.add(subject, "workload_labels", dict(workload=name, selector=(spec.get("selector") or {}).get("matchLabels") or {},
                                             pod_labels=(template.get("metadata") or {}).get("labels") or {}),
            "k8s_api", loc)
    for c, role in tagged:
        base = dict(container=c["name"], role=role)
        security = (pod.get("securityContext") or {}) | (c.get("securityContext") or {})
        rec.add(subject, "security_context", base | security, "k8s_api", loc)
        image = c.get("image", "")
        rec.add(subject, "container_image", base | dict(image=image, latest=image.endswith(":latest") or ":" not in image.split("/")[-1]),
                "k8s_api", loc)
        res = c.get("resources") or {}
        rec.add(subject, "resource_configuration",
                base | dict(requests=res.get("requests") or {}, limits=res.get("limits") or {}), "k8s_api", loc)
        rec.add(subject, "probe_configuration",
                base | {p: bool(c.get(p + "Probe")) for p in ("readiness", "liveness", "startup")}, "k8s_api", loc)
        rec.add(subject, "lifecycle_configuration",
                base | dict(pre_stop=bool((c.get("lifecycle") or {}).get("preStop"))), "k8s_api", loc)
        env = c.get("env") or []
        rec.add(subject, "env_configuration", base | dict(
            names=sorted(e["name"] for e in env),
            addresses={e["name"]: e["value"] for e in env if ADDRESS.match(str(e.get("value", "")))},
            env_from=len(c.get("envFrom") or []),
            otel=any(e["name"].startswith("OTEL_") or "javaagent" in str(e.get("value", "")) for e in env)),
                "k8s_api", loc)
    volumes = pod.get("volumes") or []
    rec.add(subject, "volume_configuration", dict(
        volumes=[dict(name=v["name"], type=next((k for k in v if k != "name"), None)) for v in volumes],
        host_path=any("hostPath" in v for v in volumes), empty_dir=any("emptyDir" in v for v in volumes)),
            "k8s_api", loc)


def collect_config(kube, config):
    """返回 (证据, 采集说明, Pod 到服务的映射, 版本摘要)。"""
    ns, aliases = config["namespace"], config["aliases"]
    now = time.time()
    rec = Recorder(config, now)
    items = kube.items("deployments,statefulsets,daemonsets,services,pods,horizontalpodautoscalers,resourcequotas", ns)
    zones = {n["metadata"]["name"]: (n["metadata"].get("labels") or {}).get("topology.kubernetes.io/zone")
             for n in kube.items("nodes")}
    by_kind = defaultdict(list)
    for item in items:
        by_kind[item["kind"]].append(item)
    images, labels = [], {}
    for item in by_kind["Deployment"] + by_kind["StatefulSet"] + by_kind["DaemonSet"]:
        name = item["metadata"]["name"]
        subject = aliases.get(name)
        if not subject:
            rec.unmapped.add(name)
            continue
        workload(rec, item, subject)
        labels[subject] = (item["spec"].get("template") or {}).get("metadata", {}).get("labels") or {}
        _, tagged = containers(item["spec"].get("template") or {})
        images += [(name, c["name"], c.get("image", "")) for c, _ in tagged]
    for svc in by_kind["Service"]:
        selector = (svc.get("spec") or {}).get("selector") or {}
        owners = [s for s, l in labels.items() if selector and selector.items() <= l.items()]
        for subject in owners:
            rec.add(subject, "service_routing", dict(
                service=svc["metadata"]["name"], type=svc["spec"].get("type", "ClusterIP"),
                ports=[dict(port=p.get("port"), target_port=p.get("targetPort"), node_port=p.get("nodePort"))
                       for p in svc["spec"].get("ports") or []]), "k8s_api", f"service/{svc['metadata']['name']}")
    for hpa in by_kind["HorizontalPodAutoscaler"]:
        spec = hpa["spec"]
        subject = aliases.get(spec["scaleTargetRef"]["name"])
        if subject:
            rec.add(subject, "hpa_configuration", dict(min_replicas=spec.get("minReplicas"),
                    max_replicas=spec.get("maxReplicas"), hpa=hpa["metadata"]["name"]),
                    "k8s_api", f"hpa/{hpa['metadata']['name']}")
    rec.add("namespace/" + ns, "namespace_quotas",
            dict(quotas=[q["metadata"]["name"] for q in by_kind["ResourceQuota"]]), "k8s_api", f"namespace/{ns}")
    pods = {}
    for pod in by_kind["Pod"]:
        owner = owner_of(pod)
        subject = aliases.get(owner)
        name = pod["metadata"]["name"]
        status = pod.get("status") or {}
        statuses = status.get("containerStatuses") or []
        restarts = sum(s.get("restartCount", 0) for s in statuses)
        ready_at = next((stamp(c.get("lastTransitionTime")) for c in status.get("conditions") or []
                         if c["type"] == "Ready" and c["status"] == "True"), None)
        created = stamp(pod["metadata"].get("creationTimestamp"))
        node = pod["spec"].get("nodeName")
        if not subject:
            rec.unmapped.add(owner or name)
            continue
        pods[name] = subject
        rec.add(subject, "pod_status", dict(
            pod=name, phase=status.get("phase"), ready=bool(statuses) and all(s.get("ready") for s in statuses),
            restarts=restarts, node=node, zone=zones.get(node),
            startup_s=round(ready_at - created, 1) if ready_at and created and not restarts else None,
            image_ids=sorted(s.get("imageID", "") for s in statuses)), "k8s_api", f"pod/{name}")
    version = "live-" + hashlib.sha256(encode(sorted(images)).encode()).hexdigest()[:12]
    meta = dict(collected_at=now, workloads=len(labels), pods=len(pods),
                unmapped=sorted(rec.unmapped), images=len(images))
    return rec.items, meta, pods, version


def prometheus(kube, config, rec, window):
    tele = LIVE["telemetry"]
    calls, duration = tele["calls_metric"], tele["duration_metric"]
    names = {m.get("otel_name"): s for s, m in config["service_mapping"].items() if m.get("otel_name")}
    by = "service_name, k8s_namespace_name"
    inbound = 'span_kind=~"SPAN_KIND_SERVER|SPAN_KIND_CONSUMER"'
    queries = dict(
        total=f"sum by ({by}, span_kind) (increase({calls}[{window}s]))",
        errors=f'sum by ({by}, span_kind) (increase({calls}{{status_code="STATUS_CODE_ERROR"}}[{window}s]))',
        p99=f"histogram_quantile(0.99, sum by ({by}, le) (rate({duration}{{{inbound}}}[{window}s])))")
    stats = defaultdict(lambda: dict(total=0.0, inbound=0.0, errors=0.0, inbound_errors=0.0, kinds={}, p99=None))
    for name, query in queries.items():
        for row in kube.promql(query, time=rec.now):
            labels = row["metric"]
            service = names.get(labels.get("service_name"))
            if not service or not belongs(config["system_id"], labels["service_name"], labels.get("k8s_namespace_name")):
                continue
            value = float(row["value"][1])
            if not math.isfinite(value):
                continue
            s = stats[service]
            kind = labels.get("span_kind", "")
            entering = kind in ("SPAN_KIND_SERVER", "SPAN_KIND_CONSUMER")
            if name == "total":
                s["total"] += value
                s["inbound"] += value if entering else 0
                s["kinds"][kind] = round(s["kinds"].get(kind, 0) + value, 1)
            elif name == "errors":
                s["errors"] += value
                s["inbound_errors"] += value if entering else 0
            else:
                s["p99"] = round(value, 1)
    location = f"prometheus:{calls}[{window}s]"
    for service in config["service_mapping"]:
        s = stats.get(service)
        total = s["total"] if s else 0.0
        rec.add(service, "metrics_endpoint", dict(series_present=total > 0, span_count=round(total, 1)),
                "prometheus", location, samples=int(total), scenario="observation", start=rec.now - window)
        if total <= 0:
            continue
        count = s["inbound"] or s["total"]
        errors = s["inbound_errors"] if s["inbound"] else s["errors"]
        rec.add(service, "metric_window", dict(
            request_count=round(count, 1), error_count=round(errors, 1),
            error_rate=round(errors / count, 5) if count else 0.0, p99_latency_ms=s["p99"],
            throughput_rps=round(count / window, 4), span_kinds=s["kinds"], window_s=window,
            basis="server_consumer" if s["inbound"] else "all_spans"),
                "prometheus", location, samples=int(count), scenario="observation", start=rec.now - window)


def error_span(span):
    for tag in span.get("tags", []):
        key, value = tag.get("key"), tag.get("value")
        if key == "error" and value in (True, "true"):
            return True
        if key == "otel.status_code" and value == "ERROR":
            return True
        if key == "rpc.grpc.status_code" and str(value) not in ("0", "None"):
            return True
        if key == "http.status_code" and str(value).isdigit() and int(value) >= 500:
            return True
    return False


def jaeger(kube, config, rec, window):
    """依赖边取 Jaeger 依赖接口与入口服务抽样链路的并集，两端都需属于本系统。"""
    names = {m.get("otel_name"): s for s, m in config["service_mapping"].items() if m.get("otel_name")}
    sid = config["system_id"]
    edges = defaultdict(int)
    end = rec.now
    for dep in kube.jaeger("/dependencies", endTs=int(end * 1000), lookback=int(window * 1000)):
        a, b = names.get(dep.get("parent")), names.get(dep.get("child"))
        if a and b and a != b:
            edges[a, b] += dep.get("callCount", 0)
    entry = config["service_mapping"][config["flow"][0]].get("otel_name") or config["flow"][0]
    traces = kube.jaeger("/traces", service=entry, limit=LIVE["collection"]["trace_limit"],
                         start=int((end - window) * 1e6), end=int(end * 1e6), lookback="custom")
    kept = spans = errors = broken = 0
    seen = set()
    sampled = defaultdict(int)
    for trace in traces:
        process = {pid: (p.get("serviceName"), {t["key"]: t["value"] for t in p.get("tags", [])})
                   for pid, p in trace.get("processes", {}).items()}
        if not any(n == entry and belongs(sid, n, tags.get("k8s.namespace.name")) for n, tags in process.values()):
            continue
        kept += 1
        owner, ids = {}, set()
        for span in trace.get("spans", []):
            owner[span["spanID"]] = process.get(span.get("processID"), (None, {}))[0]
            ids.add(span["spanID"])
        missing = False
        for span in trace.get("spans", []):
            spans += 1
            errors += error_span(span)
            seen.add(owner[span["spanID"]])
            for ref in span.get("references", []):
                if ref.get("refType") != "CHILD_OF":
                    continue
                if ref.get("spanID") not in ids:
                    missing = True
                    continue
                a, b = names.get(owner.get(ref["spanID"])), names.get(owner[span["spanID"]])
                if a and b and a != b:
                    sampled[a, b] += 1
        broken += missing
    for key, count in sampled.items():
        edges[key] = max(edges[key], count)
    for (a, b), count in sorted(edges.items()):
        rec.add(a, "service_dependency", dict(downstream=b, call_count=count, window_s=window),
                "jaeger", f"jaeger:dependencies+traces({entry})", samples=count,
                scenario="observation", start=end - window)
    rec.add("namespace/" + config["namespace"], "trace_coverage", dict(
        traces=kept, spans=spans, error_spans=errors, broken_trace_ratio=round(broken / kept, 4) if kept else None,
        entry=entry, services=sorted(names[s] for s in seen if s in names), window_s=window,
        note="抽样结果，缺少调用不能证明不存在依赖"), "jaeger", f"jaeger:traces?service={entry}",
            samples=kept, scenario="observation", start=end - window)


def usage(kube, config, rec, pods):
    """metrics-server 多轮采样容器用量，取均值和峰值。集群未部署 cAdvisor 指标。"""
    settings = LIVE["collection"]
    samples = defaultdict(lambda: dict(cpu=[], memory=[]))
    start = time.time()
    for i in range(settings["usage_rounds"]):
        data = kube.raw(f"/apis/metrics.k8s.io/v1beta1/namespaces/{config['namespace']}/pods")
        for pod in data.get("items", []):
            subject = pods.get(pod["metadata"]["name"])
            if not subject:
                continue
            for c in pod.get("containers", []):
                slot = samples[subject, c["name"]]
                for metric in ("cpu", "memory"):
                    if c.get("usage", {}).get(metric):
                        slot[metric].append(quantity(c["usage"][metric]))
        if i < settings["usage_rounds"] - 1:
            time.sleep(settings["usage_interval_s"])
    end = time.time()
    for (subject, container), values in sorted(samples.items()):
        value = dict(container=container)
        for metric, points in values.items():
            if points:
                value[metric] = dict(mean=sum(points) / len(points), peak=max(points))
        rec.add(subject, "container_usage", value, "metrics_server",
                f"metrics.k8s.io/namespaces/{config['namespace']}/pods", samples=len(values["cpu"]),
                scenario="observation", start=start, end=end)


def error_logs(kube, config, rec, pods, window):
    """业务流服务在观测窗内的错误级日志行数，与 new-sesora measure_error_logs 同口径。"""
    services = dict.fromkeys(config["flow"] + config.get("write_flow", []))
    for service in services:
        names = [p for p, s in pods.items() if s == service]
        lines = errors = 0
        for name in names:
            text = kube.run("logs", name, "-n", config["namespace"], "--all-containers=true",
                            f"--since={window}s")
            rows = text.splitlines()
            lines += len(rows)
            errors += sum(any(w in r.lower() for w in ERROR_WORDS) for r in rows)
        if names:
            rec.add(service, "error_log_window", dict(pods=len(names), lines=lines, error_lines=errors,
                                                      window_s=window), "kubectl_logs",
                    f"logs/{service}", samples=lines, scenario="observation", start=rec.now - window)


def collect_runtime(kube, config, pods, window=None):
    window = window or LIVE["collection"]["window_s"]
    rec = Recorder(config, time.time())
    errors = {}
    for name, step in (("prometheus", lambda: prometheus(kube, config, rec, window)),
                       ("jaeger", lambda: jaeger(kube, config, rec, window)),
                       ("logs", lambda: error_logs(kube, config, rec, pods, window)),
                       ("usage", lambda: usage(kube, config, rec, pods))):
        try:
            step()
        except (KubeError, KeyError, ValueError, TypeError) as exc:
            # 单项失败只形成覆盖缺口，不伪造缺失为零。
            errors[name] = str(exc)[:300]
    return rec.items, dict(window_s=window, observed_at=rec.now, errors=errors, unmapped=sorted(rec.unmapped))
