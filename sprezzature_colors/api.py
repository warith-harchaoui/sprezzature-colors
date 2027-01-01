"""
sprezzature-colors: the FastAPI HTTP surface.

Module summary
--------------
FastAPI is a Python web framework for building HTTP APIs. This module
exposes the functions in :mod:`sprezzature_colors` over HTTP, so a design
system in TypeScript, a CI job in Go, or a shell script with ``curl`` can
run the same colour checks the Python library and the command lines run.
There is one implementation underneath: every route below calls a function
re-exported by the package, never a second copy of the arithmetic.

What ships here
---------------
- ``GET  /health``: a liveness probe, so a monitor can tell the app is up.
- ``GET  /v1/palette?theme=``: a house palette (corporate, academic, print), one row per colour.
- ``POST /v1/contrast``: contrast ratios and WCAG verdicts for colour pairs.
- ``POST /v1/cvd``: how colours look to a colour-blind viewer.
- ``POST /v1/adjust``: lighten or darken, in perceptual OKLab space.
- ``GET  /v1/psychology/{color}``: what a colour is associated with.
- ``GET  /v1/concepts?keyword=``: which palette colours carry a concept.
- ``POST /v1/audit``: a whole palette of roles audited, with suggested fixes.
- ``POST /v1/levels``: a palette remapped to an accessibility level.
- ``GET  /v1/tailwind``: a palette as a Tailwind configuration.
- ``POST /v1/series``: the pairs of series colours a colour-blind reader merges.
- ``POST /v1/cvd-image``: an image as a colour-blind viewer sees it.

The last five are the command-line tools (``contrast``, ``levels``,
``palette-to-tailwind``, ``series``, ``cvd``) with the same options and the same
defaults, so no capability is reachable from one surface only.

Why these
---------
They are the questions a design review actually asks, and each one has a
defensible answer rather than an opinion: a contrast ratio is a number the
WCAG standard defines, a CVD simulation is a published matrix, and the
palette is a file. Anything that would need taste rather than arithmetic
belongs in the skill, not here.

FastAPI and uvicorn are base dependencies since 2026-11-01, so there
is no extra to ask for::

    pip install 'sprezzature-colors'

Then run the app with any ASGI server::

    uvicorn sprezzature_colors.api:app --host 0.0.0.0 --port 8000

Usage example
-------------
>>> # Start the server:
>>> #   uvicorn sprezzature_colors.api:app --reload
>>> # Check a pair:
>>> #   curl -X POST localhost:8000/v1/contrast \\
>>> #        -H 'content-type: application/json' \\
>>> #        -d '{"pairs":[{"foreground":"#595959","background":"#ffffff"}]}'
>>> # Full OpenAPI docs at http://localhost:8000/docs

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import base64
import binascii
import io
from typing import Literal

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import RedirectResponse
except ImportError as exc:  # pragma: no cover - dependency guard
    raise ImportError(
        "The FastAPI HTTP surface could not import fastapi, which is a base "
        "dependency since 2026-11-01 -- so this is a broken install rather "
        "than a missing extra. Reinstall with: "
        "pip install 'sprezzature-colors'"
    ) from exc

from pydantic import BaseModel, Field

from . import (
    CVD_MATRICES,
    DEFAULT_PALETTE,
    WCAG_THRESHOLDS,
    apply_level,
    audit_palette,
    compare_series,
    concept_search,
    contrast_ratio_hex,
    darken,
    emotions,
    lighten,
    meets_wcag,
    normalize_palette,
    parse_hex,
    psychology_for,
    render_brand_block,
    render_full_config,
    resolve_color,
    rgb_to_hex,
    simulate_pixel,
    theme_palette_rows,
    theme_rows,
)
from . import (
    __version__ as _VERSION,
)

app = FastAPI(
    title="sprezzature Colors API",
    description=(
        "HTTP surface for sprezzature-colors: WCAG contrast, colour-vision-"
        "deficiency simulation, the house palette, and colour psychology."
    ),
    version=_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)


#: The most items one request carries. A palette is tens of colours; the
#: bound is there so a request cannot make the server loop for minutes.
MAX_ITEMS: int = 2000
#: The largest image ``/v1/cvd-image`` accepts, base64 included.
MAX_IMAGE_BASE64: int = 16 * 1024 * 1024
#: The most pixels ``/v1/cvd-image`` simulates: a 4K screenshot is 8.3 million.
MAX_IMAGE_PIXELS: int = 12_000_000

_COLOUR_LIST = (
    "CSS colours (hex, rgb(), hsl(), hwb(), oklab(), oklch(), a CSS name), "
    "or palette names."
)


class Pair(BaseModel):
    """One foreground/background pair to check."""

    foreground: str = Field(
        max_length=256,
        description='CSS colour, e.g. "#595959" or "oklch(55% 0.2 250)". A palette name also works.',
    )
    background: str = Field(
        max_length=256,
        description='CSS colour, e.g. "#ffffff". A palette name also works.',
    )
    level: Literal["AA", "AAA"] = Field(default="AA", description="WCAG conformance level.")
    size: Literal["normal", "large"] = Field(
        default="normal",
        description='Text size band. "large" is 18 pt, or 14 pt bold, and has a lower threshold.',
    )


class ContrastRequest(BaseModel):
    """Body for ``POST /v1/contrast``."""

    pairs: list[Pair] = Field(
        max_length=MAX_ITEMS,
        description="Pairs to check. One request can carry a whole palette.",
    )


class CvdRequest(BaseModel):
    """Body for ``POST /v1/cvd``."""

    colors: list[str] = Field(max_length=MAX_ITEMS, description=_COLOUR_LIST)
    kinds: list[Literal["protanopia", "deuteranopia", "tritanopia"]] | None = Field(
        default=None, description="Which deficiencies to simulate. Omit for all three."
    )


class SeriesRequest(BaseModel):
    """Body for ``POST /v1/series``, the input of ``sprezzature-colors-series``."""

    series: dict[str, str] = Field(
        min_length=2,
        max_length=64,
        description='Series names to colours, e.g. {"Sales": "#D9534F", "Costs": "Green"}. '
        "Any CSS colour or palette name.",
    )


class AdjustRequest(BaseModel):
    """Body for ``POST /v1/adjust``."""

    colors: list[str] = Field(max_length=MAX_ITEMS, description=_COLOUR_LIST)
    amount: float = Field(
        default=0.1, ge=-1.0, le=1.0,
        description="How far to move, in OKLab lightness. Positive lightens, negative darkens.",
    )


class AuditRequest(BaseModel):
    """Body for ``POST /v1/audit``, the options of ``sprezzature-colors-contrast``."""

    palette: dict[str, str | dict[str, str]] | None = Field(
        default=None,
        description=(
            'Roles to colours, flat ({"label-primary": "#000"}) or nested '
            '({"brand-blue": {"DEFAULT": "#0088FF", "dark": "#0091FF"}}). '
            "Foregrounds start with label- or brand-, backgrounds with surface-. "
            "Omit for the built-in default palette."
        ),
    )
    target: float = Field(
        default=4.5, ge=1.0, le=21.0,
        description="Minimum WCAG ratio: 4.5 (AA body), 7 (AAA), 3 (large text and UI).",
    )
    fix: bool = Field(
        default=False, description="Suggest the nearest OKLCH neighbour for each failing pair."
    )
    all_pairs: bool = Field(
        default=False,
        description="Also check cross-theme pairs (light labels on dark surfaces and back).",
    )


class LevelsRequest(BaseModel):
    """Body for ``POST /v1/levels``, the options of ``sprezzature-colors-levels``."""

    level: Literal[
        "universal", "high-contrast", "monochrome", "deuteranopia", "protanopia", "tritanopia"
    ] = Field(default="universal", description="Accessibility level to remap the palette to.")
    theme: Literal["corporate", "academic", "print"] = Field(
        default="corporate", description="Which palette of deraison.ai/colors to remap."
    )
    palette: dict[str, str] | None = Field(
        default=None,
        description="Your own {name: colour} palette instead of the theme's.",
    )
    bg: str = Field(
        default="#FFFFFF", max_length=256,
        description="Background the marks sit on. A dark one moves marks lighter.",
    )


class CvdImageRequest(BaseModel):
    """Body for ``POST /v1/cvd-image``, the options of ``sprezzature-colors-cvd``."""

    image_base64: str = Field(
        max_length=MAX_IMAGE_BASE64,
        description="The image file (PNG, JPEG, WebP...), base64-encoded.",
    )
    kinds: list[Literal["protanopia", "deuteranopia", "tritanopia"]] | None = Field(
        default=None, description="Which deficiencies to simulate. Omit for all three."
    )
    grid: bool = Field(
        default=False, description="Return one labelled mosaic instead of one image per kind."
    )
    grayscale: bool = Field(
        default=False, description="Add the relative-luminance grayscale panel."
    )


def _resolve(value: str) -> str:
    """
    Accept either a hex string or a palette name, and return hex.

    Letting a caller write ``"Blue"`` where a hex is expected is the kind of
    convenience that pays for itself: the palette is the point of having a
    palette, and forcing everyone to look up the hex first invites the
    hand-copied codes this repository exists to stop.

    Parameters
    ----------
    value : str
        ``"#2563eb"`` or a palette name.

    Returns
    -------
    str
        Hex colour.

    Raises
    ------
    fastapi.HTTPException
        400 if the value is neither a hex colour nor a known palette name.
    """
    # A palette name first ("Blue" is the house blue, not CSS blue), then any
    # CSS colour, returned as hex so every route downstream reads one syntax.
    # Parsed here because every route parses it next, outside any handler:
    # "#zzz" reached that parse and came back as a 500.
    try:
        return resolve_color(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{exc}.") from exc


@app.get(
    "/health",
    tags=["meta"],
    operation_id="health",
    summary="Check that this colour server is up",
)
def health() -> dict:
    """
    Liveness probe — no dependency check, just proves the app is up.

    Call this only to diagnose a connection problem.

    Returns
    -------
    dict
        ``{"status": "ok"}``.
    """
    return {"status": "ok"}


@app.get(
    "/v1/palette",
    tags=["palette"],
    operation_id="get_palette",
    summary="Get one of the three house colour palettes",
)
def palette(theme: Literal["corporate", "academic", "print"] = "corporate") -> dict:
    """
    A house palette: every name, its hex, its light variant, and its psychology.

    Call this when you need a colour and want the project's own rather than
    inventing a hex: "what are our brand colours", "give me the palette",
    "quelle couleur pour…". Every other tool here accepts a palette NAME
    wherever it accepts a hex, so fetching this once lets you talk in names.
    The three palettes are those of https://deraison.ai/colors, with the
    same eleven names: ``corporate`` (Apple system colours, the default),
    ``academic`` (readable with colour blindness, for scientific figures)
    and ``print`` (checked for offset printing on coated paper).

    Returns
    -------
    dict
        ``{"theme": theme, "colors": [row, ...]}``, one row per colour, with
        the keys ``Base`` (the name), ``Hexcode``, ``LightHex``, ``Emotion``,
        ``Concepts``, ``PsychologyPositive`` and ``PsychologyNegative``.
    """
    rows = [
        {
            "Base": r["Name"],
            "Hexcode": r["Hexcode"],
            "LightHex": r["LightHex"],
            "Emotion": r["Emotion"],
            "Concepts": r["Concepts"],
            "PsychologyPositive": r["Positive"],
            "PsychologyNegative": r["Negative"],
        }
        for r in theme_rows(theme)
    ]
    return {"theme": theme, "colors": rows}


@app.post(
    "/v1/contrast",
    tags=["accessibility"],
    operation_id="check_contrast",
    summary="Check text/background pairs against WCAG contrast",
)
def contrast(request: ContrastRequest) -> dict:
    """
    Contrast ratio and WCAG verdict for each pair.

    This is the tool for "is this readable", "WCAG check", "contrast audit",
    "is my palette accessible", "est-ce que ce texte passe sur ce fond". Call
    it before shipping any foreground/background pair you chose by eye --
    that is the failure it exists to catch.

    The ratio is the WCAG 2.x definition: relative luminance of the lighter
    colour plus 0.05, over the darker plus 0.05, so it runs from 1 (identical)
    to 21 (black on white).

    Parameters
    ----------
    request : ContrastRequest
        The pairs to check.

    Returns
    -------
    dict
        One result per pair, with ``ratio``, ``passes``, and the ``required``
        threshold that verdict was measured against.
    """
    results = []
    for pair in request.pairs:
        fg, bg = _resolve(pair.foreground), _resolve(pair.background)
        ratio = contrast_ratio_hex(fg, bg)
        results.append({
            "foreground": fg,
            "background": bg,
            "ratio": round(ratio, 2),
            "level": pair.level,
            "size": pair.size,
            "required": WCAG_THRESHOLDS[(pair.level, pair.size)],
            "passes": meets_wcag(fg, bg, level=pair.level, size=pair.size),
        })
    return {"results": results}


@app.post(
    "/v1/cvd",
    tags=["accessibility"],
    operation_id="simulate_color_blindness",
    summary="Show how colours look to colour-blind viewers",
)
def cvd(request: CvdRequest) -> dict:
    """
    How each colour looks to a viewer with each colour-vision deficiency.

    This is the tool for "colourblind preview", "deuteranopia / protanopia /
    tritanopia", "is this colour-blind safe", "daltonisme". Reach for it
    whenever two colours are the ONLY thing distinguishing two series -- and
    note that passing contrast does not imply passing this: red and green can
    contrast well and still converge here.

    Uses the Machado matrices, the published linear approximations. Two
    colours that stay distinct here survive the most common form of
    colour blindness; two that converge were never a safe pair.

    Parameters
    ----------
    request : CvdRequest
        Colours and which deficiencies to simulate.

    Returns
    -------
    dict
        One entry per input colour, mapping each deficiency to the hex a
        viewer with it would perceive.
    """
    kinds = request.kinds or list(CVD_MATRICES)
    results = []
    for raw in request.colors:
        hex_value = _resolve(raw)
        simulated = {
            kind: rgb_to_hex(simulate_pixel(parse_hex(hex_value), CVD_MATRICES[kind]))
            for kind in kinds
        }
        results.append({"input": hex_value, "simulated": simulated})
    return {"results": results}


@app.post(
    "/v1/adjust",
    tags=["palette"],
    operation_id="adjust_lightness",
    summary="Lighten or darken a colour perceptually",
)
def adjust(request: AdjustRequest) -> dict:
    """
    Lighten or darken colours in OKLab, not in RGB.

    Call this for "a lighter version of this", "a hover state", "darken it a
    bit", "éclaircir cette couleur" -- instead of nudging hex digits
    yourself, which is where inconsistent palettes come from.

    OKLab is perceptually uniform, so the same step looks like the same step
    whatever the hue. Doing this in RGB makes yellows wash out while blues
    barely move, which is why hand-tuned "hover" colours so often look
    inconsistent across a palette.

    Parameters
    ----------
    request : AdjustRequest
        Colours and how far to move them.

    Returns
    -------
    dict
        One entry per colour, with the adjusted hex.
    """
    move = lighten if request.amount >= 0 else darken
    amount = abs(request.amount)
    return {
        "results": [
            {"input": (c := _resolve(raw)), "adjusted": move(c, amount)}
            for raw in request.colors
        ]
    }


@app.get(
    "/v1/psychology/{color}",
    tags=["psychology"],
    operation_id="get_color_psychology",
    summary="Look up what a colour conventionally connotes",
)
def psychology(color: str) -> dict:
    """
    What a colour is conventionally associated with.

    Call this when someone asks what a colour "says" -- "what does blue
    convey", "que signifie le rouge ici". For the opposite direction, a
    concept in search of a colour, use `search_concepts`.

    Returns associations, not facts: these are Western design conventions,
    and they are the kind of thing to check against an audience rather than
    to apply blindly.

    Parameters
    ----------
    color : str
        Hex colour or palette name.

    Returns
    -------
    dict
        Associations for the colour, plus the emotion table for context.

    Raises
    ------
    fastapi.HTTPException
        404 when the colour has no entry.
    """
    found = psychology_for(_resolve(color))
    if found is None:
        raise HTTPException(status_code=404, detail=f"no psychology entry for {color!r}")
    return {"color": color, "associations": found, "emotions": emotions()}


@app.get(
    "/v1/concepts",
    tags=["psychology"],
    operation_id="search_concepts",
    summary="Find colours that carry a concept or emotion",
)
def concepts(keyword: str) -> dict:
    """
    Colours associated with a concept keyword.

    Call this when the brief names a feeling rather than a colour: "something
    that says trust", "a warning colour", "une couleur qui inspire le calme".
    Returns candidates to choose from -- check the winner with
    `check_contrast` before using it for text.

    Parameters
    ----------
    keyword : str
        A word such as ``"trust"`` or ``"urgency"``.

    Returns
    -------
    dict
        ``{"keyword": ..., "colors": [...]}``: the hex codes of the matching
        palette colours, possibly empty.
    """
    return {"keyword": keyword, "colors": concept_search(keyword)}


@app.post(
    "/v1/audit",
    tags=["accessibility"],
    operation_id="audit_palette",
    summary="Audit a palette of roles against WCAG, with fixes",
)
def audit(request: AuditRequest) -> dict:
    """
    Every (label, surface) pair of a palette that co-occurs in a theme, audited.

    Call this with a whole design-token palette, "audit my palette", "which of
    my text colours fail", "dark mode contrast", rather than sending pairs one
    by one to `check_contrast`: it knows which roles meet (light labels on light
    surfaces, dark on dark, brand accents on both) and, with ``fix``, proposes
    the nearest colour on the OKLCH lightness axis that passes. Same audit,
    options and defaults as the ``sprezzature-colors-contrast`` command.

    Returns
    -------
    dict
        ``{"target", "pairs": [{fg, bg, ratio, passes, suggested?}], "passing",
        "failing"}``. A 400 when the palette has no pair to check.
    """
    raw = DEFAULT_PALETTE if request.palette is None else request.palette
    if len(raw) > MAX_ITEMS:
        raise HTTPException(status_code=400, detail=f"more than {MAX_ITEMS} roles")
    try:
        result = audit_palette(
            normalize_palette(raw), request.target, request.fix, all_pairs=request.all_pairs
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not result["pairs"]:
        raise HTTPException(
            status_code=400,
            detail="no (foreground, background) pair to check: foreground roles "
            "start with label- or brand-, backgrounds with surface-.",
        )
    failing = sum(1 for p in result["pairs"] if not p["passes"])
    return {**result, "passing": len(result["pairs"]) - failing, "failing": failing}


@app.post(
    "/v1/levels",
    tags=["accessibility"],
    operation_id="apply_accessibility_level",
    summary="Remap a palette to an accessibility level",
)
def levels(request: LevelsRequest) -> dict:
    """
    A palette remapped to one accessibility level, names kept.

    Call this when the reader is known: "a high-contrast version", "a palette
    for deuteranopes", "print it in black and white", "version daltonienne".
    ``high-contrast`` moves every colour to 7:1 against ``bg``; ``monochrome``
    gives distinct greys; a deficiency name spreads lightness so the colours
    stay apart for that viewer. Same as ``sprezzature-colors-levels``.

    Returns
    -------
    dict
        ``{"level", "bg", "colors": [{"name", "hex", "contrast"}]}``, the
        contrast measured against ``bg``.
    """
    if request.palette is not None:
        if len(request.palette) > MAX_ITEMS:
            raise HTTPException(status_code=400, detail=f"more than {MAX_ITEMS} colours")
        base = {name: _resolve(value) for name, value in request.palette.items()}
    else:
        base = {r["Base"]: r["Hexcode"] for r in theme_palette_rows(request.theme)}
    bg = _resolve(request.bg)
    leveled = apply_level(base, request.level, bg=bg)
    return {
        "level": request.level,
        "bg": bg,
        "colors": [
            {"name": n, "hex": h, "contrast": round(contrast_ratio_hex(h, bg), 2)}
            for n, h in leveled.items()
        ],
    }


@app.get(
    "/v1/tailwind",
    tags=["palette"],
    operation_id="export_tailwind",
    summary="Export a house palette as a Tailwind configuration",
)
def tailwind(
    theme: Literal["corporate", "academic", "print"] = "corporate",
    emit: Literal["theme", "config"] = "theme",
    with_dark: bool = False,
    include_neutrals: bool = False,
) -> dict:
    """
    A palette of deraison.ai/colors as Tailwind JavaScript, ready to paste.

    Call this to wire the house colours into a build, "palette to tailwind",
    "tailwind.config.js with our colours", instead of copying hex codes by
    hand. ``emit="theme"`` gives the ``brand: {...}`` block for an existing
    config, ``emit="config"`` a whole file. Same as
    ``sprezzature-colors-palette-to-tailwind``.

    Returns
    -------
    dict
        ``{"theme", "emit", "javascript"}``.
    """
    rows = theme_palette_rows(theme)
    render = render_full_config if emit == "config" else render_brand_block
    js = render(rows, with_dark=with_dark, include_neutrals=include_neutrals, theme=theme)
    return {"theme": theme, "emit": emit, "javascript": js}


@app.post(
    "/v1/series",
    tags=["accessibility"],
    operation_id="check_series_colors",
    summary="Find the series colours a colour-blind reader merges",
)
def series(request: SeriesRequest) -> dict:
    """
    Every pair of a chart's series colours, compared in four visions.

    Call this before a chart ships, "are these series colour-blind safe", "can a
    deuteranope tell these lines apart", or when several categories get their
    colours. `check_contrast` compares a text with its ground; this compares the
    data colours with each other. A pair is `merged` when it is told apart in
    normal vision (CIEDE2000 of 9 or more) and lost under one deficiency (under
    9, divided by more than 5), `close` when it is under 9 without that collapse,
    `apart` otherwise. Same rule as the ``sprezzature-colors-series`` command.

    Returns
    -------
    dict
        ``{"threshold", "pairs": [{first, second, colors, normal, simulated,
        worst_for, verdict}], "merged"}``, the closest pair first.
    """
    try:
        return compare_series(request.series).as_dict()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/v1/cvd-image",
    tags=["accessibility"],
    operation_id="simulate_image_color_blindness",
    summary="Show how an image looks to colour-blind viewers",
)
def cvd_image(request: CvdImageRequest) -> dict:
    """
    A screenshot or a chart as a viewer with each colour-vision deficiency sees it.

    Call this with a rendered page or figure, "colourblind preview of this
    screenshot", "does this chart survive deuteranopia", when the question is
    about a whole picture rather than a few colours (use
    `simulate_color_blindness` for those). Transparent pixels are painted over
    white first. Same as ``sprezzature-colors-cvd``.

    Returns
    -------
    dict
        ``{"images": {kind: png_base64}}``, or ``{"grid": png_base64}`` with
        ``grid=true``. A 400 when the bytes are not an image Pillow reads.
    """
    from PIL import Image
    from sprezzature_colors_scripts.simulate_cvd import (
        flatten_to_rgb,
        grayscale_image,
        make_grid,
        simulate_image,
    )

    try:
        data = base64.b64decode(request.image_base64, validate=True)
        opened = Image.open(io.BytesIO(data))
        # The header gives the size before a pixel is decoded: refuse there,
        # not after minutes of per-pixel work on a 100-megapixel upload.
        if opened.width * opened.height > MAX_IMAGE_PIXELS:
            raise HTTPException(
                status_code=400,
                detail=f"{opened.width}x{opened.height} is over {MAX_IMAGE_PIXELS} pixels",
            )
        original = flatten_to_rgb(opened)
    except (binascii.Error, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail=f"not an image: {exc}") from exc

    def png(im: Image.Image) -> str:
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")

    kinds = request.kinds or list(CVD_MATRICES)
    simulated = {kind: simulate_image(original, kind) for kind in kinds}
    gray = grayscale_image(original) if request.grayscale else None
    if request.grid:
        extra = [("Grayscale", gray)] if gray is not None else None
        return {"grid": png(make_grid(original, simulated, extra))}
    images: dict[str, str] = {kind: png(im) for kind, im in simulated.items()}
    if gray is not None:
        images["grayscale"] = png(gray)
    return {"images": images}


@app.get("/docs-redirect", include_in_schema=False)
def docs_redirect() -> RedirectResponse:
    """Convenience redirect to the interactive API docs."""
    return RedirectResponse(url="/docs")
