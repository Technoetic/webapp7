#!/usr/bin/env python3
"""Keep the code in references/starter.md identical to examples/starter/.

A block belongs to a file when the line above the fence is <!-- file: src/js/update.js -->.
Without options the blocks are rewritten. With --check nothing is written and a difference fails.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "examples" / "starter"
GUIDE = ROOT / "plugins/webapp7/skills/webapp7/references/starter.md"
BLOCK = re.compile(r"(<!-- file: (?P<name>[\w./-]+) -->\n```(?P<lang>\w+)\n)(?P<code>.*?)(^```$)", re.S | re.M)


def render(text: str) -> tuple[str, list[str]]:
    names = []

    def replace(match):
        path = (APP / match["name"]).resolve()
        if not path.is_relative_to(APP.resolve()):
            raise ValueError("a block names a file outside the starter: " + match["name"])
        names.append(match["name"])
        return match[1] + path.read_text(encoding="utf-8").rstrip("\n") + "\n" + match[5]

    return BLOCK.sub(replace, text), names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Compare only.")
    options = parser.parse_args(argv)
    current = GUIDE.read_text(encoding="utf-8")
    wanted, names = render(current)
    if options.check:
        if current != wanted:
            print("ERROR: starter.md differs from examples/starter. Run python tools/sync_starter.py", file=sys.stderr)
            return 1
        print(f"OK: {len(names)} blocks are identical to examples/starter.")
        return 0
    GUIDE.write_text(wanted, encoding="utf-8", newline="\n")
    print(f"Wrote {len(names)} blocks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
