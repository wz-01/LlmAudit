"""真实证据的 Explorer 与动态 Validator。恢复融合方案第 4.1 节的角色顺序：
Explorer 按单元与调用边取证 → Validator 给出可复核的确定性结论与缺口 → Judge 判定 → 融合。

动态判定口径对齐 new-sesora experiment_runtime/oracle_runner.run_oracle 与 feedback_updater：
未生效或样本不足为 INCONCLUSIVE；生效且充分时按冻结 SLO 判 VIOLATED 或 COMPLIANT。
"""
from profiles.rules import evaluate

MIN_SAMPLES = 20
UNKNOWN = "INCONCLUSIVE"
# 契约可由哪些故障动作的窗口证伪，取自契约 verification.actions，此处只列动态判定已适配的契约。
DYNAMIC = {"RES-001", "RES-002", "RES-003", "RES-004", "RES-005", "OBS-001", "OBS-002", "OBS-004", "DEP-002"}


class LiveExplorer:
    """按单元取证：静态检查引用的证据，加上以该服务为观测对象且动作在契约验证集合内的实验窗口。
    沿调用边补查一跳：观测对象为本服务的调用方时，故障对象须为本服务的直接下游。"""

    def __init__(self, graph, contracts):
        self.g, self.contracts = graph, contracts
        self.windows = graph.kind("experiment_window")
        self.exploration = {}

    def explore(self, unit, cfg):
        contract = self.contracts[unit["contract_id"]]
        state, reason, used = evaluate(unit, self.g, cfg, contract)
        actions = set(contract["verification"]["actions"])
        target = unit["target"]
        windows = []
        if unit["contract_id"] in DYNAMIC:
            downstream = set(self.g.downstream(target))
            for e in self.windows:
                v = e["value"]
                if v["action_type"] not in actions or v["observe_target"] != target:
                    continue
                if v["fault_target"] != target and v["fault_target"] not in downstream:
                    continue
                windows.append(e)
        # 契约声明的静态证据类型全部提供给 Judge，命名空间级证据按目标所在命名空间取。
        declared = []
        for kind in contract.get("static_evidence") or []:
            declared += self.g.of(target, kind) or self.g.of("namespace/" + cfg["namespace"], kind)
        found = {e["evidence_id"]: e for e in list(used) + declared + windows}
        self.exploration[unit["unit_id"]] = dict(static=[e["evidence_id"] for e in used],
                                                 declared=[e["evidence_id"] for e in declared],
                                                 windows=[e["evidence_id"] for e in windows])
        return (state, reason), list(found.values()), windows


def slo(cfg, target, key):
    return (cfg["slo"]["services"].get(target) or {}).get(key)


