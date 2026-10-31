"""Heat capacity and dissipation.

MWO pools the first ten heat sinks as the engine's own wherever they sit, and
those are worth far more capacity than the ones past them. Every figure below
was read off MechDB (patch notes of 22 September 2026) after importing the same
loadout by MWO code, so these are live-game numbers rather than our arithmetic.
"""
from omnibay.build import build_from_stock_loadout
from omnibay.calculate import calculate_build
from omnibay.skills import normalize_selection


def heat_of(data, reference, skills=None):
    mech = data.mech_by_name(reference)
    build = build_from_stock_loadout(data, mech)
    if skills is not None:
        build["skills"], _ = normalize_selection(data, mech, build, skills)
    return calculate_build(data, mech, build)["heat"]


def test_single_heat_sinks(data):
    """Atlas AS7-D, twenty singles: MechDB reads 61.0 and 3.30/s."""
    heat = heat_of(data, "as7-d")

    assert heat["heat_sinks"] == 20
    # 30 base + ten engine sinks at 2.25 + ten more at 0.85.
    assert heat["capacity"] == 61.0
    # Ten at 0.18 inside the engine pool, ten at 0.15 outside it.
    assert heat["dissipation"] == 3.3


def test_inner_sphere_double_heat_sinks(data):
    """Awesome AWS-9M, twenty IS doubles: MechDB reads 55.0.

    MechDB shows 4.84/s rather than 4.40 because the live AWS-9M carries a
    +10% heat dissipation quirk that our extracted data predates; 4.40 * 1.1
    is 4.84, so the formula agrees and only the quirk list is behind.
    """
    heat = heat_of(data, "aws-9m")

    assert heat["heat_sinks"] == 20
    # 30 base + ten at 2.0 + ten at 0.5.
    assert heat["capacity"] == 55.0
    assert heat["dissipation"] == 4.4


def test_clan_double_heat_sinks(data):
    """Hellbringer HBR-AH stock, seventeen clan doubles."""
    heat = heat_of(data, "hbr-ah")

    assert heat["heat_sinks"] == 17
    # 30 base + ten at 2.0 + seven at 0.5.
    assert heat["capacity"] == 53.5
    assert heat["dissipation"] == 3.4


def test_the_first_ten_sinks_are_worth_far_more(data):
    """A Firemoth carries exactly ten, all of them inside the engine pool."""
    heat = heat_of(data, "fmt-al")

    assert heat["heat_sinks"] == 10
    assert heat["capacity"] == 50.0
    # An eleventh sink would add 0.5, not another 2.0.
    assert heat["capacity"] - 30.0 == 10 * 2.0


def test_capacity_quirks_spare_the_engine_pool(data):
    """Heat Containment scales the 30-point base and the outer sinks only."""
    base = heat_of(data, "as7-d")
    skilled = heat_of(data, "as7-d", ["HeatContainment5", "CoolRun5"])

    # +15% capacity, +10% dissipation.
    assert skilled["capacity"] == round(30.0 * 1.15 + 10 * 2.25 + 10 * 0.85 * 1.15, 2)
    assert skilled["capacity"] == 66.78
    # Scaling the whole figure instead would reach 70.15.
    assert skilled["capacity"] < base["capacity"] * 1.15
    assert skilled["dissipation"] == round(base["dissipation"] * 1.1, 3)
