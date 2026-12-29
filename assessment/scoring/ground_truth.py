"""私有基准读取器，保留未审核记录与原始顺序。"""
from pathlib import Path
import yaml
from profiles import CONTRACTS, digest

PRIVATE = Path(__file__).resolve().parents[2] / "benchmarks/private"


def accepted(sid, version):
    """真实集群版本需由维护者在 live_versions.yaml 中显式登记，默认不与冻结 GT 对齐。"""
    path = PRIVATE / "live_versions.yaml"
    if not version.startswith("live-") or not path.exists():
        return False
    entries = (yaml.safe_load(path.read_text()) or {}).get(sid) or []
    return any(e.get("system_version") == version for e in entries)


def load(sid, version):
    meta = yaml.safe_load((PRIVATE / "index.yaml").read_text())[sid]
    path = PRIVATE / meta["gt_file"]
    entries = yaml.safe_load(path.read_text())
    matches = (meta["system_version"] == version or accepted(sid, version)) and digest(path) == meta["sha256"]
    header = {k: meta[k] for k in ("gt_file", "gt_version")}
    for i, entry in enumerate(entries, 1):
        entry.update(header, gt_index=i, gt_review_status=entry.pop("status"),
                     dimension=CONTRACTS[entry["contract_id"]]["dimension"])
    return entries, matches


def benchmark_size(profile):
    """仅用于说明本轮占全基准的比例，各轮检测指标仍取本轮分母。"""
    index = yaml.safe_load((PRIVATE / "index.yaml").read_text())
    return sum(meta["scorable"][profile] for meta in index.values())
