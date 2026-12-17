"""Products, projects and issues on main of the state repository, rules 91 to 95, where the oracle tests do not reach
them through the command or the server: each change to the byte, the order its checks come in and where a refusal
names its text from, the forms of a field a hand may write, the names a new file passes over, the views the command
and the server show, and a change made again when another writer moved main first."""

from __future__ import annotations

import pytest

import gitfixtures as g
import reviewcases as rc
import statecases as cases
import statefixtures as sf
from coduck import common, issues, state, tasks
from coduck import git as coduck_git

F = cases.F
AGENT = common.Writer("diff-session", common.AGENT)
PRODUCTS = sf.PRODUCTS
CODUCK = {"name": "1-coduck", "title": "CoDuck"}
NO_PRODUCT = "a new issue needs a product, and no project or issue it is made a part of has one"
ORDERLESS = "keeps no order: an item is placed only among children, issues or reviews, whose order a board shows"


def refusal(call) -> tuple[str, str]:
    """The kind of refusal the call raises, and its words."""
    with pytest.raises(common.Refused) as raised:
        call()
    return type(raised.value).__name__, str(raised.value)


def test_a_new_issue_writes_its_file_and_the_lists_of_its_holders_in_one_commit(isolated):
    project = f"{F}\nproduct: 2-coducks-page\nstate: open\nissues: [5-a]\nowner: 'kept'  \n{F}\n# P\n"
    sf.seed(isolated, PRODUCTS | {"projects/1-p.md": project, "issues/5-a.md": sf.issue("A", state="todo"), "issues/e9-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    made = issues.create_issue(AGENT, "Keep the anchor", "\nIts text.\n\n", labels=["command", " page ", "command"], projects=["1-p"], parents=["5-a", "5-a"])
    commit = sf.head(path)

    assert made == {"version": g.version_of(path, commit), "name": "6-keep-the-anchor", "state": "proposed"}
    assert sf.log(path)[1].sha == before
    assert sf.subjects(path)[0] == "create issue 6-keep-the-anchor in project 1-p as a part of issue 5-a"
    assert sf.changes(path, commit) == {"issues/6-keep-the-anchor.md": "A", "projects/1-p.md": "M", "issues/5-a.md": "M"}
    assert sf.file_at(path, "issues/6-keep-the-anchor.md") == f"{F}\nproduct: 2-coducks-page\nstate: proposed\nlabels:\n  - command\n  - page\n{F}\n# Keep the anchor\n\nIts text.\n"
    assert sf.file_at(path, "projects/1-p.md") == f"{F}\nproduct: 2-coducks-page\nstate: open\nissues:\n  - 5-a\n  - 6-keep-the-anchor\nowner: 'kept'  \n{F}\n# P\n"
    assert sf.file_at(path, "issues/5-a.md") == sf.issue("A", state="todo", children=["6-keep-the-anchor"])


def test_a_title_taken_from_the_text_keeps_the_text_as_given_and_a_refusal_names_where_the_text_came_from(isolated):
    sf.seed(isolated, PRODUCTS)
    path = sf.state_path(isolated)
    texts = {
        "Only words.\n": ("Unfit", "notes.md has no heading of level one to take the title from"),
        "# \n\nAn empty heading.\n": ("Unfit", "notes.md has no heading of level one to take the title from"),
        f"{F}\nstate: todo\n{F}\n# T\n": ("Unfit", "notes.md opens with a header"),
        f"{F}\n# A header that never closes\n": ("Unfit", "notes.md opens with a header"),
        f"{F}\r\nstate: todo\r\n{F}\r\n# T\r\n": ("Unfit", "notes.md opens with a header"),
        "# T\n\n\0\n": ("Malformed", "notes.md holds a NUL byte, and the files of the state repository are text"),
        "# A bell\a\n": ("Malformed", "a title is one line that holds more than space: 'A bell\\x07'"),
    }

    made = issues.create_product(AGENT, None, "Some words first.\n\n# Café #\n\nThe text", source="notes.md")
    written = sf.head(path)
    refused = {text: refusal(lambda text=text: issues.create_issue(AGENT, None, text, product="1-coduck", source="notes.md")) for text in texts}
    unnamed = refusal(lambda: issues.create_issue(AGENT, None, "Words.\n", product="1-coduck"))
    two_titles = refusal(lambda: issues.create_issue(AGENT, "Given", "\n# Also in the text\n", product="1-coduck", source="notes.md"))

    assert made == {"version": g.version_of(path, written), "name": "3-cafe"}
    assert sf.file_at(path, "products/3-cafe.md") == "Some words first.\n\n# Café #\n\nThe text\n"
    assert refused == texts
    assert unnamed == ("Unfit", "the text has no heading of level one to take the title from")
    assert two_titles == ("Unfit", "notes.md opens with a heading of level one, and a title is given as well")
    assert sf.main(path) == written


def test_a_new_issue_is_refused_before_anything_is_written(isolated):
    sf.seed(isolated, PRODUCTS | {"projects/1-p.md": sf.project("P", product="99-gone"), "projects/p2-no-state.md": f"{F}\nproduct: 1-coduck\n{F}\n# Q\n", "issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    before = sf.main(path)
    calls = {
        "a holder whose product names nothing": lambda: issues.create_issue(AGENT, "X", "", projects=["1-p"]),
        "a holder that cannot be read, before the product": lambda: issues.create_issue(AGENT, "X", "", product="99-gone", projects=["p2-no-state"]),
        "no such product": lambda: issues.create_issue(AGENT, "X", "", product="99-gone"),
        "no such project": lambda: issues.create_issue(AGENT, "X", "", product="1-coduck", projects=["9-p"]),
        "no such parent": lambda: issues.create_issue(AGENT, "X", "", product="1-coduck", parents=["9-x"]),
        "a short name of a product": lambda: issues.create_issue(AGENT, "X", "", product="1"),
        "a state": lambda: issues.create_issue(AGENT, "X", "", product="1-coduck", state="done"),
        "a label": lambda: issues.create_issue(AGENT, "X", "", product="1-coduck", labels=["a\tb"]),
        "a title": lambda: issues.create_issue(AGENT, " ", "", product="1-coduck"),
    }

    refused = {name: refusal(call) for name, call in calls.items()}
    sf.hand_commit(path, {"issues/1-a.md": None, "issues": "Not a folder.\n"})
    by_hand = sf.main(path)
    no_folder = refusal(lambda: issues.create_issue(AGENT, "X", "", product="1-coduck"))

    assert refused == {
        "a holder whose product names nothing": ("Unfit", NO_PRODUCT),
        "a holder that cannot be read, before the product": ("Refused", "project p2-no-state cannot be changed while its header cannot be read: projects/p2-no-state.md:1: the header has no state"),
        "no such product": ("NotFound", "there is no product 99-gone"),
        "no such project": ("NotFound", "there is no project 9-p"),
        "no such parent": ("NotFound", "there is no issue 9-x"),
        "a short name of a product": ("NotFound", "there is no product 1"),
        "a state": ("Malformed", cases.UNKNOWN_ISSUE_STATE),
        "a label": ("Malformed", "a label is one line without control characters that holds more than space: 'a\\tb'"),
        "a title": ("Malformed", "a title is one line that holds more than space: ' '"),
    }
    assert no_folder == ("Refused", "issues is no folder, so CoDuck writes no issues")
    assert sf.log(path)[1].sha == before
    assert sf.main(path) == by_hand


def test_a_value_already_held_writes_nothing_and_another_changes_its_lines_alone(isolated):
    text = f"{F}\nproduct:\n  - 1-coduck\nstate: 'todo'\nowner: x  \n{F}\n#  Wait  #\n\nText.\n"
    sf.seed(isolated, PRODUCTS | {"issues/19-x.md": text})
    path = sf.state_path(isolated)
    before = sf.main(path)

    same = [issues.set_value(AGENT, "issue", "19-x", field, value) for field, value in (("state", "todo"), ("product", "1-coduck"), ("title", " Wait "))]
    unchanged = sf.main(path)
    moved = issues.set_value(AGENT, "issue", "19-x", "product", "2-coducks-page")
    after_product = sf.file_at(path, "issues/19-x.md")
    retitled = issues.set_value(AGENT, "issue", "19-x", "title", "Wait #")

    assert same == [{"version": before, "value": "todo"}, {"version": before, "value": "1-coduck"}, {"version": before, "value": "Wait"}]
    assert unchanged == before
    assert (moved, retitled) == ({"version": g.version_of(path, sf.log(path)[1].sha), "value": "2-coducks-page"}, {"version": g.version_of(path, sf.MAIN), "value": "Wait #"})
    assert after_product == text.replace("product:\n  - 1-coduck\n", "product: 2-coducks-page\n")
    assert sf.file_at(path, "issues/19-x.md") == after_product.replace("#  Wait  #\n", "# Wait # #\n")
    assert sf.subjects(path)[:2] == ["set title of issue 19-x", "set product of issue 19-x to 2-coducks-page"]


def test_a_text_is_refused_where_it_would_give_a_title(isolated):
    untitled = f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\nOld body.\n"
    sf.seed(isolated, PRODUCTS | {"issues/19-x.md": sf.issue("X", text="Old text."), "issues/20-y.md": untitled, "products/3-bare.md": ""})
    path = sf.state_path(isolated)
    before = sf.main(path)
    texts = [
        ("issue", "19-x", "\n\n# A title\n\nText.\n", ("Unfit", "new.md opens with a heading of level one, and the text goes below the title")),
        ("issue", "19-x", "#\n", ("Unfit", "new.md opens with a heading of level one, and the text goes below the title")),
        ("issue", "20-y", "Words first.\n\n# Would be the title\n", ("Unfit", "new.md holds a heading of level one, and issue 20-y has no title, so it would become its title")),
        ("product", "3-bare", f"{F}\norigin: x\n{F}\n", ("Unfit", "new.md opens with a header")),
        ("issue", "19-x", "A NUL \0\n", ("Malformed", "new.md holds a NUL byte, and the files of the state repository are text")),
    ]

    refused = [refusal(lambda kind=kind, name=name, text=text: issues.set_text(AGENT, kind, name, text, source="new.md")) for kind, name, text, _ in texts]
    same = issues.set_text(AGENT, "issue", "19-x", "\n\nOld text.\n")
    unchanged = sf.main(path)
    replaced = issues.set_text(AGENT, "issue", "20-y", "New body.\n\n```\n# In a fence\n```\n")
    second = issues.set_text(AGENT, "issue", "19-x", "Words.\n\n# A second heading\n")

    assert refused == [expected for _, _, _, expected in texts]
    assert (same, unchanged) == ({"version": before, "value": "Old text."}, before)
    assert replaced["value"] == "New body.\n\n```\n# In a fence\n```"
    assert sf.file_at(path, "issues/20-y.md") == f"{F}\nproduct: 1-coduck\nstate: inbox\n{F}\nNew body.\n\n```\n# In a fence\n```\n"
    assert second == {"version": g.version_of(path, sf.MAIN), "value": "Words.\n\n# A second heading"}
    assert sf.file_at(path, "issues/19-x.md") == sf.issue("X", text="Words.\n\n# A second heading")


def test_items_already_there_stay_in_place_and_a_list_that_does_not_change_is_not_rewritten(isolated):
    text = f"{F}\nproduct: 1-coduck\nstate: inbox\nlabels: [defect,  crash, defect]\nchildren: [2-b, 3-c, 2-b]\n{F}\n# X\n"
    sf.seed(isolated, PRODUCTS | {"issues/1-x.md": text, "issues/2-b.md": sf.issue("B"), "issues/3-c.md": sf.issue("C"), "issues/4-d.md": sf.issue("D")})
    path = sf.state_path(isolated)
    before = sf.main(path)

    nothing = [
        issues.add_items(AGENT, "issue", "1-x", "labels", ["crash", "defect"]),
        issues.add_items(AGENT, "issue", "1-x", "labels", []),
        issues.add_items(AGENT, "issue", "1-x", "children", ["3-c"], before="2-b"),
        issues.move_item(AGENT, "issue", "1-x", "children", "2-b", before="3-c"),
        issues.move_item(AGENT, "issue", "1-x", "children", "3-c", before="3-c"),
        issues.move_item(AGENT, "issue", "1-x", "children", "3-c"),
    ]
    unchanged = sf.main(path)
    added = issues.add_items(AGENT, "issue", "1-x", "children", ["2-b", "4-d", "4-d"], before="3-c")
    after_adding = sf.file_at(path, "issues/1-x.md")
    removed = issues.remove_items(AGENT, "issue", "1-x", "labels", ["crash", "defect", "crash"])

    labels, children = ["defect", "crash"], ["2-b", "3-c"]
    # A list read with an item twice is the list of its items once each, before a change as after it.
    assert nothing == [{"version": before, "was": items, "items": items} for items in (labels, labels, children, children, children, children)]
    assert unchanged == before
    assert added == {"version": g.version_of(path, sf.log(path)[1].sha), "was": children, "items": ["2-b", "4-d", "3-c"]}
    assert after_adding == f"{F}\nproduct: 1-coduck\nstate: inbox\nlabels: [defect,  crash, defect]\nchildren:\n  - 2-b\n  - 4-d\n  - 3-c\n{F}\n# X\n"
    assert removed == {"version": g.version_of(path, sf.MAIN), "was": labels, "items": []}
    assert sf.file_at(path, "issues/1-x.md") == f"{F}\nproduct: 1-coduck\nstate: inbox\nchildren:\n  - 2-b\n  - 4-d\n  - 3-c\n{F}\n# X\n"
    assert sf.subjects(path)[:2] == ["remove crash, defect from labels of issue 1-x", "add 4-d to children of issue 1-x"]


def test_a_place_needs_an_ordered_list_and_names_that_are_in_it(isolated):
    sf.seed(isolated, PRODUCTS | {"issues/1-x.md": sf.issue("X", labels=["defect"], children=["2-b"]), "issues/2-b.md": sf.issue("B"), "issues/3-c.md": sf.issue("C"), "projects/1-p.md": sf.project("P", issues=["2-b"])})
    path = sf.state_path(isolated)
    before = sf.main(path)
    calls = [
        (lambda: issues.add_items(AGENT, "issue", "1-x", "labels", ["crash"], before="defect"), ("Malformed", f"labels {ORDERLESS}")),
        (lambda: issues.move_item(AGENT, "issue", "1-x", "labels", "defect"), ("Malformed", f"labels {ORDERLESS}")),
        (lambda: issues.move_item(AGENT, "project", "1-p", "labels", "x", before="y"), ("Malformed", f"labels {ORDERLESS}")),
        (lambda: issues.add_items(AGENT, "issue", "1-x", "reviews", ["4-r"]), ("NotFound", "there is no review 4-r")),
        (lambda: issues.set_value(AGENT, "issue", "1-x", "labels", "x"), ("Malformed", "the values of an issue are its title, its state, its product, its twin and its milestone, and labels is none of them")),
        (lambda: issues.set_value(AGENT, "issue", "1-x", "state", None), ("Malformed", "the state of an issue takes a value; only the origin of a product and the twin of an issue can be taken away")),
        (lambda: issues.remove_items(AGENT, "issue", "1-x", "children", ["2-b", "3-c"]), ("Refused", "3-c is not among the children of issue 1-x")),
        (lambda: issues.move_item(AGENT, "issue", "1-x", "children", "3-c"), ("Refused", "3-c is not among the children of issue 1-x")),
        (lambda: issues.move_item(AGENT, "issue", "1-x", "children", "2-b", before="3-c"), ("Refused", "3-c is not among the children of issue 1-x")),
        (lambda: issues.add_items(AGENT, "issue", "1-x", "children", ["3-c"], before="9-z"), ("Refused", "9-z is not among the children of issue 1-x")),
        (lambda: issues.add_items(AGENT, "project", "1-p", "issues", ["3-c", "9-z"]), ("NotFound", "there is no issue 9-z")),
        (lambda: issues.add_items(AGENT, "issue", "9-z", "labels", ["x"]), ("NotFound", "there is no issue 9-z")),
    ]

    refused = [refusal(call) for call, _ in calls]

    assert refused == [expected for _, expected in calls]
    assert sf.main(path) == before


def test_a_file_that_cannot_be_read_refuses_every_change_with_its_first_problem(isolated):
    sf.seed(isolated, PRODUCTS | {"issues/5-x.md": b"# X\n\0", "issues/6-l.md": cases.Link("5-x.md"), "projects/1-p.md": f"{F}\nproduct: 9-gone\nstate: active\nstate: open\n{F}\n# P\n"})
    path = sf.state_path(isolated)
    before = sf.main(path)

    refused = [
        refusal(lambda: issues.set_value(AGENT, "issue", "5-x", "state", "todo")),
        refusal(lambda: issues.set_text(AGENT, "issue", "6-l", "A text.")),
        refusal(lambda: issues.add_items(AGENT, "project", "1-p", "labels", ["x"])),
        refusal(lambda: issues.create_issue(AGENT, "Y", "", product="1-coduck", parents=["6-l"])),
    ]

    assert refused == [
        ("Refused", "issue 5-x cannot be changed while its header cannot be read: issues/5-x.md: the file is no text: it holds a NUL byte"),
        ("Refused", "issue 6-l cannot be changed while its header cannot be read: issues/6-l.md: the file is no plain file but a link"),
        ("Refused", "project 1-p cannot be changed while its header cannot be read: projects/1-p.md:4: the field state appears twice"),
        ("Refused", "issue 6-l cannot be changed while its header cannot be read: issues/6-l.md: the file is no plain file but a link"),
    ]
    assert sf.main(path) == before


def test_a_new_name_passes_over_every_name_its_folder_holds(isolated):
    sf.seed(isolated, PRODUCTS | {"issues/8-new-issue.md/inside.md": sf.issue("In a folder"), "issues/6-l.md": cases.Link("x"), "issues/7.md": b"\xff\n", "issues/e80-x.md": sf.issue("E"), "issues/90-x.txt": "x\n", "issues/007.md": sf.issue("Z")})
    path = sf.state_path(isolated)

    made = issues.create_issue(AGENT, "New issue", "", product="1-coduck")

    assert made["name"] == "9-new-issue"
    assert sf.file_at(path, "issues/8-new-issue.md/inside.md") == sf.issue("In a folder")


def test_fields_in_the_other_forms_a_hand_may_write():
    found = sf.catalog(
        {
            "products/1-a.md": "",
            "issues/1-a.md": f"{F}\nproduct:\n  - 1-a\nstate:\n  - todo\nlabels: defect\nchildren: 9-gone\n{F}\n# A\n",
            "issues/2-b.md": f"{F}\nproduct: 1-a\nstate: [todo]\n{F}\n# B\n",
            "issues/3-c.md": f"{F}\nproduct: 1-a\nstate: todo\nlabels: [a, , b,]\n{F}\n# C\n",
            "issues/4-d.md": f"{F}\nproduct: 1-a\nstate: ''\n{F}\n# D\n",
        }
    )
    one, two, three, four = (found.things["issue"][name] for name in ("1-a", "2-b", "3-c", "4-d"))

    assert (one.usable, one.value("product"), one.value("state"), one.items("labels"), one.items("children")) == (True, "1-a", "todo", ["defect"], ["9-gone"])
    assert [sf.problem_line(problem) for problem in found.problems] == [
        "issues/1-a.md:7: children names 9-gone, which is no issue",
        "issues/2-b.md:3: state takes one value",
        "issues/4-d.md:1: the header has no state",
    ]
    assert (two.usable, three.usable, four.usable) == (False, True, False)
    assert three.items("labels") == ["a", "b"]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        (f"{F}\nstate: todo\n", "todo"),
        (f"{F}\r\nstate: todo\r\n{F}\r\n", "todo"),
        (f"{F}\nstate todo\n{F}\n", "todo"),
        (f"{F}\nstate: a\nstate: b\n{F}\n", "todo"),
        (cases.BASE, "two\nlines"),
        (cases.BASE, ["a", "b\rc"]),
    ],
)
def test_the_header_writer_writes_only_into_a_header_it_can_read_and_only_lines(text, value):
    with pytest.raises(ValueError):
        tasks.with_field(text, "state", value)


def test_a_heading_that_ends_a_windows_line_is_read_and_replaced_with_its_line_end():
    text = "# T #\r\n\r\nText.\r\n"

    found = sf.catalog({"products/1-a.md": text}).things["product"]["1-a"]

    assert (found.title, found.usable) == ("T", True)
    assert issues.with_title(text, "New") == "# New\r\n\r\nText.\r\n"


def test_the_views_of_an_issue_a_project_and_a_product(isolated):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": sf.product("CoDuck", labels=["defect", "feature"]),
            "issues/1-a.md": sf.issue("A", state="todo", labels=["defect", "crash"], children=["2-b", "9-gone"], blocked_by=["3-c"], pull_requests=["example/coduck#1"], reviews=["4-r"], owner="someone", text="The text."),
            "issues/2-b.md": sf.issue("B", state="complete", children=["1-a"]),
            "issues/3-c.md": sf.issue("C", labels=["crash"], blocked_by=["1-a"]),
            "projects/1-p.md": sf.project("P", issues=["1-a", "3-c"], labels=["defect"]),
        },
    )
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"issues/3-c.md": sf.issue("C, changed", labels=["crash"], blocked_by=["1-a"])}, author="Other Hand")
    a_row = {"name": "1-a", "title": "A", "state": "todo", "open": True, "blocked": True, "labels": ["defect", "crash"], "product": CODUCK, "missing": False, "unreadable": False}

    issue = issues.one("issue", "1-a")
    project = issues.one("project", "1-p")["project"]
    product = issues.one("product", "1-coduck")["product"]

    assert issue == {
        "version": sf.main(path),
        "issue": {
            "name": "1-a",
            "path": "issues/1-a.md",
            "title": "A",
            "product": CODUCK,
            "state": "todo",
            "open": True,
            "blocked": True,
            "blockers": 1,
            "labels": ["defect", "crash"],
            "childCount": 2,
            "openChildren": 0,
            "partOf": {"projects": [{"name": "1-p", "title": "P", "state": "open"}], "issues": [{"name": "2-b", "title": "B", "state": "complete"}]},
            "projects": ["1-p"],
            "created": sf.stamp(sf.T0),
            "changed": sf.stamp(sf.T0),
            "activity": sf.stamp(sf.T0),
            "unreadable": False,
            "problems": [{"path": "issues/1-a.md", "line": 9, "words": "children names 9-gone, which is no issue", "group": "reference", "kind": "issue", "name": "1-a", "field": "children", "ref": "9-gone"}],
            "fields": [
                {"key": "product", "line": 2, "value": "1-coduck"},
                {"key": "state", "line": 3, "value": "todo"},
                {"key": "labels", "line": 4, "items": ["defect", "crash"]},
                {"key": "children", "line": 7, "items": ["2-b", "9-gone"]},
                {"key": "blocked-by", "line": 10, "items": ["3-c"]},
                {"key": "pull-requests", "line": 12, "items": ["example/coduck#1"]},
                {"key": "reviews", "line": 14, "items": ["4-r"]},
                {"key": "owner", "line": 16, "value": "someone"},
            ],
            "text": "The text.",
            "raw": sf.file_at(path, "issues/1-a.md"),
            "board": [
                {"name": "2-b", "title": "B", "state": "complete", "open": False, "blocked": False, "labels": [], "product": CODUCK, "missing": False, "unreadable": False, "loop": False, "repeat": False, "children": [a_row | {"loop": True, "repeat": False, "children": []}]},
                {"name": "9-gone", "title": None, "state": None, "open": False, "blocked": False, "labels": [], "product": None, "missing": True, "unreadable": False, "loop": False, "repeat": False, "children": []},
            ],
            "blockedBy": [{"name": "3-c", "title": "C, changed", "state": "inbox", "open": True, "missing": False, "unreadable": False}],
            "blocks": ["3-c"],
            "pullRequests": ["example/coduck#1"],
            "twin": None,
            "milestone": None,
            "assignees": [],
            "reviews": [{"name": "4-r", "here": False}],
            "offered": ["defect", "feature"],
        },
    }
    assert (project["counts"], project["issueCount"], project["active"], project["activity"], project["changed"]) == (
        dict.fromkeys([*issues.ISSUE_STATES, "unreadable", "missing"], 0) | {"todo": 1, "complete": 1, "inbox": 1, "missing": 1},
        2,
        sf.stamp(sf.T1, "Other Hand"),
        sf.stamp(sf.T1, "Other Hand"),
        sf.stamp(sf.T0),
    )
    assert [row["name"] for row in project["board"]] == ["1-a", "3-c"]
    assert (product["issues"], product["projects"], product["labelsInUse"]) == (
        {"open": 2, "closed": 1},
        {"open": 1, "closed": 0},
        [{"label": "defect", "issues": 1, "projects": 1, "offered": True}, {"label": "crash", "issues": 2, "projects": 0, "offered": False}],
    )


