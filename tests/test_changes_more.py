"""A change of many things, POST /api/changes, where the oracle tests do not decide: changes that cancel each other,
a later change made over what an earlier one made, the stamps of every thing a batch changed, the order of the checks,
the words for a change the route does not know, a batch without a web user or a state repository, the work a batch
does, which parses the store once and then only what its changes wrote, against a catalog built whole after each
change, the files a batch may change, a retry after another writer, a state repository that cannot be read, a clash
every time, and the commits of the commands, which run on the same changes as a batch and write what they wrote
before."""

import shutil
from datetime import datetime

import gitfixtures as g
import statecases as cases
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER, VERSION, rival_git

LIMITS = "a change of many things takes changes, a list of 1 to 500 changes"
ONE_ACTION = "a change of many things is one action"
UNKNOWN = "a change is an object that names its thing by kind, issue, project or product, and name, in full, and holds set, with value, or field, with add, remove or move"
SEED = sf.PRODUCTS | {
    "projects/1-p.md": sf.project("The page", issues=["1-a", "2-b", "3-c"], text="The brief."),
    "issues/1-a.md": sf.issue("A", labels=["defect"], text="The text of A."),
    "issues/2-b.md": sf.issue("B", state="todo"),
    "issues/3-c.md": sf.issue("C"),
}


def seeded(isolated, files=SEED):
    sf.seed(isolated, files)
    return sf.state_path(isolated)


def outcome(answer) -> tuple[int, object]:
    return answer.status, answer.json


def test_changes_that_cancel_each_other_write_nothing_though_each_wrote(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    files_before = sf.files_at(path)

    states = server.changes([sf.set_change("issue", "1-a", "state", "todo"), sf.set_change("issue", "1-a", "state", "inbox")])
    titles = server.changes([sf.set_change("issue", "2-b", "title", "B, renamed"), sf.set_change("issue", "2-b", "title", "B")])
    moves = server.changes([sf.move_change("project", "1-p", "issues", "3-c", before="1-a"), sf.move_change("project", "1-p", "issues", "3-c")])
    unchanged = sf.main(path)
    partly = server.changes([sf.set_change("issue", "1-a", "state", "todo"), sf.set_change("issue", "2-b", "state", "paused"), sf.set_change("issue", "1-a", "state", "inbox")])
    commit = g.commit_info(path, sf.MAIN)

    assert outcome(states) == (200, {"version": before, "results": [{"value": "todo", "wrote": True}, {"value": "inbox", "wrote": True}]})
    assert outcome(titles) == (200, {"version": before, "results": [{"value": "B, renamed", "wrote": True}, {"value": "B", "wrote": True}]})
    assert outcome(moves) == (200, {"version": before, "results": [{"was": ["1-a", "2-b", "3-c"], "items": ["3-c", "1-a", "2-b"], "wrote": True}, {"was": ["3-c", "1-a", "2-b"], "items": ["1-a", "2-b", "3-c"], "wrote": True}]})
    assert unchanged == before
    assert outcome(partly) == (200, {"version": g.version_of(path, commit.sha), "results": [{"value": "todo", "wrote": True}, {"value": "paused", "wrote": True}, {"value": "inbox", "wrote": True}]})
    assert commit.parents == [before]
    # The subject names every change that wrote, those whose writes the later ones undid among them.
    assert st.without_action(commit.message) == f"set state of issue 1-a to todo; set state of issue 2-b to paused; set state of issue 1-a to inbox\n\nRole: reviewer\nCoduck: {VERSION}\n"
    assert sf.changes(path, commit.sha) == {"issues/2-b.md": "M"}
    assert sf.files_at(path) == files_before | {"issues/2-b.md": sf.issue("B", state="paused")}


def test_a_later_change_is_made_over_what_an_earlier_change_made(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)

    state_over_main = server.changes([sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "1-a", "state", "paused", over="inbox")])
    text_over_main = server.changes([sf.set_change("issue", "1-a", "text", "One.", over="The text of A."), sf.set_change("issue", "1-a", "text", "Two.", over="The text of A.")])
    refused_at = sf.main(path)
    in_a_row = server.changes(
        [
            sf.set_change("issue", "1-a", "title", "A, renamed", over="A"),
            sf.set_change("issue", "1-a", "title", "A, again", over="A, renamed"),
            sf.set_change("issue", "1-a", "text", "One.", over="The text of A."),
            sf.set_change("issue", "1-a", "text", "Two.", over="One."),
        ]
    )

    # The value a refusal names is one that main never held: what the change before it made.
    assert outcome(state_over_main) == (409, {"error": "issue 1-a: issue 1-a has another state since it was read", "value": "todo", "change": 1})
    assert outcome(text_over_main) == (409, {"error": "issue 1-a: issue 1-a has another text since it was opened", "value": "One.", "conflict": "<<<<<<< this instance\nTwo.\n=======\nOne.\n>>>>>>> the remote\n", "change": 1})
    assert refused_at == before
    assert in_a_row.status == 200, in_a_row.body
    assert [result["wrote"] for result in in_a_row.json["results"]] == [True] * 4
    assert sf.file_at(path, "issues/1-a.md") == sf.issue("A, again", labels=["defect"], text="Two.")


