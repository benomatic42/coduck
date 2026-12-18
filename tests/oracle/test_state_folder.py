"""Rule 405: where the state folder is. CODUCK_STATE_HOME names it for one process and those it starts; the key folder
of the table state in CoDuck's config file, config.toml in the folder coduck of $XDG_CONFIG_HOME, names it for every
process of the user; else it is $XDG_STATE_HOME/coduck, else ~/.local/state/coduck. coduck state folder prints it.
The config file configures the program on this machine, and never what is written into the data."""

import json

import pytest

import statefixtures as sf


def config_file(isolated, text: str):
    """CoDuck's config file of the isolated home, whose XDG_CONFIG_HOME is its .config."""
    where = isolated.home / ".config" / "coduck" / "config.toml"
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(text)
    return where


def folder_of(coduck, tmp_path, env: dict[str, str | None] | None = None) -> dict:
    return json.loads(coduck.ok(tmp_path, "state", "folder", "-j", env=env).out)


def test_without_config_the_state_folder_is_that_of_xdg_state_home(coduck, isolated, tmp_path):
    plain = coduck.ok(tmp_path, "state", "folder")

    assert sf.outcome(plain) == (0, f"{isolated.state / 'coduck'}\n", "")
    assert folder_of(coduck, tmp_path) == {"folder": str(isolated.state / "coduck"), "from": "default"}


def test_the_config_file_moves_the_state_folder_for_every_command_and_the_server(coduck, isolated, start_server, tmp_path):
    elsewhere = tmp_path / "elsewhere" / "coduck"
    config_file(isolated, f'[state]\nfolder = "{elsewhere}"\n')

    made = coduck(tmp_path, "product", "new", "-t", "CoDuck")
    server = start_server()
    state = server.get("/api/state").expect_ok().json

    assert made.status == 0, made.err
    assert folder_of(coduck, tmp_path) == {"folder": str(elsewhere), "from": "config"}
    assert (elsewhere / "state.git").is_dir()
    assert state["path"] == str(elsewhere / "state.git")
    assert not (isolated.state / "coduck" / "state.git").exists()


def test_the_config_file_is_found_under_xdg_config_home_where_that_is_set(coduck, isolated, tmp_path):
    config_file(isolated, f'[state]\nfolder = "{tmp_path / "of-the-home"}"\n')
    named = tmp_path / "named" / "coduck" / "config.toml"
    named.parent.mkdir(parents=True)
    named.write_text(f'[state]\nfolder = "{tmp_path / "of-the-named"}"\n')

    found = folder_of(coduck, tmp_path, env={"XDG_CONFIG_HOME": str(tmp_path / "named")})

    assert found == {"folder": str(tmp_path / "of-the-named"), "from": "config"}
    assert folder_of(coduck, tmp_path)["folder"] == str(tmp_path / "of-the-home")


def test_a_server_keeps_the_state_folder_it_started_in_whatever_the_config_file_says_meanwhile(coduck, isolated, start_server, tmp_path):
    """Rules 405 and 407: a server finds the state folder once, as it starts, as it reads current once, so a config
    file that is changed, or is no TOML for a moment while it is saved, reaches the next start and never a server
    that runs."""
    first, second = tmp_path / "first" / "coduck", tmp_path / "second" / "coduck"
    where = config_file(isolated, f'[state]\nfolder = "{first}"\n')
    assert coduck(tmp_path, "product", "new", "-t", "CoDuck").status == 0
    server = start_server()
    assert server.get("/api/state").expect_ok().json["path"] == str(first / "state.git")

    where.write_text("[state\n")
    while_broken = server.get("/api/state")
    refused = coduck(tmp_path, "state", "folder")
    where.write_text(f'[state]\nfolder = "{second}"\n')
    after = server.get("/api/state")

    assert (while_broken.status, while_broken.json["path"]) == (200, str(first / "state.git"))
    assert refused.status == 1
    assert (after.status, after.json["path"]) == (200, str(first / "state.git"))
    assert [product["title"] for product in server.get("/api/products").expect_ok().json["products"]] == ["CoDuck"]
    assert not second.exists()
    assert folder_of(coduck, tmp_path) == {"folder": str(second), "from": "config"}


