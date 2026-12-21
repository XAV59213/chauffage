"""Statistiques : temps de chauffe par radiateur (statistiques long terme HA)."""
from __future__ import annotations

from collections.abc import Callable
from homeassistant.core import Event, State
from datetime import datetime
from typing import Any

import time
from datetime import timedelta

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .entity import CentralEntity, RoomEntity
from .const import NO_OPTIONS, CONF_POWER, DOMAIN, SIGNAL_BUILDING_RENAMED
from .building import building_id, building_name, default_central, get_central_entry
from .fil_pilote import iter_room_entries

_TICK = timedelta(minutes=1)


def room_climate_id(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        "climate", DOMAIN, f"electric_heater_room_{entry.entry_id}"
    )


def room_energy_sensor(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """Compteur d'énergie réel du radiateur (sensor.*_energy en kWh), détecté automatiquement.

    Ordre : option « energy_sensor » > même appareil que le relais fil pilote >
    même pièce HA que le radiateur (nom contenant radiateur / chauffage / nom de la pièce).
    """
    data = {**dict(entry.data), **dict(entry.options or NO_OPTIONS)}
    if data.get("energy_sensor"):
        return str(data["energy_sensor"])
    from homeassistant.helpers import device_registry as dr

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)

    def _is_energy(ent: er.RegistryEntry) -> bool:
        if ent.domain != "sensor" or ent.platform == DOMAIN or ent.disabled_by:
            return False
        st = hass.states.get(ent.entity_id)
        dclass = ent.device_class or ent.original_device_class or (st and st.attributes.get("device_class"))
        unit = (st and st.attributes.get("unit_of_measurement")) or ent.unit_of_measurement
        return dclass == "energy" or unit in ("kWh", "Wh")

    def _area(ent: er.RegistryEntry) -> str | None:
        if ent.area_id:
            return ent.area_id
        dev = dev_reg.async_get(ent.device_id) if ent.device_id else None
        return dev.area_id if dev else None

    def _best(cands: list[er.RegistryEntry]) -> str | None:
        cands = sorted(cands, key=lambda e: (not e.entity_id.endswith("_energy"), e.entity_id))
        return cands[0].entity_id if cands else None

    relay = ent_reg.async_get(data.get("fil_pilote_select") or "")
    if relay and relay.device_id:
        found = _best([e for e in er.async_entries_for_device(ent_reg, relay.device_id) if _is_energy(e)])
        if found:
            return found
    climate = ent_reg.async_get(room_climate_id(hass, entry) or "")
    areas = {a for a in (_area(climate) if climate else None, _area(relay) if relay else None) if a}
    if not areas:
        return None
    name = str(data.get("name") or "").lower().split()
    hints = ("radiateur", "chauffage", "heater", "radiator")
    cands = [
        e for e in ent_reg.entities.values()
        if _is_energy(e) and _area(e) in areas
        and (any(h in e.entity_id for h in hints) or any(w in e.entity_id for w in name if len(w) > 3))
    ]
    return _best(cands)


def _heating(hass: HomeAssistant, eid: str | None) -> bool:
    st = hass.states.get(eid) if eid else None
    return bool(st and st.attributes.get("hvac_action") == "heating")


def _power(entry: ConfigEntry) -> float:
    try:
        return float((entry.options or NO_OPTIONS).get(CONF_POWER, entry.data.get(CONF_POWER)) or 0)
    except (TypeError, ValueError):
        return 0.0


def stat_uid(entry_id: str, kind: str, daily: bool) -> str:
    suffix = "jour" if daily else "total"
    return f"electric_heater_room_{entry_id}_{'chauffe' if kind == 'time' else 'conso'}_{suffix}"


_KEYS = {
    ("time", True): "chauffe_jour",
    ("time", False): "chauffe_total",
    ("energy", True): "conso_jour",
    ("energy", False): "conso_total",
}


