"""A sync run of the GitHub sync, rules 715 to 800: the lock that one sync run holds at a time, finishing the steps
that an earlier sync run of the sync config left open, the look at both sides, the plan, the agreement of the user,
the rounds, the execution of each step with its entries in the sync log, and the report. It also holds the
registration of a sync config with its checks against both sides, the loop of coduck gh sync watch, and the
recording of what the user chose for an open item or asked to try again. Its constants are read from the module at
each use."""

from __future__ import annotations

from dataclasses import dataclass

# Rounds of a plan and its execution that one sync run makes at most.
MAX_ROUNDS = 3
# The issues a machine creates on GitHub in an hour at most, which stays under GitHub's limit on creating content.
CREATES_PER_HOUR = 400
# Seconds between a write to GitHub and the next request.
WRITE_PAUSE = 1.0
# Seconds the first entry of a create that was cut off must be old before the issue it may have made is looked up.
DOUBT_SECONDS = 15
# Seconds before the newest change that a look read at which the next look starts.
MARGIN_SECONDS = 60
# Where CoDuck's page is served, for the link to the local issues that a plan prints.
ORIGIN = "http://localhost:8090"


@dataclass(frozen=True)
class Asked:
    """How a sync run asks for the agreement to its plan: terminal, where it asks the user; yes, where the user
    agreed beforehand; none, where its input is no terminal; or watch."""

    how: str


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the registration of a sync config.
# The GitHub sync: the sync run and its plan.
# The GitHub sync: the membership of the project of a project sync.
# The GitHub sync: the checks of assignable logins and milestones.
# The GitHub sync: the comments of a mirrored thread.
# The GitHub sync: the loop of watch.
# The GitHub sync: the open items, take and retry.
