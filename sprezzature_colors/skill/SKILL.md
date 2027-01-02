---
name: sprezzature-colors
description: >-
  Colour tooling for vanilla-JS + Tailwind output, make and audit alike: WCAG
  contrast audit with OKLCH-neighbour fix suggestions, colour-vision-deficiency
  (protanopia / deuteranopia / tritanopia) simulation on screenshots, six
  accessibility levels of the palette, a curated Apple-inspired palette CSV
  with colour psychology, perceptual lighten / darken on the OKLCH L axis, and
  a Tailwind emitter that turns the CSV into a drop-in tailwind.config.js.
  Deterministic: no model, no network.
  Use it when a colour is being chosen, varied, judged or exported, in any
  context. Trigger phrases: "WCAG check", "contrast audit", "is my palette
  accessible", "colorblind preview", "CVD", "lighten this color", "OKLCH",
  "Apple palette", "palette to tailwind", "color-blind safe". Not this one
  when: the markup has structural defects rather than a colour question
  (sprezzature-accessibility), or the colours belong to a chart being drawn
  (sprezzature-figures). The exhaustive trigger catalogue is in
  `references/triggers.md`.
license: BSD-3-Clause
compatibility: >-
  Runtime: Claude.ai, Claude Code, OpenCode. Python 3.10+; one
  `pip install sprezzature-colors` brings everything (click, Pillow, FastAPI,
  uvicorn, fastapi-mcp). The colour arithmetic is standard library only.
  No network or model required at any point.
metadata:
  author: Warith HARCHAOUI
  version: 1.9.1
---