class RoomHeatingTimeSensor(RoomEntity, RestoreSensor):
    """Temps de chauffe (h) ou consommation estimée (kWh = h x puissance) d'un radiateur."""

    _attr_has_entity_name = True
    _attr_suggested_display_precision = 2

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, daily: bool, kind: str = "time") -> None:
        self.hass = hass
        self.entry = entry
        self._daily = daily
        self._kind = kind
        self._attr_translation_key = _KEYS[(kind, daily)]
        self._attr_unique_id = stat_uid(entry.entry_id, kind, daily)
        if kind == "time":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.HOURS
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_state_class = SensorStateClass.TOTAL if daily else SensorStateClass.TOTAL_INCREASING
        self._hours = 0.0
        self._since: float | None = None
        self._climate: str | None = None
        if daily:
            self._attr_last_reset = dt_util.start_of_local_day()

    @property
    def native_value(self) -> float:
        return round(self._hours + self._running(), 3)

    def _factor(self) -> float:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id) or self.entry
        return 1.0 if self._kind == "time" else _power(current) / 1000

    def _running(self) -> float:
        hours = (time.monotonic() - self._since) / 3600 if self._since is not None else 0.0
        return hours * self._factor()

    def _flush(self) -> None:
        self._hours += self._running()
        if self._since is not None:
            self._since = time.monotonic()

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_sensor_data()
        last_state = await self.async_get_last_state()
        if last and last.native_value is not None:
            try:
                value = float(last.native_value)  # type: ignore[arg-type]  # levée attrapée volontairement
            except (TypeError, ValueError):
                value = 0.0
            same_day = (
                not self._daily
                or (last_state and dt_util.as_local(last_state.last_updated).date() == dt_util.now().date())
            )
            self._hours = value if same_day else 0.0
        self._link_climate()
        self.async_on_remove(async_track_time_interval(self.hass, self._tick, _TICK))
        if self._daily:
            self.async_on_remove(
                async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=0)
            )
        self._on_change()

    def _link_climate(self) -> None:
        """Lie le radiateur ; réessayé tant qu'il n'est pas encore enregistré (ordre des plateformes)."""
        if self._climate:
            return
        self._climate = room_climate_id(self.hass, self.entry)
        if self._climate:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._climate], self._on_change)
            )

    @callback
    def _on_change(self, _event: Event[Any] | datetime | None = None) -> None:
        self._link_climate()
        heating = _heating(self.hass, self._climate)
        if heating and self._since is None:
            self._since = time.monotonic()
        elif not heating and self._since is not None:
            self._hours += self._running()
            self._since = None
        self.async_write_ha_state()

    @callback
    def _tick(self, _now: datetime | None = None) -> None:
        if not self._climate:
            self._on_change()
        self._flush()
        self.async_write_ha_state()

    @callback
    def _midnight(self, _now: datetime | None = None) -> None:
        self._hours = 0.0
        if self._since is not None:
            self._since = time.monotonic()
        self._attr_last_reset = dt_util.start_of_local_day()
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"en_chauffe": self._since is not None, "radiateur": self._climate}


class CentralStatSensor(CentralEntity, SensorEntity):
    """Somme des radiateurs du bâtiment (temps de chauffe ou consommation)."""

    _attr_has_entity_name = True
    _attr_suggested_display_precision = 2

    def __init__(self, hass: HomeAssistant, daily: bool, kind: str, entry: ConfigEntry | None = None) -> None:
        self.hass = hass
        self.entry = entry
        self._daily = daily
        self._kind = kind
        self._attr_translation_key = f"maison_{_KEYS[(kind, daily)]}"
        self._attr_unique_id = f"electric_heater_central_{'chauffe' if kind == 'time' else 'conso'}_{'jour' if daily else 'total'}"
        self._attr_state_class = SensorStateClass.TOTAL if daily else SensorStateClass.TOTAL_INCREASING
        if kind == "time":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.HOURS
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        if daily:
            self._attr_last_reset = dt_util.start_of_local_day()
        self._detail: dict[str, float] = {}

    def _rooms(self) -> list[ConfigEntry]:
        return iter_room_entries(self.hass, self.central_id)

    def _label(self, entry: ConfigEntry) -> str:
        return str(entry.data.get("name") or entry.title)

    def _sources(self) -> dict[str, str]:
        reg = er.async_get(self.hass)
        out = {}
        for entry in self._rooms():
            eid = reg.async_get_entity_id("sensor", DOMAIN, stat_uid(entry.entry_id, self._kind, self._daily))
            if eid:
                out[eid] = self._label(entry)
        return out

    def _metered(self, est_eid: str) -> float | None:
        """Consommation lue sur le compteur réel de la pièce (prioritaire sur l'estimation)."""
        if self._kind == "time":
            return None
        reg = er.async_get(self.hass)
        est = reg.async_get(est_eid)
        if not est or not est.config_entry_id:
            return None
        day_eid = reg.async_get_entity_id(
            "sensor", DOMAIN, f"electric_heater_room_{est.config_entry_id}_compteur_jour"
        )
        day = self.hass.states.get(day_eid) if day_eid else None
        if day is None:
            return None
        if self._daily:
            return _kwh(day)
        meter = day.attributes.get("compteur")
        return _kwh(self.hass.states.get(meter)) if meter else None

    def _meter_linked(self, est_eid: str) -> bool:
        """Un compteur réel est lié à la pièce (même s'il est momentanément illisible)."""
        if self._kind == "time" or self._daily:
            return False
        reg = er.async_get(self.hass)
        est = reg.async_get(est_eid)
        if not est or not est.config_entry_id:
            return False
        day_eid = reg.async_get_entity_id(
            "sensor", DOMAIN, f"electric_heater_room_{est.config_entry_id}_compteur_jour"
        )
        day = self.hass.states.get(day_eid) if day_eid else None
        return bool(day and day.attributes.get("compteur"))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_track_time_interval(self.hass, self._update, _TICK))
        self._update()

    @callback
    def _update(self, _now: datetime | None = None) -> None:
        detail: dict[str, float] = {}
        sources = self._sources()
        for eid, name in sources.items():
            real = self._metered(eid)
            if real is not None:
                detail[name] = round(real, 3)
                continue
            if self._meter_linked(eid):
                continue  # compteur lié mais illisible : surtout pas l'estimation à la place
            st = self.hass.states.get(eid)
            try:
                detail[name] = round(float(st.state), 3)  # type: ignore[union-attr]  # levée attrapée volontairement
            except (AttributeError, TypeError, ValueError):
                continue
        if not self._daily and len(detail) < len(sources):
            # Total cumulé (total_increasing) : une source pas encore chargée (redémarrage) ferait baisser la
            # somme, et le recorder y verrait une remise à zéro (faux « change » de plusieurs milliers de kWh).
            # On garde la dernière valeur complète, ou « inconnu » tant qu'on n'en a pas.
            self.async_write_ha_state()
            return
        self._detail = detail
        self._attr_native_value = round(sum(detail.values()), 3)
        if self._daily:
            self._attr_last_reset = dt_util.start_of_local_day()
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"par_radiateur": self._detail}


