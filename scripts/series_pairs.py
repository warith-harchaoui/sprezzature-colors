#!/usr/bin/env python3
"""
series_pairs
============

Can a colour-blind reader tell the series of a chart apart?

``audit_contrast`` compares a text with its ground. This tool compares the
data colours with each other, two by two: as most readers see them, then as
a reader with protanopia, deuteranopia or tritanopia does (the simulation of
``simulate_cvd``). Each pair gets one verdict:

* ``merged``: told apart in normal vision, lost to one deficiency at least.
  The pair fails.
* ``close``: under the threshold in some vision without that collapse, for
  instance two blues that look alike to everybody. Reported, never failed.
* ``apart``: over the threshold in all four visions.

The rule for ``merged`` is the one Gregor AISCH published in the Chroma.js
Color Palette Helper (https://github.com/gka/palettes, ``src/colorBlind.js``):
a CIEDE2000 difference of 9 or more in normal vision, under 9 once simulated,
and divided by more than 5 on the way. He also wrote the colour-blind check of
Datawrapper, which warns on the same kind of pair and publishes no number.

Changing a colour is one repair. When the colours have to stay, a label on
each series, a dash pattern or a marker shape says what the hue no longer
does (WCAG 1.4.1, Use of Color).

Usage
-----
::

    python series_pairs.py '#FF383C' '#34C759' Blue
    python series_pairs.py Sales=#D9534F Costs=#8A8A00 --json
    python series_pairs.py --theme academic

Exit code: 0 when no pair merges, 1 when one does, 2 when there is nothing to
compare or a colour cannot be read.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path

import click

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _click import sprezzature_command  # noqa: E402
from _colors import (  # noqa: E402
    CVD_MATRICES,
    THEMES,
    flatten_alpha,
    parse_hex,
    resolve_color,
    rgb_to_hex,
    simulate_pixel,
    theme_palette,
)
from _difference import color_difference  # noqa: E402

#: AISCH's two numbers: the smallest difference a reader perceives between two
#: marks of a chart, and how much of the original difference has to be lost
#: for the deficiency to be the cause.
PERCEIVABLE: float = 9.0
COLLAPSE: float = 5.0

MERGED, CLOSE, APART = "merged", "close", "apart"


@dataclass(frozen=True)
class SeriesPair:
    """Two series and how far apart their colours look, in four visions."""

    first: str
    second: str
    colors: tuple[str, str]
    normal: float
    simulated: dict[str, float]

    @property
    def worst_for(self) -> str:
        """The deficiency under which the two colours are closest."""
        return min(self.simulated, key=lambda kind: self.simulated[kind])

    @property
    def worst(self) -> float:
        return self.simulated[self.worst_for]

    @property
    def verdict(self) -> str:
        merged = any(
            self.normal >= PERCEIVABLE > d and self.normal > COLLAPSE * d
            for d in self.simulated.values()
        )
        if merged:
            return MERGED
        return CLOSE if min(self.normal, self.worst) < PERCEIVABLE else APART

    def as_dict(self) -> dict[str, object]:
        rounded = {kind: round(d, 1) for kind, d in self.simulated.items()}
        return {
            **asdict(self),
            "colors": list(self.colors),
            "normal": round(self.normal, 1),
            "simulated": rounded,
            "worst_for": self.worst_for,
            "verdict": self.verdict,
        }


@dataclass(frozen=True)
class PairReport:
    """Every pair of a set of series, the closest first."""

    pairs: tuple[SeriesPair, ...]

    @property
    def merged(self) -> int:
        return sum(p.verdict == MERGED for p in self.pairs)

    def as_dict(self) -> dict[str, object]:
        return {
            "threshold": PERCEIVABLE,
            "pairs": [p.as_dict() for p in self.pairs],
            "merged": self.merged,
        }


def _opaque(value: str) -> str:
    """A palette name or a CSS colour as ``#RRGGBB``; a translucent one over white."""
    return rgb_to_hex(flatten_alpha(resolve_color(value)))


def _seen(color: str, kind: str) -> str:
    return rgb_to_hex(simulate_pixel(parse_hex(color), CVD_MATRICES[kind]))


