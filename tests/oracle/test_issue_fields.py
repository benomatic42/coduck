"""Rules 585 to 589: the fields twin, milestone and assignees of an issue. The header of an issue may hold twin, the
issue on GitHub it is paired with, as owner/repo#N with N of 1 or more, and milestone, one value each, and assignees,
a list; all three are optional, a change of another field keeps them as written, and the state repository stays in
format 1. issue set takes the twin and never the milestone, issue unset empties the twin, and issue add and remove
take assignees. issue show and its -j give the three as fields of their own, and the page shows them as it shows every
field of a header, as written. POST /api/changes and the single routes take them as they take the other fields."""

import json

import pytest
from playwright.sync_api import expect

import statecases as cases
import statefixtures as sf
from coduck import tasks
from pagefixtures import cd

F = cases.F
NAME = "19-x"
PATH = f"issues/{NAME}.md"
TITLE = "Wait never returns"
TWIN = "owner/repo#12"
OTHER_TWIN = "other-owner/the.repo_x#3"
MILESTONE = "1.8.0"
ASSIGNEES = ["ada", "grace hopper"]
THREE = ("twin", "milestone", "assignees")
X = {PATH: sf.issue(TITLE, text="The text.")}
WITH_THE_THREE = sf.issue(TITLE, labels=["defect"], twin=TWIN, milestone=MILESTONE, assignees=ASSIGNEES, owner="someone", text="The text.")
# A word that starts with a hyphen is the value only after the two hyphens that end the options.
DOUBLE = "-" * 2
TAKEN = ["a/b#1", "owner-1/repo.name_x#120"]
# what is wrong with it, and a value that is no twin
REFUSED = [
    ("the number 0", "a/b#0"),
    ("no number", "a/b"),
    ("no repository", "#3"),
    ("a number that starts with 0", "a/b#01"),
    ("the address of its page", "https://github.com/a/b/issues/1"),
    ("a blank", "a/b #1"),
    ("an owner that starts with a hyphen", "-a/b#1"),
]


def no_twin(value: str) -> str:
    return f'"{value}" is no twin in the form owner/repo#N, with N of 1 or more'


def by_hand(*lines: str) -> str:
    """An issue's file with the lines given in its header, after its product and state."""
    return f"{F}\nproduct: 1-coduck\nstate: todo\n" + "".join(f"{line}\n" for line in lines) + f"{F}\n# {TITLE}\n"


def problems_of(file: str) -> list[tuple[str, str, str | None]]:
    """The problems of the state repository that holds the file as the issue, each with its group and its field."""
    return [(sf.problem_line(problem), problem.group, problem.field) for problem in sf.catalog(sf.PRODUCTS | {PATH: file}).problems]


def subjects_since(path, before: str | None) -> list[str]:
    """The subjects of the commits on main after the commit given, the oldest first."""
    found = sf.log(path)
    newer = found[: next(at for at, commit in enumerate(found) if commit.sha == before)]
    return [commit.message.split("\n", 1)[0] for commit in reversed(newer)]


def usage_error(result) -> tuple[int, str, bool]:
    return result.status, result.out, result.err.startswith("usage: ")


@pytest.mark.parametrize("value", TAKEN)
def test_a_twin_names_an_issue_as_owner_repo_and_its_number(coduck, isolated, tmp_path, value):
    """Rule 586."""
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)

    set_ = coduck(tmp_path, "issue", "set", "19", "twin", value)

    assert sf.outcome(set_) == (0, f"twin of issue {NAME}: {value}\n", "")
    assert sf.file_at(path, PATH) == sf.issue(TITLE, twin=value, text="The text.")
    assert problems_of(sf.file_at(path, PATH)) == []


