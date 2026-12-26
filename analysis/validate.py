"""Check the planned design against the final CSV files (standard library)."""

import csv
from itertools import product
from pathlib import Path
from statistics import median


def read(name):
    with Path(name + ".csv").open() as f:
        return list(csv.DictReader(f))


def key(row):
    return tuple(row[k] for k in ("db", "mode", "n", "profile", "pool", "rep"))


def verify():
    rows = read("runs")
    expected = set(
        product(["pg", "my", "sq"], "asb", ["10", "50", "100", "500"], "RMW", ["8"], "123")
    )
    expected.update(
        product(["pg", "my", "sq"], "asb", ["100"], "M", ["8"], map(str, range(4, 11)))
    )
    expected.update(product(["pg", "my"], "a", ["100"], "M", ["2", "32"], "123"))
    actual = {key(r) for r in rows}
    assert len(actual) == len(rows) == len(expected) == 399 and actual == expected, (
        expected - actual,
        actual - expected,
    )
    for r in rows:
        count = int(r["total"])
        assert sum(int(r[k]) for k in "RCUD") == count
        assert abs(float(r["rps"]) * 10 - (count - int(r["errors"]))) < 1e-6
        assert 0 <= float(r["p50"]) <= float(r["p95"]) <= float(r["p99"])
        assert 0 <= float(r["w50"]) <= float(r["w95"])
        assert 0 <= float(r["busy"]) <= 100
    assert len(read("medians")) == 112
    tests = read("tests")
    assert len(tests) == 6
    for test in tests:
        assert 0 <= float(test["p"]) <= float(test["holm"]) <= 1
    long = read("endurance")
    assert [int(r["bin"]) for r in long] == list(range(6))
    print("Short / long: completed and failed requests")
    for sample in [rows, long]:
        print(sum(int(x["total"]) for x in sample), sum(int(x["errors"]) for x in sample))
    print("Actual share of reads (%)")
    for p in "RMW":
        part = [x for x in rows if x["profile"] == p]
        print(p, 100 * sum(int(x["R"]) for x in part) / sum(int(x["total"]) for x in part))
    for k in ["loadcpu", "span", "err"]:
        vs = [float(r[k]) for r in rows]
        print(k, min(vs), median(vs), max(vs))


if __name__ == "__main__":
    verify()
