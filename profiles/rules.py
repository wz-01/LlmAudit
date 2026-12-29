"""真实证据上的确定性契约检查，语义对齐 new-sesora analyzers/compliance_checker.py 与 architecture.py。

源码证据、期望清单、审计日志和 Docker 快照不在本轮采集范围，依赖它们的判定保留未确认或未知，不推断合规。
没有执行故障时，运行时契约只给出静态风险，不能由稳态观测定罪。
"""
from collections import Counter, defaultdict
from .evidence import quantity

V, C, R, I, NA = "VIOLATED", "COMPLIANT", "RISK_UNCONFIRMED", "INCONCLUSIVE", "NOT_APPLICABLE"
DYNAMIC = "动态契约，本轮未执行故障"
OTEL_ENV = ("OTEL_", "COLLECTOR_SERVICE_ADDR", "ENABLE_TRACING", "JAEGER_")


def result(evidence=(), issues=(), signal=False, complete=True, ok="未发现问题"):
    if issues:
        return (R if signal else V), " | ".join(issues), list(evidence)
    if evidence and complete:
        return C, ok, list(evidence)
    return I, "证据不足", list(evidence)


def app(items):
    return [e for e in items if e["value"].get("role", "app") not in ("init", "sidecar")]


def resource_limits(g, unit, cfg):
    evs = g.of(unit["target"], "resource_configuration")
    if not evs:
        return I, "缺少工作负载配置", []
    missing = [e["value"]["container"] for e in evs if e["value"].get("role") != "init"
               and (not e["value"]["limits"] or not e["value"]["requests"])]
    if missing:
        return V, f"容器缺少 requests 或 limits {missing}", evs
    return C, "全部容器声明 requests 与 limits", evs


def probes_replicas(g, unit, cfg):
    evs = g.of(unit["target"], "probe_configuration")
    if not evs:
        return I, "缺少探针配置", []
    missing = [e["value"]["container"] for e in app(evs) if not e["value"]["readiness"] or not e["value"]["liveness"]]
    if missing:
        return R, f"缺少 readiness/liveness {missing}，需 Pod 终止实验确认恢复时间", evs
    return C, "readiness 与 liveness 已配置", evs


def scaling_config(g, unit, cfg):
    rep, hpa = g.first(unit["target"], "replica_count"), g.first(unit["target"], "hpa_configuration")
    evs = [e for e in (rep, hpa) if e]
    if not rep:
        return I, "缺少副本配置", evs
    if rep["value"]["workload_kind"] == "DaemonSet":
        return C, "DaemonSet 按节点调度", evs
    if hpa:
        return C, "已配置 HPA", evs
    if (rep["value"]["replicas"] or 1) > 1:
        return C, f"静态副本 {rep['value']['replicas']}", evs
    return V, "单副本且无 HPA", evs


def no_local_state(g, unit, cfg):
    evs = g.of(unit["target"], "volume_configuration")
    if not evs:
        return I, "缺少卷配置", []
    bad = [e for e in evs if e["value"]["host_path"]]
    return (V, "使用 hostPath 卷", bad) if bad else (C, "无 hostPath 卷", evs)


def rolling_safe(g, unit, cfg):
    probes = g.of(unit["target"], "probe_configuration")
    strategy = g.first(unit["target"], "update_strategy")
    evs = probes + ([strategy] if strategy else [])
    if not probes:
        return I, "缺少探针配置", evs
    if not any(e["value"]["readiness"] for e in probes):
        kind = strategy["value"]["type"] if strategy else "未知"
        return V, f"{kind} 更新无 readiness 门禁", evs
    return C, "滚动更新有 readiness 门禁，未验证发布过程", evs


def graceful_term(g, unit, cfg):
    life = g.of(unit["target"], "lifecycle_configuration")
    term = g.first(unit["target"], "termination_configuration")
    evs = life + ([term] if term else [])
    if not life:
        return I, "缺少生命周期配置", evs
    if any(e["value"]["pre_stop"] for e in life):
        return C, "已配置 preStop", evs
    grace = term["value"]["grace_period_s"] if term else "未知"
    return R, f"无 preStop，宽限期 {grace} 秒，缺少源码信号处理证据", evs


def config_externalized(g, unit, cfg):
    evs = g.of(unit["target"], "env_configuration")
    if any(e["value"]["names"] or e["value"]["env_from"] for e in evs):
        return C, "部署通过 env/envFrom 注入配置", evs
    return R, "未见外部化配置，缺少源码证据", evs


