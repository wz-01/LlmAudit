"""deepseek-review 复核回路的离线测试：Judge 以桩函数代替，不连接 DeepSeek。"""
from unittest import TestCase
from unittest.mock import patch

from profiles import system, CONTRACTS
from profiles.evidence import EvidenceGraph
from assessment.pipeline import review_loop
from assessment.pipeline.live import LiveExplorer
from tests.test_live import workload


def setup(evidence_kinds=None):
    cfg = system("online-boutique")
    rows = workload("frontend")
    if evidence_kinds is not None:
        rows = [e for e in rows if e["kind"] in evidence_kinds]
    for i, e in enumerate(rows, 1):
        e["evidence_id"] = f"E{i}"
    g = EvidenceGraph(rows, cfg)
    return cfg, g


def unit(cid, target="frontend"):
    c = CONTRACTS[cid]
    return dict(unit_id="U1", contract_id=cid, target=target, target_kind="service",
                dimension=c["dimension"], severity=c["severity"],
                requires=c["applicability"]["requires"])


def check(cid, state, refs=(), counter=(), basis="b", gaps=()):
    return dict(contract_id=cid, state=state, evidence_ids=list(refs), counter_evidence=list(counter),
                basis=basis, gaps=list(gaps))


def answer(checks, level=None):
    return dict(checks=checks, level_id=level, summary="s")


