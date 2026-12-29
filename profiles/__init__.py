"""两端共享的公开契约与文件格式。"""
import hashlib
import json
import os
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent
SYSTEMS = yaml.safe_load((ROOT.parent / "benchmarks/systems.yaml").read_text())
CONTRACTS = yaml.safe_load((ROOT / "contracts.yaml").read_text())
SCOPE = yaml.safe_load((ROOT / "scope.yaml").read_text())
RUNS = Path(os.environ.get("CHAOSAUDIT_RUNS", "runs")).resolve()


def identifier(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", value):
        raise ValueError("无效 ID")
    return value


def system(sid):
    meta = SYSTEMS[sid]
    config = yaml.safe_load((ROOT / f"{sid}.yaml").read_text()) | meta
    targets = set(config["service_mapping"]) | set(config["stateful_services"])
    targets.update(meta.get("additional_targets", []))
    targets.update(["namespace/" + config["namespace"], "repo/" + meta["repo"]])
    aliases = {t: t for t in targets}
    for name, attrs in config["service_mapping"].items():
        for key in ("deployment", "otel_name"):
            alias = attrs.get(key)
            if alias and aliases.setdefault(alias, name) != name:
                raise ValueError(f"别名冲突 {alias}")
    config.update(targets=sorted(targets), aliases=aliases)
    return config


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(config):
    return hashlib.sha256(encode([config, CONTRACTS, SCOPE]).encode()).hexdigest()


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encode(data) + "\n")
    tmp.replace(path)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_rows(path, data):
    path.write_text("".join(encode(x) + "\n" for x in data))


def seal(folder, names):
    save(folder / "seal.json", {n: digest(folder / n) for n in names})


def verify(folder, names):
    if json.loads((folder / "seal.json").read_text()) != {n: digest(folder / n) for n in names}:
        raise ValueError(f"封存摘要不匹配 {folder}")


PUBLIC = ("manifest.json", "evidence.jsonl")
PREDICTIONS = ("units.jsonl", "findings.jsonl", "assessment.json")