@pytest.mark.parametrize("value", [pytest.param(value, id=why) for why, value in REFUSED])
def test_a_value_that_is_no_twin_is_refused_and_is_a_problem_of_a_file_that_holds_it(coduck, isolated, tmp_path, value):
    """Rules 585 and 586: set refuses it, and a file that holds it, written by hand, has one problem, of the group
    field, and uses none of its fields."""
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)
    before = sf.main(path)

    refused = coduck(tmp_path, "issue", "set", "19", "twin", *([DOUBLE] if value.startswith("-") else []), value)
    found = sf.catalog(sf.PRODUCTS | {PATH: by_hand("labels:", "  - defect", f"twin: {value}")})

    assert sf.outcome(refused) == (1, "", f"coduck: {no_twin(value)}\n")
    assert sf.main(path) == before
    assert [(sf.problem_line(problem), problem.group, problem.field) for problem in found.problems] == [(f"{PATH}:6: {no_twin(value)}", "field", "twin")]
    assert (found.things["issue"][NAME].usable, found.things["issue"][NAME].items("labels")) == (False, [])


def test_the_three_fields_are_optional_and_the_twin_and_the_milestone_take_one_value():
    """Rule 585: a file without them, or with one of them empty, has no problem, and neither has a twin as a list on
    lines of one item, which every field of one value may be; two values or a value in brackets where the twin or the
    milestone goes is one, and so is a milestone of blanks alone."""
    fine = {
        "none of the three": by_hand(),
        "all three": by_hand(f"twin: {TWIN}", f"milestone: {MILESTONE}", "assignees:", "  - ada", "  - grace hopper"),
        "assignees in brackets": by_hand("assignees: [ada, grace hopper]"),
        "one assignee as a value": by_hand("assignees: ada"),
        "a twin as a list of one item on a line": by_hand("twin:", f"  - {TWIN}"),
        "an empty twin": by_hand("twin:"),
        "an empty twin in quotes": by_hand('twin: ""'),
        "an empty milestone": by_hand("milestone: []"),
        "no assignees": by_hand("assignees:"),
        "a milestone of several words": by_hand("milestone: The first release"),
    }
    wrong = {
        "two twins": (by_hand(f"twin: [{TWIN}, {OTHER_TWIN}]"), f"{PATH}:4: twin takes one value", "twin"),
        "a twin in brackets": (by_hand(f"twin: [{TWIN}]"), f"{PATH}:4: twin takes one value", "twin"),
        "two milestones": (by_hand("milestone:", "  - 1.8.0", "  - 1.9.0"), f"{PATH}:4: milestone takes one value", "milestone"),
        "a milestone of blanks": (by_hand('milestone: "  "'), f"{PATH}:4: the milestone holds no more than space", "milestone"),
    }

    assert {case: problems_of(file) for case, file in fine.items() if problems_of(file)} == {}
    assert {case: problems_of(file) for case, (file, _, _) in wrong.items()} == {case: [(words, "field", field)] for case, (_, words, field) in wrong.items()}


def test_the_catalog_reads_the_three_fields():
    """Rule 585: what the fields hold is read as the value of the twin and of the milestone and as the items of the
    assignees, each once. The twin and the milestone are read as every field of one value is: a list on lines of
    one item gives that item, and an empty value, in quotes too, is none."""
    files = {
        PATH: by_hand(f"twin: {TWIN}", f"milestone: {MILESTONE}", "assignees: [ada, grace hopper, ada]"),
        "issues/20-y.md": by_hand(),
        "issues/21-z.md": by_hand("twin:", f"  - {TWIN}", "milestone:", f"  - {MILESTONE}"),
        "issues/22-w.md": by_hand('twin: ""', "milestone: ''", "assignees: []"),
    }
    held = sf.catalog(sf.PRODUCTS | files).things["issue"]

    assert {name: (thing.value("twin"), thing.value("milestone"), thing.items("assignees")) for name, thing in held.items()} == {
        NAME: (TWIN, MILESTONE, ASSIGNEES),
        "20-y": (None, None, []),
        "21-z": (TWIN, MILESTONE, []),
        "22-w": (None, None, []),
    }
    assert [thing.usable for thing in held.values()] == [True] * 4


