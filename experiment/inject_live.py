"""R3/R4 真实故障执行器。流程对齐 new-sesora experiment_runtime/controller.execute_controlled：
基线 → 注入 → 生效确认 → 故障窗观测 → 回收 → 恢复验证。

写集群只经 experiment/chaos.Writer，限定在 profiles/live.yaml 的 write_namespaces 内。
每个场景结束（含异常）都会按 UID 删除本场景对象，并核对 PodNetworkChaos 中无本轮规则。
动态观测作为 kind=experiment_window 证据追加到同一份封存证据中，结论仍由评估端产生。
"""
import json
import time

from profiles import CONTRACTS, rows, save
from .chaos import Writer, network, pod_kill, active_rules, find_by_label, records
from .cluster import Kube, KubeError
from .load import Load
from .recovery import append
from . import window as win

BASELINE_S, RECOVERY_S = 45, 30
MIN_SAMPLES = 20
DELAY_ACTIONS = {"NETWORK_DELAY"}
LOSS_ACTIONS = {"NETWORK_LOSS", "DEPENDENCY_UNAVAILABLE"}
SUPPORTED = DELAY_ACTIONS | LOSS_ACTIONS | {"POD_TERMINATION"}


def labels_of(kube, config, service):
    workload = config["service_mapping"][service].get("deployment") or service
    for kind in ("deployment", "statefulset"):
        try:
            item = kube.json("get", kind, workload, "-n", config["namespace"], "-o", "json")
            return item["spec"]["selector"]["matchLabels"]
        except KubeError:
            continue
    raise KubeError(f"找不到工作负载 {workload}")


def stretch(kube, config, observe, fault, base, table):
    """低吞吐观测对象按 MIN_SAMPLES 留 25% 余量拉长故障窗，上限 180 秒（_stretch_fault_duration）。"""
    now = time.time()
    rate = win.window(kube, config, observe, fault, now - 300, now, table)["throughput_rps"]
    if not rate:
        return base
    need = int(MIN_SAMPLES * 1.25 / rate) + 1
    return max(base, min(need, int(config["safety"].get("max_fault_duration_s", 180))))


def verify_effect(action, params, base, during, recovery_check):
    """_verify_effect 的 Jaeger 口径版本。网络延迟以观测对象到故障对象的客户端调用边为主要依据。"""
    if action == "POD_TERMINATION":
        ok = bool(recovery_check.get("new_pods"))
        return ok, f"Pod 替换 {recovery_check.get('new_pods')}"
    if not during["edge_hits"] and not during["span_count"]:
        return False, "故障窗无调用样本"
    def delta(key):
        return (during.get(key) or 0) - (base.get(key) or 0)
    err_up = delta("error_rate")
    if action in DELAY_ACTIONS:
        expect = params["time_ms"] * 0.5
        ok = delta("edge_p99_ms") >= expect or delta("p99_latency_ms") >= expect or err_up > 0.05
        return ok, (f"调用边 P99 增量 {delta('edge_p99_ms'):.0f}ms，观测对象 P99 增量 {delta('p99_latency_ms'):.0f}ms，"
                    f"错误率增量 {err_up:.3f}（阈值 P99≥{expect:.0f}ms 或错误率>0.05）")
    base_edge = base.get("edge_hits") or 0
    drop = (base_edge - during["edge_hits"]) / base_edge if base_edge else 0
    edge_err = during["edge_errors"] / during["edge_hits"] if during["edge_hits"] else 0
    spike = delta("p99_latency_ms") > 200 and (during.get("p99_latency_ms") or 0) > 3 * max(base.get("p99_latency_ms") or 1, 1)
    ok = err_up > 0.02 or drop > 0.5 or spike or edge_err > 0.02
    return ok, f"错误率增量 {err_up:.3f}，调用边下降 {drop:.2f}，调用边错误率 {edge_err:.3f}，延迟突增 {spike}"


