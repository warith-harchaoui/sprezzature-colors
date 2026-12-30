"""
The three palettes of https://deraison.ai/colors, as this package ships them.

The site is the source of truth for every colour in the suite. These tests
check that the copies agree with one another; whether they agree with the site
is ``scripts/sync_palettes.py``'s job, run when the site changes.
"""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

THEMES = ("corporate", "academic", "print")
NAMES = [
    "Red",
    "Orange",
    "Yellow",
    "Green",
    "Turquoise",
    "Blue",
    "Purple",
    "Pink",
    "Brown",
    "Black",
    "Gray",
]


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("theme", THEMES)
def test_each_palette_has_the_eleven_names_in_order(theme: str) -> None:
    """Same eleven names, same order, in every palette; no white since 2026-11-13."""
    rows = _rows(REPO / "references" / f"palette-{theme}.csv")
    assert [r["Name"] for r in rows] == NAMES
    for r in rows:
        assert r["Hexcode"].startswith("#") and len(r["Hexcode"]) == 7
        assert r["LightHex"].startswith("#") and len(r["LightHex"]) == 7


def test_palette_csv_is_derived_from_the_corporate_csv() -> None:
    """palette.csv is what sync_palettes makes of palette-corporate.csv, nothing else."""
    from sync_palettes import derive_palette_csv

    corporate = (REPO / "references" / "palette-corporate.csv").read_text(encoding="utf-8")
    assert (REPO / "references" / "palette.csv").read_text(encoding="utf-8") == derive_palette_csv(
        corporate
    )


@pytest.mark.parametrize("name", ["palette.csv"] + [f"palette-{t}.csv" for t in THEMES])
def test_skill_copy_matches_references(name: str) -> None:
    """The skill an agent reads carries the same palettes as the package."""
    skill = REPO / "sprezzature_colors" / "skill" / "references" / name
    assert skill.read_bytes() == (REPO / "references" / name).read_bytes()


def test_palettes_ship_in_the_wheel() -> None:
    """Every palette CSV is declared as package data, or pip installs none of them."""
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    for name in ["palette.csv"] + [f"palette-{t}.csv" for t in THEMES]:
        assert f'"{name}"' in text


def test_default_audit_palette_follows_the_corporate_palette() -> None:
    """The audit's built-in brand tokens carry the corporate hex and light tint."""
    from _colors import theme_rows
    from audit_contrast import DEFAULT_PALETTE

    rows = {r["Name"].lower(): r for r in theme_rows("corporate")}
    brands = {
        k.removeprefix("brand-"): v for k, v in DEFAULT_PALETTE.items() if k.startswith("brand-")
    }
    assert brands
    for name, token in brands.items():
        assert token["DEFAULT"] == rows[name]["Hexcode"]
        assert token["light"] == rows[name]["LightHex"]


@pytest.mark.parametrize("theme", THEMES)
def test_theme_palette_has_the_eight_hues(theme: str) -> None:
    """theme_palette() returns the eight hues, all distinct (pink no longer borrows purple)."""
    from _colors import SATURATED, theme_palette

    pal = theme_palette(theme)
    assert list(pal) == list(SATURATED)
    assert len(set(pal.values())) == 8


def test_unknown_theme_raises() -> None:
    from _colors import theme_rows

    with pytest.raises(ValueError):
        theme_rows("pastel")


@pytest.mark.parametrize("target", [3.0, 4.5, 7.0])
def test_every_fix_suggestion_meets_its_target_as_a_hex(target: float) -> None:
    """A suggested hex is measured as shipped: rounded to 8 bits, inside sRGB.

    The search used to judge the unrounded, possibly out-of-gamut colour, and
    offered #C30000 at 7.10 for a red that measures 6.33.
    """
    from _colors import contrast_ratio_hex, parse_hex_linear
    from audit_contrast import DEFAULT_PALETTE, adjust_for_contrast, normalize_palette

    flat = normalize_palette(DEFAULT_PALETTE)
    for fg in flat.values():
        for bg in ("#FFFFFF", "#000000", "#F2F2F7", "#1C1C1E"):
            if len(fg) != 7:
                continue
            found = adjust_for_contrast(parse_hex_linear(fg), parse_hex_linear(bg), target)
            if found is None:
                continue
            hexv, ratio = found
            assert contrast_ratio_hex(hexv, bg) >= target, (fg, bg, hexv)
            assert abs(contrast_ratio_hex(hexv, bg) - ratio) < 1e-9


