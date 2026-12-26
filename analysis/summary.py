import csv
import gzip
import json
import math
import random
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

med = st.median


def quant(histogram, q):
    """Nearest rank, converting integer microseconds to milliseconds."""
    threshold = math.ceil(q * sum(histogram.values()))
    for value, frequency in sorted(histogram.items()):
        threshold -= frequency
        if threshold <= 0:
            return value / 1000
    return float("nan")


def percentile(values, q):
    return values[math.ceil(q * len(values)) - 1]


def write(name, data):
    if data:
        with open(name + ".csv", "w") as f:
            w = csv.DictWriter(f, fieldnames=data[0].keys())
            w.writeheader()
            w.writerows(data)


def summary(f):
    db, m, n, p, s, r, d = f.stem.split("-")
    n, s, r, d = map(int, (n, s, r, d))
    meta = json.loads(f.read_text())
    sts = meta["stats"]
    bins = defaultdict(lambda: (Counter(), Counter(), Counter()))
    with gzip.open(f.with_suffix(".csv.gz"), "rt") as raw:
        next(raw)
        for line in raw:
            end, op, latency, w, ok = map(int, line.split(","))
            assert end < d * 1000000
            ops, lat, wait = bins[end // 300000000]
            ops[op] += 1
            if ok:
                lat[latency] += 1
                wait[w] += 1
    for j, (ops, lat, wait) in bins.items():
        length = min(300, d)
        ts = (
            [a for a in sts if j * length <= a[0] - sts[0][0] <= (j + 1) * length]
            if d > 300
            else sts
        )
        if len(ts) < 2:
            continue
        elapsed = ts[-1][0] - ts[0][0]
        cpu = (ts[-1][1] - ts[0][1]) / 1e6
        ram = [a[2] / 2**20 for a in ts]
        count = sum(lat.values())
        total = sum(ops.values())
        yield dict(
            db=db,
            mode=m,
            n=n,
            profile=p,
            pool=s,
            rep=r,
            duration=d,
            bin=j,
            utc=datetime.fromtimestamp(meta["start"] + j * length, timezone.utc).isoformat(),
            total=total,
            errors=total - count,
            err=100 * (1 - count / total),
            R=ops[0],
            C=ops[1],
            U=ops[2],
            D=ops[3],
            rps=count / length,
            p50=quant(lat, 0.5),
            p95=quant(lat, 0.95),
            p99=quant(lat, 0.99),
            w50=quant(wait, 0.5),
            w95=quant(wait, 0.95),
            cpu=50 * cpu / elapsed,
            cost=1000 * cpu / elapsed * length / count if count else 0,
            ram=st.mean(ram),
            peak=max(ram),
            loadcpu=100 * (ts[-1][3] - ts[0][3]) / elapsed,
            busy=100 * st.mean(a[4] for a in ts) / s if len(ts[0]) > 4 else None,
            span=elapsed,
        )


def paired_effect(pairs, key):
    """Median paired change, percentile bootstrap and exact two-sided sign test."""
    vals = [100 * (a[key] / b[key] - 1) for a, b in pairs]
    n = sum(v != 0 for v in vals)
    k = sum(v > 0 for v in vals)
    p = min(1, 2 * sum(math.comb(n, i) for i in range(min(k, n - k) + 1)) / 2**n)
    rng = random.Random(3100)
    bs = sorted(med(rng.choices(vals, k=len(vals))) for _ in range(10000))
    return dict(
        metric=key,
        effect=med(vals),
        low=percentile(bs, 0.025),
        high=percentile(bs, 0.975),
        positive=k,
        nonzero=n,
        p=p,
    )


if __name__ == "__main__":
    data = []
    for f in sorted(Path("out").glob("*.json")):
        cache = f.with_suffix(".summary")
        if not cache.exists() or cache.stat().st_mtime < max(
            f.stat().st_mtime,
            f.with_suffix(".csv.gz").stat().st_mtime,
            Path(__file__).stat().st_mtime,
        ):
            cache.write_text(json.dumps(list(summary(f))))
        data.extend(json.loads(cache.read_text()))
    short = [x for x in data if x["duration"] == 10]
    write("runs", short)
    write("endurance", [x for x in data if x["duration"] == 1800])
    groups = defaultdict(list)
    for x in short:
        groups[tuple(x[k] for k in ("db", "mode", "n", "profile", "pool"))].append(x)
    out = []
    tests = []
    for (db, m, n, p, s), rows in sorted(groups.items()):
        out.append(
            dict(
                db=db,
                mode=m,
                n=n,
                profile=p,
                pool=s,
                reps=len(rows),
                **{
                    k: med(x[k] for x in rows)
                    for k in "rps p50 p95 p99 w50 w95 cpu cost ram peak loadcpu busy err".split()
                },
                lo=min(x["rps"] for x in rows),
                hi=max(x["rps"] for x in rows),
            )
        )
        if (m, n, p, s) == ("a", 100, "M", 8) and len(rows) == 10:
            b = {x["rep"]: x for x in groups.get((db, "s", n, p, s), [])}
            if len(b) == 10:
                for key in ["rps", "p95"]:
                    tests.append(
                        dict(db=db, **paired_effect([(x, b[x["rep"]]) for x in rows], key))
                    )
    write("medians", out)
    adj = 0
    for i, x in enumerate(sorted(tests, key=lambda x: x["p"])):
        adj = max(adj, min(1, (6 - i) * x["p"]))
        x["holm"] = adj
    write("tests", tests)
    print(len(short), sum(x["total"] for x in short), sum(x["errors"] for x in short))
