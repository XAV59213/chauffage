"""Tests v3.2.2 : Eco régulé, Mode Vacances, fenêtre par défaut, absence, repli Confort-1/-2, motif."""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.electric_heater.const import (
    BUILDING,
    CENTRAL,
    CONF_AWAY_DELAY,
    CONF_BUILDING_ENTRY_ID,
    CONF_CENTRAL_ENTRY_ID,
    CONF_PRESENCE_ENTITIES,
    CONF_REGULATE_ECO,
    CONF_VACATION_END_DATE,
    CONF_VACATION_MODE,
    CONF_WINDOW_MODE,
    DOMAIN,
    NEW_DEFAULT_WINDOW_MODE,
    PRESET_COMFORT,
    PRESET_COMFORT_M1,
    PRESET_COMFORT_M2,
    PRESET_ECO,
    PRESET_FROST_PROTECTION,
    PRESET_OFF,
    ROOM,
    VACATION_MODE_FROST,
    VACATION_MODE_OFF_GUARD,
)
from custom_components.electric_heater.fil_pilote import (
    apply_fil_pilote,
    expected_option,
    resolve_with_fallback,
)
from custom_components.electric_heater.hysteresis import (
    regulate_preset,
    vacation_guard_order,
)
from custom_components.electric_heater.occupancy import (
    occupancy_count,
    occupancy_count_sources,
)
from custom_components.electric_heater.switch import (
    is_vacation_active,
    parse_vacation_end,
    set_vacation_active,
    vacation_expired,
)

OPTIONS_6 = ["comfort", "comfort_-1", "comfort_-2", "eco", "frost_protection", "off"]
OPTIONS_4 = ["comfort", "eco", "frost_protection", "off"]

BASE_CENTRAL = {
    "type": CENTRAL,
    "name": "Thermostat virtuel",
    "temp_method": "reference",
    "temperature_sensor": "sensor.salon_temp",
    "comfort_temp": 20.0,
    "comfort_m1_temp": 19.0,
    "comfort_m2_temp": 18.0,
    "eco_temp": 16.0,
    "frost_temp": 7.0,
    "min_temp": 7.0,
    "max_temp": 25.0,
    "temp_step": 0.5,
    "saison_chauffe_active": False,
}


async def _setup_house(
    hass: HomeAssistant,
    *,
    room_temp: str = "18.0",
    central_extra: dict | None = None,
    select_options: list[str] = OPTIONS_6,
    select_state: str = "off",
) -> tuple[MockConfigEntry, MockConfigEntry, list]:
    hass.states.async_set("sensor.salon_temp", room_temp)
    hass.states.async_set("sensor.chambre_temp", room_temp)
    hass.states.async_set("select.chambre_fp", select_state, {"options": select_options})
    calls: list = []

    async def _mock_select(call) -> None:
        calls.append(call)
        eid = call.data["entity_id"]
        if isinstance(eid, list):
            eid = eid[0]
        cur = hass.states.get(eid)
        attrs = dict(cur.attributes) if cur else {"options": select_options}
        hass.states.async_set(eid, call.data["option"], attrs)

    hass.services.async_register("select", "select_option", _mock_select)
    central = MockConfigEntry(
        domain=DOMAIN,
        title="Thermostat virtuel",
        unique_id="electric_heater_central",
        entry_id="CENTRAL_EV",
        data={**BASE_CENTRAL, **(central_extra or {})},
    )
    central.add_to_hass(hass)
    room = MockConfigEntry(
        domain=DOMAIN,
        title="Chambre",
        unique_id="electric_heater_room_select.chambre_fp",
        entry_id="ROOM_EV",
        data={
            "type": ROOM,
            "name": "Chambre",
            CONF_CENTRAL_ENTRY_ID: central.entry_id,
            "fil_pilote_select": "select.chambre_fp",
            "temperature_sensor": "sensor.chambre_temp",
            "window_sensors": "",
        },
    )
    room.add_to_hass(hass)
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        assert await hass.config_entries.async_setup(central.entry_id)
        await hass.async_block_till_done()
    return central, room, calls


