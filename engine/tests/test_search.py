"""The precomputed answers behind the mech browser's filters."""
import pytest

from omnibay import bridge
from omnibay.build import build_from_stock_loadout
from omnibay.calculate import calculate_build
from omnibay.search import add_search_fields


@pytest.fixture(scope="module")
def index(data):
    mechs, quirks = add_search_fields(data, bridge.mech_index(data))
    return {mech["name"]: mech for mech in mechs}, quirks


def quirk(index, reference, label, percent=True):
    mechs, quirks = index
    position = next(
        i for i, q in enumerate(quirks) if (q["label"].casefold(), q["percent"]) == (label, percent)
    )
    return mechs[reference]["quirks"].get(str(position))


def test_every_variant_is_searchable(index):
    assert len(index[0]) == 1278


def test_hardpoints_are_placed_and_add_up(index):
    mechs, _ = index
    assert mechs["hbk-4g"]["mounts"]["ballistic"] == {"right_torso": 3}
    for mech in mechs.values():
        totals = {hp_type: sum(at.values()) for hp_type, at in mech["mounts"].items()}
        assert totals == mech["hardpoints"], mech["name"]


def test_ecm_comes_from_the_component_the_pod_or_the_chassis(index):
    mechs, _ = index
    for reference in ("rvn-3l", "as7-d-dc", "hbr-prime", "as7-k3"):
        assert mechs[reference]["ecm"], reference
    for reference in ("hbk-4g", "tbr-prime"):
        assert not mechs[reference]["ecm"], reference


def test_masc_is_read_whatever_its_capitalisation(data, index):
    mechs, _ = index
    assert mechs["shc-prime"]["masc"]
    assert not mechs["hbk-4g"]["masc"]
    assert sum(mech["masc"] for mech in mechs.values()) == 106


def test_variant_types(index):
    mechs, _ = index
    assert mechs["hbk-4g"]["variant_type"] == "standard"
    assert mechs["hbk-gi"]["variant_type"] == "hero"
    assert mechs["tbr-primei"]["variant_type"] == "special"


@pytest.mark.parametrize("reference", ["tbr-prime", "tbr-s", "kfx-s", "shc-prime", "exe-prime"])
def test_speed_and_jets_match_the_lab(data, index, reference):
    """An omnimech's engine is fixed, so its stock build is its top speed."""
    mech = data.mech_by_name(reference)
    result = calculate_build(data, mech, build_from_stock_loadout(data, mech))
    found = index[0][reference]
    assert found["top_speed"] == pytest.approx(result["movement"]["speed"], abs=0.06)
    assert found["jump_jets"] == result["jump_jets"]["limit"]


def test_battlemech_speed_uses_the_largest_engine(index):
    assert index[0]["hbk-4g"]["top_speed"] == pytest.approx(16.2 * 275 / 50, abs=0.06)


def test_quirks_cover_the_chassis_and_stock_set_bonuses(index):
    assert quirk(index, "hbk-4g", "is ac20 cooldown") == -25
    assert quirk(index, "tbr-prime", "missile cooldown") == -15
    assert quirk(index, "tbr-prime", "is ac20 cooldown") is None


def test_quirk_labels_are_not_repeated(index):
    keys = [(q["label"].casefold(), q["percent"]) for q in index[1]]
    assert len(keys) == len(set(keys))
    assert [k[0] for k in keys] == sorted(k[0] for k in keys)
