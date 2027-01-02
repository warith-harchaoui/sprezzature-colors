"""
sprezzature_colors: color accessibility and palette tooling.

Three checks a design should pass before it ships: enough contrast between
text and its background (an audit against the WCAG standard, short for the
Web Content Accessibility Guidelines, the reference rules for accessible
web content), a design that still reads correctly for a color-blind viewer
(color vision deficiency simulation), and one shared source of brand
colors instead of every project hand-copying hex codes (Tailwind CSS
palette export).

Four ways in, one implementation
--------------------------------
Everything below is re-exported from ``sprezzature_colors_scripts._colors``,
which stays the single real implementation. Nothing here is a second copy;
this module exists so the library reads like a library:

``import sprezzature_colors as sc``
    The functions, directly. This module.
``sprezzature-colors`` and ``sprezzature-colors-contrast`` and friends
    The command lines: one click front door, and one command per tool.
``sprezzature_colors.api``
    The same tools over HTTP (FastAPI), part of the base install.
``sprezzature_colors.mcp``
    The same HTTP routes as MCP tools, for an AI assistant, also in the
    base install.

Usage example
-------------
>>> import sprezzature_colors as sc
>>> round(sc.contrast_ratio_hex("#000000", "#ffffff"), 1)
21.0
>>> sc.meets_wcag("#595959", "#ffffff")
True
>>> sc.darken("#2563eb", 0.2)[:1]
'#'

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""
from __future__ import annotations

from typing import Any

from sprezzature_colors_scripts._colors import (
    CSS_NAMED_COLORS,
    CVD_LABELS,
    CVD_MATRICES,
    CVD_SHORTHAND,
    THEMES,
    WCAG_THRESHOLDS,
    Color,
    academic_palette,
    academic_palette_rows,
    apple_palette,
    color_to_hex,
    composite_over,
    concept_search,
    concepts,
    contrast_ratio,
    contrast_ratio_hex,
    darken,
    emotion_to_hex,
    emotions,
    flatten_alpha,
    light_variant,
    lighten,
    linear_to_oklab,
    linear_to_srgb,
    load_palette,
    meets_wcag,
    name_to_hex,
    name_to_rgb,
    oklab_to_linear,
    oklab_to_oklch,
    oklch_to_oklab,
    palette_names,
    parse_color,
    parse_hex,
    parse_hex_linear,
    parse_hex_rgba,
    print_palette,
    psychology_for,
    relative_luminance,
    resolve_color,
    rgb_to_hex,
    simulate_pixel,
    srgb_to_linear,
    theme_palette,
    theme_palette_rows,
    theme_rows,
    to_hex,
)

__version__ = "1.7.0"
__author__ = "Warith HARCHAOUI"
__email__ = "warithmetics@deraison.ai"

#: The public surface, grouped the way the documentation presents it:
#: contrast and WCAG, color spaces, palette lookup, and color psychology.
from sprezzature_colors._skill import skill_path  # noqa: E402

#: The tools, as functions. Each lives in its command's module, which
#: imports click (and Pillow for the image one); they load on first use so
#: that ``import sprezzature_colors`` stays the standard-library arithmetic.
_LAZY: dict[str, tuple[str, str]] = {
    "audit_palette": ("audit_contrast", "audit"),
    "normalize_palette": ("audit_contrast", "normalize_palette"),
    "adjust_for_contrast": ("audit_contrast", "adjust_for_contrast"),
    "DEFAULT_PALETTE": ("audit_contrast", "DEFAULT_PALETTE"),
    "apply_level": ("accessibility_levels", "apply_level"),
    "LEVELS": ("accessibility_levels", "LEVELS"),
    "render_brand_block": ("palette_to_tailwind", "render_brand_block"),
    "render_full_config": ("palette_to_tailwind", "render_full_config"),
    "simulate_image": ("simulate_cvd", "simulate_image"),
    "grayscale_image": ("simulate_cvd", "grayscale_image"),
    "make_grid": ("simulate_cvd", "make_grid"),
    "flatten_to_rgb": ("simulate_cvd", "flatten_to_rgb"),
    "color_difference": ("_difference", "color_difference"),
    "compare_series": ("series_pairs", "read_pairs"),
}


def __getattr__(name: str) -> Any:
    """Load one of the tool functions in :data:`_LAZY` on first access."""
    if name in _LAZY:
        import importlib

        module_name, attr = _LAZY[name]
        value = getattr(importlib.import_module(f"sprezzature_colors_scripts.{module_name}"), attr)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "skill_path",
    # the tools, as functions (loaded on first use)
    "color_difference",
    "compare_series",
    "audit_palette",
    "normalize_palette",
    "adjust_for_contrast",
    "DEFAULT_PALETTE",
    "apply_level",
    "LEVELS",
    "render_brand_block",
    "render_full_config",
    "simulate_image",
    "grayscale_image",
    "make_grid",
    "flatten_to_rgb",
    # contrast and WCAG
    "contrast_ratio",
    "contrast_ratio_hex",
    "meets_wcag",
    "relative_luminance",
    "WCAG_THRESHOLDS",
    # parsing, compositing, and hex
    "parse_color",
    "color_to_hex",
    "resolve_color",
    "CSS_NAMED_COLORS",
    "Color",
    "parse_hex",
    "parse_hex_linear",
    "parse_hex_rgba",
    "composite_over",
    "flatten_alpha",
    "rgb_to_hex",
    "to_hex",
    "srgb_to_linear",
    "linear_to_srgb",
    # perceptual color spaces
    "linear_to_oklab",
    "oklab_to_linear",
    "oklab_to_oklch",
    "oklch_to_oklab",
    "lighten",
    "darken",
    # palettes
    "load_palette",
    "palette_names",
    "name_to_hex",
    "name_to_rgb",
    "light_variant",
    "apple_palette",
    "academic_palette",
    "academic_palette_rows",
    "print_palette",
    "THEMES",
    "theme_rows",
    "theme_palette",
    "theme_palette_rows",
    # color vision deficiency
    "simulate_pixel",
    "CVD_MATRICES",
    "CVD_LABELS",
    "CVD_SHORTHAND",
    # color psychology
    "emotions",
    "emotion_to_hex",
    "concepts",
    "concept_search",
    "psychology_for",
    # metadata
    "__version__",
]
