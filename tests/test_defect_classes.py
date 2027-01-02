"""
One test per class of defect found in the audit of 2026-12-10.

Each test is named after what went wrong, not after the function it calls, and
each was run once against the code with its fix undone, to see it fail. The
reference values are published ones: the WCAG ratios WebAIM's contrast checker
prints, the CSS Color 4 conversions every browser agrees on, and the Machado,
Oliveira and Fernandes (2009) matrices at severity 1.0.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

import sprezzature_colors as sc

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


# ------------------------------------------------------------- hex parsing


@pytest.mark.parametrize(
    "bad", ["#-fffff", "#+fffff", "#ff ff ff", "#１２３４５６", "#ff_fff", "##fff"]
)
def test_hex_parser_rejects_signs_blanks_and_non_ascii_digits(bad: str) -> None:
    """``int(x, 16)`` read ``#-fffff`` as a red channel of -15, ``#ff ff ff``
    as (255, 15, 15) and full-width digits as ASCII ones."""
    with pytest.raises(ValueError):
        sc.parse_hex(bad)
    with pytest.raises(ValueError):
        sc.parse_hex_rgba(bad)


def test_four_digit_hex_is_read_by_every_parser() -> None:
    """``#RGBA`` was accepted by the alpha-aware parser and refused by
    ``parse_hex``, so the HTTP routes answered 400 to a valid CSS colour."""
    assert sc.parse_hex("#f008") == (255, 0, 0)
    assert sc.parse_hex_rgba("#f008")[:3] == (255, 0, 0)


# ------------------------------------------------------ CSS colour syntax


@pytest.mark.parametrize(
    ("css", "expected"),
    [
        ("rgb(255 0 0)", (255, 0, 0, 1.0)),
        ("rgba(0, 0, 0, .5)", (0, 0, 0, 0.5)),
        ("rgb(100% 0% 0% / 50%)", (255, 0, 0, 0.5)),
        ("hsl(120 100% 25%)", (0, 128, 0, 1.0)),  # CSS "green"
        ("hsl(120deg, 100%, 25%)", (0, 128, 0, 1.0)),
        ("hsla(0.5turn 100% 50% / .2)", (0, 255, 255, 0.2)),
        ("hwb(0 0% 0%)", (255, 0, 0, 1.0)),
        ("hwb(0 60% 60%)", (128, 128, 128, 1.0)),
        ("oklch(62.8% 0.2577 29.23)", (255, 0, 0, 1.0)),  # CSS Color 4: red
        ("oklch(0.452 0.313 264.05)", (0, 0, 255, 1.0)),  # blue
        ("oklab(0.452 -0.032 -0.312)", (2, 0, 255, 1.0)),
        ("RebeccaPurple", (102, 51, 153, 1.0)),
        ("transparent", (0, 0, 0, 0.0)),
    ],
)
def test_css_colour_syntaxes_match_reference_values(
    css: str, expected: tuple[int, int, int, float]
) -> None:
    """The audit refused every colour that was not hex, while the Tailwind
    config this package emits carries ``rgba()`` and Tailwind 4 writes its
    whole palette in ``oklch()``."""
    r, g, b, a = sc.parse_color(css)
    assert (r, g, b) == expected[:3]
    assert a == pytest.approx(expected[3])


@pytest.mark.parametrize(
    "bad",
    [
        "rgb(nan 0 0)",
        "rgb(1 2)",
        "lab(50 20 30)",
        "hsl(10% 50% 50%)",
        "rgb(0 0 0 / )",
        "x" * 10_000,
        "",
        "rgba(0, 0, 0, 0.9",
        # Reads as inf: round() raised OverflowError, a hue came out grey.
        "rgb(1e999, 0, 0)",
        "hsl(1e999deg 50% 50%)",
    ],
)
def test_unreadable_css_is_a_value_error_not_a_guess(bad: str) -> None:
    """Anything that is not a colour is refused, a megabyte string included."""
    with pytest.raises(ValueError):
        sc.parse_color(bad)


def test_colour_text_length_is_bounded() -> None:
    """A readable colour padded past the cap is refused before any parsing:
    the bound is on the work, not on what the text happens to say."""
    assert sc.parse_color(" " * 100 + "#000") == (0, 0, 0, 1.0)
    with pytest.raises(ValueError, match="characters"):
        sc.parse_color(" " * 300 + "#000")


def test_the_audit_reads_css_colours() -> None:
    """A design-token file in ``oklch()`` / ``rgba()`` is audited, not refused."""
    result = sc.audit_palette(
        sc.normalize_palette({"label-a": "oklch(20% 0 0)", "surface-b": "rgb(255 255 255)"}),
        4.5,
        False,
    )
    assert result["pairs"][0]["passes"] is True


# ------------------------------------------------------- reference values


@pytest.mark.parametrize(
    ("fg", "bg", "ratio"),
    [
        ("#000000", "#FFFFFF", 21.0),
        ("#777777", "#FFFFFF", 4.48),
        ("#767676", "#FFFFFF", 4.54),
        ("#0000FF", "#FFFFFF", 8.59),
        ("#FF0000", "#FFFFFF", 4.0),
        ("#808080", "#000000", 5.32),
    ],
)
def test_wcag_ratios_match_reference_values(fg: str, bg: str, ratio: float) -> None:
    """The ratios WebAIM's checker prints for the same pairs."""
    assert round(sc.contrast_ratio_hex(fg, bg), 2) == ratio