> The deterministic tools below ship as the standalone package [`sprezzature-colors`](https://github.com/warith-harchaoui/sprezzature-colors) (`pip install sprezzature-colors`), invoked as `sprezzature-colors …` (also spelled `make-colors`) or one command per tool. This skill ships inside that package, at `sprezzature_colors/skill/`: `sprezzature-colors-skill` says whether the copy an agent reads is in step with the installed package, and `sprezzature-colors-skill --install` copies it into `~/.claude/skills` (`--agent opencode` for `~/.opencode/skills`).

## Five surfaces

| Surface | Entry point |
|---|---|
| Library | `import sprezzature_colors as sc` |
| Command line | `sprezzature-colors <tool>` (click front door: the tools `contrast`, `cvd`, `series`, `levels`, `palette-to-tailwind`; the colour questions `check`, `simulate`, `adjust`, `palette`, `psychology`, `concepts`; then `tools`, `skill`), or `sprezzature-colors-contrast`, `-cvd`, `-series`, `-levels`, `-palette-to-tailwind` |
| HTTP (HyperText Transfer Protocol, the language a browser and a server speak each time a page loads) API (application programming interface, the requests one program can send another, such as render this chart) | `uvicorn sprezzature_colors.api:app`, or `docker compose up` in the package repository |
| MCP (Model Context Protocol, the protocol through which AI agents call tools in English) server | `sprezzature-colors-mcp` (default `127.0.0.1:8000`, endpoint `/mcp`) |
| Skill | this file, shipped in the package at `sprezzature_colors/skill/` (`sprezzature_colors.skill_path()`); `sprezzature-colors-skill [--install] [--agent claude\|opencode] [--path]`, or `sprezzature-colors skill` |

The MCP tools are the routes' `operation_id`s: `health`, `get_palette`, `check_contrast`, `simulate_color_blindness`, `adjust_lightness`, `get_color_psychology`, `search_concepts`, `audit_palette`, `apply_accessibility_level`, `export_tailwind`, `check_series_colors`, `simulate_image_color_blindness` (image in base64, at most 12 megapixels). Every capability is on every surface, with the same defaults. Wherever a colour is taken, any CSS colour is read (hex including `#RGBA`, `rgb()`, `hsl()`, `hwb()`, `oklab()`, `oklch()`, the CSS names, `transparent`) as well as a palette name. The palette name wins: `"Blue"` is the house blue #0088FF, `"red"` the house red #FF383C, on every surface. `lab()`, `lch()` and `color()` are refused.

# sprezzature-colors — color audit, curation, and perceptual transforms

## Audience and positioning

Solo developers and small teams who:

- Need a **pre-commit gate** that fails fast on contrast regressions.
- Want a curated starter palette rather than picking colors at random.
- Want CVD (colour-vision deficiency, the medical name for colour blindness: red and green that look alike, for instance) review without a browser extension or a SaaS (software as a service, a tool rented by subscription and used in the browser).
- Need perceptual color shifts (lighten / darken) for
  generating tints and shades, not the naïve RGB (red, green, blue: the three channels a screen mixes) offsets that wash
  saturated hues into pastels.

This skill is **not** a substitute for designer judgment. The
auto-fix from `sprezzature-colors-contrast --fix` is a *starting point*: it walks
the OKLCH (a way of numbering colours by lightness, chroma and hue, built so that equal steps look equally different to the eye) lightness axis to find the nearest accessible neighbour, but
it can't tell you whether the resulting tonal hierarchy still matches
your brand. Loop a designer in for the final call.

## Honest framing of what each tool covers

| Tool | Catches | Misses |
|---|---|---|
| `sprezzature-colors-contrast` | WCAG (Web Content Accessibility Guidelines, the international rules a web page must follow to be usable by people with disabilities) ratio violations on (label × surface) pairs; suggests nearest OKLCH-neighbour fix | does not verify brand identity or tonal hierarchy. The fix is a hint, not a final decision. |
| `sprezzature-colors-cvd` | how a surface looks to a protanope / deuteranope / tritanope (MACHADO et al. 2009 matrices, full severity), plus an optional grayscale render. Catches red/green pairing before ship. | does not test motion sensitivity, low-vision blur, or contrast sensitivity beyond color. |
| `sprezzature-colors-series` | the colours of a chart's series compared two by two (CIEDE2000), in normal vision and under each deficiency; names the pairs that merge | says nothing of labels, dashes or shapes, which separate two series when their colours do not. |
| `sprezzature-colors-levels` | the palette remapped to `universal`, `high-contrast` (7:1), `monochrome`, `deuteranopia`, `protanopia` or `tritanopia`, keeping every colour name | a level is an option for a known need, not a replacement for an accessible default. |
| `_colors.py` | shared primitives: sRGB ↔ linear, hex parsing, alpha compositing, WCAG luminance / contrast, OKLab / OKLCH (Björn OTTOSSON), CVD matrices, perceptual `lighten` / `darken`, palette and psychology accessors | not a full-blown color library — no CMYK (cyan, magenta, yellow, black: the four inks of a printing press), no Lab D50, no gamut mapping beyond the OKLCH L axis search. |

## Decision tree

| Trigger | Tool | Run |
|---|---|---|
| "contrast audit" / "WCAG ratio" / "is my palette accessible" | `sprezzature-colors-contrast`; MCP `check_contrast` for single pairs | `sprezzature-colors-contrast [--palette p.json] [--target 4.5\|7\|3] [--fix] [--json]`, where `--json` prints one envelope `{ok, data, error}`; HTTP `POST /v1/audit`, MCP `audit_palette`. `--target` runs from 1 to 21. Walks the (label, surface) pairs that co-occur in a rendered theme (`--all-pairs` for the full cross-product), suggests OKLCH-neighbour fix. Exit 0 all pass, 1 a pair fails, 2 nothing could be checked (no key matched `label-` / `brand-` against `surface-`, or the palette is unreadable). |
| "color blind preview" / "CVD check" / "how does this look to a deuteranope" | `sprezzature-colors-cvd`; MCP `simulate_image_color_blindness` for an image, `simulate_color_blindness` for colours | `sprezzature-colors-cvd <image> [--types prot,deut,trit] [--grid] [--grayscale] [--out PATH]`. Renders protanopia / deuteranopia / tritanopia, one `<stem>-<type>.png` each (always PNG, whatever the source's extension). |
| "are these series colour-blind safe" / "can a deuteranope tell these lines apart" / "check my chart colours" | `sprezzature-colors-series`; MCP `check_series_colors` | `sprezzature-colors-series NAME=COLOUR … [--theme corporate\|academic\|print] [--all] [--json]`. Exit 1 when a pair merges. Run it on the colours of every chart with two series or more. |
| "high-contrast palette" / "a palette for deuteranopes" / "monochrome version" | `sprezzature-colors-levels`; MCP `apply_accessibility_level` | `sprezzature-colors-levels --level <level> [--theme corporate\|academic\|print] [--csv palette.csv] [--bg COLOUR]`. Prints name, hex and contrast against `--bg` (white by default) per colour. On a dark background the marks move lighter. |
| "what's the hex for Red" / "give me an emotion color" / "Apple palette" | library accessors; MCP `get_palette`, `search_concepts`, `get_color_psychology` | `import sprezzature_colors as sc`, then `sc.name_to_hex`, `sc.emotion_to_hex`, `sc.concept_search`, `sc.psychology_for`, `sc.apple_palette` |
| "lighten this color" / "darken" / "tint" / "shade" | `sc.lighten` / `sc.darken`; MCP `adjust_lightness` | OKLCH L-axis shift; hue and chroma preserved (unlike a naïve RGB offset). |
| "palette to tailwind" / "regenerate brand tokens" / "wire palette.csv into my Tailwind config" | `sprezzature-colors-palette-to-tailwind`; MCP `export_tailwind` | `sprezzature-colors-palette-to-tailwind [--emit theme\|config] [--with-dark] [--include-neutrals] [--theme corporate\|academic\|print] [--out tailwind.config.js]`. `--theme academic` emits the colour-blind-safe set, `--theme print` the one checked for offset printing. Emits the canonical `brand: { ... }` block (or a complete config) from `references/palette-<theme>.csv`. Single source of truth for brand colors across every sprezzature-* consumer. |

## The unified palette

The source of truth for every colour in the suite is
[deraison.ai/colors](https://deraison.ai/en/colors): three palettes with the
same eleven names (Red, Orange, Yellow, Green, Turquoise, Blue, Purple, Pink,
Brown, Black, Gray), shipped as the site's own files:

| Theme | File | What it is |
|---|---|---|
| `corporate` | `references/palette-corporate.csv` | Apple's system colours, light mode, values of June 9, 2025 |
| `academic` | `references/palette-academic.csv` | Okabe and Ito (2002), readable with colour blindness, completed from the Colour Universal Design (CUD) recommended set ver.4 |
| `print` | `references/palette-print.csv` | checked for offset printing on coated paper |

Each row carries the hex, a light tint (`LightHex`), the emotion, concepts,
positive and negative psychology, in English and French. `references/palette.csv`
is the corporate one in a compact layout:

| Hex | Base | Emotion | Concepts | Psychology (+) | Psychology (−) |
|---|---|---|---|---|---|
| #FF383C | Red | Anger | Excitement, Youthful, Bold | Power, Passion, Energy… | Anger, Danger, Warning… |
| #FF8D28 | Orange | Surprise | Friendly, Cheerful, Confidence | Courage, Confidence… | Deprivation, Frustration… |
| … | … | … | … | … | … |

A maintainer script in the repository, `sync_palettes.py`, copies the three
files from the site again when it changes. Never edit a hex here by hand: change the site, then sync.

The same hex can serve multiple semantics: `#FF383C`, for example, is *Red* (base), *Anger* (emotion), and carries both
"Excitement" (concept) and "Power" (psychology positive). A single source
of truth keeps these projections consistent.

Accessors, re-exported by the package:

```python
from sprezzature_colors import (
    apple_palette,         # {"Red": "#FF383C", "Orange": "#FF8D28", ...}
    academic_palette,      # {"Red": "#E73121", "Orange": "#E69F00", ...}
    print_palette,         # {"Red": "#EE454C", "Orange": "#F88D38", ...}
    theme_palette_rows,    # "print" → [{"Base", "Hexcode", "LightHex"}, ...] (11 rows)
    name_to_hex,           # "Red"     → "#FF383C"
    name_to_rgb,           # "Red"     → (255, 56, 60)
    light_variant,         # "Red"     → "#FFD7D8" (curated)
    emotion_to_hex,        # "Anger"   → "#FF383C"
    concept_search,        # "Bold"    → ["#FF383C"]
    psychology_for,        # "Red"     → {"positive": [...], "negative": [...]}
)
```

## Perceptual lighten / darken

The classical "add 70 to each RGB channel" approach washes saturated
hues into pastels and shifts apparent hue. `_colors.lighten` and
`_colors.darken` shift the OKLCH **L** axis instead, keeping chroma
and hue intact:

```python
from sprezzature_colors import lighten, darken
from sprezzature_colors_scripts._colors import Color  # not re-exported

lighten("#0088FF", 0.15)   # "#4CB9FF": same hue, lighter
darken("#FFCC00", 0.10)    # "#DEAB00": same hue, darker

# Or via the Color class
brand = Color("#0088FF")
brand.contrast_with("#FFFFFF")                          # 3.52
brand.meets_wcag("#FFFFFF", level="AA", size="normal")  # False: needs 4.5
brand.meets_wcag("#FFFFFF", level="AA", size="large")   # True
```

## Two modes: make and audit

This skill covers both sides of color: one make-side
emitter, two audit-side gates, all backed by the same CSV (comma-separated values, a table saved as plain text, one row per line with the cells separated by commas: what a spreadsheet exports) file.

| Mode | Tool | Purpose |
|---|---|---|
| **Make** — emit Tailwind config from the curated palette | `sprezzature-colors-palette-to-tailwind` | Render one palette (`--theme`) as a `theme.extend.colors` block (default) or a complete `tailwind.config.js`. |
| **Audit** — gate before ship | `sprezzature-colors-contrast`, `sprezzature-colors-series`, `sprezzature-colors-cvd` | WCAG ratio audit with **suggest-only** OKLCH-neighbour fix; CVD simulation (protanopia / deuteranopia / tritanopia). |

**Note on `--fix` semantics.** Other sprezzature-* auditors (`sprezzature-ux-laws-audit --fix`, `sprezzature-accessibility-lint --fix`, `sprezzature-publish-lint --fix`) apply mechanical edits in place: adding `min-h-11`, stripping redundant ARIA (Accessible Rich Internet Applications, HTML attributes that tell a screen reader what an element is, such as role="dialog") attributes, chunking digits. `sprezzature-colors-contrast --fix` is intentionally **suggest-only** because changing a brand hex is a design decision, not a mechanical repair. The script proposes the nearest accessible OKLCH neighbour for each failing pair; a human reviews and applies. This asymmetry is by design; do not "harmonise" it without a designer in the loop.

The two halves agree on the source of truth; see the next section.

## Curated default — user colors win

The three palettes carry an **opinionated default** (eight hues plus three
neutrals, the same names in each; corporate unless the context is a
scientific figure, academic, or a printed one, print) chosen for
balanced contrast, semantic projections that already exist (emotion,
concepts, psychology), and OKLCH-derivable light/dark neighbours.

**The default applies only when the user has not supplied colors.**
Mirror of the three-Roboto rule in `sprezzature-ui/SKILL.md`:

- **Generation, no user palette specified:** use the CSV's curated
  set — `sprezzature-colors-palette-to-tailwind` is the make-side primary.
- **User names colors or supplies a palette** ("our brand is
  #8B5CF6", "we already have a tailwind.config.js with our
  tokens"): use theirs. Do not propose the CSV swap.
- **Audit mode (existing project with established colors):** respect
  the existing tokens; do not refactor the palette to the CSV
  unless the user specifically asks. `sprezzature-colors-contrast` should
  flag contrast failures against the user's palette, not against
  ours.

The carve-out exists so the skill is useful to the dataviz / startup /
internal-tools shipper who has zero palette opinion (the CSV gives
them a defensible starting point) **and** to the brand-conscious
team that already owns a palette (the auditor still works, the
emitter is just unused).

## Single source of truth — make ↔ audit loop

`references/palette-<theme>.csv`, copied from deraison.ai/colors, is the
**one canonical place** brand hexes live in the sprezzature-* ecosystem when
the curated default is in play:

- **Audit:** `sprezzature-colors-contrast` walks the (label × surface) pairs that
  co-occur in a rendered theme by default (`--all-pairs` for the full
  cross-product) and emits an OKLCH-neighbour fix when contrast fails.
  Without `--palette` it reads `DEFAULT_PALETTE` in `audit_contrast.py`, not
  the CSV: a hand copy of the CSV's brand hexes (a test holds the two
  together) plus the `dark`, `label-` and `surface-` tokens the CSV has no
  column for.
- **Make:** `sprezzature-colors-palette-to-tailwind` emits the same hexes as a
  Tailwind `theme.extend.colors` block (or a complete
  `tailwind.config.js`). The block in
  `sprezzature-ui/references/stack-tailwind.md` is written by hand and
  does not match this output: it carries Apple's own `dark` hexes, which
  the CSV has no column for (`--with-dark` derives them on the OKLCH L
  axis instead), and it predates the CSV's correction of the Turquoise
  `light` tint. When the two disagree, the CSV wins.

For a UI (user interface, the screens, buttons and forms a person uses) deliverable end-to-end:

```bash
# Generate the Tailwind config from the canonical palette.
sprezzature-colors-palette-to-tailwind \
    --emit config --with-dark --out tailwind.config.js

# Then audit the resulting palette.
sprezzature-colors-contrast --palette palette.json --fix  # WCAG ratios; palette.json holds your label-/brand-/surface- tokens
sprezzature-colors-series Sales=#0072B2 Costs=#E69F00      # do two series merge for a colour-blind reader?
sprezzature-colors-cvd screenshot.png --grid              # CVD pass
sprezzature-accessibility-lint public/                    # static a11y gate
```

Pair with a runtime audit (axe-core / Pa11y / Lighthouse) before shipping.

## When NOT to use this skill

- You need a full-featured design-token pipeline (Style Dictionary / Theo /
  Tokens Studio): use those; this skill is a deterministic gate, not a
  pipeline.
- You need print color (CMYK, Pantone matching): out of scope.
- You need a designer-grade palette redesign. `sprezzature-colors-contrast --fix`
  is a hint, not a final decision. Loop a designer in.
- You need automatic theming (light/dark generation from a single hue).
  The perceptual primitives are here, but a thoughtful theme is a design
  decision, not an algorithmic one.

## References

- `references/contrast-audit.md` — WCAG contrast audit and OKLCH-neighbour fix suggester.
- `references/cvd-simulation.md` — Color-blindness simulator (protanopia / deuteranopia / tritanopia).
- `references/accessibility-levels.md` — Design for the greyscale worst case by default, offer stronger and deficiency-specific levels on top; the literature and what this project does.
- `references/triggers.md` — The exhaustive trigger catalogue.
- `references/palette-corporate.csv`, `palette-academic.csv`, `palette-print.csv` — The three palettes of deraison.ai/colors, the site's own files.
- `references/palette.csv` — The corporate palette in a compact layout, with semantic projections.

## Scripts

Shipped by the standalone [`sprezzature-colors`](https://github.com/warith-harchaoui/sprezzature-colors)
package (`pip install sprezzature-colors`, which includes Pillow for the CVD
renderer). Each entry below is a console script the package registers, and a
sub-command of the `sprezzature-colors` front door.

| Script | Install | Purpose |
|---|---|---|
| `audit_contrast.py` → `sprezzature-colors-contrast` | click (base install) | WCAG contrast audit + OKLCH-neighbour fix suggester. Hint to designer, not final decision. |
| `simulate_cvd.py` → `sprezzature-colors-cvd` | click + Pillow (base install) | Protanopia / deuteranopia / tritanopia rendering (MACHADO matrices), optional grayscale. |
| `series_pairs.py` → `sprezzature-colors-series` | click (base install) | Every pair of series colours in four visions, CIEDE2000 (`_difference.py`), exit 1 on a merged pair. |
| `accessibility_levels.py` → `sprezzature-colors-levels` | click (base install) | The palette at one of six accessibility levels, same names. |
| `_colors.py` | stdlib only | Shared color primitives: sRGB ↔ linear, hex ↔ RGB, OKLab / OKLCH, WCAG, CVD matrices, perceptual lighten / darken, palette accessors, `Color` class. Internal helper; not invoked directly via the CLI (command-line interface, a program you run by typing a command in a terminal) router. |
| `palette_to_tailwind.py` → `sprezzature-colors-palette-to-tailwind` | click (base install) | Render `references/palette.csv` as a Tailwind v3+ `theme.extend.colors` block (`--emit theme`, default) or a complete `tailwind.config.js` (`--emit config`). Optional `--with-dark` for OKLCH-derived dark-mode variants; `--include-neutrals` opts in to Brown / Black / Gray. The make-side counterpart to `sprezzature-colors-contrast`: closes the CSV → emitted-config loop so brand tokens cannot drift. |

## Companion skills

| You also need… | Install |
|---|---|
| Static HTML a11y lint | `sprezzature-accessibility` |
| AI alt text via local Ollama vision | `sprezzature-accessibility` |
| Local WebVTT / SRT (SubRip, the most common subtitle file: numbered captions, each with a start and end time) captions via whisper.cpp | `sprezzature-audio` |
| Vanilla-JS + Tailwind UI generation | `sprezzature-ui` |
| Wrap a CLI in a GUI (graphical user interface, windows, buttons and forms you click instead of typing commands) | `sprezzature-cli-gui` |
| Markdown → website + meta + favicons + indexes | `sprezzature-publish` |