class CentralMeteredEnergySensor(CentralEntity, SensorEntity):
    """Somme des compteurs d'énergie réels liés aux radiateurs (kWh)."""

    _attr_has_entity_name = True
    _attr_translation_key = "conso_compteurs"
    _attr_unique_id = "electric_heater_central_conso_compteurs"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry | None = None) -> None:
        self.hass = hass
        self.entry = entry
        self._detail: dict[str, float] = {}
        self._links: dict[str, str] = {}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_track_time_interval(self.hass, self._update, _TICK))
        self._update()

    @callback
    def _update(self, _now: datetime | None = None) -> None:
        detail: dict[str, float] = {}
        links: dict[str, str] = {}
        missing = False
        for entry in iter_room_entries(self.hass, self.central_id):
            eid = room_energy_sensor(self.hass, entry)
            if not eid:
                continue
            name = entry.data.get("name") or entry.title
            links[name] = eid
            st = self.hass.states.get(eid)
            try:
                value = float(st.state)  # type: ignore[union-attr]  # levée attrapée volontairement
            except (AttributeError, TypeError, ValueError):
                missing = True
                continue
            if (st.attributes.get("unit_of_measurement") or "") == "Wh":  # type: ignore[union-attr]  # levée attrapée volontairement
                value /= 1000
            detail[name] = round(value, 3)
        self._links = links
        if missing:
            # Compteur indisponible : pas de somme partielle (fausse remise à zéro côté statistiques).
            self.async_write_ha_state()
            return
        self._detail = detail
        self._attr_native_value = round(sum(detail.values()), 3) if detail else None
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"par_radiateur": self._detail, "compteurs": self._links}


