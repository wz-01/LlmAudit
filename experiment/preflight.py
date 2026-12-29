"""R0 只读预检。核对集群身份、Chaos Mesh、遗留故障对象、目标工作负载和遥测可达性。

阻断项会拒绝真实采集。警告项写入报告，由使用者判断是否继续。
"""
import time
from collections import defaultdict

from profiles import system, save
from .cluster import LIVE, Kube, KubeError


def check(level, name, ok, detail):
    return dict(level=level if not ok else "ok", check=name, detail=detail)


def chaos_objects(kube, namespace):
    """返回 (实验对象, 有生效规则的内部对象, 无规则的内部对象数)。"""
    kinds = kube.run("api-resources", "--api-group=chaos-mesh.org", "--namespaced=true", "-o", "name").split()
    internal = set(LIVE["chaos_mesh"]["internal_kinds"])
    experiments, active, idle = [], [], 0
    for kind in kinds:
        short = kind.split(".")[0]
        try:
            items = kube.items(kind, namespace)
        except KubeError:
            continue
        for item in items:
            name = item["metadata"]["name"]
            if short in internal:
                spec = item.get("spec") or {}
                rules = {k: len(v) for k, v in spec.items() if isinstance(v, list) and v}
                if rules:
                    active.append(dict(kind=short, name=name, rules=rules))
                else:
                    idle += 1
            else:
                phase = ((item.get("status") or {}).get("experiment") or {}).get("desiredPhase")
                experiments.append(dict(kind=short, name=name, phase=phase,
                                        created=item["metadata"].get("creationTimestamp")))
    return experiments, active, idle


