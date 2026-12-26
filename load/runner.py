from locust import FastHttpUser, task  # isort: skip

import gzip
import itertools
import json
import time
from pathlib import Path

import gevent
import requests
from locust.env import Environment

from .scenarios import Scenario

host = "http://api:8000"
clock = time.monotonic


def run(db, mode, n, profile, size, rep, dur, directory=Path("out")):
    name = f"{db}-{mode}-{n}-{profile}-{size}-{rep}-{dur}"
    directory.mkdir(exist_ok=True, parents=True)
    metadata = directory / (name + ".json")
    if metadata.exists():
        return
    print(time.time(), name, flush=True)
    requests.post(
        host + f"/setup?engine={db}&mode={mode}&size={size}", timeout=60
    ).raise_for_status()

    def req(op, i):
        r = requests.get(host + f"/{mode}/{op}/{i}", timeout=30)
        r.raise_for_status()
        return r.json()[0]

    assert [req(o, 99999) for o in (1, 0, 2, 0, 3)] == [1, 1, 1, 2, 1]
    seq = itertools.count()
    samples = []
    inflight = set()
    start = float("inf")

    class User(FastHttpUser):
        def on_start(self):
            self.u = next(seq)
            self.phase = None

        @task
        def step(self):
            warm = clock() < start
            if warm != self.phase:
                self.phase = warm
                self.scenario = Scenario(profile, self.u, rep, warm)
            op, i = self.scenario.next_operation()
            inflight.add(self.u)
            t = clock()
            r = self.client.get(f"/{mode}/{op}/{i}", name=str(op))
            end = clock()
            inflight.discard(self.u)
            try:
                v, wait = r.json()
                ok = v == (2 * i if op == 0 else 1)
            except (ValueError, TypeError, AttributeError):
                ok = False
                wait = -1
            if ok:
                self.scenario.accept(op)
            if start <= end < start + dur:
                samples.append(
                    "%d,%d,%d,%d,%d\n" % ((end - start) * 1e6, op, (end - t) * 1e6, wait, ok)
                )

    env = Environment(user_classes=[User], host=host)
    runner = env.create_local_runner()
    runner.start(n, spawn_rate=n * 10 if dur == 1800 else n)
    gevent.sleep(3)
    assert runner.user_count == n
    stats = []

    def record():
        cpu, ram, leased = requests.get(host + "/stat", timeout=30).json()
        stats.append([clock(), cpu, ram, time.process_time(), leased])

    record()
    start = clock()
    pending0 = len(inflight)
    stamp = time.time()
    with gzip.open(directory / (name + ".csv.gz"), "wt", compresslevel=1) as f:
        f.write("end_us,op,lat_us,wait_us,ok\n")
        while clock() < start + dur:
            gevent.sleep(max(0, min(1, start + dur - clock())))
            record()
            f.write("".join(samples))
            samples.clear()
    pending1 = len(inflight)
    runner.quit()
    gevent.sleep(0.65)
    metadata.write_text(
        json.dumps(dict(start=stamp, stats=stats, pending0=pending0, pending1=pending1))
    )


if __name__ == "__main__":
    run("pg", "a", 50, "M", 8, 0, 1800)
