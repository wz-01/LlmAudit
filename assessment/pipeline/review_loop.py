"""复核回路（deepseek-review 版，2026-12-22 方案）：Validator 复算为准。

任务 = 服务 × 维度。流程：
1. Explorer 首轮取证；Validator 复算每个契约的状态与支撑证据（live.expect）。
2. Judge 给出该维度每个契约的结论与等级。
3. 复核：契约恰好一项、证据 ID 存在、支撑与反证不重复；结论须与复算一致（RISK_UNCONFIRMED 与
   INCONCLUSIVE 视为同类缺证）；违约须引用至少一条违约证据，合规须引用全部支撑证据。
   issues 只指出不成立之处与应核对的证据 ID，不透露复算结论。
4. 有 issues 交回 Judge 修正（max_repair），已通过的契约锁定，后续只复核仍有问题的契约。
5. 双方均缺证的契约由 Explorer 补证（本服务其余证据、以本服务为故障或观测对象的全部窗口，
   max_reexplore）；补证后仍未通过则退回补证前结论。
6. 预算用尽仍未通过的契约记 INCONCLUSIVE（review=rejected），保留 issues、停止原因与轮数。
   每个契约另存模型首轮独立结论 model_first_state。
"""
from pathlib import Path
import yaml

from assessment.judge import online_task, PROMPT_TASK_REVIEW

LEVELS = yaml.safe_load((Path(__file__).resolve().parents[2] / "profiles/levels.yaml").read_text())
DEFINITE = ("VIOLATED", "COMPLIANT")
UNDECIDED = ("RISK_UNCONFIRMED", "INCONCLUSIVE")


def states_of(answer):
    out = {}
    for c in (answer or {}).get("checks", []):
        out.setdefault(c.get("contract_id"), c.get("state"))
    return out


