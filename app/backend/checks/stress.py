"""Load test against a running deployment (NFR-06).

    python -m checks.stress https://localhost:8443 --insecure --report out.json

1. sign-up: every user registers and uploads two drawings;
2. reading: every user reads as fast as answers come, for ``--seconds``;
3. burst: every user submits two generations at the same moment, each one sent twice with the
   same idempotency key, while two users keep reading; the queue is then drained;
4. consistency: no job lost, doubled or half done, and nobody can read a neighbour's job;
5. protection: password guessing is answered 429, a third generation without credits 402.

At most 50 users: sixty registrations an hour are allowed per address. Accounts are made up.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import httpx

from .surprise import figure, save, try_picture

times: dict[str, list[float]] = defaultdict(list)
codes: dict[str, Counter] = defaultdict(Counter)
lock = threading.Lock()


def call(phase: str, send, *args, **kwargs) -> httpx.Response | None:
    started = time.perf_counter()
    try:
        response = send(*args, **kwargs)
        code = str(response.status_code)
    except httpx.HTTPError as exc:
        response, code = None, type(exc).__name__
    with lock:
        times[phase].append((time.perf_counter() - started) * 1000)
        codes[phase][code] += 1
    return response


def summary(phase: str, seconds: float) -> dict:
    values = sorted(times[phase])
    cut = lambda q: round(values[min(int(len(values) * q), len(values) - 1)], 1)  # noqa: E731
    return {
        "requests": len(values),
        "per_second": round(len(values) / seconds, 1),
        "ms_p50": cut(0.5),
        "ms_p95": cut(0.95),
        "ms_p99": cut(0.99),
        "ms_max": round(values[-1], 1),
        "answers": dict(codes[phase]),
    }


class User:
    def __init__(self, url: str, verify: bool) -> None:
        self.api = httpx.Client(base_url=url, verify=verify, timeout=60)
        self.email, self.password = f"load-{uuid.uuid4().hex[:12]}@example.test", uuid.uuid4().hex
        self.jobs: list[str] = []

    def join(self) -> None:
        body = {"email": self.email, "password": self.password, "accept_terms": True}
        call("sign-up", self.api.post, "/api/auth/register", json=body).raise_for_status()
        started = time.perf_counter()
        # A drawing belongs to one generation, so every generation gets its own pair.
        self.pairs = [
            (
                try_picture(self.api, save(figure()))[2],
                try_picture(self.api, save(figure(shift=70)), "end_drawing")[2],
            )
            for _ in range(2)
        ]
        self.start, self.end = self.pairs[0]
        with lock:
            times["upload"].append((time.perf_counter() - started) * 1000 / 4)
            codes["upload"]["201" if all(map(all, self.pairs)) else "error"] += 4

    def read(self, until: float) -> None:
        paths = [
            "/api/auth/me",
            "/api/jobs",
            "/api/jobs/stats",
            f"/api/assets/{self.start}/content",
        ]
        n = 0
        while time.perf_counter() < until:
            call("read", self.api.get, paths[n % len(paths)])
            n += 1

    def submit_twice(self) -> None:
        """Two generations; each request is repeated at once, like an impatient double click."""
        for start, end in self.pairs:
            headers = {"Idempotency-Key": str(uuid.uuid4())}
            body = {"start_asset_id": start, "end_asset_id": end}
            for _ in range(2):
                answer = call("submit", self.api.post, "/api/jobs", json=body, headers=headers)
                if answer is not None and answer.status_code == 202:
                    self.jobs.append(answer.json()["job_id"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--users", type=int, default=40)
    parser.add_argument("--seconds", type=int, default=15)
    parser.add_argument("--report", type=argparse.FileType("w"))
    args = parser.parse_args()
    users = [User(args.url, not args.insecure) for _ in range(min(args.users, 50))]
    report: dict = {"users": len(users), "phases": {}, "checks": {}}
    checks = report["checks"]

    with ThreadPoolExecutor(len(users) + 2) as pool:

        def phase(name: str, work, people) -> None:
            started = time.perf_counter()
            list(pool.map(work, people))
            report["phases"][name] = summary(name, time.perf_counter() - started)
            print(name, report["phases"][name], flush=True)

        phase("sign-up", User.join, users)
        report["phases"]["upload"] = summary("upload", 1) | {"per_second": None}
        until = time.perf_counter() + args.seconds
        phase("read", lambda u: u.read(until), users)

        times["read"].clear()
        codes["read"].clear()
        started = time.perf_counter()
        stop = started + 5
        background = [pool.submit(u.read, stop) for u in users[:2]]
        phase("submit", User.submit_twice, users)
        for item in background:
            item.result()
        report["phases"]["read during burst"] = summary("read", 5)

    wanted = {job for u in users for job in u.jobs}
    checks["jobs created"] = len(wanted)
    checks["one job per idempotency key"] = len(wanted) == 2 * len(users)
    waits, states = [], Counter()
    for user in users:
        for job in sorted(set(user.jobs)):
            while True:
                body = user.api.get(f"/api/jobs/{job}").json()
                if body["status"] not in ("queued", "running"):
                    break
                if time.perf_counter() - started > 600:
                    break
                time.sleep(0.25)
            states[body["status"]] += 1
            waits.append(body["duration_seconds"] or 0)
            if body["status"] == "done" and body["frame_count"] != 16:
                states["incomplete"] += 1
    drained = time.perf_counter() - started
    checks["job states"] = dict(states)
    checks["all jobs done"] = states == Counter({"done": len(wanted)})
    report["phases"]["generation"] = {
        "jobs": len(wanted),
        "seconds_to_drain": round(drained, 1),
        "jobs_per_minute": round(60 * len(wanted) / drained, 1),
        "median_seconds_per_job": round(statistics.median(waits), 3),
    }
    foreign = [users[i - 1].api.get(f"/api/jobs/{u.jobs[0]}").status_code
               for i, u in enumerate(users)]  # fmt: skip
    checks["neighbour's job answers 404"] = set(foreign) == {404} or len(users) == 1
    balances = {u.api.get("/api/billing").json()["balance"] for u in users}
    checks["credits spent once per job"] = balances == {0}
    fresh = [try_picture(users[0].api, save(figure()), kind)[2]
             for kind in ("start_drawing", "end_drawing")]  # fmt: skip
    third = users[0].api.post(
        "/api/jobs",
        json={"start_asset_id": fresh[0], "end_asset_id": fresh[1]},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    checks["no credits answers 402"] = third.status_code == 402
    guesses = [
        users[-1].api.post("/api/auth/login", json={"email": users[-1].email, "password": "wrong"})
        for _ in range(12)
    ]
    checks["guessing answers 429"] = [g.status_code for g in guesses][-1] == 429
    server_errors = sum(n for c in codes.values() for code, n in c.items() if code[0] not in "234")
    checks["server errors or dropped connections"] = server_errors
    print(json.dumps(report["phases"]["generation"]), json.dumps(checks, indent=1), sep="\n")
    if args.report:
        json.dump(report, args.report, indent=1)
        args.report.write("\n")
    failed = [k for k, v in checks.items() if v is False] or server_errors
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