def _last_opt(calls: list, entity_id: str = "select.chambre_fp") -> str | None:
    opts = [c.data["option"] for c in calls if c.data["entity_id"] in (entity_id, [entity_id])]
    return opts[-1] if opts else None


# ── 1. Régulation Éco ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("current", "last", "expected"),
    [
        (15.0, None, PRESET_ECO),       # sous 16 - 0.5 : Eco (jamais Confort)
        (15.5, None, PRESET_ECO),       # seuil bas exact : Eco
        (16.0, None, PRESET_OFF),       # consigne atteinte : Arrêt
        (18.0, None, PRESET_OFF),       # au-dessus : Arrêt
        (15.8, PRESET_OFF, PRESET_OFF), # bande hystérésis : garde Arrêt
        (15.8, PRESET_ECO, PRESET_ECO), # bande hystérésis : garde Eco
        (None, None, PRESET_OFF),       # pas de température : Arrêt sécurité
    ],
)
def test_regulate_eco_default(current, last, expected) -> None:
    assert regulate_preset(PRESET_ECO, current, 16.0, last) == expected


def test_regulate_eco_above_frost() -> None:
    assert regulate_preset(PRESET_ECO, 17.0, 16.0, above=PRESET_FROST_PROTECTION) == PRESET_FROST_PROTECTION


def test_regulate_eco_disabled_sends_eco_continuously() -> None:
    assert regulate_preset(PRESET_ECO, 22.0, 16.0, regulate_eco=False) == PRESET_ECO
    assert regulate_preset(PRESET_ECO, 14.0, 16.0, regulate_eco=False) == PRESET_ECO


async def test_room_eco_regulated_by_default(hass: HomeAssistant) -> None:
    hass.states.async_set("calendar.chauffage", "off")
    _, _, calls = await _setup_house(
        hass, room_temp="18.0", central_extra={"heating_calendar": "calendar.chauffage"}
    )
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        # 18 °C > 16 °C (eco_temp) → Arrêt
        st = hass.states.get("climate.chambre_chauffage_chambre")
        assert st is not None
        assert st.attributes["fil_pilote_ordre"] == PRESET_OFF
        assert st.attributes["motif_ordre"] == "calendrier_inactif"

        # 15 °C < 15.5 °C → Eco (jamais Confort)
        hass.states.async_set("sensor.chambre_temp", "15.0")
        await hass.async_block_till_done()
        assert _last_opt(calls) == "eco"
        st = hass.states.get("climate.chambre_chauffage_chambre")
        assert st is not None and st.attributes["fil_pilote_ordre"] == PRESET_ECO


async def test_room_eco_unregulated_when_option_off(hass: HomeAssistant) -> None:
    hass.states.async_set("calendar.chauffage", "off")
    _, _, calls = await _setup_house(
        hass,
        room_temp="19.0",
        central_extra={"heating_calendar": "calendar.chauffage", CONF_REGULATE_ECO: False},
    )
    assert _last_opt(calls) == "eco"


# ── 2. Mode Vacances ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("current", "has_sensor", "last", "expected"),
    [
        (18.0, True, None, PRESET_OFF),
        (6.9, True, None, PRESET_FROST_PROTECTION),
        (7.5, True, PRESET_FROST_PROTECTION, PRESET_FROST_PROTECTION),
        (7.5, True, PRESET_OFF, PRESET_OFF),
        (8.0, True, PRESET_FROST_PROTECTION, PRESET_OFF),
        (None, True, None, PRESET_FROST_PROTECTION),  # sonde KO -> Hors-gel
        (None, False, None, PRESET_OFF),              # sans sonde -> Arrêt
    ],
)
def test_vacation_guard_order(current, has_sensor, last, expected) -> None:
    assert vacation_guard_order(current, has_sensor=has_sensor, last=last) == expected


def test_parse_and_expire_vacation_end() -> None:
    assert parse_vacation_end("") is None
    assert parse_vacation_end("not-a-date") is None
    end = parse_vacation_end("2026-12-25")
    assert end is not None and end.year == 2026 and end.month == 12 and end.day == 25
    tz = dt_util.DEFAULT_TIME_ZONE
    assert not vacation_expired("2026-12-25", now=datetime(2026, 12, 25, 12, 0, tzinfo=tz))
    assert vacation_expired("2026-12-25", now=datetime(2026, 12, 26, 0, 1, tzinfo=tz))
    assert vacation_expired("2026-12-25T10:00:00", now=datetime(2026, 12, 25, 11, 0, tzinfo=tz))


