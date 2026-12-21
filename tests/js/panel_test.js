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
      "sensor.maison_total": { state: "120", attributes: {} },
      "sensor.salon_total": { state: "80", attributes: {} },
      "sensor.salon_chauffe_total": { state: "40", attributes: {} },
      "sensor.chambre_compteur_jour": { state: "1.7", attributes: { compteur: "sensor.radiateur_chambre_energy" } },
      "sensor.chambre_conso_total": { state: "0.0", attributes: {} },
      "sensor.chambre_temp_piece": { state: "17.5", attributes: { sonde: "sensor.sonde_chambre_temperature" } },
      "sensor.sonde_chambre_temperature": { state: "17.47", attributes: { device_class: "temperature" } },
      "sensor.sonde_chambre_humidity": { state: "61.7", attributes: { device_class: "humidity" } },
      "sensor.sonde_chambre_battery": { state: "15", attributes: { device_class: "battery" } },
      "sensor.radiateur_chambre_energy": { state: "300", attributes: { device_class: "energy" } },
      "sensor.radiateur_chambre_power": { state: "1450", attributes: { device_class: "power", unit_of_measurement: "W" } },
      "sensor.salon_temp_piece": { state: "unavailable", attributes: {} },
      "select.salon_ordre": { state: "comfort", attributes: {} },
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
      "sensor.maison_total": { platform: P, device_id: "D1", translation_key: "maison_conso_total" },
      "sensor.salon_total": { platform: P, device_id: "DR1", translation_key: "conso_total" },
      "sensor.salon_chauffe_total": { platform: P, device_id: "DR1", translation_key: "chauffe_total" },
      "sensor.chambre_compteur_jour": { platform: P, device_id: "DR2", translation_key: "conso_compteur_jour" },
      "sensor.chambre_conso_total": { platform: P, device_id: "DR2", translation_key: "conso_total" },
      "sensor.chambre_temp_piece": { platform: P, device_id: "DR2", translation_key: "temperature_piece" },
      "sensor.salon_temp_piece": { platform: P, device_id: "DR1", translation_key: "temperature_piece" },
      "sensor.sonde_chambre_temperature": { platform: "mqtt", device_id: "S2" },
      "sensor.sonde_chambre_humidity": { platform: "mqtt", device_id: "S2" },
      "sensor.sonde_chambre_battery": { platform: "mqtt", device_id: "S2" },
      "sensor.radiateur_chambre_energy": { platform: "mqtt", device_id: "M2" },
      "sensor.radiateur_chambre_power": { platform: "mqtt", device_id: "M2" },
      "select.salon_ordre": { platform: P, device_id: "DR1", translation_key: "ordre" },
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
  period_ranges() {
    const now = new Date(2026, 11, 21, 11, 30);
    const d = Panel.periodRange("day", now);
    assert.strictEqual(d.statPeriod, "hour");
    assert.strictEqual(d.buckets.length, 24);
    assert.strictEqual(Panel.periodRange("week", now).buckets.length, 7);
    assert.strictEqual(Panel.periodRange("month", now).statPeriod, "day");
    const y = Panel.periodRange("year", now);
    assert.strictEqual(y.statPeriod, "month");
    assert.strictEqual(y.buckets.length, 12);
    assert.strictEqual(y.buckets[11].label, "déc.");
  },
  aggregate_and_build_history() {
    const now = new Date(2026, 11, 21, 11, 30);
    const range = Panel.periodRange("week", now);
    const agg = Panel.aggregateStat([{ start: range.buckets[0].t, change: 2 }, { start: range.buckets[6].t + 1000, change: 3.5 }, { start: range.buckets[6].t, change: null }], range);
    assert.strictEqual(agg.total, 5.5);
    assert.strictEqual(agg.series[0], 2);
    assert.strictEqual(agg.series[6], 3.5);
    assert.strictEqual(Panel.aggregateStat([], range).total, null);
    const data = Panel.discoverPanelData(makeHass());
    assert.deepStrictEqual(Array.from(Panel.statIdsFor(data)), ["sensor.maison_total", "sensor.radiateur_chambre_energy", "sensor.salon_chauffe_total", "sensor.salon_total"]);
    assert.deepStrictEqual(Array.from(Panel.seriesIdsFor(data)), ["sensor.chambre_temp_piece", "sensor.radiateur_chambre_power", "sensor.salon_temp_piece", "sensor.sonde_chambre_humidity"]);
    const active = data.buildings.find((b) => b.id === "B1");
    const res = { "sensor.salon_total": [{ start: range.buckets[2].t / 1000, change: 4 }], "sensor.salon_chauffe_total": [{ start: range.buckets[2].t, change: 1.5 }], "sensor.maison_total": [{ start: range.buckets[2].t, change: 6 }] };
    const model = Panel.buildHistory(data, active, res, range);
    assert.strictEqual(model.empty, false);
    assert.strictEqual(JSON.stringify(model.roomKwh), JSON.stringify([["Salon", 4]]));
    const html = Panel.renderPanelHtml(data, "B1", { period: "week", history: { range, model } });
    assert.ok(html.includes("Consommation des 7 derniers jours"));
    assert.ok(html.includes("Conso 7 derniers jours"));
    assert.ok(html.includes("Chauffe 7 derniers jours"));
    assert.ok(html.includes('data-chart-period="week"'));
    assert.ok(html.includes("4.00 kWh"), "KPI global = somme des compteurs des pièces sur la période");
    assert.ok(html.includes("⚡ 4.00 kWh"), "tuile radiateur = statistiques de la période");
    assert.ok(html.includes('class="period-bar"'));
    const mRange = Panel.periodRange("month", now);
    assert.strictEqual(mRange.buckets.length, 30, "30 jours glissants");
    assert.strictEqual(Panel.periodRange("week", now).start.getDate(), 15, "7 jours glissants");
    assert.strictEqual(Panel.periodRange("year", now).start.getMonth(), 0);
    const htmlMonth = Panel.renderPanelHtml(data, "B1", { period: "month", history: { loading: true } });
    assert.ok(htmlMonth.includes("Conso 30 derniers jours") && htmlMonth.includes("…"));
    const htmlSplit = Panel.renderPanelHtml(data, "B1", { period: "day", history: null, chartPeriod: "week", chartHistory: { range, model } });
    assert.ok(htmlSplit.includes("Conso aujourd'hui") && htmlSplit.includes("Consommation des 7 derniers jours"));
    const htmlDay = Panel.renderPanelHtml(data, "B1", {});
    assert.ok(htmlDay.includes("Conso aujourd'hui") && htmlDay.includes("6.00 kWh"));
    assert.ok(htmlDay.includes('data-period="day" role="tab" aria-selected="true"'));
    assert.ok(html.includes('data-period="year"'));
    assert.ok(html.includes("tl-bar"));
    const emptyModel = Panel.buildHistory(data, active, {}, range);
    assert.strictEqual(emptyModel.empty, true);
    const htmlEmpty = Panel.renderPanelHtml(data, "B1", { period: "month", history: { range, model: emptyModel } });
    assert.ok(htmlEmpty.includes("Pas encore de statistiques"));
    assert.ok(Panel.renderPanelHtml(data, "B1", { period: "year", history: { loading: true } }).includes("Chargement des statistiques"));
    assert.ok(Panel.renderPanelHtml(data, "B1", { period: "year", history: { error: "boom" } }).includes("boom"));
  },
  years_view() {
    const now = new Date(2026, 11, 21, 11, 30);
    const range = Panel.periodRange("years", now);
    assert.strictEqual(range.statPeriod, "month");
    assert.strictEqual(range.buckets.length, 10);
    const data = Panel.discoverPanelData(makeHass());
    const active = data.buildings.find((b) => b.id === "B1");
    const at = (y, m) => new Date(y, m, 1).getTime();
    const res = {
      "sensor.maison_total": [{ start: at(2025, 0), change: 100 }, { start: at(2025, 11), change: 50 }, { start: at(2026, 2), change: 80 }],
      "sensor.salon_total": [{ start: at(2025, 0), change: 60 }, { start: at(2026, 2), change: 30 }],
      "sensor.salon_chauffe_total": [{ start: at(2026, 2), change: 12 }],
    };
    const years = Panel.buildYears(data, active, res, range);
    assert.strictEqual(JSON.stringify(years.map((y) => [y.year, y.kwh])), JSON.stringify([[2026, 30], [2025, 60]]), "récente → ancienne, seulement avec données (compteurs des pièces)");
    const html = Panel.renderPanelHtml(data, "B1", { period: "day", chartPeriod: "years", chartHistory: { range, result: res, model: Panel.buildHistory(data, active, res, range) } });
    assert.ok(html.includes("Consommation par année"));
    assert.ok(html.includes('data-chart-year="2026"') && html.includes('data-chart-year="2025"'));
    assert.ok(!html.includes('data-chart-year="2024"'));
    assert.ok(html.includes("par pièce · Maison") && html.includes("en 2026"));
    assert.ok(html.includes("30.00 kWh"), "détail pièce 2026");
    const h2025 = Panel.renderPanelHtml(data, "B1", { chartPeriod: "years", chartYear: 2025, chartHistory: { range, result: res, model: Panel.buildHistory(data, active, res, range) } });
    assert.ok(h2025.includes("en 2025") && h2025.includes("60.00 kWh"));
    assert.ok(h2025.includes('data-chart-period="years"'));
  },
  kpi_ignores_false_reset_of_building_total() {
    // Prod v3.3.5 : le total maison (total_increasing) a eu de fausses remises à zéro au redémarrage
    // (change 19034 puis 6345.77 kWh) ; la KPI « Conso aujourd'hui » affichait 25389.74 kWh.
    const now = new Date(2026, 11, 21, 12, 45);
    const range = Panel.periodRange("day", now);
    const data = Panel.discoverPanelData(makeHass());
    const active = data.buildings.find((b) => b.id === "B1");
    const h = (i) => range.buckets[i].t;
    const res = {
      "sensor.maison_total": [0.7, 1.5, 1, 0.9, 1.4, 0.9, 0.4, 1.4, 0.8, 1, 19034, 6345.77].map((c, i) => ({ start: h(i), change: c })),
      "sensor.salon_total": [0.5, 1, 0.5].map((c, i) => ({ start: h(i), change: c })),
      "sensor.radiateur_chambre_energy": [0.2, 0.5, 0.3].map((c, i) => ({ start: h(i), change: c })),
    };
    const model = Panel.buildHistory(data, active, res, range);
    assert.ok(Math.abs(model.kwhTotal - 3.0) < 1e-9, "somme des compteurs des pièces, pas le faux change du total maison : " + model.kwhTotal);
    assert.ok(model.timeline.series.every((v) => v < 10));
    const hd = Panel.renderPanelHtml(data, "B1", { period: "day", history: { range, model } });
    assert.ok(hd.includes("6.00 kWh"), "Aujourd'hui = capteurs du jour (global_conso_jour)");
    assert.ok(!hd.includes("25389"));
    const wk = Panel.periodRange("week", now);
    const wres = { "sensor.maison_total": [{ start: wk.buckets[6].t, change: 25389.74 }], "sensor.salon_total": [{ start: wk.buckets[6].t, change: 7 }], "sensor.radiateur_chambre_energy": [{ start: wk.buckets[6].t, change: 4.44 }] };
    const hw = Panel.renderPanelHtml(data, "B1", { period: "week", history: { range: wk, model: Panel.buildHistory(data, active, wres, wk) } });
    assert.ok(hw.includes("11.44 kWh") && !hw.includes("25389"), "7 jours : compteurs des pièces");
  },
  room_energy_uses_real_meter_and_log_ids_are_entities() {
    const data = Panel.discoverPanelData(makeHass());
    const chambre = data.buildings.find((b) => b.id === "B1").rooms.find((r) => r.name === "Chambre");
    assert.strictEqual(chambre.kwhStatId, "sensor.radiateur_chambre_energy", "compteur réel, pas l'estimation à 0");
    const ids = Panel.logIdsFor(data);
    assert.ok(!ids.includes("B1") && !ids.includes("B2"), "pas d'id d'entrée dans entity_ids");
    assert.ok(ids.every((id) => /^[a-z0-9_]+\.[a-z0-9_]+$/.test(id)));
    assert.strictEqual(Panel.wsError({ code: "unknown_error", message: "Unknown error" }), "Unknown error (unknown_error)");
    assert.strictEqual(Panel.wsError({ message: "Invalid entity ID x" }), "Invalid entity ID x");
  },
  temperatures_sondes_conso_power() {
    const data = Panel.discoverPanelData(makeHass());
    const b1 = data.buildings.find((b) => b.id === "B1");
    const ch = b1.rooms.find((r) => r.name === "Chambre");
    const sa = b1.rooms.find((r) => r.name === "Salon");
    assert.strictEqual(ch.humidityId, "sensor.sonde_chambre_humidity");
    assert.strictEqual(ch.sondeBattery, 15);
    assert.strictEqual(ch.powerId, "sensor.radiateur_chambre_power");
    assert.strictEqual(ch.powerW, 1450);
    assert.strictEqual(ch.kwhSource, "meter");
    assert.strictEqual(sa.kwhSource, "estimate");
    assert.strictEqual(sa.tempUnavailable, true);
    assert.strictEqual(Panel.seriesRange("day").statPeriod, "5minute");
    assert.strictEqual(Panel.seriesRange("week").statPeriod, "hour");
    assert.strictEqual(Panel.seriesRange("year").statPeriod, "month");
    const range = Panel.seriesRange("week", new Date(2026, 11, 21, 12, 0));
    const t0 = range.start.getTime();
    const result = {
      "sensor.chambre_temp_piece": [0, 1, 2].map((i) => ({ start: t0 + i * 3600e3, mean: 19 + i * 0.2, min: 18.5, max: 20 })),
      "sensor.sonde_chambre_humidity": [0, 1].map((i) => ({ start: t0 + i * 3600e3, mean: 60 + i })),
      "sensor.radiateur_chambre_power": [0, 1, 2].map((i) => ({ start: t0 + i * 3600e3, mean: i * 500 })),
    };
    const html = Panel.renderTemperatures(b1, { range, result, setpoints: {} }, {});
    assert.ok(html.includes("Températures des pièces · Maison"));
    assert.ok(html.includes('class="lc-line"') && html.includes('class="lc-band"'), "moyenne + bande min/max");
    assert.ok(html.includes('data-temp-room="climate.chambre"'));
    const hidden = Panel.renderTemperatures(b1, { range, result }, { tempHidden: ["climate.chambre"] });
    assert.ok(hidden.includes('lc-key off'));
    const hum = Panel.renderTemperatures(b1, { range, result }, { tempKind: "humidity" });
    assert.ok(hum.includes("Humidité des pièces") && hum.includes("%</text>"));
    const day = Panel.seriesRange("day", new Date(2026, 11, 21, 12, 0));
    const sp = { "climate.chambre": [{ s: "auto", a: { temperature: 19 }, lu: day.start.getTime() / 1000 + 60 }] };
    assert.strictEqual(Panel.setpointPoints(sp["climate.chambre"])[0].mean, 19);
    const dres = { "sensor.chambre_temp_piece": [{ start: day.start.getTime() + 600e3, mean: 19 }, { start: day.start.getTime() + 1200e3, mean: 19.4 }] };
    const dhtml = Panel.renderTemperatures(b1, { range: day, result: dres, setpoints: sp }, {});
    assert.ok(dhtml.includes('class="lc-sp"') && dhtml.includes("maintenant") && dhtml.includes("consigne"));
    assert.ok(Panel.renderTemperatures(b1, { range, result: {} }, {}).includes("Pas encore de données"));
    assert.ok(Panel.renderTemperatures(b1, { loading: true }, {}).includes("Chargement des courbes"));
    const sondes = Panel.renderSondes(b1);
    assert.ok(sondes.includes("💧 62 %") && sondes.includes("🔋 15 %") && sondes.includes("sd-bat low"));
    assert.ok(sondes.includes("Indisponible") && sondes.includes("sd-row ko"));
    const conso = Panel.renderConsoTable(b1, { kwh: (r) => (r.name === "Chambre" ? 1.7 : 3.9), heat: (r) => (r.name === "Chambre" ? 1.5 : 2) }, "aujourd'hui");
    assert.ok(conso.includes("🔌 compteur réel · ≈ estimation"));
    assert.ok(conso.includes("Σ") && conso.includes("5.60 kWh") && conso.includes("3 h 30"));
    assert.ok(conso.includes('title="compteur réel"') && conso.includes('title="estimation"'));
    const pw = Panel.renderPowerCards(b1, { result });
    assert.ok(pw.includes("1450 W") && pw.includes("spark-line"));
    assert.ok(!pw.includes(">Salon<"), "pas de carte sans capteur de puissance");
    const full = Panel.renderPanelHtml(data, "B1", {});
    assert.ok(full.includes("Consommation par radiateur") && full.includes("Sondes · Maison") && full.includes("Puissance des radiateurs"));
  },
  activity_log_filter_and_more() {
    const data = Panel.discoverPanelData(makeHass());
    const ids = Panel.logIdsFor(data);
    assert.ok(ids.includes("select.salon_ordre") && ids.includes("switch.vac_b2"));
    const t = Date.now();
    const entries = [];
    for (let i = 0; i < 20; i++) entries.push({ entity_id: "select.salon_ordre", state: "eco", when: (t - i * 60000) / 1000 });
    entries.push({ entity_id: "switch.vac_b2", state: "on", when: t / 1000 });
    entries.push({ entity_id: "sensor.unrelated", state: "x", when: t / 1000 });
    const all = Panel.renderLog(data, { entries }, "all", 15);
    assert.ok(all.includes("Journal d'activité"));
    assert.ok(all.includes("Ordre fil pilote : Éco") || all.includes("Ordre fil pilote : "));
    assert.ok(all.includes("Voir plus (6)"));
    const dep = Panel.renderLog(data, { entries }, "B2", 15);
    assert.ok(dep.includes("Mode Vacances activé"));
    assert.ok(!dep.includes("Ordre fil pilote"));
    assert.ok(Panel.renderLog(data, { entries: [] }, "all", 15).includes("Aucun événement"));
    assert.ok(Panel.renderLog(data, { error: "x" }, "all", 15).includes("Journal indisponible"));
  },
  element_fetches_statistics_and_logbook(done) {
    const el = new Panel();
    const hass = makeHass();
    const ws = [];
    hass.callWS = (msg) => { ws.push(msg); return Promise.resolve(msg.type === "logbook/get_events" ? [{ entity_id: "switch.vac_b1", state: "on", when: Date.now() / 1000 }] : {}); };
    el.hass = hass;
    assert.strictEqual(el._period, "day", "le panneau s'ouvre sur Aujourd'hui");
    assert.ok(ws.some((m) => m.type === "recorder/statistics_during_period" && m.period === "hour" && m.types[0] === "change" && m.units.energy === "kWh"));
    assert.ok(ws.filter((m) => m.type === "logbook/get_events").every((m) => m.entity_ids.every((id) => id.includes("."))));
    assert.ok(ws.some((m) => m.type === "logbook/get_events" && m.entity_ids.includes("climate.salon")));
    assert.strictEqual(el._chartPeriod, "day");
    el._onClick({ target: { closest: () => ({ dataset: { chartPeriod: "week" } }) } });
    assert.strictEqual(el._period, "day");
    assert.strictEqual(el._chartPeriod, "week");
    assert.ok(ws.some((m) => m.period === "day" && m.type === "recorder/statistics_during_period"));
    assert.ok(ws.some((m) => m.type === "recorder/statistics_during_period" && m.period === "5minute" && m.types.includes("min")));
    assert.ok(ws.some((m) => m.type === "history/history_during_period" && m.entity_ids.includes("climate.chambre")));
    el._onClick({ target: { closest: () => ({ dataset: { tempRoom: "climate.salon" } }) } });
    assert.ok(el._tempHidden.includes("climate.salon"));
    el._onClick({ target: { closest: () => ({ dataset: { tempRoom: "climate.salon" } }) } });
    assert.ok(!el._tempHidden.includes("climate.salon"));
    el._onClick({ target: { closest: () => ({ dataset: { tempKind: "humidity" } }) } });
    assert.strictEqual(el._tempKind, "humidity");
    el._onClick({ target: { closest: () => ({ dataset: { chartYear: "2025" } }) } });
    assert.strictEqual(el._chartYear, 2025);
    el._onClick({ target: { closest: () => ({ dataset: { period: "year" } }) } });
    assert.strictEqual(el._chartPeriod, "year", "la barre du haut déplace aussi la répartition");
    assert.ok(ws.some((m) => m.period === "month"));
    el._onChange({ target: { dataset: { action: "logfilter" }, value: "B1" } });
    assert.strictEqual(el._logFilter, "B1");
    el._onClick({ target: { closest: () => ({ dataset: { action: "logmore" } }) } });
    assert.strictEqual(el._logLimit, 35);
  },
};

let failed = 0;
for (const [name, fn] of Object.entries(tests)) {
  try { fn(); console.log(`ok ${name}`); } catch (err) { failed += 1; console.log(`FAIL ${name}\n${err.stack}`); }
}
process.exit(failed ? 1 : 0);