def desired_observed(g, unit, cfg):
    return I, "缺少期望清单，无法比对漂移", []


def trace_instrumentation(g, unit, cfg):
    series = [e for e in g.of(unit["target"], "metrics_endpoint") if e["value"].get("series_present")]
    if series:
        return C, "运行时观测到该服务的 Span", series
    env = [e for e in g.of(unit["target"], "env_configuration") if e["value"].get("otel")]
    if env:
        return R, "配置了插桩但近期无 Span", env
    return R, "无插桩证据，可能存在自动插桩", []


def error_logging(g, unit, cfg):
    return R, "缺少源码错误日志证据，需依赖故障确认", []


def metrics_coverage(g, unit, cfg):
    evs = g.of(unit["target"], "metrics_endpoint")
    if not evs:
        return R, "运行时指标不可得，属于覆盖缺口", []
    if all(e["value"]["series_present"] for e in evs):
        return C, "RED 序列在位", evs
    env = [e for e in g.of(unit["target"], "env_configuration") if e["value"].get("otel")]
    if env:
        return R, "配置了插桩但观测期无 RED 序列", evs + env
    return V, "无 RED 序列且无插桩配置", evs + g.of(unit["target"], "env_configuration")


def timeout_calls(g, unit, cfg):
    deps = g.downstream(unit["target"])
    evs = [e for a, b, _, e in g.edges() if a == unit["target"]]
    if not deps:
        return NA, "无下游依赖", []
    return R, f"下游 {deps}，单次调用超时覆盖未验证", evs


def exception_handling(g, unit, cfg):
    return R, "缺少源码异常处理证据", []


def retry_bounded(g, unit, cfg):
    return I, "缺少源码重试证据", []


def idempotency(g, unit, cfg):
    return R, "写操作缺少幂等证据", []


def components(nodes, edges):
    """有向图强连通分量，返回包含多个节点的分量。"""
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
    index, low, stack, on, out = {}, {}, [], set(), []

    def visit(v):
        index[v] = low[v] = len(index)
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = set()
            while True:
                w = stack.pop()
                on.discard(w)
                group.add(w)
                if w == v:
                    break
            if len(group) > 1:
                out.append(group)

    for v in sorted(nodes):
        if v not in index:
            visit(v)
    return out


def no_cycles(g, unit, cfg):
    edges = g.edges()
    nodes = {a for a, *_ in edges} | {b for _, b, *_ in edges}
    target = unit["target"]
    for group in components(nodes, {(a, b) for a, b, *_ in edges}):
        if target in group:
            return V, f"依赖环 {sorted(group)}", [e for a, b, _, e in edges if a in group and b in group]
    if target not in nodes or not g.traced():
        return I, "依赖图未覆盖该服务", []
    return C, "未处于依赖环", [e for a, b, _, e in edges if target in (a, b)]


def runtime_cycles(g, unit, cfg):
    edges = g.edges(runtime_only=True)
    nodes = {a for a, *_ in edges} | {b for _, b, *_ in edges}
    target = unit["target"]
    if target not in nodes:
        return I, "运行图未覆盖该服务", []
    for group in components(nodes, {(a, b) for a, b, *_ in edges}):
        if target in group:
            return V, f"运行时依赖环 {sorted(group)}", [e for a, b, _, e in edges if a in group and b in group]
    return result([e for a, b, _, e in edges if target in (a, b)], complete=False)


