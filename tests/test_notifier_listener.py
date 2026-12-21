"""Régression : écouteur homeassistant_started du notifier retiré proprement."""

import logging

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.electric_heater.const import CENTRAL, DOMAIN


async def test_unload_after_started_no_unknown_listener(hass: HomeAssistant, caplog) -> None:
    hass.set_state(CoreState.not_running)
    hass.states.async_set("sensor.salon_temp", "19.0")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Thermostat virtuel", unique_id="electric_heater_central",
        data={"type": CENTRAL, "name": "Thermostat virtuel", "temp_method": "reference",
              "temperature_sensor": "sensor.salon_temp", "comfort_temp": 20.0, "comfort_m1_temp": 19.0,
              "comfort_m2_temp": 18.0, "eco_temp": 16.0, "frost_temp": 7.0, "min_temp": 7.0,
              "max_temp": 25.0, "temp_step": 0.5, "notifications": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    caplog.set_level(logging.ERROR)
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert "Unable to remove unknown job listener" not in caplog.text
