"""Config flow : thermostat virtuel + radiateurs fil pilote."""
from __future__ import annotations
from homeassistant.config_entries import ConfigFlowResult
from typing import Any, Literal, cast

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .temps import round_temp
import uuid

from .building import (
    building_entries_list,
    building_name,
    central_entries,
    free_buildings,
    get_central_entry,
    iter_room_entries,
)
from .season import (
    CONF_SAISON_ACTIVE,
    CONF_DEBUT_SAISON,
    CONF_FIN_SAISON,
    CONF_CAPTEUR_EXT,
    CONF_SEUIL_EXT,
    DEFAULT_DEBUT,
    DEFAULT_FIN,
    DEFAULT_SEUIL,
)
from .safety import (

    CONF_MAX_SAFE_TEMP,
    CONF_OVERHEAT_MARGIN,
    CONF_UNSTABLE_COUNT,
    DEFAULT_MAX_SAFE_TEMP,
    DEFAULT_OVERHEAT_MARGIN,
    DEFAULT_UNSTABLE_COUNT,
)
from .const import (
    ABOVE_TARGET_MODES,
    CONF_ABOVE_TARGET_MODE,
    CONF_HYSTERESIS,
    CONF_RESYNC_INTERVAL,
    CONF_NOTIFICATIONS,
    CONF_PERSONS,
    CONF_NOTIFY_SERVICE,
    CONF_WINDOW_OFF_DELAY,
    DEFAULT_ABOVE_TARGET_MODE,
    HYSTERESIS,
    RESYNC_INTERVAL_MIN,
    WINDOW_OFF_DELAY,
    CENTRAL,
    BUILDING,
    CONF_BUILDING_ENTRY_ID,
    CONF_CENTRAL_ENTRY_ID,
    LEGACY_CENTRAL_UID,
    CONF_CALENDAR_OFF_MODE,
    CONF_CALENDAR_ON_MODE,
    CONF_FIL_PILOTE_SELECT,
    CONF_POWER,
    CONF_ENERGY_SENSOR,
    CONF_HEATING_CALENDAR,
    CONF_AWAY_DELAY,
    CONF_PRESENCE_AWAY_MODE,
    CONF_PRESENCE_ENTITIES,
    CONF_PRESENCE_SENSOR,
    CONF_REGULATE_ECO,
    CONF_PANEL_ADMIN_ONLY,
    CONF_PANEL_ENABLED,
    CONF_PANEL_TITLE,
    CONF_VACATION_END_DATE,
    CONF_VACATION_MODE,
    DEFAULT_PANEL_ADMIN_ONLY,
    DEFAULT_PANEL_ENABLED,
    DEFAULT_PANEL_TITLE,
    DEFAULT_AWAY_DELAY,
    DEFAULT_REGULATE_ECO,
    DEFAULT_VACATION_MODE,
    NEW_DEFAULT_WINDOW_MODE,
    VACATION_MODE_LABELS,
    VACATION_MODES,
    CONF_TEMP_METHOD,
    CONF_TEMP_METHOD_AVERAGE,
    CONF_TEMP_METHOD_REFERENCE,
    CONF_TEMPERATURE_SENSOR,
    CONF_WEATHER,
    CONF_WINDOW_MODE,
    CONF_WINDOW_SENSORS,
    CALENDAR_OFF_MODES,
    DEFAULT_CALENDAR_OFF_MODE,
    DEFAULT_WINDOW_MODE,
    DOMAIN,
    PRESET_COMFORT,
    PRESET_ECO,
    PRESET_LABELS,
    PRESETS,
    ROOM,
    WINDOW_MODES,
)

_TEMP_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
)
_PRESENCE_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "binary_sensor", "person", "group"])
)
_PRESENCE_ENTITIES = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain=["person", "group", "binary_sensor", "sensor"], multiple=True
    )
)
_VACATION_MODE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(value=m, label=VACATION_MODE_LABELS[m])
            for m in VACATION_MODES
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)
_CALENDAR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["calendar", "schedule"])
)
_WEATHER = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="weather")
)
_FIL_PILOTE = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["select", "climate"])
)
_WINDOWS_FALLBACK = selector.EntitySelector(
    selector.EntitySelectorConfig(multiple=True, domain="binary_sensor")
)
_PRESET = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=p, label=PRESET_LABELS[p]) for p in PRESETS],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)
_WINDOW_MODE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=p, label=PRESET_LABELS[p]) for p in WINDOW_MODES],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)
_ABOVE_TARGET_MODE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=p, label=PRESET_LABELS[p]) for p in ABOVE_TARGET_MODES],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)
_CALENDAR_OFF_MODE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=p, label=PRESET_LABELS[p]) for p in CALENDAR_OFF_MODES],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)


def _int_number(min_v: float, max_v: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_v, max=max_v, step=1, mode=selector.NumberSelectorMode.BOX, unit_of_measurement=unit
        )
    )


_WINDOW_CLASSES = {"window", "opening", "door", "garage_door"}


