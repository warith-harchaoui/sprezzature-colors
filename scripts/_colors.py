"""
_colors
=======

Shared color primitives for ``sprezzature-colors``: sRGB (the standard
red/green/blue encoding used by displays and image files) conversion to
and from a linear scale, hex-code parsing, WCAG (Web Content
Accessibility Guidelines) luminance and contrast, OKLab / OKLCH
conversions (a perceptual color model published by Björn Ottosson in
which a fixed numeric step always looks like the same-sized change to
the eye, unlike raw RGB), perceptual ``lighten`` / ``darken`` on the
OKLCH lightness axis, the Machado et al. (2009) color-vision-deficiency
simulation matrices, and the curated palette accessors (the three palettes
of https://deraison.ai/colors plus emotion / concept / psychology projections).

The palettes ship as ``references/palette-<theme>.csv``, copied from the
site, and ``references/palette.csv`` (the corporate one, one row per
canonical color, semantic projections as columns). They load lazily, on
first access, and there is no network call at import time.

Pure Python, stdlib only. The CVD matrices intentionally do not require
NumPy (callers that need bulk image work use ``simulate_cvd.py``'s
per-pixel loop on top of Pillow).

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Iterable
from pathlib import Path
from typing import cast

try:  # installed: a module of the sprezzature_colors_scripts package
    from ._css_colors import CSS_NAMED_COLORS
except ImportError:  # a script run from scripts/, where _colors is top-level
    from _css_colors import CSS_NAMED_COLORS  # type: ignore[no-redef]

__all__ = [
    # sRGB primitives
    "srgb_to_linear",
    "linear_to_srgb",
    "parse_hex",
    "parse_hex_linear",
    "parse_hex_rgba",
    "parse_color",
    "color_to_hex",
    "resolve_color",
    "CSS_NAMED_COLORS",
    "composite_over",
    "flatten_alpha",
    "contrast_ratio_hex",
    "rgb_to_hex",
    "to_hex",
    # WCAG
    "relative_luminance",
    "contrast_ratio",
    "meets_wcag",
    "WCAG_THRESHOLDS",
    # OKLab / OKLCH
    "linear_to_oklab",
    "oklab_to_linear",
    "oklab_to_oklch",
    "oklch_to_oklab",
    # Perceptual
    "lighten",
    "darken",
    # CVD
    "CVD_MATRICES",
    "CVD_LABELS",
    "CVD_SHORTHAND",
    "simulate_pixel",
    # Palette accessors
    "load_palette",
    "apple_palette",
    "academic_palette",
    "academic_palette_rows",
    "print_palette",
    "THEMES",
    "SATURATED",
    "theme_rows",
    "theme_palette",
    "theme_palette_rows",
    "palette_names",
    "name_to_hex",
    "name_to_rgb",
    "light_variant",
    "emotion_to_hex",
    "emotions",
    "concept_search",
    "concepts",
    "psychology_for",
    # Class
    "Color",
]


# ── sRGB transfer ──────────────────────────────────────────────────────────

def srgb_to_linear(c: int) -> float:
    """Convert an 8-bit sRGB channel to linear sRGB in ``[0, 1]``."""
    f: float = c / 255.0
    return f / 12.92 if f <= 0.04045 else ((f + 0.055) / 1.055) ** 2.4


def linear_to_srgb(f: float) -> int:
    """Convert a linear-sRGB value to an 8-bit channel, clamped to ``[0, 255]``."""
    if f <= 0.0:
        return 0
    if f >= 1.0:
        return 255
    out: float = f * 12.92 if f <= 0.0031308 else 1.055 * f ** (1.0 / 2.4) - 0.055
    return max(0, min(255, round(out * 255)))


# ── Hex parsing ────────────────────────────────────────────────────────────

_HEX_DIGITS: frozenset[str] = frozenset("0123456789abcdefABCDEF")


def _hex_body(s: str) -> str:
    """
    Return the digits of a hex colour, ``#`` and surrounding blanks removed.

    Every character left must be an ASCII hex digit. ``int(x, 16)`` alone let
    through a sign, an inner blank and full-width digits, so ``#-fffff`` parsed
    as a red channel of -15 and ``#ff ff ff`` as ``(255, 15, 15)``.
    """
    body = s.strip()
    if body.startswith("#"):
        body = body[1:]
    if not body or any(c not in _HEX_DIGITS for c in body):
        raise ValueError(f"Bad hex color: {s!r}")
    return body


def _normalize_hex(s: str) -> str:
    """Strip ``#``, expand 3/4-digit shorthand, drop the alpha pair. Return 6 hex digits."""
    body = _hex_body(s)
    if len(body) in (3, 4):
        body = "".join(c * 2 for c in body)
    if len(body) == 8:
        # WCAG math is on opaque foregrounds — flatten transparency upstream.
        body = body[:6]
    if len(body) != 6:
        raise ValueError(f"Bad hex color: {s!r}")
    return body


