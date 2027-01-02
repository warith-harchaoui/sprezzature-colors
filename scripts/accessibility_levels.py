"""
accessibility_levels — turn the canonical palette into one accessibility LEVEL.

The house position (see ``references/accessibility-levels.md``) is that the
DEFAULT should be the reasonable, accessibility-conscious standard, and that
stronger or deficiency-specific variants live on top as options rather than as
the price of entry. This module implements that as a single pure function,
:func:`apply_level`, that maps the canonical palette to a chosen level while
keeping the same colour names (so a figure that asks for ``"Blue"`` keeps asking
for ``"Blue"`` and simply receives the level-appropriate hex).

Levels
------
``universal`` (default)
    The curated Colour-Universal-Design-style palette, unchanged. Categories are
    already meant to be separated by lightness and never by hue alone (the
    figures add shape / label / position on top). This is the standard everyone
    gets without opting in.
``high-contrast``
    Each hue is darkened on the OKLCH L axis until it clears the Web Content
    Accessibility Guidelines (WCAG) AAA ratio of 7:1 against the background,
    for low vision and hostile lighting.
``monochrome``
    Every colour becomes a grey, ranked by its own relative luminance and spread
    evenly across a band, so two equally bright hues do not land on one grey.
    Categories then ride entirely on lightness (plus the figure's shape / label
    redundancy), which is the print and total-colour-blindness case.
``deuteranopia`` / ``protanopia`` / ``tritanopia``
    A palette re-spaced so that, *as that viewer sees it*, every category is
    separated by lightness. Colours are ranked by their luminance under the
    Machado et al. (2009) simulation of the deficiency, then their OKLCH L is
    spread across a legible band (hue and chroma kept). Lightness is the one
    channel that survives every colour vision deficiency, so this spreads the
    categories for that specific viewer. It is a spread and not a guarantee: the
    3:1 floor and the gamut clipping can bring two categories back together
    (Yellow and White under tritanopia, on the house palette), so a figure's
    shape and label still carry the rest. There is no single colour-only palette
    that is optimal for all deficiencies at once, which is exactly why these are
    offered as *choices*, not as the default.

The maths (OKLCH round-trip, WCAG contrast, the Machado CVD matrices) is reused
from :mod:`_colors`, so this module adds no new colour science, only the
level policy. Pillow is not needed: colours are simulated one at a time via
:func:`_colors.simulate_pixel`.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import click

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _click import sprezzature_command  # noqa: E402
from _colors import (  # noqa: E402
    _REFERENCES_DIR,  # source-tree vs. installed-package path, resolved once
    CVD_MATRICES,
    THEMES,
    contrast_ratio_hex,
    linear_to_oklab,
    oklab_to_linear,
    oklab_to_oklch,
    oklch_to_oklab,
    parse_hex,
    parse_hex_linear,
    resolve_color,
    simulate_pixel,
    srgb_to_linear,
    to_hex,
)

#: Every supported level. ``universal`` is the default the figures ship in.
LEVELS: tuple[str, ...] = (
    "universal",
    "high-contrast",
    "monochrome",
    "deuteranopia",
    "protanopia",
    "tritanopia",
)

#: The deficiency levels that are keys of :data:`_colors.CVD_MATRICES`.
_CVD_LEVELS = ("deuteranopia", "protanopia", "tritanopia")

#: Minimum WCAG contrast for a graphical mark against the background (AA, 3:1).
_MIN_MARK_CONTRAST = 3.0
#: AAA text contrast target for the ``high-contrast`` level.
_AAA_CONTRAST = 7.0


def _oklch(hexv: str) -> tuple[float, float, float]:
    """Return the OKLCH ``(L, C, H)`` of a hex colour."""
    return oklab_to_oklch(linear_to_oklab(parse_hex_linear(hexv)))


def _with_lightness(hexv: str, lightness: float) -> str:
    """Return ``hexv`` with its OKLCH L replaced by ``lightness`` (chroma/hue kept)."""
    _, c, h = _oklch(hexv)
    lightness = max(0.0, min(1.0, lightness))
    return to_hex(oklab_to_linear(oklch_to_oklab((lightness, c, h))))


def _relative_luminance_hex(hexv: str) -> float:
    """WCAG relative luminance of a hex colour (linear-light Rec. 709 weights)."""
    r, g, b = parse_hex(hexv)
    return 0.2126 * srgb_to_linear(r) + 0.7152 * srgb_to_linear(g) + 0.0722 * srgb_to_linear(b)


def _is_dark(bg: str) -> bool:
    """True when ``bg`` contrasts more with white than with black: marks go lighter on it."""
    return contrast_ratio_hex("#FFFFFF", bg) > contrast_ratio_hex("#000000", bg)


def _darken_to_contrast(hexv: str, target: float, bg: str) -> str:
    """Move OKLCH L away from ``bg`` until contrast reaches ``target`` (or L runs out).

    Down on a light background, up on a dark one. This only ever went down,
    so on a dark background every step made the contrast worse: the
    ``high-contrast`` level on black turned Red, Blue, Purple and Pink into
    near-blacks at 1:1, and Red and Pink into the same colour.
    """
    L, c, h = _oklch(hexv)
    step = 0.02 if _is_dark(bg) else -0.02
    out = hexv
    # 2% steps along the L axis; hue and chroma are preserved so the colour
    # keeps its identity, it only moves away from the background. Stop once
    # the ratio is met or we run out of lightness to give.
    while contrast_ratio_hex(out, bg) < target and (L < 0.98 if step > 0 else L > 0.02):
        L = max(0.0, min(1.0, L + step))
        out = to_hex(oklab_to_linear(oklch_to_oklab((L, c, h))))
    return out


def _cvd_luminance(hexv: str, kind: str) -> float:
    """Relative luminance of ``hexv`` *as a viewer with ``kind`` sees it*."""
    r, g, b = simulate_pixel(parse_hex(hexv), CVD_MATRICES[kind])
    return 0.2126 * srgb_to_linear(r) + 0.7152 * srgb_to_linear(g) + 0.0722 * srgb_to_linear(b)


def _gray_at(lightness: float) -> str:
    """Return the neutral grey at OKLCH lightness ``lightness`` (chroma 0)."""
    lightness = max(0.0, min(1.0, lightness))
    return to_hex(oklab_to_linear(oklch_to_oklab((lightness, 0.0, 0.0))))


def _rank_spread(
    palette: dict[str, str],
    luminance: Callable[[str], float],
    *,
    gray: bool,
    bg: str,
) -> dict[str, str]:
    """Rank colours by ``luminance`` then spread their lightness across a band.

    Every category ends up separable by lightness, the one channel that survives
    all colour vision deficiencies. ``gray=True`` drops the hue (monochrome);
    otherwise hue and chroma are kept and only OKLCH L moves. Each mark is
    floored at the WCAG graphical-object contrast against ``bg``.
    """
    items: list[tuple[str, str]] = list(palette.items())
    n = len(items)
    if n == 0:
        return {}
    order = sorted(range(n), key=lambda i: luminance(items[i][1]))
    # Grey can use a wider band (no hue to keep legible); coloured marks stay in
    # a mid band so even the faintest keeps contrast. On a dark background the
    # band moves up: the light-background band put the lowest ranks under the
    # floor, and the floor then pushed them onto one colour.
    dark = _is_dark(bg)
    if gray:
        lo, hi = (0.40, 0.96) if dark else (0.22, 0.85)
    else:
        lo, hi = (0.58, 0.90) if dark else (0.34, 0.72)
    # Bring the band end nearest the background inside the floor first. The
    # floor is applied per mark, so every rank past it was moved onto the same
    # 3:1 colour: on the house palette Yellow and Turquoise came out as one
    # #909090, the collision this level exists to prevent.
    if dark:
        while lo < hi and contrast_ratio_hex(_gray_at(lo), bg) < _MIN_MARK_CONTRAST:
            lo += 0.005
    elif gray:
        while hi > lo and contrast_ratio_hex(_gray_at(hi), bg) < _MIN_MARK_CONTRAST:
            hi -= 0.005
    out: dict[str, str] = dict(palette)
    for rank, idx in enumerate(order):
        name, hexv = items[idx]
        target = (lo + hi) / 2.0 if n == 1 else lo + (hi - lo) * (rank / (n - 1))
        recol = _gray_at(target) if gray else _with_lightness(hexv, target)
        if contrast_ratio_hex(recol, bg) < _MIN_MARK_CONTRAST:
            recol = _darken_to_contrast(recol, _MIN_MARK_CONTRAST, bg)
        out[name] = recol
    return out


def apply_level(
    palette: dict[str, str],
    level: str,
    *,
    bg: str = "#FFFFFF",
) -> dict[str, str]:
    """Return ``palette`` remapped to an accessibility ``level`` (same keys).

    Parameters
    ----------
    palette : dict of str to str
        The canonical ``{name: "#RRGGBB"}`` mapping (e.g. from
        ``_style.load_palette``).
    level : str
        One of :data:`LEVELS`. ``"universal"`` returns the palette unchanged.
    bg : str, optional
        Background the marks sit on, for the contrast-driven levels. Defaults to
        white, the house figure background.

    Returns
    -------
    dict of str to str
        A new mapping with the same keys and level-appropriate hex values.

    Raises
    ------
    ValueError
        If ``level`` is not one of :data:`LEVELS`.

    Examples
    --------
    >>> pal = {"Blue": "#0088FF", "Green": "#34C759"}
    >>> apply_level(pal, "universal") == pal
    True
    >>> set(apply_level(pal, "monochrome")) == set(pal)
    True
    """
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, got {level!r}")

    if level == "universal":
        return dict(palette)

    if level == "high-contrast":
        # Deepen every hue until it clears AAA against the background.
        return {
            name: _darken_to_contrast(hexv, _AAA_CONTRAST, bg) for name, hexv in palette.items()
        }

    if level == "monochrome":
        # Distinct greys by luminance rank, not faithful luminance: equally
        # bright hues (orange vs green) would otherwise map to the same grey and
        # collide. Ranked by the colours' own luminance so the order is stable.
        return _rank_spread(palette, _relative_luminance_hex, gray=True, bg=bg)

    # deuteranopia / protanopia / tritanopia: rank by how bright each colour
    # looks *to that viewer*, then spread the lightness so no two categories
    # collapse for them. Lightness is the channel that survives every deficiency.
    return _rank_spread(palette, lambda h: _cvd_luminance(h, level), gray=False, bg=bg)


@sprezzature_command(
    name="sprezzature-colors-levels",
    help="Preview the canonical palette remapped to an accessibility level.",
)
@click.option(
    "--level",
    type=click.Choice(LEVELS),
    default="universal",
    show_default=True,
    help="Accessibility level to remap the palette to.",
)
@click.option(
    "--theme",
    type=click.Choice(THEMES),
    default="corporate",
    show_default=True,
    help="Which palette of deraison.ai/colors to remap: corporate, academic or print.",
)
@click.option(
    "--csv",
    "csv_path",
    type=click.Path(path_type=Path),
    default=None,
    help="palette CSV to read instead of --theme (a Base or Name column and a "
    "Hexcode column)",
)
@click.option(
    "--bg",
    default="#FFFFFF",
    show_default=True,
    help="Background the marks sit on, a palette name or any CSS colour. A dark one (the dark "
    "theme's surface) moves the marks lighter instead of darker.",
)
def _command(level: str, theme: str, csv_path: Path | None, bg: str) -> int:
    """Print the remapped palette; the exit code is :func:`main`'s."""
    return _preview(level, csv_path or _REFERENCES_DIR / f"palette-{theme}.csv", bg=bg)


