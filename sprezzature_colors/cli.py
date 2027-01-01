#!/usr/bin/env python3
"""
``sprezzature-colors`` — the command line over this package's tools.

One front door. Until 2026-10-25 there were two, an argparse one and a click
one, kept in step by sharing a table and a sentence; the click module imported
``TOOLS`` from the argparse module, so neither could be removed without the
other and every new sub-command had to be written twice. The catalogue now
lives in :mod:`sprezzature_colors._tools`, and this is the only parser.

``make-colors`` and ``sprezzature-colors`` both land here. The first name is
kept because it is what the skill, the README and years of notes tell people to
type; they are two spellings of one command, not two commands.

Each tool below is also its own console script — ``sprezzature-colors-contrast``
and friends — which is what a script or a pre-commit hook should call. This
front door is for a person who does not remember the exact name.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import importlib
import importlib.util
import re
import sys
from typing import Any

import click
from os_helper import envelope
from sprezzature_colors_scripts._click import FormatChoice

from sprezzature_colors._skill import skill_command
from sprezzature_colors._tools import QUESTIONS, TOOLS, missing_extra_message

#: Shown under the command list. Completion is click's, and worth saying out
#: loud: a front door over several tools is exactly where tab completion pays off, and
#: nobody discovers it by guessing.
_EPILOG = """\
Shell completion:

  \b
  eval "$(_SPREZZATURE_COLORS_COMPLETE=bash_source sprezzature-colors)"   # bash
  eval "$(_SPREZZATURE_COLORS_COMPLETE=zsh_source sprezzature-colors)"    # zsh

Run `sprezzature-colors tools` to see which tools are ready to run on this
machine.