class Runner:
    def __init__(self, run, config, kubeconfig, load_url=None, load_users=10):
        self.run, self.config = run, config
        self.kube = Kube(kubeconfig)
        self.private = run / "private"
        self.ledger_path = self.private / "ledger.jsonl"
        self.ledger_path.touch()
        self.writer = Writer(self.kube, run, lambda e: append(self.ledger_path, dict(e, run=run.name)))
        self.table = win.peers(self.kube, config)
        self.load = Load(load_url, users=load_users).start() if load_url else None

    def close(self):
        if self.load:
            self.load.close()

    def measure(self, c, start, end):
        m = win.window(self.kube, self.config, c["observe_target"], c["fault_target"], start, end, self.table)
        m["fault_rps"] = win.service_rate(self.kube, self.config, c["fault_target"], start, end)
        if self.load:
            m["load_window"] = self.load.window(start, end)
        return m

    def scenario(self, c, log):
        cfg, ns = self.config, self.config["namespace"]
        action, ft, ot = c["action_type"], c["fault_target"], c["observe_target"]
        params = dict(c["effective_params"])
        sid = c["scenario_id"]
        result = dict(scenario_id=sid, candidate_id=c["candidate_id"], contract_id=c["contract_id"],
                      action_type=action, fault_target=ft, observe_target=ot, status="INTERRUPTED")
        record = None
        try:
            if action not in SUPPORTED:
                return dict(result, status="UNSUPPORTED")
            if action != "POD_TERMINATION":
                params["duration_s"] = stretch(self.kube, cfg, ot, ft, int(params["duration_s"]), self.table)
            before = win.pods(self.kube, cfg, ft)
            restarts = sum(p["restarts"] for p in before.values())
            if not before or not all(p["ready"] for p in before.values()):
                return dict(result, status="SKIPPED", reason="故障对象基线不就绪")
            t0 = time.time()
            time.sleep(BASELINE_S)
            t1 = time.time()
            base = self.measure(c, t0, t1)
            labels = labels_of(self.kube, cfg, ft)
            if action == "POD_TERMINATION":
                obj = pod_kill(self.run.name, sid, ns, labels)
            else:
                peer = labels_of(self.kube, cfg, ot) if ot != ft else None
                obj = network(self.run.name, sid, ns, labels, action, params, peer)
            f0 = time.time()
            record = self.writer.create(obj)
            print(f"  已创建 {record['kind']}/{record['name']} uid={record['uid'][:8]}", flush=True)
            check = {}
            if action == "POD_TERMINATION":
                # 等待上限取 max(阈值×3, 300s)：超时记为“未在上限内就绪”并保留上限，而非“未恢复”。
                limit = max(3 * cfg["slo"]["global"]["recovery_time_s_max"], 300)
                ok, seconds, new = win.wait_replaced(self.kube, cfg, ft, before, f0, timeout=limit)
                check = dict(recovered=ok, recovery_time_s=seconds if ok else None, new_pods=new,
                             wait_limit_s=limit, exceeded_limit=not ok)
                f1 = max(time.time(), f0 + 15)
                time.sleep(max(0, f1 - time.time()))
            else:
                time.sleep(params["duration_s"])
                f1 = time.time()
            during = self.measure(c, f0, f1)
            during["error_log_lines"] = win.error_logs(self.kube, cfg, ot, time.time() - f0)
            after = win.pods(self.kube, cfg, ft)
            during["restart_delta"] = sum(p["restarts"] for p in after.values()) - restarts if action != "POD_TERMINATION" else 0
            base_rps = base["fault_rps"]
            during["request_amplification"] = round(during["fault_rps"] / base_rps, 3) if base_rps else None
            # 回收：网络故障按 UID 删除；Pod 终止对象删除不影响新 Pod。
            state = self.writer.delete(record)
            if action != "POD_TERMINATION":
                ok, seconds = win.wait_ready(self.kube, cfg, ft)
                check = dict(recovered=ok, recovery_time_s=seconds)
            r0 = time.time()
            time.sleep(RECOVERY_S)
            r1 = time.time()
            recovery = self.measure(c, r0, r1)
            recovery.update(check)
            effect, detail = verify_effect(action, params, base, during, check)
            leftover = active_rules(self.kube, ns, self.run.name)
            status = "EFFECTIVE" if effect else "INEFFECTIVE"
            if leftover or state in ("conflict", "pending"):
                status = "RECOVERY_FAILED"
            return dict(result, status=status, effect=detail, params=params, windows=dict(
                baseline=[t0, t1], during=[f0, f1], recovery=[r0, r1]), baseline=base, during=during,
                recovery=recovery, delete=state, leftover_rules=leftover, object=record)
        except Exception as exc:
            result.update(reason=f"{type(exc).__name__}: {exc}"[:300])
            raise
        finally:
            if record and record.get("uid"):
                try:
                    if self.writer.get(record):
                        self.writer.delete(record)
                except KubeError as exc:
                    result["cleanup_error"] = str(exc)[:200]
            append(log, dict(c, **{k: v for k, v in result.items() if k in ("status", "reason", "cleanup_error")}))


