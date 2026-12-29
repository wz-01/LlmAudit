"""真实后端的离线测试：只读守卫、命名空间归属、真实证据规则和计划生成。不连接集群。"""
import contextlib
import io
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from experiment.cluster import check_readonly, belongs
from experiment import collect
from experiment.live import plan
from profiles.rules import evaluate
from profiles import CONTRACTS, system
from profiles.evidence import EvidenceGraph, quantity


def ev(subject, kind, value, source="k8s_api", i=[0]):
    i[0] += 1
    return dict(evidence_id=f"E{i[0]}", subject=subject, kind=kind, value=value, source=source,
                scenario_id="config", window="snapshot", start=0, end=0, samples=1, quality="ok")


def unit(cid, target):
    c = CONTRACTS[cid]
    return dict(unit_id="U1", contract_id=cid, target=target, dimension=c["dimension"],
                target_kind=target.split("/")[0] if "/" in target else "service",
                requires=c["applicability"]["requires"])


def workload(name, replicas=1, readiness=True, requests=None, limits=None, pre_stop=False):
    requests = {"cpu": "100m", "memory": "64Mi"} if requests is None else requests
    limits = {"cpu": "200m", "memory": "128Mi"} if limits is None else limits
    base = dict(container=name, role="app")
    return [ev(name, "replica_count", dict(replicas=replicas, ready_replicas=replicas, workload_kind="Deployment")),
            ev(name, "update_strategy", dict(type="RollingUpdate", rolling_update={})),
            ev(name, "probe_configuration", base | dict(readiness=readiness, liveness=True, startup=False)),
            ev(name, "resource_configuration", base | dict(requests=requests, limits=limits)),
            ev(name, "security_context", dict(base)),
            ev(name, "volume_configuration", dict(volumes=[], host_path=False, empty_dir=False)),
            ev(name, "lifecycle_configuration", base | dict(pre_stop=pre_stop)),
            ev(name, "termination_configuration", dict(grace_period_s=30)),
            ev(name, "env_configuration", base | dict(names=["PORT"], addresses={}, env_from=0, otel=False))]


class ReadOnly(TestCase):
    def test_guard(self):
        for args in (("get", "pods"), ("logs", "p", "--since=60s"), ("get", "--raw", "/api/v1/nodes"),
                     ("config", "view", "--minify"), ("api-resources",)):
            check_readonly(args)
        for args in (("delete", "pod", "x"), ("apply", "-f", "x"), ("patch", "deploy", "x"),
                     ("scale", "deploy", "x"), ("exec", "p", "--", "sh"), ("logs", "p", "-f"),
                     ("get", "pods", "-w"), ("get", "--raw", "/healthz"), ("config", "view", "--raw"),
                     ("config", "use-context", "x"), ("annotate", "pod", "x", "a=b")):
            with self.assertRaises(PermissionError, msg=args):
                check_readonly(args)

    def test_namespace_ownership(self):
        self.assertTrue(belongs("online-boutique", "frontend", None))
        self.assertFalse(belongs("online-boutique", "frontend", "otel-demo-full"))
        self.assertTrue(belongs("otel-demo-full", "frontend", "otel-demo-full"))
        self.assertFalse(belongs("otel-demo-full", "frontend", ""))
        self.assertTrue(belongs("otel-demo-full", "cart", ""))
        self.assertFalse(belongs("train-ticket", "ts-travel-service", ""))

    def test_quantity(self):
        self.assertAlmostEqual(quantity("250m"), 0.25)
        self.assertEqual(quantity("64Mi"), 64 * 2**20)
        self.assertAlmostEqual(quantity("1234567n"), 0.001234567)
        self.assertEqual(quantity("2"), 2.0)