def _number(min_v: float, max_v: float, step: float | Literal["any"] = "any") -> selector.NumberSelector:
    # step "any" : le frontend ne recalcule pas la valeur par pas de 0,1
    # (sinon affichage du type 20,199999999999998). Arrondi à 0,1 °C côté intégration.
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_v, max=max_v, step=step, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="C"
        )
    )


def _temp_default(d: dict[str, Any], key: str, default: float, lo: float, hi: float) -> float:
    """Valeur par défaut d'une consigne : arrondie à 0,1 °C et ramenée dans les bornes du champ."""
    value = round_temp(d.get(key, default))
    if value is None:
        value = default
    return cast(float, round_temp(min(max(value, lo), hi)))


def _with_default(
    key: str, selector_obj: Any, defaults: dict[str, Any] | None, required: bool = False
) -> dict[vol.Marker, Any]:
    val = (defaults or {}).get(key)
    marker = vol.Required if required else vol.Optional
    if val:
        return {marker(key, default=val): selector_obj}
    return {marker(key): selector_obj}


def _parse_windows(value: Any) -> list[str]:
    from .fil_pilote import parse_window_sensors

    return parse_window_sensors({CONF_WINDOW_SENSORS: value})


def _window_options(
    hass: HomeAssistant | None, current: list[str] | None = None
) -> list[selector.SelectOptionDict]:
    options: list[selector.SelectOptionDict] = []
    if hass is None:
        return options
    for state in hass.states.async_all("binary_sensor"):
        dc = state.attributes.get("device_class")
        eid = state.entity_id
        hint = f"{eid} {state.name}".lower()
        if dc not in _WINDOW_CLASSES and "fenetre" not in hint and "window" not in hint and "porte" not in hint:
            continue
        label = f"{state.name}  —  {eid}"
        options.append(selector.SelectOptionDict(value=eid, label=label))
    # Valeurs déjà configurées toujours acceptées (même si elles ne passent plus le filtre),
    # sinon la validation échoue avec « value must be one of [...] ».
    known = {o["value"] for o in options}
    for eid in current or []:
        if eid not in known and eid.split(".", 1)[0] in ("binary_sensor", "sensor", "input_boolean", "cover"):
            st = hass.states.get(eid)
            options.append({"value": eid, "label": f"{st.name if st else eid}  —  {eid}"})
            known.add(eid)
    options.sort(key=lambda item: item["label"].lower())
    return options


def _windows_selector(
    hass: HomeAssistant | None, current: list[str] | None = None
) -> selector.SelectSelector | selector.EntitySelector:
    options = _window_options(hass, current)
    if not options:
        return _WINDOWS_FALLBACK
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            multiple=True,
            custom_value=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _windows_field(defaults: dict[str, Any] | None, hass: HomeAssistant | None = None) -> dict[vol.Marker, Any]:
    windows = _parse_windows((defaults or {}).get(CONF_WINDOW_SENSORS))
    selector_obj = _windows_selector(hass, windows)
    if windows:
        return {vol.Optional(CONF_WINDOW_SENSORS, default=windows): selector_obj}
    return {vol.Optional(CONF_WINDOW_SENSORS): selector_obj}


def notify_list(value: Any) -> list[str]:
    """Services notify (liste, ou ancien texte « a, b »)."""
    if not value:
        return []
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    out: list[str] = []
    for item in items:
        name = str(item).strip()
        if name and not name.startswith("notify."):
            name = f"notify.{name}"
        if name and name not in out:
            out.append(name)
    return out


def _notify_selector(hass: HomeAssistant | None, current: Any = None) -> selector.SelectSelector:
    """Liste déroulante des services notify.* (application mobile en premier)."""
    names: list[str] = []
    if hass is not None:
        names = sorted(hass.services.async_services().get("notify", {}))
    options: list[selector.SelectOptionDict] = []
    for name in sorted(names, key=lambda n: (not n.startswith("mobile_app_"), n)):
        label = name
        if name.startswith("mobile_app_"):
            label = f"📱 {name.removeprefix('mobile_app_').replace('_', ' ')}  —  notify.{name}"
        else:
            label = f"notify.{name}"
        options.append({"value": f"notify.{name}", "label": label})
    for cur in notify_list(current):
        if cur not in {o["value"] for o in options}:
            options.append(selector.SelectOptionDict(value=cur, label=cur))
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options, mode=selector.SelectSelectorMode.DROPDOWN, custom_value=True, multiple=True
        )
    )


def _persons_field(d: dict[str, Any], hass: HomeAssistant | None) -> dict[vol.Marker, Any]:
    """Sélecteur des personnes, sans les appareils (Tablette, iPad, mqtt...) ni la maison."""
    exclude: list[str] = []
    if hass is not None:
        from .occupancy import is_real_person

        exclude = [st.entity_id for st in hass.states.async_all("person") if not is_real_person(st)]
    sel = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="person", multiple=True, exclude_entities=exclude)
    )
    current = [e for e in (d.get(CONF_PERSONS) or []) if e not in exclude]
    return {vol.Optional(CONF_PERSONS, description={"suggested_value": current}): sel}


