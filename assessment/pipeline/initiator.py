"""公开系统清单决定评估范围，缺少观测的单元仍然保留。"""
import json
from profiles import CONTRACTS, SCOPE, PUBLIC, system, fingerprint, verify, rows


def initiate(public):
    verify(public, PUBLIC)
    manifest = json.loads((public / "manifest.json").read_text())
    cfg = system(manifest["system_id"])
    data = rows(public / "evidence.jsonl")
    ids = [e["evidence_id"] for e in data]
    if (manifest["backend"] != "live" or manifest["schema_version"] != 2 or not manifest["sealed"]
            or manifest["config_hash"] != fingerprint(cfg)
            or manifest["run_id"] != public.parent.name
            or manifest["namespace"] != cfg["namespace"] or manifest["targets"] != cfg["targets"]
            or ids != manifest["evidence_ids"] or len(ids) != len(set(ids))):
        raise ValueError("清单、配置或证据索引不匹配")
    return manifest, cfg, data


def units(config, profile, suite="pilot-v1"):
    index = 0
    for cid, contract in CONTRACTS.items():
        if contract["dimension"] not in SCOPE[profile]:
            continue
        for target in config["targets"]:
            kind = target.split("/")[0] if "/" in target else "service"
            if kind == "namespace" and contract.get("static_check") != "workload_standards":
                continue
            if kind == "repo" and contract["dimension"] != "traceability":
                continue
            if kind == "service" and contract["dimension"] == "traceability" and cid != "SCM-006":
                continue
            index += 1
            yield dict(unit_id=f"U{index}", contract_id=cid, target=target, target_kind=kind,
                       dimension=contract["dimension"], severity=contract["severity"],
                       requires=contract.get("applicability", {}).get("requires", []))