async def test_vacation_switch_off_guard_and_frost_hysteresis(hass: HomeAssistant) -> None:
    hass.states.async_set("calendar.chauffage", "on")
    _, _, calls = await _setup_house(
        hass,
        room_temp="18.0",
        central_extra={"heating_calendar": "calendar.chauffage", CONF_VACATION_MODE: VACATION_MODE_OFF_GUARD},
    )
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        # Avant vacances : calendrier actif → Confort (18 °C < 20 °C)
        assert _last_opt(calls) == "comfort"

        # Activer le switch Vacances → Arrêt (18 °C >= 7 °C)
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.thermostat_virtuel_vacation_mode"}, blocking=True
        )
        await hass.async_block_till_done()
        assert _last_opt(calls) == "off"
        cst = hass.states.get("climate.electric_heater_central")
        assert cst is not None and cst.attributes["vacances"] is True
        assert cst.attributes["motif_ordre"] == "vacances"
        rst = hass.states.get("climate.chambre_chauffage_chambre")
        assert rst is not None and rst.attributes["motif_ordre"] == "vacances"

        # Pièce descend sous 7 °C → garde-fou Hors-gel
        hass.states.async_set("sensor.chambre_temp", "6.5")
        await hass.async_block_till_done()
        assert _last_opt(calls) == "frost_protection"
        rst = hass.states.get("climate.chambre_chauffage_chambre")
        assert rst is not None and rst.attributes["motif_ordre"] == "vacances_hors_gel"

        # Remonte à 7.5 °C (dans l'hystérésis 1 °C) → reste en Hors-gel
        hass.states.async_set("sensor.chambre_temp", "7.5")
        await hass.async_block_till_done()
        assert _last_opt(calls) == "frost_protection"

        # Remonte à 8.2 °C → revient en Arrêt
        hass.states.async_set("sensor.chambre_temp", "8.2")
        await hass.async_block_till_done()
        assert _last_opt(calls) == "off"

        # Sonde KO en mode Vacances → Hors-gel par sécurité
        hass.states.async_set("sensor.chambre_temp", "unavailable")
        await hass.async_block_till_done()
        assert _last_opt(calls) == "frost_protection"

        # Désactiver Vacances + sonde OK → calendrier actif reprend Confort
        hass.states.async_set("sensor.chambre_temp", "18.0")
        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": "switch.thermostat_virtuel_vacation_mode"}, blocking=True
        )
        await hass.async_block_till_done()
        assert _last_opt(calls) == "comfort"


async def test_vacation_mode_frost_sends_frost_directly(hass: HomeAssistant) -> None:
    _, _, calls = await _setup_house(
        hass, room_temp="19.0", central_extra={CONF_VACATION_MODE: VACATION_MODE_FROST}
    )
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.thermostat_virtuel_vacation_mode"}, blocking=True
        )
        await hass.async_block_till_done()
        assert _last_opt(calls) == "frost_protection"


async def test_vacation_auto_expires_on_end_date(hass: HomeAssistant) -> None:
    central, _, _ = await _setup_house(
        hass,
        room_temp="18.0",
        central_extra={CONF_VACATION_END_DATE: "2020-01-01"},
    )
    set_vacation_active(hass, central.entry_id, True)
    await hass.async_block_till_done()
    assert is_vacation_active(hass, central.entry_id) is True
    # Tick de 15 min -> expiration détectée -> vacances désactivées
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=16))
    await hass.async_block_till_done()
    assert is_vacation_active(hass, central.entry_id) is False


async def test_vacation_never_sends_order_to_central(hass: HomeAssistant) -> None:
    await _setup_house(hass, room_temp="18.0")
    assert await apply_fil_pilote(hass, "climate.electric_heater_central", PRESET_OFF) is False


# ── 3. Fenêtre ouverte : Arrêt par défaut pour les nouvelles installations ───