def parse_hex(s: str) -> tuple[int, int, int]:
    """
    Parse a 3-, 4-, 6- or 8-digit hex into an 8-bit ``(R, G, B)`` tuple.

    The alpha digits of ``#RGBA`` / ``#RRGGBBAA`` are dropped; keep them with
    :func:`parse_hex_rgba`, or read any CSS colour with :func:`parse_color`.

    Returns plain integers in ``[0, 255]``. For the linear-sRGB form used by
    WCAG and OKLab math, see :func:`parse_hex_linear`.
    """
    s = _normalize_hex(s)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def parse_hex_linear(s: str) -> tuple[float, float, float]:
    """Parse a hex into a linear-light sRGB triple in ``[0.0, 1.0]``."""
    r, g, b = parse_hex(s)
    return srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b)


def parse_hex_rgba(s: str) -> tuple[int, int, int, float]:
    """
    Parse a 3/4/6/8-digit hex into ``(R, G, B, A)``, alpha in ``[0.0, 1.0]``.

    Unlike :func:`parse_hex`, this keeps the alpha channel: 4- and 8-digit hex
    carry it (``#RGBA`` / ``#RRGGBBAA``); 3- and 6-digit are opaque (alpha 1.0).
    Needed for alpha-aware WCAG contrast — a semi-transparent foreground has to
    be composited over its background before the ratio means anything.
    """
    h = _hex_body(s)
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h)
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    if len(h) == 8:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16) / 255.0
    raise ValueError(f"Bad hex color: {s!r}")


# ── CSS colour syntax (CSS Color Module Level 4) ───────────────────────────

_CSS_FUNCTION = re.compile(r"^(rgba?|hsla?|hwb|oklab|oklch)\(\s*(.*?)\s*\)$", re.IGNORECASE | re.DOTALL)
_CSS_TOKEN = re.compile(
    r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(%|deg|rad|grad|turn)?$", re.IGNORECASE
)
_ANGLE_TO_DEGREES: dict[str, float] = {
    "": 1.0, "deg": 1.0, "rad": 180.0 / math.pi, "grad": 0.9, "turn": 360.0,
}
#: The longest string :func:`parse_color` reads. A colour is a few dozen
#: characters; a megabyte where one was expected is refused before any regex.
_MAX_COLOR_LENGTH: int = 256


def _css_token(tok: str, text: str) -> tuple[float, str]:
    """One component of a CSS colour function: ``(value, unit)``; ``none`` is 0."""
    if tok.lower() == "none":
        return 0.0, ""
    m = _CSS_TOKEN.match(tok)
    if m is None:
        raise ValueError(f"Bad CSS colour component {tok!r} in {text!r}")
    value = float(m.group(1))
    # `1e999` reads as inf: `round(inf)` raised OverflowError past every
    # `except ValueError`, and an infinite hue came out as a silent grey.
    if not math.isfinite(value):
        raise ValueError(f"CSS colour component {tok!r} is not a finite number in {text!r}")
    return value, (m.group(2) or "").lower()


def _clamp01(v: float) -> float:
    """Clamp to ``[0, 1]``."""
    return max(0.0, min(1.0, v))


def _hue(tok: str, text: str) -> float:
    """A CSS hue in degrees, normalised to ``[0, 360)``."""
    v, unit = _css_token(tok, text)
    if unit == "%":
        raise ValueError(f"A hue takes an angle, not a percentage, in {text!r}")
    return (v * _ANGLE_TO_DEGREES[unit]) % 360.0


def _fraction(tok: str, text: str, *, percent_of: float = 1.0) -> float:
    """A number, or a percentage of ``percent_of``."""
    v, unit = _css_token(tok, text)
    if unit == "%":
        return v / 100.0 * percent_of
    if unit:
        raise ValueError(f"Unexpected unit {unit!r} in {text!r}")
    return v


def _hsl_to_rgb(h: float, s: float, light: float) -> tuple[float, float, float]:
    """CSS Color 4 ``hslToRgb``: hue in degrees, saturation and lightness in ``[0, 1]``."""
    def f(n: int) -> float:
        k = (n + h / 30.0) % 12
        a = s * min(light, 1.0 - light)
        return light - a * max(-1.0, min(k - 3.0, 9.0 - k, 1.0))
    return f(0), f(8), f(4)