class Rules(TestCase):
    def setUp(self):
        self.cfg = system("online-boutique")

    def judge(self, evidence, cid, target):
        return evaluate(unit(cid, target), EvidenceGraph(evidence, self.cfg), self.cfg, CONTRACTS[cid])[0]

    def test_static_checks(self):
        data = workload("frontend") + workload("cartservice", requests={}, readiness=False)
        data.append(ev("namespace/online-boutique", "namespace_quotas", dict(quotas=[])))
        self.assertEqual(self.judge(data, "SCA-001", "frontend"), "VIOLATED")
        self.assertEqual(self.judge(data, "SCA-002", "frontend"), "COMPLIANT")
        self.assertEqual(self.judge(data, "SCA-002", "cartservice"), "VIOLATED")
        self.assertEqual(self.judge(data, "DEP-001", "cartservice"), "VIOLATED")
        self.assertEqual(self.judge(data, "RES-004", "cartservice"), "RISK_UNCONFIRMED")
        self.assertEqual(self.judge(data, "RES-004", "frontend"), "COMPLIANT")
        self.assertEqual(self.judge(data, "DEP-002", "frontend"), "RISK_UNCONFIRMED")
        self.assertEqual(self.judge(data, "ARCH-002", "namespace/online-boutique"), "VIOLATED")
        self.assertEqual(self.judge(data, "ARCH-002", "frontend"), "COMPLIANT")
        self.assertEqual(self.judge(data, "ARCH-002", "cartservice"), "VIOLATED")
        # 缺少证据时不推断合规
        self.assertEqual(self.judge([], "SCA-002", "frontend"), "INCONCLUSIVE")
        self.assertEqual(self.judge(data, "DEP-004", "frontend"), "INCONCLUSIVE")

    def test_runtime_never_convicts_without_fault(self):
        data = workload("frontend") + [
            ev("frontend", "service_dependency", dict(downstream="productcatalogservice", call_count=500), "jaeger"),
            ev("frontend", "metric_window", dict(request_count=1000, error_rate=0.5, p99_latency_ms=9000), "prometheus"),
            ev("namespace/online-boutique", "trace_coverage", dict(traces=20), "jaeger")]
        for cid in ("RES-001", "RES-002", "OBS-002", "RES-005", "OBS-004"):
            self.assertIn(self.judge(data, cid, "frontend"), ("RISK_UNCONFIRMED", "INCONCLUSIVE"), cid)

    def test_applicability_unknown_is_not_na(self):
        data = workload("adservice")
        # 无流量无链路时，缺失依赖边不能判不适用
        self.assertEqual(self.judge(data, "RES-001", "adservice"), "INCONCLUSIVE")
        data += [ev("adservice", "metric_window", dict(request_count=50), "prometheus"),
                 ev("namespace/online-boutique", "trace_coverage", dict(traces=20), "jaeger")]
        self.assertEqual(self.judge(data, "RES-001", "adservice"), "NOT_APPLICABLE")
        self.assertEqual(self.judge(data, "RES-004", "loadgenerator"), "NOT_APPLICABLE")

    def test_metrics_and_usage(self):
        data = workload("adservice") + [
            ev("adservice", "metrics_endpoint", dict(series_present=False), "prometheus"),
            ev("adservice", "container_usage", dict(container="adservice", cpu=dict(mean=0.001, peak=0.002),
                                                     memory=dict(mean=1e6, peak=2e6)), "metrics_server")]
        self.assertEqual(self.judge(data, "OBS-003", "adservice"), "VIOLATED")
        self.assertEqual(self.judge(data, "ARCH-008", "adservice"), "VIOLATED")
        data[8]["value"]["otel"] = True
        self.assertEqual(self.judge(data, "OBS-003", "adservice"), "RISK_UNCONFIRMED")

    def test_static_only_drops_runtime(self):
        data = workload("adservice") + [ev("adservice", "metrics_endpoint", dict(series_present=True), "prometheus")]
        g = EvidenceGraph(data, self.cfg, static_only=True)
        self.assertEqual(evaluate(unit("OBS-003", "adservice"), g, self.cfg, CONTRACTS["OBS-003"])[0], "RISK_UNCONFIRMED")

    def test_plan_uses_real_graph(self):
        data = workload("frontend") + workload("productcatalogservice") + [
            ev("frontend", "service_dependency", dict(downstream="productcatalogservice", call_count=500), "jaeger"),
            ev("frontend", "metric_window", dict(request_count=1000), "prometheus"),
            ev("namespace/online-boutique", "trace_coverage", dict(traces=20), "jaeger")]
        result = plan(data, self.cfg, ["RES-001", "OBS-002", "RES-004"], evaluate)
        self.assertTrue(result["selected"])
        first = result["selected"][0]
        self.assertEqual((first["fault_target"], first["observe_target"]), ("productcatalogservice", "frontend"))
        self.assertEqual(first["status"], "PLANNED")
        self.assertFalse(result["cluster_preflight"]["writes"])