async def test_new_installation_window_mode_defaults_to_off(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.salon_temp", "19.0")
    bld = MockConfigEntry(domain=DOMAIN, title="Maison", data={"type": BUILDING, "name": "Maison"})
    bld.add_to_hass(hass)
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"next_step_id": "central"})
    # Vérifier que la valeur par défaut du schéma pour une nouvelle installation est PRESET_OFF
    schema_keys = {
        k.schema: k.default() if callable(k.default) else k.default
        for k in flow["data_schema"].schema
        if hasattr(k, "schema")
    }
    assert schema_keys[CONF_WINDOW_MODE] == NEW_DEFAULT_WINDOW_MODE == PRESET_OFF


async def test_existing_installation_keeps_frost_window_mode(hass: HomeAssistant) -> None:
    # Une entrée existante sans CONF_WINDOW_MODE conserve Hors-gel (pas de migration silencieuse)
    await _setup_house(hass, room_temp="18.0")
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["window_mode"] == PRESET_FROST_PROTECTION


# ── 4. Absence : person / group + délai réglable ─────────────────────────────


def test_occupancy_person_and_group(hass: HomeAssistant) -> None:
    hass.states.async_set("person.xavier", "home")
    hass.states.async_set("person.marie", "not_home")
    hass.states.async_set("group.famille", "home", {"entity_id": ["person.xavier", "person.marie"]})
    assert occupancy_count(hass, "person.xavier") == 1
    assert occupancy_count(hass, "person.marie") == 0
    assert occupancy_count(hass, "group.famille") == 1
    assert occupancy_count_sources(hass, ["person.xavier", "person.marie"]) == 1
    hass.states.async_set("person.xavier", "not_home")
    hass.states.async_set("group.famille", "not_home", {"entity_id": ["person.xavier", "person.marie"]})
    assert occupancy_count(hass, "group.famille") == 0
    assert occupancy_count_sources(hass, ["person.xavier", "person.marie"]) == 0


async def test_away_with_person_entities_and_delay(hass: HomeAssistant) -> None:
    hass.states.async_set("calendar.chauffage", "on")
    hass.states.async_set("person.xavier", "home")
    hass.states.async_set("person.marie", "not_home")
    await _setup_house(
        hass,
        room_temp="18.0",
        central_extra={
            "heating_calendar": "calendar.chauffage",
            CONF_PRESENCE_ENTITIES: ["person.xavier", "person.marie"],
            CONF_AWAY_DELAY: 10,
        },
    )
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["base_preset"] == PRESET_COMFORT

    # Xavier part → délai de 10 min en cours : toujours Confort après 5 min
    hass.states.async_set("person.xavier", "not_home")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5))
    await hass.async_block_till_done()
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["base_preset"] == PRESET_COMFORT

    # Retour avant la fin du délai → annule le minuteur
    hass.states.async_set("person.xavier", "home")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["base_preset"] == PRESET_COMFORT

    # Nouveau départ et attente > 10 min → passe en Eco (motif absence)
    hass.states.async_set("person.xavier", "not_home")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done()
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["base_preset"] == PRESET_ECO
    assert cst.attributes["motif_ordre"] == "absence"

    # Retour → reprend Confort
    hass.states.async_set("person.xavier", "home")
    await hass.async_block_till_done()
    cst = hass.states.get("climate.electric_heater_central")
    assert cst is not None and cst.attributes["base_preset"] == PRESET_COMFORT


# ── 5. Repli Confort-1 / Confort-2 non supportés + diagnostic ────────────────


def test_resolve_with_fallback_on_4_order_select(hass: HomeAssistant) -> None:
    hass.states.async_set("select.relais4", "eco", {"options": OPTIONS_4})
    assert resolve_with_fallback(hass, "select.relais4", PRESET_COMFORT_M1) == (
        PRESET_COMFORT, "comfort", PRESET_COMFORT_M1
    )
    assert resolve_with_fallback(hass, "select.relais4", PRESET_COMFORT_M2) == (
        PRESET_COMFORT, "comfort", PRESET_COMFORT_M2
    )
    assert resolve_with_fallback(hass, "select.relais4", PRESET_COMFORT) == (
        PRESET_COMFORT, "comfort", None
    )
    assert expected_option(hass, "select.relais4", PRESET_COMFORT_M1) == "comfort"


