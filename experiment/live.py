"""真实集群后端：预检、采集配置与稳态观测、基于真实证据生成固定计划，按计划执行 Chaos Mesh 故障并封存。

--execute 省略时只读，计划状态为 PLANNED。执行时写入仅限 profiles/live.yaml 的 write_namespaces。
"""
import json
import time
from types import SimpleNamespace

from profiles import CONTRACTS, PUBLIC, SCOPE, fingerprint, save, seal, write_rows, encode
from profiles.evidence import EvidenceGraph
from .cluster import Kube, LIVE
from .collect import collect_config, collect_runtime
from .preflight import preflight
from .sesora.action_generator import generate
from .sesora.experiment_selector import ExperimentSelector
from .sesora.models import Budget, Hypothesis
from .sesora.safety_controller import SafetyController
from .sesora.stopping_policy import should_stop

WEIGHTS = {"critical": 1.0, "high": 0.8, "medium": 0.5, "low": 0.2}
# 下一阶段接入 Chaos Mesh 的动作。其余动作需要另行设计适配器或只读探查。
CHAOS_MESH = {"NETWORK_DELAY": "NetworkChaos/delay", "NETWORK_LOSS": "NetworkChaos/loss",
              "DEPENDENCY_UNAVAILABLE": "NetworkChaos/loss-100", "POD_TERMINATION": "PodChaos/pod-kill",
              "CPU_PRESSURE": "StressChaos/cpu", "MEMORY_PRESSURE": "StressChaos/memory"}


class LiveGraph:
    """new-sesora 动作生成与价值估计所需的图接口，数据全部来自本轮封存证据。"""

    def __init__(self, evidence, config):
        self.config = config
        self.g = EvidenceGraph(evidence, config)

    def services(self):
        return list(self.config["service_mapping"])

    def downstream(self, name):
        return self.g.downstream(name)

    def service_props(self, name):
        return self.g.props(name)

    def latest_evidence(self, target, kind, view=None):
        e = self.g.first(target, kind)
        return {"attrs": e["value"], "evidence_id": e["evidence_id"]} if e else None

    def evidence(self, subject=None, kind=None, layer=None, view=None):
        found = self.g.kind(kind) if kind else self.g.items
        return [e for e in found if subject is None or e["subject"] == subject]


def plan(evidence, config, suite_contracts, assess_unit):
    """按 new-sesora 流程从真实证据生成候选：确定性检查未定案的单元才形成假设。"""
    graph = LiveGraph(evidence, config)
    hypotheses, contracts = {}, {}
    for cid in suite_contracts:
        c = CONTRACTS[cid]
        if not c["verification"]["actions"]:
            continue
        for target in config["service_mapping"]:
            unit = dict(contract_id=cid, target=target, target_kind="service",
                        requires=c["applicability"]["requires"])
            state, reason, _ = assess_unit(unit, graph.g, config, c)
            if state not in ("RISK_UNCONFIRMED", "INCONCLUSIVE") or reason.startswith("不满足"):
                continue
            if graph.service_props(target)["infra"] and c["applicability"]["requires"]:
                continue
            weight = WEIGHTS.get(c["severity"], 0.5) * (1.2 if graph.service_props(target)["critical"] else 1)
            hid = f"{cid}|{target}"
            hypotheses[hid] = Hypothesis(cid, target, c["hypothesis"]["statement"],
                                         c["hypothesis"]["missing_evidence"], weight=round(weight, 3),
                                         hypothesis_id=hid, status=state)
        contracts[cid] = SimpleNamespace(actions=c["verification"]["actions"], oracle=c["oracle"])
    cfg = SimpleNamespace(safety=config["safety"], workload=config["workload"],
                          kubernetes=SimpleNamespace(namespace=config["namespace"]))
    options = generate(hypotheses.values(), graph, contracts, cfg)
    for i, c in enumerate(options, 1):
        c["candidate_id"] = f"C{i}"
    budget = Budget(**config["budget"])
    safety = SafetyController(cfg)
    selected, skipped, seen = [], [], set()
    for c in ExperimentSelector(graph, budget).rank(options, hypotheses):
        ok, reason = safety.validate_candidate(c, graph)
        identity = (c["action_type"], c["fault_target"], c["observe_target"])
        cost = max(c["estimated_cost"], 45 + c["params"].get("duration_s", 0) + 30)
        if ok:
            if c["action_type"] not in CHAOS_MESH:
                reason = "UNSUPPORTED"
            elif identity in seen:
                reason = "shared_scenario"
            elif not graph.evidence(subject=c["observe_target"], kind="metric_window"):
                reason = "no_baseline_traffic"
            else:
                reason = should_stop(budget, hypotheses, c["utility"])
                if not reason and cost + budget.used_wall_time_s > budget.max_wall_time_s:
                    reason = "budget_exhausted"
        if reason:
            skipped.append(dict(c, reason=reason))
            continue
        seen.add(identity)
        budget.consume(cost)
        selected.append(dict(c, scenario_id=f"S{len(selected)+1}", effective_params=c["params"],
                             backend=CHAOS_MESH[c["action_type"]], windows=[45, c["params"].get("duration_s", 0), 30],
                             status="PLANNED", stop="duration_s", recovery="chaos_mesh_duration_and_delete"))
    return dict(system_id=config["system_id"], rule_version=config["rule_version"], mode="fixed-live",
                hypotheses=len(hypotheses), selected=selected, skipped=skipped, budget=budget.to_dict(),
                reason=None if selected else "无可执行候选",
                cluster_preflight={"writes": False, "injection": "chaos_mesh"})


