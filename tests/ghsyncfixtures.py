"""What the tests of the GitHub sync share, rules 715 to 809: a state repository with a product and issues; the
texts of the smallest sync configs, for CoDuck and for files; the stand-in for gh with the GitHub of the tests behind
it, in a folder of the test; a command of coduck gh sync run with that stand-in first on its PATH, in the child
Python of ghfixtures.syncing, which sets the pauses of a sync run to 0 first; a sync config written to the test's
folder and registered through the command; and one registered by hand, in the test's own process, with a pair made
by hand, for a test that asks GitHub nothing.

A test reads what the GitHub sync keeps through coduck.syncdb in its own process, which finds the database of the
test in the state folder that the fixture isolated names in the environment."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import ghfixtures as gh
import statefixtures as sf
from coduck import syncconfig, syncdb
from coduck.syncplan import Cached, Remote
from conftest import Result, environment

# The product whose issues the sync configs of the tests sync, and the repository on GitHub they sync them with.
PRODUCT = "1-work"
REPO = "acme/work"
# The issues of the state repository that seeded makes, two that a sync config for CoDuck selects by default and two
# that it leaves local, one in the inbox and one proposed.
ISSUES = {
    "1-fold-accents": sf.issue("Fold accents", product=PRODUCT, state="todo", text="Fold them when a note is searched."),
    "2-sort-by-date": sf.issue("Sort by date", product=PRODUCT, state="in progress", labels=["search"]),
    "3-crash-on-paste": sf.issue("Crash on paste", product=PRODUCT, state="inbox"),
    "4-dark-mode": sf.issue("Dark mode", product=PRODUCT, state="proposed"),
}


def state_files(issues: Mapping[str, str] = ISSUES, products: Mapping[str, str] | None = None) -> dict[str, str]:
    """The files of a state repository that holds the products given, by default PRODUCT alone, and the issues."""
    held = {PRODUCT: sf.product("Work")} if products is None else products
    return {f"products/{name}.md": text for name, text in held.items()} | {f"issues/{name}.md": text for name, text in issues.items()}


def seeded(isolated: sf.Isolated, issues: Mapping[str, str] = ISSUES, products: Mapping[str, str] | None = None) -> Path:
    """Makes the state repository of the test, default, with the products and the issues given; answers its path."""
    sf.seed(isolated, state_files(issues, products))
    return sf.state_path(isolated)


def coduck_config(product: str = PRODUCT, repo: str = REPO, more: str = "") -> str:
    """The smallest sync config for issues in CoDuck, a product sync of the product with the repository, and after it
    the tables given, as [sync]."""
    return f'format = 1\n\n[product.coduck]\nproduct = "{product}"\n\n[product.github]\nrepo = "{repo}"\n' + (f"\n{more}" if more else "")


def files_config(folder: Path, repo: str = REPO, more: str = "") -> str:
    """The smallest sync config for issues in files, a product sync of the Markdown files of the folder with the
    repository, and after it the tables given."""
    return f'format = 1\n\n[product.files]\nglob = "{folder}/*.md"\ncreate_in = "{folder}/{{number}}-{{slug}}.md"\n\n[product.github]\nrepo = "{repo}"\n' + (f"\n{more}" if more else "")


def kept(name: str, text: str, repository: str | None = None) -> None:
    """Registers the sync config of the text under the name by hand, in the test's own process, as coduck gh sync new
    keeps one once its checks held, with no issue status bound: for a test that asks GitHub nothing. The repository
    is the state repository of a sync config for CoDuck."""
    config = syncconfig.checked(syncconfig.parsed(text), Path.home())
    syncdb.Db().register(name, text.encode(), config, syncconfig.store_key(config, repository), repository, None, {})


def paired(name: str, file: Path, twin: str) -> None:
    """Makes a pair by hand, in the test's own process, as a sync run of the sync config for files leaves one: the
    issue file with its twin field, its pair in the pairs cache, and its twin as it was last read on GitHub, with
    another title. For a test of a command that reads a pair and asks GitHub nothing."""
    file.write_text(sf.thing([("state", "todo"), ("twin", twin)], "Fold accents", None))
    db = syncdb.Db()
    db.keep_pair(db.config(name)[0]["store_key"], Cached(str(file), twin, {}, None))
    db.keep_remote(Remote(twin, {"title": "Fold all accents", "text": "", "state": "open", "labels": frozenset()}, "I_1", gh.LOGIN, "2026-12-15T16:03:35Z", frozenset()), None)


@dataclass(frozen=True)
class Sync:
    """The stand-in for gh in its folder with the GitHub of the tests behind it, and the folder of the test that its
    sync configs are written to."""

    stand_in: gh.Gh
    github: gh.GitHub
    folder: Path

    def run(self, cwd: Path, *args: object, env: Mapping[str, str | None] | None = None, input: str | None = None, timeout: float = 60) -> Result:
        """Runs coduck with the arguments in the folder, in the child Python of ghfixtures.syncing, with the stand-in
        for gh first on its PATH and git alone behind it; answers its exit status and what it printed."""
        proc = subprocess.run(
            gh.syncing(*args),
            cwd=cwd,
            env=environment({**self.stand_in.env(), **(env or {})}),
            input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return Result(proc.returncode, proc.stdout, proc.stderr)

    def written(self, name: str, text: str) -> Path:
        """Writes the sync config of the text to NAME.toml in the test's folder; answers the file."""
        self.folder.mkdir(parents=True, exist_ok=True)
        file = self.folder / f"{name}.toml"
        file.write_text(text)
        return file

    def registered(self, name: str, text: str, *options: object) -> Path:
        """Writes the sync config and registers it under the name with coduck gh sync new, which must take it, with
        the options given before the name; answers the file."""
        file = self.written(name, text)
        ran = self.run(self.folder, "gh", "sync", "new", *options, name, file)
        assert ran.status == 0, f"coduck gh sync new {name} exited with {ran.status}: {ran.err.strip()}"
        return file


def started(tmp_path: Path) -> Sync:
    """The stand-in for gh and its GitHub in the folder gh of the test, with no repository yet, and the folder
    configs for the sync configs of the test."""
    stand_in = gh.stand_in(tmp_path / "gh")
    return Sync(stand_in, gh.GitHub(stand_in.folder), tmp_path / "configs")
