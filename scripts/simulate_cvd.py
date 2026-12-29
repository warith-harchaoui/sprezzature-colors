#!/usr/bin/env python3
"""
simulate_cvd
============

Render an image as a color-blind viewer sees it.

The retina normally has three types of cone cell, each tuned to a
different band of light: L cones peak in the red range, M cones in the
green range, S cones in the blue range, and the brain compares their
three signals to build the color you perceive. Color vision deficiency
(CVD) is what happens when one type is missing or underperforms, so
that comparison loses one of its three inputs. Three CVD types are
supported here:

* ``protanopia``     — no functional L cones; reds desaturate toward gray.
* ``deuteranopia``   — no functional M cones; the largest CVD population.
* ``tritanopia``     — no functional S cones (rare).

The implementation uses the Machado et al. (2009) precomputed simulation
matrices, applied in linear sRGB. The matrices and the per-pixel transform
live in ``_colors.py`` next to this script; both ``audit_contrast`` and
``simulate_cvd`` import from it.

Output
------
By default, three sibling files are written next to the source image::

    <stem>-protanopia.png
    <stem>-deuteranopia.png
    <stem>-tritanopia.png

With ``--grid``, a single mosaic is written instead, two panels per row:
the original in the top-left, then each CVD variant (and the grayscale
panel with ``--grayscale``), each one labelled. Three variants make a 2×2
mosaic; adding ``--grayscale`` makes it three rows.

Usage
-----
::

    # Three sibling files
    python simulate_cvd.py public/hero.png

    # Side-by-side mosaic for design review
    python simulate_cvd.py public/hero.png --grid --out public/hero-cvd.png

    # Pick a subset of CVD types
    python simulate_cvd.py public/hero.png --types prot,deut

Notes
-----
* Python 3.10+, ``Pillow``.
* Numeric work uses Python floats, not NumPy: slower per pixel, but still
  milliseconds for typical screenshots, and one less dependency to install.
* Matrices: Machado, Oliveira, Fernandes (2009),
  "A Physiologically-based Model for Simulation of Color Vision Deficiency",
  IEEE Transactions on Visualization and Computer Graphics.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import cast

import click

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _click import sprezzature_command  # noqa: E402
from _colors import (  # noqa: E402
    CVD_LABELS,
    CVD_MATRICES,
    CVD_SHORTHAND,
    simulate_pixel,
)
from _colors import (
    linear_to_srgb as linear_to_srgb,  # re-exported for tests/consumers
)
from _colors import (
    srgb_to_linear as srgb_to_linear,  # re-exported for tests/consumers
)

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - dependency guard
    # Pillow is a base dependency, so reaching this means a broken install or
    # a bare clone: simulating colour-vision deficiency is the one thing here
    # that needs to open and redraw an image. That is a one-line fix, not a
    # stack trace.
    print(
        "sprezzature-colors CVD simulation requires Pillow. pip install 'sprezzature-colors'",
        file=sys.stderr,
    )
    sys.exit(1)

# Legacy alias retained for tests / external callers that imported from this
# module before the math moved to ``_colors``.
SHORTHAND = CVD_SHORTHAND


def flatten_to_rgb(im: Image.Image, background: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    """
    Return ``im`` as opaque RGB, its transparent pixels painted over ``background``.

    ``Image.convert("RGB")`` drops the alpha channel and keeps whatever colour
    the transparent pixels happen to store, black in most encoders: a chart
    exported with a transparent background came out of the simulation on
    black, and its dark labels disappeared from every panel. A page shows it
    over its own background; white is the default page.
    """
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (*background, 255))
        return Image.alpha_composite(canvas, rgba).convert("RGB")
    return im.convert("RGB")


def _map_pixels(rgb: Image.Image, fn: Callable[[tuple[int, int, int]], tuple[int, int, int]]) -> Image.Image:
    """Apply ``fn`` to every pixel, once per distinct colour.

    A screenshot or a chart holds a few thousand distinct colours over
    millions of pixels, so the per-colour cache does most of the work, and
    ``getdata`` / ``putdata`` avoid the slow per-pixel access object.
    """
    cache: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    out_pixels: list[tuple[int, int, int]] = []
    append = out_pixels.append
    for px in cast("Iterable[tuple[int, int, int]]", rgb.getdata()):
        v = cache.get(px)
        if v is None:
            v = cache[px] = fn(px)
        append(v)
    out = Image.new("RGB", rgb.size)
    out.putdata(out_pixels)
    return out


def simulate_image(im: Image.Image, kind: str) -> Image.Image:
    """
    Apply a CVD simulation to a whole image.

    Parameters
    ----------
    im : Image.Image
        Source image. Flattened over white, then RGB (see :func:`flatten_to_rgb`).
    kind : str
        One of the keys in :data:`CVD_MATRICES`.
    """
    matrix = CVD_MATRICES[kind]
    return _map_pixels(flatten_to_rgb(im), lambda px: simulate_pixel(px, matrix))


def _gray_pixel(px: tuple[int, int, int]) -> tuple[int, int, int]:
    """The relative-luminance grey of one 8-bit pixel."""
    r, g, b = px
    lum = 0.2126 * srgb_to_linear(r) + 0.7152 * srgb_to_linear(g) + 0.0722 * srgb_to_linear(b)
    v = linear_to_srgb(lum)
    return v, v, v


def grayscale_image(im: Image.Image) -> Image.Image:
    """
    Return a relative-luminance grayscale of ``im``, computed in linear light.

    Answers the other half of the accessibility question the CVD types leave
    open — *does the chart still read with no colour at all?* If a series or a
    diverging +/- sign only exists as a hue, it disappears here. Luminance is the
    Rec. 709 weighting applied to the **linearised** channels and re-encoded to
    sRGB (the same transfer functions the CVD path uses), so it matches how the
    eye weights brightness rather than a naive average of gamma-encoded values.

    Parameters
    ----------
    im : Image.Image
        Source image. Flattened over white, then RGB.
    """
    return _map_pixels(flatten_to_rgb(im), _gray_pixel)


# ── Grid mosaic ─────────────────────────────────────────────────────────────


def make_grid(
    original: Image.Image,
    simulated: dict[str, Image.Image],
    extra: list[tuple[str, Image.Image]] | None = None,
) -> Image.Image:
    """
    Compose a single image showing the original next to each CVD variant.

    The mosaic layout adapts to the number of supplied variants:

    * 1 variant  → 1×2 grid (original, variant).
    * 2 variants → 2×2 grid (original + 2 variants + an empty slot).
    * 3 variants → 2×2 grid (original + 3 variants).
    * 3 variants and a grayscale panel → 3 rows of 2 (one empty slot).

    ``extra`` appends further labelled cells after the CVD variants (used by
    ``--grayscale`` to add a grayscale panel).
    """
    cells = [("Original", original)] + [(CVD_LABELS[k], simulated[k]) for k in simulated]
    if extra:
        cells += extra
    cols: int = 2
    rows: int = (len(cells) + cols - 1) // cols
    cell_w, cell_h = original.size

    grid = Image.new("RGB", (cell_w * cols, cell_h * rows), (255, 255, 255))
    draw = ImageDraw.Draw(grid)

    try:
        font = ImageFont.load_default()
    except OSError:
        font = None  # pragma: no cover

    for idx, (label, im) in enumerate(cells):
        col: int = idx % cols
        row: int = idx // cols
        grid.paste(im.resize((cell_w, cell_h)), (col * cell_w, row * cell_h))
        text_pad: int = 8
        if font is not None:
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rectangle(
                (
                    col * cell_w,
                    row * cell_h,
                    col * cell_w + tw + 2 * text_pad,
                    row * cell_h + th + 2 * text_pad,
                ),
                fill=(255, 255, 255),
            )
            draw.text(
                (col * cell_w + text_pad, row * cell_h + text_pad),
                label,
                fill=(0, 0, 0),
                font=font,
            )

    return grid


# ── CLI entry point ───────────────────────────────────────────────────────


def parse_types(arg: str) -> list[str]:
    """
    Parse a comma-separated list of CVD types or shorthands.

    Returns full CVD kind names in source order. Empty input returns all
    three kinds.

    Raises
    ------
    ValueError
        On a token that is neither a CVD kind nor one of its shorthands.
    """
    out: list[str] = []
    for tok in arg.split(","):
        tok = tok.strip().lower()
        if not tok:
            continue
        full = SHORTHAND.get(tok, tok)
        if full not in CVD_MATRICES:
            raise ValueError(f"Unknown CVD type: {tok}")
        out.append(full)
    return out or list(CVD_MATRICES.keys())


def _types_option(ctx: click.Context, param: click.Parameter, value: str) -> list[str]:
    """Click callback for ``--types``: :func:`parse_types`, as a usage error."""
    try:
        return parse_types(value)
    except ValueError as exc:
        raise click.BadParameter(str(exc), ctx=ctx, param=param) from exc


@sprezzature_command(
    name="sprezzature-colors-cvd",
    help="Render an image as a color-blind viewer sees it. "
    "Applies Machado et al. matrices for protanopia, deuteranopia "
    "and tritanopia. Catches red/green collisions before ship. "
    "Every file written is a PNG and is named .png, whatever the "
    "source's extension: hero.jpg gives hero-protanopia.png.",
    epilog="\b\nExamples:\n"
    "  sprezzature-colors-cvd screenshot.png\n"
    "  sprezzature-colors-cvd screenshot.png --grid --out previews/screenshot-cvd.png\n",
)
@click.argument("source", type=click.Path(path_type=Path))
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=None,
    help="Output path. For per-type mode, a directory; for --grid, a file. "
    "Defaults to siblings of the source.",
)
@click.option(
    "--types",
    "types",
    default="protanopia,deuteranopia,tritanopia",
    callback=_types_option,
    help="Comma-separated CVD types (default: all three).",
)
@click.option(
    "--grid",
    is_flag=True,
    help="Write a single mosaic, two panels per row (2×2 for the three types), "
    "instead of sibling files.",
)
@click.option(
    "--grayscale",
    is_flag=True,
    help="Also emit a relative-luminance grayscale variant — the "
    "'does it read with no colour?' check.",
)
def _command(source: Path, out: Path | None, types: list[str], grid: bool, grayscale: bool) -> int:
    """Generate the outputs; the exit code is :func:`main`'s."""
    try:
        original = flatten_to_rgb(Image.open(source))
    except (OSError, Image.DecompressionBombError) as e:
        # DecompressionBombError is Pillow's refusal of an image past its
        # pixel ceiling; it is not an OSError and ended on a traceback.
        sys.stderr.write(f"Cannot open {source}: {e}\n")
        return 1

    simulated: dict[str, Image.Image] = {}
    for kind in types:
        simulated[kind] = simulate_image(original, kind)

    gray = grayscale_image(original) if grayscale else None

    # The per-type branch has always created its directory and the grid branch
    # had not, so `--grid --out artifacts/x.png` on a fresh CI runner ended on
    # a traceback. Both create what they need; what still cannot be written
    # (a file where a directory is wanted, a read-only volume) is said in one
    # line, with the exit code of an unreadable source.
    try:
        if grid:
            extra = [("Grayscale", gray)] if gray is not None else None
            mosaic = make_grid(original, simulated, extra)
            out_path: Path = out or source.with_name(source.stem + "-cvd-grid.png")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            mosaic.save(out_path, format="PNG", optimize=True)
            print(f"→ Wrote grid to {out_path}", file=sys.stderr)
        else:
            out_dir: Path = out or source.parent
            out_dir.mkdir(parents=True, exist_ok=True)
            for kind, im in simulated.items():
                # Always ``.png``: the bytes are PNG. Reusing the source's suffix
                # wrote PNG data into ``hero-protanopia.jpg``, which a viewer or a
                # pipeline keyed on the extension then misread.
                out_path = out_dir / f"{source.stem}-{kind}.png"
                im.save(out_path, format="PNG", optimize=True)
                print(f"→ Wrote {out_path}", file=sys.stderr)
            if gray is not None:
                gpath = out_dir / f"{source.stem}-grayscale.png"
                gray.save(gpath, format="PNG", optimize=True)
                print(f"→ Wrote {gpath}", file=sys.stderr)
    except OSError as exc:
        sys.stderr.write(f"Cannot write the output: {exc}\n")
        return 1

    return 0


def main(argv: list[str] | None = None) -> int:
    """Generate the requested CVD-simulated outputs. Returns 0 on success."""
    from sprezzature_colors._contract import run

    return run(_command, argv)


if __name__ == "__main__":
    sys.exit(main())
