"""The two local issue stores of the GitHub sync, rules 705 to 712, each of which gives a sync run its issues as
sync attributes with their twin fields, creates an issue, and writes one sync attribute or the twin field of one
issue. The store of CoDuck is the current state repository: it reads the catalog, and writes through the makers of
issues.py and the actions of comments.py under the name `WRITER`, on the agent's side, each change made over the
value it read. The store of files is the files that the pattern of a sync config matches: it reads each header with
tasks.parse_header, writes a header with tasks.with_field, and writes a file whole, skipping the write where the
file changed since it was read. A text is merged by lines through git.py."""

from __future__ import annotations

# The screen name under which the GitHub sync writes into CoDuck.
WRITER = "gh-sync"


class Skipped(Exception):
    """A write that a local issue store did not make: the file changed since it was read, or the issue in CoDuck
    holds another value than the one the write was made over."""


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the two local issue stores and the merge of a text.
# The GitHub sync: the board of a project and the archive of files.
# The GitHub sync: the comments of a mirrored thread.
