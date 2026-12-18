"""Rules 620 to 627: the sync configs of the GitHub sync. A sync config is a TOML file of format 1 that fits the schema
the package ships, `stored/syncconfig/1/syncconfig.schema.json`; `syncconfig.shaped` is that schema written by hand,
and the two agree on every sync config of `tests/syncconfigcases.py`, also on the key of what does not fit. Beyond the
schema, `syncconfig.checked` refuses a value that stands in two rows of one side of a mapping, a label and an
assignee in any case (rules 810 and 811), for CoDuck a local value of a state row that is none of the seven states,
a path of a sync config for files that starts at no root folder once its `~` is the home folder, a `create_in` that
holds no `{number}`, a path of `create_in` that the pattern does not match or that lies in the archive, `comments`
in `fields` of a sync config for files, and a sync attribute that this version does not build; and it answers the
sync config as a sync run reads it. `syncconfig.clash` says which value two sync configs of one local issue store
map differently, a label and an assignee being one value in every case, and `syncconfig.digest` is what a
registered sync config is known by beside its name. None of these tests needs a repository or GitHub, and one alone
a database: the last of rule 627, which registers a sync config in the database of the GitHub sync and changes its
file there."""

import dataclasses
import hashlib
import json
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

import syncconfigcases as sc
from coduck import common, issues, syncconfig, syncdb, syncvalues

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "src" / "coduck" / "stored" / "syncconfig" / "1"
SCHEMA = json.loads((FOLDER / "syncconfig.schema.json").read_text())
# The schema as jsonschema reads it, with the check of the format of a date, which since asks for.
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=Draft202012Validator.FORMAT_CHECKER)
ASKED_OF_THE_SCHEMA = (*sc.EXAMPLES, *sc.TAKEN, *sc.TAKEN_ALL_THE_SAME, *sc.WRONG)


def named(cases) -> list[str]:
    return [case.name for case in cases]


def key_of(error: ValidationError) -> str:
    """The key that an error of jsonschema names: the path of the value it is about, a row and an item by its number
    from 1, and after it the key that is missing, or the first key in the order of the file that the schema does not
    name."""
    path = [str(part + 1) if isinstance(part, int) else part for part in error.absolute_path]
    if error.validator == "required":
        path.append(next(name for name in error.validator_value if name not in error.instance))
    if error.validator == "additionalProperties" and isinstance(error.schema, Mapping):
        path.append(next(name for name in error.instance if name not in error.schema["properties"]))
    return ".".join(path)


def first_error(data: dict) -> str | None:
    """The key of the first error that jsonschema finds in the data with the shipped schema, None where it finds
    none."""
    errors = list(VALIDATOR.iter_errors(data))
    return key_of(errors[0]) if errors else None


def refusal(run: Callable[[], object]) -> tuple[str, str] | None:
    """The key and the words of the refusal that a check raises, None where it raises none."""
    try:
        run()
    except syncconfig.Invalid as error:
        return error.key, str(error)
    return None


def expected(case) -> tuple[str, str] | None:
    return None if case.key is None else (case.key, case.words)


def config_of(text: str, built: frozenset[str], monkeypatch: pytest.MonkeyPatch) -> syncconfig.Config:
    """The sync config of a text, in a version that builds the given sync attributes."""
    monkeypatch.setattr(syncconfig, "BUILT", built)
    return syncconfig.checked(syncconfig.parsed(text), sc.HOME)


def held(config: syncconfig.Config, field: str) -> object:
    """A field of a Config in the form the table gives it: a filter and a row as tuples of their values."""
    value = getattr(config, field)
    if field in ("both", "local", "github"):
        return dataclasses.astuple(value)
    if field == "rows":
        return {attribute: tuple(dataclasses.astuple(row) for row in rows) for attribute, rows in value.items()}
    return value


# Rule 620.