def test_lists_go_by_state_then_newest_first_then_by_name(isolated):
    sf.seed(isolated, PRODUCTS | {"issues/10-a.md": sf.issue("A", state="todo"), "issues/9-b.md": sf.issue("B", state="todo"), "issues/3-c.md": sf.issue("C"), "projects/2-q.md": sf.project("Q", state="closed"), "projects/1-p.md": sf.project("P")})
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"issues/4-d.md": sf.issue("D", state="todo"), "issues/i1-bad.md": f"{F}\nproduct: 1-coduck\n{F}\n# Bad\n", "projects/3-r.md": sf.project("R")})

    listed = {kind: issues.listing(kind) for kind in ("issue", "project", "product")}

    assert {kind: [row["name"] for row in found[issues.FOLDERS[kind]]] for kind, found in listed.items()} == {
        "issue": ["3-c", "4-d", "9-b", "10-a", "i1-bad"],
        "project": ["3-r", "1-p", "2-q"],
        "product": ["1-coduck", "2-coducks-page"],
    }
    assert {found["version"] for found in listed.values()} == {sf.main(path)}


def test_an_absent_repository_reads_as_empty_and_a_change_of_a_thing_in_it_makes_nothing(isolated):
    found = [issues.listing(kind) for kind in ("issue", "project", "product")] + [issues.problems_view()]
    missing = refusal(lambda: issues.one("issue", "1"))
    refused = refusal(lambda: issues.set_value(AGENT, "issue", "1-a", "state", "todo"))

    assert found == [{"version": None, "issues": []}, {"version": None, "projects": []}, {"version": None, "products": []}, {"version": None, "problems": []}]
    assert (missing, refused) == (("NotFound", "there is no issue 1"), ("NotFound", "there is no issue 1-a"))
    assert not state.path().exists()