def execute(run, config, kubeconfig, plan, limit=None, actions=None, load_url=None):
    """按计划顺序串行执行，返回动态证据。任一场景恢复失败即停止后续场景。"""
    log = run / "private" / "execution.jsonl"
    runner = Runner(run, config, kubeconfig, load_url)
    out = []
    try:
        chosen = [c for c in plan["selected"] if not actions or c["action_type"] in actions][:limit]
        for c in chosen:
            if (run / "recovery.json").exists():
                break
            print(f"[{c['scenario_id']}] {c['action_type']} {c['fault_target']} -> {c['observe_target']}", flush=True)
            r = runner.scenario(c, log)
            print(f"  {r['status']} {r.get('effect') or r.get('reason') or ''}", flush=True)
            out.append(r)
            if r["status"] == "RECOVERY_FAILED":
                break
    finally:
        runner.close()
    return out


def evidence(results, config):
    """把每个有效执行的场景转成封存证据。Pod 终止的观测对象即故障对象。"""
    items = []
    for r in results:
        if "baseline" not in r:
            continue
        b, d, rec = r["baseline"], r["during"], r["recovery"]
        value = dict(scenario_id=r["scenario_id"], action_type=r["action_type"], fault_target=r["fault_target"],
                     observe_target=r["observe_target"], status=r["status"], effect=r["effect"],
                     params=r["params"], baseline=b, during=d, recovery=rec)
        items.append(dict(subject=r["observe_target"], kind="experiment_window", value=value, source="chaos_mesh",
                          scenario_id=r["scenario_id"], window="experiment", start=round(r["windows"]["baseline"][0], 3),
                          end=round(r["windows"]["recovery"][1], 3), unit="structured",
                          samples=int(d.get("span_count") or 0), quality="ok" if r["status"] == "EFFECTIVE" else "ineffective",
                          location=f"{r['object']['kind']}/{r['object']['name']}"))
    return items


def recover_live(run, config, kubeconfig):
    """按账本与运行标签逆序删除本轮对象，核对无残留规则、工作负载就绪。"""
    from .chaos import Writer
    kube = Kube(kubeconfig)
    private = run / "private"
    ledger = private / "ledger.jsonl"
    writer = Writer(kube, run, lambda e: append(ledger, dict(e, run=run.name)))
    ns = config["namespace"]
    known = records(rows(ledger)) if ledger.exists() and ledger.read_text().strip() else []
    labelled = find_by_label(kube, ns, run.name)
    seen = {(r["kind"], r["name"]) for r in known}
    targets = known + [r for r in labelled if (r["kind"], r["name"]) not in seen]
    outcome, conflicts = {}, []
    for r in reversed(targets):
        if not r.get("uid"):
            match = next((x for x in labelled if (x["kind"], x["name"]) == (r["kind"], r["name"])), None)
            if not match:
                outcome[r["name"]] = "absent"
                continue
            r = match
        state = writer.delete(r)
        outcome[r["name"]] = state
        if state in ("conflict", "pending"):
            conflicts.append(r["name"])
    residual = [x["name"] for x in find_by_label(kube, ns, run.name)]
    rules = active_rules(kube, ns, run.name)
    unready = []
    for item in kube.items("deployments,statefulsets", ns):
        want = item["spec"].get("replicas", 1)
        if (item.get("status") or {}).get("readyReplicas", 0) < want:
            unready.append(item["metadata"]["name"])
    baseline = json.loads((private / "baseline_unready.json").read_text()) if (private / "baseline_unready.json").exists() else []
    new_unready = sorted(set(unready) - set(baseline))
    ok = not conflicts and not residual and not rules and not new_unready
    report = dict(ok=ok, backend="live", objects=outcome, conflicts=conflicts, residual=residual,
                  active_rules=rules, unready=unready, unready_before=baseline, new_unready=new_unready,
                  writes=len(known), checked_at=time.time(),
                  health="本轮对象已删除，无残留规则，工作负载状态与注入前一致" if ok else "需人工核对")
    save(run / "recovery.json", report)
    return ok
