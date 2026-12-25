"""Full build calculation.

`calculate_build` walks every component once and produces the complete numeric
picture of a loadout — the thing the mech lab UI renders. Ported from
`calculateBuild` in the reference client's `public/app.js`.
"""
from typing import Any, Dict, List, Optional

from omnibay.loader import GameData
from omnibay import build as B
from omnibay import items as I
from omnibay.constants import (
    COMPONENT_ABBREVIATIONS,
    TONNAGE_EPSILON,
    COMPONENT_LABELS,
    COMPONENT_QUIRK_CODES,
    COMPONENT_ORDER,
    ENGINE_COMPONENTS,
    ENGINE_SIDE_COMPONENTS,
    JUMP_JET_COMPONENTS,
    MOVABLE_UPGRADE_SLOT_IDS,
)
from omnibay import weapons as W
from omnibay import weapon_stats as WS
from omnibay.quirks import (
    durability_skill_final_value,
    finite_number,
    quirk_add,
    quirk_family,
    quirk_multiplier,
    quirk_values,
)


# Gravity, for the jump arc. The game's own figure, not 9.81.
JUMP_GRAVITY = 9.8


def _round(value: float, places: int = 3) -> float:
    return round(value + 0.0, places)


def calculate_build(
    data: GameData, mech: Dict[str, Any], build: Dict[str, Any]
) -> Dict[str, Any]:
    definition = B.effective_definition(data, mech, build)
    stats = definition.get("stats") or {}
    max_tons = finite_number(stats.get("MaxTons"))

    quirks = B.effective_quirks(data, mech, build)
    quirk_lookup = quirk_values(quirks)

    engine = B.installed_engine(data, mech, build)
    fixed_engine = B.fixed_omni_engine(data, mech)
    armor_upgrade = data.item((build.get("upgrades") or {}).get("armor"))
    guidance = B.guidance_upgrade(data, build)
    guidance_tons = finite_number((guidance or {}).get("stats", {}).get("extraTons"))

    modules = _installed_modules(data, definition, build)

    item_tonnage = I.item_tons(fixed_engine) if fixed_engine else 0.0
    heat = 0.0
    alpha = 0.0
    # Kept so the rate metrics can time every weapon once the heat system is known.
    weapon_items: List[Dict[str, Any]] = []
    jump_jet_items: List[Dict[str, Any]] = []
    # The ammo table needs AMS as well, which the rate metrics leave out, and
    # the magazines themselves to pool.
    armed_items: List[Dict[str, Any]] = []
    ammo_items: List[Dict[str, Any]] = []
    ammo_shots = 0.0
    armor_points = 0
    installed_heat_sinks = 0
    warnings: List[str] = []

    # -- upgrade slot allocation ------------------------------------------
    required_structure_slots = B.structure_upgrade_slots(data, mech, build)
    required_armor_slots = B.armor_upgrade_slots(data, mech, build)
    fixed_armor_by_component = B.fixed_armor_upgrade_slots(data, mech, build)
    has_fixed_armor_slots = bool(fixed_armor_by_component)

    # Pinned (stealth) armor slots are reserved before structure is spread.
    structure_by_component, structure_unallocated = B.allocate_upgrade_slots(
        data,
        required_structure_slots,
        definition,
        build,
        engine,
        fixed_engine,
        fixed_armor_by_component,
    )
    if has_fixed_armor_slots:
        armor_by_component, armor_unallocated = B.allocate_fixed_upgrade_slots(
            fixed_armor_by_component
        )
    else:
        armor_by_component, armor_unallocated = B.allocate_upgrade_slots(
            data,
            required_armor_slots,
            definition,
            build,
            engine,
            fixed_engine,
            structure_by_component,
        )

    components: Dict[str, Dict[str, Any]] = {}
    ecm_components = B.ecm_components(data, mech, build)

    for name in COMPONENT_ORDER:
        comp_def = (definition.get("components") or {}).get(name) or {}
        build_comp = (build.get("components") or {}).get(name) or {"items": []}

        usage: Dict[str, Any] = {
            "name": name,
            "label": COMPONENT_LABELS.get(name, name),
            "abbreviation": COMPONENT_ABBREVIATIONS.get(name, name[:2].upper()),
            "quirks": _component_quirks(quirks, name),
            "slot_limit": int(finite_number(comp_def.get("slots"))),
            "slots": 0,
            "hardpoints": {},
            "hardpoint_capacity": {},
            "ecm": name in ecm_components,
            "armor": max(0, int(finite_number(build_comp.get("armor")))),
            "rear_armor": max(0, int(finite_number(build_comp.get("rear_armor")))),
            "max_armor": B.base_max_armor(mech, name),
            "structure": int(finite_number(comp_def.get("hp"))),
            "omnipod": build_comp.get("omnipod"),
            "items": [],
            "fixed_items": [],
            "internals": [],
            "warnings": [],
        }

        # Internals (cockpit, gyro, actuators) — structural, never removable here.
        internal_slots = 0
        for item_id in comp_def.get("internals") or ():
            item = data.item(item_id)
            if not item:
                continue
            if int(finite_number(item_id)) in MOVABLE_UPGRADE_SLOT_IDS and not B.has_fixed_omnipods(
                data, mech
            ):
                continue
            internal_slots += max(1, I.item_slots(item))
            item_tonnage += I.internal_item_tonnage_modifier(item)
            usage["internals"].append(_describe_item(data, item))

        # Fixed equipment contributed by the chassis or the installed omnipod.
        fixed_slots = 0
        for index, item_id in enumerate(comp_def.get("fixed") or ()):
            item = data.item(item_id)
            if not item or I.is_engine(item):
                continue
            source = (comp_def.get("fixed_sources") or [None] * (index + 1))[index] or ""
            if not (name == "centre_torso" and I.is_heat_sink(item)):
                fixed_slots += max(1, B.effective_item_slots(data, item, build))
            item_tonnage += I.item_tons(item)
            heat += W.weapon_heat(data, item) if I.is_weapon(item) else I.item_heat(item)
            mount = I.equipment_hardpoint_type(item)
            if mount:
                usage["hardpoints"][mount] = usage["hardpoints"].get(mount, 0) + 1
            if I.is_weapon(item):
                armed_items.append(item)
            if I.is_weapon(item) and not I.is_ams_weapon(item):
                alpha += W.weapon_total_damage(data, item, True, modules)
                weapon_items.append(item)
            if I.is_ammo(item):
                ammo_shots += W.effective_ammo_shots(item, quirks)
                ammo_items.append(item)
            if I.is_heat_sink(item):
                installed_heat_sinks += 1
            if I.is_jump_jet(item):
                jump_jet_items.append(item)
            usage["fixed_items"].append(dict(_describe_item(data, item), source=source))

        side_engine_slots = I.engine_side_slots(engine) if name in ENGINE_SIDE_COMPONENTS else 0
        fixed_engine_slots = (
            max(1, I.item_slots(fixed_engine))
            if name == "centre_torso" and fixed_engine
            else 0
        )
        usage["slots"] = internal_slots + fixed_slots + side_engine_slots + fixed_engine_slots
        usage["engine_side_slots"] = side_engine_slots
        usage["fixed_engine_slots"] = fixed_engine_slots
        usage["internal_slots"] = internal_slots
        usage["fixed_slots"] = fixed_slots

        armor_points += usage["armor"] + usage["rear_armor"]

        # Player-installed equipment.
        for entry in build_comp.get("items") or ():
            item = data.item(entry.get("item_id"))
            if not item:
                usage["warnings"].append("Unknown item {0}".format(entry.get("item_id")))
                continue
            if not I.item_matches_faction(item, mech.get("faction")):
                usage["warnings"].append(
                    "{0} is not available to this tech base".format(I.item_display_name(item))
                )
            if I.is_engine(item) and name not in ENGINE_COMPONENTS:
                usage["warnings"].append("Engines mount in the centre torso only")
            if I.is_jump_jet(item) and name not in JUMP_JET_COMPONENTS:
                usage["warnings"].append("Jump jets cannot mount here")

            slots = B.effective_item_slots(data, item, build)
            usage["slots"] += slots
            artemis_bonus = (
                guidance_tons
                if I.is_artemis_weapon(item) and (build.get("upgrades") or {}).get("artemis")
                else 0.0
            )
            item_tonnage += I.item_tons(item) + artemis_bonus
            heat += W.weapon_heat(data, item) if I.is_weapon(item) else I.item_heat(item)
            mount = I.equipment_hardpoint_type(item)
            if mount:
                usage["hardpoints"][mount] = usage["hardpoints"].get(mount, 0) + 1
            if I.is_weapon(item):
                armed_items.append(item)
            if I.is_weapon(item) and not I.is_ams_weapon(item):
                alpha += W.weapon_total_damage(data, item, True, modules)
                weapon_items.append(item)
            if I.is_ammo(item):
                ammo_shots += W.effective_ammo_shots(item, quirks)
                ammo_items.append(item)
            if I.is_heat_sink(item):
                installed_heat_sinks += 1
            if I.is_jump_jet(item):
                jump_jet_items.append(item)
            usage["items"].append(
                dict(
                    _describe_item(data, item),
                    slots=slots,
                    tons=_round(I.item_tons(item) + artemis_bonus),
                    weapon_group=entry.get("weapon_group"),
                )
            )

        # Hardpoint capacity vs. usage.
        for hardpoint in comp_def.get("hardpoints") or ():
            hp_type = I.hardpoint_type(hardpoint)
            if not hp_type:
                continue
            usage["hardpoint_capacity"][hp_type] = usage["hardpoint_capacity"].get(
                hp_type, 0
            ) + I.hardpoint_slots(hardpoint)
        for hp_type, used in usage["hardpoints"].items():
            capacity = usage["hardpoint_capacity"].get(hp_type, 0)
            if used > capacity:
                usage["warnings"].append(
                    "{0} hardpoints {1}/{2}".format(hp_type, used, capacity)
                )

        usage["preferred_structure_slots"] = int(
            finite_number(structure_by_component.get(name))
        )
        usage["preferred_armor_slots"] = int(finite_number(armor_by_component.get(name)))
        usage["fixed_armor_slots"] = int(finite_number(fixed_armor_by_component.get(name)))
        components[name] = usage

    _apply_durability(components, quirk_lookup)

    # -- engine heat sinks --------------------------------------------------
    for entry in build.get("engine_heat_sinks") or ():
        item = data.item(entry.get("item_id") if isinstance(entry, dict) else entry)
        if not item:
            continue
        item_tonnage += I.item_tons(item)
        heat += I.item_heat(item)
        installed_heat_sinks += 1


    # -- upgrade slot placement --------------------------------------------
    total_slot_capacity = sum(
        int(finite_number(((definition.get("components") or {}).get(name) or {}).get("slots")))
        for name in COMPONENT_ORDER
    )
    base_slot_usage = sum(usage["slots"] for usage in components.values())
    required_upgrade_slots = required_structure_slots + required_armor_slots
    reserved_usage = base_slot_usage + required_upgrade_slots
    upgrade_free_slots = max(0, total_slot_capacity - reserved_usage)

    for name, usage in components.items():
        slot_limit = usage["slot_limit"]
        available = max(0, slot_limit - usage["slots"])
        structure_slots = usage["preferred_structure_slots"]
        armor_slots = usage["preferred_armor_slots"]
        component_upgrade_slots = structure_slots + armor_slots
        fixed_armor_slots = usage["fixed_armor_slots"]
        floating = component_upgrade_slots - fixed_armor_slots
        occupied_floating = min(
            floating, max(0, available - fixed_armor_slots - upgrade_free_slots)
        )
        usage["occupied_upgrade_slots"] = fixed_armor_slots + occupied_floating
        usage["movable_upgrade_slots"] = component_upgrade_slots - usage["occupied_upgrade_slots"]
        usage["structure_slots"] = structure_slots
        usage["armor_slots"] = armor_slots
        usage["slots"] += usage["occupied_upgrade_slots"]
        if slot_limit and usage["slots"] > slot_limit:
            usage["warnings"].append("Slots {0}/{1}".format(usage["slots"], slot_limit))
        usage["free_slots"] = max(0, slot_limit - usage["slots"])

    if structure_unallocated:
        warnings.append(
            "{0} structure slot(s) could not be placed".format(structure_unallocated)
        )
    if armor_unallocated:
        warnings.append("{0} armor slot(s) could not be placed".format(armor_unallocated))

    used_slots = reserved_usage
    free_slots = max(0, total_slot_capacity - used_slots)

    # -- tonnage -------------------------------------------------------------
    structure_upgrade = data.item((build.get("upgrades") or {}).get("structure"))
    structure_tons = B.structure_upgrade_tonnage(max_tons, structure_upgrade)
    armor_tons = B.armor_tonnage(armor_points, armor_upgrade)
    used_tons = structure_tons + item_tonnage + armor_tons
    free_tons = max_tons - used_tons
    over_by = used_tons - max_tons
    is_overweight = bool(max_tons) and over_by > TONNAGE_EPSILON
    if is_overweight:
        # Show enough precision to explain a small overage that would otherwise
        # round to a tidy-looking "50.00 / 50.00".
        places = 2 if over_by >= 0.005 else 4
        warnings.append(
            "Overweight by {0:.{2}f}t ({1:.{2}f} / {3:.2f})".format(
                over_by, used_tons, places, max_tons
            )
        )

    # -- heat sinks and jump jets -------------------------------------------
    engine_included = I.engine_included_heat_sinks(engine)
    heat_sink_upgrade = data.item((build.get("upgrades") or {}).get("heatsinks"))
    is_double = "double" in str((heat_sink_upgrade or {}).get("display_name") or "").lower()
    total_heat_sinks = engine_included + installed_heat_sinks
    heat_dissipation, heat_capacity = _heat_system(
        _heat_sink_item(data, build, heat_sink_upgrade), total_heat_sinks, quirk_lookup
    )

    # Omnipods can carry jump jets of their own, so the chassis' fixed equipment
    # counts towards the total as much as anything the pilot bolted on.
    jump_jets = len(jump_jet_items)
    jump_jet_slot_bonus = sum(
        max(0.0, finite_number(quirk.get("value")))
        for quirk in quirks
        if str(quirk.get("name") or "").lower() == "jumpjetslots_additive"
    )
    jump_jet_limit = max(0, int(finite_number(stats.get("MaxJumpJets")) + jump_jet_slot_bonus))
    if jump_jets > jump_jet_limit:
        warnings.append("Jump jets {0}/{1}".format(jump_jets, jump_jet_limit))

    # Front and rear armor share one pool per torso, so each cap counts once.
    max_armor_points = sum(usage["max_armor"] for usage in components.values())

    if engine:
        rating = I.engine_rating(engine)
        min_rating = int(finite_number(stats.get("MinEngineRating")))
        max_rating = int(finite_number(stats.get("MaxEngineRating")))
        if (min_rating and rating < min_rating) or (max_rating and rating > max_rating):
            warnings.append(
                "Engine {0} outside {1}-{2}".format(rating, min_rating, max_rating)
            )
    else:
        warnings.append("No engine installed")

    for name, usage in components.items():
        for warning in usage["warnings"]:
            warnings.append("{0}: {1}".format(usage["label"], warning))

    return {
        "mech": {
            "id": mech.get("id"),
            "name": mech.get("name"),
            "display_name": mech.get("display_name"),
            "chassis": mech.get("chassis"),
            "faction": mech.get("faction"),
            "weight_class": mech.get("weight_class"),
            "max_tons": max_tons,
            "is_omnimech": B.has_fixed_omnipods(data, mech),
            "masc": B.can_equip_masc(mech),
        },
        "tonnage": {
            "max": _round(max_tons, 2),
            "used": _round(used_tons, 2),
            "free": _round(free_tons, 4),
            "equipment": _round(item_tonnage, 2),
            "structure": _round(structure_tons, 2),
            "armor": _round(armor_tons, 2),
            "over_by": _round(max(0.0, over_by), 4),
            "overweight": is_overweight,
        },
        "slots": {
            "total": total_slot_capacity,
            "used": used_slots,
            "free": free_slots,
            "structure_upgrade": required_structure_slots,
            "armor_upgrade": required_armor_slots,
        },
        "armor": {
            "points": armor_points,
            "max_points": max_armor_points,
            "tons": _round(armor_tons, 2),
            "per_ton": finite_number(
                (armor_upgrade or {}).get("stats", {}).get("armorPerTon"), 32.0
            ),
        },
        "heat": {
            "alpha_heat": _round(heat, 3),
            "heat_sinks": total_heat_sinks,
            "engine_heat_sinks": engine_included,
            "external_heat_sinks": installed_heat_sinks,
            "double": is_double,
            "dissipation": heat_dissipation,
            "capacity": heat_capacity,
        },
        "firepower": {
            "alpha_damage": _round(alpha, 3),
            "ammo_shots": _round(ammo_shots, 0),
        },
        "weapons": _weapon_metrics(
            data, weapon_items, quirks, modules, heat_dissipation, heat_capacity
        ),
        "ammo": _ammo_table(data, armed_items, ammo_items, quirks, modules, build),
        "movement": _movement(definition, engine, max_tons, quirk_lookup),
        "engine": _describe_engine(engine),
        "jump_jets": {
            "installed": jump_jets,
            "limit": jump_jet_limit,
            "height": _jump_jet_height(jump_jet_items, max_tons),
        },
        "components": components,
        "quirks": quirks,
        "warnings": warnings,
        "valid": not warnings,
    }