def workload_standards(g, unit, cfg):
    target = unit["target"]
    if target.startswith("namespace/"):
        evs = g.of(target, "namespace_quotas")
        issues = ["命名空间无 ResourceQuota"] if evs and not evs[0]["value"]["quotas"] else []
        return result(evs, issues)
    probes, resources = g.of(target, "probe_configuration"), g.of(target, "resource_configuration")
    security, volumes = g.of(target, "security_context"), g.of(target, "volume_configuration")
    issues = []
    for e in probes:
        v = e["value"]
        issues += [f"{v['container']} 缺少 {p} 探针" for p in ("readiness", "liveness") if not v.get(p)]
    for e in resources:
        v = e["value"]
        for field in ("requests", "limits"):
            missing = {"cpu", "memory"} - set(v.get(field) or {})
            if missing:
                issues.append(f"{v['container']} 缺少 {field}: {', '.join(sorted(missing))}")
    for e in security:
        v = e["value"]
        caps = v.get("capabilities") or {}
        add, drop = caps.get("add") or [], caps.get("drop") or []
        for cond, msg in ((v.get("runAsUser") == 0 or v.get("runAsNonRoot") is False, "允许 root 运行"),
                          (v.get("privileged") is True, "特权运行"),
                          (v.get("allowPrivilegeEscalation") is True, "允许提权"),
                          (v.get("readOnlyRootFilesystem") is False, "根文件系统可写"),
                          ("ALL" in add, "添加全部 capabilities"),
                          (bool(add) and "ALL" not in drop, "添加 capabilities 但未丢弃 ALL")):
            if cond:
                issues.append(f"{v['container']} {msg}")
    issues += ["使用 hostPath 卷" for e in volumes if e["value"]["host_path"]]
    return result(probes + resources + security + volumes, issues,
                  complete=all((probes, resources, security, volumes)))


def critical(cfg, service):
    return service in cfg["critical_services"]


def single_point(g, unit, cfg):
    target = unit["target"]
    params = unit["params"]
    edges = g.edges(runtime_only=True)
    calls = defaultdict(int)
    for a, b, n, _ in edges:
        if a != b:
            calls[a, b] += n
    nodes = {a for a, _ in calls} | {b for _, b in calls}
    is_critical = critical(cfg, target)
    base = [e for *_, e in edges]
    if target not in nodes:
        declared = [e for a, b, e in g.hints if target in (a, b)] if is_critical else []
        if not is_critical or not (edges or declared):
            return I, "非关键或依赖图未覆盖", []
        if not declared:
            return R, "P0 服务不在观测依赖图中", base
        base = declared
    else:
        children = defaultdict(set)
        incoming = Counter()
        for (a, b), n in calls.items():
            children[a].add(b)
            incoming[b] += n
        roots = [n for n in nodes if not any(b == n for _, b in calls)]
        if roots:
            def reach(skip=None):
                seen, todo = set(), [r for r in roots if r != skip]
                while todo:
                    v = todo.pop()
                    if v in seen:
                        continue
                    seen.add(v)
                    todo += [w for w in children[v] if w != skip]
                return seen
            dominated = (reach() - reach(target)) | {target}
            total = sum(incoming.values())
            if total and sum(incoming[n] for n in dominated) / total > params["criticality_share"]:
                is_critical = True
        if not is_critical:
            return result([e for a, b, _, e in edges if target in (a, b)], complete=bool(roots),
                          ok="非关键服务")
    replicas, resources = g.of(target, "replica_count"), g.of(target, "resource_configuration")
    issues = []
    for e in replicas:
        for field in ("replicas", "ready_replicas"):
            count = e["value"].get(field)
            if count is not None and count < params["min_replicas"]:
                issues.append(f"关键依赖 {field}={count}")
    issues += [f"{e['value']['container']} 缺少 CPU 或内存 requests" for e in resources
               if not {"cpu", "memory"} <= set(e["value"].get("requests") or {})]
    return result(base + replicas + resources, issues,
                  complete=bool(replicas and resources and replicas[0]["value"].get("ready_replicas") is not None))


def resource_utilization(g, unit, cfg):
    target = unit["target"]
    params = unit["params"]
    resources = g.of(target, "resource_configuration")
    usage = {e["value"]["container"]: e for e in g.of(target, "container_usage")}
    issues, evidence, covered = [], list(resources), 0
    for e in resources:
        v = e["value"]
        sample = usage.get(v["container"])
        for metric in ("cpu", "memory"):
            request, limit = (v.get("requests") or {}).get(metric), (v.get("limits") or {}).get(metric)
            if not request:
                issues.append(f"{v['container']} 无 {metric} request")
            if not sample or not sample["value"].get(metric):
                continue
            covered += 1
            evidence.append(sample)
            peak = sample["value"][metric]["peak"]
            if request and peak < quantity(request) * params["waste_ratio"]:
                issues.append(f"{v['container']} {metric} 峰值低于 request 的 {params['waste_ratio']:.0%}")
            if limit and peak >= quantity(limit) * params["limit_ratio"]:
                issues.append(f"{v['container']} {metric} 峰值达到 limit 的 {params['limit_ratio']:.0%}")
    return result(list({e["evidence_id"]: e for e in evidence}.values()), issues,
                  complete=bool(resources) and covered == 2 * len(resources))