def test_empty_words_name_nothing():
    found = sf.catalog({"products/1-a.md": "", "issues/7.md": cases.GOOD_ISSUE})

    assert refusal(lambda: issues.lookup(found, "issue", "")) == ("NotFound", "there is no issue ")


def test_a_change_is_made_again_on_the_main_another_writer_moved(isolated, monkeypatch):
    sf.seed(isolated, PRODUCTS | {"issues/1-x.md": sf.issue("X")})
    path = sf.state_path(isolated)
    update_ref = coduck_git.update_ref
    rivals = []

    def a_rival_first(*args, **kwargs):
        if not rivals:
            rivals.append({})
            rivals[0] = issues.create_issue(common.Writer("rival", common.AGENT), "The rival's", "", product="1-coduck", parents=["1-x"])
        return update_ref(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", a_rival_first)
    mine = issues.create_issue(AGENT, "Mine", "", product="1-coduck", parents=["1-x"])

    assert (rivals[0]["name"], mine["name"]) == ("2-the-rivals", "3-mine")
    assert sf.file_at(path, "issues/1-x.md") == sf.issue("X", children=["2-the-rivals", "3-mine"])
    assert sf.subjects(path)[:2] == ["create issue 3-mine as a part of issue 1-x", "create issue 2-the-rivals as a part of issue 1-x"]


def test_what_utf8_cannot_hold_is_refused(isolated):
    sf.seed(isolated, PRODUCTS)
    path = sf.state_path(isolated)
    before = sf.main(path)

    refused = [
        refusal(lambda: issues.create_product(AGENT, "Bad \ud800", "")),
        refusal(lambda: issues.create_product(AGENT, "Fine", "Bad \ud800 text", source="x.md")),
        refusal(lambda: issues.create_product(AGENT, "Fine", "", labels=["\udc80"])),
    ]

    assert refused == [
        ("Malformed", "a title is one line that holds more than space: 'Bad \\ud800'"),
        ("Malformed", "x.md holds a character that UTF-8 cannot write"),
        ("Malformed", "a label is one line without control characters that holds more than space: '\\udc80'"),
    ]
    assert sf.main(path) == before


@pytest.mark.parametrize(("names", "expected"), rc.NEXT)
def test_the_next_id_passes_over_ids_with_letters(names, expected):
    assert issues.next_id(names) == expected
