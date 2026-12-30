"""在线判定流水线：Initiator → Explorer → Judge → Validator 复核 → Report → 独立计分。

预测阶段只读取 public 封存证据；封存预测之后才创建独立计分子进程。
"""
import hashlib
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from uuid import uuid4

from profiles import RUNS, PREDICTIONS, CONTRACTS, identifier, save, write_rows, seal, digest
from profiles.evidence import EvidenceGraph
from profiles.rules import evaluate
from assessment.judge import PROMPT_TASK, PROMPT_TASK_REVIEW, USAGE, KINDS, endpoint
from .initiator import initiate, units
from .live import LiveExplorer
from .report import report
from .review import Reviewer
from .review_loop import Reviewer as LoopReviewer

JUDGE_MODES = ("task-judge-bounce", "task-review")


def assess(run_id, profile, online_model, assessment_id, static_only=False, judge_mode="task-judge-bounce"):
    if judge_mode not in JUDGE_MODES:
        raise ValueError(f"未知 judge_mode {judge_mode}")
    run = RUNS / identifier(run_id)
    manifest, cfg, data = initiate(run / "public")
    if manifest["backend"] != "live":
        raise ValueError("仅支持真实集群封存的证据（backend=live）")
    llm_url, _, custom = endpoint()
    if not custom and not os.getenv("DEEPSEEK_API_KEY"):
        raise ValueError("在线判定需要环境变量 DEEPSEEK_API_KEY（或设 CHAOSAUDIT_LLM_BASE_URL 使用本地端点）")
    aid = identifier(assessment_id or uuid4().hex[:12])
    folder = run / "assessments" / aid
    folder.mkdir(parents=True)
    context = dict(run_id=run_id, assessment_id=aid, system_id=manifest["system_id"],
                   system_version=manifest["system_version"])
    meta = dict(context=context, suite=manifest["suite"], profile=profile,
                provider="local-vllm" if custom else "deepseek", llm_endpoint=llm_url,
                config_hash=manifest["config_hash"], public_hash=digest(run / "public/seal.json"),
                model=online_model, prompt_hash=hashlib.sha256(
                    (PROMPT_TASK if judge_mode == "task-judge-bounce" else PROMPT_TASK_REVIEW).encode()).hexdigest(),
                judge_mode=judge_mode, mode="static" if static_only else "combined", backend="live")
    save(folder / "assessment.json", meta)
    tasks = list(units(cfg, profile, manifest["suite"]))
    write_rows(folder / "units.jsonl", tasks)
    graph = EvidenceGraph(data, cfg, static_only)
    seeker = LiveExplorer(graph, CONTRACTS)
    USAGE.clear()
    KINDS.clear()
    KINDS.update(e["kind"] for e in data)

    # 任务粒度：服务 × 维度。最终结论以 Judge 输出为准，第一层 Validator 仅作打回依据。
    reviewer = (Reviewer if judge_mode == "task-judge-bounce" else LoopReviewer)(
        seeker, graph, CONTRACTS, cfg, online_model)
    reviewed, review_log = {}, []
    groups = defaultdict(list)
    for unit in tasks:
        state, reason, _ = evaluate(unit, graph, cfg, CONTRACTS[unit["contract_id"]])
        if state == "NOT_APPLICABLE":
            reviewed[unit["unit_id"]] = dict(state=state, reason=reason, evidence_ids=[], counter_evidence=[],
                                             gaps=[], review="not_applicable")
        else:
            groups[(unit["target"], unit["dimension"])].append(unit)

    def run_task(key, group):
        log = []
        try:
            rows, _ = reviewer.review(key[0], key[1], group, log)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            rows = {u["contract_id"]: None for u in group}
            log.append(dict(target=key[0], dimension=key[1], error=type(exc).__name__ + " " + str(exc)[:80]))
        return key, group, rows, log

    # 任务之间相互独立，并发调用；结果按任务完成顺序写入日志，最终按单元顺序写出。
    with ThreadPoolExecutor(max_workers=int(os.getenv("CHAOSAUDIT_JUDGE_WORKERS", "8"))) as pool:
        futures = [pool.submit(run_task, k, g) for k, g in groups.items()]
        for n, fut in enumerate(as_completed(futures), 1):
            (target, dimension), group, rows, log = fut.result()
            review_log.extend(log)
            for u in group:
                reviewed[u["unit_id"]] = rows[u["contract_id"]]
            print(f"[任务 {n}/{len(groups)}] {target} · {dimension} · {len(group)} 个契约 · "
                  f"{(rows[group[0]['contract_id']] or {}).get('stop', 'error')}", flush=True)

    history, results = [], []
    for i, unit in enumerate(tasks, 1):
        static, evidence, windows = seeker.explore(unit, cfg)
        finding = dict(context | unit, finding_ref=f"findings.jsonl#L{i}",
                       scenario_ids=sorted({e["scenario_id"] for e in evidence
                                            if e["kind"] in ("metrics", "experiment_window")}))
        row = reviewed.get(unit["unit_id"])
        if row is None:
            finding.update(predicted_state=None, judgement_status="ERROR", evidence_ids=[],
                           reason="任务级 Judge 调用异常")
        else:
            row = dict(row)
            state = row.pop("state")
            finding.update(predicted_state=state, judgement_status="JUDGED" if state else "ERROR", **row)
            if state:
                ids = set(finding["evidence_ids"])
                finding["scenario_ids"] = sorted({e["scenario_id"] for e in evidence if e["evidence_id"] in ids
                                                  and e["kind"] == "experiment_window"})
        history.append(dict(unit_id=unit["unit_id"], status=finding["judgement_status"],
                            state=finding["predicted_state"], evidence_ids=finding["evidence_ids"]))
        results.append(finding)
        print(f"[{i}/{len(tasks)}] {unit['contract_id']} {unit['target']} {finding['scenario_ids']} "
              f"{finding['predicted_state'] or 'ERROR'}", flush=True)

    if USAGE:
        meta["usage"] = dict(calls=len(USAGE), prompt_tokens=sum(u.get("prompt_tokens", 0) for u in USAGE),
                             completion_tokens=sum(u.get("completion_tokens", 0) for u in USAGE))
        save(folder / "usage.json", meta["usage"])
    if review_log:
        write_rows(folder / "review.jsonl", review_log)
    write_rows(folder / "findings.jsonl", results)
    save(folder / "exploration.json", seeker.exploration)
    write_rows(folder / "history.jsonl", history)
    report(folder, results, manifest, meta)
    seal(folder, PREDICTIONS)
    # 计分子进程不继承模型密钥与 kubeconfig。
    subprocess.run([sys.executable, "-m", "assessment.scoring", str(folder)], check=True,
                   env={k: v for k, v in os.environ.items()
                        if k not in ("DEEPSEEK_API_KEY", "CHAOSAUDIT_LLM_API_KEY", "KUBECONFIG")})
    return folder