def physical_isolation(g, unit, cfg):
    target = unit["target"]
    minimum = unit["params"]["min_replicas"]

    def running(service):
        return [e for e in g.of(service, "pod_status") if e["value"]["phase"] == "Running" and e["value"]["node"]]
    pods = running(target)
    evidence, issues = list(pods), []
    if len(pods) >= minimum:
        for domain in ("node", "zone"):
            counts = Counter(e["value"].get(domain) for e in pods if e["value"].get(domain))
            for name, count in sorted(counts.items()):
                if count >= minimum and (domain == "node" or count == len(pods)):
                    issues.append(f"{count} 个副本同在 {domain} {name}")
    if critical(cfg, target):
        nodes = {e["value"]["node"] for e in pods}
        for other in cfg["critical_services"]:
            if other == target:
                continue
            shared = [e for e in running(other) if e["value"]["node"] in nodes]
            if shared:
                evidence += shared
                issues.append(f"与 P0 服务 {other} 共用节点")
    return result(evidence, issues, complete=len(pods) >= minimum and all(e["value"].get("zone") for e in pods))


def service_maintainability(g, unit, cfg):
    limit = unit["params"]["startup_s"]
    pods = [e for e in g.of(unit["target"], "pod_status") if e["value"].get("startup_s") is not None]
    issues = [f"{e['value']['pod']} 就绪耗时 {e['value']['startup_s']} 秒" for e in pods if e["value"]["startup_s"] > limit]
    return result(pods, issues, signal=True, complete=False)


def unavailable(reason):
    return lambda g, unit, cfg: (I, reason, [])


CHECKS = {
    "resource_limits_required": resource_limits, "probes_and_replicas": probes_replicas,
    "scaling_config_present": scaling_config, "no_local_state": no_local_state,
    "rolling_update_safe": rolling_safe, "graceful_termination": graceful_term,
    "config_externalized": config_externalized, "desired_observed_consistency": desired_observed,
    "trace_instrumentation_present": trace_instrumentation, "error_logging_present": error_logging,
    "metrics_coverage": metrics_coverage, "timeout_on_client_calls": timeout_calls,
    "exception_handling_on_calls": exception_handling, "retry_bounded": retry_bounded,
    "idempotency_evidence_present": idempotency, "no_dependency_cycles": no_cycles,
    "workload_standards": workload_standards, "runtime_dependency_cycles": runtime_cycles,
    "single_point": single_point, "resource_utilization": resource_utilization,
    "physical_isolation": physical_isolation, "service_maintainability": service_maintainability,
    "dependency_priority": unavailable("缺少服务优先级时间序列相关性证据"),
    "persistent_config_drift": unavailable("缺少审计日志"),
    "docker_standards": unavailable("缺少容器运行时快照"),
}


def tags(g, cfg, service):
    """契约适用性标签。返回 (已知标签, 无法判定的标签)。"""
    props = g.props(service)
    known, unknown = {"deployed_service"}, set()
    if props["critical"]:
        known.add("critical_service")
    if not props["stateful"] and not props["infra"]:
        known.add("stateless_expected")
    if g.downstream(service):
        known.add("downstream_dependency")
    elif not (g.traced() and g.of(service, "metric_window")):
        # 本服务无流量或未取到链路时，缺边不能证明没有下游。
        unknown.add("downstream_dependency")
    if service in (cfg.get("write_operations") or {}):
        known.add("write_operations")
    unknown.add("retry_policy_present")
    return known, unknown


def evaluate(unit, g, cfg, contract):
    """返回 (状态, 原因, 使用的证据)。"""
    target, requires = unit["target"], set(unit["requires"])
    if unit["target_kind"] == "service":
        known, unknown = tags(g, cfg, target)
        if requires and g.props(target)["infra"]:
            return NA, "基础设施服务不参与业务契约", []
        lacking = requires - known
        if lacking - unknown:
            return NA, f"不满足适用条件 {sorted(lacking - unknown)}", []
        if lacking:
            return I, f"无法确认适用条件 {sorted(lacking)}", []
    if contract.get("dynamic_only") or not contract.get("static_check"):
        return I, DYNAMIC, []
    check = CHECKS.get(contract["static_check"])
    if not check:
        return I, f"未适配检查 {contract['static_check']}", []
    return check(g, dict(unit, params=contract.get("check_params") or {}), cfg)