def test_machado_matrices_match_the_published_table() -> None:
    """Machado, Oliveira and Fernandes (2009), severity 1.0, first row of each."""
    assert sc.CVD_MATRICES["protanopia"][0] == (0.152286, 1.052583, -0.204868)
    assert sc.CVD_MATRICES["deuteranopia"][0] == (0.367322, 0.860646, -0.227968)
    assert sc.CVD_MATRICES["tritanopia"][0] == (1.255528, -0.076749, -0.178779)
    # Each row sums to 1, so white and greys stay themselves.
    for matrix in sc.CVD_MATRICES.values():
        assert sc.simulate_pixel((255, 255, 255), matrix) == (255, 255, 255)
        for row in matrix:
            assert sum(row) == pytest.approx(1.0, abs=1e-5)


# ----------------------------------------------------- the dark background


@pytest.mark.parametrize("bg", ["#000000", "#1C1C1E"])
def test_levels_move_marks_away_from_a_dark_background(bg: str) -> None:
    """The levels only ever darkened, so on a dark surface ``high-contrast``
    turned Red, Blue, Purple and Pink into near-blacks at 1:1, Red and Pink
    into one colour, and ``monochrome`` floored three greys at 1:1."""
    for theme in sc.THEMES:
        pal = {r["Base"]: r["Hexcode"] for r in sc.theme_palette_rows(theme)}
        high = sc.apply_level(pal, "high-contrast", bg=bg)
        assert min(sc.contrast_ratio_hex(h, bg) for h in high.values()) >= 7.0
        for level in ("monochrome", "deuteranopia", "protanopia", "tritanopia"):
            out = sc.apply_level(pal, level, bg=bg)
            assert len(set(out.values())) == len(out), (theme, level, out)
            assert min(sc.contrast_ratio_hex(h, bg) for h in out.values()) >= 3.0


def test_the_levels_command_takes_the_background() -> None:
    """``bg`` existed in the library and nowhere else: the command printed
    "contrast-vs-white" whatever the theme the palette was for."""
    import accessibility_levels

    out = CliRunner().invoke(
        accessibility_levels._command, ["--level", "high-contrast", "--bg", "#000000"]
    )
    assert out.exit_code == 0, out.output
    assert "contrast-vs-#000000" in out.output


# ------------------------------------------------------- the audit itself


def test_default_secondary_label_is_apples_sixty_percent() -> None:
    """The table had ``0x4D`` (30 %), Apple's tertiaryLabel, under
    ``label-secondary``; the Tailwind block of this package says 60 %."""
    import audit_contrast

    secondary = audit_contrast.DEFAULT_PALETTE["label-secondary"]
    assert sc.parse_hex_rgba(secondary["DEFAULT"])[3] == pytest.approx(0.6)
    assert sc.parse_hex_rgba(secondary["dark"])[3] == pytest.approx(0.6)


