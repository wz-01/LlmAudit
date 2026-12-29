"""预测封存后由 assess 启动的独立进程。"""
import json
import sys
from pathlib import Path
from profiles import verify, PREDICTIONS, rows, system, fingerprint
from .compare import compare, unique
from .ground_truth import load, benchmark_size
from .export import export


def score(folder):
    verify(folder, PREDICTIONS)
    meta = json.loads((folder / "assessment.json").read_text())
    context = meta["context"]
    config = system(context["system_id"])
    gt, matches = load(context["system_id"], context["system_version"])
    matches &= meta["config_hash"] == fingerprint(config)
    units = unique(rows(folder / "units.jsonl"))
    predictions = rows(folder / "findings.jsonl")
    if any(config["aliases"].get(k[1]) != k[1] for k in units):
        raise ValueError("非规范目标")
    if not set(g["target"] for g in gt) <= set(config["targets"]):
        raise ValueError("真值存在未解析的目标别名")
    records, extras = compare(gt, predictions, units, context, matches)
    print(f"GT 对照 {len(records)}/{len(gt)}", flush=True)
    size = benchmark_size(meta["profile"])
    export(folder, records, extras, matches, size)
    print(folder / "gt_status.md")


if __name__ == "__main__":
    try:
        score(Path(sys.argv[1]))
    except ValueError as exc:
        sys.exit(str(exc))
