"""Run the matched subset in another time window, after restarting the stack."""

from pathlib import Path

from .matrix import plan


def subset():
    return [r for r in plan() if r[2:5] == (100, "M", 8) and r[5] <= 3]


if __name__ == "__main__":
    from .runner import run

    for args in subset():
        run(*args, directory=Path("out/repeat"))