def _css_function(name: str, body: str, text: str) -> tuple[int, int, int, float]:
    """Read ``rgb()`` / ``hsl()`` / ``hwb()`` / ``oklab()`` / ``oklch()``."""
    alpha_tok: str | None = None
    if "," in body:
        parts = [p.strip() for p in body.split(",")]
        if len(parts) == 4:
            alpha_tok = parts.pop()
    else:
        main, slash, rest = body.partition("/")
        parts = main.split()
        if slash:
            alpha_tok = rest.strip()
    if len(parts) != 3 or any(not p for p in parts):
        raise ValueError(f"Bad CSS colour {text!r}: three components expected")
    alpha = 1.0 if alpha_tok is None else _clamp01(_fraction(alpha_tok, text))

    kind = name.lower().rstrip("a") if name.lower() in ("rgba", "hsla") else name.lower()
    if kind == "rgb":
        r, g, b = (_fraction(p, text, percent_of=255.0) for p in parts)
        rgb = tuple(max(0, min(255, round(c))) for c in (r, g, b))
        return rgb[0], rgb[1], rgb[2], alpha
    if kind in ("hsl", "hwb"):
        h = _hue(parts[0], text)
        x = _clamp01(_fraction(parts[1], text, percent_of=100.0) / 100.0)
        y = _clamp01(_fraction(parts[2], text, percent_of=100.0) / 100.0)
        if kind == "hsl":
            fr, fg, fb = _hsl_to_rgb(h, x, y)
        elif x + y >= 1.0:
            fr = fg = fb = x / (x + y)
        else:
            pr, pg, pb = _hsl_to_rgb(h, 1.0, 0.5)
            fr, fg, fb = (c * (1.0 - x - y) + x for c in (pr, pg, pb))
        return round(fr * 255), round(fg * 255), round(fb * 255), alpha
    # oklab / oklch: L is a number in [0, 1] or a percentage; 100 % of a, b
    # or C is 0.4, as CSS Color 4 defines it.
    lightness = _clamp01(_fraction(parts[0], text))
    if kind == "oklab":
        lab = (lightness, _fraction(parts[1], text, percent_of=0.4),
               _fraction(parts[2], text, percent_of=0.4))
    else:
        chroma = max(0.0, _fraction(parts[1], text, percent_of=0.4))
        lab = oklch_to_oklab((lightness, chroma, _hue(parts[2], text)))
    # Out of the sRGB gamut, each channel is clipped (linear_to_srgb clamps).
    lin = oklab_to_linear(lab)
    return linear_to_srgb(lin[0]), linear_to_srgb(lin[1]), linear_to_srgb(lin[2]), alpha


def parse_color(s: str) -> tuple[int, int, int, float]:
    """
    Parse any CSS colour this package can paint into ``(R, G, B, A)``.

    Accepts hex (``#RGB``, ``#RGBA``, ``#RRGGBB``, ``#RRGGBBAA``, the ``#``
    optional), the CSS Color 4 functions ``rgb()`` / ``rgba()``, ``hsl()`` /
    ``hsla()``, ``hwb()``, ``oklab()`` and ``oklch()`` in both the comma and the
    space-and-slash syntax, the 148 CSS named colours and ``transparent``.
    Channels are 8-bit integers, alpha a float in ``[0, 1]``. A colour outside
    the sRGB gamut, which ``oklch()`` reaches easily, is clipped channel by
    channel. ``lab()``, ``lch()`` and ``color()`` are refused with a
    ``ValueError``, as is anything else that is not a colour.
    """
    if not isinstance(s, str):
        raise TypeError(f"expected a colour string, got {type(s).__name__}")
    if len(s) > _MAX_COLOR_LENGTH:
        raise ValueError(f"Not a colour: {len(s)} characters, at most {_MAX_COLOR_LENGTH}")
    text = s.strip()
    if text.startswith("#"):
        return parse_hex_rgba(text)
    m = _CSS_FUNCTION.match(text)
    if m is not None:
        return _css_function(m.group(1), m.group(2), s)
    key = text.lower()
    if key == "transparent":
        return 0, 0, 0, 0.0
    if key in CSS_NAMED_COLORS:
        return parse_hex_rgba(CSS_NAMED_COLORS[key])
    try:
        return parse_hex_rgba(text)
    except ValueError:
        raise ValueError(
            f"Not a colour: {s!r}. Expected hex, rgb(), hsl(), hwb(), oklab(), "
            "oklch() or a CSS colour name."
        ) from None


def color_to_hex(s: str) -> str:
    """Any CSS colour as ``#RRGGBB``, or ``#RRGGBBAA`` when it is translucent."""
    r, g, b, a = parse_color(s)
    out = rgb_to_hex((r, g, b))
    return out if a >= 1.0 else f"{out}{round(a * 255):02X}"


def composite_over(
    fg_rgba: tuple[int, int, int, float],
    bg_rgb: tuple[int, int, int],
) -> tuple[int, int, int]:
    """
    Alpha-composite ``fg_rgba`` over an opaque ``bg_rgb`` (the "over" operator).

    Compositing is done in gamma/sRGB space (0–255), which is what browsers do
    when they paint a CSS ``rgba()`` color over a background — so the result
    matches the pixels a reader actually sees, and therefore the contrast they
    actually get. (Physically-linear compositing would differ, but CSS alpha is
    composited in sRGB, so this is the WCAG-relevant blend.)
    """
    r_f, g_f, b_f, a = fg_rgba
    r_b, g_b, b_b = bg_rgb
    return (
        round(r_f * a + r_b * (1.0 - a)),
        round(g_f * a + g_b * (1.0 - a)),
        round(b_f * a + b_b * (1.0 - a)),
    )