def read_pairs(series: Mapping[str, str]) -> PairReport:
    """Compare every pair of ``{series name: colour}``.

    Raises ``ValueError`` with fewer than two series, or on a colour that is
    neither CSS nor a palette name.
    """
    if len(series) < 2:
        raise ValueError("give at least two colours to compare")
    colors = {name: _opaque(value) for name, value in series.items()}
    pairs = [
        SeriesPair(
            first=a,
            second=b,
            colors=(colors[a], colors[b]),
            normal=color_difference(colors[a], colors[b]),
            simulated={
                kind: color_difference(_seen(colors[a], kind), _seen(colors[b], kind))
                for kind in CVD_MATRICES
            },
        )
        for a, b in combinations(colors, 2)
    ]
    return PairReport(tuple(sorted(pairs, key=lambda p: p.worst)))


def theme_series(theme: str) -> dict[str, str]:
    """The eight hues of a palette of the site, as series."""
    return theme_palette(theme)


def _parse_series(items: Sequence[str]) -> dict[str, str]:
    """``Sales=#D9534F`` names the series; a bare colour is its own name."""
    named = [item.split("=", 1) if "=" in item else [item, item] for item in items]
    series = {name.strip(): color.strip() for name, color in named}
    if len(series) < len(items):
        raise ValueError("two series carry the same name")
    return series


def render_text(report: PairReport, show_apart: bool) -> str:
    """One line per pair to look at, then what to do about a merged one."""
    listed = []
    for p in report.pairs:
        if p.verdict == APART and not show_apart:
            continue
        mark = {MERGED: "✗", CLOSE: "!", APART: "✓"}[p.verdict]
        listed.append(
            f"  {mark} {p.verdict:<6}  {p.first} / {p.second}: {p.normal:.1f} in normal vision, "
            f"{p.worst:.1f} with {p.worst_for}"
        )
    apart = sum(p.verdict == APART for p in report.pairs)
    lines = [f"CIEDE2000, threshold {PERCEIVABLE:g}", "", *listed, *([""] if listed else [])]
    lines += [f"{apart} of {len(report.pairs)} pairs apart, {report.merged} merged."]
    if report.merged:
        lines.append(
            "Change one colour of each merged pair, its lightness first. If the colours "
            "have to stay, label the series or give them dashes or shapes."
        )
    return "\n".join(lines)


@sprezzature_command(
    name="sprezzature-colors-series",
    help="Check that a colour-blind reader tells the series of a chart apart. "
    "Every pair of colours is compared in normal vision and under the three "
    "deficiencies. SERIES are CSS colours or palette names, or NAME=COLOUR.",
    epilog="\b\nExamples:\n"
    "  sprezzature-colors-series '#FF383C' '#34C759' Blue\n"
    "  sprezzature-colors-series Sales=#D9534F Costs=#8A8A00\n"
    "  sprezzature-colors-series --theme academic --json\n",
)
@click.argument("series", nargs=-1)
@click.option(
    "--theme",
    type=click.Choice(THEMES),
    default=None,
    help="Compare the eight hues of a palette of deraison.ai/colors instead.",
)
@click.option("--all", "show_apart", is_flag=True, help="List the pairs that stay apart too.")
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Print one JSON envelope {ok, data, error} instead of the text report.",
)
def _command(series: tuple[str, ...], theme: str | None, show_apart: bool, as_json: bool) -> int:
    """Run the check; the exit code is :func:`main`'s."""
    if theme and series:
        raise ValueError("give colours or --theme, one of the two")
    report = read_pairs(theme_series(theme) if theme else _parse_series(series))
    if as_json:
        from os_helper.envelope import emit

        emit(report.as_dict())
    else:
        print(render_text(report, show_apart))
    return 1 if report.merged else 0


def main(argv: list[str] | None = None) -> int:
    """Exit 0 when no pair merges, 1 when one does, 2 when nothing can be compared."""
    from sprezzature_colors._contract import run

    return run(_command, argv, exit_code_on_failure=2)


if __name__ == "__main__":
    sys.exit(main())
