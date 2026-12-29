"""以原始 GT 为左表。排除行不进入任何检测指标分母。"""
from collections import Counter
from profiles import SCOPE

DECIDED = {"VIOLATED", "COMPLIANT"}


def key(row):
    return (row["contract_id"], row["target"], row.get("case_id"))


def unique(records):
    index = {}
    for record in records:
        k = key(record)
        if k in index:
            raise ValueError(f"重复键 {k}")
        index[k] = record
    return index


def compare(gt, predictions, scope, context, matches=True):
    truth = unique(gt)
    pending = unique(predictions)
    for k, p in pending.items():
        if k not in scope or any(p.get(f) != v for f, v in context.items()):
            raise ValueError(f"预测越界 {k}")
        status, state = p["judgement_status"], p["predicted_state"]
        if status == "JUDGED":
            if state not in SCOPE["states"]:
                raise ValueError(state)
        elif status not in ("ERROR", "NOT_EVALUATED") or state is not None:
            raise ValueError(status)
    result = []
    for k, g in truth.items():
        expected, review = g["expected_state"], g["gt_review_status"]
        if expected not in DECIDED | {"NOT_APPLICABLE"} or review not in ("confirmed", "pending_review"):
            raise ValueError(k)
        p = pending.pop(k, {})
        state = p.get("predicted_state")
        if not matches:
            status = "VERSION_MISMATCH"
        elif review == "pending_review":
            status = "PENDING_REVIEW"
        elif k not in scope:
            status = "OUT_OF_SCOPE"
        elif expected == "NOT_APPLICABLE":
            status = "GT_NOT_APPLICABLE"
        else:
            status = "SCORED"
        scored = status == "SCORED"
        outcome = "EXCLUDED"
        if scored:
            if expected == "VIOLATED":
                outcome = "TP" if state == "VIOLATED" else "FN"
            else:
                outcome = {"VIOLATED": "FP", "COMPLIANT": "TN"}.get(state, "UNDECIDED")
        result.append(dict(context | g, case_id=k[2],
            target_kind=k[1].split("/")[0] if "/" in k[1] else "service",
            unit_id=p.get("unit_id"), judgement_status=p.get("judgement_status", "NOT_EVALUATED"),
            predicted_state=state, reason=p.get("reason", "范围外" if k not in scope else "未生成预测"),
            evidence_ids=p.get("evidence_ids", []), scenario_ids=p.get("scenario_ids", []),
            finding_ref=p.get("finding_ref"), score_status=status, comparison=outcome,
            false_compliant=(outcome == "FN" and state == "COMPLIANT") if scored else None,
            covered=state in DECIDED if scored else None,
            na_claim=status == "GT_NOT_APPLICABLE" and state in DECIDED,
            exclusion_reason=None if scored else status))
    extras = [dict(p, disposition="compatible_fp" if matches and p["predicted_state"] == "VIOLATED"
                   else "excluded") for p in pending.values()]
    return result, extras


def metrics(records, extras):
    counts = Counter(r["comparison"] for r in records)
    tp, fn, labeled = counts["TP"], counts["FN"], counts["FP"]
    unlabelled = sum(e["disposition"] == "compatible_fp" for e in extras)
    n = len(records) - counts["EXCLUDED"]
    covered = sum(r["covered"] is True for r in records)
    common = dict(tp=tp, fn=fn, tn=counts["TN"], undecided=counts["UNDECIDED"], scored=n,
                  false_compliant=sum(r["false_compliant"] is True for r in records),
                  na_claims=sum(r["na_claim"] for r in records), unlabelled_claims=unlabelled,
                  missed_by_state=Counter(r["predicted_state"] or r["judgement_status"]
                                          for r in records if r["comparison"] == "FN"),
                  no_positives=not (tp + fn))
    assert n == tp + fn + labeled + common["tn"] + common["undecided"]
    assert common["false_compliant"] <= fn
    tables = {}
    for mode, fp in (("sesora-compatible", labeled + unlabelled), ("labeled-only", labeled)):
        m = dict(common, fp=fp, denominators={}, undefined=[])
        for name, a, b in [("precision", tp, tp+fp), ("recall", tp, tp+fn),
                           ("f1", 2*tp, 2*tp+fp+fn), ("coverage_of_gt", covered, n)]:
            m[name] = round(a/b, 4) if b else 0.0
            m["denominators"][name] = b
            if not b:
                m["undefined"].append(name)
        tables[mode] = m
    return tables
