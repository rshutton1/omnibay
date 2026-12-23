"""What the mech browser filters on, worked out ahead of time.

The browser has to filter every variant without booting Python, so anything it
can ask about is resolved here and written into the mech index at build time.

Every answer describes the variant as it ships: an omnimech is judged on its
stock pods, not on what it could be rebuilt into.
"""
from typing import Any, Dict, Iterable, List, Tuple

from omnibay import build as B
from omnibay import items as I
from omnibay.loader import GameData
from omnibay.quirks import (
    LOWER_IS_BETTER_FAMILIES,
    finite_number,
    normalize_quirk_name,
    quirk_family,
    quirk_multiplier,
    quirk_values,
)

# (label, is a percentage): the unit is part of the identity because the game
# has both a flat and a percentage "Torso Yaw Angle".
QuirkKey = Tuple[str, bool]


def add_search_fields(
    data: GameData, summaries: Iterable[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return `(mechs, quirks)`: the summaries extended, and the quirk catalogue.

    Each mech's `quirks` maps a position in the catalogue to a value, which
    keeps some seventeen thousand quirk labels out of the index.
    """
    mechs: List[Dict[str, Any]] = []
    found: List[Dict[QuirkKey, float]] = []
    catalogue: Dict[QuirkKey, Dict[str, Any]] = {}

    for summary in summaries:
        mech = data.mech(summary["id"])
        build = B.build_from_stock_loadout(data, mech)
        quirks = B.effective_quirks(data, mech, build)
        mechs.append({**summary, **_capabilities(data, mech, build, quirks)})
        found.append(_searchable_quirks(quirks, catalogue))

    order = sorted(catalogue, key=lambda key: catalogue[key]["label"].casefold())
    position = {key: index for index, key in enumerate(order)}
    for mech_entry, values in zip(mechs, found):
        mech_entry["quirks"] = {str(position[key]): value for key, value in values.items()}
    return mechs, [catalogue[key] for key in order]


def _capabilities(
    data: GameData, mech: Dict[str, Any], build: Dict[str, Any], quirks: List[Dict[str, Any]]
) -> Dict[str, Any]:
    definition = B.effective_definition(data, mech, build)
    stats = definition.get("stats") or {}
    movement = definition.get("movement") or {}
    values = quirk_values(quirks)

    mounts: Dict[str, Dict[str, int]] = {}
    ecm = _flag(stats, "CanEquipECM")
    for name, component in definition["components"].items():
        for hardpoint in component["hardpoints"]:
            hp_type = I.hardpoint_type(hardpoint)
            if hp_type:
                places = mounts.setdefault(hp_type, {})
                places[name] = places.get(name, 0) + I.hardpoint_slots(hardpoint)
        # ECM is a flag on whichever component, or pod, has room for the suite.
        pod = data.omnipod(((build.get("components") or {}).get(name) or {}).get("omnipod"))
        ecm = ecm or _flag(component, "CanEquipECM") or _flag(pod or {}, "CanEquipECM")

    max_tons = finite_number(stats.get("MaxTons"))
    top_speed = (
        finite_number(movement.get("MaxMovementSpeed"))
        * finite_number(stats.get("MaxEngineRating"))
        / max_tons
        * quirk_multiplier(values, ["mechtopspeed_multiplier"])
        if max_tons
        else 0.0
    )

    return {
        "mounts": mounts,
        "ecm": ecm,
        "masc": _flag(stats, "CanEquipMASC"),
        # Pods bring their own jets, and raise the limit to match with a quirk.
        "jump_jets": int(
            finite_number(stats.get("MaxJumpJets"))
            + max(0.0, values.get("jumpjetslots_additive", 0.0))
        ),
        "top_speed": round(top_speed, 1),
        "variant_type": _variant_type(stats),
    }


def _searchable_quirks(
    quirks: List[Dict[str, Any]], catalogue: Dict[QuirkKey, Dict[str, Any]]
) -> Dict[QuirkKey, float]:
    """One value per label, registering labels not seen before.

    The game gives a few quirks the same label ("PULSE LASER RANGE" is both an
    Inner Sphere and a generic quirk). They are one thing to search for, and
    the better value stands for both so a mech is never oversold by adding them.
    """
    values: Dict[QuirkKey, float] = {}
    for quirk in quirks:
        value = finite_number(quirk.get("value"))
        if not value:
            continue
        name = normalize_quirk_name(quirk.get("name"))
        percent = name.endswith("_multiplier")
        label = str(quirk.get("display_name") or name)
        key = (label.casefold(), percent)
        lower_is_better = quirk_family(name) in LOWER_IS_BETTER_FAMILIES
        catalogue.setdefault(
            key, {"label": label, "percent": percent, "lower_is_better": lower_is_better}
        )
        value = round(value * 100 if percent else value, 3)
        better = min if lower_is_better else max
        values[key] = better(values[key], value) if key in values else value
    return values


def _flag(source: Dict[str, Any], name: str) -> bool:
    """Read a capability flag, whose capitalisation the game files vary."""
    wanted = name.lower()
    return any(
        str(key).lower() == wanted and finite_number(value) > 0 for key, value in source.items()
    )


def _variant_type(stats: Dict[str, Any]) -> str:
    """`standard`, `hero`, `champion`, `special`, ... in lower case."""
    for key, value in stats.items():
        if str(key).lower() in ("varianttype", "type") and value:
            return str(value).lower()
    return "standard"
