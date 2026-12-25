"""Loadout-wide rates of fire: DPS, heat per second and heat efficiency.

The reference case is the Hellbringer HBR-AH missile boat shared as MechDB build
`5cd87023_HBR-AH`, which reads FIREPOWER 120.0, DPS (SUS/MAX) 11.0 / 35.6,
HEAT CAPACITY 52.0, HEAT EFFICIENCY 31% and ALPHA HEAT 30.6 (59%). Its pods,
weapons, ammo and heat sinks
are reproduced below; armor is left at stock, since none of
these figures depend on it.
"""
import pytest

from omnibay.build import build_from_stock_loadout
from omnibay.calculate import calculate_build

C_SRM_6 = 1228
C_SRM_AMMO = 2216
C_SRM_AMMO_HALF = 2236
CLAN_DOUBLE_HEAT_SINK = 3004
C_ER_MICRO_LASER = 1244


def metrics_of(data, reference, layout):
    """Calculate `reference` with each named component re-podded and re-filled."""
    mech = data.mech_by_name(reference)
    build = build_from_stock_loadout(data, mech)
    for component in build["components"].values():
        component["items"] = []
    for component, (pod_set, item_ids) in layout.items():
        if pod_set:
            pod = data.find_omnipod(mech.get("chassis"), pod_set, component)
            assert pod, (pod_set, component)
            build["components"][component]["omnipod"] = pod["id"]
        build["components"][component]["items"] = [
            {"item_id": item_id} for item_id in item_ids
        ]
    return calculate_build(data, mech, build)


@pytest.fixture(scope="module")
def srm_hellbringer(data):
    """The MechDB build: ten C-SRM 6 behind the missile cooldown and heat pods."""
    return metrics_of(
        data,
        "hbr-ah",
        {
            "right_arm": ("hbr-vi", [C_SRM_6] * 2),
            "right_torso": (
                "hbr-b",
                [C_SRM_6] * 2 + [C_SRM_AMMO] * 2 + [CLAN_DOUBLE_HEAT_SINK],
            ),
            "right_leg": ("hbr-ah", [C_SRM_AMMO, C_SRM_AMMO_HALF]),
            "head": ("hbr-prime", [C_SRM_AMMO]),
            # The other three sinks ride in the engine's own slots, which the
            # stock loadout already fills, so they are not listed here.
            "centre_torso": ("hbr-ah", [C_SRM_6] * 2),
            "left_torso": ("hbr-p", [C_SRM_6, C_SRM_AMMO]),
            "left_leg": ("hbr-ah", [C_SRM_AMMO] * 2),
            "left_arm": ("hbr-ah", [C_SRM_6] * 3),
        },
    )


def test_reference_build_matches_mechdb(srm_hellbringer):
    result = srm_hellbringer
    # Ten C-SRM 6 at 12 damage each, over seven and a half tons of ammo.
    assert result["firepower"]["alpha_damage"] == 120.0
    assert result["firepower"]["ammo_shots"] == 900
    # 3.4 heat each, less the right torso pod's 10% missile heat quirk.
    assert result["weapons"]["alpha_heat"] == 30.6
    # 3.75s cooldown, less the left torso pod's 10% missile cooldown quirk.
    assert result["weapons"]["dps"] == 35.56
    # Fourteen double heat sinks shedding 0.2/s against 9.07 heat per second.
    assert result["heat"]["dissipation"] == 2.8
    assert result["heat"]["capacity"] == 52.0
    assert result["weapons"]["hps"] == 9.07
    assert result["weapons"]["heat_efficiency"] == 30.9
    assert result["weapons"]["sustained_dps"] == 10.98
    # MechDB rounds this one to 59%.
    assert result["weapons"]["alpha_heat_percent"] == 58.8


def test_a_uniform_loadout_sustains_a_flat_share_of_its_rate(srm_hellbringer):
    """Ten identical C-SRM 6: dividing the heat budget by efficiency is all there is.

    Spending it most-efficient-first only beats a flat throttle when the
    weapons differ, which `test_a_mixed_loadout_beats_a_flat_throttle` covers.
    """
    weapons = srm_hellbringer["weapons"]
    # Both sides are rounded for display, so this agrees to within a rounding step.
    assert weapons["sustained_dps"] == pytest.approx(
        weapons["dps"] * weapons["heat_efficiency"] / 100, abs=0.02
    )


def test_alpha_heat_percent_is_the_share_of_capacity(srm_hellbringer):
    result = srm_hellbringer
    assert result["weapons"]["alpha_heat_percent"] == round(
        result["weapons"]["alpha_heat"] / result["heat"]["capacity"] * 100, 1
    )


def test_alpha_heat_counts_quirks_unlike_the_raw_item_total(srm_hellbringer):
    # `heat.alpha_heat` is raw item heat held to reference parity; the weapons
    # block is what a pilot actually generates, so the quirk has to show.
    assert srm_hellbringer["weapons"]["alpha_heat"] == 30.6
    assert srm_hellbringer["heat"]["alpha_heat"] == 34.0


def test_a_loadout_within_its_cooling_sustains_full_rate(data):
    """One micro laser generates far less heat than a Dire Wolf's sinks shed."""
    weapons = metrics_of(
        data, "dwf-prime", {"left_arm": (None, [C_ER_MICRO_LASER])}
    )["weapons"]

    assert weapons["hps"] > 0
    assert weapons["heat_efficiency"] == 100.0
    assert weapons["sustained_dps"] == weapons["dps"]


def test_a_mech_with_no_weapons_reports_zero(data):
    weapons = metrics_of(data, "hbr-ah", {})["weapons"]

    assert weapons["dps"] == 0.0
    assert weapons["sustained_dps"] == 0.0
    assert weapons["alpha_heat"] == 0.0
    assert weapons["alpha_heat_percent"] == 0.0
    # Nothing firing is trivially within the cooling budget.
    assert weapons["heat_efficiency"] == 100.0


