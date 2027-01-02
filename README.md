# sprezzature-colors

Color accessibility and palette tooling for the [sprezzature](https://sprezzature.ai/) stack: contrast measured against WCAG (Web Content Accessibility Guidelines, the international rulebook that says, for example, how dark text must be against its background), colors adjusted in OKLCH (OK Lightness Chroma Hue, a color model in which raising lightness by 0.1 looks like the same brightening whatever the hue).

Drop a [⭐️](https://github.com/warith-harchaoui/sprezzature-colors) on GitHub if my help deserves it.

## How it works

![Flow diagram. At the top, a palette or an image feeds two lanes. The left lane audits: it composites any translucent colour, measures the WCAG contrast ratio of every pair, and simulates the three colour-vision deficiencies, returning a pass or fail per pair. The right lane makes: it holds hue and saturation fixed, walks the OKLCH lightness axis, and levels the whole palette, returning the nearest passing colour and a Tailwind configuration. Both meet in one outcome, a palette that survives a cheap screen, bright sunlight and a grayscale printer.](https://raw.githubusercontent.com/warith-harchaoui/sprezzature-colors/main/assets/how-it-works.svg)

## What problem this solves

Take a button with light-gray text on a white background. To most people it reads fine. To someone with low vision, or in bright sunlight on a phone screen, the same button can be unreadable: the text and the background are too close in brightness for the eye to separate them. The same gap shows up when a chart uses red for "down" and green for "up": about 1 man in 12 has a form of color vision deficiency (CVD, the inability to tell certain hues apart, most often red from green) and sees both bars as the same color.

This package gives deterministic tools that catch these gaps before a design ships, rather than relying on someone happening to notice:

- **Contrast auditing.** Checks the (text, background) color pairs of a palette against the thresholds of the Web Content Accessibility Guidelines (WCAG, the standard body of rules for making web content usable by people with disabilities), and suggests a fix that stays visually close to the original color.
- **Color-blindness simulation.** Renders an image the way a person with protanopia, deuteranopia, or tritanopia (the three forms of red, green and blue color blindness) would see it, plus an optional grayscale version.
- **Series check.** Compares the colors of a chart's series two by two, as a reader with each deficiency sees them. It names the pairs that merge.
- **Accessibility levels.** Remaps the house palette to one of six levels (universal, high-contrast, monochrome, and one per deficiency) while keeping every color's name.
- **Tailwind palette export.** Writes the project's approved brand colors as a ready-to-use configuration block for Tailwind CSS (Cascading Style Sheets, the rules that set a web page's colors, fonts and spacing, such as "every heading in blue"), so every project in the stack draws from the same source instead of each one hand-copying hex codes.

The color arithmetic is written on the Python standard library. Pillow, a Python imaging library, reads and writes the image files of the simulation. Nothing here calls out to the network or an AI model.

---

## Install

```bash
pip install sprezzature-colors
```

That one line installs everything: the tools, the command line (click), the image simulation (Pillow), the HTTP (HyperText Transfer Protocol, the request-and-reply exchange a browser makes each time it loads a page) API (Application Programming Interface, web addresses another program sends a request to and gets an answer from, served by FastAPI and uvicorn) and the MCP (Model Context Protocol, the protocol through which AI agents call tools in English) server (fastapi-mcp). There is no feature extra. The only extra is `[dev]`, the test toolchain (pytest, ruff, mypy), for a source checkout:

```bash
git clone https://github.com/warith-harchaoui/sprezzature-colors
cd sprezzature-colors
pip install -e ".[dev]"
```

## Five surfaces

| Surface | Entry point |
|---|---|
| Library | `import sprezzature_colors as sc` |
| Command line | `sprezzature-colors` (also `make-colors`), and one command per tool |
| HTTP API | `uvicorn sprezzature_colors.api:app`, or `docker compose up` (which serves the MCP endpoint too) |
| MCP server | `sprezzature-colors-mcp` |
| Skill | `sprezzature_colors/skill/` (`SKILL.md` and its references), shipped inside the package; `sprezzature-colors-skill --install` puts it where the agent reads |

The fifth surface is the skill: the folder an agent such as Claude Code or OpenCode reads to know when to reach for these tools and which command to run. It ships in the wheel, so `pip install` carries all five surfaces. [TRIGGERS.md](https://github.com/warith-harchaoui/sprezzature-colors/blob/main/TRIGGERS.md) says which tool answers which request, on every surface.

---

## Command line

### One front door, two spellings

```bash
sprezzature-colors --help             # the tools, with what each does
sprezzature-colors tools              # which tools can run on this machine
sprezzature-colors contrast --fix     # run a tool through the front door
make-colors contrast --fix            # the same command, historical name
sprezzature-colors skill              # is the installed skill in step with this package?
```

`make-colors` and `sprezzature-colors` resolve to the same click group, so they cannot drift. Its sub-commands are the tools `contrast`, `cvd`, `series`, `levels` and `palette-to-tailwind`; the questions on one or two colors `check`, `simulate`, `adjust`, `palette`, `psychology` and `concepts`, which answer what the HTTP routes and MCP tools of the same name answer; and `tools` and `skill`. The group answers `-V` / `--version`, and prints shell-completion lines for bash and zsh at the end of `--help`.

Each tool is also its own command, which is what a script or a pre-commit hook should call:

| Command | Tool |
|---|---|
| `sprezzature-colors-contrast` | WCAG contrast audit of a palette |
| `sprezzature-colors-cvd` | Color-blindness simulation of an image |
| `sprezzature-colors-series` | Pairs of series colors a color-blind reader merges |
| `sprezzature-colors-levels` | Palette remapped to an accessibility level |
| `sprezzature-colors-palette-to-tailwind` | Palette exported as Tailwind configuration |

These commands parse their own flags; the front door hands every argument after the sub-command name to them unchanged. From a source checkout the same tools run as `python scripts/audit_contrast.py --fix`, one file per command.

### The skill

```bash
sprezzature-colors-skill                         # report: is the installed copy in step?
sprezzature-colors-skill --install               # copy it into ~/.claude/skills/sprezzature-colors
sprezzature-colors-skill --install --agent opencode   # ~/.opencode/skills instead
sprezzature-colors-skill --path                  # where pip put it
```

`sprezzature-colors skill` is the same command through the front door. By default it only reports, and exits 0 whether or not the copies differ. `--install` writes under your home directory; a previous copy is moved aside to `~/.claude/skills-superseded/`, outside the skills folder, so the agent does not read it as a second skill. From Python, `sprezzature_colors.skill_path()` returns the folder.

---

## Quick start

### Contrast audit

```bash
sprezzature-colors-contrast --fix
# Target ratio: 4.5
#
#   ✗             brand-blue  on         surface-primary   ratio 3.52
#       → suggest #0071E6  (ratio 4.66)
#   ✓             brand-blue  on    surface-primary-dark   ratio 5.97
#   ...
# 37 pass, 19 fail.
```

"Ratio" here is the WCAG contrast ratio: a number from 1 (identical brightness, unreadable) to 21 (pure black on pure white). 4.5 is the WCAG threshold for normal body text. Without `--palette`, the audit reads its built-in default palette. `--target` runs from 1 to 21; a value outside that range exits 2. The exit code is 0 when every checked pair passes, 1 when a pair fails, and 2 when nothing could be checked: no pair in the palette, or a palette it cannot read.

By default only pairs that can appear together in a rendered theme are checked: light labels on light surfaces, dark labels on dark surfaces, brand accents on every surface. `--all-pairs` checks the full cross-product. Roles are recognised by prefix: `label-` and `brand-` are foregrounds (except `-light` tints), `surface-` is a background, and every other key is ignored.

With a custom palette in JSON (JavaScript Object Notation, a text format in which programs store data as named fields, like {"name": "Ada"}):

```bash
sprezzature-colors-contrast --palette my-palette.json --target 7 --fix
sprezzature-colors-contrast --palette my-palette.json --json
```

`--json` prints one envelope, `{"ok": true, "data": <report>, "error": null}`. Its
`ok` stays true when a pair fails, since the audit did its job; the exit code says 1.
A palette it cannot read prints `"ok": false` with the error, one `Error:` line on
stderr, then exits 2. `--format json` is refused since 1.6.0. The single-colour
questions of `sprezzature-colors` (`check`, `palette` and the others) take `--json` too.

### Color-blindness simulation

```bash
# Three sibling files: hero-protanopia.png, hero-deuteranopia.png, hero-tritanopia.png
sprezzature-colors-cvd hero.png

# Every file written is a PNG and named .png, whatever the source: hero.jpg gives hero-protanopia.png
sprezzature-colors-cvd hero.jpg

# One mosaic for design review: the original and each simulation, two per row
sprezzature-colors-cvd hero.png --grid --out hero-cvd-grid.png

# Only deuteranopia, plus a grayscale version
sprezzature-colors-cvd hero.png --types deut --grayscale
```

`--types` takes full names or the shorthands `prot`, `deut` and `trit`, comma-separated. In per-type mode `--out` is a directory; with `--grid` it is a file. Missing directories are created.

### Series of a chart

```bash
# Name the series, or give bare colors and palette names
sprezzature-colors-series Sales=#D9534F Costs=#8A8A00
sprezzature-colors-series '#0072B2' Orange '#009E73'

# The eight hues of a palette, as JSON
sprezzature-colors-series --theme academic --json
```

```text
CIEDE2000, threshold 9

  ✗ merged  Sales / Costs: 46.9 in normal vision, 7.0 with deuteranopia

0 of 1 pairs apart, 1 merged.
Change one colour of each merged pair, its lightness first. If the colours have to stay, label the series or give them dashes or shapes.
```

CIEDE2000 is the color difference of the International Commission on Illumination (CIE).
One unit is about the smallest step an eye notices. Gregor AISCH published the rule in his
[palette helper](https://github.com/gka/palettes): a pair merges when its difference is 9 or
more in normal vision, under 9 in the simulation and divided by more than 5 on the way. The
command exits 1 when a pair merges. Two blues that look alike to everybody are `close`, which
is reported without failing.

When the colors have to stay, label the series or give them dashes or shapes.

### Palette to Tailwind

```bash
# Copy-paste block for an existing config
sprezzature-colors-palette-to-tailwind

# Full tailwind.config.js with derived dark variants
sprezzature-colors-palette-to-tailwind --emit config --with-dark --out tailwind.config.js

# The academic palette (Okabe and Ito, readable with color blindness) or the
# print palette (checked for offset on coated paper) instead of the corporate one
sprezzature-colors-palette-to-tailwind --theme academic
sprezzature-colors-palette-to-tailwind --theme print
```

`--include-neutrals` adds the Brown, Black and Gray tokens, which are left out by default.

### Accessibility levels

```bash
# Preview the house palette at the high-contrast level (7:1, WCAG AAA)
sprezzature-colors-levels --level high-contrast

# Available levels: universal (default), high-contrast, monochrome,
#                   deuteranopia, protanopia, tritanopia
```

Each line prints the color name, its hex at that level and its contrast against the background. `--bg` sets that background, a palette name or any CSS color, white by default: on a dark one (`--bg '#1C1C1E'`, the dark theme's surface) the marks move lighter instead of darker. `--theme corporate|academic|print` picks the palette (corporate by default). `--csv` reads another palette file with a `Base` or `Name` column and a `Hexcode` column; a file it cannot read exits 2, as does one without those columns or with a color it cannot read.

---

## Library usage

```python
import sprezzature_colors as sc

# WCAG contrast ratio
sc.contrast_ratio_hex("#0088FF", "#FFFFFF")          # -> 3.52 (rounded)

# WCAG tests: fails AA for body text, passes for large text
sc.meets_wcag("#0088FF", "#FFFFFF", level="AA", size="normal")  # -> False
sc.meets_wcag("#0088FF", "#FFFFFF", level="AA", size="large")   # -> True

# Perceptual lighten / darken on the OKLCH lightness axis, hue preserved.
# OKLCH is a color model built so that a fixed numeric step in lightness
# matches what a human eye perceives as an equal step in brightness, unlike
# raw RGB.
sc.lighten("#0088FF", 0.15)   # -> "#4CB9FF"
sc.darken("#0088FF", 0.10)    # -> "#0068DC"

# CVD pixel simulation (8-bit sRGB in, 8-bit sRGB out)
sc.simulate_pixel((255, 0, 0), sc.CVD_MATRICES["protanopia"])  # -> (109, 95, 0)

# The house palette and its color psychology
sc.palette_names()            # -> ['Red', 'Orange', ..., 'Gray'], 11 names
sc.name_to_hex("Blue")        # -> "#0088FF"
sc.concept_search("trust")    # -> ['#0088FF']
sc.psychology_for("Blue")     # -> {'positive': ['Trust', ...], 'negative': [...]}

# Any CSS color, read or written as hex; a palette name first
sc.parse_color("oklch(62% 0.2 250)")    # -> (0, 135, 248, 1.0)
sc.color_to_hex("rgb(0 136 255 / 50%)")  # -> "#0088FF80"
sc.resolve_color("Blue")      # -> "#0088FF", the house blue, not CSS blue
```

`sprezzature_colors.__all__` lists the whole public surface: contrast and WCAG, hex parsing and alpha compositing, OKLab / OKLCH conversions, palette lookup, CVD simulation, color psychology, the command-line tools as functions (`audit_palette`, `apply_level`, `simulate_image`, the Tailwind `render_*`), and `skill_path()`, the folder of the skill the package ships. The tool functions load on first use, so `import sprezzature_colors` imports neither click nor Pillow.

---

## HTTP API

FastAPI is a Python web framework for HTTP APIs. The app in `sprezzature_colors.api` serves the library over HTTP, so a design system in TypeScript or a CI (continuous integration, a server that reruns all the tests every time code is pushed and flags any that fail) job in another language can run the same checks.

```bash
uvicorn sprezzature_colors.api:app --host 0.0.0.0 --port 8000
curl -X POST localhost:8000/v1/contrast \
     -H 'content-type: application/json' \
     -d '{"pairs":[{"foreground":"#595959","background":"#ffffff"}]}'
# {"results":[{"foreground":"#595959","background":"#FFFFFF","ratio":7.0,
#   "level":"AA","size":"normal","required":4.5,"passes":true}]}
```

| Route | `operation_id` | Answers |
|---|---|---|
| `GET /health` | `health` | Is the server up |
| `GET /v1/palette` | `get_palette` | The house palette, one row per color |
| `POST /v1/contrast` | `check_contrast` | Ratio and WCAG verdict per pair (`level` AA or AAA (the standard and enhanced WCAG levels: a contrast of 4.5:1 and 7:1 for body text), `size` normal or large) |
| `POST /v1/cvd` | `simulate_color_blindness` | The hex each deficiency perceives, per color |
| `POST /v1/adjust` | `adjust_lightness` | Lighter (`amount` > 0) or darker (`amount` < 0) colors, in OKLab |
| `GET /v1/psychology/{color}` | `get_color_psychology` | Positive and negative associations of a palette color |
| `GET /v1/concepts?keyword=` | `search_concepts` | Palette hex codes associated with a concept |
| `POST /v1/audit` | `audit_palette` | The `sprezzature-colors-contrast` audit of a palette of roles, with fixes |
| `POST /v1/levels` | `apply_accessibility_level` | A palette remapped to an accessibility level, measured against `bg` |
| `GET /v1/tailwind` | `export_tailwind` | A house palette as a Tailwind configuration |
| `POST /v1/series` | `check_series_colors` | The pairs of series colors a color-blind reader merges, out of every pair |
| `POST /v1/cvd-image` | `simulate_image_color_blindness` | An image (base64, at most 12 megapixels) as each deficiency sees it |

Every route that takes a color accepts any CSS color the browser paints: hex (`#RGB`, `#RGBA`, `#RRGGBB`, `#RRGGBBAA`), `rgb()` / `rgba()`, `hsl()` / `hsla()`, `hwb()`, `oklab()`, `oklch()`, the 148 CSS names and `transparent`, as well as a palette name such as `"Blue"`. A palette name wins over the CSS name it shares, so `"Blue"` is the house blue #0088FF on every surface, not CSS blue #0000FF. `lab()`, `lch()` and `color()` are refused with a message, and anything else is a 400. A list carries at most 2,000 items. Interactive documentation is at `/docs`.

### Docker

```bash
docker compose up -d
curl -s localhost:8000/health
docker compose run --rm api sprezzature-colors-contrast --target 7
docker compose run --rm api sprezzature-colors-cvd /work/hero.png --grid
```

The image runs `sprezzature-colors-mcp --host 0.0.0.0 --port 8000`, so one container answers both the HTTP routes (`/health`, `/v1/...`) and the MCP endpoint (`/mcp`) on port 8000. The compose file mounts `./work` on `/work`, writable, because the simulation writes its files next to the source image.

## MCP server

```bash
sprezzature-colors-mcp                       # 127.0.0.1:8000
sprezzature-colors-mcp --host 0.0.0.0 --port 9000
```

The server wraps the same FastAPI app with fastapi-mcp and mounts the MCP endpoint at `/mcp`, beside the HTTP routes. Each route's `operation_id` is the MCP tool name, so the tools are `health`, `get_palette`, `check_contrast`, `simulate_color_blindness`, `adjust_lightness`, `get_color_psychology`, `search_concepts`, `audit_palette`, `apply_accessibility_level`, `export_tailwind`, `check_series_colors` and `simulate_image_color_blindness`. `SPREZZATURE_COLORS_HOST` and `SPREZZATURE_COLORS_PORT` set the defaults. The Docker image runs this same server, so `docker compose up` gives you `/mcp` as well.

---

## Features

| Feature | Detail |
|---|---|
| WCAG contrast audit | AA (4.5:1), AA-large (3:1), AAA (7:1) |
| Alpha-aware compositing | Translucent `#RRGGBBAA` foregrounds composited before the ratio |
| Fix suggestions | Nearest OKLCH neighbour that passes the threshold |
| CVD simulation | MACHADO et al. 2009 matrices (protanopia, deuteranopia, tritanopia) |
| Series check | CIEDE2000 between every pair of series colors, in normal vision and under the three deficiencies |
| Grayscale luminance check | Relative-luminance gray to catch hue-only distinctions |
| Tailwind theme export | `brand` block or full `module.exports` config, corporate, academic or print |
| Accessibility levels | universal / high-contrast / monochrome / CVD-specific palette remapping |
| Palette science | OKLab / OKLCH conversions, sRGB transfer functions; the three palettes of [deraison.ai/colors](https://deraison.ai/en/colors) (corporate, academic, print), shipped as the site's own CSV files |
| Color psychology | Emotion, concepts and associations for each of the 11 palette colors |
| Dependencies | One install: click, FastAPI, uvicorn, Pillow, fastapi-mcp, mcp |

---

## The one channel that survives

One idea underneath every tool.

A colour has three parts you can move: hue, how saturated it is, and how light
it is. Red-green colour blindness takes hue away. Grayscale printing takes
saturation away. **Lightness is the only one that no deficiency, no printer
and no hostile screen removes.** So lightness is what every tool here works
on.

The contrast audit does not propose a different colour. It holds your hue and
your saturation fixed, walks the lightness axis in hundredth steps, and stops
at the nearest value that clears the threshold. Your brand blue stays your
brand blue; it gets lighter or darker until it is legible.

The deficiency-specific palettes do the same thing one level up. Each colour
is ranked by how bright it looks *to that viewer*, under the MACHADO matrices,
and the lightnesses are then spread across a legible band. Hue and saturation
are left alone. That spreads the categories for that reader without proving
them apart: the 3:1 floor against white and the gamut can bring two back
together, as Orange and Yellow under deuteranopia on the house palette, which is
why shape and label stay on the job.

That is also why the deficiency palettes are options rather than the default.
No single set of colours is best for protanopia, deuteranopia and tritanopia
at once: improving the spacing for one eye closes it for another. The default
(`universal`) is the palette that is already separated by lightness for
everybody, with shape, label and position carrying the rest.

---

## Color science

Contrast ratios follow WCAG 2.x: relative luminance (how bright a color looks to the eye, not just its raw RGB (red, green, blue, the three lights a screen mixes into every color: #FF0000 is pure red) numbers) uses the 2.4-gamma transfer function that the standard specifies. Perceptual adjustments use OKLab / OKLCH, a color model designed by Björn OTTOSSON (2020) precisely so that "move the lightness value by X" matches how much brighter the color actually looks, which plain RGB does not guarantee. Color-blindness simulation matrices come from MACHADO, OLIVEIRA, and FERNANDES (2009, IEEE (Institute of Electrical and Electronics Engineers, the world's largest engineering society, which publishes this journal) Transactions on Visualization and Computer Graphics), a widely cited paper that measured how each type of color blindness transforms a color and published the transformation as a matrix of numbers, which is exactly what `CVD_MATRICES` stores, at full severity.

---

## Part of sprezzature

| Repo | What it does |
|---|---|
| [sprezzature](https://github.com/warith-harchaoui/sprezzature) | The hub: ten bricks, their skills, and the website |
| [sprezzature-colors](https://github.com/warith-harchaoui/sprezzature-colors) | This repo |
| [sprezzature-accessibility](https://github.com/warith-harchaoui/sprezzature-accessibility) | Static HTML accessibility lint |
| [sprezzature-figures](https://github.com/warith-harchaoui/sprezzature-figures) | Data visualization; applies the accessibility levels |
| [sprezzature-ui](https://github.com/warith-harchaoui/sprezzature-ui) | UI (user interface, the buttons, menus and forms people click) components; consumes the Tailwind export |

---

## Author

Warith HARCHAOUI, [deraison.ai](https://deraison.ai)

License: Berkeley Software Distribution, three-clause version (BSD-3-Clause, a permissive licence: anyone may use, change and resell the code if they keep the copyright notice)