def _central_schema(defaults: dict[str, Any] | None = None, hass: HomeAssistant | None = None, is_new: bool = False) -> vol.Schema:
    d = defaults or {}
    schema: dict[vol.Marker, Any] = {
        vol.Optional(CONF_NAME, default=d.get(CONF_NAME, "Thermostat virtuel")): str,
        vol.Required(
            CONF_TEMP_METHOD,
            default=d.get(CONF_TEMP_METHOD, CONF_TEMP_METHOD_REFERENCE),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=CONF_TEMP_METHOD_REFERENCE, label="Sonde que je choisis",),
                    selector.SelectOptionDict(value=CONF_TEMP_METHOD_AVERAGE, label="Moyenne des sondes des pieces",),
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
    }
    schema.update(_with_default(CONF_TEMPERATURE_SENSOR, _TEMP_SENSOR, d))
    schema.update(_with_default(CONF_WEATHER, _WEATHER, d))
    schema.update(_with_default(CONF_HEATING_CALENDAR, _CALENDAR, d))
    schema.update(
        {
            vol.Required(
                CONF_CALENDAR_ON_MODE,
                default=d.get(CONF_CALENDAR_ON_MODE, PRESET_COMFORT),
            ): _PRESET,
            vol.Required(
                CONF_CALENDAR_OFF_MODE,
                default=(
                    d.get(CONF_CALENDAR_OFF_MODE)
                    if d.get(CONF_CALENDAR_OFF_MODE) in CALENDAR_OFF_MODES
                    else DEFAULT_CALENDAR_OFF_MODE
                ),
            ): _CALENDAR_OFF_MODE,
            vol.Required(
                CONF_PRESENCE_AWAY_MODE,
                default=d.get(CONF_PRESENCE_AWAY_MODE, PRESET_ECO),
            ): _PRESET,
        }
    )
    schema.update(_with_default(CONF_PRESENCE_SENSOR, _PRESENCE_SENSOR, d))
    pe_default = [str(x) for x in (d.get(CONF_PRESENCE_ENTITIES) or []) if x]
    schema[vol.Optional(CONF_PRESENCE_ENTITIES, description={"suggested_value": pe_default})] = _PRESENCE_ENTITIES
    schema[
        vol.Required(CONF_AWAY_DELAY, default=d.get(CONF_AWAY_DELAY, DEFAULT_AWAY_DELAY))
    ] = _int_number(0, 120, "min")
    schema.update(_persons_field(d, hass))
    schema.update(_windows_field(d, hass))
    win_default = NEW_DEFAULT_WINDOW_MODE if is_new else DEFAULT_WINDOW_MODE
    schema.update(
        {
            vol.Required(
                CONF_WINDOW_MODE,
                default=d.get(CONF_WINDOW_MODE, win_default),
            ): _WINDOW_MODE,
            vol.Required(
                CONF_REGULATE_ECO,
                default=d.get(CONF_REGULATE_ECO, DEFAULT_REGULATE_ECO),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_VACATION_MODE,
                default=(
                    d.get(CONF_VACATION_MODE)
                    if d.get(CONF_VACATION_MODE) in VACATION_MODES
                    else DEFAULT_VACATION_MODE
                ),
            ): _VACATION_MODE,
            vol.Optional(
                CONF_VACATION_END_DATE,
                description={"suggested_value": d.get(CONF_VACATION_END_DATE) or ""},
            ): selector.TextSelector(),
            vol.Required(
                CONF_PANEL_ENABLED,
                default=d.get(CONF_PANEL_ENABLED, DEFAULT_PANEL_ENABLED),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_PANEL_TITLE,
                default=d.get(CONF_PANEL_TITLE, DEFAULT_PANEL_TITLE),
            ): selector.TextSelector(),
            vol.Required(
                CONF_PANEL_ADMIN_ONLY,
                default=d.get(CONF_PANEL_ADMIN_ONLY, DEFAULT_PANEL_ADMIN_ONLY),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ABOVE_TARGET_MODE,
                default=(d.get(CONF_ABOVE_TARGET_MODE) if d.get(CONF_ABOVE_TARGET_MODE) in ABOVE_TARGET_MODES else DEFAULT_ABOVE_TARGET_MODE),
            ): _ABOVE_TARGET_MODE,
            vol.Required(
                CONF_HYSTERESIS,
                default=d.get(CONF_HYSTERESIS, HYSTERESIS[PRESET_COMFORT]),
            ): _number(0.1, 2.0),
            vol.Required(
                CONF_WINDOW_OFF_DELAY,
                default=d.get(CONF_WINDOW_OFF_DELAY, WINDOW_OFF_DELAY),
            ): _int_number(0, 600, "s"),
            vol.Required(
                CONF_RESYNC_INTERVAL,
                default=d.get(CONF_RESYNC_INTERVAL, RESYNC_INTERVAL_MIN),
            ): _int_number(1, 120, "min"),
            vol.Required(
                CONF_MAX_SAFE_TEMP, default=d.get(CONF_MAX_SAFE_TEMP, DEFAULT_MAX_SAFE_TEMP)
            ): _number(15, 30),
            vol.Required(
                CONF_OVERHEAT_MARGIN, default=d.get(CONF_OVERHEAT_MARGIN, DEFAULT_OVERHEAT_MARGIN)
            ): _number(0.5, 10),
            vol.Required(
                CONF_UNSTABLE_COUNT, default=d.get(CONF_UNSTABLE_COUNT, DEFAULT_UNSTABLE_COUNT)
            ): _int_number(2, 50, "fois/h"),
            vol.Required(
                CONF_SAISON_ACTIVE, default=d.get(CONF_SAISON_ACTIVE, True)
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_DEBUT_SAISON, default=d.get(CONF_DEBUT_SAISON, DEFAULT_DEBUT)
            ): selector.TextSelector(),
            vol.Required(
                CONF_FIN_SAISON, default=d.get(CONF_FIN_SAISON, DEFAULT_FIN)
            ): selector.TextSelector(),
            vol.Optional(
                CONF_CAPTEUR_EXT,
                description={"suggested_value": d.get(CONF_CAPTEUR_EXT) or None},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["sensor", "weather"])
            ),
            vol.Required(
                CONF_SEUIL_EXT, default=d.get(CONF_SEUIL_EXT, DEFAULT_SEUIL)
            ): _number(5, 25),
            vol.Required(
                CONF_NOTIFICATIONS, default=d.get(CONF_NOTIFICATIONS, True)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_NOTIFY_SERVICE,
                description={"suggested_value": notify_list(d.get(CONF_NOTIFY_SERVICE)) or None},
            ): _notify_selector(hass, d.get(CONF_NOTIFY_SERVICE)),
        }
    )
    schema.update(
        {
            vol.Required(
                "comfort_temp", default=_temp_default(d, "comfort_temp", 20.0, 15, 30)
            ): _number(15, 30),
            vol.Required(
                "comfort_m1_temp", default=_temp_default(d, "comfort_m1_temp", 19.0, 15, 30)
            ): _number(15, 30),
            vol.Required(
                "comfort_m2_temp", default=_temp_default(d, "comfort_m2_temp", 18.0, 15, 30)
            ): _number(15, 30),
            vol.Required(
                "eco_temp", default=_temp_default(d, "eco_temp", 16.5, 10, 25)
            ): _number(10, 25),
            vol.Required(
                "frost_temp", default=_temp_default(d, "frost_temp", 7.0, 5, 15)
            ): _number(5, 15),
            vol.Required("min_temp", default=_temp_default(d, "min_temp", 7.0, 5, 15)): _number(5, 15),
            vol.Required("max_temp", default=_temp_default(d, "max_temp", 30.0, 20, 35)): _number(20, 35),
            vol.Required("temp_step", default=d.get("temp_step", 0.1)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0.1, max=1.0, step=0.1, mode=selector.NumberSelectorMode.BOX)
            ),
        }
    )
    return vol.Schema(schema)