def test_the_package_ships_the_schema_of_format_1_which_names_the_sync_attributes_of_the_module():
    """The schema is a valid JSON Schema of draft 2020-12 that stands alone in its folder of the package, and it
    names the format, the sync attributes and the sync attributes with a mapping as the module holds them."""
    Draft202012Validator.check_schema(SCHEMA)

    assert sorted(path.name for path in FOLDER.iterdir()) == ["syncconfig.schema.json"]
    assert Path(syncconfig.__file__).parent / "stored" / "syncconfig" / str(syncconfig.FORMAT) == FOLDER
    assert (SCHEMA["$schema"], SCHEMA["title"]) == ("https://json-schema.org/draft/2020-12/schema", "A sync config, format 1")
    assert SCHEMA["properties"]["format"]["const"] == syncconfig.FORMAT == 1
    assert tuple(SCHEMA["$defs"]["field"]["enum"]) == syncconfig.ATTRIBUTES == sc.ATTRIBUTES
    assert tuple(SCHEMA["properties"]["sync"]["properties"]["value_mappings"]["properties"]) == syncconfig.MAPPED
    assert SCHEMA["$defs"]["poll_interval"]["default"] == 300


def test_the_table_holds_the_examples_and_the_wrong_sync_configs_of_the_design():
    """The table asks the schema about the five examples of the design and about at least twenty-two wrong sync
    configs, the twelve that the design names first among them; every refusal names its key in its words, and no
    two cases of one table share a name."""
    tables = (ASKED_OF_THE_SCHEMA, sc.UNREADABLE, sc.BEYOND, sc.MEANINGS, sc.CLASHES, sc.PATHS)

    assert len(sc.EXAMPLES) == 5
    assert [case.name for case in (*sc.EXAMPLES, *sc.TAKEN, *sc.TAKEN_ALL_THE_SAME) if case.key is not None or case.words is not None] == []
    assert len(sc.WRONG) >= 22
    assert tuple(named(sc.WRONG)[: len(sc.NAMED_BY_THE_DESIGN)]) == sc.NAMED_BY_THE_DESIGN
    assert len(sc.NAMED_BY_THE_DESIGN) == 12
    assert [case.name for case in sc.WRONG if case.key is None or case.words is None or case.key not in case.words] == []
    assert [case.name for case in sc.BEYOND if (case.key is None) != (case.words is None) or (case.key is not None and case.words is not None and case.key not in case.words)] == []
    assert [names for names in map(named, tables) if len(set(names)) != len(names)] == []


@pytest.mark.parametrize("case", ASKED_OF_THE_SCHEMA, ids=named(ASKED_OF_THE_SCHEMA))
def test_the_checks_by_hand_and_the_schema_agree(case, monkeypatch):
    """The schema written by hand takes a sync config exactly where jsonschema takes it with the shipped schema, and
    where it refuses one it names the key of the first error that jsonschema finds, in the words of the table. The
    whole check of a sync config says the same, in a version that builds every sync attribute, since the schema
    knows nothing of what a version builds."""
    data = tomllib.loads(case.text)
    monkeypatch.setattr(syncconfig, "BUILT", sc.EVERY)

    by_schema = first_error(data)
    by_hand = refusal(lambda: syncconfig.shaped(data))
    as_a_whole = refusal(lambda: syncconfig.checked(data, sc.HOME))

    assert by_schema == case.key
    assert by_hand == expected(case)
    assert as_a_whole == expected(case)
    assert data == tomllib.loads(case.text), "a check changes nothing in the data it reads"