class ReviewLoop(TestCase):
    def run_task(self, cfg, g, units, replies):
        calls = []

        def fake(model, target, contracts, evidence, config, levels, issues=None, previous=None,
                 downstream=(), prompt=None):
            calls.append(dict(contracts=list(contracts), evidence=list(evidence), issues=issues,
                              previous=previous, prompt=prompt))
            reply = replies[min(len(calls) - 1, len(replies) - 1)]
            return reply, []

        log = []
        with patch.object(review_loop, "online_task", fake):
            r = review_loop.Reviewer(LiveExplorer(g, CONTRACTS), g, CONTRACTS, cfg, "m")
            out, _ = r.review("frontend", units[0]["dimension"], units, log)
        return out, log, calls

    def test_round_one_pass_complete(self):
        cfg, g = setup()
        out, log, calls = self.run_task(cfg, g, [unit("SCA-002")], [answer([check("SCA-002", "COMPLIANT", ["E4"])])])
        row = out["SCA-002"]
        self.assertEqual(row["validator_state"], "COMPLIANT")
        self.assertEqual(row["model_first_state"], "COMPLIANT")
        self.assertEqual(row["model_state"], "COMPLIANT")
        self.assertEqual(row["state"], "COMPLIANT")
        self.assertEqual(row["review"], "accepted")
        self.assertEqual((row["repairs"], row["reexplore"], row["rounds"], row["stop"]), (0, 0, 1, "complete"))
        self.assertEqual(row["level_id"], "advanced")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["prompt"], review_loop.PROMPT_TASK_REVIEW)
        self.assertEqual(log[0]["issues"], {})

    def test_repair_feedback_and_lock(self):
        cfg, g = setup()
        replies = [
            answer([check("SCA-001", "COMPLIANT", ["E1"])]),
            answer([check("SCA-001", "VIOLATED", ["E1"])]),
        ]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-001")], replies)
        row = out["SCA-001"]
        self.assertEqual(len(calls), 2)
        msg = calls[1]["issues"][0]
        self.assertEqual(msg, "SCA-001: 结论 COMPLIANT 与全部事实复算不符，请重新核对证据 ['E1']")
        self.assertIsNotNone(calls[1]["previous"])
        self.assertEqual(log[0]["issues"]["SCA-001"], msg)
        self.assertEqual((row["repairs"], row["rounds"], row["stop"]), (1, 2, "complete"))
        self.assertEqual(row["state"], "VIOLATED")
        self.assertEqual(row["review"], "accepted")
        self.assertEqual(row["model_first_state"], "COMPLIANT")

    def test_repair_budget_exhausted_rejected(self):
        cfg, g = setup()
        replies = [answer([check("SCA-001", "COMPLIANT", ["E1"])])]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-001")], replies)
        row = out["SCA-001"]
        self.assertEqual(len(calls), 3)
        self.assertEqual((row["repairs"], row["reexplore"], row["rounds"], row["stop"]), (2, 0, 3, "budget"))
        self.assertEqual(row["state"], "INCONCLUSIVE")
        self.assertEqual(row["review"], "rejected")
        self.assertEqual(row["model_state"], "COMPLIANT")
        self.assertTrue(row["reason"].startswith("复核未通过：SCA-001: 结论 COMPLIANT"))
        self.assertEqual(row["gaps"], [row["reason"][len("复核未通过："):]])
        self.assertEqual(row["evidence_ids"], [])
        self.assertEqual(row["model_first_state"], "COMPLIANT")

    def test_reexplore_then_repair(self):
        cfg, g = setup()
        replies = [
            answer([check("SCA-004", "INCONCLUSIVE", [])]),
            answer([check("SCA-004", "COMPLIANT", ["E1"])]),
            answer([check("SCA-004", "INCONCLUSIVE", [])]),
        ]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-004")], replies)
        row = out["SCA-004"]
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[1]["contracts"], ["SCA-004"])
        self.assertGreater(len(calls[1]["evidence"]), len(calls[0]["evidence"]))
        self.assertTrue(all(e["subject"] == "frontend" for e in calls[1]["evidence"]))
        self.assertEqual(log[1]["issues"]["SCA-004"],
                         "SCA-004: 结论 COMPLIANT 不被现有事实支撑（未生效、样本不足或缺少契约所需证据），请复核")
        self.assertEqual((row["repairs"], row["reexplore"], row["rounds"], row["stop"]), (1, 1, 3, "budget"))
        self.assertEqual(row["state"], "INCONCLUSIVE")
        self.assertEqual(row["review"], "accepted")
        self.assertEqual(row["model_first_state"], "INCONCLUSIVE")

    def test_reexplore_failure_reverts(self):
        cfg, g = setup()
        replies = [
            answer([check("SCA-004", "INCONCLUSIVE", [])]),
            answer([check("SCA-004", "COMPLIANT", ["E1"])]),
        ]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-004")], replies)
        row = out["SCA-004"]
        self.assertEqual(len(calls), 4)
        self.assertEqual((row["repairs"], row["reexplore"], row["rounds"], row["stop"]), (2, 1, 4, "budget"))
        self.assertEqual(row["state"], "INCONCLUSIVE")
        self.assertEqual(row["model_state"], "INCONCLUSIVE")
        self.assertEqual(row["review"], "accepted")

    def test_format_issues_and_level_issue(self):
        cfg, g = setup()
        replies = [
            answer([check("SCA-002", "COMPLIANT", ["E4"]), check("SCA-002", "COMPLIANT", ["E4"])]),
            answer([check("SCA-002", "COMPLIANT", ["E4"], ["E4"]), check("ARCH-002", "COMPLIANT", ["E1"])]),
            answer([check("SCA-002", "COMPLIANT", ["E4"])]),
        ]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-002")], replies)
        self.assertEqual(log[0]["issues"], {"SCA-002": "SCA-002: 必须恰好返回一项，实际 2 项"})
        self.assertIn("SCA-002: 支撑证据与反证重复 ['E4']", log[1]["issues"]["SCA-002"])
        self.assertEqual(log[1]["level_issue"], "返回了任务外的契约 ['ARCH-002']")
        self.assertEqual(log[2]["issues"], {})
        row = out["SCA-002"]
        self.assertEqual((row["repairs"], row["rounds"], row["stop"]), (2, 3, "complete"))
        self.assertEqual(row["review"], "accepted")

    def test_unknown_evidence_and_missing_support(self):
        cfg, g = setup()
        replies = [
            answer([check("SCA-002", "COMPLIANT", ["E999"])]),
            answer([check("SCA-002", "COMPLIANT", ["E4"])]),
        ]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-002")], replies)
        msg = log[0]["issues"]["SCA-002"]
        self.assertIn("SCA-002: 引用了未提供的证据 ['E999']", msg)
        self.assertIn("SCA-002: 合规结论需引用全部相关证据，缺少 ['E4']", msg)
        self.assertEqual(out["SCA-002"]["review"], "accepted")
        self.assertEqual(out["SCA-002"]["rounds"], 2)

    def test_undecided_validator_rejects_definite_model(self):
        cfg, g = setup()
        replies = [answer([check("SCA-004", "VIOLATED", ["E1"])])]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-004")], replies)
        self.assertEqual(log[0]["issues"]["SCA-004"],
                         "SCA-004: 结论 VIOLATED 不被现有事实支撑（未生效、样本不足或缺少契约所需证据），请复核")
        row = out["SCA-004"]
        self.assertEqual((row["repairs"], row["rounds"], row["stop"], row["review"]), (2, 3, "budget", "rejected"))
        self.assertEqual(row["state"], "INCONCLUSIVE")

    def test_level_recomputed_and_judge_level(self):
        cfg, g = setup()
        replies = [answer([check("SCA-002", "COMPLIANT", ["E4"])], level="baseline")]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-002")], replies)
        row = out["SCA-002"]
        self.assertEqual(row["level_id"], "advanced")
        self.assertEqual(row["judge_level"], "baseline")

    def test_unparseable_answer_keeps_scope(self):
        cfg, g = setup()
        replies = [None, answer([check("SCA-002", "COMPLIANT", ["E4"])])]
        out, log, calls = self.run_task(cfg, g, [unit("SCA-002")], replies)
        self.assertEqual(log[0]["issues"], {"*": "输出无法解析"})
        self.assertEqual(calls[1]["contracts"], ["SCA-002"])
        self.assertEqual(out["SCA-002"]["review"], "accepted")

    def test_modes_and_cli(self):
        from assessment.pipeline import JUDGE_MODES
        from assessment.judge import PROMPT_TASK, PROMPT_TASK_REVIEW
        from cli.__main__ import build_parser
        self.assertEqual(JUDGE_MODES, ("task-judge-bounce", "task-review"))
        self.assertNotEqual(PROMPT_TASK, PROMPT_TASK_REVIEW)
        args = build_parser().parse_args(["assess", "--run", "r1", "--judge-mode", "task-review"])
        self.assertEqual(args.judge_mode, "task-review")
        args = build_parser().parse_args(["assess", "--run", "r1"])
        self.assertEqual(args.judge_mode, "task-review")
        args = build_parser().parse_args(["assess", "--run", "r1", "--judge-mode", "task-judge-bounce"])
        self.assertEqual(args.judge_mode, "task-judge-bounce")
