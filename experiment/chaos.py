"""Chaos Mesh 写入适配器。仅允许在 profiles/live.yaml 列出的三个命名空间内创建和删除本工具标记的对象。

所有写入在执行前把完整清单保存到运行目录 private/objects/，并在账本中持久化意图；
创建后记录 UID 和 resourceVersion。删除按名称加 UID 前置条件执行，不会误删同名新对象。
每个对象都设置 duration，ChaosAudit 进程中断时由 Chaos Mesh 自行到期解除。
"""
import json
import subprocess
import time

import yaml

from .cluster import LIVE, Kube, KubeError

GROUP = "chaos-mesh.org/v1alpha1"
LABEL = "chaosaudit.io/run"
KINDS = {"NetworkChaos": "networkchaos", "PodChaos": "podchaos"}
ALLOWED_NAMESPACES = set(LIVE["write_namespaces"])
MAX_DURATION_S = 180


def check_write(namespace, manifest=None):
    """写操作的硬性边界：命名空间白名单、对象类型、选择器命名空间、时长上限。"""
    if namespace not in ALLOWED_NAMESPACES:
        raise PermissionError(f"禁止写入命名空间 {namespace}")
    if manifest is None:
        return
    if manifest["kind"] not in KINDS or manifest["apiVersion"] != GROUP:
        raise PermissionError(f"禁止的对象类型 {manifest['kind']}")
    if manifest["metadata"]["namespace"] != namespace:
        raise PermissionError("对象命名空间与目标不一致")
    selector = manifest["spec"]["selector"]
    if selector.get("namespaces") != [namespace]:
        raise PermissionError("选择器必须且只能指向本命名空间")
    target = (manifest["spec"].get("target") or {}).get("selector")
    if target and target.get("namespaces") != [namespace]:
        raise PermissionError("网络目标选择器必须且只能指向本命名空间")
    if manifest["kind"] == "NetworkChaos":
        seconds = int(manifest["spec"]["duration"].rstrip("s"))
        if not 0 < seconds <= MAX_DURATION_S:
            raise PermissionError(f"故障时长 {seconds}s 超出 {MAX_DURATION_S}s")
    if manifest["spec"].get("mode") != "one":
        raise PermissionError("只允许影响单个 Pod")


def name_for(run_id, scenario, action):
    base = f"ca-{run_id}-{scenario}-{action}".lower().replace("_", "-")
    return base[:63].rstrip("-")


def network(run, scenario, namespace, labels, action, params, peer_labels=None):
    """NetworkChaos。direction=to 且以调用方为 target 时只影响该方向流量。"""
    spec = dict(selector=dict(namespaces=[namespace], labelSelectors=labels), mode="one",
                duration=f"{int(params['duration_s'])}s")
    if action == "NETWORK_DELAY":
        spec.update(action="delay", delay=dict(latency=f"{int(params['time_ms'])}ms", correlation="100", jitter="0ms"))
    else:
        percent = 100 if action == "DEPENDENCY_UNAVAILABLE" else int(params.get("percent", 60))
        spec.update(action="loss", loss=dict(loss=str(percent), correlation="100"))
    if peer_labels:
        spec.update(direction="both", target=dict(selector=dict(namespaces=[namespace], labelSelectors=peer_labels), mode="all"))
    return manifest("NetworkChaos", run, scenario, namespace, action, spec)


def pod_kill(run, scenario, namespace, labels):
    return manifest("PodChaos", run, scenario, namespace, "POD_TERMINATION",
                    dict(action="pod-kill", mode="one", gracePeriod=0,
                         selector=dict(namespaces=[namespace], labelSelectors=labels)))


def manifest(kind, run, scenario, namespace, action, spec):
    return dict(apiVersion=GROUP, kind=kind,
                metadata=dict(name=name_for(run, scenario, action), namespace=namespace,
                              labels={LABEL: run, "chaosaudit.io/scenario": scenario.lower()}),
                spec=spec)