@pytest.mark.parametrize("value", ["acme/coduck\n", "acme/coduck\r\n", "\nacme/coduck"])
def test_a_line_ending_before_or_after_a_repository_fits_no_pattern(value):
    """A pattern of the schema is read as JSON Schema says, by ECMA 262, where the end of a pattern is the end of the
    text. Python reads the end of a pattern as before a last line ending as well, so jsonschema lets a repository
    with a line ending after it pass, and the check by hand refuses it."""
    data = {"format": 1, "product": {"coduck": {"product": "3-coduck"}, "github": {"repo": value}}}
    project = {"format": 1, "project": {"coduck": {"project": "12-launch"}, "github": {"project": "orgs/acme/projects/7\n", "create_in": "acme/launch"}}}

    assert first_error({"format": 1, "product": {"coduck": {"product": "3-coduck"}, "github": {"repo": "acme/coduck\n"}}}) is None
    assert refusal(lambda: syncconfig.shaped(data)) == ("product.github.repo", f"product.github.repo {sc.NO_REPO}: {json.dumps(value)}")
    assert refusal(lambda: syncconfig.shaped(project)) == ("project.github.project", f'project.github.project {sc.NO_PROJECT}: "orgs/acme/projects/7\\n"')


@pytest.mark.parametrize("case", sc.UNREADABLE, ids=named(sc.UNREADABLE))
def test_a_text_that_is_no_toml_is_refused_with_the_line_of_its_error(case):
    """A text that is no TOML is refused in words that name the line of the error and say what tomllib found there;
    a text that ends too early names its last line."""
    with pytest.raises(tomllib.TOMLDecodeError):
        tomllib.loads(case.text)
    start = f"the sync config is no TOML, line {case.line}: "

    with pytest.raises(syncconfig.Invalid) as refused:
        syncconfig.parsed(case.text)

    assert refused.value.key == f"line {case.line}"
    assert str(refused.value).startswith(start) and len(str(refused.value)) > len(start)
    assert "(at " not in str(refused.value)


def test_a_sync_config_is_read_as_the_toml_it_is_and_its_refusal_is_a_refusal_of_coduck():
    """parsed answers the data of the TOML as tomllib reads it, and Invalid is a refusal as every command prints
    one, which holds the key it names."""
    text = sc.EXAMPLES[1].text

    assert syncconfig.parsed(text) == tomllib.loads(text)
    assert issubclass(syncconfig.Invalid, common.Refused)
    assert syncconfig.Invalid("the words").key == ""
    assert (str(syncconfig.Invalid("sync.since is missing", "sync.since")), syncconfig.Invalid("sync.since is missing", "sync.since").key) == ("sync.since is missing", "sync.since")


# Rules 621 to 625.


@pytest.mark.parametrize("case", sc.BEYOND, ids=named(sc.BEYOND))
def test_the_checks_beyond_the_schema(case, monkeypatch):
    """Rules 621 to 625, on sync configs that the schema takes, each in a version that builds the sync attributes
    its case names: a value stands in one row only, on each side of a mapping, and a label and an assignee that
    two rows name in two cases are one value in two rows, whose refusal names both spellings (rules 810 and 811),
    while a milestone and a state in two cases are two values, and one row may name a label in two cases; for
    CoDuck the local values of the state rows are the seven states; a path of a sync config for files starts with a
    slash or with ~/, since a
    registered sync config is read wherever a command runs and a path from that folder would name another local
    issue store there; create_in holds {number}, since without it two issues can get one path, and every path that
    create_in makes matches glob and lies outside archive, for a number of one digit and of several and for a title
    whose words are letters, nothing and digits alone; comments in fields of a sync config for files are refused;
    and a sync attribute this version does not build is refused in fields, in a filter and in a mapping, and in
    excluded_fields it is taken."""
    data = tomllib.loads(case.text)
    monkeypatch.setattr(syncconfig, "BUILT", case.built)

    assert first_error(data) is None
    assert refusal(lambda: syncconfig.shaped(data)) is None
    assert refusal(lambda: syncconfig.checked(data, sc.HOME)) == expected(case)


# Rule 623, with the words of a title as the caller of new_path makes them.


