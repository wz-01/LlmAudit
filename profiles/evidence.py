"""证据索引和图查询。实验端规划与评估端规则共用，只依赖公开证据。"""
from collections import defaultdict

ADDRESS = __import__("re").compile(r"^([a-z][a-z0-9-]*):(\d{2,5})$")
CONFIG_SOURCES = {"k8s_api"}


def quantity(value):
    """解析 Kubernetes 资源数量。CPU 返回核数，内存返回字节数。"""
    if value is None:
        return None
    text = str(value)
    units = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40, "Pi": 2**50, "Ei": 2**60,
             "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12,
             "P": 1e15, "E": 1e18}
    for suffix in sorted(units, key=len, reverse=True):
        if text.endswith(suffix) and text[:-len(suffix)]:
            try:
                return float(text[:-len(suffix)]) * units[suffix]
            except ValueError:
                continue
    return float(text)


class EvidenceGraph:
    """按主体和类型索引的只读视图。依赖边由运行调用和部署地址变量两类证据组成。"""

    def __init__(self, evidence, config, static_only=False):
        self.config = config
        self.items = [e for e in evidence if not static_only or e["source"] in CONFIG_SOURCES]
        self.index = defaultdict(list)
        for e in self.items:
            self.index[e["subject"], e["kind"]].append(e)
        aliases = config["aliases"]
        self.runtime = [e for e in self.items if e["kind"] == "service_dependency"]
        self.hints = []
        for e in self.items:
            if e["kind"] != "env_configuration" or e["subject"] not in config["service_mapping"]:
                continue
            for value in (e["value"].get("addresses") or {}).values():
                match = ADDRESS.match(str(value))
                target = aliases.get(match.group(1)) if match else None
                if target and target != e["subject"]:
                    self.hints.append((e["subject"], target, e))

    def of(self, subject, kind):
        return self.index.get((subject, kind), [])

    def kind(self, kind):
        return [e for e in self.items if e["kind"] == kind]

    def first(self, subject, kind):
        found = self.of(subject, kind)
        return found[0] if found else None

    def edges(self, runtime_only=False):
        """返回 (调用方, 被调方, 调用数, 证据)。"""
        out = [(e["subject"], e["value"]["downstream"], e["value"].get("call_count", 0), e)
               for e in self.runtime]
        if not runtime_only:
            out += [(a, b, 0, e) for a, b, e in self.hints]
        return out

    def downstream(self, service):
        return sorted({b for a, b, _, _ in self.edges() if a == service})

    def traced(self):
        """本轮是否成功取到链路样本。未取到时不能据缺边推断无依赖。"""
        return any(e["value"].get("traces", 0) > 0 for e in self.kind("trace_coverage"))

    def props(self, service):
        cfg = self.config
        return dict(critical=service in cfg["critical_services"],
                    infra=service in cfg.get("infra_services", []),
                    stateful=service in cfg["stateful_services"])