def test_a_change_of_another_field_keeps_the_three_as_written_and_the_format_stays_1(coduck, isolated, tmp_path):
    """Rule 585."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: WITH_THE_THREE})
    path = sf.state_path(isolated)

    state = coduck(tmp_path, "issue", "set", "19", "state", "todo")
    label = coduck(tmp_path, "issue", "add", "19", "labels", "crash")
    title = coduck(tmp_path, "issue", "set", "19", "title", "The", "wait", "never", "returns")
    problems = coduck(tmp_path, "state", "problems", "-j")

    assert [sf.outcome(result) for result in (state, label, title)] == [
        (0, f"state of issue {NAME}: todo\n", ""),
        (0, f"labels of issue {NAME}: defect, crash\n", ""),
        (0, f"title of issue {NAME}: The wait never returns\n", ""),
    ]
    assert sf.file_at(path, PATH) == WITH_THE_THREE.replace("state: inbox\n", "state: todo\n").replace("  - defect\n", "  - defect\n  - crash\n").replace(f"# {TITLE}\n", "# The wait never returns\n")
    assert sf.file_at(path, "format") == "1\n"
    assert json.loads(problems.out)["problems"] == []


def test_set_writes_the_twin_and_unset_empties_it(coduck, isolated, tmp_path):
    """Rules 586 and 587."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: sf.issue(TITLE, labels=["defect"], owner="someone", text="The text.")})
    path = sf.state_path(isolated)
    start = sf.main(path)
    before = sf.file_at(path, PATH)

    set_ = coduck(tmp_path, "issue", "set", "19", "twin", TWIN)
    after_set = sf.file_at(path, PATH)
    again = coduck(tmp_path, "issue", "set", "19", "twin", TWIN)
    other = coduck(tmp_path, "-n", "sync-session", "issue", "set", "19", "twin", OTHER_TWIN)
    after_other = sf.file_at(path, PATH)
    unset = coduck(tmp_path, "issue", "unset", "19", "twin")
    after_unset = sf.file_at(path, PATH)
    written = sf.main(path)
    unset_again = coduck(tmp_path, "issue", "unset", "19", "twin")

    assert [sf.outcome(result) for result in (set_, again, other, unset, unset_again)] == [
        (0, f"twin of issue {NAME}: {TWIN}\n", ""),
        (0, f"twin of issue {NAME}: {TWIN}\n", ""),
        (0, f"twin of issue {NAME}: {OTHER_TWIN}\n", ""),
        (0, f"twin of issue {NAME}: none\n", ""),
        (0, f"twin of issue {NAME}: none\n", ""),
    ]
    assert after_set == before.replace(f"owner: someone\n{F}\n", f"owner: someone\ntwin: {TWIN}\n{F}\n")
    assert after_other == after_set.replace(f"twin: {TWIN}\n", f"twin: {OTHER_TWIN}\n")
    assert after_unset == before
    assert subjects_since(path, start) == [f"set twin of issue {NAME} to {TWIN}", f"set twin of issue {NAME} to {OTHER_TWIN}", f"remove twin of issue {NAME}"]
    assert [sf.changes(path, commit.sha) for commit in sf.log(path)[:3]] == [{PATH: "M"}] * 3
    assert sf.log(path)[1].author_name == "sync-session"
    assert sf.main(path) == written