def is_global_stats_host(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Le total « toutes dépendances » est porté par un seul central (historique, sinon le premier)."""
    host = default_central(hass)
    return host is not None and host.entry_id == entry.entry_id


class GlobalStatSensor(CentralStatSensor):
    """Total « toutes dépendances » : somme des radiateurs de tous les bâtiments."""

    def __init__(self, hass: HomeAssistant, daily: bool, kind: str, entry: ConfigEntry | None = None) -> None:
        super().__init__(hass, daily=daily, kind=kind, entry=entry)
        self._attr_translation_key = f"global_{_KEYS[(kind, daily)]}"
        self._attr_unique_id = f"electric_heater_global_{_KEYS[(kind, daily)]}"
        self._by_building: dict[str, float] = {}

    def _rooms(self) -> list[ConfigEntry]:
        return iter_room_entries(self.hass)

    def _building(self, entry: ConfigEntry) -> str:
        # Nom de l'entrée bâtiment (repli : titre du thermostat).
        return building_name(self.hass, get_central_entry(self.hass, building_id(self.hass, entry)))

    def _label(self, entry: ConfigEntry) -> str:
        # Deux bâtiments peuvent avoir un « Salon » : le nom du bâtiment lève l'ambiguïté.
        return f"{self._building(entry)} · {super()._label(entry)}"

    @callback
    def _update(self, _now: datetime | None = None) -> None:
        by_building: dict[str, float] = {}
        for entry in self._rooms():
            by_building.setdefault(self._building(entry), 0.0)
        super()._update(_now)
        for label, value in self._detail.items():
            building = label.split(" · ", 1)[0]
            by_building[building] = round(by_building.get(building, 0.0) + value, 3)
        self._by_building = by_building
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Bâtiment renommé : libellés « Bâtiment · Pièce » et « par_batiment » à jour tout de suite.
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_BUILDING_RENAMED, self._update))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"par_radiateur": self._detail, "par_batiment": self._by_building}


def _kwh(state: State | None) -> float | None:
    if state is None or state.state in ("unknown", "unavailable"):
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    return value / 1000 if (state.attributes.get("unit_of_measurement") or "") == "Wh" else value


class RoomMeterDailySensor(RoomEntity, RestoreSensor):
    """Consommation du jour lue sur le compteur kWh réel du radiateur."""

    _attr_has_entity_name = True
    _attr_translation_key = "conso_compteur_jour"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = f"electric_heater_room_{entry.entry_id}_compteur_jour"
        self._meter: str | None = None
        self._unsub: Callable[[], None] | None = None
        self._base: float | None = None
        self._acc = 0.0
        self._value: float | None = None
        self._attr_last_reset = dt_util.start_of_local_day()

    @property
    def available(self) -> bool:
        return self._meter is not None

    @property
    def native_value(self) -> Any:
        return None if self._value is None else round(self._value, 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "compteur": self._meter,
            "index_minuit": self._base,
            "cumul_avant_remise": round(self._acc, 3),
            "jour": dt_util.now().date().isoformat(),
        }

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.attributes.get("jour") == dt_util.now().date().isoformat():
            try:
                self._base = float(last.attributes.get("index_minuit"))  # type: ignore[arg-type]  # levée attrapée volontairement
                self._acc = float(last.attributes.get("cumul_avant_remise") or 0)
            except (TypeError, ValueError):
                self._base = None
        self.async_on_remove(
            async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=0)
        )
        self.async_on_remove(async_track_time_interval(self.hass, self._relink, timedelta(minutes=5)))
        self.async_on_remove(lambda: self._unsub and self._unsub())
        self._relink()

    @callback
    def _relink(self, _now: datetime | None = None) -> None:
        current = self.hass.config_entries.async_get_entry(self.entry.entry_id) or self.entry
        meter = room_energy_sensor(self.hass, current)
        if meter != self._meter:
            if self._unsub:
                self._unsub()
                self._unsub = None
            if self._meter is not None:
                self._base, self._acc = None, 0.0
            self._meter = meter
            if meter:
                self._unsub = async_track_state_change_event(self.hass, [meter], self._on_meter)
        self._on_meter()

    @callback
    def _on_meter(self, _event: Event[Any] | datetime | None = None) -> None:
        cur = _kwh(self.hass.states.get(self._meter)) if self._meter else None
        if cur is not None:
            if self._base is None:
                self._base = cur
            elif cur < self._base - 0.001:
                # Compteur remis à zéro : on garde ce qui a déjà été compté aujourd'hui.
                self._acc += (self._value or 0) - self._acc
                self._base = cur
            self._value = self._acc + max(cur - self._base, 0.0)
        self.async_write_ha_state()

    @callback
    def _midnight(self, _now: datetime | None = None) -> None:
        cur = _kwh(self.hass.states.get(self._meter)) if self._meter else None
        self._base = cur
        self._acc = 0.0
        self._value = 0.0 if cur is not None else None
        self._attr_last_reset = dt_util.start_of_local_day()
        self.async_write_ha_state()


class CentralMeterDailySensor(CentralEntity, SensorEntity):
    """Somme des consommations du jour lues sur les compteurs réels."""

    _attr_has_entity_name = True
    _attr_translation_key = "conso_compteurs_jour"
    _attr_unique_id = "electric_heater_central_compteurs_jour"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry | None = None) -> None:
        self.hass = hass
        self.entry = entry
        self._detail: dict[str, float] = {}
        self._attr_last_reset = dt_util.start_of_local_day()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_track_time_interval(self.hass, self._update, _TICK))
        self._update()

    @callback
    def _update(self, _now: datetime | None = None) -> None:
        reg = er.async_get(self.hass)
        detail: dict[str, float] = {}
        for entry in iter_room_entries(self.hass, self.central_id):
            eid = reg.async_get_entity_id("sensor", DOMAIN, f"electric_heater_room_{entry.entry_id}_compteur_jour")
            st = self.hass.states.get(eid) if eid else None
            try:
                detail[entry.data.get("name") or entry.title] = round(float(st.state), 3)  # type: ignore[union-attr]  # levée attrapée volontairement
            except (AttributeError, TypeError, ValueError):
                continue
        self._detail = detail
        self._attr_native_value = round(sum(detail.values()), 3) if detail else None
        self._attr_last_reset = dt_util.start_of_local_day()
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"par_radiateur": self._detail}
