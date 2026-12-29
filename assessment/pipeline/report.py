from collections import Counter
from profiles import SCOPE
from .levels import score


def scenario_line(manifest, meta):
    scenarios = manifest["scenarios"]
    if not scenarios:
        return "未注入故障，运行时契约仅有稳态观测。"
    # 场景状态为 EFFECTIVE / INEFFECTIVE / RECOVERY_FAILED / INTERRUPTED。
    bad = [f"{s['scenario_id']}({s['status']})" for s in scenarios if s["status"] != "EFFECTIVE"]
    return (f"已执行 {len(scenarios)} 个 Chaos Mesh 故障场景，生效 {len(scenarios) - len(bad)} 个。"
            "固定计划，不使用实时 Judge 反馈。未生效场景 " + (", ".join(bad) or "无"))


def report(folder, findings, manifest, meta):
    lines = [f"# 系统成熟度（真实集群证据）", "",
             f"{manifest['system_id']} · {meta['profile']} · {meta['provider']} · {meta['mode']}",
             "", scenario_line(manifest, meta),
             "", "|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|", "|---|"+"---|"*10]
    for dim in SCOPE[meta["profile"]]:
        group = [f for f in findings if f["dimension"] == dim]
        counts = Counter(f["predicted_state"] for f in group)
        violations = [f for f in group if f["predicted_state"]=="VIOLATED"]
        runtime = sum(bool(f["scenario_ids"]) for f in violations)
        severity = Counter(f["severity"] for f in violations)
        applicable = len(group) - counts["NOT_APPLICABLE"]
        decided = len(violations) + counts["COMPLIANT"]
        level = None
        policy = SCOPE["levels"].get(dim)
        if policy and applicable and decided / applicable >= policy["min_coverage"]:
            checks = [dict(criterion_id=f["unit_id"], verdict={"VIOLATED":"fail","COMPLIANT":"pass"}.get(
                f["predicted_state"], "unknown")) for f in group]
            level, _ = score(policy["order"], policy["gates"], checks)
        if level is None and any("level_id" in f for f in group):
            # 任务级评审按服务给出等级，这里汇总各服务等级的分布（profiles/levels.yaml）。
            by_service = {f["target"]: f.get("level_id") for f in group if "level_id" in f}
            dist = Counter(v or "未达 baseline" for v in by_service.values())
            level = "，".join(f"{k} {v}" for k, v in sorted(dist.items()))
        values = [dim,len(violations),runtime,counts["COMPLIANT"],counts["RISK_UNCONFIRMED"],
                  counts["INCONCLUSIVE"],counts["NOT_APPLICABLE"],counts[None],f"{decided}/{applicable}",
                  dict(severity),level or "未定级"]
        lines.append("|"+"|".join(map(str,values))+"|")
    (folder / "report.md").write_text("\n".join(lines)+"\n")
