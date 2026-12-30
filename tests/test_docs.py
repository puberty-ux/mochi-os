"""The documents: every link inside the project leads to something that is there, headings included."""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = [os.path.join(ROOT, f) for f in ("README.md", "CHANGES.md")] + glob.glob(os.path.join(ROOT, "docs/**/*.md"), recursive=True) + glob.glob(os.path.join(ROOT, "packaging/*.md"))


def words(path):
    with open(path, encoding="utf-8") as fh:
        return re.sub(r"(?ms)^\s*```.*?^\s*```", "", fh.read())


def anchors(path):
    """What GitHub makes of the headings."""
    seen, out = {}, set()
    for line in re.findall(r"(?m)^#{1,6} +(.*?) *#* *$", words(path)):
        name = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).lower()
        name = re.sub(r"[^\w\- ]", "", name).replace(" ", "-")
        seen[name] = seen.get(name, -1) + 1
        out.add(name + (f"-{seen[name]}" if seen[name] else ""))
    return out | set(re.findall(r'<a (?:id|name)="([^"]+)"', words(path)))


class Links(unittest.TestCase):
    def test_every_link_leads_somewhere(self):
        wrong = []
        for page in PAGES:
            for link in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"`[^`\n]*`", "", words(page))):
                if re.match(r"[a-z]+:", link):
                    continue
                file, _, heading = link.partition("#")
                target = os.path.normpath(os.path.join(os.path.dirname(page), file)) if file else page
                if not os.path.exists(target):
                    wrong.append((os.path.relpath(page, ROOT), link, "isn't there"))
                elif heading and target.endswith(".md") and heading not in anchors(target):
                    wrong.append((os.path.relpath(page, ROOT), link, "no such heading"))
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
