"""
test_series_pairs — two series a colour-blind reader merges are named, pair by pair.

The contrast audit compares a text with its ground. Nothing compared two data
colours with each other, so a red line and a green line passed every check.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json

import pytest
from sprezzature_colors_scripts import series_pairs as sp
from sprezzature_colors_scripts._difference import ciede2000, color_difference

# Reference values from scikit-image 0.26 (deltaE_ciede2000), on rows of the
# test data of SHARMA, WU and DALAL (2005): blue, where the rotation term
# acts; opposite hues; grey against a tint; a near-180-degree hue pair.
REFERENCE = [
    ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
    ((50, 2.5, 0), (50, 0, -2.5), 4.3065),
    ((50, -1, 2), (50, 0, 0), 2.3669),
    ((22.7233, 20.0904, -46.694), (23.0331, 14.973, -42.5619), 2.0373),
    ((90.8027, -2.0831, 1.441), (91.1528, -1.6435, 0.0447), 1.4441),
    ((50, 2.49, -0.001), (50, -2.49, 0.0011), 7.2195),
]


@pytest.mark.parametrize(("a", "b", "expected"), REFERENCE)
def test_the_difference_matches_an_independent_implementation(a, b, expected) -> None:
    assert ciede2000(a, b) == pytest.approx(expected, abs=5e-4)
    assert ciede2000(b, a) == pytest.approx(expected, abs=5e-4)


def test_black_and_white_are_a_hundred_apart() -> None:
    assert color_difference("#000000", "#FFFFFF") == pytest.approx(100, abs=0.01)
    assert color_difference("#FF383C", "#FF383C") == 0


def test_red_and_green_of_the_same_lightness_merge_for_a_red_green_reader() -> None:
    report = sp.read_pairs({"Sales": "#D9534F", "Costs": "#8A8A00"})
    [pair] = report.pairs
    assert pair.verdict == "merged"
    assert pair.normal > sp.PERCEIVABLE > pair.worst
    assert pair.worst_for in {"protanopia", "deuteranopia"}


def test_dark_blue_and_orange_stay_apart_for_everybody() -> None:
    report = sp.read_pairs({"Blue": "#0072B2", "Orange": "#E69F00"})
    assert [p.verdict for p in report.pairs] == ["apart"]


def test_two_colours_close_for_everybody_are_not_blamed_on_a_deficiency() -> None:
    [pair] = sp.read_pairs({"A": "#3366CC", "B": "#3467CC"}).pairs
    assert pair.verdict == "close"


def test_every_pair_is_read_once_worst_first() -> None:
    report = sp.read_pairs({"Sales": "#D9534F", "Costs": "#8A8A00", "Plan": "#0B1F66"})
    assert len(report.pairs) == 3
    assert [p.worst for p in report.pairs] == sorted(p.worst for p in report.pairs)


def test_the_hues_okabe_and_ito_chose_stay_apart() -> None:
    """Chosen for colour-blind readers in 2002: the check has to agree with them."""
    hues = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7"]
    report = sp.read_pairs({h: h for h in hues})
    assert [p for p in report.pairs if p.verdict == "merged"] == []


#: What the check measures on the palettes of deraison.ai/colors. Not a
#: target: a palette that changes on the site changes this table with it.
MERGED_IN_THEME = {
    "corporate": {
        "Blue / Purple", "Green / Turquoise", "Green / Pink", "Red / Green", "Orange / Green",
    },
    "academic": {"Green / Pink"},
    "print": {"Blue / Purple", "Orange / Pink", "Green / Pink", "Turquoise / Pink"},
}


@pytest.mark.parametrize("theme", sorted(MERGED_IN_THEME))
def test_the_merged_pairs_of_each_palette_are_known(theme: str) -> None:
    report = sp.read_pairs(sp.theme_series(theme))
    merged = {f"{p.first} / {p.second}" for p in report.pairs if p.verdict == "merged"}
    assert merged == MERGED_IN_THEME[theme]


def test_the_command_exits_1_on_a_merged_pair_and_names_it(capsys) -> None:
    assert sp.main(["Sales=#D9534F", "Costs=#8A8A00"]) == 1
    out = capsys.readouterr().out
    assert "Sales" in out and "Costs" in out and "merged" in out
    assert "label" in out, "the advice is what to do when the colours have to stay"


def test_the_command_reads_bare_colours_and_palette_names(capsys) -> None:
    assert sp.main(["#0072B2", "orange", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)["data"]
    assert data["threshold"] == sp.PERCEIVABLE
    assert data["pairs"][0]["verdict"] == "apart"


def test_one_colour_is_nothing_to_compare(capsys) -> None:
    assert sp.main(["#0072B2"]) == 2
    assert "two colours" in capsys.readouterr().err


def test_an_unreadable_colour_is_named(capsys) -> None:
    assert sp.main(["#0072B2", "blurple"]) == 2
    assert "blurple" in capsys.readouterr().err


def test_the_route_answers_what_the_command_answers() -> None:
    from fastapi.testclient import TestClient

    from sprezzature_colors.api import app

    client = TestClient(app)
    body = client.post("/v1/series", json={"series": {"Sales": "#D9534F", "Costs": "#8A8A00"}}).json()
    assert body == sp.read_pairs({"Sales": "#D9534F", "Costs": "#8A8A00"}).as_dict()
    assert body["merged"] == 1
    assert client.post("/v1/series", json={"series": {"A": "red", "B": "blurple"}}).status_code == 400
