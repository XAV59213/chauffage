"""Climate : thermostat virtuel + radiateurs fil pilote."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.core import Context, Event, State
from datetime import datetime

import asyncio
from datetime import timedelta
import logging

from homeassistant.util import dt as dt_util
import time
from typing import Any, TYPE_CHECKING, cast

from homeassistant.components.climate import (  # type: ignore[attr-defined]  # réexports HA (compat 2025.1)
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED, PRECISION_TENTHS, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import Entity
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import central_device_info, room_device_info
from .const import (
    SIGNAL_BUILDING_RENAMED,
    NO_OPTIONS,
    DOMAIN,
    CONF_WINDOW_INVERT,
    CENTRAL_ENTITY_ID,
    CONF_CALENDAR_OFF_MODE,
    CONF_CALENDAR_ON_MODE,
    CONF_HEATING_CALENDAR,
    CONF_AWAY_DELAY,
    CONF_PRESENCE_AWAY_MODE,
    CONF_PRESENCE_ENTITIES,
    CONF_PRESENCE_SENSOR,
    CONF_REGULATE_ECO,
    CONF_VACATION_END_DATE,
    CONF_VACATION_MODE,
    DEFAULT_AWAY_DELAY,
    DEFAULT_REGULATE_ECO,
    DEFAULT_VACATION_MODE,
    SIGNAL_VACATION_CHANGED,
    VACATION_MODE_FROST,
    VACATION_MODE_OFF_GUARD,
    VACATION_MODES,
    CONF_TEMP_METHOD,
    CONF_TEMP_METHOD_AVERAGE,
    CONF_TEMPERATURE_SENSOR,
    CONF_HYSTERESIS,
    CONF_RESYNC_INTERVAL,
    CONF_WINDOW_MODE,
    CONF_WINDOW_OFF_DELAY,
    CALENDAR_OFF_MODES,
    DEFAULT_CALENDAR_OFF_MODE,
    DEFAULT_WINDOW_MODE,
    EVENT_CENTRAL_CHANGED,
    EVENT_CENTRAL_COMMAND,
    EVENT_ROOMS_CHANGED,
    EVENT_WINDOWS_CHANGED,
    HYSTERESIS,
    PRESET_COMFORT,
    PRESET_COMFORT_M1,
    PRESET_COMFORT_M2,
    PRESET_ECO,
    PRESET_FROST_PROTECTION,
    PRESET_LABELS,
    PRESET_OFF,
    PRESETS,
    RELAY_CHECK_DELAY,
    RESYNC_INTERVAL_MIN,
    SENSOR_KO_MESSAGE,
    SIGNAL_SETPOINTS_UPDATED,
    VERSION,
    WINDOW_MODES,
    WINDOW_OFF_DELAY,
)
from .stats import room_energy_sensor
from .building import (
    building_id,
    building_name,
    central_history_id,
    central_uid,
    get_central_entry,
    is_legacy_central,
)
from .fil_pilote import (
    central_entity_id,
    room_current_temp,
    any_window_open,
    apply_fil_pilote,
    central_window_open,
    entry_windows_open,
    expected_option,
    central_option,
    get_central_state,
    iter_room_entries,
    relay_available,
    relay_matches,
    resolve_with_fallback,
    room_fil_pilote_id,
    room_order,
    windows_from_entry,
)
from .temps import round_temp
from .hysteresis import hysteresis_for, order_heats, should_heat, vacation_guard_order
from .occupancy import occupancy_count_sources
from .switch import is_vacation_active, set_vacation_active, vacation_expired
from . import safety
from . import season as season_mod
from .history import ATTR_ENTRIES, describe_callers, find_power_sensor, format_context, get_history, own_context, read_power, resolve_who

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

# Ordres envoyés via les services HA ; pas de limite de parallélisme nécessaire.
PARALLEL_UPDATES = 0

# HA >= 2026.x : API climate « native_* » (anciens noms retirés en 2027.11).
_NATIVE_CLIMATE = hasattr(ClimateEntity, "native_temperature_unit")

_LOGGER = logging.getLogger(__name__)

# Délai de grâce au démarrage avant la sécurité sonde/relais indisponible.
STARTUP_GRACE_SECONDS = 120

SUPPORTED_FEATURES = (
    ClimateEntityFeature.TARGET_TEMPERATURE
    | ClimateEntityFeature.PRESET_MODE
    | ClimateEntityFeature.TURN_ON
    | ClimateEntityFeature.TURN_OFF
)

PRESET_TO_TEMP_KEY = {
    PRESET_COMFORT: "comfort",
    PRESET_COMFORT_M1: "comfort_m1",
    PRESET_COMFORT_M2: "comfort_m2",
    PRESET_ECO: "eco",
    PRESET_FROST_PROTECTION: "frost_protection",
}

ACTIVE_CALENDAR_STATES = {"on", "active", "true", "home"}
COMFORT_PRESETS = {PRESET_COMFORT, PRESET_COMFORT_M1, PRESET_COMFORT_M2}
# Du plus froid au plus chaud : une fenêtre ouverte ne peut que baisser l'ordre.
_PRESET_RANK = {
    PRESET_OFF: 0,
    PRESET_FROST_PROTECTION: 1,
    PRESET_ECO: 2,
    PRESET_COMFORT_M2: 3,
    PRESET_COMFORT_M1: 4,
    PRESET_COMFORT: 5,
}


def window_preset(preset: str, window_mode: str) -> str:
    """Ordre avec une fenêtre ouverte : le plus bas des deux."""
    if _PRESET_RANK.get(window_mode, 1) < _PRESET_RANK.get(preset, 5):
        return window_mode
    return preset


def _consignes(temps: dict[str, float]) -> dict[str, float | None]:
    return {
        PRESET_LABELS[PRESET_COMFORT]: temps.get("comfort"),
        PRESET_LABELS[PRESET_COMFORT_M1]: temps.get("comfort_m1"),
        PRESET_LABELS[PRESET_COMFORT_M2]: temps.get("comfort_m2"),
        PRESET_LABELS[PRESET_ECO]: temps.get("eco"),
        PRESET_LABELS[PRESET_FROST_PROTECTION]: temps.get("frost_protection"),
    }



class _TunablesMixin:
    """Réglages avancés lus sur le thermostat central (défauts = const.py)."""

    hass: HomeAssistant
    entry: ConfigEntry

    def _bid(self) -> str | None:
        """entry_id du central du bâtiment (le central lui-même, ou celui de la pièce)."""
        return building_id(getattr(self, "hass", None), self.entry)

    def _safe_write_ha_state(self) -> None:
        """Écrit l'état uniquement depuis la boucle d'événements."""
        try:
            self.hass.verify_event_loop_thread("electric_heater.write_state")
        except AttributeError:
            pass
        except RuntimeError:
            self.hass.loop.call_soon_threadsafe(cast(Entity, self).async_write_ha_state)
            return
        cast(Entity, self).async_write_ha_state()

    @property
    def max_temp(self) -> float:
        base = getattr(self, "_attr_max_temp", None) or 35.0
        return min(float(base), safety.max_safe_temp(self.hass, self._bid()))

    def _comfort_hyst(self) -> float:
        return float(central_option(self.hass, CONF_HYSTERESIS, HYSTERESIS[PRESET_COMFORT], self._bid()))

    def _window_off_delay(self) -> float:
        return float(central_option(self.hass, CONF_WINDOW_OFF_DELAY, WINDOW_OFF_DELAY, self._bid()))

    def _resync_interval(self) -> float:
        return max(1.0, float(central_option(self.hass, CONF_RESYNC_INTERVAL, RESYNC_INTERVAL_MIN, self._bid())))


def _r1(value: Any) -> Any:
    """Arrondi à 0,1 °C (évite 11.600000000000001)."""
    rounded = round_temp(value)
    return value if rounded is None else rounded


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    if entry.data.get("type") == "central":
        async_add_entities([CentralThermostat(hass, entry)])
    else:
        async_add_entities([RoomThermostat(hass, entry)])


class CentralThermostat(_TunablesMixin, ClimateEntity, RestoreEntity):
    """Thermostat virtuel : consigne visible en Auto et suivie par les radiateurs."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "central"
    if _NATIVE_CLIMATE:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = PRESETS
    _attr_supported_features = SUPPORTED_FEATURES
    _attr_precision = PRECISION_TENTHS

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        # Central historique : unique_id et entity_id inchangés ; autre bâtiment : préfixés.
        self._attr_unique_id = central_uid(entry)
        if is_legacy_central(entry):
            self.entity_id = CENTRAL_ENTITY_ID
        self._load_from_entry()
        self._current_temp: float | None = None
        self._target_temp: float | None = None
        self._preset_mode = PRESET_COMFORT
        self._have_mode = False
        self._hvac_mode = HVACMode.AUTO
        self._hvac_action = HVACAction.IDLE
        self._heating = False
        self._last_manual_preset = PRESET_COMFORT
        self._auto_eco_active = False
        # None = état du calendrier encore jamais connu
        self._calendar_active: bool | None = None
        self._manual_hold = False
        self._last_changer: str | None = None
        self._last_change: dict[str, Any] | None = None
        self._central_history = get_history(hass, central_history_id(entry), "Thermostat central")
        self._hors_saison = False
        self._user_off = False  # Off manuel : ne pas reprendre auto en fin de hors-saison
        self._season_info: dict[str, Any] = {}
        self._window_open = False
        self._window_delay: Callable[[], None] | None = None
        self._away_delay_unsub: Callable[[], None] | None = None
        self._unsub_temp: Callable[[], None] | None = None
        self._unsub_presence: Callable[[], None] | None = None
        self._unsub_calendar: Callable[[], None] | None = None
        self._unsub_windows: Callable[[], None] | None = None

    def _load_from_entry(self) -> None:
        data = self.entry.data
        self._load_temps()
        self._attr_min_temp = data["min_temp"]
        self._attr_max_temp = data["max_temp"]
        self._attr_target_temperature_step = data["temp_step"]
        self._temp_method = data.get(CONF_TEMP_METHOD, "reference")
        self._reference_sensor = data.get(CONF_TEMPERATURE_SENSOR)
        self._presence_sensor = data.get(CONF_PRESENCE_SENSOR)
        raw_pe = data.get(CONF_PRESENCE_ENTITIES) or []
        self._presence_entities: list[str] = [str(x) for x in raw_pe if x] if isinstance(raw_pe, (list, tuple)) else []
        self._calendar = data.get(CONF_HEATING_CALENDAR)
        on_mode = data.get(CONF_CALENDAR_ON_MODE, PRESET_COMFORT)
        off_mode = data.get(CONF_CALENDAR_OFF_MODE, DEFAULT_CALENDAR_OFF_MODE)
        away_mode = data.get(CONF_PRESENCE_AWAY_MODE, PRESET_ECO)
        window_mode = data.get(CONF_WINDOW_MODE, DEFAULT_WINDOW_MODE)
        self._calendar_on_mode = on_mode if on_mode in PRESETS else PRESET_COMFORT
        # Ancien réglage « Arrêt » hors calendrier → Eco (ne jamais éteindre le HVAC).
        if off_mode == PRESET_OFF or off_mode not in CALENDAR_OFF_MODES:
            off_mode = DEFAULT_CALENDAR_OFF_MODE
        self._calendar_off_mode = off_mode
        self._presence_away_mode = away_mode if away_mode in PRESETS else PRESET_ECO
        self._window_mode = window_mode if window_mode in WINDOW_MODES else DEFAULT_WINDOW_MODE

    def _load_temps(self) -> None:
        data = self.entry.data
        self._temps = {
            "comfort": _r1(data["comfort_temp"]),
            "comfort_m1": _r1(data["comfort_m1_temp"]),
            "comfort_m2": _r1(data["comfort_m2_temp"]),
            "eco": _r1(data["eco_temp"]),
            "frost_protection": _r1(data["frost_temp"]),
        }

    def _windows_live_open(self) -> bool:
        return central_window_open(self.hass, self.entry.entry_id) or entry_windows_open(self.hass, self.entry)

    def _cancel_window_delay(self) -> None:
        if self._window_delay:
            self._window_delay()
            self._window_delay = None

    def _cancel_away_delay(self) -> None:
        if self._away_delay_unsub:
            self._away_delay_unsub()
            self._away_delay_unsub = None

    def _away_delay_min(self) -> float:
        try:
            return max(0.0, float(central_option(self.hass, CONF_AWAY_DELAY, DEFAULT_AWAY_DELAY, self._bid())))
        except (TypeError, ValueError):
            return float(DEFAULT_AWAY_DELAY)

    def _regulate_eco(self) -> bool:
        return bool(central_option(self.hass, CONF_REGULATE_ECO, DEFAULT_REGULATE_ECO, self._bid()))

    def _vacation_mode(self) -> str:
        val = central_option(self.hass, CONF_VACATION_MODE, DEFAULT_VACATION_MODE, self._bid())
        return str(val) if val in VACATION_MODES else DEFAULT_VACATION_MODE

    def _vacation_end_date(self) -> str | None:
        val = central_option(self.hass, CONF_VACATION_END_DATE, None, self._bid())
        return str(val).strip() if isinstance(val, str) and val.strip() else None

    def _is_vacation(self) -> bool:
        return is_vacation_active(self.hass, self.entry.entry_id)

    def _check_vacation_expiry(self) -> None:
        if self._is_vacation() and vacation_expired(self._vacation_end_date()):
            _LOGGER.info("Mode Vacances expiré (date de fin dépassée) : désactivation")
            set_vacation_active(self.hass, self.entry.entry_id, False)

    def _presence_sources(self) -> list[str]:
        sources: list[str] = []
        if self._presence_sensor:
            sources.append(self._presence_sensor)
        for eid in self._presence_entities:
            if eid and eid not in sources:
                sources.append(eid)
        return sources

    def _central_motif(self) -> str:
        if self._is_vacation():
            return "vacances"
        if self._hors_saison:
            return "hors_saison"
        if self._hvac_mode == HVACMode.OFF:
            return "off"
        if self._window_open:
            return "fenetre"
        if self._auto_eco_active:
            return "absence"
        if self._hvac_mode == HVACMode.AUTO and not self._manual_hold and self._calendar:
            return "calendrier_actif" if self._calendar_active else "calendrier_inactif"
        return "manuel"

    def _temp_for_preset(self, preset: str) -> float:
        key = PRESET_TO_TEMP_KEY.get(preset, "comfort")
        return cast(float, self._temps.get(key, self._temps["comfort"]))

    def _effective_preset(self) -> str:
        """Ordre réellement suivi (priorités : Vacances > Fenêtre > Absence > Calendrier)."""
        if self._is_vacation():
            return (
                PRESET_FROST_PROTECTION
                if self._vacation_mode() == VACATION_MODE_FROST
                else PRESET_OFF
            )
        if self._hvac_mode == HVACMode.OFF:
            return PRESET_OFF
        if self._window_open:
            return window_preset(self._preset_mode, self._window_mode)
        return self._preset_mode

    def _persist_temps(self) -> None:
        # Consignes seules : l'écouteur de mise à jour ne recharge pas l'entrée.
        self.hass.config_entries.async_update_entry(
            self.entry,
            data={
                **self.entry.data,
                "comfort_temp": _r1(self._temps["comfort"]),
                "comfort_m1_temp": _r1(self._temps["comfort_m1"]),
                "comfort_m2_temp": _r1(self._temps["comfort_m2"]),
                "eco_temp": _r1(self._temps["eco"]),
                "frost_temp": _r1(self._temps["frost_protection"]),
            },
        )

    @callback
    def _on_setpoints_updated(self) -> None:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id)
        self.entry = current or self.entry
        self._load_temps()
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms()

    @callback
    def _on_window_delay(self, _now: datetime | None = None) -> None:
        self._window_delay = None
        if self._windows_live_open() and not self._window_open:
            self._window_open = True
            self._update_target_temp()
            self._update_hvac_action()
            self.async_write_ha_state()
            self._notify_rooms()

    @property
    def device_info(self) -> DeviceInfo:
        return central_device_info(
            self.entry,
            name=self.entry.data.get("name", "Thermostat virtuel"),
            manufacturer="XAV59213",
            model="Thermostat virtuel 6 ordres",
            sw_version=VERSION,
        )

    @property
    def native_current_temperature(self) -> float | None:
        return self._current_temp

    @property
    def native_target_temperature(self) -> float | None:
        return self._target_temp

    @property
    def hvac_mode(self) -> HVACMode:
        return self._hvac_mode

    if not _NATIVE_CLIMATE:
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    @property
    def hvac_action(self) -> HVACAction:
        # Le central affiche « Chauffe » dès qu'un radiateur de pièce chauffe.
        if self._hvac_action == HVACAction.HEATING or self._hvac_action == HVACAction.OFF:
            return self._hvac_action
        if self._any_room_heating():
            return HVACAction.HEATING
        return self._hvac_action

    def _room_climate_ids(self) -> list[str]:
        """Radiateurs de CE bâtiment uniquement."""
        reg = er.async_get(self.hass)
        rooms = {e.entry_id for e in iter_room_entries(self.hass, self.entry.entry_id)}
        return [
            e.entity_id
            for e in reg.entities.values()
            if e.platform == DOMAIN and e.domain == "climate" and e.entity_id != self.entity_id
            and e.config_entry_id in rooms
        ]

    def _any_room_heating(self) -> bool:
        for eid in self._room_climate_ids():
            st = self.hass.states.get(eid)
            if st and st.attributes.get("hvac_action") == HVACAction.HEATING:
                return True
        return False

    @callback
    def _on_room_action(self, event: Event[Any]) -> None:
        eid = event.data.get("entity_id", "")
        if not eid.startswith("climate.") or eid == self.entity_id:
            return
        if eid not in self._room_climate_ids():
            return
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        before = old.attributes.get("hvac_action") if old else None
        after = new.attributes.get("hvac_action") if new else None
        if before != after:
            self.async_write_ha_state()

    @property
    def preset_mode(self) -> str | None:
        if self._window_open:
            return self._effective_preset()
        return self._preset_mode

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        mode = self._effective_preset()
        mode_label = PRESET_LABELS.get(mode, mode)
        return {
            "virtual": True,
            "fil_pilote_mode": mode,
            "fil_pilote_modes": PRESETS,
            "base_preset": self._preset_mode,
            "manual_hold": self._manual_hold,
            "consigne": self._target_temp,
            "consigne_mode": mode_label,
            "consignes": _consignes(self._temps),
            "calendar": self._calendar,
            "calendar_active": self._calendar_active,
            "calendar_on_mode": self._calendar_on_mode,
            "calendar_off_mode": self._calendar_off_mode,
            "presence_away_mode": self._presence_away_mode,
            "presence_sensor": self._presence_sensor,
            "presence_entities": self._presence_entities,
            "away_delay": self._away_delay_min(),
            "regulate_eco": self._regulate_eco(),
            "vacances": self._is_vacation(),
            "vacances_mode": self._vacation_mode(),
            "vacances_fin": self._vacation_end_date(),
            "motif_ordre": self._central_motif(),
            "temperatures": self._temps,
            "auto_eco_active": self._auto_eco_active,
            "occupants": self._occupancy_count() if self._has_occupancy_source() else None,
            "current_temperature": self._current_temp,
            "temp_method": self._temp_method,
            "temperature_sensor": self._reference_sensor,
            "window_open": self._window_open,
            "window_mode": self._window_mode,
            "fenetre": "Ouverte" if (self._window_open or self._windows_live_open()) else "Fermee",
            "fenetre_detectee": self._windows_live_open(),
            "hysteresis": hysteresis_for(self._preset_mode, self._comfort_hyst()),
            "rooms": [e.title for e in iter_room_entries(self.hass, self.entry.entry_id)],
            "dernier_changement_par": self._last_changer,
            "dernier_changement": self._last_change,
            "hors_saison": self._hors_saison,
            "raison_hors_saison": (self._season_info or {}).get("raison") if self._hors_saison else None,
            "saison_chauffe": not self._hors_saison,
            "saison": self._season_info,
            "user_off": self._user_off,
            # Carte multi-bâtiments : nom et identifiant du bâtiment (= entrée du thermostat).
            "batiment": building_name(self.hass, self.entry),
            "central_entry_id": self.entry.entry_id,
        }

    async def _note_change(self, kind: str, old: Any, new: Any) -> None:
        if old == new:
            return
        who = await resolve_who(self.hass, self._context)
        self._last_changer = who
        self._last_change = {"type": kind, "ancien": old, "nouveau": new, "par": who,
                             "heure": dt_util.now().isoformat(timespec="seconds")}
        self._central_history.add(
            reason=kind, par=who, ancien=old, nouveau=new,
            current_temp=self._current_temp, target=self._target_temp,
        )
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_BUILDING_RENAMED, self.async_write_ha_state)
        )
        await self._central_history.async_load()
        previous_calendar: bool | None = None
        if last_state := await self.async_get_last_state():
            attrs = last_state.attributes
            if last_state.state in ("heat", "off", "auto"):
                restored = HVACMode(last_state.state)
                if restored != self._hvac_mode:
                    self._hvac_mode = restored
                    who = f"intégration (restauration au démarrage → {restored})"
                    self._last_changer = who
                    self._last_change = {
                        "type": "changement_mode",
                        "ancien": "auto",
                        "nouveau": str(restored),
                        "par": who,
                        "heure": dt_util.now().isoformat(timespec="seconds"),
                    }
                    self._central_history.add(
                        reason="changement_mode",
                        par=who,
                        ancien="auto",
                        nouveau=str(restored),
                        current_temp=None,
                        target=None,
                    )
                    _LOGGER.info("Thermostat central restauré en mode %s", restored)
            preset = attrs.get("base_preset", attrs.get("preset_mode"))
            if preset in PRESETS:
                self._preset_mode = preset
                self._have_mode = True
            if self._preset_mode == PRESET_OFF and self._hvac_mode != HVACMode.OFF:
                self._preset_mode = PRESET_COMFORT
            self._manual_hold = bool(attrs.get("manual_hold", False))
            self._auto_eco_active = bool(attrs.get("auto_eco_active", False))
            if isinstance(attrs.get("calendar_active"), bool):
                previous_calendar = attrs["calendar_active"]
            self._last_manual_preset = (
                self._preset_mode if self._preset_mode in COMFORT_PRESETS else PRESET_COMFORT
            )
            self._hors_saison = bool(attrs.get("hors_saison", False))
            self._user_off = bool(attrs.get("user_off", False))
            # Off restauré hors saison / hors flag user → considérer Off manuel
            if self._hvac_mode == HVACMode.OFF and not self._hors_saison and not self._user_off:
                self._user_off = True
        self._subscribe_sensors()
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_ROOMS_CHANGED, self._on_rooms_changed)
        )
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_WINDOWS_CHANGED, self._handle_windows)
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_SETPOINTS_UPDATED.format(self.entry.entry_id),
                self._on_setpoints_updated,
            )
        )
        self.async_on_remove(self._unsubscribe_sensors)
        self.async_on_remove(self._cancel_window_delay)
        self.async_on_remove(self._cancel_away_delay)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_VACATION_CHANGED.format(self.entry.entry_id),
                self._on_vacation_changed,
            )
        )
        now_calendar = self._calendar_state()
        if self._manual_hold and None not in (now_calendar, previous_calendar) and (
            now_calendar != previous_calendar
        ):
            # Le calendrier a changé pendant l'arrêt : fin du maintien manuel.
            self._manual_hold = False
        self._calendar_active = now_calendar if now_calendar is not None else previous_calendar
        self._handle_windows()
        self._apply_season(push=False)
        if self._hvac_mode == HVACMode.AUTO and not self._window_open and not self._hors_saison:
            self._apply_auto_from_calendar(push=False)
        self._handle_presence_change()
        self._update_central_temperature()
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms()
        self.async_on_remove(
            async_track_time_interval(self.hass, self._season_tick, timedelta(minutes=15))
        )
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._on_room_action)
        )

    def _unsubscribe_sensors(self) -> None:
        for name in ("_unsub_temp", "_unsub_presence", "_unsub_calendar", "_unsub_windows"):
            unsub = getattr(self, name)
            if unsub:
                unsub()
            setattr(self, name, None)

    @callback
    def _on_rooms_changed(self, event: Event[Any] | datetime | None = None) -> None:
        self._subscribe_sensors()
        self._update_central_temperature()

    def _subscribe_sensors(self) -> None:
        self._unsubscribe_sensors()
        sensors = self._get_temperature_sensors()
        if sensors:
            self._unsub_temp = async_track_state_change_event(
                self.hass, sensors, self._update_central_temperature
            )
        sources = self._presence_sources()
        if sources:
            self._unsub_presence = async_track_state_change_event(
                self.hass, sources, self._handle_presence_change
            )
        if self._calendar:
            self._unsub_calendar = async_track_state_change_event(
                self.hass, [self._calendar], self._handle_calendar_change
            )
        windows = windows_from_entry(self.entry, self.hass)
        if windows:
            self._unsub_windows = async_track_state_change_event(
                self.hass, windows, self._handle_windows
            )

    def _has_occupancy_source(self) -> bool:
        return bool(self._presence_sources())

    def _occupancy_count(self) -> int:
        return occupancy_count_sources(self.hass, self._presence_sources())

    @callback
    def _handle_windows(self, event: Event[Any] | datetime | None = None) -> None:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id)
        self.entry = current or self.entry
        live = self._windows_live_open()
        if not live:
            self._cancel_window_delay()
            if self._window_open:
                self._window_open = False
                self._update_target_temp()
                self._update_hvac_action()
                self.async_write_ha_state()
                if self._hvac_mode == HVACMode.AUTO:
                    self._apply_auto_from_calendar(push=True)
                else:
                    self._notify_rooms()
                return
            self.async_write_ha_state()
            return
        if self._window_open:
            return
        if not self._window_delay:
            self._window_delay = async_call_later(
                self.hass, self._window_off_delay(), self._on_window_delay
            )
        self.async_write_ha_state()

    def _get_temperature_sensors(self) -> list[str]:
        if self._temp_method == CONF_TEMP_METHOD_AVERAGE:
            sensors = [
                e.data.get(CONF_TEMPERATURE_SENSOR)
                for e in iter_room_entries(self.hass, self.entry.entry_id)
                if e.data.get(CONF_TEMPERATURE_SENSOR)
            ]
            if self._reference_sensor:
                sensors.append(self._reference_sensor)
            return [s for s in sensors if s]
        return [self._reference_sensor] if self._reference_sensor else []

    def _calendar_state(self) -> bool | None:
        """True/False selon le calendrier, None s'il est indisponible."""
        if not self._calendar:
            return True
        state = self.hass.states.get(self._calendar)
        if not state or state.state in ("unknown", "unavailable"):
            return None
        return state.state.lower() in ACTIVE_CALENDAR_STATES

    def _apply_season(self, push: bool = True) -> None:
        """Hors saison → Arrêt (flag interne) ; reprise Auto sauf Off manuel."""
        info = season_mod.get_season(self.hass, self._bid()).evaluate()
        self._season_info = info
        want_off = not info["in_season"]
        if want_off == self._hors_saison:
            # Déjà aligné. Si hors saison mais quelqu'un a remis Auto, on ne re-coupe PAS
            # ici toutes les 15 min (sinon combat avec l'utilisateur) — sauf si Off manuel faux.
            return
        before = self._hvac_mode
        if want_off:
            self._hors_saison = True
            self._hvac_mode = HVACMode.OFF
            self._preset_mode = PRESET_OFF
            who = f"saison ({info.get('raison', 'hors_saison')})"
            self._last_changer = who
            self._central_history.add(
                reason="changement_mode", par=who, ancien=str(before), nouveau="off",
                current_temp=self._current_temp, target=self._target_temp,
            )
            _LOGGER.info("Hors saison de chauffe → Arrêt (%s)", info.get("raison"))
        else:
            self._hors_saison = False
            if self._user_off:
                _LOGGER.info("Retour en saison : Off manuel conservé")
            else:
                self._hvac_mode = HVACMode.AUTO
                self._preset_mode = self._last_manual_preset or PRESET_COMFORT
                who = "saison (reprise)"
                self._last_changer = who
                self._central_history.add(
                    reason="changement_mode", par=who, ancien=str(before), nouveau="auto",
                    current_temp=self._current_temp, target=self._target_temp,
                )
                _LOGGER.info("Saison de chauffe → Auto")
                self._apply_auto_from_calendar(push=False)
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        if push:
            self._notify_rooms(command=True)

    @callback
    def _on_vacation_changed(self) -> None:
        self._cancel_away_delay()
        if not self._is_vacation() and self._hvac_mode == HVACMode.AUTO and not self._hors_saison:
            self._apply_auto_from_calendar(push=False)
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms(command=True)

    @callback
    def _season_tick(self, _now: datetime | None = None) -> None:
        self._check_vacation_expiry()
        self._apply_season(push=True)

    def _apply_auto_from_calendar(self, push: bool = True) -> None:
        self._check_vacation_expiry()
        if self._is_vacation():
            return  # mode Vacances prioritaire sur le calendrier
        if self._hors_saison:
            return  # calendrier ignoré hors saison
        if self._hvac_mode != HVACMode.AUTO:
            return  # Off/Heat manuels : le calendrier ne change jamais le mode HVAC
        if self._window_open:
            self._update_target_temp()
            self._update_hvac_action()
            self.async_write_ha_state()
            if push:
                self._notify_rooms()
            return
        active = self._calendar_state()
        if active is not None:
            self._calendar_active = active
        before_preset, before_hvac = self._preset_mode, self._hvac_mode
        reason_who = None
        if self._manual_hold:
            # Mode choisi à la main : gardé jusqu'au prochain changement du calendrier.
            pass
        elif self._calendar_active is None:
            # Calendrier jamais connu (indisponible) : dernier mode, sinon Eco.
            if not self._have_mode:
                self._preset_mode = PRESET_ECO
                self._auto_eco_active = False
                reason_who = "calendrier (indisponible → Eco)"
        elif self._calendar_active:
            # Calendrier actif → régulation Confort (ou mode configuré), HVAC Auto.
            preset = self._calendar_on_mode
            if self._last_manual_preset in COMFORT_PRESETS and preset in COMFORT_PRESETS:
                preset = self._last_manual_preset
            if self._has_occupancy_source() and self._occupancy_count() == 0:
                if self._away_delay_min() <= 0 or self._auto_eco_active:
                    if preset in COMFORT_PRESETS:
                        self._last_manual_preset = preset
                    preset = self._presence_away_mode
                    self._auto_eco_active = True
                elif not self._away_delay_unsub:
                    self._away_delay_unsub = async_call_later(
                        self.hass, self._away_delay_min() * 60.0, self._on_away_delay
                    )
            else:
                self._auto_eco_active = False
            self._preset_mode = preset
            reason_who = "calendrier (actif)"
        else:
            # Hors calendrier : mode configurable (Eco par défaut), JAMAIS HVAC Off / preset Arrêt.
            # Cause du « thermostat s'éteint » : climate.py — self._preset_mode = self._calendar_off_mode
            # quand calendar_off_mode=off → preset Arrêt → _update_hvac_action → hvac_action=Off.
            off = self._calendar_off_mode
            if off not in CALENDAR_OFF_MODES or off == PRESET_OFF:
                off = DEFAULT_CALENDAR_OFF_MODE
            self._preset_mode = off
            self._auto_eco_active = False
            reason_who = f"calendrier (inactif → {PRESET_LABELS.get(off, off)})"
        self._have_mode = True
        if reason_who and (before_preset != self._preset_mode or before_hvac != self._hvac_mode):
            self._last_changer = reason_who
            self._last_change = {
                "type": "changement_preset",
                "ancien": before_preset,
                "nouveau": self._preset_mode,
                "par": reason_who,
                "heure": dt_util.now().isoformat(timespec="seconds"),
            }
            self._central_history.add(
                reason="changement_preset",
                par=reason_who,
                ancien=before_preset,
                nouveau=self._preset_mode,
                current_temp=self._current_temp,
                target=self._target_temp,
            )
            _LOGGER.info("Calendrier : preset %s → %s (%s)", before_preset, self._preset_mode, reason_who)
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        if push:
            self._notify_rooms()

    @callback
    def _handle_calendar_change(self, event: Event[Any] | datetime | None = None) -> None:
        new = self._calendar_state()
        if new is None:
            # Calendrier indisponible : on garde le dernier mode.
            self.async_write_ha_state()
            return
        if self._calendar_active is not None and new != self._calendar_active:
            self._manual_hold = False
        if self._window_open or self._hvac_mode != HVACMode.AUTO:
            self._calendar_active = new
            self.async_write_ha_state()
            return
        self._apply_auto_from_calendar(push=True)

    @callback
    def _update_central_temperature(self, event: Event[Any] | datetime | None = None) -> None:
        temps = []
        for entity_id in self._get_temperature_sensors():
            state = self.hass.states.get(entity_id)
            if state and state.state not in ("unknown", "unavailable"):
                try:
                    temps.append(float(state.state))
                except ValueError:
                    pass
        self._current_temp = round(sum(temps) / len(temps), 1) if temps else None
        self._update_hvac_action()
        self.async_write_ha_state()

    @callback
    def _apply_away_now(self) -> None:
        if (
            self._is_vacation()
            or self._hors_saison
            or self._window_open
            or self._hvac_mode != HVACMode.AUTO
            or self._manual_hold
            or self._calendar_active is not True
        ):
            return
        if self._occupancy_count() > 0 or self._auto_eco_active:
            return
        if self._preset_mode in COMFORT_PRESETS:
            self._last_manual_preset = self._preset_mode
        self._preset_mode = self._presence_away_mode
        self._auto_eco_active = True
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms()

    @callback
    def _on_away_delay(self, _now: datetime | None = None) -> None:
        self._away_delay_unsub = None
        self._apply_away_now()

    @callback
    def _handle_presence_change(self, event: Event[Any] | datetime | None = None) -> None:
        if (
            self._is_vacation()
            or self._hors_saison
            or self._window_open
            or self._hvac_mode != HVACMode.AUTO
            or self._manual_hold
        ):
            return
        if not self._has_occupancy_source():
            return
        if self._calendar_active is not True:
            return
        persons = self._occupancy_count()
        if persons == 0 and not self._auto_eco_active:
            delay_min = self._away_delay_min()
            if delay_min <= 0:
                self._apply_away_now()
            elif not self._away_delay_unsub:
                self._away_delay_unsub = async_call_later(
                    self.hass, delay_min * 60.0, self._on_away_delay
                )
        elif persons > 0:
            self._cancel_away_delay()
            if self._auto_eco_active:
                self._auto_eco_active = False
                self._apply_auto_from_calendar(push=True)

    def _update_target_temp(self) -> None:
        if self._hvac_mode == HVACMode.OFF:
            self._target_temp = None
            return
        preset = self._effective_preset()
        if preset == PRESET_OFF:
            self._target_temp = self._temps["comfort"]
            return
        self._target_temp = self._temp_for_preset(preset)

    def _update_hvac_action(self) -> None:
        preset = self._effective_preset()
        if preset == PRESET_OFF:
            self._heating = False
            self._hvac_action = HVACAction.OFF
            return
        self._heating = should_heat(
            self._current_temp, self._target_temp, preset, self._heating, self._comfort_hyst()
        )
        self._hvac_action = HVACAction.HEATING if self._heating else HVACAction.IDLE

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if self._window_open:
            return
        if temp := kwargs.get("temperature"):
            limit = safety.max_safe_temp(self.hass, self._bid())
            if temp > limit:
                await self._note_change("consigne_limitee", _r1(temp), limit)
                temp = limit
            await self._note_change("changement_consigne", self._target_temp, _r1(temp))
            key = PRESET_TO_TEMP_KEY.get(self._preset_mode, "comfort")
            if self._preset_mode == PRESET_OFF:
                key = "comfort"
            self._temps[key] = _r1(temp)
            self._persist_temps()
            if self._preset_mode in COMFORT_PRESETS:
                self._last_manual_preset = self._preset_mode
                self._auto_eco_active = False
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        who = await resolve_who(self.hass, self._context)
        await self._note_change("changement_mode", str(self._hvac_mode), str(hvac_mode))
        if hvac_mode == HVACMode.OFF:
            # Off demandé hors intégration saison = Off manuel (pas de reprise auto).
            if "saison" not in str(who):
                self._user_off = True
            ctx_info = await format_context(self.hass, self._context)
            callers = describe_callers()
            if callers or "système" not in str(who):
                _LOGGER.debug(
                    "Thermostat central passé en Arrêt (par %s) %s callers=%s",
                    who, ctx_info, callers or "-",
                )
            else:
                _LOGGER.warning(
                    "Thermostat central passé en Arrêt par un appelant inconnu (par %s) %s",
                    who, ctx_info,
                )
        else:
            self._user_off = False
            # Reprise manuelle Auto : si encore hors saison, le prochain _season_tick
            # recoupera ; on ne bloque pas l'utilisateur (flag hors_saison recalculé).
            if self._hors_saison:
                info = season_mod.get_season(self.hass, self._bid()).evaluate()
                if info.get("in_season"):
                    self._hors_saison = False
        self._hvac_mode = hvac_mode
        self._manual_hold = False
        if hvac_mode == HVACMode.OFF:
            self._preset_mode = PRESET_OFF
        elif hvac_mode == HVACMode.AUTO:
            if self._preset_mode == PRESET_OFF:
                self._preset_mode = self._last_manual_preset or PRESET_COMFORT
            self._apply_auto_from_calendar(push=False)
        elif self._preset_mode == PRESET_OFF:
            self._preset_mode = self._last_manual_preset or PRESET_COMFORT
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms(command=True)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode not in PRESETS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_preset",
                translation_placeholders={"preset": str(preset_mode), "presets": ", ".join(PRESETS)},
            )
        await self._note_change("changement_preset", self._preset_mode, preset_mode)
        self._preset_mode = preset_mode
        self._have_mode = True
        if preset_mode in COMFORT_PRESETS:
            self._last_manual_preset = preset_mode
        self._auto_eco_active = False
        if preset_mode == PRESET_OFF:
            who = self._last_changer or "?"
            if "saison" not in str(who):
                self._user_off = True
            _LOGGER.warning(
                "Thermostat central : preset Arrêt → mode HVAC Off (par %s)", who
            )
            self._hvac_mode = HVACMode.OFF
            self._manual_hold = False
        elif self._hvac_mode == HVACMode.OFF:
            self._hvac_mode = HVACMode.HEAT
            self._manual_hold = False
        elif self._hvac_mode == HVACMode.AUTO:
            # En Auto : mode maintenu jusqu'au prochain changement du calendrier.
            self._manual_hold = True
        self._update_target_temp()
        self._update_hvac_action()
        self.async_write_ha_state()
        self._notify_rooms(command=True)

    @callback
    def _notify_rooms(self, command: bool = False) -> None:
        """Les radiateurs lisent l'état du thermostat et appliquent eux-mêmes l'ordre."""
        data = {"central_entry_id": self.entry.entry_id, "entity_id": self.entity_id}
        if command:
            self.hass.bus.async_fire(EVENT_CENTRAL_COMMAND, data)
        self.hass.bus.async_fire(EVENT_CENTRAL_CHANGED, data)