def test_fix_is_searched_from_the_painted_colours() -> None:
    """The fix search read raw digits: a 60 % grey label was "fixed" by
    dropping its alpha (the darkest answer, not the nearest), and a
    translucent surface was searched as if opaque, so a suggestion could fail
    the very target it was found for."""
    target = 4.5
    label = sc.audit_palette({"label-a": "#3C3C4399", "surface-a": "#FFFFFF"}, target, True)
    suggested = label["pairs"][0]["suggested"]
    assert suggested["hex"] != "#3C3C43"
    assert target <= suggested["ratio"] < 5.5

    pal = {"label-x": "#777777", "surface-x": "#00000080"}
    result = sc.audit_palette(pal, target, True)["pairs"][0]
    assert not result["passes"]
    assert sc.contrast_ratio_hex(result["suggested"]["hex"], "#00000080") >= target


def test_target_outside_the_wcag_range_is_a_usage_error() -> None:
    """A ratio runs from 1 to 21; ``--target 0`` passed every pair and
    ``--target nan`` failed every one, both with a meaningful-looking exit."""
    import audit_contrast

    for bad in ("0", "22", "nan", "-3"):
        with pytest.raises(SystemExit) as stop:
            audit_contrast.main(["--target", bad])
        assert stop.value.code == 2, bad


def test_palette_file_size_is_bounded(tmp_path: Path) -> None:
    """A path pointed at a video was read whole before being refused."""
    import audit_contrast

    # A valid palette padded with blanks, valid JSON too: only the size cap
    # refuses it (blanks alone would be refused as JSON, cap or not).
    palette = b'{"label-primary": "#000000", "surface-primary": "#FFFFFF"}'
    big = tmp_path / "big.json"
    big.write_bytes(palette + b" " * audit_contrast.MAX_PALETTE_BYTES)
    assert audit_contrast.main(["--palette", str(big)]) == 2
    big.write_bytes(palette)
    assert audit_contrast.main(["--palette", str(big)]) == 0


def test_deeply_nested_json_is_a_usage_error(tmp_path: Path) -> None:
    """``[[[[...`` blew Python's recursion limit and ended on a traceback."""
    import audit_contrast

    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100_000, encoding="utf-8")
    assert audit_contrast.main(["--palette", str(deep)]) == 2


# ------------------------------------------------------------ the images


def test_transparent_pixels_are_simulated_over_white(tmp_path: Path) -> None:
    """``convert("RGB")`` kept what transparent pixels store, black, so a
    chart with a transparent background was simulated on black."""
    from PIL import Image

    im = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    for kind in sc.CVD_MATRICES:
        assert sc.simulate_image(im, kind).getpixel((0, 0)) == (255, 255, 255)
    assert sc.grayscale_image(im).getpixel((0, 0)) == (255, 255, 255)


# -------------------------------------------------------------- the API


def _client():  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from sprezzature_colors.api import app

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "route, field, item, refused",
    [
        ("/v1/contrast", "pairs", {"foreground": "#000", "background": "#fff"}, 422),
        ("/v1/cvd", "colors", "#000", 422),
        ("/v1/adjust", "colors", "#000", 422),
        ("/v1/audit", "palette", None, 400),
        ("/v1/levels", "palette", None, 400),
    ],
)
def test_http_lists_are_bounded(route: str, field: str, item: object, refused: int) -> None:
    """A request of a million pairs held the server for as long as it took.
    Every route that takes a list or a palette refuses one item past the cap."""
    from sprezzature_colors.api import MAX_ITEMS

    n = MAX_ITEMS + 1
    if item is None:  # a palette: role name to colour
        prefix = "label-" if route == "/v1/audit" else "c"
        palette = {f"{prefix}{i}": "#000000" for i in range(n)}
        # A surface gives the labels a pair: without it the audit refuses the
        # palette as pairless, with the same 400 and the cap untested.
        if route == "/v1/audit":
            palette["surface-primary"] = "#FFFFFF"
        body: dict[str, object] = {field: palette}
    else:
        body = {field: [item] * n}
    assert _client().post(route, json=body).status_code == refused