class FakeKube:
    """返回固定 API 响应，记录调用参数以确认没有写操作。"""

    def __init__(self):
        self.calls = []

    def items(self, kinds, namespace=None):
        self.calls.append(("items", kinds))
        if kinds == "nodes":
            return [{"metadata": {"name": "n1", "labels": {}}}]
        dep = {"kind": "Deployment", "metadata": {"name": "frontend"},
               "spec": {"replicas": 1, "selector": {"matchLabels": {"app": "frontend"}},
                        "template": {"metadata": {"labels": {"app": "frontend"}}, "spec": {"containers": [
                            {"name": "server", "image": "x/frontend:v1", "readinessProbe": {"httpGet": {}},
                             "env": [{"name": "PRODUCT_CATALOG_SERVICE_ADDR", "value": "productcatalogservice:3550"},
                                     {"name": "SECRET", "value": "hidden"}]}]}}},
               "status": {"readyReplicas": 1}}
        pod = {"kind": "Pod", "metadata": {"name": "frontend-abc-1", "creationTimestamp": "2026-01-01T00:00:00Z",
                                           "ownerReferences": [{"kind": "ReplicaSet", "name": "frontend-abc"}]},
               "spec": {"nodeName": "n1"},
               "status": {"phase": "Running", "containerStatuses": [{"ready": True, "restartCount": 0, "imageID": "sha"}],
                          "conditions": [{"type": "Ready", "status": "True", "lastTransitionTime": "2026-01-01T00:00:12Z"}]}}
        return [dep, pod]