async def test_room_fallback_and_repair_issue_for_unsupported_comfort_m1(hass: HomeAssistant) -> None:
    _, room, calls = await _setup_house(
        hass, room_temp="17.0", select_options=OPTIONS_4, select_state="eco"
    )
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        await hass.services.async_call(
            "climate",
            "set_preset_mode",
            {"entity_id": "climate.electric_heater_central", "preset_mode": PRESET_COMFORT_M1},
            blocking=True,
        )
        await hass.async_block_till_done()
        # Repli vers "comfort" sur le select 4 ordres
        assert _last_opt(calls) == "comfort"
        rst = hass.states.get("climate.chambre_chauffage_chambre")
        assert rst is not None
        assert rst.attributes["ordre_non_supporte"] == PRESET_COMFORT_M1
        assert rst.attributes["repli_ordre"] == PRESET_COMFORT
        reg = ir.async_get(hass)
        issue_id = f"ordre_non_supporte_{room.entry_id}"
        assert reg.async_get_issue(DOMAIN, issue_id) is not None

        # Retour sur un ordre supporté (Confort) → efface l'attribut et la réparation
        await hass.services.async_call(
            "climate",
            "set_preset_mode",
            {"entity_id": "climate.electric_heater_central", "preset_mode": PRESET_COMFORT},
            blocking=True,
        )
        await hass.async_block_till_done()
        rst = hass.states.get("climate.chambre_chauffage_chambre")
        assert rst is not None and rst.attributes["ordre_non_supporte"] is None
        assert reg.async_get_issue(DOMAIN, issue_id) is None


async def test_vacation_overrides_window_open_and_preserves_motif(hass: HomeAssistant) -> None:
    hass.states.async_set("binary_sensor.fenetre_chambre", "on")
    hass.states.async_set("calendar.chauffage", "on")
    _, room, calls = await _setup_house(
        hass, room_temp="18.0", central_extra={"heating_calendar": "calendar.chauffage"}
    )
    # Mettre une fenêtre sur la pièce
    hass.config_entries.async_update_entry(
        room, data={**room.data, "window_sensors": "binary_sensor.fenetre_chambre"}
    )
    with patch(
        "custom_components.electric_heater.climate.RoomThermostat._in_startup_grace",
        return_value=False,
    ):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.thermostat_virtuel_vacation_mode"}, blocking=True
        )
        await hass.async_block_till_done()
        # Vacances prioritaire sur fenêtre et calendrier -> Arrêt (pas Hors-gel fenêtre)
        assert _last_opt(calls) == "off"
        rst = hass.states.get("climate.chambre_chauffage_chambre")
        assert rst is not None and rst.attributes["motif_ordre"] == "vacances"


async def test_vacation_per_building_isolation(hass: HomeAssistant) -> None:
    set_vacation_active(hass, "BAT_A", True)
    assert is_vacation_active(hass, "BAT_A") is True
    assert is_vacation_active(hass, "BAT_B") is False
    set_vacation_active(hass, "BAT_A", False)
    assert is_vacation_active(hass, "BAT_A") is False


async def test_motif_ordre_calendar_active_and_manual(hass: HomeAssistant) -> None:
    hass.states.async_set("calendar.chauffage", "on")
    await _setup_house(
        hass, room_temp="18.0", central_extra={"heating_calendar": "calendar.chauffage"}
    )
    cst = hass.states.get("climate.electric_heater_central")
    rst = hass.states.get("climate.chambre_chauffage_chambre")
    assert cst is not None and cst.attributes["motif_ordre"] == "calendrier_actif"
    assert rst is not None and rst.attributes["motif_ordre"] == "calendrier_actif"

    # Réglage manuel sur la pièce -> motif_ordre == "manuel"
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": "climate.chambre_chauffage_chambre", "temperature": 21.0},
        blocking=True,
    )
    await hass.async_block_till_done()
    rst = hass.states.get("climate.chambre_chauffage_chambre")
    assert rst is not None and rst.attributes["motif_ordre"] == "manuel"
