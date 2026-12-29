def score(ids, gates, checks):
    by_id = {c["criterion_id"]: c["verdict"] for c in checks}
    level = None
    # 按量表顺序逐级检查，遇到第一个未通过的门槛就停止。level 始终表示已通过的最高等级。
    for name in ids:
        values = {by_id[k] for k in gates[name]}
        # 同一门槛内明确失败优先，其次是冲突和缺证。首级未通过时没有可保留的等级。
        if "fail" in values:
            return level, "validated" if level else "below_minimum"
        if "conflict" in values:
            return level, "needs_review"
        if "unknown" in values:
            return level, "partially_validated" if level else "insufficient_evidence"
        level = name
    return level, "validated"