def flatten_alpha(
    color: str | tuple[int, int, int] | tuple[int, int, int, float],
    bg: str | tuple[int, int, int] = "#FFFFFF",
) -> tuple[int, int, int]:
    """
    Return an opaque ``(R, G, B)`` for ``color`` seen over ``bg``.

    Accepts any CSS colour :func:`parse_color` reads (hex, ``rgb()``, ``hsl()``,
    ``oklch()``, a name...) or an ``(R,G,B)`` / ``(R,G,B,A)`` tuple. If ``bg`` itself is translucent it is first flattened over white — the
    page default — so nesting resolves to a concrete color. Opaque input is
    returned unchanged.
    """
    if isinstance(bg, str):
        bg_rgba = parse_color(bg)
        bg_rgb = (
            bg_rgba[:3] if bg_rgba[3] >= 1.0 else composite_over(bg_rgba, (255, 255, 255))
        )
    else:
        bg_rgb = (bg[0], bg[1], bg[2])
    if isinstance(color, str):
        r, g, b, a = parse_color(color)
    elif len(color) == 4:
        r, g, b, a = color
    else:
        r, g, b, a = color[0], color[1], color[2], 1.0
    if a >= 1.0:
        return r, g, b
    return composite_over((r, g, b, a), bg_rgb)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    """Format an 8-bit ``(R, G, B)`` tuple as an upper-case ``#RRGGBB`` string."""
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"


def to_hex(rgb_linear: tuple[float, float, float]) -> str:
    """Format a linear-sRGB triple as an upper-case ``#RRGGBB`` string."""
    return "#" + "".join(f"{linear_to_srgb(c):02X}" for c in rgb_linear)


# ── WCAG luminance + contrast ──────────────────────────────────────────────

#: WCAG 2.x minimum contrast thresholds. The mapping is ``(level, size) → ratio``.
WCAG_THRESHOLDS: dict[tuple[str, str], float] = {
    ("AA",  "normal"): 4.5,
    ("AA",  "large"):  3.0,
    ("AAA", "normal"): 7.0,
    ("AAA", "large"):  4.5,
}


def relative_luminance(rgb_linear: tuple[float, float, float]) -> float:
    """WCAG relative luminance from a linear-sRGB triple."""
    r, g, b = rgb_linear
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
) -> float:
    """WCAG contrast ratio between two linear-sRGB colours. Range: ``[1.0, 21.0]``."""
    la = relative_luminance(a)
    lb = relative_luminance(b)
    light = max(la, lb)
    dark = min(la, lb)
    return (light + 0.05) / (dark + 0.05)


def contrast_ratio_hex(
    fg: str | tuple[int, int, int] | tuple[int, int, int, float],
    bg: str | tuple[int, int, int],
) -> float:
    """
    Alpha-aware WCAG contrast ratio between ``fg`` and ``bg``.

    A translucent foreground is composited over ``bg`` first (see
    :func:`flatten_alpha`), so the ratio reflects the color the reader actually
    sees rather than the raw, un-painted foreground. Opaque inputs give the same
    answer as :func:`contrast_ratio`.
    """
    fg_rgb = flatten_alpha(fg, bg)
    bg_rgb = flatten_alpha(bg) if isinstance(bg, str) else (bg[0], bg[1], bg[2])
    fg_lin = tuple(srgb_to_linear(c) for c in fg_rgb)
    bg_lin = tuple(srgb_to_linear(c) for c in bg_rgb)
    return contrast_ratio(
        cast("tuple[float, float, float]", fg_lin),
        cast("tuple[float, float, float]", bg_lin),
    )


def meets_wcag(
    fg: str | tuple[int, int, int],
    bg: str | tuple[int, int, int],
    level: str = "AA",
    size: str = "normal",
) -> bool:
    """
    Test whether ``fg`` over ``bg`` meets WCAG 2.x at the given level / size.

    Parameters
    ----------
    fg, bg : str or tuple of int
        Hex strings (``"#RRGGBB"``) or 8-bit ``(R, G, B)`` tuples.
    level : {"AA", "AAA"}
    size : {"normal", "large"}
        ``"large"`` is ≥18 pt regular or ≥14 pt bold per WCAG.
    """
    try:
        target: float = WCAG_THRESHOLDS[(level, size)]
    except KeyError as e:
        raise ValueError(
            f"Unknown WCAG (level, size): ({level!r}, {size!r}). "
            f"Valid: {sorted(WCAG_THRESHOLDS.keys())}"
        ) from e
    # Alpha-aware: flatten a translucent fg over bg (and bg over white) before
    # the ratio, so #RRGGBBAA foregrounds are judged as rendered, not raw.
    return contrast_ratio_hex(fg, bg) >= target


