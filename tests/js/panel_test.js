/* Tests du panneau latéral (node, sans dépendance). */
"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

class El {
  constructor() { this.children = []; this.dataset = {}; this._listeners = {}; this._html = ""; }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html; }
  set textContent(v) { this._text = v; }
  get textContent() { return this._text || ""; }
  append(...items) { this.children.push(...items); }
  addEventListener(name, fn) { this._listeners[name] = fn; }
  dispatchEvent() {}
}
class FakeHTMLElement extends El {
  attachShadow() { this.shadowRoot = new El(); return this.shadowRoot; }
}

const src = fs.readFileSync(
  path.join(__dirname, "../../custom_components/electric_heater/frontend/electric-heater-panel.js"),
  "utf8"
);
const defined = {};
const ctx = {
  HTMLElement: FakeHTMLElement,
  customElements: { get: (n) => defined[n], define: (n, c) => { defined[n] = c; } },
  document: { createElement: () => new El() },
  CustomEvent: class { constructor(type, opts) { this.type = type; this.opts = opts; } },
  console,
};
vm.createContext(ctx);
vm.runInContext(src, ctx);
const Panel = defined["electric-heater-panel"];
assert.ok(Panel, "electric-heater-panel doit être défini");

function makeHass() {
  const P = "electric_heater";
  return {
    calls: [],
    callService(domain, service, data) { this.calls.push({ domain, service, data }); },
    states: {
      "climate.electric_heater_central": {
        state: "auto",
        attributes: {
          virtual: true, batiment: "Maison", central_entry_id: "B1",
          current_temperature: 19.4, temperature: 20.0, hvac_action: "heating",
          base_preset: "comfort", motif_ordre: "calendrier_actif", calendar_active: true,
          vacances: false, occupants: 2,
        },
      },
      "switch.vac_b1": { state: "off", attributes: {} },
      "sensor.fen_b1": { state: "1", attributes: { fenetres: ["Fenêtre Chambre"] } },
      "sensor.conso_b1": { state: "5.4", attributes: { par_radiateur: { Salon: 3.4, Chambre: 2.0 } } },
      "sensor.chauffe_b1": { state: "3.0", attributes: { par_radiateur: { Salon: 2.0, Chambre: 1.0 } } },
      "climate.salon": {
        state: "auto",
        attributes: {
          friendly_name: "Radiateur Salon", central_entry_id: "B1",
          current_temperature: 19.2, temperature: 20.0, hvac_action: "heating",
          preset_mode: "comfort", fil_pilote_ordre: "comfort", ordre_envoye: "Confort",
          motif_ordre: "calendrier_actif",
        },
      },
      "climate.chambre": {
        state: "auto",
        attributes: {
          friendly_name: "Radiateur Chambre", central_entry_id: "B1",
          current_temperature: 17.5, temperature: 19.0, hvac_action: "off",
          preset_mode: "comfort_-1", fil_pilote_ordre: "off", ordre_envoye: "Arret",
          motif_ordre: "fenetre", window_open: true, ordre_non_supporte: "comfort_-1", repli_ordre: "comfort",
        },
      },
      "climate.dep_central": {
        state: "auto",
        attributes: {
          virtual: true, batiment: "Dépendance", central_entry_id: "B2",
          current_temperature: 11.0, temperature: 7.0, hvac_action: "idle",
          base_preset: "off", motif_ordre: "vacances", vacances: true, vacances_fin: "2026-12-31",
          occupants: 0,
        },
      },
      "switch.vac_b2": { state: "on", attributes: { vacation_end_date: "2026-12-31" } },
      "climate.studio": {
        state: "auto",
        attributes: {
          friendly_name: "Radiateur Studio", central_entry_id: "B2",
          current_temperature: 6.7, temperature: 7.0, hvac_action: "idle",
          preset_mode: "frost_protection", fil_pilote_ordre: "frost_protection",
          ordre_envoye: "Hors-gel", motif_ordre: "vacances_hors_gel",
        },
      },
      "sensor.g_conso": { state: "6.0", attributes: { par_batiment: { Maison: 5.4, Dépendance: 0.6 } } },
      "sensor.g_chauffe": { state: "3.5", attributes: { par_batiment: { Maison: 3.0, Dépendance: 0.5 } } },
    },
    entities: {
      "climate.electric_heater_central": { platform: P, device_id: "D1", translation_key: "central" },
      "switch.vac_b1": { platform: P, device_id: "D1", translation_key: "mode_vacances" },
      "sensor.fen_b1": { platform: P, device_id: "D1", translation_key: "fenetres_ouvertes" },
      "sensor.conso_b1": { platform: P, device_id: "D1", translation_key: "maison_conso_jour" },
      "sensor.chauffe_b1": { platform: P, device_id: "D1", translation_key: "maison_temps_chauffe_jour" },
      "climate.salon": { platform: P, device_id: "DR1", translation_key: "room" },
      "climate.chambre": { platform: P, device_id: "DR2", translation_key: "room" },
      "climate.dep_central": { platform: P, device_id: "D2", translation_key: "central" },
      "switch.vac_b2": { platform: P, device_id: "D2", translation_key: "mode_vacances" },
      "climate.studio": { platform: P, device_id: "DR3", translation_key: "room" },
      "sensor.g_conso": { platform: P, device_id: "D1", translation_key: "global_conso_jour" },
      "sensor.g_chauffe": { platform: P, device_id: "D1", translation_key: "global_temps_chauffe_jour" },
    },
    devices: {
      D1: { name: "Maison" },
      D2: { name: "Dépendance" },
      DR1: { name: "Salon", via_device_id: "D1" },
      DR2: { name: "Chambre", via_device_id: "D1" },
      DR3: { name: "Studio", via_device_id: "D2" },
    },
  };
}

