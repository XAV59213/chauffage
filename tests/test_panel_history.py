"""Le panneau lit les statistiques longue durée : les capteurs cumulés doivent les produire."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from homeassistant.components.logbook.helpers import async_filter_entities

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
    for label in ("Aujourd'hui", "7 jours", "30 jours", "12 mois", "data-chart-period", "Par année", "data-chart-year", "Températures des pièces", "Humidité", "Sondes", "Consommation par radiateur", "compteur réel · ≈ estimation", "Puissance des radiateurs", "history/history_during_period", "5minute", "Journal d'activité", "Voir plus"):
        assert label in js

def test_panel_period_is_not_persisted() -> None:
    # Xavier : le panneau s'ouvre toujours sur « Aujourd'hui ».
    assert "localStorage" not in PANEL_JS.read_text(encoding="utf-8")


_NODE_LOG_IDS = r"""
const fs = require("fs"); const vm = require("vm");
const defined = {};
class El { constructor(){this.dataset={};} append(){} addEventListener(){} }
class H extends El { attachShadow(){ this.shadowRoot = new El(); return this.shadowRoot; } }
const ctx = { HTMLElement: H, customElements: { get: (n) => defined[n], define: (n, c) => { defined[n] = c; } },
  document: { createElement: () => new El() }, CustomEvent: class {}, console };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const P = defined["electric-heater-panel"]; const D = "electric_heater";
const hass = {
  states: {
    "climate.central": { state: "auto", attributes: { virtual: true, batiment: "Maison", central_entry_id: "01KC29503BKR2ASTARM4R9XRQH" } },
    "climate.papa": { state: "auto", attributes: { friendly_name: "Radiateur papa", central_entry_id: "01KC29503BKR2ASTARM4R9XRQH" } },
    "sensor.papa_decision": { state: "x", attributes: {} },
  },
  entities: {
    "climate.central": { platform: D, device_id: "D1", translation_key: "central" },
    "climate.papa": { platform: D, device_id: "R1", translation_key: "room" },
    "sensor.papa_decision": { platform: D, device_id: "R1", translation_key: "derniere_decision" },
  },
  devices: { D1: { name: "Maison" }, R1: { name: "papa", via_device_id: "D1" } },
};
console.log(JSON.stringify(Array.from(P.logIdsFor(P.discoverPanelData(hass)))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
async def test_panel_logbook_entity_ids_are_accepted_by_logbook(hass: HomeAssistant) -> None:
    """Régression v3.3.3 : un id d'entrée de bâtiment dans entity_ids -> ValueError (unknown_error)."""
    out = subprocess.run(
        ["node", "-e", _NODE_LOG_IDS, str(PANEL_JS)], capture_output=True, text=True, check=True
    ).stdout
    ids = json.loads(out)
    assert "01KC29503BKR2ASTARM4R9XRQH" not in ids
    assert set(ids) >= {"climate.central", "climate.papa", "sensor.papa_decision"}
    async_filter_entities(hass, ids)  # ne doit pas lever
    with pytest.raises(ValueError):
        async_filter_entities(hass, ["01KC29503BKR2ASTARM4R9XRQH"])
