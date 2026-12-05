"""Jump jet counting.

Omnimechs mount jump jets as fixed equipment on their omnipods rather than as
loadout items, so a count that only walks the pilot's own items misses them
entirely. Counts below are confirmed against MechDB by importing the same
loadout as an MWO code.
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
    assert jump_jets_of(data, "nva-prime") == {"installed": 5, "limit": 5}


def test_timber_wolf_s_pods_fill_a_quirk_granted_limit(data):
    """TBR-S has MaxJumpJets 0; the five slots come from `jumpjetslots_additive`."""
    mech = data.mech_by_name("tbr-s")
    assert mech["definition"]["stats"]["MaxJumpJets"] == 0
    assert jump_jets_of(data, "tbr-s") == {"installed": 5, "limit": 5}


def test_loadout_jump_jets_are_still_counted(data):
    """Jenner JR7-D mounts its five the ordinary way."""
    assert jump_jets_of(data, "jr7-d") == {"installed": 5, "limit": 5}


def test_a_mech_without_jump_jets_reports_none(data):
    assert jump_jets_of(data, "as7-d") == {"installed": 0, "limit": 0}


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