def inject_live(run, config, suite, kubeconfig, plan_only=False, execute=False, limit=None, actions=None,
                load_url=None):
    from profiles.rules import evaluate
    report = preflight(config["system_id"], kubeconfig)
    private, public = run / "private", run / "public"
    save(private / "preflight.json", report)
    for r in report["results"]:
        if r["level"] in ("block", "warn"):
            print(f"[预检{'阻断' if r['level']=='block' else '警告'}] {r['check']}: {r['detail']}", flush=True)
    if not report["ok"]:
        raise RuntimeError(f"预检阻断 {report['blocked']}，详见 {private / 'preflight.json'}")
    kube = Kube(kubeconfig)
    evidence, cfg_meta, pods, version = collect_config(kube, config)
    print(f"配置证据 {len(evidence)} 条，工作负载 {cfg_meta['workloads']}，Pod {cfg_meta['pods']}", flush=True)
    runtime, rt_meta = collect_runtime(kube, config, pods)
    print(f"运行观测 {len(runtime)} 条，窗口 {rt_meta['window_s']} 秒，缺口 {rt_meta['errors'] or '无'}", flush=True)
    evidence += runtime
    for i, e in enumerate(evidence, 1):
        e.update(evidence_id=f"E{i}", raw_ref=f"evidence.jsonl#L{i}")
    suite_contracts = [] if suite == "observe-v1" else SCOPE[suite]
    planned = plan(evidence, config, suite_contracts, evaluate)
    save(private / "plan.json", dict(planned, suite=suite))
    print(private / "plan.json")
    print(f"候选 {len(planned['selected'])} 个待执行（本阶段仅规划，未注入），跳过 {len(planned['skipped'])} 个", flush=True)
    if plan_only:
        return
    scenarios, executed = [], []
    if execute:
        from .inject_live import execute as run_plan, evidence as dynamic, recover_live
        from .recovery import reserve
        unready = [i["metadata"]["name"] for i in kube.items("deployments,statefulsets", config["namespace"])
                   if (i.get("status") or {}).get("readyReplicas", 0) < i["spec"].get("replicas", 1)]
        save(private / "baseline_unready.json", unready)
        reserve(run, config["system_id"])
        try:
            executed = run_plan(run, config, kubeconfig, planned, limit, actions, load_url)
        except BaseException:
            recover_live(run, config, kubeconfig)
            raise
        save(private / "results.json", executed)
        extra = dynamic(executed, config)
        for i, e in enumerate(extra, len(evidence) + 1):
            e.update(evidence_id=f"E{i}", raw_ref=f"evidence.jsonl#L{i}")
        evidence += extra
        scenarios = [dict(scenario_id=r["scenario_id"], action_type=r["action_type"], fault_target=r["fault_target"],
                          observe_target=r["observe_target"], status=r["status"], contract_id=r["contract_id"],
                          windows=r.get("windows")) for r in executed]
    public.mkdir()
    (public / "artifacts").mkdir()
    write_rows(public / "evidence.jsonl", evidence)
    manifest = {k: config[k] for k in ("system_id", "namespace", "targets")}
    save(public / "manifest.json", dict(
        manifest, schema_version=2, sealed=True, run_id=run.name, backend="live", suite=suite,
        system_version=version, config_hash=fingerprint(config),
        live_hash=__import__("hashlib").sha256(encode(LIVE).encode()).hexdigest(),
        cluster_uid=report["identity"]["cluster_uid"], scenarios=scenarios, clock="unix_seconds",
        collected_at=dict(config=cfg_meta["collected_at"], runtime=rt_meta["observed_at"]),
        coverage_gaps=rt_meta["errors"], evidence_ids=[e["evidence_id"] for e in evidence]))
    seal(public, PUBLIC)
    print(public / "manifest.json")