def test_every_thing_a_batch_changed_is_stamped_with_its_commit(server, isolated):
    names = [f"{n}-i" for n in range(1, 13)]
    path = seeded(isolated, sf.PRODUCTS | {f"issues/{name}.md": sf.issue(f"Issue {name}") for name in names} | {"issues/13-i.md": sf.issue("Untouched")})

    answer = server.changes([sf.set_change("issue", name, "state", "todo") for name in names])
    written = int(datetime.fromisoformat(g.author_date(path, sf.MAIN)).timestamp())
    rows = {row["name"]: row for row in server.get("/api/issues").json["issues"]}
    eleventh = server.get("/api/issues/11-i").json["issue"]

    assert answer.status == 200, answer.body
    assert g.commit_info(path, sf.MAIN).message.startswith("set state of issue 1-i to todo; ")
    assert g.commit_info(path, sf.MAIN).message.split("\n", 1)[0].endswith("; and 2 more")
    # The stamps come from the files each commit changes, so the things the subject only counts are stamped too.
    assert {name: (rows[name]["created"], rows[name]["changed"]) for name in names} == {name: (sf.stamp(sf.T0), sf.stamp(written, REVIEWER, "reviewer")) for name in names}
    assert (eleventh["created"], eleventh["changed"]) == (sf.stamp(sf.T0), sf.stamp(written, REVIEWER, "reviewer"))
    assert rows["13-i"]["changed"] == sf.stamp(sf.T0)