def _jump_jet_height(items: List[Dict[str, Any]], max_tons: float) -> float:
    """How high the mech gets off the ground, in metres.

    The jets accelerate the chassis for as long as they burn, then it coasts to
    an apex. All of it is carried by the chassis' tonnage, which is why the same
    jets lift a light far higher than an assault, and why this is the figure
    that decides whether another jet is worth its ton.

    A mech's jump jets are always of one class, since the game picks the class
    by chassis tonnage, so the burn profile is read off the first of them.

    Ported from `calcJumpHeight` in MechDB, which this reproduces exactly on
    every build checked. Note that MechDB leaves jump jet quirks out of the
    figure even where it lists them, and so does this: a Highlander HGN-732
    reads 49.7m there with `jumpjets_initialthrust_multiplier` +200% on it.
    """
    if not items or max_tons <= 0:
        return 0.0

    stats = items[0].get("stats") or {}
    count = len(items)
    thrust = finite_number(stats.get("boost_z"))
    initial_thrust = finite_number(stats.get("boost_instant"))
    burn = finite_number(stats.get("duration"))

    # The mech is still climbing when the jets cut out, so the apex lands a
    # little after the burn ends; that extra stretch is the coast.
    apex = burn + 0.8 * count * burn * thrust / (4 * JUMP_GRAVITY * max_tons)
    coast = apex - burn
    climb = (
        burn * initial_thrust + 0.8 * burn * count * thrust * (apex - burn / 2)
    ) / max_tons

    return _round(climb - 2 * JUMP_GRAVITY * coast ** 2, 2)