⭐️ on GitHub: https://github.com/warith-harchaoui/sprezzature-colors
"""


#: The single-colour questions below. A colour that cannot be read exits 2,
#: as on every tool here (the contract's default is 1).
_QUESTIONS = ("check", "simulate", "adjust", "palette", "psychology", "concepts")


class _Group(envelope.Group):
    """The front door: one JSON envelope, one error line (see os_helper.envelope)."""

    exit_codes_on_failure = {name: 2 for name in _QUESTIONS}


@click.group(
    cls=_Group,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=_EPILOG,
    help=(
        "Everything this package does with a palette. Each tool below is also "
        "its own command (sprezzature-colors-contrast and so on), which is "
        "what a script should call."
    ),
)
@click.version_option(None, "-V", "--version", package_name="sprezzature-colors")
def main() -> None:
    """Front door over the tools this package ships."""


@main.command(name="tools")
def list_tools() -> None:
    """
    List the tools, and say which ones can run here.

    The second half is the point. Every tool's dependencies are in the base
    install, so a tool that is not ready points at a broken install, and a
    reader should not have to discover that from a traceback.
    """
    width = max(len(name) for name in TOOLS)
    for name, (module_name, _extra, summary) in TOOLS.items():
        # No tool has an extra any more, so there is no "needs [extra]" case
        # to report: a tool is ready when its module is there.
        ready = importlib.util.find_spec(f"sprezzature_colors_scripts.{module_name}") is not None
        mark = "ready" if ready else "unavailable"
        click.echo(f"  {name:<{width}}  {mark:<14}  {first_sentence(summary)}")
    for name, summary in QUESTIONS.items():
        click.echo(f"  {name:<{width}}  {'ready':<14}  {summary}")


def first_sentence(text: str) -> str:
    """
    The first sentence of ``text``, ending with its period.

    A sentence ends at a period followed by whitespace or the end of the
    text, so a ratio such as ``4.5:1`` is not cut at its decimal point,
    which ``str.split('.')`` did.
    """
    match = re.search(r"\.(\s|$)", text)
    return text[: match.start() + 1] if match else text


def _attach(name: str, module_name: str, extra: str, summary: str) -> None:
    """
    Register one tool as a sub-command.

    Built in a loop rather than written out once per tool: the catalogue lives in
    one table, so a tool added there appears on the command line without
    anybody remembering to add it in a second place.
    """

    @main.command(
        name,
        help=summary,
        context_settings={
            "ignore_unknown_options": True,
            "allow_extra_args": True,
            # --help belongs to the tool: with a help option of its own this
            # stub answered it, with one line and a REST argument.
            "help_option_names": [],
        },
    )
    @click.argument("rest", nargs=-1, type=click.UNPROCESSED)
    def _run(
        rest: tuple[str, ...],
        _module: str = module_name,
        _name: str = name,
        _extra: str = extra,
    ) -> None:
        try:
            module = importlib.import_module(f"sprezzature_colors_scripts.{_module}")
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise SystemExit(missing_extra_message(_name, _extra, exc).rstrip()) from exc

        # The tools read sys.argv themselves -- they were commands before they
        # were sub-commands, and they still are. Handing them a rewritten argv
        # is what lets both be true.
        saved = sys.argv
        try:
            sys.argv = [f"sprezzature-colors {_name}", *rest]
            raise SystemExit(int(module.main(list(rest)) or 0))
        finally:
            sys.argv = saved


for _tool, (_module_name, _extra, _summary) in TOOLS.items():
    _attach(_tool, _module_name, _extra, _summary)


# ── The single-colour questions ───────────────────────────────────────────
#
# The same answers as the HTTP routes and MCP tools of the same purpose, through
# the same library calls and with the same defaults. A colour is a palette name
# or any CSS colour (sprezzature_colors.resolve_color). Exit 2 is a colour that
# could not be read, as on every tool here: its ValueError reaches the group,
# which prints one Error: line (a failed envelope under --json).
#
# JSON is --json since lot 7 (2026-12-28); --format names it when asked.


def _format(func: Any) -> Any:
    """``--format text`` and ``--json``, the output switches of every question."""
    func = click.option(
        "--json", "as_json", is_flag=True,
        help="Print one JSON envelope {ok, data, error} instead of text.",
    )(func)
    return click.option(
        "--format", "fmt", type=FormatChoice(["text"]), default="text",
        show_default=True, help="Output format. JSON is --json.",
    )(func)


def _resolved(value: str) -> str:
    """Resolve a colour; a colour that cannot be read raises ``ValueError``."""
    from sprezzature_colors import resolve_color

    return resolve_color(value)


def _emit_json(payload: object) -> None:
    """Print ``payload`` inside the envelope."""
    envelope.emit(payload)


@main.command("check", help=QUESTIONS["check"] + " Exit 0 when it passes, 1 when it fails.")
@click.argument("foreground")
@click.argument("background")
@click.option("--level", type=click.Choice(["AA", "AAA"]), default="AA", show_default=True,
              help="WCAG conformance level.")
@click.option("--size", type=click.Choice(["normal", "large"]), default="normal",
              show_default=True, help="Text size band; large is 18 pt, or 14 pt bold.")
@_format
def check(foreground: str, background: str, level: str, size: str, fmt: str, as_json: bool) -> None:
    """Check one pair."""
    from sprezzature_colors import WCAG_THRESHOLDS, contrast_ratio_hex, meets_wcag

    fg, bg = _resolved(foreground), _resolved(background)
    ratio = contrast_ratio_hex(fg, bg)
    passes = meets_wcag(fg, bg, level=level, size=size)
    required = WCAG_THRESHOLDS[(level, size)]
    if as_json:
        _emit_json({"foreground": fg, "background": bg, "ratio": round(ratio, 2),
                    "level": level, "size": size, "required": required, "passes": passes})
    else:
        verdict = "passes" if passes else "fails"
        click.echo(f"{fg} on {bg}: {ratio:.2f}:1, {verdict} {level} {size} ({required}:1)")
    raise SystemExit(0 if passes else 1)


@main.command("simulate", help=QUESTIONS["simulate"])
@click.argument("colors", nargs=-1, required=True)
@click.option("--kinds", default="protanopia,deuteranopia,tritanopia", show_default=True,
              help="Comma-separated deficiencies, or prot, deut, trit.")
@_format
def simulate(colors: tuple[str, ...], kinds: str, fmt: str, as_json: bool) -> None:
    """Simulate colours."""
    from sprezzature_colors_scripts.simulate_cvd import parse_types

    from sprezzature_colors import CVD_MATRICES, parse_hex, rgb_to_hex, simulate_pixel

    try:
        chosen = parse_types(kinds)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--kinds") from exc
    rows: list[tuple[str, dict[str, str]]] = []
    for raw in colors:
        hexv = _resolved(raw)
        rgb = parse_hex(hexv)
        rows.append((hexv, {k: rgb_to_hex(simulate_pixel(rgb, CVD_MATRICES[k])) for k in chosen}))
    if as_json:
        _emit_json({"results": [{"input": h, "simulated": s} for h, s in rows]})
        return
    for hexv, simulated in rows:
        sims = "  ".join(f"{k} {v}" for k, v in simulated.items())
        click.echo(f"{hexv}  {sims}")


@main.command("adjust", help=QUESTIONS["adjust"])
@click.argument("colors", nargs=-1, required=True)
@click.option("--amount", type=click.FloatRange(-1.0, 1.0), default=0.1, show_default=True,
              help="OKLCH lightness step; positive lightens, negative darkens.")
@_format
def adjust(colors: tuple[str, ...], amount: float, fmt: str, as_json: bool) -> None:
    """Lighten or darken colours."""
    from sprezzature_colors import darken, lighten

    move = lighten if amount >= 0 else darken
    results = [{"input": (c := _resolved(raw)), "adjusted": move(c, abs(amount))}
               for raw in colors]
    if as_json:
        _emit_json({"results": results})
        return
    for r in results:
        click.echo(f"{r['input']} -> {r['adjusted']}")


@main.command("palette", help=QUESTIONS["palette"])
@click.option("--theme", type=click.Choice(["corporate", "academic", "print"]),
              default="corporate", show_default=True, help="Which palette.")
@_format
def palette(theme: str, fmt: str, as_json: bool) -> None:
    """Print a palette."""
    from sprezzature_colors.api import palette as palette_route

    body = palette_route(theme)  # type: ignore[arg-type]
    if as_json:
        _emit_json(body)
        return
    for row in body["colors"]:
        click.echo(f"{row['Base']:<10} {row['Hexcode']}  light {row['LightHex'] or '-':<8} "
                   f"{row['Emotion']}")


@main.command("psychology", help=QUESTIONS["psychology"] + " Exit 1 when it has no entry.")
@click.argument("color")
@_format
def psychology(color: str, fmt: str, as_json: bool) -> None:
    """Look up a colour's associations."""
    from sprezzature_colors import psychology_for

    found = psychology_for(_resolved(color))
    if found is None:
        # A lookup that answers "no": the command did its job, so ok stays true
        # under --json, with no associations, and the exit code says 1.
        if as_json:
            _emit_json({"color": color, "associations": None})
        else:
            click.echo(f"sprezzature-colors: no psychology entry for {color!r}.", err=True)
        raise SystemExit(1)
    if as_json:
        _emit_json({"color": color, "associations": found})
        return
    click.echo(f"positive: {', '.join(found['positive'])}")
    click.echo(f"negative: {', '.join(found['negative'])}")


@main.command("concepts", help=QUESTIONS["concepts"])
@click.argument("keyword")
@_format
def concepts(keyword: str, fmt: str, as_json: bool) -> None:
    """Search the concept keywords."""
    from sprezzature_colors import concept_search

    found = concept_search(keyword)
    if as_json:
        _emit_json({"keyword": keyword, "colors": found})
        return
    click.echo("\n".join(found) if found else f"no palette colour carries {keyword!r}")


# The skill this package ships, one sub-command away: `sprezzature-colors skill --install`.
main.add_command(skill_command)


if __name__ == "__main__":
    main()