def test_the_shape_of_every_change_comes_before_its_action_and_its_values_after(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    todo = sf.set_change("issue", "1-a", "state", "todo")
    crash = sf.add_change("issue", "1-a", "labels", ["crash"])

    shape_after_two_actions = server.changes([todo, crash, {"kind": "issue", "name": "2-b", "set": "state", "value": 3}])
    value_beside_another_action = server.changes([sf.set_change("issue", "2-b", "state", "done"), crash])
    many_of_one_action = server.changes([crash] * 3)

    assert outcome(shape_after_two_actions) == (400, {"error": "issue 2-b: a change of the state of an issue takes its value, text", "change": 2})
    assert outcome(value_beside_another_action) == (400, {"error": ONE_ACTION})
    assert many_of_one_action.status == 200
    assert [result["wrote"] for result in many_of_one_action.json["results"]] == [True, False, False]
    assert sf.subjects(path)[:2] == ["add crash to labels of issue 1-a", "Bring in the files"]
    assert sf.log(path)[1].sha == before


def test_the_words_for_a_change_the_route_does_not_know(server, isolated):
    path = seeded(isolated)
    before = sf.main(path)
    shapes = [
        ("set state of issue 1-a to todo", UNKNOWN),
        ({"kind": "issues", "name": "1-a", "set": "state", "value": "todo"}, UNKNOWN),
        ({"kind": "issue", "name": 1, "set": "state", "value": "todo"}, UNKNOWN),
        ({"kind": "issue", "name": "1-a", "add": ["crash"]}, f"issue 1-a: {UNKNOWN}"),
        ({"kind": "issue", "name": "1-a", "set": "owner", "value": "someone"}, "issue 1-a: set names a value of an issue: its title, state, product, twin, milestone or text"),
        ({"kind": "product", "name": "1-coduck", "set": ["origin"], "value": "x"}, "product 1-coduck: set names a value of a product: its title, origin or text"),
        ({"kind": "project", "name": "1-p", "field": "children", "add": ["1-a"]}, "project 1-p: field names a list of a project: its issues, labels or reviews"),
        ({"kind": "issue", "name": "1-a", "field": "labels", "add": "crash"}, "issue 1-a: a change of the labels of an issue takes add or remove, a list of items"),
        ({"kind": "issue", "name": "1-a", "set": "title", "value": "Mine", "over": None}, "issue 1-a: over is the title the change was made over, as text"),
    ]

    answers = [server.changes([shape]) for shape, _ in shapes]

    assert [outcome(answer) for answer in answers] == [(400, {"error": words, "change": 0}) for _, words in shapes]
    assert sf.main(path) == before


def test_a_batch_the_web_user_cannot_write_is_refused_as_a_single_write_is(start_server, isolated, tmp_path):
    path = seeded(isolated)
    before = sf.main(path)
    user = tmp_path / "user.gitconfig"
    user.write_text(f"[coduck]\n\twebuser = {REVIEWER}\n\tcliuser = {AGENT}\n")
    server = start_server({"GIT_CONFIG_COUNT": None, "GIT_CONFIG_GLOBAL": str(user)})
    # The server refuses to start with these names, so the state repository takes them once it runs.
    g.git(path, "config", "coduck.cliuser", REVIEWER.lower())

    batched = [server.changes([sf.set_change("issue", "1-a", "state", state)]) for state in ("todo", "done")]
    alone = [server.put("/api/issues/1-a/state", {"value": state}) for state in ("todo", "done")]
    # The shape of every change and its one action come before the name the server writes under.
    of_no_shape = server.changes([sf.set_change("issue", "1-a", "state", "todo"), {"kind": "issue", "name": "2-b", "set": "state"}])
    of_two_actions = server.changes([sf.set_change("issue", "1-a", "state", "todo"), sf.add_change("issue", "2-b", "labels", ["crash"])])

    assert [answer.status for answer in alone] == [409, 409]
    assert [outcome(answer) for answer in batched] == [outcome(answer) for answer in alone]
    assert "change" not in batched[0].json
    assert outcome(of_no_shape) == (400, {"error": "issue 2-b: a change of the state of an issue takes its value, text", "change": 1})
    assert outcome(of_two_actions) == (400, {"error": ONE_ACTION})
    assert sf.main(path) == before


def test_a_batch_without_a_state_repository_is_refused_and_makes_none(server, isolated):
    answer = server.changes([sf.set_change("issue", "1-a", "state", "todo")])
    empty = server.changes([])

    assert outcome(answer) == (404, {"error": "issue 1-a: there is no issue 1-a", "change": 0})
    assert outcome(empty) == (400, {"error": LIMITS})
    assert not sf.state_path(isolated).exists()


def counted(monkeypatch, issues) -> list[str]:
    """The path of every file of a thing parsed from now on, in the order they were parsed."""
    parsed: list[str] = []
    real = issues.read_thing

    def read_thing(kind, name, path, entry, data):
        parsed.append(path)
        return real(kind, name, path, entry, data)

    monkeypatch.setattr(issues, "read_thing", read_thing)
    return parsed


def test_a_batch_parses_the_store_once_and_then_only_the_files_it_wrote(isolated, monkeypatch):
    names = [f"{n}-i" for n in range(1, 301)]
    seeded(isolated, sf.PRODUCTS | {f"issues/{name}.md": sf.issue(f"Issue {name}") for name in names})
    issues, server, common = (sf.coduck_module(name) for name in ("issues", "server", "common"))
    files = len(names) + len(sf.PRODUCTS)
    # Every other change sets the state the issue holds, so it writes nothing.
    changes = [sf.set_change("issue", f"{n}-i", "state", "todo" if n % 2 else "inbox") for n in range(1, 201)]
    parsed = counted(monkeypatch, issues)

    batched = server.changed_many({"changes": changes})
    by_the_batch = list(parsed)
    parsed.clear()
    issues.set_value(common.Writer(REVIEWER, common.REVIEWER), "issue", "1-i", "state", "paused")

    assert [result["wrote"] for result in batched["results"]] == [n % 2 == 1 for n in range(1, 201)]
    assert len(by_the_batch) <= files + 100
    assert max(by_the_batch.count(name) for name in set(by_the_batch)) <= 2
    assert sorted(parsed) == sorted(f"issues/{name}.md" for name in names) + sorted(sf.PRODUCTS)


DEPENDS = sf.PRODUCTS | {
    "projects/1-p.md": sf.project("The page", labels=["planning"], issues=["1-a", "2-b", "98-lost"], text="The brief."),
    "issues/1-a.md": sf.issue("A", labels=["defect"], text="The text of A."),
    "issues/2-b.md": sf.issue("B", state="todo", blocked_by=["97-gone"]),
    "issues/3-c.md": sf.issue("C", children=["1-a", "99-gone"]),
    "issues/4-d.md": sf.issue("D", product="5-no-such-product"),
    "issues/i1-no-state.md": f"{cases.F}\nproduct: 1-coduck\n{cases.F}\n# Issue without state\n",
    "issues/stray.txt": "Not an issue.\n",
}
# Each a list of changes, made by the issues module given, whose later changes depend on what earlier ones made.
DEPENDING = {
    "a label added, taken out and another added": lambda i: [i.add_items_change("issue", "1-a", "labels", ["crash"]), i.remove_items_change("issue", "1-a", "labels", ["crash", "defect"]), i.add_items_change("issue", "1-a", "labels", ["slow page"])],
    "a child added, moved and another taken out": lambda i: [
        i.add_items_change("issue", "3-c", "children", ["4-d"]),
        i.move_item_change("issue", "3-c", "children", "4-d", "1-a"),
        i.remove_items_change("issue", "3-c", "children", ["99-gone"]),
        i.add_items_change("project", "1-p", "issues", ["4-d"], "2-b"),
        i.move_item_change("project", "1-p", "issues", "1-a"),
        i.remove_items_change("project", "1-p", "issues", ["98-lost"]),
    ],
    "a state set and set again over it, a title and a text the same": lambda i: [
        i.set_value_change("issue", "1-a", "state", "todo", "inbox"),
        i.set_value_change("issue", "1-a", "state", "paused", "todo"),
        i.set_value_change("issue", "1-a", "title", "A, renamed", "A"),
        i.set_value_change("issue", "1-a", "title", "A, again", "A, renamed"),
        i.set_text_change("issue", "1-a", "One.", over="The text of A."),
        i.set_text_change("issue", "1-a", "Two.", over="One."),
        i.set_value_change("project", "1-p", "state", "closed", "open"),
    ],
    "a blocker that closes a loop and an issue that is its own child": lambda i: [
        i.add_items_change("issue", "1-a", "blocked-by", ["2-b"]),
        i.add_items_change("issue", "2-b", "blocked-by", ["1-a"]),
        i.remove_items_change("issue", "2-b", "blocked-by", ["97-gone"]),
        i.add_items_change("issue", "3-c", "children", ["3-c"]),
        i.set_value_change("issue", "2-b", "state", "complete"),
    ],
    "a product named and changed": lambda i: [
        i.set_value_change("issue", "4-d", "product", "2-coducks-page"),
        i.add_items_change("product", "2-coducks-page", "labels", ["page"]),
        i.set_value_change("product", "2-coducks-page", "origin", "https://example.test/page"),
        i.set_value_change("product", "2-coducks-page", "origin", None),
    ],
    "a change that undoes the one before it": lambda i: [i.set_value_change("issue", "1-a", "state", "todo"), i.set_value_change("issue", "1-a", "state", "inbox"), i.add_items_change("issue", "1-a", "labels", ["defect"])],
    "a state set over the one an earlier change replaced": lambda i: [i.set_value_change("issue", "1-a", "state", "todo", "inbox"), i.set_value_change("issue", "1-a", "state", "paused", "inbox")],
    "a label taken out twice": lambda i: [i.add_items_change("issue", "1-a", "labels", ["crash"]), i.remove_items_change("issue", "1-a", "labels", ["crash"]), i.remove_items_change("issue", "1-a", "labels", ["crash"])],
    "a moved child taken out and then moved": lambda i: [i.remove_items_change("issue", "3-c", "children", ["1-a"]), i.move_item_change("issue", "3-c", "children", "1-a")],
    "an issue whose header cannot be read, after a write": lambda i: [i.add_items_change("issue", "1-a", "labels", ["crash"]), i.set_value_change("issue", "i1-no-state", "state", "todo")],
}


def test_a_batch_on_the_catalog_kept_up_to_date_answers_and_writes_what_one_built_whole_after_each_change_does(isolated, monkeypatch):
    seed = sf.seed(isolated, DEPENDS)
    path = sf.state_path(isolated)
    issues, state, common = (sf.coduck_module(name) for name in ("issues", "state", "common"))
    by = common.Writer(REVIEWER, common.REVIEWER)
    kept = issues.change_catalog
    compared = []
    seen: list[tuple] = []
    derived = ("problems", "projects_of", "parents_of", "blocking")

    def same(found, snapshot) -> bool:
        whole = issues.catalog(snapshot, stamps=False)
        return found == whole and all(getattr(found, part) == getattr(whole, part) for part in derived)

    def run(make) -> tuple:
        g.git(path, "update-ref", sf.MAIN, seed)
        seen.clear()
        try:
            found = state.write_many(by, make(issues))
        except common.Refused as refusal:
            return ("refused", type(refusal).__name__, str(refusal), getattr(refusal, "value", None), sf.main(path))
        finally:
            # A catalog that a later change made of an earlier one leaves the earlier one as it was.
            compared.extend((False, same(earlier, snapshot)) for snapshot, earlier in seen)
        commit = g.commit_info(path, sf.MAIN)
        written = None if found["version"] == seed else (st.without_action(commit.message), commit.tree, commit.parents)
        return ("written", found["results"], found["version"] == g.version_of(path, commit.sha), written)

    def checked(snapshot):
        found = kept(snapshot)
        seen.append((snapshot, found))
        compared.append((snapshot.earlier is not None, same(found, snapshot)))
        return found

    monkeypatch.setattr(issues, "change_catalog", checked)
    kept_up_to_date = {case: run(make) for case, make in DEPENDING.items()}
    monkeypatch.setattr(issues, "change_catalog", lambda snapshot: issues.catalog(snapshot, stamps=False))
    built_whole = {case: run(make) for case, make in DEPENDING.items()}

    assert kept_up_to_date == built_whole
    assert [case for case, (outcome, *_) in built_whole.items() if outcome == "refused"] == [
        "a state set over the one an earlier change replaced",
        "a label taken out twice",
        "a moved child taken out and then moved",
        "an issue whose header cannot be read, after a write",
    ]
    assert built_whole["a blocker that closes a loop and an issue that is its own child"][0] == "written"
    # Every catalog a change saw equals the one built whole of its snapshot, those kept up to date among them.
    assert all(same for _, same in compared)
    assert sum(after_a_write for after_a_write, _ in compared) >= 20


def test_a_change_of_many_things_changes_files_main_holds_and_a_new_thing_is_a_write_of_its_own(isolated):
    seed = sf.seed(isolated, DEPENDS)
    path = sf.state_path(isolated)
    issues, state, common = (sf.coduck_module(name) for name in ("issues", "state", "common"))
    by = common.Writer(REVIEWER, common.REVIEWER)

    def new_issue(snapshot):
        return state.Made("create issue 9-new", {"issues/9-new.md": sf.issue("New").encode()}, {"name": "9-new"})

    def stray(snapshot):
        return state.Made("set text of a stray file", {"issues/stray.txt": b"Changed by a change.\n"})

    refused = []
    for changes in ([new_issue, issues.set_value_change("issue", "1-a", "state", "todo")], [issues.set_value_change("issue", "1-a", "state", "todo"), new_issue]):
        try:
            state.write_many(by, changes)
        except ValueError as error:
            refused.append(str(error))
    after_the_refusals = sf.main(path)
    beside_a_stray = state.write_many(by, [stray, issues.set_value_change("issue", "1-a", "state", "todo"), issues.set_value_change("issue", "1-a", "state", "paused", "todo")])
    made = state.write(by, new_issue)

    assert refused == ["a change of many things changes files that main holds, and issues/9-new.md is none of them: a new thing is made by a write of its own"] * 2
    assert after_the_refusals == seed
    # A file that is no thing's holds nothing the catalog reads, so the changes after it read the catalog they would.
    assert [result["wrote"] for result in beside_a_stray["results"]] == [True, True, True]
    assert sf.file_at(path, "issues/1-a.md") == sf.issue("A", state="paused", labels=["defect"], text="The text of A.")
    assert made == {"version": g.version_of(path, sf.MAIN), "name": "9-new"}
    assert sf.changes(path, g.commit_of_version(path, sf.MAIN, made["version"])) == {"issues/9-new.md": "A"}


def test_a_retry_drops_a_change_that_another_writer_made_in_the_meantime(start_server, isolated, tmp_path):
    path = seeded(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    env, marker = rival_git(tmp_path, tmp_path, "issue", "add", "1-a", "labels", "crash")
    server = start_server(env)

    answer = server.changes([sf.add_change("issue", "1-a", "labels", ["crash"]), sf.add_change("issue", "2-b", "labels", ["crash"])])
    history = sf.log(path)

    assert marker.exists()
    assert outcome(answer) == (200, {"version": g.version_of(path, history[0].sha), "results": [{"was": ["crash"], "items": ["crash"], "wrote": False}, {"was": [], "items": ["crash"], "wrote": True}]})
    assert [(commit.author_name, commit.message.split("\n", 1)[0]) for commit in history[:2]] == [(REVIEWER, "add crash to labels of issue 2-b"), ("rival-agent", "add crash to labels of issue 1-a")]
    assert history[0].parents == [history[1].sha]
    assert sf.changes(path, history[0].sha) == {"issues/2-b.md": "M"}


def test_a_retry_in_which_no_change_writes_answers_the_version_of_the_other_writer(start_server, isolated, tmp_path):
    path = seeded(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    env, marker = rival_git(tmp_path, tmp_path, "issue", "set", "1-a", "state", "todo")
    server = start_server(env)

    answer = server.changes([sf.set_change("issue", "1-a", "state", "todo"), sf.set_change("issue", "2-b", "state", "inbox")])
    history = sf.log(path)

    assert marker.exists()
    assert outcome(answer) == (200, {"version": g.version_of(path, history[0].sha), "results": [{"value": "todo", "wrote": False}, {"value": "inbox", "wrote": False}]})
    assert [commit.author_name for commit in history] == ["rival-agent", sf.HAND]


def test_a_batch_on_a_state_repository_it_cannot_read_is_refused_as_a_single_write_is(server, isolated):
    sf.seed(isolated, SEED, format="2\n")
    path = sf.state_path(isolated)
    change = sf.set_change("issue", "1-a", "state", "todo")

    in_another_format = (server.changes([change]), server.put("/api/issues/1-a/state", {"value": "todo"}))
    shutil.rmtree(path)
    path.mkdir()
    (path / "notes.txt").write_text("No repository.\n")
    no_repository = (server.changes([change]), server.put("/api/issues/1-a/state", {"value": "todo"}))

    for batched, alone in (in_another_format, no_repository):
        assert outcome(batched) == outcome(alone)
        assert (batched.status, sorted(batched.json)) == (409, ["error"])
    assert "format 2" in in_another_format[0].json["error"]
    assert "no git repository" in no_repository[0].json["error"]


def test_a_batch_that_clashes_every_time_is_refused_as_a_whole(isolated, monkeypatch):
    seed = sf.seed(isolated, SEED)
    path = sf.state_path(isolated)
    git, common, server = (sf.coduck_module(name) for name in ("git", "common", "server"))
    tries = []

    def clash(git_dir, ref, new, old):
        tries.append(old)
        raise git.GitError(f"cannot lock ref '{ref}': is at {'0' * 40} but expected {old}")

    monkeypatch.setattr(git, "update_ref", clash)
    monkeypatch.setattr(common, "pause", lambda: None)
    try:
        server.changed_many({"changes": [sf.set_change("issue", "1-a", "state", "todo"), sf.set_change("issue", "2-b", "state", "paused")]})
    except common.Refused as error:
        refused = error

    assert (type(refused), server.status_of(refused), server.told(refused)) == (common.Refused, 409, {})
    assert str(refused) == f"could not add a commit to main of the state repository {path}: cannot lock ref 'refs/heads/main': is at {'0' * 40} but expected {seed}"
    assert tries == [seed] * common.ATTEMPTS
    assert sf.main(path) == seed


def test_a_change_of_a_list_answers_the_list_it_was_made_on(server, isolated):
    path = seeded(isolated)

    adds = server.changes([sf.add_change("issue", "1-a", "labels", ["crash"]), sf.add_change("issue", "1-a", "labels", ["slow page", "crash"]), sf.add_change("issue", "1-a", "labels", ["defect"])])
    moves = server.changes([sf.move_change("project", "1-p", "issues", "3-c", before="1-a"), sf.move_change("project", "1-p", "issues", "1-a")])
    removes = server.changes([sf.remove_change("issue", "1-a", "labels", ["crash"]), sf.remove_change("project", "1-p", "issues", ["2-b"])])
    alone = server.post("/api/issues/1-a/labels", {"add": ["page"]})

    labels = ["defect", "crash", "slow page"]
    assert adds.json["results"] == [
        {"was": ["defect"], "items": ["defect", "crash"], "wrote": True},
        {"was": ["defect", "crash"], "items": labels, "wrote": True},
        {"was": labels, "items": labels, "wrote": False},
    ]
    assert moves.json["results"] == [{"was": ["1-a", "2-b", "3-c"], "items": ["3-c", "1-a", "2-b"], "wrote": True}, {"was": ["3-c", "1-a", "2-b"], "items": ["3-c", "2-b", "1-a"], "wrote": True}]
    assert removes.json["results"] == [{"was": labels, "items": ["defect", "slow page"], "wrote": True}, {"was": ["3-c", "2-b", "1-a"], "items": ["3-c", "1-a"], "wrote": True}]
    assert outcome(alone) == (200, {"version": g.version_of(path, sf.MAIN), "was": ["defect", "slow page"], "items": ["defect", "slow page", "page"]})


def over(change: dict, items: list) -> dict:
    return change | {"over": items}


def test_a_change_of_a_list_may_name_the_list_it_was_made_over(server, isolated):
    path = seeded(isolated)
    labels = ["defect", "crash", "slow page"]
    board = ["2-b", "1-a", "3-c"]

    over_main = server.changes([over(sf.add_change("issue", "1-a", "labels", ["crash"]), ["defect"]), over(sf.add_change("issue", "1-a", "labels", ["slow page"]), ["defect", "crash"])])
    reordered = sf.hand_commit(path, {"projects/1-p.md": sf.project("The page", issues=["2-b", "1-a", "3-c"], text="The brief.")})
    stale_move = server.changes([over(sf.move_change("project", "1-p", "issues", "3-c", before="1-a"), ["1-a", "2-b", "3-c"])])
    over_an_earlier_change = server.changes([over(sf.add_change("issue", "1-a", "labels", ["page"]), labels), over(sf.add_change("issue", "1-a", "labels", ["docs"]), labels)])
    gone = server.changes([over(sf.remove_change("issue", "1-a", "labels", ["page"]), [*labels, "page"])])
    the_same = [server.changes([over(sf.add_change("issue", "1-a", "labels", ["defect"]), ["not", "its", "labels"]), over(sf.add_change("project", "1-p", "issues", ["3-c"]), ["1-a"])]), server.changes([over(sf.move_change("project", "1-p", "issues", "3-c"), ["1-a"])])]
    alone_stale = server.post("/api/projects/1-p/issues", {"move": "3-c", "before": "1-a", "over": ["1-a", "2-b", "3-c"]})
    after_the_refusals = sf.main(path)
    alone = server.post("/api/projects/1-p/issues", {"move": "3-c", "before": "2-b", "over": ["2-b", "1-a", "3-c"]})
    malformed = [server.post("/api/issues/1-a/labels", {"add": ["page"], "over": "defect"}), server.changes([over(sf.add_change("issue", "1-a", "labels", ["page"]), [1])])]

    assert [result["wrote"] for result in over_main.json["results"]] == [True, True]
    assert outcome(stale_move) == (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["2-b", "1-a", "3-c"], "change": 0})
    # A later change is made over what an earlier one made, which main never held.
    assert outcome(over_an_earlier_change) == (409, {"error": "issue 1-a: issue 1-a has other labels since they were read", "value": [*labels, "page"], "change": 1})
    # An item that is gone refuses the change as it does without over, before the list is compared.
    assert outcome(gone) == (409, {"error": "issue 1-a: page is not among the labels of issue 1-a", "change": 0})
    assert [outcome(answer) for answer in the_same] == [(200, {"version": reordered, "results": [{"was": labels, "items": labels, "wrote": False}, {"was": board, "items": board, "wrote": False}]}), (200, {"version": reordered, "results": [{"was": board, "items": board, "wrote": False}]})]
    assert outcome(alone_stale) == (409, {"error": "project 1-p has other issues since they were read", "value": ["2-b", "1-a", "3-c"]})
    assert after_the_refusals == reordered
    assert outcome(alone) == (200, {"version": g.version_of(path, sf.MAIN), "was": ["2-b", "1-a", "3-c"], "items": ["3-c", "2-b", "1-a"]})
    assert [outcome(answer) for answer in malformed] == [
        (400, {"error": "over is the labels the change was made over, as a list of items"}),
        (400, {"error": "issue 1-a: over is the labels the change was made over, as a list of items", "change": 0}),
    ]


def test_an_undo_of_a_list_change_is_built_from_was_and_made_over_items(server, isolated):
    path = seeded(isolated)
    original = sf.file_at(path, "projects/1-p.md")

    taken = server.changes([sf.remove_change("project", "1-p", "issues", ["2-b"])]).json["results"][0]
    put_back = server.changes([over(sf.add_change("project", "1-p", "issues", ["2-b"], before=taken["was"][taken["was"].index("2-b") + 1]), taken["items"])])
    restored = sf.file_at(path, "projects/1-p.md")
    moved = server.changes([sf.move_change("project", "1-p", "issues", "1-a")]).json["results"][0]
    by_hand = sf.hand_commit(path, {"projects/1-p.md": sf.project("The page", issues=["3-c", "2-b", "1-a"], text="The brief.")})
    moved_back = server.changes([over(sf.move_change("project", "1-p", "issues", "1-a", before=moved["was"][1]), moved["items"])])

    assert (taken["was"], taken["items"], put_back.status) == (["1-a", "2-b", "3-c"], ["1-a", "3-c"], 200)
    assert moved == {"was": ["1-a", "2-b", "3-c"], "items": ["2-b", "3-c", "1-a"], "wrote": True}
    assert restored == original
    assert outcome(moved_back) == (409, {"error": "project 1-p: project 1-p has other issues since they were read", "value": ["3-c", "2-b", "1-a"], "change": 0})
    assert sf.main(path) == by_hand


def test_a_retry_compares_a_list_with_what_it_was_made_over_again(start_server, isolated, tmp_path):
    path = seeded(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A", labels=["defect"])})
    env, marker = rival_git(tmp_path, tmp_path, "issue", "add", "1-a", "labels", "crash")
    server = start_server(env)

    answer = server.changes([over(sf.add_change("issue", "1-a", "labels", ["slow page"]), ["defect"])])

    assert marker.exists()
    assert outcome(answer) == (409, {"error": "issue 1-a: issue 1-a has other labels since they were read", "value": ["defect", "crash"], "change": 0})
    assert [commit.author_name for commit in sf.log(path)] == ["rival-agent", sf.HAND]


COMMANDED = {
    "products/1-coduck.md": sf.product("CoDuck", origin="https://example.test/coduck", labels=["defect"], text="Code reviews kept in git."),
    "products/2-coducks-page.md": sf.product("CoDuck's page"),
    "projects/1-p.md": sf.project("The page", labels=["planning"], issues=["1-a", "2-b"], text="The brief."),
    "issues/1-a.md": sf.issue("A", labels=["defect"], text="The text of A."),
    "issues/2-b.md": sf.issue("B", state="todo"),
    "issues/3-c.md": sf.issue("C", children=["1-a", "2-b"]),
    "issues/4-d.md": sf.issue("D"),
}


def test_every_command_writes_the_commit_it_wrote_before(coduck, note, isolated, tmp_path):
    path = seeded(isolated, COMMANDED)
    issue_text, brief, product_text = note("A new text.\n"), note("A new brief.\n"), note("Reviews kept in git.\n")
    commands = [
        (AGENT, ("issue", "set", "1-a", "title", "A,", "renamed"), "title of issue 1-a: A, renamed", "set title of issue 1-a", "issues/1-a.md"),
        (AGENT, ("issue", "set", "1", "state", "todo"), "state of issue 1-a: todo", "set state of issue 1-a to todo", "issues/1-a.md"),
        (AGENT, ("issue", "set", "1-a", "product", "2"), "product of issue 1-a: 2-coducks-page", "set product of issue 1-a to 2-coducks-page", "issues/1-a.md"),
        (AGENT, ("issue", "add", "1-a", "labels", "crash", "slow page"), "labels of issue 1-a: defect, crash, slow page", "add crash, slow page to labels of issue 1-a", "issues/1-a.md"),
        (AGENT, ("issue", "add", "-b", "2", "3-c", "children", "4"), "children of issue 3-c: 1-a, 4-d, 2-b", "add 4-d to children of issue 3-c", "issues/3-c.md"),
        (AGENT, ("issue", "add", "2-b", "blocked-by", "4-d"), "blocked-by of issue 2-b: 4-d", "add 4-d to blocked-by of issue 2-b", "issues/2-b.md"),
        (AGENT, ("issue", "add", "2-b", "pull-requests", "example/coduck#12"), "pull-requests of issue 2-b: example/coduck#12", "add example/coduck#12 to pull-requests of issue 2-b", "issues/2-b.md"),
        (AGENT, ("issue", "remove", "1-a", "labels", "defect"), "labels of issue 1-a: crash, slow page", "remove defect from labels of issue 1-a", "issues/1-a.md"),
        (AGENT, ("issue", "move", "-b", "1-a", "3-c", "children", "2-b"), "children of issue 3-c: 2-b, 1-a, 4-d", "move 2-b in children of issue 3-c", "issues/3-c.md"),
        (AGENT, ("issue", "text", "1-a", issue_text), "issue 1-a has a new text", "set text of issue 1-a", "issues/1-a.md"),
        ("triage-session", ("-n", "triage-session", "issue", "set", "4-d", "state", "paused"), "state of issue 4-d: paused", "set state of issue 4-d to paused", "issues/4-d.md"),
        (AGENT, ("project", "set", "1-p", "title", "The page, renamed"), "title of project 1-p: The page, renamed", "set title of project 1-p", "projects/1-p.md"),
        (AGENT, ("project", "set", "1-p", "state", "closed"), "state of project 1-p: closed", "set state of project 1-p to closed", "projects/1-p.md"),
        (AGENT, ("project", "set", "1-p", "product", "2-coducks-page"), "product of project 1-p: 2-coducks-page", "set product of project 1-p to 2-coducks-page", "projects/1-p.md"),
        (AGENT, ("project", "add", "-b", "2-b", "1-p", "issues", "3-c"), "issues of project 1-p: 1-a, 3-c, 2-b", "add 3-c to issues of project 1-p", "projects/1-p.md"),
        (AGENT, ("project", "add", "1-p", "labels", "page"), "labels of project 1-p: planning, page", "add page to labels of project 1-p", "projects/1-p.md"),
        (AGENT, ("project", "remove", "1-p", "issues", "1-a"), "issues of project 1-p: 3-c, 2-b", "remove 1-a from issues of project 1-p", "projects/1-p.md"),
        (AGENT, ("project", "move", "1-p", "issues", "3-c"), "issues of project 1-p: 2-b, 3-c", "move 3-c in issues of project 1-p", "projects/1-p.md"),
        (AGENT, ("project", "text", "1-p", brief), "project 1-p has a new text", "set text of project 1-p", "projects/1-p.md"),
        (AGENT, ("product", "set", "1-coduck", "title", "CoDuck, the tool"), "title of product 1-coduck: CoDuck, the tool", "set title of product 1-coduck", "products/1-coduck.md"),
        (AGENT, ("product", "set", "1-coduck", "origin", "https://example.test/duck"), "origin of product 1-coduck: https://example.test/duck", "set origin of product 1-coduck to https://example.test/duck", "products/1-coduck.md"),
        (AGENT, ("product", "unset", "1-coduck", "origin"), "origin of product 1-coduck: none", "remove origin of product 1-coduck", "products/1-coduck.md"),
        (AGENT, ("product", "add", "1-coduck", "labels", "crash"), "labels of product 1-coduck: defect, crash", "add crash to labels of product 1-coduck", "products/1-coduck.md"),
        (AGENT, ("product", "remove", "1-coduck", "labels", "defect"), "labels of product 1-coduck: crash", "remove defect from labels of product 1-coduck", "products/1-coduck.md"),
        (AGENT, ("product", "text", "1-coduck", product_text), "product 1-coduck has a new text", "set text of product 1-coduck", "products/1-coduck.md"),
    ]

    written = []
    expected = []
    for by, args, out, subject, file in commands:
        before = sf.main(path)
        result = coduck(tmp_path, *args)
        commit = g.commit_info(path, sf.MAIN)
        written.append((sf.outcome(result), commit.parents, commit.author_name, commit.author_email, commit.committer_name, st.without_action(commit.message), st.without_action_trailer(g.trailers(path, commit.sha)), sf.changes(path, commit.sha)))
        expected.append(((0, f"{out}\n", ""), [before], by, "", by, f"{subject}\n\nRole: agent\nCoduck: {VERSION}\n", ["Role: agent", f"Coduck: {VERSION}"], {file: "M"}))
    last = sf.main(path)
    again = coduck(tmp_path, "issue", "set", "1-a", "state", "todo")

    assert written == expected
    assert sf.outcome(again) == (0, "state of issue 1-a: todo\n", "")
    assert sf.main(path) == last
    assert sf.files_at(path) == sf.files_at(path, f"{last}~{len(commands)}") | {
        "products/1-coduck.md": sf.product("CoDuck, the tool", labels=["crash"], text="Reviews kept in git."),
        "projects/1-p.md": sf.project("The page, renamed", product="2-coducks-page", state="closed", labels=["planning", "page"], issues=["2-b", "3-c"], text="A new brief."),
        "issues/1-a.md": sf.issue("A, renamed", product="2-coducks-page", state="todo", labels=["crash", "slow page"], text="A new text."),
        "issues/2-b.md": sf.issue("B", state="todo", blocked_by=["4-d"], pull_requests=["example/coduck#12"]),
        "issues/3-c.md": sf.issue("C", children=["2-b", "1-a", "4-d"]),
        "issues/4-d.md": sf.issue("D", state="paused"),
    }