def _site_copy(tmp_path: Path) -> Path:
    """A source folder holding the three palettes as they ship."""
    for theme in THEMES:
        name = f"palette-{theme}.csv"
        (tmp_path / name).write_bytes((REPO / "references" / name).read_bytes())
    return tmp_path


def test_a_missing_column_is_named_not_a_key_error() -> None:
    """A site CSV that lost a column says which one, before anything is written."""
    from sync_palettes import derive_palette_csv

    with pytest.raises(ValueError, match="Emotion"):
        derive_palette_csv("Name,Hexcode,LightHex\nRed,#FF0000,#FFCCCC\n")


def test_sync_refuses_a_broken_source_with_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing column or a non-UTF-8 file answers 2 and one line, no traceback."""
    from sync_palettes import main

    before = (REPO / "references" / "palette.csv").read_bytes()
    source = _site_copy(tmp_path)
    (source / "palette-corporate.csv").write_text("Name,Hexcode\nRed,#FF0000\n", encoding="utf-8")
    assert main(["--source", str(source)]) == 2
    assert "LightHex" in capsys.readouterr().err

    (source / "palette-corporate.csv").write_bytes(b"Name,Hexcode\nRouge \xe9clatant,#FF0000\n")
    assert main(["--source", str(source)]) == 2
    assert "palette-corporate.csv" in capsys.readouterr().err
    assert (REPO / "references" / "palette.csv").read_bytes() == before


def test_a_caller_editing_the_rows_does_not_repaint_the_process() -> None:
    """load_palette and theme_rows hand out copies, not the cache itself."""
    import _colors

    for load in (_colors.load_palette, lambda: _colors.theme_rows("academic")):
        rows = load()
        original = rows[0]["Hexcode"]
        rows[0]["Hexcode"] = "#123456"
        rows.append({"Hexcode": "#654321"})
        again = load()
        assert again[0]["Hexcode"] == original
        assert len(again) == len(rows) - 1


def _this_checkouts_sync() -> ModuleType:
    """Load ``scripts/sync_palettes.py`` from this checkout, by its path.

    ``import sync_palettes`` takes the first one on ``sys.path``. An editable
    install of another checkout puts its own ``scripts/`` there first as soon
    as one of its modules is imported, so a test run from a worktree would
    patch that copy.
    """
    spec = importlib.util.spec_from_file_location(
        "sync_palettes_of_this_checkout", REPO / "scripts" / "sync_palettes.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_site_is_read_through_os_helper_with_a_pause_between_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three GETs to one server go out with a jittered pause between them.

    They went out back to back. The answer is read as strict UTF-8, as before,
    with the site's ``\\r\\n`` turned into ``\\n``.
    """
    import os_helper as osh

    sync_palettes = _this_checkouts_sync()
    asked: list[str] = []
    paused: list[float] = []

    def http_request(url: str, **kwargs: object) -> osh.HttpResponse:
        asked.append(url)
        name = url.rsplit("/", 1)[1]
        body = (REPO / "references" / name).read_bytes().replace(b"\n", b"\r\n")
        return osh.HttpResponse(200, body, url=url)

    monkeypatch.setattr(sync_palettes.osh, "http_request", http_request)
    monkeypatch.setattr(sync_palettes.time, "sleep", paused.append)
    monkeypatch.setattr(sync_palettes, "REPO", tmp_path)
    monkeypatch.setattr(sync_palettes, "TARGETS", (tmp_path / "references",))
    (tmp_path / "references").mkdir()

    assert sync_palettes.main(["--source", "https://example.invalid/colors/"]) == 0
    assert asked == [f"https://example.invalid/colors/palette-{t}.csv" for t in THEMES]
    assert len(paused) == len(THEMES) - 1
    assert all(sync_palettes.PAUSE_S[0] <= s <= sync_palettes.PAUSE_S[1] for s in paused)
    for theme in THEMES:
        name = f"palette-{theme}.csv"
        assert (tmp_path / "references" / name).read_bytes() == (REPO / "references" / name).read_bytes()


def test_an_error_status_from_the_site_answers_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A 404 is refused, named, and nothing is written."""
    import os_helper as osh

    sync_palettes = _this_checkouts_sync()
    monkeypatch.setattr(
        sync_palettes.osh, "http_request", lambda url, **kw: osh.HttpResponse(404, b"", url=url)
    )
    before = (REPO / "references" / "palette.csv").read_bytes()
    assert sync_palettes.main(["--source", "https://example.invalid/colors/"]) == 2
    assert "HTTP 404" in capsys.readouterr().err
    assert (REPO / "references" / "palette.csv").read_bytes() == before