def test_http_image_pixels_are_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pixel count is checked from the header, before any decoding."""
    from PIL import Image

    import sprezzature_colors.api as api

    monkeypatch.setattr(api, "MAX_IMAGE_PIXELS", 10)
    buf = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buf, format="PNG")
    body = {"image_base64": base64.b64encode(buf.getvalue()).decode()}
    assert _client().post("/v1/cvd-image", json=body).status_code == 400


# ------------------------------------------------------ surface parity


#: Command-line name -> MCP / HTTP operation id, for every capability.
SURFACES: dict[str, str] = {
    "contrast": "audit_palette",
    "cvd": "simulate_image_color_blindness",
    "series": "check_series_colors",
    "levels": "apply_accessibility_level",
    "palette-to-tailwind": "export_tailwind",
    "check": "check_contrast",
    "simulate": "simulate_color_blindness",
    "adjust": "adjust_lightness",
    "palette": "get_palette",
    "psychology": "get_color_psychology",
    "concepts": "search_concepts",
}


def test_every_capability_is_on_every_surface() -> None:
    """Four of the ten capabilities had a command and no route, six a route and
    no command. Each is now a command, an HTTP route and an MCP tool."""
    from sprezzature_colors.cli import main
    from sprezzature_colors.mcp import mcp

    assert set(SURFACES) == set(main.commands) - {"tools", "skill"}
    tools = {t.name for t in mcp.tools}
    assert set(SURFACES.values()) <= tools, set(SURFACES.values()) - tools


def test_the_tool_defaults_are_the_same_on_cli_and_http() -> None:
    """Same names, same defaults: an option is not worth a surface that
    quietly starts from another value."""
    import accessibility_levels
    import audit_contrast

    from sprezzature_colors.api import AuditRequest, LevelsRequest, tailwind

    def cli_default(cmd, name):  # type: ignore[no-untyped-def]
        param = next(p for p in cmd.params if p.name == name)
        # click 8.2 gives an unset flag a sentinel default; a flag is off.
        if getattr(param, "is_flag", False) and not isinstance(param.default, bool):
            return False
        return param.default

    audit_http = AuditRequest()
    assert cli_default(audit_contrast._command, "target") == audit_http.target
    assert cli_default(audit_contrast._command, "fix") is audit_http.fix is False
    assert cli_default(audit_contrast._command, "all_pairs") is audit_http.all_pairs is False
    levels_http = LevelsRequest()
    for name in ("level", "theme", "bg"):
        assert cli_default(accessibility_levels._command, name) == getattr(levels_http, name)
    import inspect

    import palette_to_tailwind

    http = inspect.signature(tailwind).parameters
    for name in ("theme", "emit", "with_dark", "include_neutrals"):
        assert cli_default(palette_to_tailwind._command, name) == http[name].default


def test_a_colour_means_the_same_thing_on_every_surface() -> None:
    """ "Blue" is the house blue everywhere, and a CSS colour is read alike."""
    from sprezzature_colors.cli import main

    out = CliRunner().invoke(main, ["check", "Blue", "white", "--json"])
    cli = json.loads(out.stdout)["data"]
    body = {"pairs": [{"foreground": "Blue", "background": "white"}]}
    http = _client().post("/v1/contrast", json=body).json()["results"][0]
    assert cli["foreground"] == http["foreground"] == "#0088FF"
    assert cli["ratio"] == http["ratio"]
    assert out.exit_code == 1  # 3.52:1 fails AA normal


# ------------------------------------- one name, one colour (2027-01-02)


def _audit_one(tmp_path: Path, palette: dict[str, str], capsys) -> dict:
    import audit_contrast

    path = tmp_path / "palette.json"
    path.write_text(json.dumps(palette), encoding="utf-8")
    audit_contrast.main(["--palette", str(path), "--json", "--fix"])
    return json.loads(capsys.readouterr().out)["data"]["pairs"][0]


def test_a_palette_name_is_the_house_colour_in_the_audit(tmp_path: Path, capsys) -> None:
    """``"Blue"`` was CSS blue here (8.59, a pass) and the house blue in ``check`` (3.52)."""
    pair = _audit_one(tmp_path, {"label-a": "Blue", "surface-b": "white"}, capsys)
    assert pair["fg"]["hex"] == "#0088FF" and pair["bg"]["hex"] == "white"
    assert pair["ratio"] == 3.52 and pair["passes"] is False


def test_a_palette_name_is_the_house_colour_as_a_background() -> None:
    import accessibility_levels

    out = CliRunner().invoke(accessibility_levels._command, ["--bg", "Blue"], standalone_mode=False)
    assert "contrast-vs-#0088FF" in out.output


def test_a_colour_form_left_out_is_not_called_no_css_colour() -> None:
    """``lab()`` is CSS: the message has to say which forms are read."""
    with pytest.raises(ValueError, match=r"oklch\(\)"):
        sc.resolve_color("lab(50% 40 59.5)")


# --------------------------------------------------- files from a spreadsheet


def test_a_file_saved_with_a_byte_order_mark_is_read(tmp_path: Path, capsys) -> None:
    """Excel's "CSV UTF-8" and Notepad write one: the first column was not found."""
    import accessibility_levels
    import audit_contrast

    table = tmp_path / "palette.csv"
    table.write_text("Base,Hexcode\r\nRouge,#FF0000\r\n", encoding="utf-8-sig", newline="")
    assert accessibility_levels.main(["--csv", str(table)]) == 0
    assert "#FF0000" in capsys.readouterr().out
    roles = tmp_path / "palette.json"
    roles.write_text('{"label-a": "#000", "surface-b": "#fff"}', encoding="utf-8-sig")
    assert audit_contrast.main(["--palette", str(roles)]) == 0


