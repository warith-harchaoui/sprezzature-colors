"""
The command-line contract of lot 7 (2026-12-28), held by every command here.

stdout carries the result alone; JSON is one envelope ``{ok, data, error}``
asked for with ``--json``; a failure from outside the code is one line on
stderr; Ctrl-C exits 130; a bug keeps its traceback. The contrast audit and
``check`` are yes/no checks that gate CI, so they answer as grep does: 0 pass,
1 fail, 2 when they could not run.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import audit_contrast  # noqa: E402
import simulate_cvd  # noqa: E402
from os_helper import envelope as _envelope  # noqa: E402

from sprezzature_colors.cli import main as front_door  # noqa: E402


def test_a_passing_pair_is_a_successful_envelope() -> None:
    result = CliRunner().invoke(front_door, ["check", "#000000", "#FFFFFF", "--json"])
    assert result.exit_code == 0, result.output
    envelope = json.loads(result.stdout)
    assert envelope["ok"] is True and envelope["data"]["passes"] is True


def test_a_failing_audit_stays_ok_and_exits_one(capsys) -> None:
    assert audit_contrast.main(["--json", "--target", "21"]) == 1
    envelope = json.loads(capsys.readouterr().out)
    assert envelope["ok"] is True and envelope["error"] is None
    assert not all(p["passes"] for p in envelope["data"]["pairs"])


def test_a_missing_palette_is_a_failed_envelope_and_one_line(tmp_path, capsys) -> None:
    missing = tmp_path / "nope.json"
    assert audit_contrast.main(["--json", "--palette", str(missing)]) == 2
    out, err = capsys.readouterr()
    envelope = json.loads(out)
    assert envelope["ok"] is False and envelope["data"] is None
    assert envelope["error"]["type"] == "OSError"
    lines = err.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("Error: OSError: cannot read the palette")


def test_an_unreadable_colour_on_the_front_door_exits_two() -> None:
    result = CliRunner().invoke(front_door, ["check", "not-a-colour", "#FFFFFF", "--json"])
    assert result.exit_code == 2
    assert json.loads(result.stdout)["error"]["type"] == "ValueError"
    assert result.stderr.startswith("Error: ValueError: ")


def test_the_simulation_keeps_its_progress_off_stdout(tmp_path, capsys) -> None:
    from PIL import Image

    source = tmp_path / "s.png"
    Image.new("RGB", (4, 4), (200, 30, 30)).save(source)
    assert simulate_cvd.main([str(source), "--out", str(tmp_path)]) == 0
    out, err = capsys.readouterr()
    assert out == "" and "Wrote" in err


def test_ctrl_c_exits_130(capsys, monkeypatch) -> None:
    def interrupted(*_a: object, **_kw: object) -> dict:
        raise KeyboardInterrupt

    monkeypatch.setattr(audit_contrast, "audit", interrupted)
    assert audit_contrast.main(["--json"]) == _envelope.INTERRUPTED
    assert json.loads(capsys.readouterr().out)["error"]["type"] == "KeyboardInterrupt"


def test_a_bug_keeps_its_traceback(monkeypatch) -> None:
    def buggy(*_a: object, **_kw: object) -> dict:
        raise ZeroDivisionError("a bug")

    monkeypatch.setattr(audit_contrast, "audit", buggy)
    with pytest.raises(ZeroDivisionError):
        audit_contrast.main([])


def test_format_json_is_refused_with_the_flag_that_replaced_it(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        audit_contrast.main(["--format", "json"])
    assert exc.value.code == 2
    assert "--json" in capsys.readouterr().err
    result = CliRunner().invoke(front_door, ["palette", "--format", "json"])
    assert result.exit_code == 2 and "--json" in result.stderr


def test_the_front_door_uses_the_envelope_group() -> None:
    assert isinstance(front_door, _envelope.Group)


def _choices(command: click.Command) -> list[tuple[str, list[str]]]:
    found = [
        (f"{command.name} {p.name}", [str(c) for c in p.type.choices])
        for p in command.params
        if isinstance(p.type, click.Choice)
    ]
    for sub in getattr(command, "commands", {}).values():
        found.extend(_choices(sub))
    return found


def test_no_command_offers_json_as_a_format_choice() -> None:
    commands = [front_door, audit_contrast._command, simulate_cvd._command]
    offending = [n for c in commands for n, values in _choices(c) if "json" in values]
    pattern = re.compile(r"Choice\(\s*\[[^\]]*[\"']json[\"']", re.S)
    sources = [*REPO.glob("sprezzature_colors/**/*.py"), *REPO.glob("scripts/*.py")]
    offending += [str(p) for p in sources if pattern.search(p.read_text(encoding="utf-8"))]
    assert offending == []


def test_the_envelope_comes_from_os_helper_and_stays_light() -> None:
    """No copy of the envelope is left, and the CLI imports pull neither requests nor yaml."""
    assert not (REPO / "sprezzature_colors" / "_envelope.py").exists()
    probe = (
        "import sys\n"
        "import sprezzature_colors.cli, sprezzature_colors._contract\n"
        "heavy = sorted(m for m in sys.modules if m.split('.')[0] in ('requests', 'yaml'))\n"
        "print('os_helper.envelope' in sys.modules, heavy)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe], cwd=REPO, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "True []"
