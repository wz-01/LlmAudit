"""单样本复核回路试跑：只取一个（服务 × 维度）任务，走 task-review 回路。

用法：
  python tools/run_single_task.py --run ob-live-1 \
      --target namespace/online-boutique --dimension deployability \
      --model /Users/wz/models/Qwen3.8-27B-4bit --mode stub \
      --out runs/ob-live-1/samples/namespace__deployability

stub 模式用桩函数模拟模型回答，不访问任何模型服务，用来确认 Validator 的
issues（含证据 ID）是否按预期回传；real 模式走真实 online_task（默认本地端点
由 CHAOSAUDIT_LLM_BASE_URL 决定）。
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from profiles import CONTRACTS, identifier, write_rows  # noqa: E402
from profiles.evidence import EvidenceGraph  # noqa: E402
from assessment.pipeline import review_loop  # noqa: E402
from assessment.pipeline.initiator import initiate, units  # noqa: E402
from assessment.pipeline.live import LiveExplorer  # noqa: E402


def stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Logger:
    def __init__(self, path):
        self.path = path
        self.lines = []

    def __call__(self, message):
        line = f"[{stamp()}] {message}"
        self.lines.append(line)
        print(line, flush=True)

    def save(self):
        self.path.write_text("\n".join(self.lines) + "\n")


def make_stub(expected):
    """构造确定性桩：首轮给错结论/漏引证据，后续修正；缺证契约补证轮给无依据结论。"""
    attempts = defaultdict(int)

    def fake(model, target, contracts, evidence, config, levels, issues=None, previous=None,
             downstream=(), prompt=None):
        checks = []
        for cid in contracts:
            state, _, support = expected[cid]
            n = attempts[cid]
            attempts[cid] += 1
            if n == 0:
                if state == "VIOLATED":
                    answer, refs = "COMPLIANT", list(support)
                elif state == "COMPLIANT":
                    answer, refs = "COMPLIANT", []
                else:
                    answer, refs = "INCONCLUSIVE", []
            elif state not in ("VIOLATED", "COMPLIANT") and n == 1:
                answer, refs = "COMPLIANT", []
            else:
                answer, refs = state, list(support)
            checks.append(dict(contract_id=cid, state=answer, evidence_ids=refs, counter_evidence=[],
                               basis="stub", gaps=[]))
        return dict(checks=checks, level_id=None, summary="stub"), []

    return fake


def build_parser():
    parser = argparse.ArgumentParser(description="单样本 task-review 复核回路试跑")
    parser.add_argument("--run", dest="run_id", required=True, help="运行 ID，如 ob-live-1")
    parser.add_argument("--profile", default="five-v1")
    parser.add_argument("--target", required=True)
    parser.add_argument("--dimension", required=True)
    parser.add_argument("--model", required=True, help="模型名或本地模型路径")
    parser.add_argument("--mode", choices=("stub", "real"), default="stub")
    parser.add_argument("--out", required=True, help="输出目录（不存在时创建）")
    parser.add_argument("--runs-dir", default=str(ROOT / "runs"), help="runs 目录，默认仓库下 runs/")
    return parser


def main():
    args = build_parser().parse_args()
    run_dir = Path(args.runs_dir) / identifier(args.run_id)
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"输出目录已存在，请换一个 --out：{out}")
    out.mkdir(parents=True)
    log = Logger(out / "run.log")
    log(f"start run={args.run_id} target={args.target} dimension={args.dimension} "
        f"model={args.model} mode={args.mode}")

    manifest, cfg, data = initiate(run_dir / "public")
    graph = EvidenceGraph(data, cfg)
    seeker = LiveExplorer(graph, CONTRACTS)
    group = [u for u in units(cfg, args.profile, manifest["suite"])
             if u["target"] == args.target and u["dimension"] == args.dimension]
    if not group:
        raise SystemExit(f"未找到任务 {args.target} × {args.dimension}")
    log(f"contracts={len(group)}: {[u['contract_id'] for u in group]}")

    reviewer = review_loop.Reviewer(seeker, graph, CONTRACTS, cfg, args.model)
    prepared = {u["contract_id"]: reviewer.prepare(u) for u in group}
    expected = {cid: p["expected"] for cid, p in prepared.items()}
    sample = dict(run_id=args.run_id, system_id=manifest["system_id"],
                  system_version=manifest["system_version"], target=args.target,
                  dimension=args.dimension, profile=args.profile, model=args.model,
                  mode=args.mode, judge_mode="task-review",
                  contracts=[dict(contract_id=u["contract_id"], severity=u["severity"],
                                  expected_state=expected[u["contract_id"]][0],
                                  expected_reason=expected[u["contract_id"]][1],
                                  support_evidence=expected[u["contract_id"]][2]) for u in group])
    (out / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n")

    review_log = []
    if args.mode == "stub":
        with patch.object(review_loop, "online_task", make_stub(expected)):
            rows, _ = reviewer.review(args.target, args.dimension, group, review_log)
    else:
        rows, _ = reviewer.review(args.target, args.dimension, group, review_log)

    for entry in review_log:
        log(f"round={entry.get('round')} contracts={entry.get('contracts')} "
            f"issues={json.dumps(entry.get('issues'), ensure_ascii=False)} "
            f"level_issue={entry.get('level_issue')}")
    write_rows(out / "review.jsonl", review_log)

    findings = []
    for i, u in enumerate(group, 1):
        row = dict(rows[u["contract_id"]])
        state = row.pop("state")
        finding = dict(run_id=args.run_id, assessment_id=out.name, system_id=manifest["system_id"],
                       system_version=manifest["system_version"], unit_id=u["unit_id"],
                       contract_id=u["contract_id"], target=u["target"], target_kind=u["target_kind"],
                       dimension=u["dimension"], severity=u["severity"], requires=u["requires"],
                       finding_ref=f"findings.jsonl#L{i}",
                       scenario_ids=sorted({e["scenario_id"] for e in prepared[u["contract_id"]]["evidence"]
                                            if e["kind"] in ("metrics", "experiment_window")}),
                       predicted_state=state, judgement_status="JUDGED" if state else "ERROR", **row)
        if state:
            ids = set(finding["evidence_ids"])
            finding["scenario_ids"] = sorted({e["scenario_id"] for e in prepared[u["contract_id"]]["evidence"]
                                              if e["evidence_id"] in ids and e["kind"] == "experiment_window"})
        findings.append(finding)
    write_rows(out / "findings.jsonl", findings)
    log(f"done rounds={max((e.get('round', 0) for e in review_log), default=0)} "
        f"reviews={sorted({f['review'] for f in findings})} "
        f"repairs={sorted({f['repairs'] for f in findings})} "
        f"reexplore={sorted({f['reexplore'] for f in findings})}")
    log.save()


if __name__ == "__main__":
    main()