def _select(options: list[selector.SelectOptionDict]) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
    )


def _building_field(d: dict[str, Any], hass: HomeAssistant | None) -> dict[vol.Marker, Any]:
    """Radiateur → champ « Bâtiment » (bâtiments qui ont un thermostat), à partir de deux."""
    if hass is None:
        return {}
    centrals = central_entries(hass)
    if len(centrals) < 2:
        return {}
    current = get_central_entry(hass, d.get(CONF_CENTRAL_ENTRY_ID))
    options = [selector.SelectOptionDict(value=e.entry_id, label=building_name(hass, e)) for e in centrals]
    default = current.entry_id if current else centrals[0].entry_id
    return {vol.Required(CONF_CENTRAL_ENTRY_ID, default=default): _select(options)}


def _thermostat_building_field(
    hass: HomeAssistant, keep: str | None = None, current: str | None = None
) -> dict[vol.Marker, Any]:
    """Thermostat → champ « Bâtiment » parmi les bâtiments libres (1 thermostat max par bâtiment).

    Caché s'il n'y a pas de choix (un seul bâtiment possible, déjà le sien).
    """
    candidates = free_buildings(hass, keep)
    ids = [b.entry_id for b in candidates]
    if not candidates or (len(candidates) == 1 and (current in ids or current is None)):
        return {}
    options = [selector.SelectOptionDict(value=b.entry_id, label=str(b.title)) for b in candidates]
    default = current if current in ids else ids[0]
    return {vol.Required(CONF_BUILDING_ENTRY_ID, default=default): _select(options)}


def _building_name_taken(hass: HomeAssistant, name: Any, exclude: str | None = None) -> bool:
    """Nom déjà porté par un autre bâtiment (sans tenir compte des majuscules ni des espaces)."""
    wanted = " ".join(str(name or "").split()).casefold()
    return any(
        " ".join(str(e.title or e.data.get(CONF_NAME, "")).split()).casefold() == wanted
        for e in building_entries_list(hass)
        if e.entry_id != exclude
    )


