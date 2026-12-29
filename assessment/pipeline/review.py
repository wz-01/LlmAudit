"""真实证据的任务级评审回路（2026-12-24 方案）。

任务 = 服务 × 维度。最终结论以 Judge（大模型）输出为准，直接用于对照 GT。
第一层 Validator 只提供打回重做的依据，不决定最终结论。

流程：
1. Explorer 为任务内每个契约取证（静态引用、契约声明的证据类型、一跳实验窗口）。
2. Judge 给出每个契约的结论、依据、证据引用与该维度等级。
3. 两种情形打回重做，最多一次：
   a. 第一层 Validator 有明确结论（VIOLATED / COMPLIANT）且与 Judge 结论不一致；
   b. 输出不合规（缺项、重复项、非法状态、引用未提供的证据 ID、等级取值无效等）。
   第一层没有明确结论（RISK_UNCONFIRMED / INCONCLUSIVE）时不以复算为依据打回，直接采纳 Judge 结论。
   打回只告知“可能存在问题”，不指出方向，不列证据。
4. 第二次回答格式合规即为最终结论（即使仍与第一层不一致）；第二次格式仍不合规则退回第一次的合规回答，
   两次都不合规记 ERROR。
"""
from pathlib import Path
import yaml

from assessment.judge import online_task

LEVELS = yaml.safe_load((Path(__file__).resolve().parents[2] / "profiles/levels.yaml").read_text())
DEFINITE = ("VIOLATED", "COMPLIANT")
REVIEW_MESSAGE = "上轮结论与程序复核结果不一致，可能存在问题，请重新核对契约与全部证据，给出完整的新答案。"
FORMAT_MESSAGE = "上轮输出不合规，请按规定的 JSON 格式重新给出完整答案。"

CONTRACT_SEVERITY = {}


def gates(dimension, contracts):
    """本任务适用的等级门槛：只保留本服务适用的契约，空门槛的等级跳过。"""
    policy = LEVELS["dimensions"].get(dimension) or LEVELS["default"]
    out = []
    for level in policy["order"]:
        members = [c for c in contracts if CONTRACT_SEVERITY[c] in policy["gates"][level]]
        if members:
            out.append(dict(level_id=level, contracts=members))
    return out


def states_of(answer):
    out = {}
    for c in (answer or {}).get("checks", []):
        out.setdefault(c.get("contract_id"), c.get("state"))
    return out


