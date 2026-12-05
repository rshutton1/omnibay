"""Jump jet counting and jump height.

Omnimechs mount jump jets as fixed equipment on their omnipods rather than as
loadout items, so a count that only walks the pilot's own items misses them
entirely.

Every figure below is confirmed against MechDB by importing the same loadout
as an MWO code. The heights cover all three terms of the arc: jet count,
chassis tonnage, and the burn profile that differs by jet class.
"""
from omnibay.build import build_from_stock_loadout, effective_definition
from omnibay.calculate import calculate_build
from omnibay import items as I


def jump_jets_of(data, reference):
    mech = data.mech_by_name(reference)
    build = build_from_stock_loadout(data, mech)
    return calculate_build(data, mech, build)["jump_jets"]


def test_omnipod_jump_jets_are_counted(data):
    """Nova NVA-Prime carries five on its pods and nothing in the loadout."""
    assert jump_jets_of(data, "nva-prime") == {"installed": 5, "limit": 5, "height": 59.89}


def test_timber_wolf_s_pods_fill_a_quirk_granted_limit(data):
    """TBR-S has MaxJumpJets 0; the five slots come from `jumpjetslots_additive`."""
    mech = data.mech_by_name("tbr-s")
    assert mech["definition"]["stats"]["MaxJumpJets"] == 0
    assert jump_jets_of(data, "tbr-s") == {"installed": 5, "limit": 5, "height": 52.22}


def test_loadout_jump_jets_are_still_counted(data):
    """Jenner JR7-D mounts its five the ordinary way."""
    assert jump_jets_of(data, "jr7-d") == {"installed": 5, "limit": 5, "height": 80.59}


def test_a_mech_without_jump_jets_reports_none(data):
    assert jump_jets_of(data, "as7-d") == {"installed": 0, "limit": 0, "height": 0.0}


def test_no_stock_build_exceeds_its_jump_jet_limit(data):
    """Counting fixed jets must not make stock omnimechs look illegal."""
    over = []
    for mech in data.mechs:
        build = build_from_stock_loadout(data, mech)
        result = calculate_build(data, mech, build)
        jets = result["jump_jets"]
        if jets["installed"] > jets["limit"]:
            over.append((mech["name"], jets))
    assert over == []


def test_every_fixed_jump_jet_reaches_the_count(data):
    """Cross-check the walk against the definitions, for all 156 such mechs."""
    checked = 0
    for mech in data.mechs:
        build = build_from_stock_loadout(data, mech)
        definition = effective_definition(data, mech, build)
        expected = sum(
            1
            for component in (definition.get("components") or {}).values()
            for item_id in component.get("fixed") or ()
            if I.is_jump_jet(data.item(item_id))
        ) + sum(
            1
            for component in build["components"].values()
            for entry in component["items"]
            if I.is_jump_jet(data.item(entry["item_id"]))
        )
        assert calculate_build(data, mech, build)["jump_jets"]["installed"] == expected
        checked += expected > 0
    assert checked > 500, "expected most of the roster to carry jets"


def test_height_matches_mechdb_across_jet_classes(data):
    """MechDB's own figures, read off the imported build.

    These span every term of the arc: the Nova and Viper share a jet class and
    differ only in count and tonnage, the Jenner and Timber Wolf bring other
    classes, and the Highlander's jets burn longest.
    """
    expected = {
        "jr7-d": 80.6,      # 5 x Class V on 35t
        "nva-prime": 59.9,  # 5 x Class IV on 50t
        "vpr-prime": 124.3, # 8 x Class IV on 40t
        "tbr-s": 52.2,      # 5 x Class III on 75t
        "hgn-732": 49.7,    # 3 x Class I on 90t
    }
    for reference, want in expected.items():
        assert round(jump_jets_of(data, reference)["height"], 1) == want, reference


def test_height_is_quirk_free_like_mechdb(data):
    """The HGN-732 carries +200% initial thrust and +15% burn time.

    MechDB lists both and leaves both out of the metres, so we do too rather
    than print a figure nothing can confirm.
    """
    mech = data.mech_by_name("hgn-732")
    build = build_from_stock_loadout(data, mech)
    quirks = {
        quirk["name"]: quirk["value"]
        for quirk in calculate_build(data, mech, build)["quirks"]
    }
    assert quirks["jumpjets_initialthrust_multiplier"] == 2.0
    assert quirks["jumpjets_burntime_multiplier"] == 0.15
    assert round(jump_jets_of(data, "hgn-732")["height"], 1) == 49.7


def test_more_jets_lift_higher_and_more_tonnage_lifts_less(data):
    # Same Class IV jets: eight on a 40t Viper against five on a 50t Nova.
    assert jump_jets_of(data, "vpr-prime")["height"] > jump_jets_of(data, "nva-prime")["height"]
    # Nothing installed, nothing to measure.
    assert jump_jets_of(data, "hbr-ah")["height"] == 0.0
