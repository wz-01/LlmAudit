"""只读业务负载。用于本身没有负载发生器的系统，只调用登录与查询接口，不下单、不支付。

场景取自 new-sesora benchmarks/workloads/train_ticket_workload.py 中的查询任务。
"""
import json
import random
import threading
import time
from urllib.error import URLError, HTTPError
from urllib.request import Request, build_opener, ProxyHandler

# 负载直连集群 NodePort，不经过本机代理。
urlopen = build_opener(ProxyHandler({})).open

TRAIN_TICKET = dict(
    login=("/api/v1/users/login", {"username": "fdse_microservice", "password": "111111"}),
    tasks=[(10, "POST", "/api/v1/travelservice/trips/left", "trip"),
           (4, "GET", "/api/v1/stationservice/stations", None),
           (4, "GET", "/api/v1/trainservice/trains", None),
           (3, "GET", "/api/v1/contactservice/contacts", None),
           (2, "POST", "/api/v1/routeplanservice/routePlan/cheapestRoute", "route"),
           (3, "POST", "/api/v1/travel2service/trips/left", "other")])
TRIPS = [("nanjing", "shanghai"), ("shanghai", "suzhou"), ("suzhou", "shanghai")]
OTHER = [("nanjing", "beijing"), ("shanghai", "taiyuan"), ("taiyuan", "shanghai")]
DATES = ["2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28"]


class Load:
    def __init__(self, url, users=10, think=(0.5, 1.5), spec=TRAIN_TICKET):
        self.url, self.users, self.think, self.spec = url.rstrip("/"), users, think, spec
        self.records, self.stop, self.lock = [], threading.Event(), threading.Lock()
        self.threads = []

    def _call(self, method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                      headers=headers, method=method)
        start = time.time()
        ok = False
        payload = None
        try:
            with urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read() or b"{}")
                ok = resp.status < 400
        except (HTTPError, URLError, TimeoutError, ValueError, OSError):
            ok = False
        with self.lock:
            self.records.append((start, time.time() - start, ok, path))
        return payload

    def _body(self, kind):
        if kind == "trip":
            a, b = random.choice(TRIPS)
            return {"startPlace": a, "endPlace": b, "departureTime": random.choice(DATES)}
        if kind == "other":
            a, b = random.choice(OTHER)
            return {"startPlace": a, "endPlace": b, "departureTime": random.choice(DATES)}
        if kind == "route":
            a, b = random.choice(TRIPS)
            return {"startStation": a, "endStation": b, "travelDate": random.choice(DATES)}
        return None

    def _user(self):
        path, cred = self.spec["login"]
        token = None
        weights = [t[0] for t in self.spec["tasks"]]
        while not self.stop.is_set():
            if not token:
                data = self._call("POST", path, cred) or {}
                token = (data.get("data") or {}).get("token")
                if not token:
                    self.stop.wait(2)
                    continue
            _, method, p, kind = random.choices(self.spec["tasks"], weights)[0]
            self._call(method, p, self._body(kind), token)
            self.stop.wait(random.uniform(*self.think))

    def start(self):
        for _ in range(self.users):
            t = threading.Thread(target=self._user, daemon=True)
            t.start()
            self.threads.append(t)
        return self

    def close(self):
        self.stop.set()
        for t in self.threads:
            t.join(timeout=20)

    def window(self, start, end):
        with self.lock:
            rows = [r for r in self.records if start <= r[0] <= end]
        failed = sum(not r[2] for r in rows)
        return dict(request_count=len(rows), error_rate=round(failed / len(rows), 4) if rows else None)