def test_no_command_sets_the_milestone_and_unset_takes_the_twin_alone(coduck, isolated, tmp_path):
    """Rules 586 and 587: the milestone is a field of no command, unset takes no other field and no value, and the
    help of an issue lists unset and names the twin alone there."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: sf.issue(TITLE, milestone=MILESTONE, twin=TWIN)})
    path = sf.state_path(isolated)
    before = sf.main(path)

    usage = [
        coduck(tmp_path, "issue", *words)
        for words in (
            ("set", "19", "milestone", "1.9.0"),
            ("unset", "19", "milestone"),
            ("add", "19", "milestone", "1.9.0"),
            ("remove", "19", "milestone", MILESTONE),
            ("unset", "19", "state"),
            ("unset", "19", "title"),
            ("unset", "19", "assignees"),
            ("unset", "19", "twin", TWIN),
            ("unset", "19"),
            ("set", "19", "twin"),
            ("add", "19", "twin", TWIN),
        )
    ]
    of_issue, of_set, of_unset = (coduck(tmp_path, "issue", *words, "-h") for words in ((), ("set",), ("unset",)))

    assert [usage_error(result) for result in usage] == [(2, "", True)] * len(usage)
    assert sf.main(path) == before
    assert [result.status for result in (of_issue, of_set, of_unset)] == [0, 0, 0]
    assert [line.split()[0] for line in of_issue.out.split("\n") if line.startswith("  ") and line.split()[0] in ("set", "unset", "add")] == ["set", "unset", "add"]
    assert ("twin" in of_set.out, "milestone" in of_set.out) == (True, False)
    assert ("twin" in of_unset.out, [field for field in ("title", "state", "product", "milestone", "assignees", "origin") if field in of_unset.out]) == (True, [])
    assert of_unset.out.split("\n")[0] == "usage: coduck issue unset [-h] ISSUE FIELD"


def test_assignees_are_added_and_removed(coduck, isolated, tmp_path):
    """Rule 586."""
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)
    start = sf.main(path)
    before = sf.file_at(path, PATH)

    added = coduck(tmp_path, "issue", "add", "19", "assignees", "ada", "grace hopper")
    after_added = sf.file_at(path, PATH)
    again = coduck(tmp_path, "issue", "add", "19", "assignees", " ada ", "lin")
    removed = coduck(tmp_path, "issue", "remove", "19", "assignees", "ada")
    written = sf.head(path)
    refused = [
        coduck(tmp_path, "issue", "add", "19", "assignees", " "),
        coduck(tmp_path, "issue", "add", "19", "assignees", "two\nlines"),
        coduck(tmp_path, "issue", "remove", "19", "assignees", "nobody"),
    ]
    usage = [coduck(tmp_path, "issue", *words) for words in (("add", "-b", "lin", "19", "assignees", "ada"), ("move", "19", "assignees", "lin"))]
    after_refused = sf.main(path)
    last = coduck(tmp_path, "issue", "remove", "19", "assignees", "grace hopper", "lin")

    assert [sf.outcome(result) for result in (added, again, removed, last)] == [
        (0, f"assignees of issue {NAME}: ada, grace hopper\n", ""),
        (0, f"assignees of issue {NAME}: ada, grace hopper, lin\n", ""),
        (0, f"assignees of issue {NAME}: grace hopper, lin\n", ""),
        (0, f"assignees of issue {NAME}: none\n", ""),
    ]
    assert after_added == sf.issue(TITLE, assignees=ASSIGNEES, text="The text.")
    assert sf.file_at(path, PATH) == before
    assert subjects_since(path, start) == [
        f"add ada, grace hopper to assignees of issue {NAME}",
        f"add lin to assignees of issue {NAME}",
        f"remove ada from assignees of issue {NAME}",
        f"remove grace hopper, lin from assignees of issue {NAME}",
    ]
    assert [sf.outcome(result) for result in refused] == [
        (1, "", "coduck: an assignee is one line without control characters that holds more than space: ' '\n"),
        (1, "", "coduck: an assignee is one line without control characters that holds more than space: 'two\\nlines'\n"),
        (1, "", f"coduck: nobody is not among the assignees of issue {NAME}\n"),
    ]
    assert [(result.status, result.out) for result in usage] == [(2, "")] * 2
    assert after_refused == written


def test_show_prints_the_three_as_fields_of_their_own(coduck, server, isolated, tmp_path):
    """Rule 588: each on a line of its own where it holds a value, none of them among the other fields, and in the
    JSON each under its own key beside the fields as written; the JSON of an issue that holds none of the three has
    none of the keys, and so is what it was before the fields came."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: WITH_THE_THREE, "issues/20-y.md": sf.issue("Without them", owner="someone")})
    path = sf.state_path(isolated)

    shown = coduck(tmp_path, "issue", "show", "19")
    without = coduck(tmp_path, "issue", "show", "20")
    as_json = {name: coduck(tmp_path, "issue", "show", "-j", name) for name in ("19", "20")}
    views = {name: json.loads(result.out)["issue"] for name, result in as_json.items()}

    assert sf.outcome(shown) == (
        0,
        "\n".join(
            [
                f"issue {NAME}: {TITLE}",
                "product: 1-coduck (CoDuck)",
                "state: inbox",
                "labels: defect",
                "assignees: ada, grace hopper",
                f"milestone: {MILESTONE}",
                f"twin: {TWIN}",
                "other fields:",
                "  owner: someone",
                f"created by {sf.HAND} at {sf.iso(sf.T0)}",
                f"changed by {sf.HAND} at {sf.iso(sf.T0)}",
                "",
                "  The text.",
                "",
                f"version: {sf.main(path)}",
                "",
            ]
        ),
        "",
    )
    assert without.out.split("\n")[:5] == ["issue 20-y: Without them", "product: 1-coduck (CoDuck)", "state: inbox", "other fields:", "  owner: someone"]
    assert {key: views["19"].get(key) for key in THREE} == {"twin": TWIN, "milestone": MILESTONE, "assignees": ASSIGNEES}
    assert [key for key in THREE if key in views["20"]] == []
    assert sorted(set(views["19"]) - set(views["20"])) == sorted(THREE)
    assert views["19"]["fields"] == [
        {"key": "product", "line": 2, "value": "1-coduck"},
        {"key": "state", "line": 3, "value": "inbox"},
        {"key": "labels", "line": 4, "items": ["defect"]},
        {"key": "twin", "line": 6, "value": TWIN},
        {"key": "milestone", "line": 7, "value": MILESTONE},
        {"key": "assignees", "line": 8, "items": ASSIGNEES},
        {"key": "owner", "line": 11, "value": "someone"},
    ]
    assert {name: json.loads(result.out) for name, result in as_json.items()} == {"19": server.get(f"/api/issues/{NAME}").json, "20": server.get("/api/issues/20-y").json}


