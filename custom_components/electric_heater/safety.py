"""Sécurités : consigne max, surchauffe / radiateur désobéissant, détecteur instable."""
from __future__ import annotations
from typing import Any

import logging
import time

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import CONF_NOTIFY_SERVICE, DOMAIN, PRESET_FROST_PROTECTION, PRESET_OFF
from .fil_pilote import central_option

_LOGGER = logging.getLogger("custom_components.electric_heater")

CONF_MAX_SAFE_TEMP = "consigne_max_securite"
CONF_OVERHEAT_MARGIN = "marge_surchauffe"
CONF_UNSTABLE_COUNT = "seuil_detecteur_instable"
DEFAULT_MAX_SAFE_TEMP = 23.0
DEFAULT_OVERHEAT_MARGIN = 2.0
DEFAULT_UNSTABLE_COUNT = 5
OVERHEAT_DELAY = 180
DISOBEY_POWER_W = 10
# Plancher hors-gel d'un radiateur à fil pilote (~7 °C). La consigne HA peut
# descendre à 5 °C : on ne la suit pas en dessous de ce plancher, sinon une
# chauffe normale vers 7 °C serait prise pour une désobéissance.
FROST_HOLD_FLOOR = 7.0
# Sonde de pièce ≠ sonde du radiateur, plus l'hystérésis du hors-gel.
# En dessous de consigne + cette marge, la puissance maintient le hors-gel.
FROST_DISOBEY_MARGIN = 5.0
OVERHEAT_RATE = 1800
UNSTABLE_RATE = 6 * 3600
UNSTABLE_WINDOW = 3600
SIGNAL_ALERTS = f"{DOMAIN}_alerts"
EVENT_ALERT = f"{DOMAIN}_alerte"
_TITLE = "Chauffage fil pilote"


def max_safe_temp(hass: HomeAssistant, central_id: str | None = None) -> float:
    try:
        return float(central_option(hass, CONF_MAX_SAFE_TEMP, DEFAULT_MAX_SAFE_TEMP, central_id))
    except (TypeError, ValueError):
        return DEFAULT_MAX_SAFE_TEMP


def overheat_margin(hass: HomeAssistant, central_id: str | None = None) -> float:
    try:
        return float(central_option(hass, CONF_OVERHEAT_MARGIN, DEFAULT_OVERHEAT_MARGIN, central_id))
    except (TypeError, ValueError):
        return DEFAULT_OVERHEAT_MARGIN


def unstable_count(hass: HomeAssistant, central_id: str | None = None) -> int:
    try:
        return int(central_option(hass, CONF_UNSTABLE_COUNT, DEFAULT_UNSTABLE_COUNT, central_id))
    except (TypeError, ValueError):
        return DEFAULT_UNSTABLE_COUNT


def _temperature(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def order_forbids_heating(preset: str | None, current: Any, frost_target: Any = None) -> bool:
    """L'ordre fil pilote interdit-il une chauffe dans ces conditions ?

    Arrêt : oui, quelle que soit la température de la pièce.
    Hors-gel : non près de la consigne. Le radiateur régule lui-même et
    consomme pour tenir le hors-gel (souvent autour de 7 °C). La chauffe
    n'est anormale que si la pièce est nettement au-dessus de cette consigne.
    Sans température valide, on ne force pas l'arrêt : ce serait couper la
    protection hors-gel. Les autres ordres ont le droit de chauffer.
    """
    if preset == PRESET_OFF:
        return True
    if preset != PRESET_FROST_PROTECTION:
        return False
    room = _temperature(current)
    if room is None:
        return False
    frost = _temperature(frost_target)
    if frost is None or frost <= 0:
        frost = FROST_HOLD_FLOOR
    else:
        frost = max(frost, FROST_HOLD_FLOOR)
    return room > frost + FROST_DISOBEY_MARGIN


def clamp_target(hass: HomeAssistant, value: Any, central_id: str | None = None) -> Any:
    if not isinstance(value, (int, float)):
        return value
    return min(float(value), max_safe_temp(hass, central_id))


def alerts(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """{entry_id: {"piece", "surchauffe", "surchauffe_detail", "instable", "instable_detail"}}"""
    result: dict[str, dict[str, Any]] = hass.data.setdefault(DOMAIN, {}).setdefault("_alerts", {})
    return result


def set_alert(hass: HomeAssistant, entry_id: str, piece: str, kind: str, on: bool, detail: Any = None) -> bool:
    room = alerts(hass).setdefault(entry_id, {"piece": piece})
    room["piece"] = piece
    changed = bool(room.get(kind)) != on
    room[kind] = on
    room[f"{kind}_detail"] = detail if on else None
    if changed:
        async_dispatcher_send(hass, SIGNAL_ALERTS)
    return changed


def send_alert(
    hass: HomeAssistant, key: str, message: str, rate: float, data: dict[str, Any],
    central_id: str | None = None,
) -> None:
    """Événement + notification persistante + services notify du bâtiment (limité dans le temps)."""
    hass.bus.async_fire(EVENT_ALERT, {**data, "message": message})
    _LOGGER.warning("Alerte chauffage : %s", message)
    last = hass.data.setdefault(DOMAIN, {}).setdefault("_alert_sent", {})
    now = time.monotonic()
    if key in last and now - last[key] < rate:
        return
    last[key] = now
    persistent_notification.async_create(
        hass, message, title=_TITLE, notification_id=f"{DOMAIN}_{key}"
    )
    raw = central_option(hass, CONF_NOTIFY_SERVICE, [], central_id) or []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    for item in items:
        service = str(item).strip().removeprefix("notify.")
        if service and hass.services.has_service("notify", service):
            hass.async_create_task(
                hass.services.async_call("notify", service, {"title": _TITLE, "message": message})
            )