@pytest.mark.parametrize("level", ["universal", "high-contrast"])
def test_a_bad_colour_in_a_table_is_blamed_on_the_table(tmp_path: Path, capsys, level: str) -> None:
    """It printed the rows before the bad one and exited 1, or blamed ``--bg``."""
    import accessibility_levels

    table = tmp_path / "palette.csv"
    table.write_text("Base,Hexcode\nRouge,#FF0000\nBleu,#ZZ00FF\n", encoding="utf-8")
    assert accessibility_levels.main(["--csv", str(table), "--level", level]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "palette.csv" in err and "Bleu" in err and "--bg" not in err


def test_a_css_name_in_a_table_is_not_dropped(tmp_path: Path, capsys) -> None:
    import accessibility_levels

    table = tmp_path / "palette.csv"
    table.write_text("Base,Hexcode\nCuir,sienna\nMer,Blue\n", encoding="utf-8")
    assert accessibility_levels.main(["--csv", str(table)]) == 0
    out = capsys.readouterr().out
    assert "#A0522D" in out and "#0088FF" in out  # CSS sienna, the house blue


# ------------------------------------------------------- the MCP server's port


def test_a_port_that_is_no_number_is_a_usage_error(monkeypatch, capsys) -> None:
    """``int()`` on the environment variable raised before ``--help`` could answer."""
    pytest.importorskip("fastapi_mcp")
    from sprezzature_colors.mcp import main

    monkeypatch.setenv("SPREZZATURE_COLORS_PORT", "abc")
    with pytest.raises(SystemExit) as stop:
        main([])
    assert stop.value.code == 2
    assert "'abc' is not a valid integer" in capsys.readouterr().err


def test_the_documents_name_every_mcp_tool() -> None:
    """Three documents list the tools; ``check_series_colors`` was missing from them."""
    from sprezzature_colors.api import app

    tools = {
        op["operationId"] for path in app.openapi()["paths"].values() for op in path.values()
    }
    root = Path(__file__).resolve().parent.parent
    for name in ("README.md", "LISEZMOI.md", "sprezzature_colors/skill/SKILL.md"):
        text = (root / name).read_text(encoding="utf-8")
        listing = next(p for p in text.split("\n") if "`health`, `get_palette`" in p)
        assert sorted(t for t in tools if f"`{t}`" not in listing) == [], name