def preflight(sid, kubeconfig=None, strict_chaos=True):
    config = system(sid)
    ns = config["namespace"]
    kube = Kube(kubeconfig)
    results = []
    uid = kube.json("get", "namespace", "kube-system", "-o", "json")["metadata"]["uid"]
    results.append(check("block", "cluster_identity", uid == LIVE["cluster"]["uid"],
                         f"kube-system UID {uid}"))
    server = kube.json("config", "view", "--minify", "-o", "json")["clusters"][0]["cluster"]["server"]
    results.append(check("warn", "api_server", server == LIVE["cluster"]["server"], server))
    names = {n["metadata"]["name"] for n in kube.items("namespaces")}
    results.append(check("block", "namespace", ns in names, ns))
    if uid != LIVE["cluster"]["uid"] or ns not in names:
        return finish(sid, results, {})

    cm = LIVE["chaos_mesh"]
    crds = {c["metadata"]["name"] for c in kube.items("customresourcedefinitions")}
    missing = sorted(set(cm["required_crds"]) - crds)
    results.append(check("warn", "chaos_crds", not missing, f"缺少 {missing}" if missing else "NetworkChaos、PodChaos 可用"))
    try:
        controller = kube.json("get", "deployment", cm["controller"], "-n", cm["namespace"], "-o", "json")
        daemon = kube.json("get", "daemonset", cm["daemon"], "-n", cm["namespace"], "-o", "json")
        image = controller["spec"]["template"]["spec"]["containers"][0]["image"]
        ok = (controller["status"].get("readyReplicas") == controller["spec"]["replicas"]
              and daemon["status"].get("numberReady") == daemon["status"].get("desiredNumberScheduled"))
        results.append(check("warn", "chaos_mesh_ready", ok,
                             f"{image} daemon {daemon['status'].get('numberReady')}/{daemon['status'].get('desiredNumberScheduled')}"))
    except KubeError as exc:
        results.append(check("warn", "chaos_mesh_ready", False, str(exc)))

    experiments, active, idle = chaos_objects(kube, ns)
    level = "block" if strict_chaos else "warn"
    results.append(check(level, "chaos_experiments", not experiments,
                         f"{len(experiments)} 个遗留实验对象 {[e['kind'] + '/' + e['name'] for e in experiments][:10]}"))
    results.append(check(level, "chaos_active_rules", not active,
                         f"{len(active)} 个 Pod 仍有 tc/ipset/iptables 规则 {active[:5]}"))
    results.append(check("info", "chaos_idle_records", True,
                         f"{idle} 个空 PodNetworkChaos。随 Pod 删除，不注入规则"))
    try:
        blades = kube.items("chaosblades.chaosblade.io")
        results.append(check(level, "chaosblade", not blades, f"{len(blades)} 个 ChaosBlade 对象"))
    except KubeError:
        results.append(check("info", "chaosblade", True, "未安装 ChaosBlade CRD"))

    workloads = kube.items("deployments,statefulsets,daemonsets", ns)
    aliases = config["aliases"]
    unhealthy, unmapped = [], []
    for w in workloads:
        name, status = w["metadata"]["name"], w.get("status") or {}
        if w["kind"] == "DaemonSet":
            want, ready = status.get("desiredNumberScheduled", 0), status.get("numberReady", 0)
        else:
            want, ready = w["spec"].get("replicas", 1), status.get("readyReplicas") or 0
        if ready < want:
            unhealthy.append(f"{name} {ready}/{want}")
        if name not in aliases:
            unmapped.append(name)
    covered = {aliases[w["metadata"]["name"]] for w in workloads if w["metadata"]["name"] in aliases}
    absent = sorted(t for t in config["service_mapping"] if t not in covered)
    results.append(check("warn", "workloads_ready", not unhealthy, f"未就绪 {unhealthy}" if unhealthy else f"{len(workloads)} 个工作负载就绪"))
    results.append(check("warn", "profile_alignment", not absent and not unmapped,
                         f"画像有而集群无 {absent}，集群有而画像无 {unmapped}"))
    restarts = defaultdict(int)
    for pod in kube.items("pods", ns):
        for s in (pod.get("status") or {}).get("containerStatuses") or []:
            if s.get("restartCount", 0) >= 5:
                restarts[pod["metadata"]["name"]] += s["restartCount"]
    results.append(check("warn", "restarts", not restarts, f"高重启 {dict(restarts)}"))

    nodes = []
    try:
        usage = {n["metadata"]["name"]: n["usage"] for n in kube.raw("/apis/metrics.k8s.io/v1beta1/nodes")["items"]}
        from profiles.evidence import quantity
        for node in kube.items("nodes"):
            name = node["metadata"]["name"]
            cap = quantity(node["status"]["allocatable"]["memory"])
            used = quantity(usage.get(name, {}).get("memory"))
            if cap and used:
                nodes.append((name, round(used / cap, 3)))
        high = [n for n in nodes if n[1] >= LIVE["collection"]["node_memory_warn"]]
        results.append(check("warn", "node_memory", not high, f"内存占用 {nodes}"))
    except (KubeError, KeyError) as exc:
        results.append(check("warn", "node_memory", False, f"metrics-server 不可用 {exc}"))

    try:
        series = kube.promql(f"count({LIVE['telemetry']['calls_metric']})")
        results.append(check("warn", "prometheus", bool(series), "spanmetrics 序列可查"))
    except (KubeError, KeyError) as exc:
        results.append(check("warn", "prometheus", False, str(exc)[:200]))
    try:
        services = kube.jaeger("/services")
        results.append(check("warn", "jaeger", bool(services), f"{len(services)} 个服务"))
    except KubeError as exc:
        results.append(check("warn", "jaeger", False, str(exc)[:200]))
    return finish(sid, results, dict(cluster_uid=uid, server=server))


def finish(sid, results, identity):
    blocked = [r for r in results if r["level"] == "block"]
    return dict(system_id=sid, checked_at=time.time(), ok=not blocked, identity=identity,
                blocked=[r["check"] for r in blocked],
                warnings=[r["check"] for r in results if r["level"] == "warn"], results=results)


def run(sid, kubeconfig=None, output=None):
    report = preflight(sid, kubeconfig)
    for r in report["results"]:
        mark = {"ok": "通过", "info": "说明", "warn": "警告", "block": "阻断"}[r["level"]]
        print(f"[{mark}] {r['check']}: {r['detail']}")
    if output:
        save(output, report)
    return report
