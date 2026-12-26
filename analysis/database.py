"""Average working set and CPU for the database within each short test."""

import csv
import json
from datetime import datetime
from pathlib import Path
from statistics import mean


def series(db, metric):
    entries = json.loads(Path("out", db + "_container_" + metric + ".metrics").read_text())
    assert len(entries) == 1, (db, metric, len(entries))
    return [(float(t), float(x)) for t, x in entries[0]["values"]]


def main():
    with open("runs.csv") as f:
        rows = list(csv.DictReader(f))
    with open("database.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "db",
                "mode",
                "n",
                "profile",
                "pool",
                "rep",
                "cpu_pct_2vcpu",
                "memory_mib",
                "points",
            ]
        )
        for db in ["pg", "my"]:
            cpu = series(db, "cpu_usage_seconds_total")
            ram = series(db, "memory_working_set_bytes")
            for r in rows:
                if r["db"] != db:
                    continue
                start = datetime.fromisoformat(r["utc"]).timestamp()
                end = start + float(r["duration"])
                times = [(t, x) for t, x in cpu if start <= t < end]
                mem = [x for t, x in ram if start <= t < end]
                pct = (
                    ""
                    if len(times) < 2
                    else 50 * (times[-1][1] - times[0][1]) / (times[-1][0] - times[0][0])
                )
                w.writerow(
                    [r[k] for k in ["db", "mode", "n", "profile", "pool", "rep"]]
                    + [pct, mean(mem) / 2**20 if mem else "", len(times)]
                )


if __name__ == "__main__":
    main()
