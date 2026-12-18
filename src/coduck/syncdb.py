"""What the GitHub sync keeps on a machine, rules 675 to 679, in the folder gh-sync of CoDuck's state folder, outside
every state repository, backup and migration: one SQLite database, sync.db, for every sync config and every local
issue store, with the registered sync configs, the pairs cache with the sync base of each pair, every issue read on
GitHub with the values it had, the issue statuses of each repository, the sync log, which only grows, and the
choices and failures that wait; and beside it the sync configs as registered, configs/NAME.toml, the lock that one
sync run holds at a time, and the folder of open items of each sync config, open/NAME/, written whole after every
sync run. The module brings the database to a newer format itself when it opens it. It runs no git and no gh."""

from __future__ import annotations

from coduck import common

FOLDER = "gh-sync"
FORMAT = 1


class Busy(common.Refused):
    """A sync run that is refused because another one holds the lock."""


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the database, the registered sync configs and the lock.
# The GitHub sync: the folder of open items.