def test_a_tilde_at_the_start_of_the_folder_is_the_home_folder(coduck, isolated, tmp_path):
    config_file(isolated, '[state]\nfolder = "~/kept/coduck"\n')

    assert folder_of(coduck, tmp_path) == {"folder": str(isolated.home / "kept" / "coduck"), "from": "config"}


def test_coduck_state_home_wins_over_the_config_file(coduck, isolated, tmp_path):
    config_file(isolated, f'[state]\nfolder = "{tmp_path / "configured"}"\n')
    scratch = tmp_path / "scratch"

    made = coduck(tmp_path, "product", "new", "-t", "CoDuck", env={"CODUCK_STATE_HOME": str(scratch)})

    assert made.status == 0, made.err
    assert folder_of(coduck, tmp_path, env={"CODUCK_STATE_HOME": str(scratch)}) == {"folder": str(scratch), "from": "env"}
    assert (scratch / "state.git").is_dir()
    assert not (tmp_path / "configured").exists()


def test_the_config_file_wins_over_xdg_state_home(coduck, isolated, tmp_path):
    """XDG_STATE_HOME is often set for other tools, so it does not undo the user's own choice for CoDuck."""
    config_file(isolated, f'[state]\nfolder = "{tmp_path / "configured"}"\n')

    assert folder_of(coduck, tmp_path, env={"XDG_STATE_HOME": str(tmp_path / "xdg")})["folder"] == str(tmp_path / "configured")


def test_keys_and_tables_it_does_not_know_are_left_alone(coduck, isolated, tmp_path):
    config_file(isolated, '[later]\nanything = 1\n[state]\nother = "x"\n')

    assert folder_of(coduck, tmp_path) == {"folder": str(isolated.state / "coduck"), "from": "default"}


@pytest.mark.parametrize("value", ['"kept/coduck"', '""', "7", '["/a", "/b"]'])
def test_a_folder_that_is_no_absolute_path_is_refused_and_nothing_is_written(coduck, isolated, tmp_path, value):
    where = config_file(isolated, f"[state]\nfolder = {value}\n")

    made = coduck(tmp_path, "product", "new", "-t", "CoDuck")

    assert made.status == 1
    assert made.err.startswith(f"coduck: the key folder of the table state in {where} is ")
    assert made.err.endswith(", which is no absolute path; write the full path of the state folder there\n")
    assert not (isolated.state / "coduck" / "state.git").exists()


@pytest.mark.parametrize("line", ['state = "/srv/coduck"', "state = 7"])
def test_a_state_that_is_no_table_is_refused_and_nothing_is_written(coduck, isolated, tmp_path, line):
    """The folder written as the value of state itself is refused, where leaving it alone would make a new, empty
    state repository at the default."""
    where = config_file(isolated, f"{line}\n")

    made = coduck(tmp_path, "product", "new", "-t", "CoDuck")

    assert made.status == 1
    assert made.err.startswith(f"coduck: state in {where} is ")
    assert made.err.endswith(", which is no table; name the state folder as the key folder of the table [state]\n")
    assert not (isolated.state / "coduck" / "state.git").exists()


def test_a_coduck_state_home_that_is_no_absolute_path_is_refused(coduck, isolated, tmp_path):
    made = coduck(tmp_path, "state", "folder", env={"CODUCK_STATE_HOME": "scratch"})

    assert sf.outcome(made) == (1, "", "coduck: CODUCK_STATE_HOME names 'scratch', which is no absolute path; name the state folder by its full path\n")


def test_a_config_file_that_is_no_toml_is_refused_naming_it(coduck, isolated, tmp_path):
    where = config_file(isolated, "[state\n")

    made = coduck(tmp_path, "state", "list")

    assert made.status == 1
    assert made.err.startswith(f"coduck: CoDuck's config file {where} is no TOML: ")
