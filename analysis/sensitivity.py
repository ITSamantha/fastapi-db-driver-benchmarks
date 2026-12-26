"""Re-estimate effects using completed requests in the inner eight seconds."""

import csv
import gzip
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from .summary import quant, write

OPERATIONS = ("read", "create", "update", "delete")


def observations(path):
    duration = 10
    by_operation = {op: Counter() for op in OPERATIONS}
    inner = Counter()
    complete = Counter()
    with gzip.open(path, "rt") as stream:
        next(stream)
        for row in stream:
            end, op, latency, _, ok = map(int, row.split(","))
            if not ok:
                continue
            by_operation[OPERATIONS[op]][latency] += 1
            complete[latency] += 1
            if 1_000_000 <= end < 9_000_000:
                inner[latency] += 1
    results = {}
    for key, hist in {**by_operation, "inner": inner, "full": complete}.items():
        count = sum(hist.values())
        results[key] = dict(
            count=count, p95=quant(hist, 0.95), rps=count / (8 if key == "inner" else duration)
        )
    return results


def main():
    grouped = defaultdict(list)
    with open("runs.csv") as f:
        for row in csv.DictReader(f):
            stem = "-".join(
                row[k] for k in ("db", "mode", "n", "profile", "pool", "rep", "duration")
            )
            path = Path("out", stem + ".csv.gz")
            conditions = (row["db"], row["mode"], row["n"], row["profile"], row["pool"])
            result = observations(path)
            assert result["full"]["p95"] == float(row["p95"])
            for label, values in result.items():
                grouped[(*conditions, label)].append(values)
    rows = []
    for (db, mode, n, profile, pool, label), observed in sorted(grouped.items()):
        rows.append(
            dict(
                db=db,
                mode=mode,
                n=n,
                profile=profile,
                pool=pool,
                subset=label,
                repetitions=len(observed),
                min_count=min(x["count"] for x in observed),
                p95=median(x["p95"] for x in observed),
                rps=median(x["rps"] for x in observed),
            )
        )
    write("sensitivity", rows)


if __name__ == "__main__":
    main()