def main(argv: list[str] | None = None) -> int:
    """Preview a level: print ``name  #hex  contrast-vs-<bg>`` for each colour."""
    from sprezzature_colors._contract import run

    return run(_command, argv)


def _preview(level: str, csv_path: Path, bg: str = "#FFFFFF") -> int:
    """Print ``name  #hex  contrast-vs-<bg>`` for ``level`` read from ``csv_path``."""
    import csv

    # A file that is not there ended on a traceback, and a file with neither
    # column printed nothing and exited 0, like a palette that had been read.
    # The same exit 2 as an audit with nothing to check.
    base: dict[str, str] = {}
    try:
        # ``utf-8-sig``: Excel's "CSV UTF-8" opens with a byte-order mark, which
        # became part of the first column's name.
        with csv_path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                # Base in palette.csv, Name in the site's palette-<theme>.csv.
                name = (row.get("Base") or row.get("Name") or "").strip()
                hexv = (row.get("Hexcode") or "").strip()
                if name and hexv:
                    try:
                        base[name] = resolve_color(hexv)
                    except ValueError as exc:
                        raise ValueError(f"{name}: {exc}") from exc
        if not base:
            raise ValueError("no row has both a Base (or Name) and a Hexcode")
    except (OSError, ValueError, csv.Error) as exc:
        sys.stderr.write(f"sprezzature-colors-levels: cannot read {csv_path}: {exc}.\n")
        return 2
    try:
        bg_hex = resolve_color(bg)
        leveled = apply_level(base, level, bg=bg_hex)
    except ValueError as exc:
        sys.stderr.write(f"sprezzature-colors-levels: --bg {bg!r}: {exc}\n")
        return 2

    label = "white" if bg_hex == "#FFFFFF" else bg_hex
    for name, hexv in leveled.items():
        print(f"{name:12} {hexv}  contrast-vs-{label} {contrast_ratio_hex(hexv, bg_hex):.1f}:1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