def test_a_path_of_create_in_is_checked_with_the_forms_that_a_number_and_the_words_of_a_title_take():
    """Rule 623: the caller of new_path makes the words of a title with issues.words, which gives letters, nothing
    for a title with no letter of a to z and no digit, and digits alone for a title of digits; the number of an
    issue on GitHub has one digit or several. The check of create_in makes a path of each such number with each
    such words, the number of one digit with the word of letters first."""
    titles = {"Words": "words", "\u65e5\u672c\u8a9e": "", "???": "", "2026": "2026"}

    assert {title: issues.words(title) for title in titles} == titles
    assert list(syncconfig.SLUGS) == ["words", "", "2026"]
    assert syncconfig.NUMBERS[0] == 1 and len(str(syncconfig.NUMBERS[1])) > 1


# Rule 625, with the sync attributes this version builds as the module holds them.


@pytest.mark.parametrize("attribute", sc.ATTRIBUTES)
def test_a_sync_attribute_is_taken_in_fields_exactly_when_this_version_builds_it(attribute):
    """A project sync for CoDuck, which can name every sync attribute, is taken with a sync attribute in fields
    where this version builds it, and is refused with one it does not build yet; in excluded_fields each is taken."""
    named_in = syncconfig.parsed(sc.PROJECT + f'\n[sync]\nfields = ["{attribute}"]\n')
    excluded = syncconfig.parsed(sc.PROJECT + f'\n[sync]\nexcluded_fields = ["{attribute}"]\n')

    assert syncconfig.BUILT <= set(syncconfig.ATTRIBUTES)
    assert syncconfig.checked(excluded, sc.HOME).fields == syncconfig.BUILT - {attribute}
    if attribute in syncconfig.BUILT:
        assert syncconfig.checked(named_in, sc.HOME).fields == {attribute}
    else:
        assert refusal(lambda: syncconfig.checked(named_in, sc.HOME)) == ("sync.fields.1", f"sync.fields.1: {sc.NOT_YET} {attribute} yet")


def test_fields_left_out_are_the_sync_attributes_this_version_builds():
    """With fields left out, a sync config syncs what this version builds: all of it in a project sync for CoDuck,
    no projects in a product sync, and no comments for files."""
    fields = {text: syncconfig.checked(syncconfig.parsed(text), sc.HOME).fields for text in (sc.PROJECT, sc.PRODUCT, sc.PROJECT_FILES, sc.PRODUCT_FILES)}

    assert fields == {
        sc.PROJECT: syncconfig.BUILT,
        sc.PRODUCT: syncconfig.BUILT - {"projects"},
        sc.PROJECT_FILES: syncconfig.BUILT - {"comments"},
        sc.PRODUCT_FILES: syncconfig.BUILT - {"projects", "comments"},
    }


# What a sync config reads as.


@pytest.mark.parametrize("case", sc.MEANINGS, ids=named(sc.MEANINGS))
def test_a_sync_config_reads_as_the_config_of_the_table(case, monkeypatch):
    """The Config of a sync config holds the TOML as read and what a sync run reads of it: fields without
    excluded_fields, which left out are what this version builds, without comments for files and without projects
    in a product sync; the repository of a new twin, which is repo where create_in is left out; a poll_interval of
    300 where it is left out; a text_merge of auto; each ~ that starts a path as the home folder; a side of a row
    given as one value as a tuple of one; and the three filters, each field None where the sync config names none."""
    config = config_of(case.text, case.built, monkeypatch)

    assert {field: held(config, field) for field in case.gives} == case.gives
    assert config.data == tomllib.loads(case.text)
    assert isinstance(config.poll_interval, int) and isinstance(config.fields, frozenset)
    assert set(config.rows) == set(syncconfig.MAPPED)
    assert [field.name for field in dataclasses.fields(config) if field.name not in sc.MEANINGS[0].gives and field.name != "data"] == []


# Rule 626.


