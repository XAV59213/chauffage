"""Le panneau lit les statistiques longue durée : les capteurs cumulés doivent les produire."""

from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.electric_heater.const import CENTRAL, DOMAIN

PANEL_JS = Path(__file__).parents[1] / "custom_components/electric_heater/frontend/electric-heater-panel.js"


async def test_total_sensors_feed_long_term_statistics(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.salon_temp", "19.0")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Thermostat virtuel", unique_id="electric_heater_central",
        data={"type": CENTRAL, "name": "Thermostat virtuel", "temp_method": "reference",
              "temperature_sensor": "sensor.salon_temp", "comfort_temp": 20.0, "comfort_m1_temp": 19.0,
              "comfort_m2_temp": 18.0, "eco_temp": 16.0, "frost_temp": 7.0, "min_temp": 7.0,
              "max_temp": 25.0, "temp_step": 0.5},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reg = er.async_get(hass)
    expected = {
        "electric_heater_central_conso_total": ("energy", "kWh"),
        "electric_heater_central_chauffe_total": ("duration", "h"),
    }
    for uid, (dclass, unit) in expected.items():
        eid = reg.async_get_entity_id("sensor", DOMAIN, uid)
        assert eid, uid
        st = hass.states.get(eid)
        assert st is not None
        assert st.attributes["state_class"] == "total_increasing"
        assert st.attributes["device_class"] == dclass
        assert st.attributes["unit_of_measurement"] == unit


def test_panel_uses_statistics_and_logbook_websockets() -> None:
    js = PANEL_JS.read_text(encoding="utf-8")
    assert "recorder/statistics_during_period" in js
    assert "logbook/get_events" in js
    for label in ("Aujourd'hui", "7 jours", "30 jours", "12 mois", "data-chart-period", "Par année", "data-chart-year", "Journal d'activité", "Voir plus"):
        assert label in js

def test_panel_period_is_not_persisted() -> None:
    # Xavier : le panneau s'ouvre toujours sur « Aujourd'hui ».
    assert "localStorage" not in PANEL_JS.read_text(encoding="utf-8")
