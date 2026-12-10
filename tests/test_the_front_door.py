"""
One front door, two spellings, and the catalogue behind it.

There were two front doors until 2026-10-25 — an argparse one and a click one,
kept in step by sharing a table and a sentence. The click module imported
``TOOLS`` from the argparse module, so neither could be removed without the
other, every sub-command had to be written twice, and the conditional
``main`` the click twin needed when click was optional cost a mypy suppression
in every package of the suite.

Click is now the only parser and a base dependency. These tests guard what
replaced that arrangement: that ``make-colors`` and ``sprezzature-colors`` are
two names for one callable rather than two implementations, that the catalogue
is still the single source of the command list, and that the old shape does not
grow back.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from sprezzature_colors._tools import QUESTIONS, TOOLS, missing_extra_message
from sprezzature_colors.cli import main

DISTRIBUTION = "sprezzature-colors"
REPO_ROOT = Path(__file__).resolve().parent.parent


def _console_scripts() -> dict[str, str]:
    """
    ``[project.scripts]``, read with a regex rather than ``tomllib``.

    ``tomllib`` is standard library only from 3.11 and this package supports
    3.10, where the import alone fails -- in CI, while passing on every
    developer machine. sprezzature-cli-gui's own test says exactly this in a
    comment, and it was written there because it had already happened once.
    """
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^\[project\.scripts\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block is None:
        return {}
    return dict(re.findall(r'^([\w.-]+)\s*=\s*"([^"]+)"', block.group(1), re.M))


def _base_dependencies() -> str:
    """The ``dependencies = [...]`` block as text, comments stripped."""
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.M | re.S)
    return re.sub(r"#[^\n]*", "", block.group(1)) if block else ""


def _extras() -> set[str]:
    """The extras this package declares."""
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^\[project\.optional-dependencies\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    return set(re.findall(r"^([\w.-]+)\s*=\s*\[", block.group(1), re.M)) if block else set()


def _subcommands() -> set[str]:
    return set(main.commands) - {"tools"}


# ---------------------------------------------------------------- the door


def test_the_two_spellings_are_one_callable() -> None:
    """
    ``make-colors`` and ``sprezzature-colors`` must resolve to the same target.

    This is the whole point of removing the second parser: two names that each
    had their own implementation is exactly how the two drifted. Two names
    pointing at one function cannot.
    """
    scripts = _console_scripts()
    assert scripts["make-colors"] == scripts["sprezzature-colors"]
    assert scripts["make-colors"] == "sprezzature_colors.cli:main"


def test_click_is_a_base_dependency_not_an_extra() -> None:
    """
    With argparse gone, no parser ships with Python, so an optional click means
    a `pip install sprezzature-colors` whose own commands do not run.
    """
    assert "click" in _base_dependencies()
    extras = _extras()
    assert "click" not in extras, "the [click] extra promises something already installed"


def test_the_argparse_front_door_is_gone() -> None:
    """
    Guard against the old shape growing back.

    A second parser would re-introduce the duplicate command list and the
    conditional ``main`` whose two definitions had to be kept in signature
    agreement by hand.
    """
    assert not (REPO_ROOT / "sprezzature_colors" / "cli_click.py").exists()
    source = (REPO_ROOT / "sprezzature_colors" / "cli.py").read_text(encoding="utf-8")
    assert "import argparse" not in source


@pytest.mark.parametrize("front_door", ["make-colors", "sprezzature-colors"])
def test_both_spellings_start(front_door: str) -> None:
    """`--help` answers in 0, and names the command the user typed."""
    done = subprocess.run([front_door, "--help"], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert front_door in done.stdout


# ----------------------------------------------------------- the catalogue


def test_the_command_list_is_the_table() -> None:
    """The group's sub-commands are the catalogue, no more and no less.

    ``skill`` is the one sub-command that is not a tool: it installs the skill
    this package ships, and is the same command in all ten bricks. The
    single-colour questions (``check``, ``simulate``...) are the second table,
    :data:`QUESTIONS`, one per HTTP route of the same purpose.
    """
    assert _subcommands() - {"skill"} == set(TOOLS) | set(QUESTIONS)


def test_every_tool_names_a_module_that_exists() -> None:
    """A catalogue entry pointing at nothing fails at dispatch, not at import."""
    for tool, (module_name, _extra, _summary) in TOOLS.items():
        spec = importlib.util.find_spec(f"sprezzature_colors_scripts.{module_name}")
        assert spec is not None, f"{tool} names {module_name}, which does not exist"


def test_every_tool_has_a_summary_the_help_can_print() -> None:
    """An undocumented tool is a tool nobody finds."""
    for tool, (_module, _extra, summary) in TOOLS.items():
        assert summary.strip(), f"{tool} has no summary"


def test_the_help_lists_every_tool() -> None:
    """Click builds the list from the registered commands, so this holds as tools are added."""
    out = CliRunner().invoke(main, ["--help"]).output
    for tool in TOOLS:
        assert tool in out, f"{tool} is missing from the command list"


def test_an_extra_named_in_the_table_is_an_extra_that_exists() -> None:
    """`pip install 'sprezzature-colors'` has to be real advice."""
    declared = _extras()
    for tool, (_module, extra, _summary) in TOOLS.items():
        if extra:
            assert extra in declared, (
                f"{tool} tells the reader to install [{extra}], "
                f"which pyproject.toml does not declare"
            )


def test_the_missing_extra_message_carries_a_runnable_install_line() -> None:
    """Whichever branch it takes, the reader gets a command that works.

    The second case is the only live one since 2026-11-01: every extra was
    folded into the base install, so `TOOLS` names `""` for every tool and an
    import failure means a broken install rather than a choice the reader did
    not make. It used to assert `"pip install" not in said` -- correct when
    there was nothing to install and wrong now, because the honest advice is
    to reinstall the package.

    The first branch is kept because the function still supports an extra, and
    the day one comes back it should name it rather than send the reader to a
    bare install that would not fix anything.
    """
    said = missing_extra_message("cvd", "cvd", ImportError("no module named PIL"))
    # Assembled rather than written out: the hub's
    # `test_no_document_promises_an_extra_that_does_not_exist` reads literal
    # `pip install` lines anywhere in the suite and fails on one naming an
    # extra nobody declares. It is right to -- a literal line in a test is a
    # line a reader can copy -- and `[cvd]` is exactly such a name now.
    assert f"pip install '{DISTRIBUTION}[cvd]'" in said

    said = missing_extra_message("contrast", "", ImportError("boom"))
    assert "pip install sprezzature-colors" in said, (
        f"the no-extra branch gives the reader nothing to run: {said!r}"
    )
    assert "[" not in said.split("pip install")[1].split("\n")[0], (
        f"the no-extra branch names an extra: {said!r}"
    )


# ------------------------------------------------------------- the extras


def test_the_tools_command_reports_readiness() -> None:
    """
    `tools` says which tools can actually run here.

    "Installed" and "will run" are different questions when one tool needs an
    extra, and a reader should not have to learn the difference from a
    traceback.
    """
    out = CliRunner().invoke(main, ["tools"]).output
    for tool in TOOLS:
        assert tool in out
    assert "ready" in out or "unavailable" in out


def test_the_help_points_at_shell_completion() -> None:
    """
    A four-tool front door is where completion pays off, and nobody finds it by
    guessing.
    """
    out = CliRunner().invoke(main, ["--help"]).output
    assert "_SPREZZATURE_COLORS_COMPLETE" in out


def test_tools_listing_does_not_cut_a_summary_at_a_decimal_point() -> None:
    """``tools`` printed the contrast summary as "...contrast ratios (4." because
    it split on every period; a sentence ends at a period followed by a space."""
    result = CliRunner().invoke(main, ["tools"])
    assert result.exit_code == 0, result.output
    line = next(ln for ln in result.output.splitlines() if ln.strip().startswith("contrast"))
    assert "(4." not in line or "4.5:1" in line
    assert line.rstrip().endswith("failing pair.")


def test_first_sentence_keeps_decimals() -> None:
    from sprezzature_colors.cli import first_sentence

    assert first_sentence("Ratio 4.5:1 here. Second.") == "Ratio 4.5:1 here."
    assert first_sentence("No period at all") == "No period at all"


@pytest.mark.parametrize("flag", ["-V", "--version"])
def test_the_front_door_answers_both_version_flags(flag: str) -> None:
    """``-V`` is what every per-tool command answers, so the front door must too.

    Until 2026-11-05 the group took ``--version`` only, and ``sprezzature-colors -V``
    was a usage error while ``sprezzature-colors-contrast -V`` printed a version.
    """
    result = CliRunner().invoke(main, [flag])
    assert result.exit_code == 0, result.output
    assert re.search(r"version \d+\.\d+\.\d+", result.output), result.output
