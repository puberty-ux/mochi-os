"""Find files by name for the launcher.

Looks through the home folder's normal folders (not hidden ones), a few
levels deep, on a background thread, and remembers the names for a while so
typing stays instant. Nothing is read from inside files and nothing leaves
the PC."""

import os
import threading
import time

from mochi_apps import fold

DEPTH = 5
LIMIT = 40000
FRESH = 60          # seconds before the list is read again
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "snap", "go"}


class Index:
    def __init__(self, root=None):
        self.root = root or os.path.expanduser("~")
        self.entries = []           # (folded name, path, is folder)
        self.read_at = 0.0
        self.lock = threading.Lock()

    def read(self):
        found, queue = [], [(self.root, 0)]
        while queue and len(found) < LIMIT:
            folder, depth = queue.pop(0)
            try:
                with os.scandir(folder) as it:
                    for e in it:
                        if e.name.startswith("."):
                            continue
                        is_dir = e.is_dir(follow_symlinks=False)
                        found.append((fold(e.name), e.path, is_dir))
                        if is_dir and depth < DEPTH and e.name not in SKIP:
                            queue.append((e.path, depth + 1))
            except OSError:
                continue
        self.entries, self.read_at = found, time.monotonic()
        return found

    def refresh(self, done=None):
        """Read again in the background if the list is old."""
        if time.monotonic() - self.read_at < FRESH or not self.lock.acquire(blocking=False):
            return

        def work():
            try:
                self.read()
            finally:
                self.lock.release()
            if done:
                done()
        threading.Thread(target=work, daemon=True).start()

    def search(self, query, limit=6):
        """[(path, is folder)]: names that start with the words first, then short paths."""
        words = fold(query).split()
        if not words or len("".join(words)) < 2:
            return []
        hits = []
        for name, path, is_dir in self.entries:
            if all(w in name for w in words):
                start = name.startswith(words[0])
                hits.append((not start, path.count("/"), len(name), path, is_dir))
        hits.sort()
        return [(h[3], h[4]) for h in hits[:limit]]