def test_rotary_heat_is_already_per_second(data):
    """The Chip's two Rotary AC/5 state 3.25 heat a second each, not per shot."""
    mech = data.mech_by_name("chp-ap")
    weapons = calculate_build(data, mech, build_from_stock_loadout(data, mech))["weapons"]

    assert weapons["alpha_heat"] == 6.5
    # Their tenth-of-a-second cycle would otherwise inflate this tenfold.
    assert weapons["hps"] == 6.5


def test_a_volley_weapon_is_timed_by_its_whole_burst(data):
    """The stock Hellbringer: five C-LRM 10 and three C-Medium Pulse Lasers.

    An LRM 10 goes out as five volleys of two, 0.05s apart, so a trigger pull
    takes 4.2s rather than the 4.0s cooldown the item states.
    """
    mech = data.mech_by_name("hbr-ah")
    weapons = calculate_build(data, mech, build_from_stock_loadout(data, mech))["weapons"]

    assert weapons["dps"] == round(5 * 10 / 4.2 + 3 * 7 / 3.8, 2) == 17.43


def test_sustained_dps_matches_mechdb(data):
    """MechDB's own figures, read off the imported build.

    Each build mixes weapon classes, which is where spending the heat budget
    on the efficient guns first pulls away from a flat throttle: the Atlas
    keeps its AC/20 running and holds back the lasers.
    """
    expected = {
        "as7-d": 14.1,
        "jr7-d": 5.3,
        "vpr-prime": 7.1,
        "tbr-s": 14.9,
        "nva-prime": 5.5,
    }
    for reference, want in expected.items():
        mech = data.mech_by_name(reference)
        build = build_from_stock_loadout(data, mech)
        weapons = calculate_build(data, mech, build)["weapons"]
        assert round(weapons["sustained_dps"], 1) == want, reference


def test_a_mixed_loadout_beats_a_flat_throttle(data):
    """The Atlas is the case that exposed the old formula.

    Throttling everything equally gave 10.6; keeping the AC/20 — far and away
    its best damage per heat — at full rate and holding back the four medium
    lasers instead gives the 14.1 MechDB shows.
    """
    mech = data.mech_by_name("as7-d")
    build = build_from_stock_loadout(data, mech)
    weapons = calculate_build(data, mech, build)["weapons"]

    flat = weapons["dps"] * weapons["heat_efficiency"] / 100
    assert round(flat, 1) == 10.6
    assert weapons["sustained_dps"] > flat
    assert round(weapons["sustained_dps"], 1) == 14.1


def test_a_weapon_that_costs_no_heat_always_fires(data):
    """The Viper's machine guns are free, so they fire however hot the mech is."""
    mech = data.mech_by_name("vpr-prime")
    build = build_from_stock_loadout(data, mech)
    weapons = calculate_build(data, mech, build)["weapons"]

    # Two C-Machine Guns at 0 heat; the budget never reaches them in a flat
    # throttle but they cost nothing, so they are counted in full.
    assert weapons["heat_efficiency"] < 100
    assert round(weapons["sustained_dps"], 1) == 7.1


def test_a_loadout_within_its_cooling_sustains_everything(data):
    """One micro laser on a Dire Wolf: the budget covers it, so nothing is held back."""
    weapons = metrics_of(data, "dwf-prime", {"left_arm": (None, [C_ER_MICRO_LASER])})["weapons"]

    assert weapons["sustained_dps"] == weapons["dps"]


def test_alpha_heat_is_the_peak_not_the_sum(data):
    """MechDB's own figures for builds whose lasers spread their heat.

    A beam pays out across its burn while the sinks shed the whole time, so a
    laser boat never holds the full total at once: the Atlas' four medium
    lasers put its peak 2.8 below the 23.2 a flat sum gives.
    """
    expected = {
        "as7-d": 20.4,
        "vpr-prime": 9.1,
        "nva-prime": 45.2,
        "jr7-d": 11.7,
        "tbr-s": 29.2,
        "hgn-732": 11.9,
    }
    for reference, want in expected.items():
        mech = data.mech_by_name(reference)
        build = build_from_stock_loadout(data, mech)
        assert round(calculate_build(data, mech, build)["weapons"]["alpha_heat"], 1) == want, reference


def test_the_peak_falls_below_the_sum_only_for_beam_weapons(data):
    """The Atlas mixes instant guns with lasers; the Hellbringer boat is all SRMs."""
    mech = data.mech_by_name("as7-d")
    build = build_from_stock_loadout(data, mech)
    atlas = calculate_build(data, mech, build)

    # Raw item heat is 25.8; quirks take it to 23.22, the burn takes it to 20.4.
    assert atlas["heat"]["alpha_heat"] == 25.8
    assert round(atlas["weapons"]["alpha_heat"], 1) == 20.4


def test_instant_weapons_peak_at_their_full_sum(srm_hellbringer):
    """Ten C-SRM 6 land together on the first tick, before anything dissipates."""
    assert srm_hellbringer["weapons"]["alpha_heat"] == 30.6


def test_a_rotary_keeps_its_heat_visible(data):
    """MechDB reads 0.0 alpha heat on this build; that is its bug, not a target.

    It models a rotary autocannon's burn as -1 seconds, which turns the heat
    negative and clamps the peak to zero. Ours reports the two guns' 3.25/s.
    """
    mech = data.mech_by_name("chp-ap")
    build = build_from_stock_loadout(data, mech)
    weapons = calculate_build(data, mech, build)["weapons"]

    assert weapons["alpha_heat"] == 6.5