@pytest.mark.parametrize("case", sc.CLASHES, ids=named(sc.CLASHES))
def test_two_sync_configs_clash_where_they_map_a_value_differently(case, monkeypatch):
    """Rule 626: for each sync attribute that can have a mapping, in their order, every local value and then every
    value of GitHub that a row of either names, and for state the built-in table names, is written to the other side
    as the same value under both sync configs, or the first that is not gives the words, which name the sync
    attribute, the value and what each maps it to. A row takes its values out of the built-in row they stood in,
    and what a sync config syncs and how it merges a text is no clash. Rules 810 and 811: a label and an assignee
    are one value in every case, whichever of the two sync configs names which spelling, and the two map it alike
    where what they write for it differs in case alone; a milestone and a state in another case are another
    value."""
    new = config_of(case.new, sc.EVERY, monkeypatch)
    other = config_of(case.other, sc.EVERY, monkeypatch)

    assert syncconfig.clash(new, other) == case.words
    assert (syncconfig.clash(other, new) is None) == (case.words is None)
    assert syncconfig.clash(new, new) is None


def test_the_built_in_table_of_states_is_the_one_the_values_of_the_github_sync_hold():
    """syncconfig stands before syncvalues in the order of the modules, so it holds the built-in table of states
    itself, and the two are the same table: each of the seven states once on the local side and each issue status
    that GitHub's API names once on the side of GitHub."""
    assert syncconfig.STATE_ROWS == syncvalues.BUILT_IN
    assert sorted(value for row in syncconfig.STATE_ROWS for value in row.local) == sorted(syncvalues.STATES)
    assert sorted(value for row in syncconfig.STATE_ROWS for value in row.github) == sorted(syncvalues.STATUSES)


# Rule 627.