class RoomThermostat(_TunablesMixin, ClimateEntity, RestoreEntity):
    """Radiateur : suit le thermostat virtuel, ou garde un réglage manuel."""

    _attr_has_entity_name = True
    _attr_translation_key = "room"
    if _NATIVE_CLIMATE:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = PRESETS
    _attr_supported_features = SUPPORTED_FEATURES
    _attr_precision = PRECISION_TENTHS
    _grace_unsub: Callable[[], None] | None = None

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._attr_translation_placeholders = {"name": entry.data["name"]}
        self._attr_unique_id = f"electric_heater_room_{entry.entry_id}"
        self._current_temp: float | None = None
        self._target_temp: float | None = None
        self._temps: dict[str, float] = {}
        self._preset_mode = PRESET_COMFORT
        self._hvac_mode = HVACMode.AUTO
        self._heating = False
        self._window_open = False
        self._window_delay: Callable[[], None] | None = None
        self._hysteresis = 0.3
        self._follow_central = True
        self._central_window_open = False
        self._central_eid: str | None = None
        self._central_unsub: Callable[[], None] | None = None
        self._window_mode = DEFAULT_WINDOW_MODE
        self._vacances = False
        self._vacances_mode = DEFAULT_VACATION_MODE
        self._unsupported_order: str | None = None
        self._temp_sensor = entry.data[CONF_TEMPERATURE_SENSOR]
        self._sensor_ko = False
        self._fil_pilote_select = room_fil_pilote_id(entry.data)
        self._window_sensors = windows_from_entry(entry)
        self._unsub_windows: Callable[[], None] | None = None
        self._lock = asyncio.Lock()
        self._expected_preset: str | None = None
        self._relay_check: Callable[[], None] | None = None
        self._relay_unavailable_logged = False
        self._history = get_history(hass, entry.entry_id, entry.data.get("name", ""))
        self._window_unavail_logged = False
        self._last_changer: str | None = None
        self._last_reason: str | None = None
        self._not_obeying = False
        self._sending_until = 0.0
        self._started_at = time.monotonic()
        self._startup_logged = False
        self._overheat_since: float | None = None
        self._disobey_since: float | None = None
        self._safety_off = False
        self._unavail_times: list[float] = []
        self._unstable = False
        self._power_seen: tuple[float, datetime] | None = None
        self._power_frozen = False

    def _power_stale(self, power: float | None) -> bool:
        """Vrai si la puissance est revenue d'une coupure avec la même valeur (valeur figée)."""
        sensor = self._cached_value(
            "power", lambda: find_power_sensor(self.hass, self._fil_pilote_select), ttl=300
        )
        st = self.hass.states.get(sensor) if sensor else None
        if power is None or st is None:
            self._power_seen = None
            return False
        seen = self._power_seen
        if seen is not None:
            if power != seen[0]:
                self._power_frozen = False
            elif st.last_changed != seen[1]:
                self._power_frozen = True
        self._power_seen = (power, st.last_changed)
        return self._power_frozen

    def _power_w(self) -> float | None:
        sensor = self._cached_value(
            "power", lambda: find_power_sensor(self.hass, self._fil_pilote_select), ttl=300
        )
        return read_power(self.hass, sensor)

    def _record(
        self, previous: str | None, new: str | None, reason: str, target: Any = None, current: Any = None
    ) -> None:
        self._history.add(
            current_temp=current if current is not None else self._current_temp,
            target=target,
            hysteresis=hysteresis_for(self._preset_mode, self._comfort_hyst()),
            previous_order=previous,
            new_order=new,
            reason=reason,
            power_W=self._power_w(),
        )
        self._last_reason = reason

    def _is_vacation(self) -> bool:
        return self._vacances or is_vacation_active(self.hass, self._bid())

    def _vacation_mode(self) -> str:
        val = central_option(self.hass, CONF_VACATION_MODE, self._vacances_mode, self._bid())
        return str(val) if val in VACATION_MODES else DEFAULT_VACATION_MODE

    def _order_motif(self) -> str:
        if self._safety_off:
            return "surchauffe"
        if self._is_vacation():
            base = self._order_base()
            return "vacances_hors_gel" if base == PRESET_FROST_PROTECTION else "vacances"
        if self._central_hors_saison() and (self._hvac_mode == HVACMode.OFF or self._preset_mode == PRESET_OFF):
            base = self._order_base()
            return "hors_saison_hors_gel" if base == PRESET_FROST_PROTECTION else "hors_saison"
        if self._any_window_open():
            return "fenetre"
        if self._sensor_ko:
            return "sonde_ko"
        if self._hvac_mode == HVACMode.OFF or self._preset_mode == PRESET_OFF:
            return "off"
        if not self._follow_central:
            return "manuel"
        central = self._central_state()
        if central and isinstance(central.attributes.get("motif_ordre"), str):
            return str(central.attributes["motif_ordre"])
        return "manuel"

    def _decision_reason(self, base: str, target: Any, preset: str | None) -> str:
        if self._is_vacation():
            return "vacances_hors_gel" if base == PRESET_FROST_PROTECTION else "vacances"
        if self._central_hors_saison() and base in (PRESET_OFF, PRESET_FROST_PROTECTION):
            return "hors_saison_hors_gel" if base == PRESET_FROST_PROTECTION else "hors_saison"
        if base == PRESET_OFF:
            return "off_mode"
        if self._any_window_open():
            return "window_open"
        current = room_current_temp(self.hass, self._temp_sensor)
        if self._temp_sensor and current is None:
            return "sensor_ko"
        if not self._temp_sensor:
            return "no_sensor_follow_preset"
        regulate_eco = bool(central_option(self.hass, CONF_REGULATE_ECO, DEFAULT_REGULATE_ECO, self._bid()))
        if base == PRESET_ECO and not regulate_eco:
            return "absence"
        if base not in COMFORT_PRESETS and base != PRESET_ECO:
            return f"preset_{base}"
        if not isinstance(target, (int, float)) or target <= 0:
            return "no_target_safe_off"
        hyst = hysteresis_for(base, self._comfort_hyst())
        current = cast(float, current)  # non None ici (sonde présente et valide)
        if current >= target:
            return "above_target"
        if current <= target - hyst:
            return "below_target"
        return "hysteresis_keep"

    def _record_change(self, kind: str, old: Any, new: Any, who: str) -> None:
        if old == new:
            return
        self._last_changer = who
        self._history.add(
            current_temp=self._current_temp, target=self._effective_target(),
            hysteresis=hysteresis_for(self._preset_mode, self._comfort_hyst()),
            previous_order=self._expected_preset, new_order=self._expected_preset,
            reason=kind, par=who, ancien=old, nouveau=new, power_W=self._power_w(),
        )

    async def _record_user_change(self, kind: str, old: Any, new: Any) -> None:
        if old != new:
            self._record_change(kind, old, new, await resolve_who(self.hass, self._context))

    def _frost_setpoint(self) -> float | None:
        return (self._temps or {}).get("frost_protection")

    def _order_forbids_heating(self, current: float | None) -> bool:
        return safety.order_forbids_heating(
            self._expected_preset, current, self._frost_setpoint()
        )

    def _check_obeying(self) -> None:
        """Puissance anormale : Arrêt, ou Hors-gel alors que la pièce est déjà chaude."""
        power = self._power_w()
        current = room_current_temp(self.hass, self._temp_sensor)
        bad = (
            power is not None
            and power > safety.DISOBEY_POWER_W
            and self._order_forbids_heating(current)
            and time.monotonic() > self._sending_until
        )
        if bad and not self._not_obeying:
            _LOGGER.warning(
                "Radiateur %s consomme %s W alors que l'ordre est %s : il n'obéit pas au fil pilote",
                self.entry.data.get("name"), power, self._expected_preset,
            )
            self._record(self._expected_preset, self._expected_preset, "radiator_not_obeying",
                         target=self._effective_target())
            self.async_write_ha_state()
        self._not_obeying = bad

    @callback
    def _safety_tick(self, _now: datetime | None = None) -> None:
        """Toutes les 60 s : surchauffe, radiateur désobéissant, détecteur instable."""
        now = time.monotonic()
        name = str(self.entry.data.get("name", "")).strip()
        eid = self.entry.entry_id
        current = room_current_temp(self.hass, self._temp_sensor)
        target = self._effective_target()
        margin = safety.overheat_margin(self.hass, self._bid())
        power = self._power_w()
        hot = (isinstance(current, (int, float)) and isinstance(target, (int, float))
               and target > 0 and current > target + margin
               and (order_heats(self._expected_preset) or self._safety_off))
        stale = self._power_stale(power)
        disobey = (power is not None and not stale and power > safety.DISOBEY_POWER_W
                   and self._order_forbids_heating(current)
                   and now > self._sending_until)
        self._overheat_since = (self._overheat_since or now) if hot else None
        self._disobey_since = (self._disobey_since or now) if disobey else None
        hot_c = hot and now - cast(float, self._overheat_since) >= safety.OVERHEAT_DELAY
        dis_c = disobey and now - cast(float, self._disobey_since) >= safety.OVERHEAT_DELAY
        if hot_c or dis_c:
            reason = "surchauffe" if hot_c else "radiateur_desobeit"
            msg = (f"{name} : {current} °C pour consigne {target} °C (marge {margin} °C) → Arrêt forcé"
                   if hot_c else
                   f"{name} : {power} W alors que l'ordre est {self._expected_preset} → le radiateur n'obéit pas au fil pilote")
            detail = {"raison": reason, "message": msg, "temperature": current,
                      "consigne": target, "puissance_w": power}
            if safety.set_alert(self.hass, eid, name, "surchauffe", True, detail) or not self._safety_off:
                self._record(self._expected_preset, PRESET_OFF, reason, target=target, current=current)
            safety.send_alert(self.hass, f"surchauffe_{eid}", msg, safety.OVERHEAT_RATE,
                              {"type": reason, "piece": name, "entry_id": eid}, self._bid())
            if not self._safety_off:
                self._safety_off = True
                # Arrêt forcé = ordre fil pilote de la pièce uniquement, jamais le HVAC du central.
                self._schedule_apply(force=True)
            elif dis_c:
                self._schedule_apply(force=True)
        elif self._safety_off and not hot and not disobey:
            self._safety_off = False
            safety.set_alert(self.hass, eid, name, "surchauffe", False)
            self._record(PRESET_OFF, self._expected_preset, "surchauffe_terminee", target=target, current=current)
            self._schedule_apply()
        # Détecteur instable
        self._unavail_times = [t for t in self._unavail_times if now - t < safety.UNSTABLE_WINDOW]
        if self._unstable and not self._unavail_times:
            self._unstable = False
            safety.set_alert(self.hass, eid, name, "instable", False)
            self._record(self._expected_preset, self._expected_preset, "detecteur_stable", target=target)
        # Raison de décision qui change sans changement d'ordre (fenêtre, absence…) : on réévalue.
        try:
            base = self._order_base()
            reason = "surchauffe" if self._safety_off else self._decision_reason(
                base, self._order_target(base), self._expected_preset)
            last = (self._last_reason or "").removeprefix("startup:")
            if reason != last:
                self._schedule_apply()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Réévaluation raison", exc_info=True)
        self.async_write_ha_state()

    @callback
    def _on_window_raw(self, event: Event[Any]) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if not new or new.state != "unavailable" or (old and old.state == "unavailable"):
            return
        now = time.monotonic()
        self._unavail_times.append(now)
        self._unavail_times = [t for t in self._unavail_times if now - t < safety.UNSTABLE_WINDOW]
        n = len(self._unavail_times)
        if n >= safety.unstable_count(self.hass, self._bid()):
            name = str(self.entry.data.get("name", "")).strip()
            eid = self.entry.entry_id
            det = str(new.attributes.get("friendly_name") or new.entity_id).strip()
            msg = (f"{name} : le détecteur « {det} » est passé {n} fois en Indisponible "
                   f"en 1 h (pile ou portée radio ?)")
            if not self._unstable:
                self._unstable = True
                self._record(self._expected_preset, self._expected_preset, "detecteur_instable",
                             target=self._effective_target())
            safety.set_alert(self.hass, eid, name, "instable", True,
                             {"message": msg, "detecteur": new.entity_id, "nombre": n})
            safety.send_alert(self.hass, f"instable_{eid}", msg, safety.UNSTABLE_RATE,
                              {"type": "detecteur_instable", "piece": name, "entry_id": eid,
                               "detecteur": new.entity_id}, self._bid())

    def _cancel_window_delay(self) -> None:
        if self._window_delay:
            self._window_delay()
            self._window_delay = None

    def _cancel_relay_check(self) -> None:
        if self._relay_check:
            self._relay_check()
            self._relay_check = None

    def _cached_value(self, key: str, compute: Callable[[], Any], ttl: float = 60.0) -> Any:
        """Résultat coûteux (scan registres / pièces) mis en cache ``ttl`` s.

        Évite « Updating state ... took > 1 s » : ces valeurs étaient recalculées à
        chaque écriture d'état (scan de toutes les entités HA).
        """
        cache = self.__dict__.setdefault("_expensive_cache", {})
        now = time.monotonic()
        hit = cache.get(key)
        if hit is not None and now - hit[0] < ttl:
            return hit[1]
        value = compute()
        cache[key] = (now, value)
        return value

    @callback
    def _any_window_open_live(self) -> bool:
        """Fenêtre de la pièce détectée ouverte maintenant (avant le délai de coupure)."""
        sensors = self._cached_value(
            "windows", lambda: windows_from_entry(self.entry, self.hass)
        )
        if not sensors:
            return False
        opened = any_window_open(self.hass, sensors)
        if self.entry.data.get(CONF_WINDOW_INVERT) or (self.entry.options or NO_OPTIONS).get(
            CONF_WINDOW_INVERT
        ):
            return not opened
        return opened

    @callback
    def _on_window_delay(self, _now: datetime | None = None) -> None:
        self._window_delay = None
        if entry_windows_open(self.hass, self.entry) and not self._window_open:
            self._window_open = True
            self.async_write_ha_state()
            self._schedule_apply()

    @property
    def device_info(self) -> DeviceInfo:
        return room_device_info(
            getattr(self, "hass", None), self.entry,
            name=self.entry.data["name"], manufacturer="XAV59213", model="Radiateur fil pilote",
        )

    @property
    def native_current_temperature(self) -> float | None:
        return self._current_temp

    @property
    def native_target_temperature(self) -> float | None:
        if self._any_window_open():
            base = self._order_base()
            if base != PRESET_OFF:
                target = self._order_target(base)
                if target is not None:
                    return target
        return self._effective_target()

    def _effective_target(self) -> float | None:
        """Consigne réelle : la sienne, sinon celle du central (suivi) ou du preset."""
        if self._target_temp is not None:
            return self._target_temp
        central = None
        try:
            central = self._central_state() if self.hass else None
        except Exception:  # noqa: BLE001
            central = None
        attrs = central.attributes if central else {}
        if self._follow_central:
            for key in ("consigne", "temperature"):
                val = attrs.get(key)
                if isinstance(val, (int, float)):
                    return float(val)
        temps = self._temps or attrs.get("temperatures") or {}
        key = PRESET_TO_TEMP_KEY.get(self._preset_mode, "comfort")
        return temps.get(key) or temps.get("comfort")

    @property
    def hvac_mode(self) -> HVACMode:
        return self._hvac_mode

    if not _NATIVE_CLIMATE:
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    def _any_window_open(self) -> bool:
        return self._window_open or self._central_window_open

    def _order_base(self) -> str:
        if self._is_vacation():
            if self._vacation_mode() == VACATION_MODE_FROST:
                return PRESET_FROST_PROTECTION
            cur = room_current_temp(self.hass, self._temp_sensor)
            return vacation_guard_order(
                cur, has_sensor=bool(self._temp_sensor), last=self._expected_preset
            )
        if self._hvac_mode == HVACMode.OFF or self._preset_mode == PRESET_OFF:
            # Hors saison : Hors-gel si pièce < 7 °C, sinon Arrêt.
            if self._central_hors_saison():
                cur = room_current_temp(self.hass, self._temp_sensor)
                if isinstance(cur, (int, float)) and cur < season_mod.FROST_FLOOR:
                    return PRESET_FROST_PROTECTION
            return PRESET_OFF
        if self._any_window_open():
            return window_preset(self._preset_mode, self._window_mode)
        return self._preset_mode

    def _central_hors_saison(self) -> bool:
        central = self._central_state()
        return bool(central and central.attributes.get("hors_saison"))

    def _order_target(self, base: str) -> float | None:
        if base == PRESET_OFF:
            return None
        if self._any_window_open():
            return cast(
                "float | None",
                safety.clamp_target(self.hass, self._temps.get(PRESET_TO_TEMP_KEY.get(base, "comfort")), self._bid()),
            )
        target = safety.clamp_target(self.hass, self._effective_target(), self._bid())
        return target if isinstance(target, (int, float)) and target > 0 else None

    @property
    def hvac_action(self) -> HVACAction:
        # Déduit de l'ordre réellement envoyé au radiateur.
        order = self._expected_preset or self._order_base()
        if order == PRESET_OFF:
            return HVACAction.OFF
        return HVACAction.HEATING if order_heats(order) else HVACAction.IDLE

    @property
    def preset_mode(self) -> str | None:
        return self._order_base() if self._any_window_open() else self._preset_mode

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        mode = self._order_base()
        live = self._any_window_open_live()
        return {
            "window_open": self._window_open,
            "fenetre": "Ouverte" if (self._window_open or live) else "Fermee",
            "fenetre_detectee": live,
            "window_sensors": self._cached_value(
                "windows", lambda: windows_from_entry(self.entry, self.hass)
            ),
            "energy_sensor": self._cached_value(
                "energy", lambda: room_energy_sensor(self.hass, self.entry)
            ),
            "follow_central": self._follow_central,
            "manual_preset": None if self._follow_central else self._preset_mode,
            "fil_pilote_mode": mode,
            "fil_pilote_ordre": self._expected_preset,
            "ordre_envoye": PRESET_LABELS.get(self._expected_preset, self._expected_preset),  # type: ignore[arg-type]
            "motif_ordre": self._order_motif(),
            "ordre_non_supporte": self._unsupported_order,
            "repli_ordre": PRESET_COMFORT if self._unsupported_order else None,
            "sonde_ko": self._sensor_ko,
            "alerte": "pile_sonde" if self._sensor_ko else None,
            "message": SENSOR_KO_MESSAGE if self._sensor_ko else None,
            "consigne": self._target_temp,
            "consigne_mode": PRESET_LABELS.get(mode, mode),
            "consignes": _consignes(self._temps) if self._temps else {},
            "temperature_sensor": self._temp_sensor,
            "fil_pilote": self._fil_pilote_select,
            "hysteresis": hysteresis_for(self._preset_mode, self._comfort_hyst()),
            "derniere_decision": (self._history.last(1) or [None])[0],  # type: ignore[list-item]
            "radiateur_desobeit": self._not_obeying,
            "alerte_surchauffe": self._safety_off,
            "detecteur_instable": self._unstable,
            "consigne_max_securite": safety.max_safe_temp(self.hass, self._bid()),
            "dernier_changement_par": self._last_changer,
            "historique": self._history.last(ATTR_ENTRIES),
            # Carte multi-bâtiments : bâtiment suivi par ce radiateur.
            "batiment": building_name(self.hass, get_central_entry(self.hass, self._bid())),
            "central_entry_id": self._bid(),
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_BUILDING_RENAMED, self.async_write_ha_state)
        )
        await self._history.async_load()
        if (last_state := await self.async_get_last_state()) and (
            last_state.attributes.get("follow_central") is False
        ):
            # Réglage manuel du radiateur conservé après un redémarrage.
            attrs = last_state.attributes
            self._follow_central = False
            if last_state.state in ("heat", "off"):
                self._hvac_mode = HVACMode(last_state.state)
            else:
                self._hvac_mode = HVACMode.HEAT
            preset = attrs.get("manual_preset")
            if preset in PRESETS:
                self._preset_mode = preset
            if isinstance(attrs.get("consigne"), (int, float)):
                self._target_temp = attrs["consigne"]
        self.async_on_remove(self._cancel_window_delay)
        self.async_on_remove(self._cancel_relay_check)
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_CENTRAL_CHANGED, self._on_central_changed)
        )
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_CENTRAL_COMMAND, self._on_central_command)
        )
        self._bind_central()
        self.async_on_remove(self._unbind_central)
        if self._temp_sensor:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [self._temp_sensor], self._update_room_temp
                )
            )
        self._window_sensors = windows_from_entry(self.entry, self.hass)
        if self._window_sensors:
            self._unsub_windows = async_track_state_change_event(
                self.hass, self._window_sensors, self._check_windows
            )
            self.async_on_remove(async_track_state_change_event(
                self.hass, self._window_sensors, self._on_window_raw
            ))
            self.async_on_remove(lambda: self._unsub_windows and self._unsub_windows())
        if self._fil_pilote_select:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [self._fil_pilote_select], self._on_relay_change
                )
            )
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_WINDOWS_CHANGED, self._check_windows)
        )
        self.async_on_remove(
            async_track_time_interval(self.hass, self._safety_tick, timedelta(seconds=60))
        )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._periodic_resync, timedelta(minutes=self._resync_interval())
            )
        )
        self.async_on_remove(
            lambda: self.hass.bus.async_fire(EVENT_ROOMS_CHANGED, {"central_entry_id": self._bid()})
        )
        steps: tuple[Callable[[], None], ...] = (
            lambda: self._update_room_temp(apply=False),
            lambda: self._check_windows(apply=False),
            lambda: self._sync_from_central(apply=False),
        )
        for step in steps:
            try:
                step()
            except Exception:  # noqa: BLE001 — une étape KO ne doit pas bloquer la consigne
                _LOGGER.exception("Initialisation radiateur %s", self.entry.data.get("name"))
        self.async_write_ha_state()
        self._schedule_apply()
        self.hass.bus.async_fire(EVENT_ROOMS_CHANGED, {"central_entry_id": self._bid()})

    def _central_state(self) -> State | None:
        """État du thermostat central de SON bâtiment."""
        return get_central_state(self.hass, self._bid())

    def _is_my_central_event(self, event: Event[Any] | datetime | None) -> bool:
        """Événement central sans bâtiment (ancien format) ou du bâtiment de cette pièce."""
        data = getattr(event, "data", None)
        if not isinstance(data, Mapping):
            return True
        cid = data.get("central_entry_id")
        return cid is None or cid == self._bid()

    def _bind_central(self) -> None:
        """Suit l'état du thermostat central de son bâtiment (réabonné s'il change)."""
        eid = central_entity_id(self.hass, self._bid())
        if eid == self._central_eid:
            return
        self._unbind_central()
        self._central_eid = eid
        if eid:
            self._central_unsub = async_track_state_change_event(
                self.hass, [eid], self._sync_from_central
            )

    def _unbind_central(self) -> None:
        if self._central_unsub:
            self._central_unsub()
        self._central_unsub = None
        self._central_eid = None

    @callback
    def _on_central_changed(self, event: Event[Any] | datetime | None = None) -> None:
        if not self._is_my_central_event(event):
            return
        self._bind_central()
        self._sync_from_central()

    @callback
    def _on_central_command(self, event: Event[Any] | datetime | None = None) -> None:
        """Commande manuelle sur le thermostat virtuel : le radiateur le suit de nouveau."""
        if not self._is_my_central_event(event):
            return
        self._follow_central = True
        self._sync_from_central()

    @callback
    def _sync_from_central(self, event: Event[Any] | datetime | None = None, apply: bool = True) -> None:
        central = self._central_state()
        if not central or central.state in ("unknown", "unavailable"):
            return
        attrs = central.attributes
        self._temps = attrs.get("temperatures") or self._temps
        self._central_window_open = bool(attrs.get("window_open"))
        mode = attrs.get("window_mode")
        self._window_mode = mode if mode in WINDOW_MODES else DEFAULT_WINDOW_MODE
        self._vacances = bool(attrs.get("vacances"))
        vmode = attrs.get("vacances_mode")
        self._vacances_mode = vmode if vmode in VACATION_MODES else DEFAULT_VACATION_MODE
        before = (self._target_temp, self._preset_mode, str(self._hvac_mode))
        if self._follow_central:
            if central.state in ("heat", "off", "auto"):
                self._hvac_mode = HVACMode(central.state)
            preset = attrs.get("base_preset") or attrs.get("preset_mode") or PRESET_COMFORT
            if self._hvac_mode == HVACMode.OFF:
                preset = PRESET_OFF
            self._preset_mode = preset
            key = PRESET_TO_TEMP_KEY.get(self._preset_mode, "comfort")
            self._target_temp = attrs.get("consigne")
            if not isinstance(self._target_temp, (int, float)):
                self._target_temp = attrs.get("temperature")
            if self._target_temp is None or self._central_window_open:
                self._target_temp = self._temps.get(key) or self._temps.get("comfort")
            self._hysteresis = hysteresis_for(self._preset_mode, self._comfort_hyst())
            if apply and self._history.entries:
                who = attrs.get("dernier_changement_par")
                if attrs.get("hors_saison"):
                    who = who or "saison"
                who = f"thermostat central ({who})" if who else "thermostat central"
                after = (self._target_temp, self._preset_mode, str(self._hvac_mode))
                for kind, old, new in zip(
                    ("changement_consigne", "changement_preset", "changement_mode"), before, after
                ):
                    self._record_change(kind, old, new, who)
        if apply:
            self.async_write_ha_state()
            self._schedule_apply()

    def _in_startup_grace(self) -> bool:
        return time.monotonic() - self._started_at < STARTUP_GRACE_SECONDS

    @callback
    def _schedule_grace_recheck(self) -> None:
        if getattr(self, "_grace_unsub", None):
            return
        delay = max(1.0, STARTUP_GRACE_SECONDS - (time.monotonic() - self._started_at) + 1)

        @callback
        def _recheck(_now: datetime | None = None) -> None:
            self._grace_unsub = None
            self._update_room_temp()

        self._grace_unsub = async_call_later(self.hass, delay, _recheck)
        self.async_on_remove(self._cancel_grace_recheck)

    @callback
    def _cancel_grace_recheck(self) -> None:
        if getattr(self, "_grace_unsub", None):
            cast("Callable[[], None]", self._grace_unsub)()
            self._grace_unsub = None

    @callback
    def _update_room_temp(self, event: Event[Any] | datetime | None = None, apply: bool = True) -> None:
        if not self._temp_sensor:
            self._current_temp = None
        else:
            state = self.hass.states.get(self._temp_sensor)
            try:
                self._current_temp = (
                    float(state.state)
                    if state and state.state not in ("unknown", "unavailable")
                    else None
                )
            except (ValueError, TypeError):
                self._current_temp = None
        ko = bool(self._temp_sensor) and self._current_temp is None
        if ko and not self._sensor_ko and self._in_startup_grace():
            # Sonde pas encore remontée après le démarrage : pas d'alerte ni de Hors-gel.
            self._schedule_grace_recheck()
            ko = False
        if ko and not self._sensor_ko:
            _LOGGER.warning(
                "Sonde %s indisponible pour %s : radiateur en Hors-gel par sécurité. %s",
                self._temp_sensor,
                self.entry.data.get("name"),
                SENSOR_KO_MESSAGE,
            )
        elif not ko and self._sensor_ko:
            _LOGGER.info("Sonde %s de nouveau disponible : régulation normale", self._temp_sensor)
        self._sensor_ko = ko
        if apply:
            self.async_write_ha_state()
            self._schedule_apply()

    @callback
    def _check_windows(self, event: Event[Any] | datetime | None = None, apply: bool = True) -> None:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id)
        self.entry = current or self.entry
        new_sensors = windows_from_entry(self.entry, self.hass)
        if new_sensors != (self._window_sensors or []):
            # IDs changés (renommage Zigbee…) : réabonnement
            if self._unsub_windows:
                self._unsub_windows()
                self._unsub_windows = None
            self._window_sensors = new_sensors
            if self._window_sensors:
                self._unsub_windows = async_track_state_change_event(
                    self.hass, self._window_sensors, self._check_windows
                )
                self.async_on_remove(
                    async_track_state_change_event(
                        self.hass, self._window_sensors, self._on_window_raw
                    )
                )
        else:
            self._window_sensors = new_sensors
        live = entry_windows_open(self.hass, self.entry)
        if not live:
            self._cancel_window_delay()
            if self._window_open:
                self._window_open = False
                if apply:
                    self._schedule_apply()
            if apply:
                self.async_write_ha_state()
            return
        if self._window_open:
            return
        if not self._window_delay:
            self._window_delay = async_call_later(
                self.hass, self._window_off_delay(), self._on_window_delay
            )
        if apply:
            self.async_write_ha_state()

    @callback
    def _on_relay_change(self, event: Event[Any]) -> None:
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if not relay_available(new):
            return
        if old is None or old.state in ("unknown", "unavailable"):
            # Relais de retour : on renvoie l'ordre attendu.
            if self._relay_unavailable_logged:
                _LOGGER.info("Relais %s de nouveau disponible : ordre renvoyé", self._fil_pilote_select)
            self._relay_unavailable_logged = False
            self._schedule_apply(force=True)
            return
        if self._expected_preset is None:
            return
        option = expected_option(self.hass, self._fil_pilote_select, self._expected_preset)
        if relay_matches(new, self._expected_preset, option):
            self._cancel_relay_check()
            return
        if time.monotonic() > self._sending_until:
            _LOGGER.warning(
                "Relais %s changé en %s par autre chose que l'intégration (ordre attendu %s)",
                self._fil_pilote_select, new.state, option,
            )
            ctx = new.context
            self.hass.async_create_task(self._record_external(new.state, ctx))
            self.async_write_ha_state()
        if not self._relay_check:
            self._relay_check = async_call_later(
                self.hass, RELAY_CHECK_DELAY, self._on_relay_check
            )

    @callback
    async def _record_external(self, state: str, ctx: Context | None) -> None:
        who = await resolve_who(self.hass, ctx)
        if who == "intégration":
            return
        self._last_changer = who
        self._history.add(
            current_temp=self._current_temp, target=self._effective_target(),
            hysteresis=hysteresis_for(self._preset_mode, self._comfort_hyst()),
            previous_order=self._expected_preset, new_order=state,
            reason="external_change", par=who, power_W=self._power_w(),
        )
        self.async_write_ha_state()

    @callback
    def _on_relay_check(self, _now: datetime | None = None) -> None:
        self._relay_check = None
        if self._expected_preset is None:
            return
        state = self.hass.states.get(self._fil_pilote_select)  # type: ignore[arg-type]
        option = expected_option(self.hass, self._fil_pilote_select, self._expected_preset)
        if relay_available(state) and not relay_matches(state, self._expected_preset, option):
            _LOGGER.info(
                "Relais %s sur %s au lieu de %s : ordre renvoyé",
                self._fil_pilote_select,
                state.state,
                option,
            )
            self._schedule_apply(force=True)

    async def _periodic_resync(self, _now: datetime | None = None) -> None:
        await self._apply_fil_pilote(force=True)
        self._check_obeying()

    @callback
    def _schedule_apply(self, force: bool = False) -> None:
        self.hass.async_create_task(self._apply_fil_pilote(force=force))

    async def _apply_fil_pilote(self, force: bool = False) -> None:
        async with self._lock:
            # Ordre calculé au moment de l'envoi : toujours l'état le plus récent.
            base = self._order_base()
            target = self._order_target(base)
            exact = self._any_window_open()
            preset = room_order(
                self.hass, self.entry, base, target, exact=exact, last=self._expected_preset
            )
            reason = self._decision_reason(base, target, preset)
            if self._safety_off:
                preset, reason = PRESET_OFF, "surchauffe"
            if not self._safety_off and self._in_startup_grace():
                relay_state = (
                    self.hass.states.get(self._fil_pilote_select) if self._fil_pilote_select else None
                )
                relay_down = bool(self._fil_pilote_select) and not relay_available(relay_state)
                sensor_down = bool(self._temp_sensor) and (
                    room_current_temp(self.hass, self._temp_sensor) is None
                )
                if sensor_down or relay_down:
                    # Délai de grâce au démarrage : sonde/relais encore « unknown » ou
                    # indisponibles. On ne bascule pas en Hors-gel ; nouvel essai à la fin.
                    _LOGGER.debug(
                        "Démarrage %s : sonde/relais pas encore prêts, ordre différé",
                        self.entry.data.get("name"),
                    )
                    self._schedule_grace_recheck()
                    return
            if self._in_startup_grace() and preset not in (
                PRESET_OFF, PRESET_FROST_PROTECTION
            ) and order_heats(preset):
                cur = room_current_temp(self.hass, self._temp_sensor)
                if (self._temp_sensor and cur is None) or not isinstance(target, (int, float)) or target <= 0:
                    preset = PRESET_OFF
                    reason = "startup_wait_valid_data"
            if not self._startup_logged:
                self._startup_logged = True
                reason = f"startup:{reason}"
            changed = preset != self._expected_preset
            unavailable = any(
                (st := self.hass.states.get(w)) is None or st.state in ("unknown", "unavailable")
                for w in (self._window_sensors or [])
            )
            if unavailable and not self._window_unavail_logged and not changed:
                self._record(self._expected_preset, preset, "window_unavailable_keep", target=target,
                             current=room_current_temp(self.hass, self._temp_sensor))
            self._window_unavail_logged = unavailable
            if changed or reason != self._last_reason:
                self._record(self._expected_preset, preset, reason, target=target,
                             current=room_current_temp(self.hass, self._temp_sensor))
            self._expected_preset = preset
            if changed:
                self._sending_until = time.monotonic() + 15
                self.async_write_ha_state()
            state = self.hass.states.get(self._fil_pilote_select) if self._fil_pilote_select else None
            if self._fil_pilote_select and not relay_available(state):
                if not self._relay_unavailable_logged:
                    _LOGGER.warning(
                        "Relais fil pilote %s indisponible : l'ordre %s sera envoyé à son retour",
                        self._fil_pilote_select,
                        preset,
                    )
                    self._relay_unavailable_logged = True
                return
            _, fallback_opt, unsupported = resolve_with_fallback(
                self.hass, self._fil_pilote_select, preset
            )
            issue_id = f"ordre_non_supporte_{self.entry.entry_id}"
            if unsupported is not None and fallback_opt is not None:
                if self._unsupported_order != unsupported:
                    self._unsupported_order = unsupported
                    ir.async_create_issue(
                        self.hass,
                        DOMAIN,
                        issue_id,
                        is_fixable=False,
                        severity=ir.IssueSeverity.WARNING,
                        translation_key="ordre_non_supporte",
                        translation_placeholders={
                            "piece": str(self.entry.data.get("name", "")),
                            "ordre": PRESET_LABELS.get(unsupported, unsupported),
                            "relais": str(self._fil_pilote_select or ""),
                        },
                    )
                    self.async_write_ha_state()
            elif self._unsupported_order is not None:
                self._unsupported_order = None
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                self.async_write_ha_state()
            await apply_fil_pilote(
                self.hass, self._fil_pilote_select, preset, temperature=target, force=force,
                context=own_context(self.hass),
            )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if temp := kwargs.get("temperature"):
            limit = safety.max_safe_temp(self.hass, self._bid())
            if temp > limit:
                await self._record_user_change("consigne_limitee", temp, limit)
                temp = limit
            await self._record_user_change("changement_consigne", self._effective_target(), temp)
            self._target_temp = temp
            self._preset_mode = PRESET_COMFORT
            self._hvac_mode = HVACMode.HEAT
            self._follow_central = False
        self.async_write_ha_state()
        await self._apply_fil_pilote()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._record_user_change("changement_mode", str(self._hvac_mode), str(hvac_mode))
        if hvac_mode == HVACMode.AUTO:
            # Auto : le radiateur suit de nouveau le thermostat virtuel.
            self._follow_central = True
            self._sync_from_central(apply=False)
        else:
            self._follow_central = False
            self._hvac_mode = hvac_mode
            if hvac_mode == HVACMode.OFF:
                self._preset_mode = PRESET_OFF
            elif self._preset_mode == PRESET_OFF:
                self._preset_mode = PRESET_COMFORT
                self._target_temp = self._temps.get("comfort", self._target_temp)
        self.async_write_ha_state()
        await self._apply_fil_pilote()

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode not in PRESETS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_preset",
                translation_placeholders={"preset": str(preset_mode), "presets": ", ".join(PRESETS)},
            )
        await self._record_user_change("changement_preset", self._preset_mode, preset_mode)
        self._follow_central = False
        self._preset_mode = preset_mode
        if preset_mode in PRESET_TO_TEMP_KEY and self._temps:
            self._target_temp = self._temps.get(PRESET_TO_TEMP_KEY[preset_mode])
        self._hvac_mode = HVACMode.OFF if preset_mode == PRESET_OFF else HVACMode.HEAT
        self.async_write_ha_state()
        await self._apply_fil_pilote()