def _room_links(hass: HomeAssistant, user_input: dict[str, Any], current: Any = None) -> dict[str, Any]:
    """Radiateur : thermostat choisi (sinon l'actuel, sinon le central par défaut) et son bâtiment."""
    central = get_central_entry(hass, user_input.get(CONF_CENTRAL_ENTRY_ID) or current)
    return {
        CONF_CENTRAL_ENTRY_ID: central.entry_id if central else None,
        CONF_BUILDING_ENTRY_ID: central.data.get(CONF_BUILDING_ENTRY_ID) if central else None,
    }


def _move_thermostat(hass: HomeAssistant, central: config_entries.ConfigEntry, new_building: Any) -> None:
    """Thermostat déplacé dans un autre bâtiment : ses radiateurs le suivent."""
    if not new_building or new_building == central.data.get(CONF_BUILDING_ENTRY_ID):
        return
    for room in iter_room_entries(hass, central.entry_id):
        hass.config_entries.async_update_entry(
            room, data={**room.data, CONF_BUILDING_ENTRY_ID: new_building}
        )
    for room in iter_room_entries(hass):
        # Radiateurs restés dans le bâtiment d'arrivée (son thermostat avait été supprimé).
        if room.data.get(CONF_BUILDING_ENTRY_ID) == new_building:
            hass.config_entries.async_update_entry(
                room, data={**room.data, CONF_CENTRAL_ENTRY_ID: central.entry_id}
            )


def _with_fields(extra: dict[vol.Marker, Any], schema: vol.Schema) -> vol.Schema:
    return vol.Schema({**extra, **schema.schema})


def _building_schema(name: str | None = None) -> vol.Schema:
    marker = vol.Required(CONF_NAME, default=name) if name else vol.Required(CONF_NAME)
    return vol.Schema({marker: str})


def _room_schema(defaults: dict[str, Any] | None = None, hass: HomeAssistant | None = None) -> vol.Schema:
    d = defaults or {}
    name_default = d.get(CONF_NAME)
    schema: dict[vol.Marker, Any] = {}
    if name_default:
        schema[vol.Required(CONF_NAME, default=name_default)] = str
    else:
        schema[vol.Required(CONF_NAME)] = str
    schema.update(_building_field(d, hass))
    schema.update(_with_default(CONF_FIL_PILOTE_SELECT, _FIL_PILOTE, d, required=True))
    schema.update(_with_default(CONF_TEMPERATURE_SENSOR, _TEMP_SENSOR, d, required=True))
    schema.update(_windows_field(d, hass))
    energy_sel = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="sensor", device_class="energy")
    )
    if d.get(CONF_ENERGY_SENSOR):
        schema[vol.Optional(CONF_ENERGY_SENSOR, description={"suggested_value": d[CONF_ENERGY_SENSOR]})] = energy_sel
    else:
        schema[vol.Optional(CONF_ENERGY_SENSOR)] = energy_sel
    schema[vol.Optional(CONF_POWER, default=int(d.get(CONF_POWER) or 0))] = _int_number(0, 5000, "W")
    return vol.Schema(schema)


def _normalize_windows(value: Any) -> str:
    return ",".join(_parse_windows(value))


def _form(schema: vol.Schema) -> Any:
    """Schéma voluptuous passé au formulaire (typage HA : probatio)."""
    return schema


class ElectricHeaterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    # 1.2 : pièces rattachées à un central ; 1.3 : entrée « bâtiment » (voir async_migrate_entry).
    MINOR_VERSION = 3

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menu Bâtiment / Thermostat / Radiateur (seulement les choix possibles)."""
        if not building_entries_list(self.hass) and not central_entries(self.hass):
            return await self.async_step_building()
        options = ["building"]
        if free_buildings(self.hass):
            options.append("central")
        if central_entries(self.hass):
            options.append("room")
        return self.async_show_menu(step_id="user", menu_options=options)

    async def async_step_building(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Étape 1 : le bâtiment (un nom unique)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = " ".join(str(user_input[CONF_NAME]).split())
            if not name:
                errors[CONF_NAME] = "name_required"
            elif _building_name_taken(self.hass, name):
                errors[CONF_NAME] = "building_exists"
            else:
                await self.async_set_unique_id(f"electric_heater_building_{uuid.uuid4().hex}")
                return self.async_create_entry(title=name, data={"type": BUILDING, CONF_NAME: name})
        return self.async_show_form(
            step_id="building", data_schema=_form(_building_schema()), errors=errors
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Migration : bâtiment créé pour un thermostat existant (identifiants inchangés)."""
        central_id = str(import_data.get(CONF_CENTRAL_ENTRY_ID))
        await self.async_set_unique_id(f"electric_heater_building_{central_id}")
        self._abort_if_unique_id_configured()
        name = " ".join(str(import_data.get(CONF_NAME) or "Maison").split())
        return self.async_create_entry(
            title=name, data={"type": BUILDING, CONF_NAME: name, CONF_CENTRAL_ENTRY_ID: central_id}
        )

    async def async_step_central(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Étape 2 : le thermostat central d'un bâtiment qui n'en a pas encore."""
        errors: dict[str, str] = {}
        free = free_buildings(self.hass)
        if not free:
            return self.async_abort(reason="no_free_building")
        if user_input is not None:
            for _key in ("comfort_temp", "comfort_m1_temp", "comfort_m2_temp", "eco_temp",
                         "frost_temp", "min_temp", "max_temp", "hysteresis"):
                if isinstance(user_input.get(_key), (int, float)):
                    user_input[_key] = round_temp(user_input[_key])
            method = user_input[CONF_TEMP_METHOD]
            sensor = user_input.get(CONF_TEMPERATURE_SENSOR)
            existing = central_entries(self.hass)
            building_id = user_input.pop(CONF_BUILDING_ENTRY_ID, None) or free[0].entry_id
            if method == CONF_TEMP_METHOD_REFERENCE and not sensor:
                errors[CONF_TEMPERATURE_SENSOR] = "sensor_required"
            elif building_id not in [b.entry_id for b in free]:
                errors[CONF_BUILDING_ENTRY_ID] = "building_has_thermostat"
            else:
                # 1er central : identifiants historiques. Bâtiment suivant : unique_id non fixe,
                # ses entités sont préfixées par son entry_id (central_uid).
                if existing:
                    await self.async_set_unique_id(f"{LEGACY_CENTRAL_UID}_{uuid.uuid4().hex}")
                else:
                    await self.async_set_unique_id(LEGACY_CENTRAL_UID)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME, "Thermostat virtuel"),
                    data={
                        "type": CENTRAL,
                        CONF_BUILDING_ENTRY_ID: building_id,
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_TEMP_METHOD: method,
                        CONF_TEMPERATURE_SENSOR: sensor,
                        CONF_WEATHER: user_input.get(CONF_WEATHER),
                        CONF_HEATING_CALENDAR: user_input.get(CONF_HEATING_CALENDAR),
                        CONF_CALENDAR_ON_MODE: user_input.get(
                            CONF_CALENDAR_ON_MODE, PRESET_COMFORT
                        ),
                        CONF_CALENDAR_OFF_MODE: (
                            user_input.get(CONF_CALENDAR_OFF_MODE)
                            if user_input.get(CONF_CALENDAR_OFF_MODE) in CALENDAR_OFF_MODES
                            else DEFAULT_CALENDAR_OFF_MODE
                        ),
                        CONF_WINDOW_MODE: user_input.get(
                            CONF_WINDOW_MODE, NEW_DEFAULT_WINDOW_MODE
                        ),
                        CONF_REGULATE_ECO: user_input.get(
                            CONF_REGULATE_ECO, DEFAULT_REGULATE_ECO
                        ),
                        CONF_VACATION_MODE: (
                            user_input.get(CONF_VACATION_MODE)
                            if user_input.get(CONF_VACATION_MODE) in VACATION_MODES
                            else DEFAULT_VACATION_MODE
                        ),
                        CONF_VACATION_END_DATE: str(
                            user_input.get(CONF_VACATION_END_DATE) or ""
                        ).strip(),
                        CONF_PANEL_ENABLED: bool(
                            user_input.get(CONF_PANEL_ENABLED, DEFAULT_PANEL_ENABLED)
                        ),
                        CONF_PANEL_TITLE: (
                            str(user_input.get(CONF_PANEL_TITLE) or DEFAULT_PANEL_TITLE).strip()
                            or DEFAULT_PANEL_TITLE
                        ),
                        CONF_PANEL_ADMIN_ONLY: bool(
                            user_input.get(CONF_PANEL_ADMIN_ONLY, DEFAULT_PANEL_ADMIN_ONLY)
                        ),
                        CONF_PRESENCE_AWAY_MODE: user_input.get(
                            CONF_PRESENCE_AWAY_MODE, PRESET_ECO
                        ),
                        CONF_PRESENCE_SENSOR: user_input.get(CONF_PRESENCE_SENSOR),
                        CONF_PRESENCE_ENTITIES: user_input.get(CONF_PRESENCE_ENTITIES) or [],
                        CONF_AWAY_DELAY: user_input.get(CONF_AWAY_DELAY, DEFAULT_AWAY_DELAY),
                        CONF_NOTIFY_SERVICE: notify_list(user_input.get(CONF_NOTIFY_SERVICE)),
                        CONF_PERSONS: user_input.get(CONF_PERSONS) or [],
                        CONF_ABOVE_TARGET_MODE: user_input.get(CONF_ABOVE_TARGET_MODE),
                        CONF_HYSTERESIS: user_input.get(CONF_HYSTERESIS),
                        CONF_WINDOW_OFF_DELAY: user_input.get(CONF_WINDOW_OFF_DELAY),
                        CONF_RESYNC_INTERVAL: user_input.get(CONF_RESYNC_INTERVAL),
                        CONF_NOTIFICATIONS: user_input.get(CONF_NOTIFICATIONS, True),
                        CONF_MAX_SAFE_TEMP: user_input.get(CONF_MAX_SAFE_TEMP, DEFAULT_MAX_SAFE_TEMP),
                        CONF_OVERHEAT_MARGIN: user_input.get(CONF_OVERHEAT_MARGIN, DEFAULT_OVERHEAT_MARGIN),
                        CONF_UNSTABLE_COUNT: user_input.get(CONF_UNSTABLE_COUNT, DEFAULT_UNSTABLE_COUNT),
                        CONF_SAISON_ACTIVE: user_input.get(CONF_SAISON_ACTIVE, True),
                        CONF_DEBUT_SAISON: user_input.get(CONF_DEBUT_SAISON, DEFAULT_DEBUT),
                        CONF_FIN_SAISON: user_input.get(CONF_FIN_SAISON, DEFAULT_FIN),
                        CONF_CAPTEUR_EXT: user_input.get(CONF_CAPTEUR_EXT),
                        CONF_SEUIL_EXT: user_input.get(CONF_SEUIL_EXT, DEFAULT_SEUIL),
                        CONF_WINDOW_SENSORS: _normalize_windows(
                            user_input.get(CONF_WINDOW_SENSORS)
                        ),
                        "comfort_temp": user_input["comfort_temp"],
                        "comfort_m1_temp": user_input["comfort_m1_temp"],
                        "comfort_m2_temp": user_input["comfort_m2_temp"],
                        "eco_temp": user_input["eco_temp"],
                        "frost_temp": user_input["frost_temp"],
                        "min_temp": user_input["min_temp"],
                        "max_temp": user_input["max_temp"],
                        "temp_step": user_input["temp_step"],
                    },
                )

        defaults = {CONF_NAME: f"Thermostat {free[0].title}"} if central_entries(self.hass) else None
        return self.async_show_form(
            step_id="central",
            data_schema=_form(_with_fields(
                _thermostat_building_field(self.hass), _central_schema(defaults, self.hass, is_new=True)
            )),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Reconfiguration : mêmes formulaires que la création, pré-remplis."""
        entry = self._get_reconfigure_entry()
        if entry.data.get("type") == BUILDING:
            return await self.async_step_reconfigure_building()
        if entry.data.get("type") == CENTRAL:
            return await self.async_step_reconfigure_central()
        return await self.async_step_reconfigure_room()

    async def async_step_reconfigure_building(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Renommer le bâtiment (nom unique ; aucun identifiant ne change)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            name = " ".join(str(user_input[CONF_NAME]).split())
            if not name:
                errors[CONF_NAME] = "name_required"
            elif _building_name_taken(self.hass, name, entry.entry_id):
                errors[CONF_NAME] = "building_exists"
            else:
                return self.async_update_reload_and_abort(
                    entry, title=name, data_updates={CONF_NAME: name}
                )
        return self.async_show_form(
            step_id="reconfigure_building",
            data_schema=_form(_building_schema(entry.title)),
            errors=errors,
        )

    async def async_step_reconfigure_central(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            for _key in ("comfort_temp", "comfort_m1_temp", "comfort_m2_temp", "eco_temp",
                         "frost_temp", "min_temp", "max_temp", "hysteresis"):
                if isinstance(user_input.get(_key), (int, float)):
                    user_input[_key] = round_temp(user_input[_key])
            if user_input[CONF_TEMP_METHOD] == CONF_TEMP_METHOD_REFERENCE and not user_input.get(
                CONF_TEMPERATURE_SENSOR
            ):
                errors[CONF_TEMPERATURE_SENSOR] = "sensor_required"
            else:
                _move_thermostat(self.hass, entry, user_input.get(CONF_BUILDING_ENTRY_ID))
                updates = {
                    **user_input,
                    CONF_NOTIFY_SERVICE: notify_list(user_input.get(CONF_NOTIFY_SERVICE)),
                    CONF_PERSONS: user_input.get(CONF_PERSONS) or [],
                    CONF_WINDOW_SENSORS: _normalize_windows(user_input.get(CONF_WINDOW_SENSORS)),
                }
                return self.async_update_reload_and_abort(
                    entry,
                    title=user_input.get(CONF_NAME, entry.title),
                    data_updates=updates,
                )
        return self.async_show_form(
            step_id="reconfigure_central",
            data_schema=_form(_with_fields(
                _thermostat_building_field(self.hass, entry.entry_id, entry.data.get(CONF_BUILDING_ENTRY_ID)),
                _central_schema(dict(entry.data), self.hass),
            )),
            errors=errors,
        )

    async def async_step_reconfigure_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            fil_id = user_input[CONF_FIL_PILOTE_SELECT]
            unique_id = f"electric_heater_room_{fil_id}"
            if unique_id != entry.unique_id:
                # Autre relais : refusé s'il pilote déjà une autre pièce.
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
            return self.async_update_reload_and_abort(
                entry,
                unique_id=unique_id,
                title=user_input[CONF_NAME],
                data_updates={
                    **user_input,
                    **_room_links(self.hass, user_input, entry.data.get(CONF_CENTRAL_ENTRY_ID)),
                    CONF_WINDOW_SENSORS: _normalize_windows(user_input.get(CONF_WINDOW_SENSORS)),
                    CONF_POWER: int(user_input.get(CONF_POWER) or 0),
                    CONF_ENERGY_SENSOR: user_input.get(CONF_ENERGY_SENSOR) or "",
                },
            )
        return self.async_show_form(
            step_id="reconfigure_room",
            data_schema=_form(_room_schema(dict(entry.data), self.hass)),
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if not central_entries(self.hass):
            # Étape 3 : un radiateur suit toujours le thermostat de son bâtiment.
            return self.async_abort(reason="no_central")
        if user_input is not None:
            fil_id = user_input[CONF_FIL_PILOTE_SELECT]
            await self.async_set_unique_id(f"electric_heater_room_{fil_id}")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=user_input[CONF_NAME],
                data={
                    "type": ROOM,
                    **_room_links(self.hass, user_input),
                    CONF_NAME: user_input[CONF_NAME],
                    CONF_FIL_PILOTE_SELECT: fil_id,
                    CONF_TEMPERATURE_SENSOR: user_input[CONF_TEMPERATURE_SENSOR],
                    CONF_WINDOW_SENSORS: _normalize_windows(
                        user_input.get(CONF_WINDOW_SENSORS)
                    ),
                    CONF_POWER: int(user_input.get(CONF_POWER) or 0),
                    CONF_ENERGY_SENSOR: user_input.get(CONF_ENERGY_SENSOR) or "",
                },
            )

        return self.async_show_form(
            step_id="room",
            data_schema=_form(_room_schema(hass=self.hass)),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        return ElectricHeaterOptionsFlow()


class ElectricHeaterOptionsFlow(config_entries.OptionsFlow):
    """Permet de changer sonde, calendrier, meteo, modes, fenetres et consignes."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.data.get("type") == BUILDING:
            return await self.async_step_building()
        if self.config_entry.data.get("type") == CENTRAL:
            return await self.async_step_central()
        return await self.async_step_room()

    async def async_step_building(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Renommer le bâtiment."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = " ".join(str(user_input[CONF_NAME]).split())
            if not name:
                errors[CONF_NAME] = "name_required"
            elif _building_name_taken(self.hass, name, self.config_entry.entry_id):
                errors[CONF_NAME] = "building_exists"
            else:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, title=name, data={**self.config_entry.data, CONF_NAME: name}
                )
                return self.async_create_entry(title="", data={})
        return self.async_show_form(
            step_id="building", data_schema=_form(_building_schema(self.config_entry.title)), errors=errors
        )

    async def async_step_central(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            for _key in ("comfort_temp", "comfort_m1_temp", "comfort_m2_temp", "eco_temp",
                         "frost_temp", "min_temp", "max_temp", "hysteresis"):
                if isinstance(user_input.get(_key), (int, float)):
                    user_input[_key] = round_temp(user_input[_key])
            method = user_input[CONF_TEMP_METHOD]
            sensor = user_input.get(CONF_TEMPERATURE_SENSOR)
            if method == CONF_TEMP_METHOD_REFERENCE and not sensor:
                errors[CONF_TEMPERATURE_SENSOR] = "sensor_required"
            else:
                _move_thermostat(self.hass, self.config_entry, user_input.get(CONF_BUILDING_ENTRY_ID))
                new_data = {
                    **self.config_entry.data,
                    **user_input,
                    CONF_TEMPERATURE_SENSOR: sensor,
                    CONF_WEATHER: user_input.get(CONF_WEATHER),
                    CONF_HEATING_CALENDAR: user_input.get(CONF_HEATING_CALENDAR),
                    CONF_PRESENCE_SENSOR: user_input.get(CONF_PRESENCE_SENSOR),
                    CONF_PRESENCE_ENTITIES: user_input.get(CONF_PRESENCE_ENTITIES) or [],
                    CONF_VACATION_END_DATE: str(
                        user_input.get(CONF_VACATION_END_DATE) or ""
                    ).strip(),
                    CONF_NOTIFY_SERVICE: notify_list(user_input.get(CONF_NOTIFY_SERVICE)),
                    CONF_PERSONS: user_input.get(CONF_PERSONS) or [],
                    CONF_WINDOW_SENSORS: _normalize_windows(
                        user_input.get(CONF_WINDOW_SENSORS)
                    ),
                }
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data=new_data,
                    title=user_input.get(CONF_NAME, self.config_entry.title),
                )
                return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="central",
            data_schema=_form(_with_fields(
                _thermostat_building_field(
                    self.hass, self.config_entry.entry_id, self.config_entry.data.get(CONF_BUILDING_ENTRY_ID)
                ),
                _central_schema(dict(self.config_entry.data), self.hass),
            )),
            errors=errors,
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            new_data = {
                **self.config_entry.data,
                **user_input,
                **_room_links(self.hass, user_input, self.config_entry.data.get(CONF_CENTRAL_ENTRY_ID)),
                CONF_ENERGY_SENSOR: user_input.get(CONF_ENERGY_SENSOR) or "",
                CONF_WINDOW_SENSORS: _normalize_windows(
                    user_input.get(CONF_WINDOW_SENSORS)
                ),
            }
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data=new_data,
                title=user_input.get(CONF_NAME, self.config_entry.title),
            )
            return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="room",
            data_schema=_form(_room_schema(dict(self.config_entry.data), self.hass)),
        )
