import csv
from collections import Counter
from profiles import encode, save, write_rows
from .compare import metrics


def table(path, data, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        # 在线判定只在部分行附带模型原始结论，列取所有行的并集。
        fields = list(dict.fromkeys(list(fields) + [k for row in data for k in row]))
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in data:
            writer.writerow({k: encode(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def export(folder, records, extras, matches, benchmark_size):
    sid = records[0]["system_id"]
    source = "真实集群证据"
    write_rows(folder / "gt_status.jsonl", records)
    table(folder / "gt_status.csv", records, list(records[0]))
    table(folder / "unmatched_predictions.csv", extras,
          list(extras[0]) if extras else ["contract_id", "target", "predicted_state", "disposition"])
    header = f"# {sid} · {source} · {len(records)} 条 GT\n"
    page = [header, f"状态分布 {dict(Counter(r['score_status'] for r in records))}\n",
            "## 索引\n"]
    for label, field, value in (("误判合规", "false_compliant", True), ("漏检", "comparison", "FN"),
                                ("未知", "predicted_state", "INCONCLUSIVE"),
                                ("未评", "judgement_status", "NOT_EVALUATED"),
                                ("失败", "judgement_status", "ERROR"), ("排除", "comparison", "EXCLUDED")):
        links = [f"[{i}](#gt-{i})" for i, r in enumerate(records, 1) if r[field] == value]
        page.append(f"- {label}（{len(links)}） " + " ".join(links))
    page.extend(["\n## 契约汇总\n", "|契约|对照结果|", "|---|---|"])
    for cid in sorted({r["contract_id"] for r in records}):
        count = Counter(r["comparison"] for r in records if r["contract_id"] == cid)
        page.append(f"|{cid}|{dict(count)}|")
    page.extend(["\n## 逐条结果\n", "|序号|契约|目标|变体|真值|执行|预测|计分|对照|原因|证据|", "|---|" + "---|"*10])
    for r in records:
        i = r["gt_index"]
        state = r["predicted_state"] or "—"
        if r["finding_ref"]:
            state = f"[{state}]({r['finding_ref']})"
        evidence = " ".join(f"[{e}](../../public/evidence.jsonl#L{int(e[1:])})" for e in r["evidence_ids"])
        reason = r["reason"].replace("|", "／").replace("\n", " ")
        page.append(f'|<a id="gt-{i}"></a>{i}|{r["contract_id"]}|{r["target"]}|{r["case_id"] or "—"}|{r["expected_state"]}|'
                    f'{r["judgement_status"]}|{state}|{r["score_status"]}|{r["comparison"]}|{reason}|{evidence}|')
    (folder / "gt_status.md").write_text("\n".join(page)+"\n")
    if not matches:
        raise ValueError("版本或 GT 摘要不匹配，保留明细，拒绝计分")
    groups = {"总计": metrics(records, extras), sid: metrics(records, extras)}
    for dim in sorted({r["dimension"] for r in records + extras}):
        groups[dim] = metrics([r for r in records if r["dimension"] == dim],
                              [r for r in extras if r["dimension"] == dim])
    for mode in groups["总计"].values():
        mode["benchmark_size"] = benchmark_size
        mode["benchmark_fraction"] = round(mode["scored"] / benchmark_size, 4) if benchmark_size else None
    save(folder / "metrics.json", groups)
    total = groups["总计"]["labeled-only"]["scored"]
    baseline = sum(r["gt_review_status"] == "confirmed" and r["expected_state"] != "NOT_APPLICABLE"
                   for r in records)
    lines = [header, f"本轮可评分 {total} 条。本系统全部已确认且适用的标签共 {baseline} 条，同范围完整基准共 {benchmark_size} 条。\n", "[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。\n",
             "|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|", "|---|"+"---|"*11]
    for label, modes in groups.items():
        for mode, m in modes.items():
            values = [m[k] for k in ("scored","tp","fp","fn","precision","recall","f1","false_compliant","coverage_of_gt")]
            note = ("无正例 " if m["no_positives"] else "") + " ".join(m["undefined"])
            lines.append("|" + "|".join(map(str, [label, mode, *values, note])) + "|")
    lines.append("\n备注中的指标分母为零，数值按兼容口径显示为 0。")
    (folder / "metrics.md").write_text("\n".join(lines)+"\n")
