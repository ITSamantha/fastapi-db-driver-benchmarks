"""Direct driver occupancy measurements, separate from the primary series."""

import random
from pathlib import Path

if __name__ == "__main__":
    from .runner import run

    for repeat in range(1, 4):
        for db in ("pg", "my"):
            sizes = [2, 8, 32]
            random.Random(4300 + repeat).shuffle(sizes)
            for size in sizes:
                run(db, "a", 100, "M", size, repeat, 10, Path("out/control"))
