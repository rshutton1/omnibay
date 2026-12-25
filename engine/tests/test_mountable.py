"""The rules the equipment rail uses to hide what a mech cannot mount.

The game ships every variant with a legal loadout, so each rule is held against
all of them: a rule that would hide something a stock build carries is wrong.
"""
import pytest

from omnibay import build as B
from omnibay import items as I
from omnibay.calculate import calculate_build


@pytest.fixture(scope="module")
def stock_items(data):
    """`(mech, build, component, item)` for everything installed at the factory."""
    found = []
    for mech in data.mechs:
        build = B.build_from_stock_loadout(data, mech)
        for name, component in build["components"].items():
            for entry in component["items"]:
                item = data.item(entry["item_id"])
                if item:
                    found.append((mech, build, name, item))
    return found


def test_no_stock_build_installs_a_built_in_item(stock_items):
    assert not {item["name"] for _, _, _, item in stock_items if I.is_built_in(item)}


def test_stock_jets_and_masc_suit_the_chassis_weight(stock_items):
    checked = 0
    for mech, _, _, item in stock_items:
        limits = I.tons_range(item)
        if limits:
            tons = mech["definition"]["stats"]["MaxTons"]
            assert limits[0] <= tons < limits[1], (mech["name"], item["name"])
            checked += 1
    assert checked > 100


def test_stock_ecm_sits_where_ecm_is_allowed(data, stock_items):
    checked = 0
    for mech, build, name, item in stock_items:
        if I.is_ecm(item):
            assert name in B.ecm_components(data, mech, build), mech["name"]
            checked += 1
    assert checked == 125


def test_stock_masc_is_only_on_mechs_that_take_it(stock_items):
    fitted = {mech["name"]: mech for mech, _, _, item in stock_items if I.is_masc(item)}
    assert fitted
    assert all(B.can_equip_masc(mech) for mech in fitted.values())


def test_stock_heat_sinks_match_the_upgrade(data, stock_items):
    for mech, build, _, item in stock_items:
        if I.is_heat_sink(item):
            upgrade = data.item(build["upgrades"]["heatsinks"])
            assert ("double" in item["name"].lower()) == ("double" in upgrade["name"].lower()), (
                mech["name"]
            )


def test_every_tonnage_has_exactly_one_standard_jet(data):
    jets = [i for i in data.items.values() if I.is_jump_jet(i) and not I.is_built_in(i)]
    for tons in range(20, 105, 5):
        fits = [j["name"] for j in jets if I.tons_range(j)[0] <= tons < I.tons_range(j)[1]]
        assert len(fits) == 1, (tons, fits)


def test_the_result_reports_capabilities(data):
    def result(reference):
        mech = data.mech_by_name(reference)
        return calculate_build(data, mech, B.build_from_stock_loadout(data, mech))

    raven = result("rvn-3l")
    assert [n for n, c in raven["components"].items() if c["ecm"]] == ["left_torso"]
    assert result("shc-prime")["mech"]["masc"] is True
    assert result("hbk-4g")["mech"]["masc"] is False
