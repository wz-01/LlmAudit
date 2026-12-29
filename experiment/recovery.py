"""运行锁、持久化账本与真实集群恢复。"""
import json
import os
from profiles import RUNS, encode, identifier, rows, save


def append(path, entry):
    with path.open("a") as f:
        f.write(encode(entry)+"\n")
        f.flush()
        os.fsync(f.fileno())


def reserve(run, sid):
    lock = RUNS / (sid + ".lock")
    save(run / "private/owner.json", dict(system_id=sid, owner=run.name))
    with lock.open("x") as f:
        f.write(run.name)
    (run / "private/ledger.jsonl").touch()


def release(run, resource):
    path = run / "private" / (identifier(resource["scenario_id"]) + ".json")
    if path.exists():
        if resource["owner"] != run.name or json.loads(path.read_text()) != resource:
            return False
        path.unlink()
        append(run / "private/ledger.jsonl", dict(event="released", resource=resource))
    return True


def recover(run_id, kubeconfig=None):
    run = RUNS / identifier(run_id)
    private = run / "private"
    plan_path = private / "plan.json"
    plan = json.loads(plan_path.read_text()) if plan_path.exists() else {}
    if plan.get("mode") == "fixed-live" and (private / "owner.json").exists():
        from profiles import system
        from .inject_live import recover_live
        owner = json.loads((private / "owner.json").read_text())
        ok = recover_live(run, system(owner["system_id"]), kubeconfig)
        lock = RUNS / (identifier(owner["system_id"]) + ".lock")
        if ok and lock.exists() and lock.read_text() == run.name:
            lock.unlink()
        return ok
    # 仅生成计划、未执行注入的早退路径尚未创建集群资源。
    if not (private / "owner.json").exists() and plan_path.exists():
        if (private / "ledger.jsonl").exists() or list(private.glob("S*.json")):
            raise ValueError("恢复所有者记录丢失，禁止自动清理")
        save(run / "recovery.json", dict(ok=True, backend="live", residual=[], conflicts=[],
                                        writes=0, health="未创建资源"))
        return True
    raise ValueError("缺少可恢复的运行目录或所有者记录")