def test_the_single_routes_take_the_twin_the_milestone_and_the_assignees(server, isolated):
    """Rule 589: a PUT sets the twin or the milestone and a POST changes the assignees, with the checks of the
    command, each over what it was read with where it says so."""
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)
    start = sf.main(path)

    written = [
        server.put(f"/api/issues/{NAME}/twin", {"value": TWIN}),
        server.put(f"/api/issues/{NAME}/twin", {"value": OTHER_TWIN, "over": TWIN}),
        server.put(f"/api/issues/{NAME}/milestone", {"value": f" {MILESTONE} "}),
        server.post(f"/api/issues/{NAME}/assignees", {"add": ASSIGNEES}),
        server.post(f"/api/issues/{NAME}/assignees", {"remove": ["ada"], "over": ASSIGNEES}),
    ]
    after = sf.main(path)
    refused = [
        server.put(f"/api/issues/{NAME}/twin", {"value": "a/b#0"}),
        server.put(f"/api/issues/{NAME}/twin", {"value": TWIN, "over": "stale/one#1"}),
        server.put(f"/api/issues/{NAME}/milestone", {"value": " "}),
        server.post(f"/api/issues/{NAME}/assignees", {"add": ["\t"]}),
        server.post(f"/api/issues/{NAME}/assignees", {"add": ["lin"], "over": ASSIGNEES}),
        server.post(f"/api/issues/{NAME}/assignees", {"move": "grace hopper"}),
        server.post(f"/api/issues/{NAME}/milestone", {"add": ["1.9.0"]}),
        server.post("/api/projects/1-p/assignees", {"add": ["ada"]}),
    ]

    assert [(answer.status, {key: value for key, value in answer.json.items() if key != "version"}) for answer in written] == [
        (200, {"value": TWIN}),
        (200, {"value": OTHER_TWIN}),
        (200, {"value": MILESTONE}),
        (200, {"was": [], "items": ASSIGNEES}),
        (200, {"was": ASSIGNEES, "items": ["grace hopper"]}),
    ]
    assert sf.file_at(path, PATH) == sf.issue(TITLE, twin=OTHER_TWIN, milestone=MILESTONE, assignees=["grace hopper"], text="The text.")
    assert subjects_since(path, start) == [
        f"set twin of issue {NAME} to {TWIN}",
        f"set twin of issue {NAME} to {OTHER_TWIN}",
        f"set milestone of issue {NAME} to {MILESTONE}",
        f"add ada, grace hopper to assignees of issue {NAME}",
        f"remove ada from assignees of issue {NAME}",
    ]
    assert [(answer.status, answer.json) for answer in refused] == [
        (400, {"error": no_twin("a/b#0")}),
        (409, {"error": f"issue {NAME} has another twin since it was read", "value": OTHER_TWIN}),
        (400, {"error": "a milestone is one line without control characters that holds more than space: ' '"}),
        (400, {"error": "an assignee is one line without control characters that holds more than space: '\\t'"}),
        (409, {"error": f"issue {NAME} has other assignees since they were read", "value": ["grace hopper"]}),
        (400, {"error": "a change of the assignees of an issue takes add or remove, a list of items"}),
        (404, {"error": f"nothing at POST /api/issues/{NAME}/milestone"}),
        (404, {"error": "nothing at POST /api/projects/1-p/assignees"}),
    ]
    assert sf.main(path) == after


