#!/usr/bin/env python3
"""filelist.py ROOT: the list of files for packaging/mochi-desktop.spec.

What lies in /etc belongs to the people, too: a file that somebody changed stays, and the new one is put beside it (.rpmnew). A folder is Mochi's if its path
says so; all others belong to Fedora's packages."""
import os
import sys

root = sys.argv[1].rstrip("/")
for folder, _, files in sorted(os.walk(root)):
    path = folder[len(root):]
    if "mochi" in path.lower():
        print(f'%dir %attr(0755, root, root) "{path}"')
    for name in sorted(files):
        file = f"{path}/{name}"
        mode = "0755" if os.access(f"{folder}/{name}", os.X_OK) else "0644"
        if os.path.islink(f"{folder}/{name}"):
            print(f'"{file}"')
        else:
            print(f'{"%config(noreplace) " if file.startswith("/etc/") else ""}%attr({mode}, root, root) "{file}"')
