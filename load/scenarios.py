"""Deterministic operation stream for one virtual user."""

from random import Random

WRITE_PERCENT = {"R": 10, "M": 50, "W": 90}


class Scenario:
    def __init__(self, profile, user, repeat, warm):
        self.rng = Random(repeat * 10000 + user)
        self.user = user
        self.base = 4000 if warm else 0
        self.write_percent = WRITE_PERCENT[profile]
        self.created = False

    def next_operation(self):
        value = self.rng.randrange(100)
        if value >= self.write_percent:
            return 0, self.base + self.rng.randrange(3000)
        if value < self.write_percent // 2:
            return 2, self.base + 3000 + self.user
        return (3 if self.created else 1), self.base + 20000 + self.user

    def accept(self, operation):
        if operation in (1, 3):
            self.created = operation == 1
