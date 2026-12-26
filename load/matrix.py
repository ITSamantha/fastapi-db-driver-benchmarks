import random
from itertools import product


def plan():
    for rep in range(1, 11):
        rng = random.Random(3100 + rep)
        blocks = (
            list(product(["pg", "my", "sq"], [10, 50, 100, 500], "RMW"))
            if rep <= 3
            else [(d, 100, "M") for d in ["pg", "my", "sq"]]
        )
        rng.shuffle(blocks)
        for db, n, p in blocks:
            modes = [("a", 8), ("s", 8), ("b", 8)]
            if db != "sq" and n == 100 and p == "M" and rep <= 3:
                modes.extend([("a", 2), ("a", 32)])
            rng.shuffle(modes)
            for m, s in modes:
                yield db, m, n, p, s, rep, 10


if __name__ == "__main__":
    from .runner import run

    for args in plan():
        run(*args)