const tests = {
  helpers() {
    assert.strictEqual(Panel.fmtDuration(1.5), "1 h 30");
    assert.strictEqual(Panel.fmtDuration(0.25), "15 min");
    assert.strictEqual(Panel.motifLabel("vacances_hors_gel"), "Vacances (garde-fou 7 °C)");
  },
  discover_multi_buildings_and_alerts() {
    const data = Panel.discoverPanelData(makeHass());
    assert.strictEqual(data.buildings.length, 2);
    assert.strictEqual(data.global.totalRooms, 3);
    assert.strictEqual(data.global.totalHeating, 1);
    assert.strictEqual(data.global.kwhDay, 6.0);
    assert.ok(data.global.alerts.some((a) => a.kind === "window"));
    assert.ok(data.global.alerts.some((a) => a.kind === "unsupported"));
  },
  render_maison_and_dependance() {
    const data = Panel.discoverPanelData(makeHass());
    const htmlMaison = Panel.renderPanelHtml(data, "B1", { narrow: false, title: "Chauffage" });
    assert.ok(htmlMaison.includes("6.00 kWh"));
    assert.ok(htmlMaison.includes("Fenêtre ouverte"));
    assert.ok(htmlMaison.includes("Ordre fil pilote non supporté"));
    assert.ok(htmlMaison.includes("Consommation du jour par bâtiment"));

    const htmlDep = Panel.renderPanelHtml(data, "B2", { narrow: true, title: "Mon Chauffage" });
    assert.ok(htmlDep.includes("Mon Chauffage"));
    assert.ok(htmlDep.includes("🏖️ Vacances"));
    assert.ok(htmlDep.includes("2026-12-31"));
    assert.ok(htmlDep.includes("Vacances (garde-fou 7 °C)"));
    assert.ok(htmlDep.includes('data-action="menu"'));
  },
  render_empty_state() {
    const data = Panel.discoverPanelData({ states: {}, entities: {}, devices: {} });
    const html = Panel.renderPanelHtml(data, null);
    assert.ok(html.includes("Aucun thermostat configuré"));
  },
  click_actions_call_ha_services() {
    const el = new Panel();
    const hass = makeHass();
    el.hass = hass;
    const click = (dataset) => el._onClick({ target: { closest: () => ({ dataset }) } });
    click({ action: "hvac", entity: "climate.electric_heater_central", value: "off" });
    click({ action: "preset", entity: "climate.salon", value: "eco" });
    click({ action: "temp", entity: "climate.salon", delta: "0.5" });
    click({ action: "vacation", entity: "switch.vac_b1", on: "0" });
    const calls = JSON.parse(JSON.stringify(hass.calls));
    assert.deepStrictEqual(calls[0], { domain: "climate", service: "set_hvac_mode", data: { entity_id: "climate.electric_heater_central", hvac_mode: "off" } });
    assert.deepStrictEqual(calls[1], { domain: "climate", service: "set_preset_mode", data: { entity_id: "climate.salon", preset_mode: "eco" } });
    assert.deepStrictEqual(calls[2], { domain: "climate", service: "set_temperature", data: { entity_id: "climate.salon", temperature: 20.5 } });
    assert.deepStrictEqual(calls[3], { domain: "switch", service: "turn_on", data: { entity_id: "switch.vac_b1" } });
  },
};

let failed = 0;
for (const [name, fn] of Object.entries(tests)) {
  try { fn(); console.log(`ok ${name}`); } catch (err) { failed += 1; console.log(`FAIL ${name}\n${err.stack}`); }
}
process.exit(failed ? 1 : 0);
