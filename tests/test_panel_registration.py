"""Régression : le panneau doit rester enregistré après le vrai setup du central."""

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.electric_heater import frontend as heater_frontend
from custom_components.electric_heater.const import CENTRAL, DOMAIN, PANEL_URL_PATH


async def test_real_setup_registers_panel(hass: HomeAssistant) -> None:
    # Seul le serveur HTTP est simulé ; async_sync_panel et panel_custom sont les vrais.
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.states.async_set("sensor.salon_temp", "19.0")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Thermostat virtuel", unique_id="electric_heater_central",
        data={"type": CENTRAL, "name": "Thermostat virtuel", "temp_method": "reference",
              "temperature_sensor": "sensor.salon_temp", "comfort_temp": 20.0, "comfort_m1_temp": 19.0,
              "comfort_m2_temp": 18.0, "eco_temp": 16.0, "frost_temp": 7.0, "min_temp": 7.0,
              "max_temp": 25.0, "temp_step": 0.5},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.electric_heater.async_sync_panel", heater_frontend.async_sync_panel):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert PANEL_URL_PATH in hass.data.get("frontend_panels", {})
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert PANEL_URL_PATH not in hass.data.get("frontend_panels", {})
