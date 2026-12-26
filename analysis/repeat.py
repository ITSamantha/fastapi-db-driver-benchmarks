"""Compare the same 27 combinations of mode, database and random seed."""

import csv
from pathlib import Path
from statistics import median

from load.repeat import subset

from .summary import summary, write


def key(row):
    return tuple(
        str(row[col]) for col in ("db", "mode", "n", "profile", "pool", "rep", "duration")
    )


def match(rows):
    expected = {tuple(map(str, params)) for params in subset()}
    selected = [r for r in rows if key(r) in expected]
    if len(selected) != len(expected) or {key(r) for r in selected} != expected:
        raise ValueError("Missing or duplicated run in a time window")
    return {key(row): row for row in selected}


def compare(original, repeated):
    a, b = match(original), match(repeated)
    if max(row["utc"] for row in a.values()) >= min(row["utc"] for row in b.values()):
        raise ValueError("The repeated series must start after the first window")
    for db in ("pg", "my", "sq"):
        for mode in "asb":
            keys = [k for k in a if k[:2] == (db, mode)]
            result = dict(db=db, mode=mode, pairs=len(keys))
            for metric in ("rps", "p95"):
                for window, data in (("initial", a), ("repeat", b)):
                    result[f"{metric}_{window}"] = median(float(data[k][metric]) for k in keys)
                result[f"{metric}_change_pct"] = median(
                    100 * (float(b[k][metric]) / float(a[k][metric]) - 1) for k in keys
                )
            yield result


def calculate(folder):
    repeated = [next(summary(path)) for path in sorted(folder.glob("*.json"))]
    if len(repeated) != 27:
        raise ValueError("Expected 27 separate measurements")
    with open("runs.csv") as f:
        comparison = list(compare(csv.DictReader(f), repeated))
    write("repeat", repeated)
    write("windows", comparison)


if __name__ == "__main__":
    calculate(Path("out/repeat"))
