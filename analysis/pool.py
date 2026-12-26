"""Validate the capacity bound on direct measurements before reporting occupancy."""

import json
import statistics
from pathlib import Path

from .summary import summary, write


def calculate(folder):
    rows = []
    for f in sorted(folder.glob("*.json")):
        row = next(summary(f))
        counts = [sample[4] for sample in json.loads(f.read_text())["stats"]]
        if not all(0 <= v <= row["pool"] for v in counts):
            raise ValueError(f"Invalid pool measurements in {f}")
        rows.append(
            dict(
                db=row["db"],
                pool=row["pool"],
                rep=row["rep"],
                observations=len(counts),
                busy=100 * statistics.mean(counts) / row["pool"],
                rps=row["rps"],
                p95=row["p95"],
                w95=row["w95"],
                total=row["total"],
                errors=row["errors"],
            )
        )
    if len(rows) != 18:
        raise ValueError("Expected 18 separate control runs")
    write("pool_control", rows)


if __name__ == "__main__":
    calculate(Path("out/control"))
