"""How far apart two colours look: CIEDE2000, the CIE's colour-difference formula.

The contrast ratio of the WCAG reads luminance only, so a red and a green of
one lightness score 1:1 and look nothing alike. CIEDE2000 reads lightness,
chroma and hue, weighted so that one unit is about one just-noticeable step.
It is the formula behind ``chroma.deltaE``, which the palette checks built on
chroma.js use, so a threshold published there reads the same here.

Written from SHARMA, WU and DALAL, "The CIEDE2000 Color-Difference Formula:
Implementation Notes, Supplementary Test Data, and Mathematical Observations",
Color Research and Application, 2005, and checked against scikit-image.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from math import atan2, cos, degrees, exp, hypot, radians, sin, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _colors import parse_hex_linear  # noqa: E402

Lab = tuple[float, float, float]

#: Linear sRGB to CIE XYZ, and the D65 white those three rows sum to.
_XYZ = (
    (0.4124564, 0.3575761, 0.1804375),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339, 0.1191920, 0.9503041),
)
_WHITE = tuple(sum(row) for row in _XYZ)


def hex_to_lab(value: str) -> Lab:
    """CIE L*a*b* (D65) of an opaque hex colour."""
    rgb = parse_hex_linear(value)

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    x, y, z = (
        f(sum(c * v for c, v in zip(row, rgb, strict=True)) / white)
        for row, white in zip(_XYZ, _WHITE, strict=True)
    )
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def ciede2000(first: Lab, second: Lab) -> float:
    """The CIEDE2000 difference of two L*a*b* colours, parametric weights at 1."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    mean_c7 = ((hypot(a1, b1) + hypot(a2, b2)) / 2) ** 7
    g = 0.5 * (1 - sqrt(mean_c7 / (mean_c7 + 25**7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = hypot(a1, b1), hypot(a2, b2)
    h1, h2 = (degrees(atan2(b, a)) % 360 for a, b in ((a1, b1), (a2, b2)))

    grey = c1 * c2 == 0  # a grey has no hue, so it has no hue difference
    turn = 0.0 if grey else (h2 - h1 + 180) % 360 - 180
    if not grey and h2 - h1 == 180:
        turn = 180.0  # the modulo gives -180; the formula keeps the sign of h2 - h1
    if grey:
        mean_h = h1 + h2
    elif abs(h1 - h2) <= 180:
        mean_h = (h1 + h2) / 2
    else:
        mean_h = (h1 + h2 + (360 if h1 + h2 < 360 else -360)) / 2

    dl, dc = l2 - l1, c2 - c1
    dh = 2 * sqrt(c1 * c2) * sin(radians(turn / 2))
    mean_l, mean_c = (l1 + l2) / 2, (c1 + c2) / 2
    t = (
        1
        - 0.17 * cos(radians(mean_h - 30))
        + 0.24 * cos(radians(2 * mean_h))
        + 0.32 * cos(radians(3 * mean_h + 6))
        - 0.20 * cos(radians(4 * mean_h - 63))
    )
    s_l = 1 + 0.015 * (mean_l - 50) ** 2 / sqrt(20 + (mean_l - 50) ** 2)
    s_c = 1 + 0.045 * mean_c
    s_h = 1 + 0.015 * mean_c * t
    r_c = 2 * sqrt(mean_c**7 / (mean_c**7 + 25**7))
    r_t = -r_c * sin(radians(60 * exp(-(((mean_h - 275) / 25) ** 2))))
    u, v, w = dl / s_l, dc / s_c, dh / s_h
    return sqrt(max(0.0, u * u + v * v + w * w + r_t * v * w))


def color_difference(first: str, second: str) -> float:
    """CIEDE2000 between two opaque hex colours."""
    return ciede2000(hex_to_lab(first), hex_to_lab(second))
