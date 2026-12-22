"""The person using this PC: name and picture, from the account itself."""

import getpass
import os
import pwd


def name():
    """The full name, or the login name."""
    try:
        entry = pwd.getpwuid(os.getuid())
        return entry.pw_gecos.split(",")[0].strip() or entry.pw_name
    except KeyError:
        return getpass.getuser()


def picture():
    """The account picture (AccountsService or ~/.face), or None."""
    for path in (f"/var/lib/AccountsService/icons/{getpass.getuser()}", os.path.expanduser("~/.face")):
        if os.path.isfile(path) and os.access(path, os.R_OK) and os.path.getsize(path) > 0:
            return path
    return None