def oracle(cid, target, e, cfg):
    """单个实验窗口的判定，返回 (状态, 原因)。"""
    v = e["value"]
    b, d, r = v["baseline"], v["during"], v["recovery"]
    if v["status"] != "EFFECTIVE":
        return UNKNOWN, f"{v['scenario_id']} 未生效：{v['effect']}"
    g = cfg["slo"]["global"]
    if cid == "RES-004":
        seconds, limit = r.get("recovery_time_s"), g["recovery_time_s_max"]
        if r.get("exceeded_limit") or (r.get("recovered") is False):
            waited = r.get("wait_limit_s") or seconds
            return "VIOLATED", f"{v['scenario_id']} 新 Pod 超过 {waited}s 仍未就绪，阈值 {limit}s"
        if seconds is None:
            return UNKNOWN, f"{v['scenario_id']} 恢复时间未测量"
        return ("VIOLATED" if seconds > limit else "COMPLIANT"), f"{v['scenario_id']} 新 Pod 就绪 {seconds}s，阈值 {limit}s"
    samples = d.get("span_count") or 0
    if samples < MIN_SAMPLES and (d.get("edge_hits") or 0) < MIN_SAMPLES:
        return UNKNOWN, f"{v['scenario_id']} 故障窗样本 {samples} 不足 {MIN_SAMPLES}"
    if cid in ("RES-001", "RES-005", "RES-002", "DEP-002"):
        rate = slo(cfg, target, "error_rate_max")
        latency = slo(cfg, target, "p99_latency_ms_max")
        if rate is None:
            return UNKNOWN, "缺少服务级 SLO"
        checks = [("错误率", d.get("error_rate"), rate, b.get("error_rate"))]
        if cid in ("RES-001", "RES-005") and latency is not None:
            checks.append(("P99", d.get("p99_latency_ms"), latency, b.get("p99_latency_ms")))
        if cid == "RES-002":
            checks.append(("重启", d.get("restart_delta"), g["restart_max"], 0))
        text, bad = [], False
        for name, value, limit, base in checks:
            if value is None:
                return UNKNOWN, f"{v['scenario_id']} 缺少{name}测量"
            if base is not None and base > limit:
                return UNKNOWN, f"{v['scenario_id']} 基线{name}已超阈值，无法归因"
            bad |= value > limit
            text.append(f"{name} {value}/{limit}")
        return ("VIOLATED" if bad else "COMPLIANT"), f"{v['scenario_id']} " + "，".join(text)
    if cid == "RES-003":
        amp = d.get("request_amplification")
        if amp is None:
            return UNKNOWN, "放大比不可测"
        limit = g["amplification_max"]
        return ("VIOLATED" if amp > limit else "COMPLIANT"), f"{v['scenario_id']} 下游请求放大 {amp}/{limit}"
    if cid == "OBS-001":
        ratio = d.get("broken_trace_ratio")
        if ratio is None:
            return UNKNOWN, "断链率未测"
        limit = g["broken_trace_ratio_max"]
        return ("VIOLATED" if ratio > limit else "COMPLIANT"), f"{v['scenario_id']} 断链率 {ratio}/{limit}"
    if cid == "OBS-004":
        acc = d.get("localization_accuracy")
        if acc is None:
            return UNKNOWN, f"{v['scenario_id']} 故障窗无错误 Span，定位率不可测"
        limit = g["localization_accuracy_min"]
        return ("VIOLATED" if acc < limit else "COMPLIANT"), f"{v['scenario_id']} 错误 Span 归因 {acc}/{limit}"
    if cid == "OBS-002":
        errors = (d.get("error_count") or 0) + (d.get("edge_errors") or 0)
        logs = d.get("error_log_lines")
        if errors == 0 and not logs:
            return UNKNOWN, f"{v['scenario_id']} 故障窗无错误样本，需能产生错误的故障"
        if logs is None:
            return UNKNOWN, f"{v['scenario_id']} 错误日志未测量"
        if logs > 0:
            return "COMPLIANT", f"{v['scenario_id']} 错误 Span {errors}，错误日志 {logs} 行"
        load = (d.get("load_window") or {}).get("error_rate") or 0
        load_base = (b.get("load_window") or {}).get("error_rate") or 0
        user_harm = load - load_base > 0.02 or (d.get("error_rate") or 0) - (b.get("error_rate") or 0) > 0.02
        if user_harm:
            return "VIOLATED", f"{v['scenario_id']} 错误 Span {errors} 但无错误日志，且有用户可见失败"
        return UNKNOWN, f"{v['scenario_id']} 有错误 Span 无错误日志，但无用户可见损害，无法区分吞异常与降级"
    return UNKNOWN, "未适配该契约的动态判定"


def validate(unit, static, windows, cfg):
    """合并静态结论与各实验窗口。动态窗口给出确定结论时优先；多窗冲突为 INCONCLUSIVE。

    FAULT_ON_DOWNSTREAM 契约（RES-001/005、OBS-002/004 等）的合规只代表已测下游，
    仍有未测下游时降为 RISK_UNCONFIRMED，与 new-sesora step_execute 的降级规则一致。
    """
    cid, target = unit["contract_id"], unit["target"]
    if static[0] == "NOT_APPLICABLE" or not windows:
        return static
    outcomes = [oracle(cid, target, e, cfg) for e in windows]
    decided = [o for o in outcomes if o[0] in ("VIOLATED", "COMPLIANT")]
    if not decided:
        reason = "；".join(o[1] for o in outcomes)
        return (static[0] if static[0] == "RISK_UNCONFIRMED" else UNKNOWN), reason
    if any(o[0] == "VIOLATED" for o in decided):
        return "VIOLATED", "；".join(o[1] for o in decided if o[0] == "VIOLATED")
    reason = "；".join(o[1] for o in decided)
    return "COMPLIANT", reason


def untested(unit, windows, graph, cfg):
    """需在多个下游故障下验证的契约，返回尚未测试的下游。"""
    if unit["contract_id"] not in ("RES-001", "RES-005", "OBS-002", "OBS-004", "RES-002", "RES-003"):
        return []
    protected = set(cfg["safety"].get("protected_services", []))
    downs = {d for d in graph.downstream(unit["target"]) if d not in protected and not graph.props(d)["infra"]}
    tested = {e["value"]["fault_target"] for e in windows if e["value"]["status"] == "EFFECTIVE"}
    return sorted(downs - tested)


def expect(unit, static, used, windows, graph, cfg):
    """Validator 复算：返回 (状态, 复算依据, 支撑证据 ID)。支撑证据用于检查 Judge 的引用是否充分。"""
    state, reason = validate(unit, static, windows, cfg)
    gaps = untested(unit, windows, graph, cfg)
    if state == "COMPLIANT" and windows and gaps:
        state, reason = "RISK_UNCONFIRMED", reason + f"；未测下游 {gaps}"
    support = []
    if state in ("VIOLATED", "COMPLIANT"):
        decided = [(e, oracle(unit["contract_id"], unit["target"], e, cfg)) for e in windows]
        decided = [e["evidence_id"] for e, o in decided if o[0] == state]
        # 动态窗口给出结论时以窗口为支撑，否则以静态检查引用的证据为支撑。
        support = decided or [e["evidence_id"] for e in used]
    return state, reason, list(dict.fromkeys(support))
