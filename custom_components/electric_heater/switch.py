"""Interrupteur Mode Vacances (un par bâtiment)."""
from __future__ import annotations

from datetime import datetime, time
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .building import central_uid
from .const import (
    CENTRAL,
    CONF_VACATION_END_DATE,
    CONF_VACATION_MODE,
    DEFAULT_VACATION_MODE,
    DOMAIN,
    NO_OPTIONS,
    SIGNAL_VACATION_CHANGED,
    VACATION_MODES,
)
from .entity import CentralEntity


def _vacation_store(hass: HomeAssistant) -> dict[str, bool]:
    store: dict[str, bool] = hass.data.setdefault(DOMAIN, {}).setdefault("_vacation", {})
    return store


def is_vacation_active(hass: HomeAssistant, central_id: str | None) -> bool:
    """True si le mode Vacances est actif pour ce bâtiment."""
    if not central_id:
        return False
    return bool(_vacation_store(hass).get(central_id, False))


def set_vacation_active(hass: HomeAssistant, central_id: str, active: bool) -> bool:
    """Active ou désactive le mode Vacances pour un bâtiment et notifie son thermostat."""
    store = _vacation_store(hass)
    changed = bool(store.get(central_id, False)) != active
    store[central_id] = active
    if changed:
        async_dispatcher_send(hass, SIGNAL_VACATION_CHANGED.format(central_id))
    return changed


def parse_vacation_end(raw: Any) -> datetime | None:
    """Parse une date de fin de vacances (YYYY-MM-DD ou ISO datetime) en datetime locale.

    Une date seule (YYYY-MM-DD) expire à 23:59:59 de ce jour.
    """
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    tz = dt_util.DEFAULT_TIME_ZONE
    # Date seule YYYY-MM-DD
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            d = datetime.strptime(text, "%Y-%m-%d").date()
            return datetime.combine(d, time(23, 59, 59), tzinfo=tz)
        except ValueError:
            return None
    parsed = dt_util.parse_datetime(text)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed


def vacation_expired(raw: Any, now: datetime | None = None) -> bool:
    """True si une date de fin valide est renseignée et dépassée."""
    end = parse_vacation_end(raw)
    if end is None:
        return False
    ref = now or dt_util.now()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    return ref > end


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    if entry.data.get("type") != CENTRAL:
        return
    async_add_entities([VacationSwitch(hass, entry)])


class VacationSwitch(CentralEntity, SwitchEntity, RestoreEntity):
    """Interrupteur Mode Vacances du bâtiment."""

    _attr_has_entity_name = True
    _attr_translation_key = "mode_vacances"
    _attr_icon = "mdi:beach"

    entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = central_uid(entry, "mode_vacances")
        self._attr_is_on = is_vacation_active(hass, entry.entry_id)

    def _end_date_raw(self) -> str | None:
        val = (self.entry.options or NO_OPTIONS).get(
            CONF_VACATION_END_DATE, self.entry.data.get(CONF_VACATION_END_DATE)
        )
        return str(val).strip() if isinstance(val, str) and val.strip() else None

    def _vacation_mode(self) -> str:
        val = (self.entry.options or NO_OPTIONS).get(
            CONF_VACATION_MODE, self.entry.data.get(CONF_VACATION_MODE, DEFAULT_VACATION_MODE)
        )
        return str(val) if val in VACATION_MODES else DEFAULT_VACATION_MODE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "vacation_mode": self._vacation_mode(),
            "vacation_end_date": self._end_date_raw(),
            "central_entry_id": self.entry.entry_id,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if last := await self.async_get_last_state():
            restored = last.state == "on"
            if restored and vacation_expired(self._end_date_raw()):
                restored = False
            self._attr_is_on = restored
            set_vacation_active(self.hass, self.entry.entry_id, restored)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_VACATION_CHANGED.format(self.entry.entry_id),
                self._sync_from_store,
            )
        )

    @callback
    def _sync_from_store(self) -> None:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id)
        if current is not None:
            self.entry = current
        self._attr_is_on = is_vacation_active(self.hass, self.entry.entry_id)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._attr_is_on = True
        set_vacation_active(self.hass, self.entry.entry_id, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._attr_is_on = False
        set_vacation_active(self.hass, self.entry.entry_id, False)
        self.async_write_ha_state()
