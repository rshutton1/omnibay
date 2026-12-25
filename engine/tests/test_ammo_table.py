"""Per-weapon ammo: rounds carried, trigger pulls, and damage in the magazine.

Every figure below is MechDB's, read off the same build imported there by MWO
code. The one place the two disagree is noted in `test_ams_damage_is_its_own`.
"""
import pytest

from omnibay.build import build_from_stock_loadout
from omnibay.calculate import calculate_build


def ammo_of(data, reference):
    """The ammo table for a stock build, keyed by weapon name."""
    mech = data.mech_by_name(reference)
    build = build_from_stock_loadout(data, mech)
    rows = calculate_build(data, mech, build)["ammo"]
    return {row["display_name"]: row for row in rows}


def triple(row):
    return (row["rounds"], row["shots"], row["damage"])


def test_matches_mechdb_row_for_row(data):
    """Six builds covering shared pools, Artemis, Ultras, rotaries and machine guns."""
    expected = {
        "as7-d": {"LRM 20": (480, 24, 480), "SRM 6": (150, 25, 322), "AC/20": (20, 20, 400)},
        "blr-1s": {"LRM 15": (360, 24, 360), "LRM 5": (120, 24, 120), "SRM 2": (150, 38, 323)},
        "vpr-prime": {"C-SRM 4": (120, 30, 240), "C-MACHINE GUN": (1100, 550, 110)},
        "tbr-c": {"C-LRM 15": (480, 16, 480), "C-ULTRA AC/5": (80, 40, 200)},
        "cn9-d": {"LRM 10 + ARTEMIS": (480, 48, 480), "LB 10-X AC": (46, 46, 460)},
        "chp-ap": {"ROTARY AC/5": (1080, 540, 1188)},
    }
    for reference, rows in expected.items():
        table = ammo_of(data, reference)
        for name, want in rows.items():
            assert triple(table[name]) == want, "%s %s" % (reference, name)


def test_a_shared_pool_is_split_by_what_each_gun_burns(data):
    """The BattleMaster's LRM 15 and LRM 5 draw on the same 480 rounds.

    One alpha costs 20 of them, so the 15 takes three quarters of the pool and
    the 5 takes a quarter — and because they drain together, both report the
    same 24 shots.
    """
    table = ammo_of(data, "blr-1s")

    assert table["LRM 15"]["rounds"] + table["LRM 5"]["rounds"] == 480
    assert table["LRM 15"]["rounds"] == 360
    assert table["LRM 5"]["rounds"] == 120
    assert table["LRM 15"]["shots"] == table["LRM 5"]["shots"] == 24


def test_identical_weapons_are_one_row(data):
    """Two Rotary AC/5s, one row, and the pool covers half as many alphas."""
    row = ammo_of(data, "chp-ap")["ROTARY AC/5"]

    assert row["count"] == 2
    assert row["rounds"] == 1080
    assert row["shots"] == 540


def test_artemis_draws_on_its_own_magazine(data):
    """Guided missiles take Artemis ammo, which is a separate pool entirely."""
    row = ammo_of(data, "cn9-d")["LRM 10 + ARTEMIS"]

    assert triple(row) == (480, 48, 480)


def test_weapons_that_need_no_ammo_are_listed_empty(data):
    """Energy weapons appear so the table reads as the whole armament."""
    row = ammo_of(data, "as7-d")["MEDIUM LASER"]

    assert row["count"] == 4
    assert row["rounds"] is None
    assert row["shots"] is None
    assert row["damage"] is None


def test_ams_damage_is_its_own(data):
    """MechDB reads 399 here and this reads 400; neither is the other's bug.

    An AMS states 4 damage a second rather than per volley, so a round is
    worth 4/30 and 3000 of them come to 400. MechDB stores the per-round
    figure already rounded to 0.133, which is where its 399 comes from.
    """
    row = ammo_of(data, "vpr-prime")["C-AMS"]

    assert row["rounds"] == 3000
    assert row["shots"] == 3000
    assert row["damage"] == 400


def test_rows_cover_every_weapon_on_every_stock_build(data):
    """No weapon is dropped, and anything with a magazine reports a figure."""
    checked = 0
    for mech in data.mechs:
        build = build_from_stock_loadout(data, mech)
        result = calculate_build(data, mech, build)
        mounted = sum(row["count"] for row in result["ammo"])
        assert mounted == _weapon_count(data, result), mech.get("reference")
        for row in result["ammo"]:
            assert (row["rounds"] is None) == (row["shots"] is None)
            if row["rounds"] is not None:
                assert row["rounds"] >= 0 and row["damage"] >= 0
        checked += 1
    assert checked > 500


def _weapon_count(data, result):
    from omnibay import items as I

    total = 0
    for usage in result["components"].values():
        for row in list(usage["items"]) + list(usage["fixed_items"]):
            if I.is_weapon(data.item(row["id"])):
                total += 1
    return total