def test_a_sync_config_is_known_by_the_digest_of_its_file(monkeypatch):
    """Rule 627: the digest of a sync config is the SHA-256 of the bytes of its file, in hex, so a file that changed
    in one byte has another; and the same bytes always read as the same Config."""
    raw = sc.EXAMPLES[1].text.encode()
    monkeypatch.setattr(syncconfig, "BUILT", sc.EVERY)

    first = syncconfig.checked(syncconfig.parsed(raw.decode()), sc.HOME)
    again = syncconfig.checked(syncconfig.parsed(raw.decode()), sc.HOME)

    assert syncconfig.digest(raw) == hashlib.sha256(raw).hexdigest()
    assert syncconfig.digest(raw) == syncconfig.digest(bytes(raw)) != syncconfig.digest(raw + b"\n")
    assert syncconfig.digest(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert first == again and first is not again


def test_a_registered_sync_config_whose_file_changed_is_refused(monkeypatch):
    """Rule 627: a registered sync config is read from its file as registered, configs/NAME.toml beside the database
    of the GitHub sync, as the Config that was registered, a ~ of its paths the home folder of the user, with its
    row, which holds its digest. Once that file holds other bytes or is gone, the sync config is refused, in words
    that name it and the file and say what to type; with the bytes back as they were it is read again. A name that
    is not registered is refused too."""
    raw = sc.PRODUCT.encode()
    config = config_of(sc.PRODUCT, sc.FIRST, monkeypatch)
    files = syncconfig.checked(syncconfig.parsed(sc.PRODUCT_FILES), Path.home())
    db = syncdb.Db()
    db.register("work", raw, config, syncconfig.store_key(config, "default"), "default", None, {})
    db.register("notes", sc.PRODUCT_FILES.encode(), files, syncconfig.store_key(files, None), None, None, {})
    kept = syncdb.home() / "configs" / "work.toml"
    row, read = db.config("work")
    refused = []
    for change in (lambda: kept.write_bytes(raw + b"\n"), lambda: kept.write_bytes(raw.replace(b"acme/coduck", b"acme/other")), kept.unlink):
        change()
        with pytest.raises(common.Refused) as said:
            db.config("work")
        refused.append(str(said.value))
    kept.write_bytes(raw)
    with pytest.raises(common.Refused) as unknown:
        db.config("other")
    changed = f"the sync config work is no longer as it was registered: {kept} changed since, and a sync config never changes; coduck gh sync new -r work NAME FILE registers a file under a new name in its place"

    assert (read, row["digest"], row["name"]) == (config, syncconfig.digest(raw), "work")
    assert refused == [changed, changed, f"the sync config work is gone from {kept}, where it was kept as registered; coduck gh sync new -r work NAME FILE registers its file again, under a new name in its place"]
    assert db.config("work") == (row, config)
    assert db.config("notes")[1] == files and files.glob == str(Path.home() / "work" / "issues" / "*.md") != config_of(sc.PRODUCT_FILES, sc.FIRST, monkeypatch).glob
    assert str(unknown.value) == "there is no sync config other; coduck gh sync list lists them"


# The local issue store of a sync config and the paths of one for files.


def test_the_key_of_a_local_issue_store(monkeypatch):
    """The key of the local issue store of a sync config for CoDuck names the state repository it is given, and that
    of one for files its pattern and its archive, each with its ~ expanded, so that a product sync and a project
    sync of one pattern are two stores."""
    keys = {text: syncconfig.store_key(config_of(text, sc.EVERY, monkeypatch), repository) for text, repository in ((sc.PRODUCT, "default"), (sc.PROJECT, "team"), (sc.PRODUCT_FILES, None), (sc.PROJECT_FILES, None))}
    again = syncconfig.store_key(config_of(sc.PROJECT_FILES, sc.EVERY, monkeypatch), "default")

    assert keys == {
        sc.PRODUCT: "coduck:default",
        sc.PROJECT: "coduck:team",
        sc.PRODUCT_FILES: "files:/home/ada/work/issues/*.md|",
        sc.PROJECT_FILES: "files:/home/ada/work/launch/*.md|/home/ada/work/launch/archive",
    }
    assert again == keys[sc.PROJECT_FILES], "a sync config for files belongs to no state repository"


@pytest.mark.parametrize("case", sc.PATHS, ids=named(sc.PATHS))
def test_a_pattern_selects_the_paths_it_matches_outside_the_archive(case, monkeypatch):
    """A pattern is matched segment by segment, a star, a question mark and a set of characters within one segment,
    as glob.glob reads a pattern that is not recursive: a name that starts with a dot is matched only by a segment
    that starts with one. A path strictly inside the archive is in the archive and is not selected, whatever the
    pattern says. The folder a pattern starts from is its path up to the first segment with a wildcard, and for a
    pattern without one the folder of its file."""
    config = dataclasses.replace(config_of(sc.PROJECT_FILES, sc.EVERY, monkeypatch), glob=case.glob, archive=case.archive)

    found = tuple(sc.Selected(one.path, syncconfig.selects(config, Path(one.path)), syncconfig.in_archive(config, Path(one.path))) for one in case.paths)

    assert found == case.paths
    assert syncconfig.glob_root(case.glob) == Path(case.root)


@pytest.mark.parametrize(("create_in", "number", "slug", "path"), sc.NEW_PATHS)
def test_the_path_of_a_new_file_is_create_in_with_the_number_and_the_words(create_in, number, slug, path, monkeypatch):
    """The path of a new file is that of create_in with each {number} as the number of the issue on GitHub and each
    {slug} as the words of its title, which the caller made; anything else in braces stays as it is."""
    config = dataclasses.replace(config_of(sc.PROJECT_FILES, sc.EVERY, monkeypatch), create_path=create_in)

    assert syncconfig.new_path(config, number, slug) == Path(path)


def test_a_sync_config_for_coduck_selects_no_path_and_makes_none(monkeypatch):
    """A sync config for CoDuck has no pattern and no archive: it selects no path, holds none in an archive, and is
    asked for no path of a new file."""
    config = config_of(sc.PRODUCT, sc.EVERY, monkeypatch)
    path = Path("/home/ada/work/issues/12-fix-the-parser.md")

    assert (syncconfig.selects(config, path), syncconfig.in_archive(config, path)) == (False, False)
    with pytest.raises(ValueError, match="no path"):
        syncconfig.new_path(config, 12, "fix-the-parser")
    with pytest.raises(ValueError, match="state repository"):
        syncconfig.store_key(config, None)