def test_a_change_of_many_things_takes_the_twin_and_the_assignees(server, isolated):
    """Rule 589: POST /api/changes sets the twins of several issues in one commit and changes their assignees in
    another, and one value that is no twin refuses them all."""
    sf.seed(isolated, sf.PRODUCTS | X | {"issues/20-y.md": sf.issue("The other one", assignees=["ada"])})
    path = sf.state_path(isolated)
    start = sf.main(path)

    twins = server.changes([sf.set_change("issue", NAME, "twin", TWIN), sf.set_change("issue", "20-y", "twin", OTHER_TWIN), sf.set_change("issue", "20-y", "milestone", MILESTONE)])
    assignees = server.changes([sf.add_change("issue", NAME, "assignees", ASSIGNEES), sf.add_change("issue", "20-y", "assignees", ["ada", "lin"])])
    removed = server.changes([sf.remove_change("issue", "20-y", "assignees", ["ada"])])
    after = sf.main(path)
    refused = [
        server.changes([sf.set_change("issue", NAME, "twin", OTHER_TWIN), sf.set_change("issue", "20-y", "twin", "a/b")]),
        server.changes([sf.move_change("issue", NAME, "assignees", "ada")]),
        server.changes([sf.set_change("project", "1-p", "twin", TWIN)]),
    ]

    assert [(answer.status, answer.json["results"]) for answer in (twins, assignees, removed)] == [
        (200, [{"value": TWIN, "wrote": True}, {"value": OTHER_TWIN, "wrote": True}, {"value": MILESTONE, "wrote": True}]),
        (200, [{"was": [], "items": ASSIGNEES, "wrote": True}, {"was": ["ada"], "items": ["ada", "lin"], "wrote": True}]),
        (200, [{"was": ["ada", "lin"], "items": ["lin"], "wrote": True}]),
    ]
    assert subjects_since(path, start) == [
        f"set twin of issue {NAME} to {TWIN}; set twin of issue 20-y to {OTHER_TWIN}; set milestone of issue 20-y to {MILESTONE}",
        f"add ada, grace hopper to assignees of issue {NAME}; add lin to assignees of issue 20-y",
        "remove ada from assignees of issue 20-y",
    ]
    assert {name: text for name, text in sf.files_at(path).items() if name.startswith("issues/")} == {
        PATH: sf.issue(TITLE, twin=TWIN, assignees=ASSIGNEES, text="The text."),
        "issues/20-y.md": sf.issue("The other one", assignees=["lin"], twin=OTHER_TWIN, milestone=MILESTONE),
    }
    assert [(answer.status, answer.json) for answer in refused] == [
        (400, {"error": f"issue 20-y: {no_twin('a/b')}", "change": 1}),
        (400, {"error": f"issue {NAME}: a change of the assignees of an issue takes add or remove, a list of items", "change": 0}),
        (400, {"error": "project 1-p: set names a value of a project: its title, state, product or text", "change": 0}),
    ]
    assert sf.main(path) == after


