"""Tests du panneau latéral Chauffage : enregistrement, retrait, options, JS."""

import hashlib
import shutil
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.electric_heater import frontend
from custom_components.electric_heater.const import (
    BUILDING,
    CENTRAL,
    CONF_PANEL_ADMIN_ONLY,
    CONF_PANEL_ENABLED,
    CONF_PANEL_TITLE,
    DEFAULT_PANEL_ADMIN_ONLY,
    DEFAULT_PANEL_ENABLED,
    DEFAULT_PANEL_TITLE,
    DOMAIN,
    PANEL_COMPONENT_NAME,
    PANEL_ICON,
    PANEL_URL_PATH,
    VERSION,
)

ROOT = Path(__file__).resolve().parents[1]
PANEL_JS = ROOT / "custom_components/electric_heater/frontend/electric-heater-panel.js"
NODE = shutil.which("node")


async def test_panel_version_has_content_hash(hass: HomeAssistant) -> None:
    digest = hashlib.sha256(PANEL_JS.read_bytes()).hexdigest()[:8]
    assert await frontend.panel_version(hass) == f"{VERSION}-{digest}"


async def test_panel_register_update_and_unregister(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    with (
        patch.object(frontend.panel_custom, "async_register_panel", AsyncMock()) as reg,
        patch.object(frontend.frontend, "async_remove_panel") as rem,
    ):
        # Enregistrement initial
        assert await frontend.async_register_panel(hass, enabled=True, title="Chauffage", require_admin=False) is True
        reg.assert_awaited_once()
        kwargs = reg.call_args.kwargs
        assert kwargs["webcomponent_name"] == PANEL_COMPONENT_NAME
        assert kwargs["frontend_url_path"] == PANEL_URL_PATH
        assert kwargs["sidebar_title"] == "Chauffage"
        assert kwargs["sidebar_icon"] == PANEL_ICON
        assert kwargs["require_admin"] is False
        assert kwargs["embed_iframe"] is False
        assert "/electric_heater/electric-heater-panel.js?v=" in kwargs["module_url"]

        # Même config : pas de ré-enregistrement inutile
        assert await frontend.async_register_panel(hass, enabled=True, title="Chauffage", require_admin=False) is True
        assert reg.await_count == 1

        # Changement de titre / admin : retire puis ré-enregistre
        assert await frontend.async_register_panel(hass, enabled=True, title="Mon Chauffage", require_admin=True) is True
        rem.assert_called_once_with(hass, PANEL_URL_PATH)
        assert reg.await_count == 2
        assert reg.call_args.kwargs["sidebar_title"] == "Mon Chauffage"
        assert reg.call_args.kwargs["require_admin"] is True

        # Désactivation : retire le panneau
        assert await frontend.async_register_panel(hass, enabled=False) is False
        assert rem.call_count == 2
        assert hass.data[DOMAIN]["_panel_registered"] is False


async def test_panel_register_handles_value_error(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    with patch.object(
        frontend.panel_custom, "async_register_panel", AsyncMock(side_effect=ValueError("already registered"))
    ):
        assert await frontend.async_register_panel(hass, enabled=True) is False
        assert not hass.data[DOMAIN].get("_panel_registered")


async def test_panel_sync_reads_central_options_and_unregisters_when_unloaded(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.states.async_set("sensor.salon_temp", "19.0")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Thermostat virtuel",
        unique_id="electric_heater_central",
        data={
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
            CONF_PANEL_ENABLED: True,
            CONF_PANEL_TITLE: "Chauffage Maison",
            CONF_PANEL_ADMIN_ONLY: True,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    with (
        patch.object(frontend.panel_custom, "async_register_panel", AsyncMock()) as reg,
        patch.object(frontend.frontend, "async_remove_panel") as rem,
    ):
        await frontend.async_sync_panel(hass)
        reg.assert_awaited_once()
        assert reg.call_args.kwargs["sidebar_title"] == "Chauffage Maison"
        assert reg.call_args.kwargs["require_admin"] is True

        # Quand le dernier central est déchargé -> panneau retiré
        await frontend.async_sync_panel(hass, excluding_entry_id=entry.entry_id)
        rem.assert_called_once_with(hass, PANEL_URL_PATH)


async def test_config_flow_includes_panel_options_defaults(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.salon_temp", "19.0")
    bld = MockConfigEntry(domain=DOMAIN, title="Maison", data={"type": BUILDING, "name": "Maison"})
    bld.add_to_hass(hass)
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"next_step_id": "central"})
    defaults = {
        k.schema: k.default() if callable(k.default) else k.default
        for k in flow["data_schema"].schema
        if hasattr(k, "schema")
    }
    assert defaults[CONF_PANEL_ENABLED] is DEFAULT_PANEL_ENABLED
    assert defaults[CONF_PANEL_TITLE] == DEFAULT_PANEL_TITLE
    assert defaults[CONF_PANEL_ADMIN_ONLY] is DEFAULT_PANEL_ADMIN_ONLY


@pytest.mark.skipif(NODE is None, reason="node absent")
def test_panel_js_syntax() -> None:
    subprocess.run([NODE, "--check", str(PANEL_JS)], check=True)


@pytest.mark.skipif(NODE is None, reason="node absent")
def test_panel_js_behaviour() -> None:
    result = subprocess.run(
        [NODE, str(ROOT / "tests/js/panel_test.js")], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