class Writer:
    """唯一允许写集群的入口。kubectl create/delete 只在这里拼装。"""

    def __init__(self, kube: Kube, run_dir, ledger):
        self.kube, self.run_dir, self.ledger = kube, run_dir, ledger
        self.objects = run_dir / "private" / "objects"
        self.objects.mkdir(parents=True, exist_ok=True)

    def _kubectl(self, args, stdin=None):
        proc = subprocess.run(self.kube.base + args, input=stdin, capture_output=True, text=True,
                              timeout=self.kube.timeout, env=self.kube.env)
        if proc.returncode:
            raise KubeError(proc.stderr.strip()[-500:] or "kubectl 写操作失败")
        return proc.stdout

    def create(self, obj):
        ns = obj["metadata"]["namespace"]
        check_write(ns, obj)
        name = obj["metadata"]["name"]
        path = self.objects / f"{obj['kind']}-{name}.yaml"
        text = yaml.safe_dump(obj, sort_keys=False, allow_unicode=True)
        path.write_text(text)
        self.ledger(dict(event="intent", kind=obj["kind"], namespace=ns, name=name, file=str(path.name),
                         at=time.time()))
        out = json.loads(self._kubectl(["create", "-f", "-", "-o", "json"], stdin=text))
        record = dict(kind=obj["kind"], namespace=ns, name=name, uid=out["metadata"]["uid"],
                      resource_version=out["metadata"]["resourceVersion"], file=str(path.name))
        (self.objects / f"{obj['kind']}-{name}.created.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
        self.ledger(dict(event="created", at=time.time(), **record))
        return record

    def get(self, record):
        try:
            return self.kube.json("get", KINDS[record["kind"]], record["name"], "-n", record["namespace"], "-o", "json")
        except KubeError as exc:
            if "NotFound" in str(exc) or "not found" in str(exc):
                return None
            raise

    def delete(self, record, wait_s=90):
        """按 UID 校验后删除。对象已不存在视为已删除；UID 不一致说明被外部替换，返回冲突。"""
        check_write(record["namespace"])
        live = self.get(record)
        if live is None:
            self.ledger(dict(event="absent", at=time.time(), **record))
            return "absent"
        if live["metadata"]["uid"] != record["uid"]:
            self.ledger(dict(event="conflict", at=time.time(), live_uid=live["metadata"]["uid"], **record))
            return "conflict"
        if not (live["metadata"].get("labels") or {}).get(LABEL):
            self.ledger(dict(event="conflict", at=time.time(), reason="缺少 ChaosAudit 标签", **record))
            return "conflict"
        (self.objects / f"{record['kind']}-{record['name']}.final.json").write_text(
            json.dumps(live, ensure_ascii=False, indent=1))
        body = json.dumps(dict(apiVersion="v1", kind="DeleteOptions", preconditions=dict(uid=record["uid"])))
        path = f"/apis/chaos-mesh.org/v1alpha1/namespaces/{record['namespace']}/{KINDS[record['kind']]}/{record['name']}"
        # kubectl delete 不支持 UID 前置条件，经原始 API 发送 DELETE 并携带 preconditions。
        self._kubectl(["delete", "--raw", path, "-f", "-"], stdin=body)
        deadline = time.time() + wait_s
        while time.time() < deadline:
            if self.get(record) is None:
                self.ledger(dict(event="deleted", at=time.time(), **record))
                return "deleted"
            time.sleep(2)
        self.ledger(dict(event="delete_pending", at=time.time(), **record))
        return "pending"


def records(ledger_rows):
    """从账本还原本轮创建过的对象。"""
    created = {}
    for row in ledger_rows:
        key = (row.get("kind"), row.get("namespace"), row.get("name"))
        if row["event"] == "intent":
            created.setdefault(key, dict(kind=key[0], namespace=key[1], name=key[2], uid=None, file=row["file"]))
        elif row["event"] == "created":
            created[key] = {k: row[k] for k in ("kind", "namespace", "name", "uid", "resource_version", "file")}
    return list(created.values())


def find_by_label(kube, namespace, run):
    """按运行标签查找残留，补齐“已提交但未记录 UID”的情况。"""
    check_write(namespace)
    found = []
    for kind, plural in KINDS.items():
        for item in kube.items(plural + ".chaos-mesh.org", namespace):
            if (item["metadata"].get("labels") or {}).get(LABEL) == run:
                found.append(dict(kind=kind, namespace=namespace, name=item["metadata"]["name"],
                                  uid=item["metadata"]["uid"]))
    return found


def active_rules(kube, namespace, run=None):
    """PodNetworkChaos 中仍有规则的 Pod。给定 run 时只返回本轮来源的规则。"""
    out = []
    for item in kube.items("podnetworkchaos.chaos-mesh.org", namespace):
        spec = item.get("spec") or {}
        for field in ("tcs", "iptables", "ipsets"):
            for rule in spec.get(field) or []:
                source = rule.get("source", "")
                if run is None or f"/ca-{run}-".lower() in source.lower():
                    out.append(dict(pod=item["metadata"]["name"], field=field, source=source))
    return out