def _heat_sink_item(
    data: GameData, build: Dict[str, Any], upgrade: Optional[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """The sink whose stats the whole heat system is read from.

    Normally the one the chosen upgrade names, but a build part-way through a
    change can carry sinks the upgrade does not match yet, so an installed one
    stands in rather than leaving the mech with no heat system at all.
    """
    compatible = data.item(((upgrade or {}).get("stats") or {}).get("compatibleHeatSink"))
    if I.is_heat_sink(compatible):
        return compatible
    for component in (build.get("components") or {}).values():
        for entry in component.get("items") or ():
            item = data.item(entry.get("item_id"))
            if I.is_heat_sink(item):
                return item
    for entry in build.get("engine_heat_sinks") or ():
        item = data.item(entry.get("item_id") if isinstance(entry, dict) else entry)
        if I.is_heat_sink(item):
            return item
    return None


def _heat_system(
    sink: Optional[Dict[str, Any]], total_heat_sinks: int, quirk_lookup: Dict[str, float]
) -> tuple:
    """Dissipation per second and heat capacity for a count of heat sinks.

    MWO pools the first ten heat sinks as the engine's own wherever they sit,
    and they are worth noticeably more than the ones past them — a clan double
    carries 2.0 heat of capacity inside that pool against 0.5 outside it. The
    per-sink figures are the item's own `engineCooling`/`cooling` and
    `engineHeatbase`/`heatbase`, so single, double and clan double all fall out
    of the data rather than being spelled out here. Ported from
    `simulationHeatSystemFromSink` in the reference client.

    The capacity quirk scales the 30-point base and the sinks past the tenth,
    but not the engine pool.
    """
    stats = (sink or {}).get("stats") or {}
    engine_sinks = min(10, total_heat_sinks)
    external_sinks = max(0, total_heat_sinks - 10)
    capacity_quirk = quirk_multiplier(quirk_lookup, ["maxheat_multiplier"])

    dissipation = (
        engine_sinks * finite_number(stats.get("engineCooling"))
        + external_sinks * finite_number(stats.get("cooling"))
    ) * quirk_multiplier(quirk_lookup, ["heatdissipation_multiplier"])
    capacity = (
        30.0 * capacity_quirk
        + engine_sinks * abs(finite_number(stats.get("engineHeatbase")))
        + external_sinks * abs(finite_number(stats.get("heatbase"))) * capacity_quirk
    )
    return _round(dissipation, 3), _round(capacity, 2)


def _ammo_pool(item: Optional[Dict[str, Any]], artemis: bool) -> str:
    """Which magazine a launcher draws from.

    Artemis-guided missiles take their own ammo, so the upgrade moves a whole
    missile loadout onto a different pool.
    """
    stats = (item or {}).get("stats") or {}
    if artemis:
        guided = str(stats.get("artemisAmmoType") or "")
        if guided:
            return guided
    return str(stats.get("ammoType") or "")


def _ammo_table(
    data: GameData,
    armed_items: List[Dict[str, Any]],
    ammo_items: List[Dict[str, Any]],
    quirks: List[Dict[str, Any]],
    modules: List[Dict[str, Any]],
    build: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """What each weapon that needs ammo is actually carrying.

    A single total hides the question that matters, which is which gun runs dry
    first. Weapons sharing a magazine drain it together, so the rounds are
    split between them in proportion to what one alpha of each costs, and every
    weapon on that pool reports the same number of shots — a mech with an
    LRM 10 and an LRM 20 empties both at the same moment.

    AMS is included, unlike everywhere else in this module: it eats ammo like
    anything else, and running it dry is a real cost. Ported from
    `calcAmmoAmounts` in MechDB.
    """
    artemis = bool((build.get("upgrades") or {}).get("artemis"))

    pools: Dict[str, float] = {}
    for item in ammo_items:
        kind = str((item.get("stats") or {}).get("type") or "")
        pools[kind] = pools.get(kind, 0.0) + W.effective_ammo_shots(item, quirks)

    # Grouped by item, so four of the same launcher are one row. Insertion
    # order keeps the table in the order the build mounts them. Weapons that
    # need no ammo are listed too, with nothing in the ammo columns, so the
    # table doubles as the armament at a glance.
    groups: Dict[Any, List[Dict[str, Any]]] = {}
    for item in armed_items:
        groups.setdefault(item.get("id"), []).append(item)

    # Rounds one alpha of everything on a pool costs.
    demand: Dict[str, float] = {}
    for items in groups.values():
        pool = _ammo_pool(items[0], artemis)
        if pool:
            demand[pool] = demand.get(pool, 0.0) + _rounds_per_alpha(items)

    rows = []
    for items in groups.values():
        item = items[0]
        pool = _ammo_pool(item, artemis)
        total = demand.get(pool) or 0.0
        row = {
            "id": item.get("id"),
            "display_name": I.item_display_name(item),
            "category": item_category(item),
            "count": len(items),
            "rounds": None,
            "shots": None,
            "damage": None,
        }
        if pool and total:
            carried = pools.get(pool, 0.0)
            rounds = _js_round(carried * _rounds_per_alpha(items) / total)
            row["rounds"] = rounds
            # The same for every weapon on the pool, because they share it.
            row["shots"] = _js_round(carried / total)
            row["damage"] = _js_round(_magazine_damage(data, item, modules, rounds))
        rows.append(row)
    return rows


def _magazine_damage(
    data: GameData, item: Dict[str, Any], modules: List[Dict[str, Any]], rounds: int
) -> float:
    """What a full magazine of this weapon is worth in damage.

    An AMS states its damage per second of fire rather than per volley, so its
    rate of fire is what turns it into damage a round. Everything else states
    one volley, which its missiles or shells divide between them.

    Multiplied before it is divided, which looks arbitrary and is not: at half
    a point the rounding goes either way, and this is the order the reference
    uses. An SRM 6 and a pair of SRM 2s both carry 322.5 points of damage in
    150 rounds, and MechDB shows 322 for the one and 323 for the other purely
    because of where the floating point lands.
    """
    stats = item.get("stats") or {}
    damage = W.weapon_total_damage(data, item, True, modules)
    if I.is_ams_weapon(item):
        return rounds * damage / (finite_number(stats.get("rof")) or 1.0)
    return rounds * damage / (finite_number(stats.get("numFiring")) or 1.0)


def _rounds_per_alpha(items: List[Dict[str, Any]]) -> float:
    """Rounds one trigger pull of a group of identical weapons costs."""
    volley = finite_number((items[0].get("stats") or {}).get("numFiring")) or 1.0
    return volley * len(items)


def _js_round(value: float) -> int:
    """Half up, the way the reference rounds. Python's own round goes to even."""
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


# The game's heat model ticks 30 times a second, and so does this simulation.
HEAT_TICKS_PER_SECOND = 30


def _alpha_heat_peak(rates: List[Dict[str, float]], dissipation: float) -> float:
    """The most heat an alpha strike puts on the mech at once.

    Not simply the sum: a beam weapon pays its heat out across its burn, and
    the sinks are shedding the whole time, so a loadout of lasers never holds
    all of it at once. The peak is what matters, because that is what has to
    fit under the heat cap. Weapons that fire instantly still dump everything
    on the first tick, where nothing has dissipated yet, so for a loadout of
    autocannons and missiles the peak is the sum.

    Ported from `calcAlphaHeat` in MechDB, which this reproduces exactly on
    every build checked, except where MechDB's own handling of machine guns
    and rotary autocannons collapses to zero — see `_weapon_metrics`.
    """
    heat = 0.0
    peak = 0.0
    tick = 0
    firing = True

    while firing:
        firing = False
        if heat > 0:
            heat -= dissipation / HEAT_TICKS_PER_SECOND
        for rate in rates:
            burn_ticks = rate["duration"] * HEAT_TICKS_PER_SECOND
            if burn_ticks > tick or tick == 0:
                firing = True
                heat += rate["heat"] if rate["duration"] == 0 else rate["heat"] / burn_ticks
        peak = max(peak, heat)
        tick += 1

    return peak


def _sustained_dps(rates: List[Dict[str, float]], dissipation: float) -> float:
    """Damage the mech can keep putting out indefinitely.

    The heat sinks are a budget, and it is spent on the most heat-efficient
    weapons first: every weapon that fits inside what is left of the budget
    fires on cooldown, the first one that does not fit is throttled to whatever
    remains, and the rest stay cold. A mixed loadout therefore sustains more
    than a flat throttle would suggest, because the efficient guns keep running
    while only the hot ones are held back. Ported from `calcSustainedDps` in
    MechDB.
    """
    budget = dissipation
    total = 0.0

    for rate in sorted(rates, key=lambda rate: rate["dph"], reverse=True):
        if budget >= rate["hps"]:
            # Free of charge, or paid for in full.
            total += rate["dps"]
            budget -= rate["hps"]
        elif budget > 0:
            total += rate["dps"] * budget / rate["hps"]
            break
        else:
            break

    return total


def _weapon_metrics(
    data: GameData,
    weapon_items: List[Dict[str, Any]],
    quirks: List[Dict[str, Any]],
    modules: List[Dict[str, Any]],
    dissipation: float,
    heat_capacity: float,
) -> Dict[str, Any]:
    """How fast the loadout puts out damage, and whether it can keep that up.

    `dps` is every weapon firing the moment it comes off cooldown, which is only
    sustainable while the heat sinks keep up; `sustained_dps` is what survives
    the heat budget. Heat efficiency is the share of the loadout's heat per
    second the mech can actually dissipate.

    Alpha heat here is the peak an alpha actually reaches, quirk-aware and
    weapons-only — unlike `heat.alpha_heat`, which is a flat sum of raw item
    heat across the whole build and is held to reference parity.

    AMS is left out throughout, as it is everywhere else in this block. MechDB
    counts it in alpha heat, but no build checked has an AMS whose heat changes
    the figure.
    """
    rates: List[Dict[str, float]] = []

    for item in weapon_items:
        expected = WS.weapon_expected_cooldown(item, quirks, modules)
        cycle = max(
            WS.MINIMUM_CYCLE_SECONDS,
            expected if expected is not None else WS.weapon_timing(item, quirks, modules)["cycle"],
        )
        item_heat = WS.weapon_heat(data, item, quirks)
        damage = W.weapon_total_damage(data, item, True, modules)
        rates.append(
            {
                "heat": item_heat,
                # How long the heat takes to arrive. Continuous weapons report
                # 0 here and so land on the first tick, which is what keeps a
                # rotary autocannon's heat visible at all.
                "duration": WS.weapon_timing(item, quirks, modules)["duration"],
                "dps": damage / cycle,
                # Machine guns, rotaries and beam lasers state their heat per
                # second already, so dividing by the cycle would count the
                # cooldown twice.
                "hps": item_heat if WS.is_continuous_per_second(item) else item_heat / cycle,
                # Damage per unit of heat, which is the order the heat budget is
                # spent in. A weapon that costs nothing goes first.
                "dph": damage / item_heat if item_heat > 0 else float("inf"),
            }
        )

    dps = sum(rate["dps"] for rate in rates)
    hps = sum(rate["hps"] for rate in rates)
    alpha_heat = _alpha_heat_peak(rates, dissipation)

    # A loadout that generates no more heat than it sheds runs flat out. The
    # epsilon keeps one that matches its cooling exactly from reading 99.9%.
    efficiency = (
        100.0
        if hps <= dissipation + 0.0001
        else max(0.0, min(100.0, dissipation / hps * 100))
    )

    return {
        "alpha_heat": _round(alpha_heat, 3),
        "alpha_heat_percent": (
            _round(alpha_heat / heat_capacity * 100, 1) if heat_capacity > 0 else 0.0
        ),
        "dps": _round(dps, 2),
        "sustained_dps": _round(_sustained_dps(rates, dissipation), 2),
        "hps": _round(hps, 2),
        "heat_efficiency": _round(efficiency, 1),
    }


def _movement(
    definition: Dict[str, Any],
    engine: Optional[Dict[str, Any]],
    max_tons: float,
    quirk_lookup: Dict[str, float],
) -> Dict[str, Any]:
    """Top speed in kph, forward and reverse.

    Speed is the engine rating spread over the chassis' tonnage, scaled by the
    chassis' own `MaxMovementSpeed`. Reverse is that times the chassis'
    `ReverseSpeedMultiplier`. Quirks and pilot skills (Speed Tweak) arrive as
    `mechtopspeed_multiplier`, which applies to both directions, and
    `reversespeed_multiplier`, which applies to reverse only.
    """
    movement = definition.get("movement") or {}
    rating = I.engine_rating(engine) if engine else 0
    base_speed = (
        finite_number(movement.get("MaxMovementSpeed")) * rating / max_tons
        if max_tons and rating
        else 0.0
    )
    reverse_ratio = finite_number(movement.get("ReverseSpeedMultiplier"))
    top_speed_multiplier = quirk_multiplier(quirk_lookup, ["mechtopspeed_multiplier"])

    forward = base_speed * top_speed_multiplier
    reverse = (
        base_speed
        * reverse_ratio
        * top_speed_multiplier
        * quirk_multiplier(quirk_lookup, ["reversespeed_multiplier"])
    )

    return {
        "base_speed": _round(base_speed, 2),
        "speed": _round(forward, 2),
        "reverse_speed": _round(reverse, 2),
    }


# Component codes as they appear in durability quirk names, plus the rear
# variants used by the torsos.
_DURABILITY_CODES = {
    "head": ("hd", None),
    "left_arm": ("la", None),
    "left_torso": ("lt", "ltr"),
    "centre_torso": ("ct", "ctr"),
    "right_torso": ("rt", "rtr"),
    "right_arm": ("ra", None),
    "left_leg": ("ll", None),
    "right_leg": ("rl", None),
}


def _apply_durability(
    components: Dict[str, Dict[str, Any]], quirk_lookup: Dict[str, float]
) -> None:
    """Effective armor and structure after quirks and durability skills.

    Additive quirks raise the value directly; the skill multipliers scale the
    total and floor it. Neither changes how many points may be allocated - a
    component's capacity is fixed by its internals.
    """
    armor_skill = finite_number(quirk_lookup.get("increasedarmor_multiplier"))
    structure_skill = finite_number(quirk_lookup.get("increasedstructure_multiplier"))

    for name, usage in components.items():
        code, rear_code = _DURABILITY_CODES.get(name, (None, None))
        if not code:
            continue

        front_bonus = quirk_add(quirk_lookup, "armorresist", code)
        rear_bonus = (
            finite_number(quirk_lookup.get("armorresist_all_additive"))
            + finite_number(quirk_lookup.get("armorresist_{0}_additive".format(rear_code)))
            if rear_code
            else 0.0
        )
        structure_bonus = quirk_add(quirk_lookup, "internalresist", code)

        front = max(0.0, usage["armor"] + front_bonus)
        rear = max(0.0, usage["rear_armor"] + rear_bonus)
        total_before = front + rear
        total_after = durability_skill_final_value(total_before, armor_skill)

        structure_before = usage["structure"] + structure_bonus
        structure_after = durability_skill_final_value(structure_before, structure_skill)

        usage["effective_armor"] = int(front + (total_after - total_before)) if rear_code else int(total_after)
        usage["effective_rear_armor"] = int(rear) if rear_code else 0
        usage["effective_structure"] = int(structure_after)


def _component_quirks(
    quirks: List[Dict[str, Any]], component: str
) -> List[Dict[str, Any]]:
    """Quirks that apply to one component, e.g. `armor_rt_additive` on the right torso."""
    code = COMPONENT_QUIRK_CODES.get(component)
    if not code:
        return []
    return [quirk for quirk in quirks if quirk_family(quirk.get("name")) == code]


def _installed_modules(
    data: GameData, definition: Dict[str, Any], build: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Every `module` item mounted on the mech, fixed or installed.

    Only these can rewrite weapon stats, so they are collected once per
    calculation and threaded through the damage helpers.
    """
    modules: List[Dict[str, Any]] = []
    for name in COMPONENT_ORDER:
        comp_def = (definition.get("components") or {}).get(name) or {}
        build_comp = (build.get("components") or {}).get(name) or {}
        item_ids = list(comp_def.get("fixed") or []) + [
            entry.get("item_id") for entry in build_comp.get("items") or ()
        ]
        for item_id in item_ids:
            item = data.item(item_id)
            if item and item.get("item_type") == "module":
                modules.append(item)
    return modules


def item_category(item: Dict[str, Any]) -> str:
    """Coarse class used to colour an item in the slot grid.

    Domain knowledge, so it lives here rather than being re-derived from item
    names in the stylesheet.
    """
    if I.is_engine(item):
        return "engine"
    if I.is_heat_sink(item):
        return "heatsink"
    if I.is_ammo(item):
        return "ammo-{0}".format(I.ammo_class(item) or "other")
    if I.is_jump_jet(item):
        return "jumpjet"
    if I.is_weapon(item):
        return "weapon-{0}".format(I.equipment_hardpoint_type(item) or "other")
    if I.is_ecm(item):
        return "ecm"
    if item.get("item_type") == "internal":
        return "internal"
    if item.get("item_type") == "masc":
        return "masc"
    return "equipment"


SENSOR_CTYPES = ("CTargetingComputerStats", "CBAPStats", "CClanBAPStats", "CClanLightBAPStats")


def catalogue_group(item: Dict[str, Any]) -> str:
    """Shelf an item sits on in the equipment catalogue.

    Weapons and ammo shelve by weapon class; equipment splits into ECM, sensor
    (probes and targeting computers) and misc, the way MechDB's warehouse
    lays them out. Everything else is one shelf per item type.
    """
    if I.is_weapon(item):
        return I.equipment_hardpoint_type(item) or "other"
    if I.is_ammo(item):
        return I.ammo_class(item) or "other"
    if I.is_ecm(item):
        return "ecm"
    if item.get("ctype") in SENSOR_CTYPES:
        return "sensor"
    item_type = str(item.get("item_type") or "")
    if item_type == "module":
        return "misc"
    return item_type or "other"


def _describe_item(data: GameData, item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "category": item_category(item),
        "id": item.get("id"),
        "name": item.get("name"),
        "display_name": I.item_display_name(item),
        "item_type": item.get("item_type"),
        "family": item.get("family"),
        "slots": I.item_slots(item),
        "tons": _round(I.item_tons(item)),
        "heat": _round(W.weapon_heat(data, item) if I.is_weapon(item) else I.item_heat(item)),
        "hardpoint_type": I.equipment_hardpoint_type(item),
        "damage": _round(W.weapon_total_damage(data, item)) if I.is_weapon(item) else None,
    }


def _describe_engine(engine: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not engine:
        return None
    return {
        "id": engine.get("id"),
        "display_name": I.item_display_name(engine),
        "rating": I.engine_rating(engine),
        "tons": _round(I.item_tons(engine)),
        "slots": I.item_slots(engine),
        "side_slots": I.engine_side_slots(engine),
        "included_heat_sinks": I.engine_included_heat_sinks(engine),
        "heat_sink_capacity": I.engine_additional_heat_sink_capacity(engine),
    }