# ── OKLab / OKLCH (Björn Ottosson) ─────────────────────────────────────────

def linear_to_oklab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert linear sRGB to OKLab. Input and output ranges follow Ottosson's spec."""
    r, g, b = rgb
    lc = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    mc = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    sc = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_ = lc ** (1 / 3) if lc >= 0 else -(-lc) ** (1 / 3)
    m_ = mc ** (1 / 3) if mc >= 0 else -(-mc) ** (1 / 3)
    s_ = sc ** (1 / 3) if sc >= 0 else -(-sc) ** (1 / 3)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def oklab_to_linear(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    """Inverse of :func:`linear_to_oklab`."""
    L, a, b = lab
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    lc = l_ ** 3
    mc = m_ ** 3
    sc = s_ ** 3
    return (
        +4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
        -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
        -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
    )


def oklab_to_oklch(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    """OKLab → OKLCH (polar). ``H`` is in degrees in ``[0, 360)``."""
    L, a, b = lab
    C = math.sqrt(a * a + b * b)
    H = math.degrees(math.atan2(b, a))
    if H < 0:
        H += 360
    return L, C, H


def oklch_to_oklab(lch: tuple[float, float, float]) -> tuple[float, float, float]:
    """OKLCH → OKLab."""
    L, C, H = lch
    rad = math.radians(H)
    return L, C * math.cos(rad), C * math.sin(rad)


# ── Perceptual lighten / darken ────────────────────────────────────────────

def _shift_lightness(hex_or_rgb: str | tuple[int, int, int], delta: float) -> str:
    """Shift OKLCH ``L`` by ``delta`` (clamped to ``[0, 1]``); chroma / hue preserved."""
    if isinstance(hex_or_rgb, str):
        lin = parse_hex_linear(hex_or_rgb)
    else:
        lin = cast("tuple[float, float, float]", tuple(srgb_to_linear(c) for c in hex_or_rgb))
    L, C, H = oklab_to_oklch(linear_to_oklab(lin))
    new_L = max(0.0, min(1.0, L + delta))
    out = oklab_to_linear(oklch_to_oklab((new_L, C, H)))
    return to_hex(out)


def lighten(hex_or_rgb: str | tuple[int, int, int], amount: float = 0.1) -> str:
    """
    Return ``hex_or_rgb`` lightened by ``amount`` on the OKLCH L axis.

    ``amount`` is a fraction in ``[0, 1]``; ``0.1`` is a noticeable but
    moderate tint. Chroma and hue are preserved — unlike a naïve RGB
    offset, this stays on the same perceptual hue line.
    """
    if amount < 0:
        raise ValueError("amount must be >= 0; use darken() to go the other way")
    return _shift_lightness(hex_or_rgb, +amount)


def darken(hex_or_rgb: str | tuple[int, int, int], amount: float = 0.1) -> str:
    """Return ``hex_or_rgb`` darkened by ``amount`` on the OKLCH L axis."""
    if amount < 0:
        raise ValueError("amount must be >= 0; use lighten() to go the other way")
    return _shift_lightness(hex_or_rgb, -amount)


# ── CVD simulation (Machado et al. 2009, severity 1.0) ─────────────────────

#: Map from CVD type to the 3×3 matrix applied in linear sRGB.
CVD_MATRICES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281,  0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501,  0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809,  0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}

#: Long-form CVD labels for mosaic / UI labelling. Their only consumer is
#: ``simulate_cvd.make_grid``, which draws them with ``PIL.ImageFont.load_default()``
#: — a small bundled bitmap-derived font whose glyph set does not include an
#: em dash (U+2014), which renders as a tofu box. A plain hyphen is used
#: instead so the mosaic labels are always legible without pulling in a
#: TrueType font dependency.
CVD_LABELS: dict[str, str] = {
    "protanopia":   "Protanopia - no L (red) cones",
    "deuteranopia": "Deuteranopia - no M (green) cones",
    "tritanopia":   "Tritanopia - no S (blue) cones",
}

#: Short CLI aliases (``prot`` / ``deut`` / ``trit``).
CVD_SHORTHAND: dict[str, str] = {
    "prot": "protanopia",
    "deut": "deuteranopia",
    "trit": "tritanopia",
}


def simulate_pixel(
    rgb: tuple[int, int, int],
    matrix: tuple[tuple[float, float, float], ...],
) -> tuple[int, int, int]:
    """Apply a CVD matrix to a single 8-bit sRGB pixel."""
    # The matrix works in linear light — sRGB-decode in, sRGB-encode out.
    r: float = srgb_to_linear(rgb[0])
    g: float = srgb_to_linear(rgb[1])
    b: float = srgb_to_linear(rgb[2])
    nr: float = matrix[0][0] * r + matrix[0][1] * g + matrix[0][2] * b
    ng: float = matrix[1][0] * r + matrix[1][1] * g + matrix[1][2] * b
    nb: float = matrix[2][0] * r + matrix[2][1] * g + matrix[2][2] * b
    return linear_to_srgb(nr), linear_to_srgb(ng), linear_to_srgb(nb)


# ── Palette (one canonical row per color, multiple semantic projections) ───

# In the source tree the CSVs live in references/; once installed they ship
# (collision-free) as the sibling package sprezzature_colors_references/,
# same pattern as sprezzature-figures' bundled fonts.
_REFERENCES_DIR: Path = next(
    (
        d
        for d in (
            Path(__file__).resolve().parent.parent / "references",
            Path(__file__).resolve().parent.parent / "sprezzature_colors_references",
        )
        if (d / "palette.csv").is_file()
    ),
    Path(__file__).resolve().parent.parent / "references",
)
_PALETTE_PATH: Path = _REFERENCES_DIR / "palette.csv"

#: The three palettes of https://deraison.ai/colors, the source of truth for
#: every colour in the suite. Same eleven names in each, same order. Each
#: ships as the site's own CSV, byte for byte (``palette-<theme>.csv``):
#: ``corporate`` is Apple's system colours (light mode, values of June 9,
#: 2025), ``academic`` is Okabe and Ito (2002) completed from the Colour
#: Universal Design (CUD) recommended set ver.4 (2018), ``print`` is checked
#: for offset on coated paper. ``palette.csv`` is the corporate one in the
#: column layout this module has always read; ``scripts/sync_palettes.py``
#: rewrites all four from the site.
THEMES: tuple[str, ...] = ("corporate", "academic", "print")

#: The eight hues; the three neutrals (Brown, Black, Gray) follow them.
SATURATED: tuple[str, ...] = (
    "Red", "Orange", "Yellow", "Green", "Turquoise", "Blue", "Purple", "Pink",
)

#: Cached palette rows. Each row is a dict keyed by the CSV header column.
_PALETTE_CACHE: list[dict[str, str]] | None = None
_THEME_CACHE: dict[str, list[dict[str, str]]] = {}


def _split_list(field: str) -> list[str]:
    """Split a comma-separated semantic field into trimmed non-empty tokens."""
    return [s.strip() for s in field.split(",") if s.strip()]


def load_palette() -> list[dict[str, str]]:
    """
    Load the canonical (corporate) palette CSV. Each row has columns:

    ``Hexcode``, ``Base``, ``LightHex``, ``Emotion``, ``Concepts``,
    ``PsychologyPositive``, ``PsychologyNegative``.

    Multi-valued semantic columns (``Concepts``, ``PsychologyPositive``,
    ``PsychologyNegative``) remain comma-separated strings in this raw view;
    the higher-level accessors split them.

    The rows are copies: a caller that edits one does not change what the
    next caller in the process reads.
    """
    global _PALETTE_CACHE
    if _PALETTE_CACHE is None:
        with _PALETTE_PATH.open(encoding="utf-8") as f:
            _PALETTE_CACHE = list(csv.DictReader(f))
    return [dict(row) for row in _PALETTE_CACHE]


def theme_rows(theme: str = "corporate") -> list[dict[str, str]]:
    """
    Load one palette of the site, as its CSV has it.

    Columns: ``Name``, ``Nom``, ``Hexcode``, ``LightHex``, ``Emotion``,
    ``Émotion``, ``Concepts``, ``Concepts (fr)``, ``Positive``, ``Positif``,
    ``Negative``, ``Négatif``, ``Brands``. Raises ``ValueError`` on a theme
    not in :data:`THEMES`. The rows are copies, as in :func:`load_palette`.
    """
    if theme not in THEMES:
        raise ValueError(f"Unknown theme: {theme!r}. Known: {list(THEMES)}")
    if theme not in _THEME_CACHE:
        with (_REFERENCES_DIR / f"palette-{theme}.csv").open(encoding="utf-8") as f:
            _THEME_CACHE[theme] = list(csv.DictReader(f))
    return [dict(row) for row in _THEME_CACHE[theme]]


def theme_palette(theme: str = "corporate") -> dict[str, str]:
    """
    Return the eight hues of a palette as ``{base_name: hex}``.

    Neutrals (Brown, Black, Gray) are left out, as in :func:`apple_palette`;
    :func:`theme_palette_rows` has all eleven.
    """
    return {r["Name"]: r["Hexcode"] for r in theme_rows(theme) if r["Name"] in SATURATED}


def theme_palette_rows(theme: str = "corporate") -> list[dict[str, str]]:
    """
    Return all eleven colours of a palette as ``Base`` / ``Hexcode`` /
    ``LightHex`` rows, the shape :func:`load_palette` rows have, so a
    consumer like ``palette_to_tailwind.py`` renders any theme alike.
    """
    return [
        {"Base": r["Name"], "Hexcode": r["Hexcode"], "LightHex": r["LightHex"]}
        for r in theme_rows(theme)
    ]


def apple_palette() -> dict[str, str]:
    """
    Return the base Apple-curated palette as ``{base_name: hex}``.

    Only the eight saturated Apple system colors; the neutrals (Brown, Black,
    Gray) are left out. For all named colors including neutrals, use
    :func:`palette_names`.
    """
    return {row["Base"]: row["Hexcode"] for row in load_palette() if row["Base"] in SATURATED}


def academic_palette() -> dict[str, str]:
    """
    Return the academic palette's eight hues as ``{base_name: hex}``.

    Okabe and Ito (2002), readable with colour blindness, with the red, the
    pink and the neutrals taken from the CUD recommended set ver.4 (2018), so
    no two names share a value. Same key set as :func:`apple_palette`, so a
    caller can pick either at runtime.
    """
    return theme_palette("academic")


def academic_palette_rows() -> list[dict[str, str]]:
    """Return the academic palette's eleven colours as ``Base`` / ``Hexcode`` / ``LightHex`` rows."""
    return theme_palette_rows("academic")


def print_palette() -> dict[str, str]:
    """Return the print palette's eight hues as ``{base_name: hex}``, checked for offset on coated paper."""
    return theme_palette("print")


def palette_names() -> list[str]:
    """Return every ``Base`` name in the palette, in CSV order."""
    return [row["Base"] for row in load_palette() if row["Base"]]


def name_to_hex(name: str) -> str:
    """Look up a base color name (case-insensitive). Raises ``KeyError`` if unknown."""
    key = name.strip().lower()
    for row in load_palette():
        if row["Base"].lower() == key:
            return row["Hexcode"]
    raise KeyError(f"Unknown color name: {name!r}. Known: {palette_names()}")


def name_to_rgb(name: str) -> tuple[int, int, int]:
    """Look up a base color name and return its 8-bit ``(R, G, B)`` tuple."""
    return parse_hex(name_to_hex(name))


def light_variant(name_or_hex: str) -> str | None:
    """
    Return the curated light tonal variant for an Apple base color, if any.

    ``name_or_hex`` may be a base name (``"Red"``) or a hex string
    (``"#FF383C"``). Returns ``None`` for colors without a curated light
    variant (neutrals, Brown, Pink in some sources). Use :func:`lighten`
    when you need an algorithmic shift instead.
    """
    s = name_or_hex.strip()
    is_hex = s.startswith("#") or (len(s) in (3, 6, 8) and all(c in "0123456789abcdefABCDEF" for c in s))
    if is_hex:
        try:
            target = "#" + _normalize_hex(s).upper()
        except ValueError:
            target = None
    else:
        target = None
    name_key = s.lower()
    for row in load_palette():
        match = (target is not None and row["Hexcode"].upper() == target) or row["Base"].lower() == name_key
        if match:
            return row["LightHex"] or None
    return None


def emotions() -> dict[str, str]:
    """Return the ``{emotion: hex}`` projection."""
    return {row["Emotion"]: row["Hexcode"] for row in load_palette() if row["Emotion"]}


def emotion_to_hex(emotion: str) -> str:
    """Look up the hex for an emotion. Raises ``KeyError`` if unknown."""
    table = emotions()
    key = emotion.strip().lower()
    for k, v in table.items():
        if k.lower() == key:
            return v
    raise KeyError(f"Unknown emotion: {emotion!r}. Known: {sorted(table.keys())}")


def concepts() -> list[tuple[list[str], str]]:
    """Return ``[(concept_keywords, hex), ...]`` for every palette row with concepts."""
    return [(_split_list(row["Concepts"]), row["Hexcode"]) for row in load_palette() if row["Concepts"]]


def concept_search(keyword: str) -> list[str]:
    """
    Return every hex whose concept keywords contain ``keyword`` (case-insensitive).

    A single concept row can attach to a single color; this returns all matches.
    """
    key = keyword.strip().lower()
    return [hex_ for keywords, hex_ in concepts() if any(key == k.lower() for k in keywords)]


def resolve_color(value: str) -> str:
    """
    A palette name or any CSS colour, as hex.

    The palette name wins: ``"Blue"`` is the house blue (#0088FF), not CSS
    blue (#0000FF). Anything else goes through :func:`parse_color` and comes
    back as ``#RRGGBB``, or ``#RRGGBBAA`` when translucent. The HTTP routes,
    the MCP tools and the command line all resolve a colour through this one
    function, so ``"Blue"`` means the same colour on every surface.

    Raises
    ------
    ValueError
        When ``value`` is neither a palette name nor a colour.
    """
    try:
        return name_to_hex(value)
    except KeyError:
        pass
    try:
        return color_to_hex(value)
    except ValueError:
        # The forms are named: ``lab()`` is CSS too, and "neither a CSS colour"
        # said the caller had mistyped one.
        raise ValueError(
            f"{value!r} is neither a palette name nor a colour read here: hex, rgb(), "
            "hsl(), hwb(), oklab(), oklch() or a CSS name"
        ) from None


def psychology_for(name_or_hex: str) -> dict[str, list[str]] | None:
    """
    Return ``{"positive": [...], "negative": [...]}`` for a color, or ``None``.

    Lookup is by base name (``"Red"``) or hex (``"#FF383C"``).
    """
    s = name_or_hex.strip()
    if s.startswith("#"):
        target = "#" + _normalize_hex(s).upper()
        rows = [r for r in load_palette() if r["Hexcode"].upper() == target]
    else:
        key = s.lower()
        rows = [r for r in load_palette() if r["Base"].lower() == key]
    if not rows:
        return None
    row = rows[0]
    pos = _split_list(row["PsychologyPositive"])
    neg = _split_list(row["PsychologyNegative"])
    if not pos and not neg:
        return None
    return {"positive": pos, "negative": neg}


# ── Ergonomic class wrapper ────────────────────────────────────────────────

class Color:
    """
    Small immutable wrapper around an 8-bit sRGB color with convenient views.

    >>> blue = Color("#0088FF")
    >>> blue.lighten(0.15).hex
    '#4CB9FF'
    >>> round(blue.contrast_with("#FFFFFF"), 2)
    3.52
    >>> blue.meets_wcag("#FFFFFF")
    False
    >>> blue.meets_wcag("#FFFFFF", size="large")
    True
    """

    __slots__ = ("_rgb",)

    def __init__(self, value: str | tuple[int, int, int] | Iterable[int]) -> None:
        """Build a Color from a CSS colour string or an ``(r, g, b)`` 0–255 triple.

        A translucent string keeps its RGB and loses its alpha: a Color is
        opaque. Flatten it first with :func:`flatten_alpha` to get the colour
        it paints over a given background.
        """
        if isinstance(value, str):
            r, g, b, _alpha = parse_color(value)
            self._rgb: tuple[int, int, int] = (r, g, b)
        else:
            r, g, b = (int(v) for v in value)
            if not all(0 <= v <= 255 for v in (r, g, b)):
                raise ValueError(f"RGB channels must be in [0, 255]; got ({r}, {g}, {b})")
            self._rgb = (r, g, b)

    @classmethod
    def from_name(cls, name: str) -> Color:
        """Build a Color from a curated palette base name (e.g. ``"Red"``, ``"Blue"``).

        Names are the ``Base`` column of the curated palette (case-insensitive),
        not the full CSS/X11 set; an unknown name raises ``KeyError``.
        """
        return cls(name_to_hex(name))

    @property
    def rgb(self) -> tuple[int, int, int]:
        """The ``(r, g, b)`` channels as integers in ``[0, 255]``."""
        return self._rgb

    @property
    def hex(self) -> str:
        """The colour as a ``#rrggbb`` hex string."""
        return rgb_to_hex(self._rgb)

    @property
    def linear(self) -> tuple[float, float, float]:
        """The colour in linear-light sRGB (each channel gamma-expanded)."""
        return tuple(srgb_to_linear(c) for c in self._rgb)  # type: ignore[return-value]

    @property
    def oklch(self) -> tuple[float, float, float]:
        """The colour as OKLCH ``(L, C, H)`` (perceptual lightness/chroma/hue)."""
        return oklab_to_oklch(linear_to_oklab(self.linear))

    def lighten(self, amount: float = 0.1) -> Color:
        """Return a copy lightened by ``amount`` on the OKLCH L axis."""
        return Color(lighten(self.hex, amount))

    def darken(self, amount: float = 0.1) -> Color:
        """Return a copy darkened by ``amount`` on the OKLCH L axis."""
        return Color(darken(self.hex, amount))

    def contrast_with(self, other: Color | str | tuple[int, int, int]) -> float:
        """WCAG contrast ratio (1–21) between this colour and ``other``."""
        other_c = other if isinstance(other, Color) else Color(other)
        return contrast_ratio(self.linear, other_c.linear)

    def meets_wcag(
        self,
        other: Color | str | tuple[int, int, int],
        level: str = "AA",
        size: str = "normal",
    ) -> bool:
        """True iff this colour on ``other`` meets the WCAG ``level`` at ``size``."""
        return meets_wcag(self.hex, other.hex if isinstance(other, Color) else other, level, size)

    def __repr__(self) -> str:
        """Unambiguous ``Color("#rrggbb")`` representation."""
        return f"Color({self.hex!r})"

    def __eq__(self, other: object) -> bool:
        """Two Colors are equal iff their RGB triples match."""
        return isinstance(other, Color) and other._rgb == self._rgb

    def __hash__(self) -> int:
        """Hash by RGB triple so Colors are usable as dict keys / in sets."""
        return hash(self._rgb)