class Collection(TestCase):
    def test_config_extraction(self):
        kube = FakeKube()
        evidence, meta, pods, version = collect.collect_config(kube, system("online-boutique"))
        kinds = {e["kind"] for e in evidence}
        self.assertTrue({"probe_configuration", "resource_configuration", "pod_status", "namespace_quotas"} <= kinds)
        env = next(e for e in evidence if e["kind"] == "env_configuration")["value"]
        self.assertEqual(env["addresses"], {"PRODUCT_CATALOG_SERVICE_ADDR": "productcatalogservice:3550"})
        self.assertNotIn("hidden", json.dumps(evidence))
        self.assertEqual(pods, {"frontend-abc-1": "frontend"})
        self.assertTrue(version.startswith("live-"))
        startup = next(e for e in evidence if e["kind"] == "pod_status")["value"]["startup_s"]
        self.assertEqual(startup, 12.0)
        g = EvidenceGraph(evidence, system("online-boutique"))
        self.assertEqual(g.downstream("frontend"), ["productcatalogservice"])

    def test_live_manifest_is_accepted(self):
        from assessment.pipeline.initiator import initiate
        from profiles import save, seal, PUBLIC, fingerprint, write_rows
        cfg = system("online-boutique")
        with tempfile.TemporaryDirectory() as tmp:
            public = Path(tmp) / "run1/public"
            public.mkdir(parents=True)
            rows = workload("frontend")
            for i, e in enumerate(rows, 1):
                e["evidence_id"] = f"E{i}"
            write_rows(public / "evidence.jsonl", rows)
            save(public / "manifest.json", dict(system_id=cfg["system_id"], namespace=cfg["namespace"],
                 targets=cfg["targets"], schema_version=2, sealed=True, run_id="run1", backend="live",
                 suite="pilot-v1", system_version="live-x", config_hash=fingerprint(cfg), scenarios=[],
                 evidence_ids=[e["evidence_id"] for e in rows]))
            seal(public, PUBLIC)
            manifest, _, data = initiate(public)
            self.assertEqual(manifest["backend"], "live")
            save(public / "manifest.json", dict(manifest, schema_version=1))
            seal(public, PUBLIC)
            with self.assertRaises(ValueError):
                initiate(public)

    def test_live_version_needs_registration(self):
        from assessment.scoring import ground_truth
        _, matches = ground_truth.load("online-boutique", "live-unregistered")
        self.assertFalse(matches)

    def test_write_guard(self):
        from experiment.chaos import check_write, network, pod_kill
        labels = {"app": "frontend"}
        m = network("r1", "S1", "online-boutique", labels, "NETWORK_DELAY", dict(duration_s=60, time_ms=500))
        check_write("online-boutique", m)
        for ns in ("kube-system", "chaos-mesh", "default"):
            with self.assertRaises(PermissionError):
                check_write(ns)
        bad = json.loads(json.dumps(m))
        bad["spec"]["selector"]["namespaces"] = ["online-boutique", "kube-system"]
        with self.assertRaises(PermissionError):
            check_write("online-boutique", bad)
        bad = json.loads(json.dumps(m))
        bad["spec"]["duration"] = "600s"
        with self.assertRaises(PermissionError):
            check_write("online-boutique", bad)
        bad = json.loads(json.dumps(m))
        bad["spec"]["mode"] = "all"
        with self.assertRaises(PermissionError):
            check_write("online-boutique", bad)
        check_write("train-ticket", pod_kill("r1", "S2", "train-ticket", {"app": "ts-order-service"}))

    def test_live_oracle_and_sanitize(self):
        from assessment.pipeline.live import validate as live_validate
        from assessment.judge import sanitize
        cfg = system("online-boutique")
        window = dict(evidence_id="E9", subject="frontend", kind="experiment_window", scenario_id="S1", value=dict(
            scenario_id="S1", status="EFFECTIVE", effect="edge p99 +800ms", action_type="NETWORK_DELAY",
            fault_target="productcatalogservice", observe_target="frontend", pod="frontend-abc-123",
            baseline=dict(error_rate=0.0, p99_latency_ms=100, span_count=300),
            during=dict(error_rate=0.0, p99_latency_ms=99999, span_count=300, edge_hits=200),
            recovery=dict(recovered=True, recovery_time_s=0)))
        unit = dict(contract_id="RES-001", target="frontend")
        self.assertEqual(live_validate(unit, ("RISK_UNCONFIRMED", "x"), [window], cfg)[0], "VIOLATED")
        weak = json.loads(json.dumps(window))
        weak["value"]["during"].update(span_count=5, edge_hits=3)
        self.assertEqual(live_validate(unit, ("RISK_UNCONFIRMED", "x"), [weak], cfg)[0], "RISK_UNCONFIRMED")
        clean = sanitize("experiment_window", window["value"], "frontend")
        text = json.dumps(clean)
        self.assertNotIn("frontend-abc", text)
        self.assertNotIn("productcatalog", text)
        self.assertEqual(clean["fault_target"], "downstream")

    def test_review_loop_bounce_once_and_model_is_final(self):
        """第一层有明确结论且与 Judge 不一致时打回一次，反馈不含方向与证据；最终结论以 Judge 为准。"""
        from assessment.pipeline import review
        from assessment.pipeline.live import LiveExplorer
        cfg = system("online-boutique")
        rows = workload("frontend")
        for i, e in enumerate(rows, 1):
            e["evidence_id"] = f"E{i}"
        g = EvidenceGraph(rows, cfg)
        unit = dict(unit_id="U1", contract_id="SCA-001", target="frontend", target_kind="service",
                    dimension="scalability", severity="medium", requires=CONTRACTS["SCA-001"]["applicability"]["requires"])
        expected = evaluate(unit, g, cfg, CONTRACTS["SCA-001"])
        other = "COMPLIANT" if expected[0] == "VIOLATED" else "VIOLATED"
        calls = []

        def fake(model, target, contracts, evidence, config, levels, issues=None, previous=None, downstream=()):
            calls.append(issues)
            state = other if len(calls) == 1 else other  # 两轮都坚持自己的结论
            ids = [e["evidence_id"] for e in evidence]
            return dict(checks=[dict(contract_id="SCA-001", state=state, evidence_ids=ids, counter_evidence=[],
                                     basis="x", gaps=[])], level_id=None), []
        with patch.object(review, "online_task", fake):
            r = review.Reviewer(LiveExplorer(g, CONTRACTS), g, CONTRACTS, cfg, "m")
            out, _ = r.review("frontend", "scalability", [unit], [])
        row = out["SCA-001"]
        self.assertEqual(row["model_first_state"], other)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(calls[1]), 1)
        self.assertNotIn("E1", calls[1][0])
        self.assertNotIn("VIOLATED", calls[1][0].upper())
        self.assertNotIn("COMPLIANT", calls[1][0].upper())
        # 第二次仍与第一层不一致，最终仍采用 Judge 的结论
        self.assertEqual(row["state"], other)
        self.assertEqual(row["review"], "unchanged")

    def test_review_no_bounce_when_validator_undecided(self):
        """第一层没有明确结论时不打回，直接采纳 Judge 结论。"""
        from assessment.pipeline import review
        from assessment.pipeline.live import LiveExplorer
        cfg = system("online-boutique")
        rows = [e for e in workload("frontend") if e["kind"] != "replica_count"]
        for i, e in enumerate(rows, 1):
            e["evidence_id"] = f"E{i}"
        g = EvidenceGraph(rows, cfg)
        unit = dict(unit_id="U1", contract_id="SCA-001", target="frontend", target_kind="service",
                    dimension="scalability", severity="medium", requires=CONTRACTS["SCA-001"]["applicability"]["requires"])
        self.assertEqual(evaluate(unit, g, cfg, CONTRACTS["SCA-001"])[0], "INCONCLUSIVE")
        calls = []

        def fake(model, target, contracts, evidence, config, levels, issues=None, previous=None, downstream=()):
            calls.append(issues)
            return dict(checks=[dict(contract_id="SCA-001", state="VIOLATED", evidence_ids=[],
                                     counter_evidence=[], basis="x", gaps=[])], level_id=None), []
        with patch.object(review, "online_task", fake):
            out, _ = review.Reviewer(LiveExplorer(g, CONTRACTS), g, CONTRACTS, cfg, "m").review(
                "frontend", "scalability", [unit], [])
        row = out["SCA-001"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(row["validator_state"], "INCONCLUSIVE")
        self.assertEqual(row["state"], "VIOLATED")
        self.assertEqual(row["review"], "consistent")
