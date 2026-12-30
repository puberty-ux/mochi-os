#!/usr/bin/env python3
"""news.py [--json N | --rpm | --check VERSION]: CHANGES.md for everybody who needs it.

    --json N          the newest N versions, for the update source (Mochi shows them before somebody installs an update)
    --rpm             the package's own list of changes
    --check VERSION   is that the newest one here, and does it say something?"""
import datetime
import json
import os
import re
import sys

FILE = os.environ.get("MOCHI_CHANGES", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CHANGES.md"))


def versions():
    with open(FILE, encoding="utf-8") as fh:
        parts = re.split(r"(?m)^## ", fh.read())[1:]
    found = []
    for part in parts:
        head, body = part.split("\n", 1)
        number, day = re.fullmatch(r"(\S+) \((\d+ \w+ \d{4})\)", head.strip()).groups()
        lines = [" ".join(p.split()) for p in re.split(r"(?m)^- ", body)[1:]]
        found.append({"version": number, "day": datetime.datetime.strptime(day, "%d %B %Y").date().isoformat(), "news": lines})
    return found


def main(argv):
    all_of_them = versions()
    if argv[:1] == ["--json"]:
        print(json.dumps(all_of_them[:int(argv[1])], ensure_ascii=False, indent=1))
    elif argv == ["--rpm"]:
        for v in all_of_them:
            print(f"* {datetime.date.fromisoformat(v['day']):%a %b %d %Y} Mochi OS <https://github.com/puberty-ux/mochi-os> - {v['version'].replace('-', '~')}-1")
            print("\n".join("- " + line.replace("%", "%%") for line in v["news"]) + "\n")
    elif argv[:1] == ["--check"] and len(argv) == 2:
        newest = all_of_them[0]
        if argv[1].split("-")[0] != newest["version"] or not newest["news"]:       # (0.5-rc1 is on its way to 0.5)
            sys.exit(f"CHANGES.md begins with {newest['version']}, but this is {argv[1]}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
