from __future__ import annotations

import sys


class Report:
    def __init__(self) -> None:
        self.pending: list[str] = []

    def info(self, message: str) -> None:
        print(message, file=sys.stdout, flush=True)

    def warn(self, message: str) -> None:
        self.pending.append(message)

    def flush(self) -> None:
        for message in self.pending:
            print(f"warning: {message}", file=sys.stdout, flush=True)
        self.pending.clear()

    def error(self, message: str) -> None:
        print(f"error: {message}", file=sys.stderr, flush=True)