class Reviewer:
    def __init__(self, seeker, graph, contracts, cfg, model, budget=None):
        self.seeker, self.g, self.contracts, self.cfg, self.model = seeker, graph, contracts, cfg, model
        self.max_bounce = (budget or LEVELS.get("budget") or {}).get("max_bounce", 1)
        CONTRACT_SEVERITY.update({k: c["severity"] for k, c in contracts.items()})

    def downstream(self, target):
        """与 live.untested 相同的口径：排除受保护服务与基础设施。"""
        protected = set(self.cfg["safety"].get("protected_services", []))
        return sorted(d for d in self.g.downstream(target) if d not in protected and not self.g.props(d)["infra"])

    def prepare(self, unit):
        """Explorer 首轮取证与第一层 Validator 复算（仅作为打回依据）。"""
        from profiles.rules import evaluate
        from .live import expect
        contract = self.contracts[unit["contract_id"]]
        state, reason, used = evaluate(unit, self.g, self.cfg, contract)
        static, evidence, windows = self.seeker.explore(unit, self.cfg)
        exp = expect(unit, static, used, windows, self.g, self.cfg)
        return dict(unit=unit, static=static, evidence=evidence, windows=windows, expected=exp)

    def format_issues(self, prepared, answer, problems, evidence_ids, task_gates):
        """输出合规性：逐契约恰好一项、状态合法、证据 ID 存在、支撑与反证不重复、等级取值有效。"""
        issues = list(problems or [])
        if answer is None:
            return issues or ["输出无法解析"]
        seen = {}
        for c in answer.get("checks") or []:
            cid = c.get("contract_id")
            if cid not in prepared:
                issues.append("返回了任务外的契约")
                continue
            seen.setdefault(cid, []).append(c)
        for cid in prepared:
            got = seen.get(cid, [])
            if len(got) != 1:
                issues.append("每个契约必须恰好返回一项")
                continue
            c = got[0]
            refs, counter = c.get("evidence_ids", []), c.get("counter_evidence", [])
            if any(r not in evidence_ids for r in refs + counter):
                issues.append("引用了未提供的证据")
            if set(refs) & set(counter):
                issues.append("支撑证据与反证重复")
        level = answer.get("level_id")
        if level is not None and level not in [g["level_id"] for g in task_gates]:
            issues.append("level_id 取值无效")
        return issues

    def mismatch(self, prepared, answer):
        """第一层有明确结论且与 Judge 结论不一致的契约。第一层未定论时不打回。"""
        states = states_of(answer)
        return sorted(cid for cid, p in prepared.items()
                      if p["expected"][0] in DEFINITE and states.get(cid) != p["expected"][0])

    def review(self, target, dimension, units, log):
        prepared = {u["contract_id"]: self.prepare(u) for u in units}
        task_gates = gates(dimension, list(prepared))
        evidence = {}
        for p in prepared.values():
            evidence.update({e["evidence_id"]: e for e in p["evidence"]})
        evidence_ids = set(evidence)
        ordered = sorted(evidence.values(), key=lambda e: int(e["evidence_id"][1:]))
        ds = self.downstream(target)
        contracts = list(prepared)

        answer1, problems1 = online_task(self.model, target, contracts, ordered, self.cfg,
                                         task_gates, None, None, ds)
        fmt1 = self.format_issues(prepared, answer1, problems1, evidence_ids, task_gates)
        first = states_of(answer1)
        mismatch1 = [] if fmt1 else self.mismatch(prepared, answer1)
        log.append(dict(target=target, dimension=dimension, round=1, format_issues=fmt1,
                        mismatch=mismatch1, states=first, level_id=(answer1 or {}).get("level_id")))
        bounced = bool(fmt1 or mismatch1)
        answer2, fmt2 = None, None
        if bounced and self.max_bounce >= 1:
            message = FORMAT_MESSAGE if fmt1 else REVIEW_MESSAGE
            answer2, problems2 = online_task(self.model, target, contracts, ordered, self.cfg,
                                             task_gates, [message], answer1, ds)
            fmt2 = self.format_issues(prepared, answer2, problems2, evidence_ids, task_gates)
            log.append(dict(target=target, dimension=dimension, round=2, format_issues=fmt2,
                            mismatch=[] if fmt2 else self.mismatch(prepared, answer2),
                            states=states_of(answer2), level_id=(answer2 or {}).get("level_id")))
        # 最终结论以 Judge 输出为准：优先第二次的合规回答，其次第一次的合规回答。
        if answer2 is not None and not fmt2:
            final, used_round = answer2, 2
        elif answer1 is not None and not fmt1:
            final, used_round = answer1, 1
        else:
            final, used_round = None, None
        final_states = states_of(final)
        by_id = {c["contract_id"]: c for c in (final or {}).get("checks", [])}
        level = (final or {}).get("level_id")
        out = {}
        for cid, p in prepared.items():
            state, reason, _ = p["expected"]
            row = dict(validator_state=state, validator_reason=reason, model_first_state=first.get(cid),
                       bounced=bounced, rounds=2 if bounced else 1, final_round=used_round,
                       stop="error" if final is None else ("bounced" if bounced else "complete"))
            if final is None:
                row.update(state=None, reason="模型两轮输出均不合规", evidence_ids=[],
                           counter_evidence=[], gaps=[], model_state=final_states.get(cid),
                           model_reason=None, review="error", changed_from_first=False)
            else:
                c = by_id[cid]
                changed = bounced and c["state"] != first.get(cid)
                row.update(state=c["state"], reason=c["basis"] or c["state"], evidence_ids=c["evidence_ids"],
                           counter_evidence=c["counter_evidence"], gaps=c["gaps"], model_state=c["state"],
                           model_reason=c["basis"], changed_from_first=changed,
                           review="consistent" if not bounced else ("revised" if changed else "unchanged"))
            row.update(level_id=level, judge_level=level)
            out[cid] = row
        return out, evidence
