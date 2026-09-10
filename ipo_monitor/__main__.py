from __future__ import annotations

import sys

from .app import run
from .errors import MonitorError


def main() -> None:
    try:
        sent = run()
    except MonitorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print(f"Completed successfully; sent {sent} qualifying IPO alert(s).")


if __name__ == "__main__":
    main()

