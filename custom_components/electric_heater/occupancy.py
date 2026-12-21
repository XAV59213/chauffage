"""Presence : capteur, entités person / group choisies sur le thermostat."""
from __future__ import annotations
from typing import Any

import re

from homeassistant.core import HomeAssistant, State

from .const import CONF_PERSONS, NOT_PERSON_HINTS


_STRONG_HINTS = (
    "tablette", "tablet", "ipad", "iphone", "android", "mqtt", "telephone", "téléphone",
    "smartphone", "galaxy", "pixel", "macbook", "laptop", "chromecast", "freebox",
)

_ABSENT_STATES = {"off", "false", "not_home", "away", "personne", "0"}
_PRESENT_STATES = {"on", "true", "home"}


def _words(text: str) -> set[str]:
    return set(re.split(r"[^0-9a-zà-ÿ]+", text.lower())) - {""}


def is_real_person(state: State | None) -> bool:
    """Faux pour les entités person qui sont des appareils (Tablette, iPad, mqtt...) ou la maison."""
    if state is None:
        return False
    name = str(state.attributes.get("friendly_name") or "")
    words = _words(name) | _words(state.entity_id.split(".", 1)[-1])
    if any(hint in words for hint in NOT_PERSON_HINTS):
        return False
    # Indices forts collés au nom : ipadpapa, tablettep, iphonexav...
    flat = f"{name} {state.entity_id}".lower()
    return not any(hint in flat for hint in _STRONG_HINTS)


def tracked_persons(hass: HomeAssistant, data: dict[str, Any] | None) -> list[State]:
    """Personnes suivies : celles choisies dans la config, sinon les vraies personnes détectées."""
    chosen = list((data or {}).get(CONF_PERSONS) or [])
    if chosen:
        return [st for eid in chosen if (st := hass.states.get(eid)) is not None]
    return [st for st in hass.states.async_all("person") if is_real_person(st)]


def present_names(hass: HomeAssistant, data: dict[str, Any] | None) -> list[str]:
    return sorted(
        str(st.attributes.get("friendly_name") or st.entity_id)
        for st in tracked_persons(hass, data)
        if st.state == "home"
    )


def occupancy_count(hass: HomeAssistant, sensor_id: str | None) -> int:
    """Nombre de personnes présentes d'après une entité (sensor, binary_sensor, person, group)."""
    if not sensor_id:
        return 0
    state = hass.states.get(sensor_id)
    if not state or state.state in ("unknown", "unavailable"):
        return 0
    raw = str(state.state).strip().lower()
    domain = sensor_id.split(".", 1)[0]
    if domain == "person":
        return 1 if raw == "home" else 0
    if domain == "group":
        members = state.attributes.get("entity_id")
        if isinstance(members, (list, tuple)) and members:
            present = sum(
                1
                for mid in members
                if (mst := hass.states.get(str(mid))) is not None
                and str(mst.state).strip().lower() in _PRESENT_STATES
            )
            if present > 0:
                return present
        return 1 if raw in _PRESENT_STATES else 0
    try:
        return max(0, int(float(raw)))
    except (TypeError, ValueError):
        return 0 if raw in _ABSENT_STATES else 1


def occupancy_count_sources(hass: HomeAssistant, sources: list[str]) -> int:
    """Total des personnes présentes sur l'ensemble des sources de présence configurées."""
    return sum(occupancy_count(hass, eid) for eid in sources if eid)