def test_null_takes_the_twin_away_in_the_routes_and_never_the_milestone(server, isolated):
    """Rule 589: the routes take the twin away with null as they take the origin of a product away, the single route
    and a change of many things alike, over the twin it was read with where the change says so; the milestone, which
    nothing empties, takes text alone."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: sf.issue(TITLE, twin=TWIN, milestone=MILESTONE, text="The text."), "issues/20-y.md": sf.issue("The other one", twin=OTHER_TWIN)})
    path = sf.state_path(isolated)
    start = sf.main(path)

    stale = server.put(f"/api/issues/{NAME}/twin", {"value": None, "over": OTHER_TWIN})
    single = server.put(f"/api/issues/{NAME}/twin", {"value": None, "over": TWIN})
    again = server.put(f"/api/issues/{NAME}/twin", {"value": None})
    many = server.changes([sf.set_change("issue", "20-y", "twin", None), sf.set_change("issue", NAME, "twin", OTHER_TWIN)])
    after = sf.main(path)
    refused = [
        server.put(f"/api/issues/{NAME}/twin", {"value": 12}),
        server.put(f"/api/issues/{NAME}/milestone", {"value": None}),
        server.changes([sf.set_change("issue", NAME, "twin", None), sf.set_change("issue", NAME, "milestone", None)]),
    ]

    assert (stale.status, stale.json) == (409, {"error": f"issue {NAME} has another twin since it was read", "value": TWIN})
    assert [(answer.status, {key: value for key, value in answer.json.items() if key != "version"}) for answer in (single, again)] == [(200, {"value": None})] * 2
    assert (many.status, many.json["results"]) == (200, [{"value": None, "wrote": True}, {"value": OTHER_TWIN, "wrote": True}])
    assert subjects_since(path, start) == [f"remove twin of issue {NAME}", f"remove twin of issue 20-y; set twin of issue {NAME} to {OTHER_TWIN}"]
    assert {name: text for name, text in sf.files_at(path).items() if name.startswith("issues/")} == {
        PATH: sf.issue(TITLE, milestone=MILESTONE, twin=OTHER_TWIN, text="The text."),
        "issues/20-y.md": sf.issue("The other one"),
    }
    assert [(answer.status, answer.json) for answer in refused] == [
        (400, {"error": "a change of the twin of an issue takes its value, text, or null to take it away"}),
        (400, {"error": "a change of the milestone of an issue takes its value, text"}),
        (400, {"error": f"issue {NAME}: a change of the milestone of an issue takes its value, text", "change": 1}),
    ]
    assert sf.main(path) == after


def test_the_fields_read_back_as_written_by_the_command(coduck, isolated, tmp_path):
    """Rules 585 and 586: what set and add write is a header the reader of headers takes, with the twin as one value
    and the assignees one item to a line."""
    sf.seed(isolated, sf.PRODUCTS | X)
    path = sf.state_path(isolated)

    coduck.ok(tmp_path, "issue", "set", "19", "twin", TWIN)
    coduck.ok(tmp_path, "issue", "add", "19", "assignees", *ASSIGNEES)
    header = tasks.parse_header(sf.file_at(path, PATH))

    assert header.ok
    assert {field.key: field.value if field.items is None else list(field.items) for field in header.fields} == {"product": "1-coduck", "state": "inbox", "twin": TWIN, "assignees": ASSIGNEES}
    assert sf.file_at(path, PATH) == f"{F}\nproduct: 1-coduck\nstate: inbox\ntwin: {TWIN}\nassignees:\n  - ada\n  - grace hopper\n{F}\n# {TITLE}\n\nThe text.\n"


def test_the_page_shows_the_three_fields_as_written(server, isolated, tab):
    """Rule 588: the page of an issue shows each of the three in the header of its file, as written, as it shows
    every field of a header."""
    sf.seed(isolated, sf.PRODUCTS | {PATH: WITH_THE_THREE})
    fields = tab.locator(cd("fields"))

    tab.goto(server.url(f"/issues/{NAME}"))

    expect(fields).to_contain_text("The header of the file, as written")
    expect(fields).to_contain_text("7 fields")

    fields.locator("summary").click()

    for key, values in (("twin", [TWIN]), ("milestone", [MILESTONE]), ("assignees", ASSIGNEES), ("owner", ["someone"])):
        row = fields.locator("tr").filter(has=tab.locator("th", has_text=key))
        expect(row).to_have_count(1)
        for value in values:
            expect(row.locator("td")).to_contain_text(value)
    expect(tab.locator(cd("problem-box"))).to_have_count(0)
