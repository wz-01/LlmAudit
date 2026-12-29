"""只读 kubectl 封装。仅放行 get、logs、version、api-resources 和 config view，拒绝任何写操作。"""
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlencode, urlparse

import yaml

LIVE = yaml.safe_load((Path(__file__).resolve().parents[1] / "profiles/live.yaml").read_text())
READ_VERBS = {"get", "logs", "version", "api-resources"}


class KubeError(RuntimeError):
    pass


def kubeconfig_path(value=None):
    path = value or os.getenv("CHAOSAUDIT_KUBECONFIG")
    if not path:
        raise ValueError("需要 --kubeconfig 或环境变量 CHAOSAUDIT_KUBECONFIG，不使用默认 ~/.kube/config")
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"kubeconfig 不存在 {path}")
    return path


def check_readonly(args):
    """在调用 kubectl 前拒绝写操作。--raw 只能是 API 路径，kubectl get --raw 只发 GET。"""
    if not args:
        raise PermissionError("空 kubectl 命令")
    verb = args[0]
    if verb == "config":
        if list(args[1:2]) != ["view"] or "--raw" in args:
            raise PermissionError("只允许 config view，且不输出凭据")
        return
    if verb not in READ_VERBS:
        raise PermissionError(f"禁止的 kubectl 动词 {verb}")
    if verb == "logs" and any(a in ("-f", "--follow") or a.startswith("--follow=") for a in args):
        raise PermissionError("禁止持续跟随日志")
    if verb == "get" and any(a in ("-w", "--watch") or a.startswith("--watch") for a in args):
        raise PermissionError("禁止 watch")
    if "--raw" in args:
        path = args[args.index("--raw") + 1]
        if not path.startswith(("/api/", "/apis/")):
            raise PermissionError(f"禁止的原始路径 {path}")
    for flag in ("--overrides", "--field-manager"):
        if any(a.startswith(flag) for a in args):
            raise PermissionError(flag)


class Kube:
    def __init__(self, kubeconfig=None, binary=None, timeout=90):
        self.kubeconfig = kubeconfig_path(kubeconfig)
        self.base = [binary or os.getenv("CHAOSAUDIT_KUBECTL", "kubectl"),
                     "--kubeconfig", str(self.kubeconfig), "--request-timeout=60s"]
        self.timeout = timeout
        # Go 的 NO_PROXY 不识别 192.168.* 这类通配写法，局域网 API Server 会被送往本地代理。
        # 只为 kubectl 子进程把画像登记的 API Server 主机加入 NO_PROXY，不改变其它网络访问。
        host = urlparse(LIVE["cluster"]["server"]).hostname
        extra = ",".join(x for x in (host, "192.168.0.0/16", "10.0.0.0/8") if x)
        self.env = dict(os.environ)
        for key in ("NO_PROXY", "no_proxy"):
            self.env[key] = ",".join(x for x in (self.env.get(key), extra) if x)

    def run(self, *args):
        check_readonly(args)
        try:
            proc = subprocess.run(self.base + list(args), capture_output=True, text=True,
                                  timeout=self.timeout, env=self.env)
        except subprocess.TimeoutExpired as exc:
            raise KubeError(f"kubectl 超时 {' '.join(args[:3])}") from exc
        if proc.returncode:
            lines = [l for l in proc.stderr.splitlines() if not l.startswith("Warning:")]
            raise KubeError((lines or ["kubectl 失败"])[-1][:500])
        return proc.stdout

    def json(self, *args):
        return json.loads(self.run(*args))

    def raw(self, path, **params):
        query = urlencode({k: v for k, v in params.items() if v is not None})
        return json.loads(self.run("get", "--raw", path + ("?" + query if query else "")))

    def items(self, kinds, namespace=None):
        args = ["get", kinds, "-o", "json"]
        args += ["-n", namespace] if namespace else ["-A"]
        return self.json(*args)["items"]

    def promql(self, query, time=None):
        data = self.raw(LIVE["telemetry"]["prometheus"] + "/api/v1/query", query=query, time=time)
        if data.get("status") != "success":
            raise KubeError(data.get("error", "Prometheus 查询失败"))
        return data["data"]["result"]

    def jaeger(self, path, **params):
        return self.raw(LIVE["telemetry"]["jaeger"] + "/api" + path, **params).get("data") or []


def belongs(sid, name, namespace_value):
    """同名服务按命名空间标签归属到系统。namespace_value 缺失时传空串。"""
    rule = LIVE["systems"][sid]
    allowed = rule["namespace_values"]
    if name in rule["strict"]:
        allowed = [v for v in allowed if v]
    return (namespace_value or "") in allowed