class Reviewer:
    def __init__(self, seeker, graph, contracts, cfg, model, budget=None):
        self.seeker, self.g, self.contracts, self.cfg, self.model = seeker, graph, contracts, cfg, model
        b = budget or LEVELS.get("budget") or {}
        self.max_repair = b.get("max_repair", 2)
        self.max_reexplore = b.get("max_reexplore", 1)
        self.severity = {k: c["severity"] for k, c in contracts.items()}

    def gates(self, dimension, contracts):
        """本任务适用的等级门槛：只保留本服务适用的契约，空门槛的等级跳过。"""
        policy = LEVELS["dimensions"].get(dimension) or LEVELS["default"]
        out = []
        for level in policy["order"]:
            members = [c for c in contracts if self.severity[c] in policy["gates"][level]]
            if members:
                out.append(dict(level_id=level, contracts=members))
        return out

    def level_of(self, dimension, contracts, states):
        """按门槛独立复算等级：某级 gates 中的契约全部 COMPLIANT 才达到该级。"""
        level = None
        for gate in self.gates(dimension, contracts):
            if all(states.get(c) == "COMPLIANT" for c in gate["contracts"]):
                level = gate["level_id"]
            else:
                break
        return level

    def downstream(self, target):
        """与 live.untested 相同的口径：排除受保护服务与基础设施。"""
        protected = set(self.cfg["safety"].get("protected_services", []))
        return sorted(d for d in self.g.downstream(target) if d not in protected and not self.g.props(d)["infra"])

    def prepare(self, unit):
        """Explorer 首轮取证与 Validator 复算。"""
        from profiles.rules import evaluate
        from .live import expect
        contract = self.contracts[unit["contract_id"]]
        state, reason, used = evaluate(unit, self.g, self.cfg, contract)
        static, evidence, windows = self.seeker.explore(unit, self.cfg)
        exp = expect(unit, static, used, windows, self.g, self.cfg)
        return dict(unit=unit, static=static, evidence=evidence, windows=windows, expected=exp)

    def expanded(self, target, base):
        """补证证据：本服务其余证据，以及以本服务为故障或观测对象的全部实验窗口。"""
        seen = {e["evidence_id"] for e in base}
        out = list(base)
        for e in self.g.items:
            if e["evidence_id"] in seen:
                continue
            if e["subject"] == target or (
                    e["kind"] == "experiment_window"
                    and target in (e["value"].get("fault_target"), e["value"].get("observe_target"))):
                out.append(e)
                seen.add(e["evidence_id"])
        return sorted(out, key=lambda e: int(e["evidence_id"][1:]))

    def check_issues(self, cid, check, expected, evidence_ids):
        """单个契约的复核：格式引用与结论复算。返回问题描述列表。"""
        issues = []
        state = check.get("state")
        refs = check.get("evidence_ids") or []
        counter = check.get("counter_evidence") or []
        unknown = [r for r in refs + counter if r not in evidence_ids]
        if unknown:
            issues.append(f"{cid}: 引用了未提供的证据 {unknown}")
        overlap = [r for r in refs if r in set(counter)]
        if overlap:
            issues.append(f"{cid}: 支撑证据与反证重复 {overlap}")
        vstate, _, support = expected
        support = list(support)
        if vstate in DEFINITE:
            if state != vstate:
                issues.append(f"{cid}: 结论 {state} 与全部事实复算不符，请重新核对证据 {support}")
            elif state == "COMPLIANT":
                missing = [s for s in support if s not in refs]
                if missing:
                    issues.append(f"{cid}: 合规结论需引用全部相关证据，缺少 {missing}")
            elif state == "VIOLATED" and support and not any(s in refs for s in support):
                issues.append(f"{cid}: 违约结论需引用至少一条违约证据 {support}")
        elif state in DEFINITE:
            issues.append(f"{cid}: 结论 {state} 不被现有事实支撑（未生效、样本不足或缺少契约所需证据），请复核")
        return issues

    def verify(self, scope, checks, prepared, evidence_ids, problems, answer, task_gates):
        """复核本轮要求的契约，返回 issues 字典（cid -> 问题描述）；格式问题归入 '*'。"""
        issues = {}
        if answer is None:
            return {"*": "；".join(problems) if problems else "输出无法解析"}
        if problems:
            issues["*"] = "；".join(problems)
        for cid in scope:
            got = checks.get(cid, [])
            if len(got) != 1:
                issues[cid] = f"{cid}: 必须恰好返回一项，实际 {len(got)} 项"
                continue
            found = self.check_issues(cid, got[0], prepared[cid]["expected"], evidence_ids)
            if found:
                issues[cid] = "；".join(found)
        return issues

    def level_issue(self, answer, checks, scope, task_gates):
        if answer is None:
            return None
        extras = sorted(cid for cid in checks if cid not in scope)
        if extras:
            return f"返回了任务外的契约 {extras}"
        level = answer.get("level_id")
        if level is not None and level not in [g["level_id"] for g in task_gates]:
            return "level_id 取值无效"
        return None

    def review(self, target, dimension, units, log):
        prepared = {u["contract_id"]: self.prepare(u) for u in units}
        order = [u["contract_id"] for u in units]
        task_gates = self.gates(dimension, order)
        base_by_id = {}
        for p in prepared.values():
            base_by_id.update({e["evidence_id"]: e for e in p["evidence"]})
        base = sorted(base_by_id.values(), key=lambda e: int(e["evidence_id"][1:]))
        evidence_ids = set(base_by_id)
        expanded = None
        ds = self.downstream(target)

        answers, first_states, issues, pre_reexplore = {}, {}, {}, {}
        scope, evidence, prev_answer = list(order), base, None
        repair = reexplore = rnd = 0
        stop = "complete"
        while True:
            rnd += 1
            messages = ([issues[c] for c in scope if c in issues]
                        + ([issues["*"]] if "*" in issues else [])) or None
            answer, problems = online_task(self.model, target, scope, evidence, self.cfg, task_gates,
                                           messages, prev_answer, ds, prompt=PROMPT_TASK_REVIEW)
            states = states_of(answer)
            if rnd == 1:
                first_states = dict(states)
            checks = {}
            for c in (answer or {}).get("checks", []):
                checks.setdefault(c.get("contract_id"), []).append(c)
            for cid in scope:
                if cid in checks:
                    answers[cid] = checks[cid][0]
            issues = self.verify(scope, checks, prepared, evidence_ids, problems, answer, task_gates)
            log.append(dict(target=target, dimension=dimension, round=rnd, contracts=list(scope),
                            issues=dict(issues), level_issue=self.level_issue(answer, checks, scope, task_gates),
                            states=states))
            prev_answer = answer
            if issues:
                if repair < self.max_repair:
                    repair += 1
                    scope = [c for c in order if c in issues] or list(scope)
                    continue
                # 补证后仍未通过：退回补证前结论。
                for cid in list(issues):
                    if cid in pre_reexplore and pre_reexplore[cid] is not None:
                        answers[cid] = pre_reexplore[cid]
                        issues.pop(cid)
                if "*" in issues:
                    for cid in scope:
                        issues.setdefault(cid, issues["*"])
                    issues.pop("*")
                stop = "budget"
                break
            if reexplore < self.max_reexplore:
                candidates = [c for c in order
                              if (answers.get(c) or {}).get("state") in UNDECIDED
                              and prepared[c]["expected"][0] in UNDECIDED]
                if candidates:
                    reexplore += 1
                    pre_reexplore = {c: answers.get(c) for c in candidates}
                    scope = candidates
                    if expanded is None:
                        expanded = self.expanded(target, base)
                    evidence = expanded
                    continue
            stop = "budget" if reexplore else "complete"
            break

        final = {c: ("INCONCLUSIVE" if c in issues else (answers.get(c) or {}).get("state")) for c in order}
        level = self.level_of(dimension, order, final)
        judge_level = (prev_answer or {}).get("level_id")
        out = {}
        for cid in order:
            vstate, vreason, _ = prepared[cid]["expected"]
            c = answers.get(cid) or {}
            row = dict(validator_state=vstate, validator_reason=vreason,
                       model_first_state=first_states.get(cid), model_state=c.get("state"),
                       model_reason=c.get("basis"), repairs=repair, reexplore=reexplore,
                       rounds=rnd, stop=stop, level_id=level, judge_level=judge_level)
            if cid in issues:
                msg = issues[cid]
                row.update(state="INCONCLUSIVE", reason="复核未通过：" + msg, evidence_ids=[],
                           counter_evidence=[], gaps=[msg], review="rejected")
            else:
                row.update(state=c.get("state"), reason=c.get("basis") or c.get("state"),
                           evidence_ids=c.get("evidence_ids") or [], counter_evidence=c.get("counter_evidence") or [],
                           gaps=c.get("gaps") or [], review="accepted")
            out[cid] = row
        return out, base_by_id
