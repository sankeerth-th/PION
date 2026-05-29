#!/usr/bin/env python3
from __future__ import annotations

import sys
import webbrowser


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: open_browser.py <url>")
        return 1
    webbrowser.open(sys.argv[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
