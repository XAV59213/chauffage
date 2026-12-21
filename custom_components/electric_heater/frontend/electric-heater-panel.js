/**
 * Panneau latéral « Chauffage Fil Pilote » pour Home Assistant.
 * Zéro dépendance externe, découverte multi-bâtiments par le registre HA,
 * thèmes clair & sombre, responsive desktop / mobile.
 */
(() => {
  const DOMAIN = "electric_heater";

  const PRESETS = [
    { id: "comfort", label: "Confort", short: "Confort" },
    { id: "comfort_-1", label: "Confort -1 °C", short: "-1" },
    { id: "comfort_-2", label: "Confort -2 °C", short: "-2" },
    { id: "eco", label: "Éco", short: "Éco" },
    { id: "frost_protection", label: "Hors-gel", short: "HG" },
    { id: "off", label: "Arrêt", short: "Arrêt" },
  ];

  const PRESET_LABEL = Object.fromEntries(PRESETS.map((p) => [p.id, p.label]));

  const HVAC_MODES = [
    { id: "auto", label: "Auto" },
    { id: "heat", label: "Chauffe" },
    { id: "off", label: "Arrêt" },
  ];

  const MOTIF_LABELS = {
    vacances: "Vacances",
    vacances_hors_gel: "Vacances (garde-fou 7 °C)",
    hors_saison: "Hors saison",
    hors_saison_hors_gel: "Hors saison (hors-gel)",
    surchauffe: "Sécurité surchauffe",
    fenetre: "Fenêtre ouverte",
    sonde_ko: "Sonde KO (hors-gel)",
    absence: "Absence",
    calendrier_inactif: "Hors calendrier",
    calendrier_actif: "Calendrier actif",
    manuel: "Manuel",
    off: "Arrêt",
  };

  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtTemp(v) {
    const n = Number(v);
    return Number.isFinite(n) ? `${n.toFixed(1)} °C` : "–";
  }

  function fmtKwh(v) {
    const n = Number(v);
    return Number.isFinite(n) ? `${n.toFixed(2)} kWh` : "–";
  }

  function fmtDuration(hours) {
    const n = Number(hours);
    if (!Number.isFinite(n) || n < 0) return "–";
    const totalMin = Math.round(n * 60);
    const h = Math.floor(totalMin / 60);
    const m = totalMin % 60;
    if (h === 0) return `${m} min`;
    return `${h} h ${String(m).padStart(2, "0")}`;
  }

  function motifLabel(code) {
    if (!code) return "";
    return MOTIF_LABELS[code] || String(code);
  }

  function cleanRoomName(st, fallback) {
    const raw = (st && st.attributes && st.attributes.friendly_name) || fallback || "";
    return raw.replace(/^Radiateur\s+/i, "").replace(/\s+Chauffage\s+.+$/i, "").trim() || raw;
  }

  function numState(st) {
    if (!st || st.state === "unknown" || st.state === "unavailable") return null;
    const n = Number(st.state);
    return Number.isFinite(n) ? n : null;
  }

  // ---------- Historique (statistiques longue durée) & journal ----------
  const PERIODS = [
    { id: "day", label: "Aujourd'hui" },
    { id: "week", label: "7 jours" },
    { id: "month", label: "30 jours" },
    { id: "year", label: "12 mois" },
  ];
  const CHART_PERIODS = PERIODS.concat([{ id: "years", label: "Par année" }]);

  function yearRange(year) {
    const start = new Date(year, 0, 1);
    return { period: "years", statPeriod: "month", start, end: new Date(year + 1, 0, 1), stop: new Date(year + 1, 0, 1).getTime(), buckets: [{ t: start.getTime(), label: String(year) }] };
  }

  /** Vue « Par année » : totaux par année civile (récente → ancienne, seulement celles avec des données). */
  function buildYears(data, active, result, range) {
    const res = result || {};
    const energyIds = data.buildings.flatMap((b) => {
      const ids = b.rooms.map((r) => r.kwhStatId);
      return ids.length && ids.every(Boolean) ? ids : [b.energyStatId];
    }).filter(Boolean);
    const heatIds = data.buildings.map((b) => b.heatStatId).filter(Boolean);
    const sumSeries = (ids) => {
      const out = range.buckets.map(() => null);
      for (const id of ids) {
        const agg = aggregateStat(res[id], range);
        (res[id] || []).forEach((row) => {
          const t = _ts(row.start);
          let idx = -1;
          for (let i = 0; i < range.buckets.length; i++) if (t !== null && t >= range.buckets[i].t) idx = i;
          if (idx >= 0 && Number.isFinite(Number(row.change)) && out[idx] === null) out[idx] = 0;
        });
        agg.series.forEach((v, i) => { if (out[i] !== null) out[i] += v; });
      }
      return out;
    };
    const kwh = sumSeries(energyIds);
    const heat = sumSeries(heatIds);
    return range.buckets
      .map((b, i) => ({ year: b.year || Number(b.label), kwh: kwh[i], heat: heat[i] }))
      .filter((y) => y.kwh !== null || y.heat !== null)
      .sort((a, b) => b.year - a.year);
  }

  function renderYears(years, selected, formatKwh, formatHeat) {
    const max = Math.max(...years.map((y) => y.kwh || 0), 0.001);
    const rows = years
      .map((y) => {
        const pct = Math.max(4, Math.round(((y.kwh || 0) / max) * 100));
        return '<button class="year-row' + (y.year === selected ? " active" : "") + '" data-chart-year="' + y.year + '"><span class="year-lbl">' + y.year + '</span><span class="bar-track"><span class="bar-fill fill-energy" style="width:' + pct + '%"></span></span><span class="year-val">' + esc(formatKwh(y.kwh || 0)) + '<small>' + esc(y.heat !== null ? formatHeat(y.heat) : "") + "</small></span></button>";
      })
      .join("");
    return '<div class="card chart-card chart-wide"><div class="card-title">📆 Consommation par année <span class="muted">· touchez une année pour le détail</span></div><div class="year-list">' + rows + "</div></div>";
  }

  const ROOM_COLORS = ["#f97316", "#3b82f6", "#22c55e", "#a855f7", "#eab308", "#ec4899", "#14b8a6", "#ef4444", "#6366f1", "#84cc16"];

  /** Statistiques des courbes (températures, humidité, puissance) : 24 h au pas de 5 min, sinon heure/jour/mois. */
  function seriesRange(period, now = new Date()) {
    if (!period || period === "day") return { period: "day", statPeriod: "5minute", start: new Date(now.getTime() - 86400000), end: now };
    const r = periodRange(period, now);
    return { period, statPeriod: { week: "hour", month: "day", year: "month" }[period] || r.statPeriod, start: r.start, end: now };
  }

  function seriesIdsFor(data) {
    const ids = [];
    for (const b of data.buildings) for (const r of b.rooms) ids.push(r.tempStatId, r.humidityId, r.powerId);
    return [...new Set(ids.filter(Boolean))].sort();
  }

  function toPoints(rows) {
    return (rows || [])
      .map((row) => ({ t: _ts(row.start), mean: Number(row.mean ?? row.state), min: Number(row.min), max: Number(row.max) }))
      .filter((x) => x.t !== null && Number.isFinite(x.mean));
  }

  /** Consigne (attribut temperature du climate) depuis history/history_during_period, formats compact et complet. */
  function setpointPoints(rows) {
    const out = [];
    for (const row of rows || []) {
      const a = row.a || row.attributes;
      const t = row.lu !== undefined ? _ts(row.lu) : _ts(row.last_updated || row.last_changed);
      if (a && t !== null && Number.isFinite(Number(a.temperature))) out.push({ t, mean: Number(a.temperature) });
    }
    return out;
  }

  function fmtAxisTime(ms, period) {
    const d = new Date(ms);
    if (period === "day") return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    if (period === "year") return MONTHS[d.getMonth()];
    return d.getDate() + " " + MONTHS[d.getMonth()];
  }

  function _path(points, x, y) {
    return points.map((pt, i) => (i ? "L" : "M") + x(pt.t).toFixed(1) + " " + y(pt.mean).toFixed(1)).join(" ");
  }

  /** Graphique SVG multi-courbes (sans dépendance) : moyenne, bande min/max, consigne en pointillés. */
  function renderLineChart(lines, range, { unit = "°C", hidden = [], band = false, wide = false } = {}) {
    const visible = lines.filter((l) => !hidden.includes(l.id) && l.points.length);
    const W = wide ? 1100 : 640, H = wide ? 280 : 230, L = 38, R = 10, T = 12, B = 26;
    const vals = [];
    for (const l of visible) {
      for (const pt of l.points) { vals.push(pt.mean); if (band && Number.isFinite(pt.min)) vals.push(pt.min, pt.max); }
      for (const pt of l.setpoint || []) vals.push(pt.mean);
    }
    if (!vals.length) return '<div class="empty-mini">Toutes les pièces sont masquées.</div>';
    let lo = Math.floor(Math.min(...vals) - 0.5), hi = Math.ceil(Math.max(...vals) + 0.5);
    if (hi - lo < 2) { hi += 1; lo -= 1; }
    const t0 = range.start.getTime(), t1 = range.end.getTime();
    const x = (t) => L + ((Math.min(Math.max(t, t0), t1) - t0) / Math.max(1, t1 - t0)) * (W - L - R);
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const ticks = [lo, (lo + hi) / 2, hi];
    let svg = '<svg class="lc" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Graphique">';
    for (const v of ticks) svg += '<line class="lc-grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v).toFixed(1) + '" y2="' + y(v).toFixed(1) + '"/><text class="lc-ax" x="' + (L - 6) + '" y="' + (y(v) + 4).toFixed(1) + '" text-anchor="end">' + esc((Math.round(v * 10) / 10) + (unit === "%" ? "%" : "°")) + "</text>";
    [t0, (t0 + t1) / 2, t1].forEach((t, i) => {
      svg += '<text class="lc-ax" x="' + x(t).toFixed(1) + '" y="' + (H - 6) + '" text-anchor="' + ["start", "middle", "end"][i] + '">' + esc(i === 2 && range.period === "day" ? "maintenant" : fmtAxisTime(t, range.period)) + "</text>";
    });
    for (const l of visible) {
      if (band) {
        const bp = l.points.filter((pt) => Number.isFinite(pt.min) && Number.isFinite(pt.max));
        if (bp.length > 1) {
          const up = bp.map((pt) => x(pt.t).toFixed(1) + "," + y(pt.max).toFixed(1));
          const dn = bp.slice().reverse().map((pt) => x(pt.t).toFixed(1) + "," + y(pt.min).toFixed(1));
          svg += '<polygon class="lc-band" fill="' + l.color + '" points="' + up.concat(dn).join(" ") + '"/>';
        }
      }
      if (l.setpoint && l.setpoint.length) {
        const sp = l.setpoint.slice();
        sp.push({ t: t1, mean: sp[sp.length - 1].mean });
        const d = sp.map((pt, i) => (i ? "H" + x(pt.t).toFixed(1) + " V" + y(pt.mean).toFixed(1) : "M" + x(pt.t).toFixed(1) + " " + y(pt.mean).toFixed(1))).join(" ");
        svg += '<path class="lc-sp" stroke="' + l.color + '" d="' + d + '"/>';
      }
      svg += '<path class="lc-line" stroke="' + l.color + '" d="' + _path(l.points, x, y) + '"/>';
    }
    return svg + "</svg>";
  }

  function buildSeries(active, result, setpoints, kind) {
    const res = result || {};
    return active.rooms.map((r, i) => {
      const id = kind === "humidity" ? r.humidityId : r.tempStatId;
      return { id: r.id, name: r.name, color: ROOM_COLORS[i % ROOM_COLORS.length], points: id ? toPoints(res[id]) : [], setpoint: kind === "humidity" ? [] : setpointPoints((setpoints || {})[r.id]) };
    });
  }

  function renderTemperatures(active, view, opts) {
    const kind = opts.tempKind === "humidity" ? "humidity" : "temperature";
    const hidden = opts.tempHidden || [];
    const hasHum = active.rooms.some((r) => r.humidityId);
    const toggle = '<div class="seg seg-sm">' + [["temperature", "Température"], ["humidity", "Humidité"]].map(([k, l]) => '<button class="seg-btn' + (k === kind ? " active" : "") + '" data-temp-kind="' + k + '"' + (k === "humidity" && !hasHum ? " disabled" : "") + ">" + l + "</button>").join("") + "</div>";
    const title = kind === "humidity" ? "Humidité des pièces" : "Températures des pièces";
    let body;
    if (!view || (view.loading && !view.result)) body = '<div class="empty-mini">Chargement des courbes…</div>';
    else if (view.error) body = '<div class="empty-mini">Courbes indisponibles (' + esc(view.error) + ")</div>";
    else {
      const lines = buildSeries(active, view.result, view.setpoints, kind);
      if (!lines.some((l) => l.points.length)) body = '<div class="hist-empty"><div class="empty-ico">🌡️</div><div><b>Pas encore de données pour cette période</b><br><span class="muted">Les statistiques des sondes apparaissent après quelques minutes d\'enregistrement.</span></div></div>';
      else {
        const legend = '<div class="lc-legend">' + lines.map((l) => '<button class="lc-key' + (hidden.includes(l.id) ? " off" : "") + '" data-temp-room="' + esc(l.id) + '" aria-pressed="' + !hidden.includes(l.id) + '"><span class="lc-dot" style="background:' + l.color + '"></span>' + esc(l.name) + "</button>").join("") +
          (kind === "temperature" && lines.some((l) => l.setpoint.length) ? '<span class="lc-note">┄ consigne</span>' : "") + (view.range.period !== "day" ? '<span class="lc-note">▒ min / max</span>' : "") + "</div>";
        body = renderLineChart(lines, view.range, { unit: kind === "humidity" ? "%" : "°C", hidden, band: view.range.period !== "day", wide: !opts.narrow }) + legend;
      }
    }
    return '<section class="section"><div class="section-head"><h2>' + title + " · " + esc(active.name) + "</h2>" + toggle + '</div><div class="card chart-card">' + body + "</div></section>";
  }

  function renderSondes(active) {
    const rows = active.rooms.filter((r) => r.sonde || r.tempStatId);
    if (!rows.length) return "";
    const items = rows.map((r) => {
      const bat = r.sondeBattery;
      const batHtml = bat === null || bat === undefined ? "" : '<span class="sd-bat' + (bat <= 20 ? " low" : "") + '">🔋 ' + esc(Math.round(bat)) + " %</span>";
      const temp = r.tempUnavailable ? '<span class="sd-ko">Indisponible</span>' : '<span class="sd-val">' + esc(fmtTemp(r.sondeTemp ?? r.currentTemp)) + "</span>";
      const hum = r.humidityId ? (r.humidityUnavailable ? '<span class="sd-ko">💧 indisp.</span>' : '<span class="sd-hum">💧 ' + esc(Math.round(r.humidity)) + " %</span>") : "";
      return '<li class="sd-row' + (r.tempUnavailable ? " ko" : "") + '"><div class="sd-main"><div class="sd-name">' + esc(r.name) + '</div><div class="sd-id">' + esc(r.sonde || r.tempStatId || "") + "</div></div>" + temp + hum + batHtml + "</li>";
    }).join("");
    return '<section class="section"><div class="section-head"><h2>Sondes · ' + esc(active.name) + '</h2></div><div class="card log-card"><ul class="sd-list">' + items + "</ul></div></section>";
  }

  function renderConsoTable(active, values, plabel) {
    const rows = active.rooms.map((r) => ({ r, heat: values.heat(r), kwh: values.kwh(r) }));
    if (!rows.some((x) => x.kwh !== null || x.heat !== null)) return "";
    const tot = (k) => { const v = rows.map((x) => x[k]).filter((n) => typeof n === "number"); return v.length ? v.reduce((a, b) => a + b, 0) : null; };
    const line = (x) => '<li class="ct-row"><span class="ct-ico">⚡</span><span class="ct-name">' + esc(x.r.name) + '</span><span class="ct-pill">⏱ ' + esc(x.heat === undefined ? "…" : fmtDuration(x.heat)) + '</span><span class="ct-kwh">' + (x.r.kwhSource === "meter" ? '<span title="compteur réel">🔌</span> ' : '<span title="estimation">≈</span> ') + esc(x.kwh === undefined ? "…" : fmtKwh(x.kwh)) + "</span></li>";
    return '<section class="section"><div class="section-head"><h2>Consommation par radiateur <span class="muted">· ' + esc(plabel) + '</span></h2></div><div class="card log-card"><div class="ct-legend">🔌 compteur réel · ≈ estimation</div><ul class="ct-list">' + rows.map(line).join("") +
      '<li class="ct-row ct-total"><span class="ct-ico">Σ</span><span class="ct-name">Total</span><span class="ct-pill">⏱ ' + esc(fmtDuration(tot("heat"))) + '</span><span class="ct-kwh">' + esc(fmtKwh(tot("kwh"))) + "</span></li></ul></div></section>";
  }

  function sparkline(points) {
    if (!points || points.length < 2) return "";
    const W = 160, H = 44;
    const max = Math.max(...points.map((p) => p.mean), 1);
    const t0 = points[0].t, t1 = points[points.length - 1].t;
    const x = (t) => ((t - t0) / Math.max(1, t1 - t0)) * W;
    const y = (v) => H - 2 - (v / max) * (H - 4);
    const d = points.map((p, i) => (i ? "L" : "M") + x(p.t).toFixed(1) + " " + y(p.mean).toFixed(1)).join(" ");
    return '<svg class="spark" viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none"><path class="spark-fill" d="' + d + " L" + W + " " + H + " L0 " + H + ' Z"/><path class="spark-line" d="' + d + '"/></svg>';
  }

  function renderPowerCards(active, view) {
    const rooms = active.rooms.filter((r) => r.powerId);
    if (!rooms.length) return "";
    const res = (view && view.result) || {};
    const cards = rooms.map((r) => '<div class="card pw-card"><div class="pw-title">' + esc(r.name) + '</div><div class="pw-val">' + esc(r.powerW === null ? "–" : Math.round(r.powerW) + " W") + "</div>" + sparkline(toPoints(res[r.powerId])) + "</div>").join("");
    return '<section class="section"><div class="section-head"><h2>Puissance des radiateurs</h2></div><div class="pw-grid">' + cards + "</div></section>";
  }

  const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  const DAYS = ["dim.", "lun.", "mar.", "mer.", "jeu.", "ven.", "sam."];
  const LOG_DOMAINS = ["climate", "select", "switch", "binary_sensor"];
  const LOG_SENSOR_KEYS = ["derniere_decision", "etat_fenetre"];

  function isLogEntity(reg) {
    return (id) => {
      const dom = id.split(".")[0];
      if (LOG_DOMAINS.includes(dom)) return true;
      return dom === "sensor" && LOG_SENSOR_KEYS.includes(reg[id] && reg[id].translation_key);
    };
  }

  /** Fenêtre de temps et granularité recorder pour une période (heure locale). */
  function periodRange(period, now = new Date()) {
    const mid = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const buckets = [];
    let start;
    let statPeriod;
    if (period === "years") {
      // Années civiles : statistiques mensuelles regroupées par année (10 dernières années).
      statPeriod = "month";
      start = new Date(now.getFullYear() - 9, 0, 1);
      for (let y = now.getFullYear() - 9; y <= now.getFullYear(); y++) buckets.push({ t: new Date(y, 0, 1).getTime(), label: String(y), year: y });
    } else if (period === "year") {
      statPeriod = "month";
      start = new Date(now.getFullYear(), now.getMonth() - 11, 1);
      for (let i = 0; i < 12; i++) {
        const d = new Date(start.getFullYear(), start.getMonth() + i, 1);
        buckets.push({ t: d.getTime(), label: MONTHS[d.getMonth()] });
      }
    } else if (period === "week" || period === "month") {
      statPeriod = "day";
      const n = period === "week" ? 7 : 30;
      start = new Date(mid.getFullYear(), mid.getMonth(), mid.getDate() - (n - 1));
      for (let i = 0; i < n; i++) {
        const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
        buckets.push({ t: d.getTime(), label: period === "week" ? DAYS[d.getDay()] : String(d.getDate()) });
      }
    } else {
      statPeriod = "hour";
      start = mid;
      for (let i = 0; i < 24; i++) buckets.push({ t: mid.getTime() + i * 3600000, label: String(i).padStart(2, "0") });
    }
    return { period: period || "day", statPeriod, start, end: now, buckets };
  }

  function _ts(v) {
    if (typeof v === "number") return v < 1e12 ? v * 1000 : v;
    const t = Date.parse(v);
    return Number.isFinite(t) ? t : null;
  }

  /** Somme des « change » d'une statistique, et répartition par case de temps. */
  function aggregateStat(rows, range) {
    const series = range.buckets.map(() => 0);
    let total = 0;
    let found = false;
    for (const row of rows || []) {
      const v = Number(row.change);
      if (!Number.isFinite(v)) continue;
      if (range.stop !== undefined) {
        const rt = _ts(row.start);
        if (rt === null || rt < range.start.getTime() || rt >= range.stop) continue;
      }
      found = true;
      total += v;
      const t = _ts(row.start);
      let idx = -1;
      for (let i = 0; i < range.buckets.length; i++) if (t !== null && t >= range.buckets[i].t) idx = i;
      if (idx >= 0) series[idx] += v;
    }
    return { total: found ? Math.max(0, total) : null, series: series.map((x) => Math.max(0, x)) };
  }

  /**
   * Énergie d'un bâtiment sur la période : somme des compteurs des pièces quand chaque pièce en a un.
   * Le total « maison » (total_increasing) a pu être vu comme remis à zéro au redémarrage par le recorder
   * (faux « change » de plusieurs milliers de kWh) : on ne s'en sert qu'en repli.
   */
  function buildingEnergy(b, res, range) {
    const ids = b.rooms.map((r) => r.kwhStatId);
    if (ids.length && ids.every(Boolean)) {
      const parts = ids.map((id) => (res[id] ? aggregateStat(res[id], range) : null)).filter(Boolean);
      if (!parts.length) return null;
      const series = range.buckets.map((_, i) => parts.reduce((a, p) => a + (p.series[i] || 0), 0));
      const totals = parts.map((p) => p.total).filter((v) => v !== null);
      return { total: totals.length ? totals.reduce((a, v) => a + v, 0) : null, series };
    }
    return b.energyStatId && res[b.energyStatId] ? aggregateStat(res[b.energyStatId], range) : null;
  }

  /** Construit le modèle d'historique à partir de la réponse recorder/statistics_during_period. */
  function buildHistory(data, active, result, range) {
    const res = result || {};
    const by = (id) => (id && res[id] ? aggregateStat(res[id], range) : null);
    const roomKwh = [];
    const roomHeat = [];
    const roomKwhById = {};
    const roomHeatById = {};
    for (const r of active.rooms) {
      const k = by(r.kwhStatId);
      if (k && k.total !== null) { roomKwh.push([r.name, k.total]); roomKwhById[r.id] = k.total; }
      const h = by(r.heatStatId);
      if (h && h.total !== null) { roomHeat.push([r.name, h.total]); roomHeatById[r.id] = h.total; }
    }
    const bldKwh = [];
    const bldHeat = [];
    for (const b of data.buildings) {
      const k = buildingEnergy(b, res, range);
      if (k && k.total !== null) bldKwh.push([b.name, k.total]);
      const h = by(b.heatStatId);
      if (h && h.total !== null) bldHeat.push([b.name, h.total]);
    }
    const timeline = buildingEnergy(active, res, range);
    const heatTimeline = by(active.heatStatId);
    const empty = !roomKwh.length && !roomHeat.length && !bldKwh.length && !(timeline && timeline.total !== null);
    const sum = (arr) => (arr.length ? arr.reduce((a, x) => a + x[1], 0) : null);
    return { roomKwh, roomHeat, roomKwhById, roomHeatById, bldKwh, bldHeat, kwhTotal: sum(bldKwh), heatTotal: sum(bldHeat), timeline, heatTimeline, empty };
  }

  function statIdsFor(data) {
    const ids = [];
    for (const b of data.buildings) {
      ids.push(b.energyStatId, b.heatStatId);
      for (const r of b.rooms) ids.push(r.kwhStatId, r.heatStatId);
    }
    return [...new Set(ids.filter(Boolean))].sort();
  }

  function renderTimeline(title, icon, range, series, formatFn, accentClass) {
    if (!series) return "";
    const max = Math.max(...series, 0.0001);
    const step = range.buckets.length > 14 ? Math.ceil(range.buckets.length / 8) : 1;
    const cols = range.buckets
      .map((b, i) => {
        const v = series[i] || 0;
        const pct = v > 0 ? Math.max(3, Math.round((v / max) * 100)) : 0;
        const lbl = i % step === 0 ? esc(b.label) : "";
        return '<div class="tl-col" title="' + esc(b.label + " · " + formatFn(v)) + '"><div class="tl-bar-wrap"><div class="tl-bar ' + accentClass + '" style="height:' + pct + '%"></div></div><span class="tl-lbl">' + lbl + "</span></div>";
      })
      .join("");
    const total = series.reduce((a, c) => a + c, 0);
    return '<div class="card chart-card chart-wide"><div class="card-title">' + icon + " " + esc(title) + '<span class="tl-total">' + esc(formatFn(total)) + '</span></div><div class="tl">' + cols + "</div></div>";
  }

  const LOG_ICON = { climate: "🌡️", select: "🔌", switch: "🏖️", binary_sensor: "🪟", sensor: "🧭" };

  function logMeta(data) {
    const meta = {};
    for (const b of data.buildings) {
      for (const id of b.logIds || []) meta[id] = { buildingId: b.id, building: b.name, room: null, roomId: null };
      meta[b.id] = { buildingId: b.id, building: b.name, room: null, roomId: null };
      for (const r of b.rooms) {
        for (const id of r.logIds || [r.id]) meta[id] = { buildingId: b.id, building: b.name, room: r.name, roomId: r.id };
        meta[r.id] = { buildingId: b.id, building: b.name, room: r.name, roomId: r.id };
      }
    }
    return meta;
  }

  function isEntityId(id) {
    return typeof id === "string" && /^[a-z0-9_]+\.[a-z0-9_]+$/.test(id);
  }

  /** Uniquement de vrais entity_id : un id d'entrée (bâtiment) fait planter logbook/get_events. */
  function logIdsFor(data) {
    return Object.keys(logMeta(data)).filter(isEntityId).sort();
  }

  function wsError(err) {
    if (!err) return "erreur inconnue";
    if (typeof err === "string") return err;
    const msg = err.message || err.error || "";
    const code = err.code || "";
    return msg && code && !msg.includes(code) ? msg + " (" + code + ")" : msg || code || "erreur inconnue";
  }

  function fmtLogTime(ms, now = Date.now()) {
    const d = new Date(ms);
    const hm = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    const today = new Date(now);
    if (d.toDateString() === today.toDateString()) return hm;
    return DAYS[d.getDay()] + " " + d.getDate() + " " + MONTHS[d.getMonth()] + " · " + hm;
  }

  function logText(ev) {
    const dom = String(ev.entity_id || "").split(".")[0];
    const st = ev.state;
    if (ev.message && !st) return ev.message;
    if (dom === "climate") return "Mode : " + ({ heat: "Chauffe", auto: "Auto", off: "Arrêt" }[st] || st);
    if (dom === "select") return "Ordre fil pilote : " + (PRESET_LABEL[st] || st);
    if (dom === "switch") return st === "on" ? "Mode Vacances activé" : "Mode Vacances désactivé";
    if (dom === "binary_sensor") return (ev.name || "") + (st === "on" ? " : activé" : " : désactivé");
    return motifLabel(st) || ev.message || String(st || "");
  }

  function renderLog(data, log, filter, limit) {
    const meta = logMeta(data);
    const entries = ((log && log.entries) || [])
      .filter((ev) => meta[ev.entity_id])
      .filter((ev) => {
        if (!filter || filter === "all") return true;
        const m = meta[ev.entity_id];
        return m.buildingId === filter || m.roomId === filter;
      })
      .sort((a, b) => _ts(b.when) - _ts(a.when));
    const opts = ['<option value="all">Tous les bâtiments et radiateurs</option>']
      .concat(
        data.buildings.map((b) =>
          '<optgroup label="' + esc(b.name) + '"><option value="' + esc(b.id) + '"' + (filter === b.id ? " selected" : "") + ">🏠 " + esc(b.name) + " (tout)</option>" +
          b.rooms.map((r) => '<option value="' + esc(r.id) + '"' + (filter === r.id ? " selected" : "") + ">" + esc(r.name) + "</option>").join("") +
          "</optgroup>"
        )
      )
      .join("");
    let body;
    if (log && log.loading && !entries.length) body = '<div class="empty-mini">Chargement du journal…</div>';
    else if (log && log.error) body = '<div class="empty-mini">Journal indisponible (' + esc(log.error) + ")</div>";
    else if (!entries.length) body = '<div class="empty-mini">Aucun événement récent pour ce filtre.</div>';
    else {
      body =
        '<ul class="log-list">' +
        entries
          .slice(0, limit)
          .map((ev) => {
            const m = meta[ev.entity_id];
            const dom = String(ev.entity_id).split(".")[0];
            const where = m.room ? m.building + " · " + m.room : m.building;
            return '<li class="log-item"><span class="log-ico">' + (LOG_ICON[dom] || "•") + '</span><div class="log-main"><div class="log-text">' + esc(logText(ev)) + '</div><div class="log-where">' + esc(where) + '</div></div><time class="log-time">' + esc(fmtLogTime(_ts(ev.when))) + "</time></li>";
          })
          .join("") +
        "</ul>" +
        (entries.length > limit ? '<button class="btn more-btn" data-action="logmore">Voir plus (' + (entries.length - limit) + ")</button>" : "");
    }
    return '<section class="section"><div class="section-head"><h2>Journal d\'activité</h2><select class="log-filter" data-action="logfilter" aria-label="Filtrer le journal">' + opts + '</select></div><div class="card log-card">' + body + "</div></section>";
  }

  /**
   * Découvre tous les bâtiments, leurs centraux, radiateurs, interrupteurs Vacances,
   * capteurs, alertes et totaux globaux à partir du registre et des états HA.
   */
  function discoverPanelData(hass) {
    const states = (hass && hass.states) || {};
    const reg = (hass && hass.entities) || {};
    const devs = (hass && hass.devices) || {};

    const ownIds = Object.keys(reg).filter((id) => reg[id] && reg[id].platform === DOMAIN && states[id]);
    let centralIds = ownIds.filter((id) => id.startsWith("climate.") && reg[id].translation_key === "central");

    // Fallback sans registre complet (ex. anciens tests ou états simples)
    if (!centralIds.length) {
      centralIds = Object.keys(states).filter(
        (id) => id.startsWith("climate.") && states[id].attributes && states[id].attributes.virtual === true
      );
    }

    const findGlobal = (tkey) => {
      const id = ownIds.find((x) => reg[x].translation_key === tkey);
      return id ? states[id] : null;
    };

    const globalEnergyDay = findGlobal("global_conso_jour");
    const globalEnergyTotal = findGlobal("global_conso_total") || findGlobal("global_conso_totale");
    const globalHeatDay = findGlobal("global_chauffe_jour") || findGlobal("global_temps_chauffe_jour");
    const globalHeatTotal = findGlobal("global_chauffe_total") || findGlobal("global_temps_chauffe_total");

    const buildings = centralIds.map((cid) => {
      const cst = states[cid];
      const cattrs = (cst && cst.attributes) || {};
      const entryId = cattrs.central_entry_id || cid;
      const cdev = reg[cid] ? reg[cid].device_id : null;
      const name = cattrs.batiment || (cdev && devs[cdev] && (devs[cdev].name_by_user || devs[cdev].name)) || cattrs.friendly_name || "Chauffage";

      // Radiateurs du bâtiment
      let roomIds = ownIds.filter((id) => {
        if (!id.startsWith("climate.") || id === cid) return false;
        const attrs = states[id].attributes || {};
        if (attrs.central_entry_id) return attrs.central_entry_id === entryId;
        const d = reg[id] && devs[reg[id].device_id];
        return Boolean(cdev && d && d.via_device_id === cdev);
      });
      if (!roomIds.length && centralIds.length === 1) {
        roomIds = Object.keys(states).filter(
          (id) => id.startsWith("climate.") && id !== cid && states[id].attributes && "fil_pilote_ordre" in states[id].attributes
        );
      }

      const roomDevs = new Set(roomIds.map((id) => reg[id] && reg[id].device_id).filter(Boolean));
      const pool = ownIds.filter((id) => {
        const d = reg[id] && reg[id].device_id;
        return d && (d === cdev || roomDevs.has(d));
      });
      const findOwn = (tkey) => {
        const id = pool.find((x) => reg[x].translation_key === tkey);
        return id ? { id, state: states[id] } : null;
      };

      const vacSwitch = findOwn("mode_vacances");
      const presents = findOwn("presents");
      const presenceBin = findOwn("presence");
      const calendarBin = findOwn("calendrier_active") || findOwn("calendrier");
      const seasonBin = findOwn("saison_chauffe");
      const openWin = findOwn("fenetres_ouvertes");
      const sondesKo = findOwn("sondes_ko");
      const pileAlert = findOwn("alerte_pile");
      const energyDay = findOwn("conso_compteurs_jour") || findOwn("maison_conso_jour");
      const energyTotal = findOwn("conso_compteurs") || findOwn("maison_conso_total") || findOwn("maison_conso_totale");
      const heatDay = findOwn("maison_chauffe_jour") || findOwn("maison_temps_chauffe_jour");
      const heatTotal = findOwn("maison_chauffe_total") || findOwn("maison_temps_chauffe_total");
      // Capteurs cumulés (state_class total_increasing) : sources des statistiques longue durée.
      const energyStat = findOwn("maison_conso_total") || findOwn("conso_compteurs");
      const heatStat = findOwn("maison_chauffe_total");

      const rooms = roomIds
        .map((rid) => {
          const rst = states[rid];
          const rattrs = (rst && rst.attributes) || {};
          const rdev = reg[rid] ? reg[rid].device_id : null;
          const rpool = rdev ? ownIds.filter((x) => reg[x] && reg[x].device_id === rdev) : [];
          const rfind = (tkey) => {
            const x = rpool.find((id) => reg[id].translation_key === tkey);
            return x ? states[x] : null;
          };
          const rfindId = (tkey) => rpool.find((id) => reg[id].translation_key === tkey) || null;
          const rHeatDay = numState(rfind("chauffe_jour")) ?? numState(rfind("temps_chauffe_jour"));
          const rKwhDay = numState(rfind("conso_compteur_jour")) ?? numState(rfind("conso_jour"));
          // Pile de la sonde ou détecteur si présente dans le même appareil ou les états
          const sensorId = rattrs.temperature_sensor;
          let lowBattery = false;
          if (sensorId && states[sensorId] && typeof states[sensorId].attributes?.battery === "number") {
            lowBattery = states[sensorId].attributes.battery <= 20;
          }
          const tempPieceId = rfindId("temperature_piece");
          const tempPiece = tempPieceId ? states[tempPieceId] : null;
          const sonde = (tempPiece && tempPiece.attributes && tempPiece.attributes.sonde) || rattrs.temperature_sensor || null;
          const sondeDev = sonde && reg[sonde] ? reg[sonde].device_id : null;
          const sameDev = (dev, dclass, unit) => {
            if (!dev) return null;
            return Object.keys(reg).find((id) => id.startsWith("sensor.") && reg[id].device_id === dev && states[id] &&
              ((states[id].attributes || {}).device_class === dclass || (unit && (states[id].attributes || {}).unit_of_measurement === unit))) || null;
          };
          const humidityId = sameDev(sondeDev, "humidity", null);
          const sondeBatteryId = sameDev(sondeDev, "battery", null);
          const cjId = rfindId("conso_compteur_jour");
          const meterId = (cjId && states[cjId] && typeof states[cjId].attributes?.compteur === "string" && states[cjId].attributes.compteur) ||
            (typeof rattrs.energy_sensor === "string" && rattrs.energy_sensor.includes(".") ? rattrs.energy_sensor : null);
          let powerId = meterId && reg[meterId] ? sameDev(reg[meterId].device_id, "power", "W") : null;
          if (!powerId && meterId && /_energy$/.test(meterId) && states[meterId.replace(/_energy$/, "_power")]) powerId = meterId.replace(/_energy$/, "_power");
          const sondeState = sonde ? states[sonde] : null;
          const tempUnavailable = Boolean(
            (sondeState && (sondeState.state === "unavailable" || sondeState.state === "unknown")) ||
            (tempPiece && tempPiece.state === "unavailable")
          );
          return {
            id: rid,
            name: cleanRoomName(rst, rid),
            tempStatId: tempPieceId || sonde,
            sonde,
            sondeTemp: sondeState ? numState(sondeState) : numState(tempPiece),
            humidityId,
            humidity: humidityId ? numState(states[humidityId]) : null,
            humidityUnavailable: humidityId ? numState(states[humidityId]) === null : false,
            sondeBattery: sondeBatteryId ? numState(states[sondeBatteryId]) : (sondeState && typeof sondeState.attributes?.battery === "number" ? sondeState.attributes.battery : null),
            tempUnavailable,
            meterId,
            kwhSource: meterId || cjId ? "meter" : "estimate",
            powerId,
            powerW: powerId ? numState(states[powerId]) : null,
            state: rst.state,
            currentTemp: rattrs.current_temperature,
            targetTemp: rattrs.temperature ?? rattrs.consigne,
            hvacAction: rattrs.hvac_action || "idle",
            preset: rattrs.preset_mode || rattrs.fil_pilote_mode || "off",
            order: rattrs.fil_pilote_ordre || rattrs.fil_pilote_mode || "off",
            orderLabel: rattrs.ordre_envoye || PRESET_LABEL[rattrs.fil_pilote_ordre] || rattrs.fil_pilote_ordre || "–",
            motif: rattrs.motif_ordre || "",
            followCentral: rattrs.follow_central !== false,
            windowOpen: Boolean(rattrs.window_open || rattrs.fenetre_detectee),
            sensorKo: Boolean(rattrs.sonde_ko),
            overheat: Boolean(rattrs.alerte_surchauffe),
            unstableDetector: Boolean(rattrs.detecteur_instable),
            unsupportedOrder: rattrs.ordre_non_supporte || null,
            fallbackOrder: rattrs.repli_ordre || null,
            heatDay: rHeatDay,
            kwhDay: rKwhDay,
            // Compteur d'énergie réel lié (attribut « compteur » du capteur compteur du jour) en priorité :
            // « conso_total » est une estimation qui reste à 0 sans puissance configurée.
            kwhStatId: (() => {
              const cj = rfindId("conso_compteur_jour");
              const meter = cj && states[cj] && states[cj].attributes ? states[cj].attributes.compteur : null;
              return (typeof meter === "string" && meter.includes(".") ? meter : null) || cj || rfindId("conso_total");
            })(),
            heatStatId: rfindId("chauffe_total"),
            logIds: rpool.filter(isLogEntity(reg)),
            lowBattery,
            attributes: rattrs,
          };
        })
        .sort((a, b) => a.name.localeCompare(b.name, "fr"));

      // Alertes du bâtiment
      const alerts = [];
      if (openWin && Number(openWin.state.state) > 0) {
        const list = openWin.state.attributes?.fenetres || [];
        alerts.push({
          kind: "window",
          severity: "warn",
          icon: "🪟",
          title: "Fenêtre ouverte",
          detail: list.length ? list.join(", ") : `${openWin.state.state} fenêtre(s)`,
        });
      } else {
        const openRooms = rooms.filter((r) => r.windowOpen).map((r) => r.name);
        if (openRooms.length) {
          alerts.push({ kind: "window", severity: "warn", icon: "🪟", title: "Fenêtre ouverte", detail: openRooms.join(", ") });
        }
      }

      const koRooms = rooms.filter((r) => r.sensorKo).map((r) => r.name);
      if (koRooms.length || (sondesKo && Number(sondesKo.state.state) > 0) || (pileAlert && pileAlert.state.state === "on")) {
        const list = koRooms.length ? koRooms : (sondesKo?.state.attributes?.pieces || pileAlert?.state.attributes?.pieces || []);
        alerts.push({
          kind: "sensor_ko",
          severity: "error",
          icon: "🔋",
          title: "Sonde KO / pile à remplacer",
          detail: list.length ? `${list.join(", ")} (Hors-gel sécurité)` : "Sonde indisponible",
        });
      }

      const overheatRooms = rooms.filter((r) => r.overheat).map((r) => r.name);
      if (overheatRooms.length) {
        alerts.push({ kind: "overheat", severity: "error", icon: "🔥", title: "Surchauffe", detail: overheatRooms.join(", ") });
      }

      const unstableRooms = rooms.filter((r) => r.unstableDetector).map((r) => r.name);
      if (unstableRooms.length) {
        alerts.push({
          kind: "unstable",
          severity: "warn",
          icon: "📶",
          title: "Détecteur fenêtre instable",
          detail: unstableRooms.join(", "),
        });
      }

      const unsupRooms = rooms.filter((r) => r.unsupportedOrder);
      if (unsupRooms.length) {
        alerts.push({
          kind: "unsupported",
          severity: "warn",
          icon: "⚠️",
          title: "Ordre fil pilote non supporté",
          detail: unsupRooms.map((r) => `${r.name} (${PRESET_LABEL[r.unsupportedOrder] || r.unsupportedOrder} → repli Confort)`).join(" · "),
          repairHint: true,
        });
      }

      // Personnes présentes
      let presentList = [];
      if (presents && Array.isArray(presents.state.attributes?.noms)) {
        presentList = presents.state.attributes.noms;
      } else if (presents && Array.isArray(presents.state.attributes?.personnes)) {
        presentList = presents.state.attributes.personnes;
      }

      const heatingCount = rooms.filter((r) => r.hvacAction === "heating").length;

      return {
        id: entryId,
        name,
        centralId: cid,
        central: {
          state: cst.state,
          currentTemp: cattrs.current_temperature,
          targetTemp: cattrs.temperature ?? cattrs.consigne,
          hvacAction: cattrs.hvac_action || (heatingCount > 0 ? "heating" : "idle"),
          preset: cattrs.base_preset || cattrs.preset_mode || "comfort",
          effectiveMode: cattrs.fil_pilote_mode || cattrs.preset_mode || "comfort",
          motif: cattrs.motif_ordre || "",
          horsSaison: Boolean(cattrs.hors_saison),
          raisonHorsSaison: cattrs.raison_hors_saison || "",
          vacances: Boolean(cattrs.vacances || (vacSwitch && vacSwitch.state.state === "on")),
          vacancesMode: cattrs.vacances_mode || "off_guard",
          vacancesFin: cattrs.vacances_fin || (vacSwitch && vacSwitch.state.attributes?.vacation_end_date) || null,
          vacSwitchId: vacSwitch ? vacSwitch.id : null,
          calendarActive: cattrs.calendar_active,
          calendarId: cattrs.calendar || (calendarBin ? calendarBin.id : null),
          occupants: cattrs.occupants,
          presentCount: presents ? presents.state.state : null,
          presentNames: presentList,
          presenceOn: presenceBin ? presenceBin.state.state === "on" : null,
          seasonOn: seasonBin ? seasonBin.state.state === "on" : !cattrs.hors_saison,
          regulateEco: cattrs.regulate_eco !== false,
          windowOpen: Boolean(cattrs.window_open),
        },
        rooms,
        energyStatId: energyStat ? energyStat.id : null,
        heatStatId: heatStat ? heatStat.id : null,
        logIds: pool.filter((id) => (reg[id].device_id === cdev) && isLogEntity(reg)(id)),
        heatingCount,
        alerts,
        stats: {
          kwhDay: energyDay ? numState(energyDay.state) : null,
          kwhTotal: energyTotal ? numState(energyTotal.state) : null,
          heatDay: heatDay ? numState(heatDay.state) : null,
          heatTotal: heatTotal ? numState(heatTotal.state) : null,
          kwhByRoom: (energyDay && energyDay.state.attributes?.par_radiateur) || null,
          heatByRoom: (heatDay && heatDay.state.attributes?.par_radiateur) || null,
        },
      };
    });

    buildings.sort((a, b) => a.name.localeCompare(b.name, "fr"));

    const totalRooms = buildings.reduce((s, b) => s + b.rooms.length, 0);
    const totalHeating = buildings.reduce((s, b) => s + b.heatingCount, 0);
    const allAlerts = buildings.flatMap((b) =>
      b.alerts.map((a) => ({ ...a, building: b.name }))
    );

    const sumOrNull = (vals) => {
      const nums = vals.filter((v) => typeof v === "number" && Number.isFinite(v));
      return nums.length ? nums.reduce((a, b) => a + b, 0) : null;
    };

    const kwhDayGlobal = numState(globalEnergyDay) ?? sumOrNull(buildings.map((b) => b.stats.kwhDay));
    const kwhTotalGlobal = numState(globalEnergyTotal) ?? sumOrNull(buildings.map((b) => b.stats.kwhTotal));
    const heatDayGlobal = numState(globalHeatDay) ?? sumOrNull(buildings.map((b) => b.stats.heatDay));
    const heatTotalGlobal = numState(globalHeatTotal) ?? sumOrNull(buildings.map((b) => b.stats.heatTotal));

    const kwhByBuilding = (globalEnergyDay && globalEnergyDay.attributes?.par_batiment) || null;
    const heatByBuilding = (globalHeatDay && globalHeatDay.attributes?.par_batiment) || null;

    return {
      buildings,
      global: {
        totalRooms,
        totalHeating,
        kwhDay: kwhDayGlobal,
        kwhTotal: kwhTotalGlobal,
        heatDay: heatDayGlobal,
        heatTotal: heatTotalGlobal,
        alerts: allAlerts,
        kwhByBuilding,
        heatByBuilding,
      },
    };
  }

  function renderBars(title, icon, entries, formatFn, accentClass) {
    if (!entries || !entries.length) return "";
    const sorted = [...entries].sort((a, b) => b[1] - a[1]);
    const maxVal = Math.max(...sorted.map((x) => Number(x[1]) || 0), 0.001);
    const rows = sorted
      .map(([label, val]) => {
        const n = Number(val) || 0;
        const pct = Math.max(4, Math.round((n / maxVal) * 100));
        return `
          <div class="bar-row">
            <div class="bar-head">
              <span class="bar-label">${esc(label)}</span>
              <span class="bar-val">${esc(formatFn(n))}</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${accentClass}" style="width:${pct}%"></div>
            </div>
          </div>`;
      })
      .join("");
    return `
      <div class="card chart-card">
        <div class="card-title">${icon} ${esc(title)}</div>
        <div class="bar-list">${rows}</div>
      </div>`;
  }

  function renderPanelHtml(data, activeBuildingId, opts = {}) {
    const { narrow = false, title = "Chauffage" } = opts;
    const period = opts.period || "day";
    const PERIOD_KPI = { day: "aujourd'hui", week: "7 derniers jours", month: "30 derniers jours", year: "12 derniers mois" }[period] || "aujourd'hui";
    const hm = opts.history && opts.history.model;
    const pending = opts.history && opts.history.loading && !hm;
    const pv = (dayVal, fromModel) => (period === "day" ? (dayVal !== null && dayVal !== undefined ? dayVal : fromModel ?? null) : hm ? fromModel ?? null : pending ? undefined : null);
    const fmtP = (v, fn) => (v === undefined ? "…" : fn(v));
    const { buildings, global } = data;
    if (!buildings.length) {
      return `
        <div class="shell">
          <header class="topbar">
            ${narrow ? '<button class="menu-btn" data-action="menu" aria-label="Menu">☰</button>' : ""}
            <div class="brand"><span class="brand-icon">🔥</span><div><h1>${esc(title)}</h1><p class="sub">Chauffage Électrique Fil Pilote FR</p></div></div>
          </header>
          <div class="empty-state card">
            <h2>Aucun thermostat configuré</h2>
            <p>Ajoutez un bâtiment, un thermostat virtuel et vos radiateurs dans <b>Paramètres → Appareils et services → Chauffage Électrique Fil Pilote FR</b>.</p>
          </div>
        </div>`;
    }

    const active = buildings.find((b) => b.id === activeBuildingId) || buildings[0];
    const c = active.central;

    // 1. KPIs globaux
    const periodBarHtml = '<div class="period-bar"><span class="period-lbl">📅 Période</span><div class="seg seg-main" role="tablist" aria-label="Période">' + PERIODS.map((p) => '<button class="seg-btn' + (p.id === period ? " active" : "") + '" data-period="' + p.id + '" role="tab" aria-selected="' + (p.id === period) + '">' + p.label + "</button>").join("") + "</div></div>";
    const kpiHtml = `
      <section class="kpi-grid">
        <div class="kpi ${global.totalHeating > 0 ? "kpi-heat" : ""}">
          <div class="kpi-label">Pièces en chauffe</div>
          <div class="kpi-value">${global.totalHeating} <span class="kpi-dim">/ ${global.totalRooms}</span></div>
          <div class="kpi-sub">${global.totalHeating > 0 ? "Chauffage actif" : "Tout est à la consigne"}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Chauffe ${esc(PERIOD_KPI)}</div>
          <div class="kpi-value">${esc(fmtP(pv(global.heatDay, hm && hm.heatTotal), fmtDuration))}</div>
          <div class="kpi-sub">Total : ${esc(fmtDuration(global.heatTotal))}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Conso ${esc(PERIOD_KPI)}</div>
          <div class="kpi-value">${esc(fmtP(pv(global.kwhDay, hm && hm.kwhTotal), fmtKwh))}</div>
          <div class="kpi-sub">Total : ${esc(fmtKwh(global.kwhTotal))}</div>
        </div>
        <div class="kpi ${global.alerts.length ? "kpi-alert" : "kpi-ok"}">
          <div class="kpi-label">Alertes actives</div>
          <div class="kpi-value">${global.alerts.length}</div>
          <div class="kpi-sub">${global.alerts.length ? "À vérifier ci-dessous" : "Aucune alerte"}</div>
        </div>
      </section>`;

    // 2. Alertes
    const alertsHtml = global.alerts.length
      ? `<section class="alerts-stack">${global.alerts
          .map(
            (a) => `
          <div class="alert-banner ${a.severity === "error" ? "sev-error" : "sev-warn"}">
            <span class="alert-ico">${a.icon}</span>
            <div class="alert-body">
              <div class="alert-title">${esc(a.title)}${buildings.length > 1 ? ` <span class="alert-bld">· ${esc(a.building)}</span>` : ""}</div>
              <div class="alert-detail">${esc(a.detail)}${a.repairHint ? " · Voir Paramètres → Réparations" : ""}</div>
            </div>
          </div>`
          )
          .join("")}</section>`
      : "";

    // 3. Onglets bâtiments
    const tabsHtml =
      buildings.length > 1
        ? `<nav class="tabs" role="tablist">${buildings
            .map((b) => {
              const sel = b.id === active.id;
              const dot = b.central.vacances ? "dot-vac" : b.heatingCount > 0 ? "dot-heat" : "dot-idle";
              return `
              <button class="tab ${sel ? "active" : ""}" role="tab" aria-selected="${sel}" data-tab="${esc(b.id)}">
                <span class="dot ${dot}"></span>
                <span>${esc(b.name)}</span>
                <span class="tab-count">${b.heatingCount}/${b.rooms.length}</span>
              </button>`;
            })
            .join("")}</nav>`
        : "";

    // 4. Section centrale du bâtiment actif
    const centralTargetNum = Number(c.targetTemp);
    const canStepCentral = Number.isFinite(centralTargetNum);
    const vacModeLabel = c.vacancesMode === "frost_protection" ? "Hors-gel direct" : "Arrêt + garde-fou 7 °C";
    const calText =
      c.calendarActive === true
        ? "Créneau actif"
        : c.calendarActive === false
          ? "Hors créneau"
          : "Non configuré";
    const presText =
      c.presentNames && c.presentNames.length
        ? c.presentNames.join(", ")
        : c.occupants !== null && c.occupants !== undefined
          ? `${c.occupants} présent(s)`
          : c.presentCount !== null
            ? `${c.presentCount} présent(s)`
            : "Non configurée";

    const buildingHeroHtml = `
      <section class="hero-grid">
        <div class="card central-card ${c.hvacAction === "heating" ? "heating-glow" : ""}">
          <div class="central-top">
            <div>
              <div class="eyebrow">Thermostat central · ${esc(active.name)}</div>
              <div class="central-temps">
                <span class="big-temp">${esc(fmtTemp(c.currentTemp))}</span>
                <span class="arrow">→</span>
                <div class="stepper">
                  <button class="step-btn" data-action="temp" data-entity="${esc(active.centralId)}" data-delta="-0.5" ${canStepCentral ? "" : "disabled"}>−</button>
                  <span class="target-temp">${esc(fmtTemp(c.targetTemp))}</span>
                  <button class="step-btn" data-action="temp" data-entity="${esc(active.centralId)}" data-delta="0.5" ${canStepCentral ? "" : "disabled"}>+</button>
                </div>
              </div>
            </div>
            <div class="status-badges">
              ${c.vacances ? `<span class="pill pill-vac">🏖️ Vacances</span>` : ""}
              ${c.horsSaison ? `<span class="pill pill-warn">🍂 Hors saison</span>` : ""}
              ${c.motif && !(c.vacances && c.motif === "vacances") ? `<span class="pill pill-motif">${esc(motifLabel(c.motif))}</span>` : ""}
              <span class="pill ${c.hvacAction === "heating" ? "pill-heat" : "pill-neutral"}">${c.hvacAction === "heating" ? "🔥 Chauffe" : c.state === "off" ? "⏹ Arrêt" : "✓ Veille"}</span>
            </div>
          </div>

          <div class="control-group">
            <div class="ctrl-label">Mode HVAC</div>
            <div class="pills">
              ${HVAC_MODES.map(
                (m) => `<button class="ctrl-pill ${c.state === m.id ? "selected" : ""}" data-action="hvac" data-entity="${esc(active.centralId)}" data-value="${m.id}">${esc(m.label)}</button>`
              ).join("")}
            </div>
          </div>

          <div class="control-group">
            <div class="ctrl-label">Préréglage fil pilote</div>
            <div class="pills">
              ${PRESETS.map(
                (p) => `<button class="ctrl-pill ${c.preset === p.id ? "selected" : ""}" data-action="preset" data-entity="${esc(active.centralId)}" data-value="${p.id}">${esc(p.label)}</button>`
              ).join("")}
            </div>
          </div>
        </div>

        <div class="card status-card">
          <div class="card-title">📋 État du bâtiment</div>

          <div class="status-row vac-row ${c.vacances ? "vac-on" : ""}">
            <div class="status-info">
              <div class="status-name">🏖️ Mode Vacances</div>
              <div class="status-meta">${esc(vacModeLabel)}${c.vacancesFin ? ` · Fin : ${esc(c.vacancesFin)}` : ""}</div>
            </div>
            ${
              c.vacSwitchId
                ? `<button class="toggle ${c.vacances ? "on" : ""}" role="switch" aria-checked="${c.vacances}" data-action="vacation" data-entity="${esc(c.vacSwitchId)}" data-on="${c.vacances ? "1" : "0"}"><span class="knob"></span></button>`
                : `<span class="pill pill-neutral">${c.vacances ? "Actif" : "Inactif"}</span>`
            }
          </div>

          <div class="status-row">
            <div class="status-info">
              <div class="status-name">👥 Présence</div>
              <div class="status-meta">${esc(presText)}</div>
            </div>
            <span class="pill ${c.presenceOn === false || c.occupants === 0 ? "pill-warn" : "pill-neutral"}">${c.presenceOn === false || c.occupants === 0 ? "Absent" : "OK"}</span>
          </div>

          <div class="status-row">
            <div class="status-info">
              <div class="status-name">📅 Calendrier & Saison</div>
              <div class="status-meta">${esc(calText)} · ${c.horsSaison ? "Hors saison" : "Saison de chauffe"}</div>
            </div>
            <span class="pill ${c.calendarActive ? "pill-ok" : "pill-neutral"}">${c.calendarActive ? "Actif" : "Veille"}</span>
          </div>

          <div class="status-row">
            <div class="status-info">
              <div class="status-name">🪟 Fenêtres, sondes & Éco</div>
              <div class="status-meta">Éco régulé : ${c.regulateEco ? "Oui" : "Non"} · ${active.rooms.filter((r) => r.windowOpen).length} fenêtre(s) ouverte(s)</div>
            </div>
            <span class="pill ${active.alerts.length ? "pill-warn" : "pill-ok"}">${active.alerts.length ? `${active.alerts.length} alerte(s)` : "RAS"}</span>
          </div>
        </div>
      </section>`;

    // 5. Grille des radiateurs / pièces
    const roomsHtml = `
      <section class="section">
        <div class="section-head">
          <h2>Radiateurs · ${esc(active.name)}</h2>
          <span class="section-meta">${active.heatingCount} en chauffe sur ${active.rooms.length}</span>
        </div>
        <div class="rooms-grid">
          ${active.rooms
            .map((r) => {
              const tNum = Number(r.targetTemp);
              const canStep = Number.isFinite(tNum);
              const flags = [];
              if (r.windowOpen) flags.push('<span class="mini-badge warn">🪟 Fenêtre ouverte</span>');
              if (r.sensorKo) flags.push('<span class="mini-badge err">🔋 Sonde KO</span>');
              if (r.overheat) flags.push('<span class="mini-badge err">🔥 Surchauffe</span>');
              if (r.unstableDetector) flags.push('<span class="mini-badge warn">📶 Détecteur instable</span>');
              if (r.unsupportedOrder) {
                flags.push(`<span class="mini-badge warn">⚠️ ${esc(PRESET_LABEL[r.unsupportedOrder] || r.unsupportedOrder)} → Confort</span>`);
              }
              if (r.lowBattery) flags.push('<span class="mini-badge warn">🪫 Pile faible</span>');
              if (!r.followCentral) flags.push('<span class="mini-badge info">✋ Manuel</span>');

              return `
              <article class="card room-card ${r.hvacAction === "heating" ? "heating-glow" : ""}">
                <div class="room-head">
                  <div>
                    <div class="room-name">${esc(r.name)}</div>
                    <div class="room-sub">
                      <span class="order-chip order-${esc(r.order)}">${esc(r.orderLabel)}</span>
                      ${r.motif ? `<span class="motif-txt">${esc(motifLabel(r.motif))}</span>` : ""}
                    </div>
                  </div>
                  <div class="room-temp-col">
                    <div class="room-temp">${esc(fmtTemp(r.currentTemp))}</div>
                    <div class="room-action ${r.hvacAction === "heating" ? "act-heat" : ""}">${r.hvacAction === "heating" ? "🔥 Chauffe" : r.hvacAction === "off" ? "Arrêt" : "Veille"}</div>
                  </div>
                </div>

                ${flags.length ? `<div class="flags">${flags.join("")}</div>` : ""}

                <div class="room-metrics">
                  <div class="stepper small">
                    <button class="step-btn" data-action="temp" data-entity="${esc(r.id)}" data-delta="-0.5" ${canStep ? "" : "disabled"}>−</button>
                    <span class="target-temp">${esc(fmtTemp(r.targetTemp))}</span>
                    <button class="step-btn" data-action="temp" data-entity="${esc(r.id)}" data-delta="0.5" ${canStep ? "" : "disabled"}>+</button>
                  </div>
                  <div class="room-stats">
                    <span title="Temps de chauffe ${esc(PERIOD_KPI)}">⏱ ${esc(fmtP(pv(r.heatDay, hm && hm.roomHeatById[r.id]), fmtDuration))}</span>
                    <span title="Consommation ${esc(PERIOD_KPI)}">⚡ ${esc(fmtP(pv(r.kwhDay, hm && hm.roomKwhById[r.id]), fmtKwh))}</span>
                  </div>
                </div>

                <div class="room-presets">
                  ${PRESETS.map(
                    (p) => `<button class="tiny-pill ${r.preset === p.id ? "selected" : ""}" data-action="preset" data-entity="${esc(r.id)}" data-value="${p.id}">${esc(p.short)}</button>`
                  ).join("")}
                  ${!r.followCentral ? `<button class="tiny-pill auto-btn" data-action="hvac" data-entity="${esc(r.id)}" data-value="auto" title="Suivre le central">Auto</button>` : ""}
                </div>
              </article>`;
            })
            .join("")}
        </div>
      </section>`;

    // 6. Graphiques / répartitions (par_radiateur & par_batiment)
    const roomKwhEntries = active.stats.kwhByRoom
      ? Object.entries(active.stats.kwhByRoom)
      : active.rooms.filter((r) => r.kwhDay !== null).map((r) => [r.name, r.kwhDay]);
    const roomHeatEntries = active.stats.heatByRoom
      ? Object.entries(active.stats.heatByRoom)
      : active.rooms.filter((r) => r.heatDay !== null).map((r) => [r.name, r.heatDay]);
    const bldKwhEntries = global.kwhByBuilding
      ? Object.entries(global.kwhByBuilding)
      : buildings.length > 1
        ? buildings.filter((b) => b.stats.kwhDay !== null).map((b) => [b.name, b.stats.kwhDay])
        : [];
    const bldHeatEntries = global.heatByBuilding
      ? Object.entries(global.heatByBuilding)
      : buildings.length > 1
        ? buildings.filter((b) => b.stats.heatDay !== null).map((b) => [b.name, b.stats.heatDay])
        : [];

    const charts = [
      renderBars(`Consommation du jour par pièce · ${active.name}`, "⚡", roomKwhEntries, fmtKwh, "fill-energy"),
      renderBars(`Temps de chauffe du jour par pièce · ${active.name}`, "⏱", roomHeatEntries, fmtDuration, "fill-heat"),
      renderBars("Consommation du jour par bâtiment", "🏠", bldKwhEntries, fmtKwh, "fill-bld"),
      renderBars("Temps de chauffe du jour par bâtiment", "🔥", bldHeatEntries, fmtDuration, "fill-heat"),
    ].filter(Boolean);

    const cPeriod = opts.chartPeriod || period;
    const periodBtns = '<div class="seg" role="tablist" aria-label="Période de la répartition">' + CHART_PERIODS.map((p) => '<button class="seg-btn' + (p.id === cPeriod ? " active" : "") + '" data-chart-period="' + p.id + '">' + p.label + "</button>").join("") + "</div>";
    const PLABEL = { day: "du jour", week: "des 7 derniers jours", month: "des 30 derniers jours", year: "des 12 derniers mois", years: "par année" }[cPeriod];
    let chartBlocks = charts;
    const h = opts.chartHistory || opts.history;
    let note = "";
    if (cPeriod !== "day" || (h && h.model && !h.model.empty)) {
      if (!h || (h.loading && !h.model)) {
        chartBlocks = ['<div class="card chart-card chart-wide"><div class="empty-mini">Chargement des statistiques…</div></div>'];
      } else if (h.error) {
        chartBlocks = ['<div class="card chart-card chart-wide"><div class="empty-mini">Statistiques indisponibles (' + esc(h.error) + ")</div></div>"];
      } else if (!h.model || h.model.empty) {
        chartBlocks = ['<div class="card chart-card chart-wide hist-empty"><div class="empty-ico">📊</div><div><b>Pas encore de statistiques pour cette période</b><br><span class="muted">Home Assistant calcule les statistiques longue durée chaque heure à partir des capteurs de consommation et de temps de chauffe. Revenez un peu plus tard.</span></div></div>'];
      } else {
        let m = h.model;
        let range = h.range;
        let yearsHtml = "";
        let PL = PLABEL;
        if (cPeriod === "years") {
          const years = buildYears(data, active, h.result, range);
          const sel = years.some((y) => y.year === opts.chartYear) ? opts.chartYear : years.length ? years[0].year : null;
          yearsHtml = years.length ? renderYears(years, sel, fmtKwh, fmtDuration) : "";
          if (sel !== null) {
            range = yearRange(sel);
            m = buildHistory(data, active, h.result, range);
            PL = "en " + sel;
          }
        }
        chartBlocks = [yearsHtml,
          cPeriod === "years" ? "" : renderTimeline("Consommation " + PL + " · " + active.name, "📈", range, m.timeline && m.timeline.series, fmtKwh, "fill-energy"),
          renderBars("Consommation " + PL + " par pièce · " + active.name, "⚡", m.roomKwh, fmtKwh, "fill-energy"),
          renderBars("Temps de chauffe " + PL + " par pièce · " + active.name, "⏱", m.roomHeat, fmtDuration, "fill-heat"),
          m.bldKwh.length > 1 || buildings.length > 1 ? renderBars("Consommation " + PL + " par bâtiment", "🏠", m.bldKwh, fmtKwh, "fill-bld") : "",
          m.bldHeat.length > 1 ? renderBars("Temps de chauffe " + PL + " par bâtiment", "🔥", m.bldHeat, fmtDuration, "fill-heat") : "",
        ].filter(Boolean);
        if (cPeriod === "day") chartBlocks = chartBlocks.concat(charts.slice(1).filter((c) => c.includes("Temps de chauffe du jour par pièce") && !m.roomHeat.length));
      }
    }
    if (!chartBlocks.length) chartBlocks = ['<div class="card chart-card chart-wide"><div class="empty-mini">Aucune donnée de consommation pour le moment.</div></div>'];
    const chartsHtml = '<section class="section"><div class="section-head"><h2>Répartition & Historique</h2>' + periodBtns + "</div>" + note + '<div class="charts-grid">' + chartBlocks.join("") + "</div></section>";
    const extraHtml = active
      ? renderTemperatures(active, opts.series, opts) +
        renderConsoTable(active, { kwh: (r) => pv(r.kwhDay, hm && hm.roomKwhById[r.id]), heat: (r) => pv(r.heatDay, hm && hm.roomHeatById[r.id]) }, PERIOD_KPI) +
        renderPowerCards(active, opts.series) +
        renderSondes(active)
      : "";
    const logHtml = renderLog(data, opts.log, opts.logFilter || "all", opts.logLimit || 15);

    return `
      <div class="shell">
        <header class="topbar">
          <div class="topbar-left">
            ${narrow ? '<button class="menu-btn" data-action="menu" aria-label="Menu">☰</button>' : ""}
            <div class="brand">
              <span class="brand-icon">🔥</span>
              <div>
                <h1>${esc(title)}</h1>
                <p class="sub">Chauffage Électrique Fil Pilote FR · ${buildings.length} bâtiment${buildings.length > 1 ? "s" : ""}</p>
              </div>
            </div>
          </div>
          <div class="topbar-right">
            <span class="live-pill ${global.totalHeating > 0 ? "live-heat" : ""}">
              <span class="live-dot"></span>
              ${global.totalHeating > 0 ? `${global.totalHeating} en chauffe` : "En veille"}
            </span>
          </div>
        </header>

        ${periodBarHtml}
        ${kpiHtml}
        ${alertsHtml}
        ${tabsHtml}
        ${buildingHeroHtml}
        ${roomsHtml}
        ${extraHtml}
        ${chartsHtml}
        ${logHtml}
      </div>`;
  }

  const PANEL_CSS = `
    .period-bar { position: sticky; top: 0; z-index: 3; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 0 0 14px; padding: 10px 14px; border-radius: 16px; background: var(--card-background-color, #fff); box-shadow: 0 1px 3px rgba(0,0,0,0.12); }
    .period-lbl { font-weight: 700; font-size: 14px; }
    .seg-main .seg-btn { font-size: 14px; padding: 8px 16px; }
    .lc { width: 100%; height: auto; display: block; }
    .lc-grid { stroke: var(--divider-color, rgba(128,128,128,0.25)); stroke-width: 1; }
    .lc-ax { fill: var(--secondary-text-color, #64748b); font-size: 11px; }
    .lc-line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
    .lc-sp { fill: none; stroke-width: 1.4; stroke-dasharray: 5 4; opacity: 0.75; }
    .lc-band { opacity: 0.13; stroke: none; }
    .lc-legend { display: flex; flex-wrap: wrap; gap: 6px 12px; margin-top: 8px; align-items: center; }
    .lc-key { display: inline-flex; align-items: center; gap: 6px; border: 0; background: transparent; color: inherit; font: inherit; font-size: 13px; cursor: pointer; padding: 3px 4px; border-radius: 8px; }
    .lc-key.off { opacity: 0.38; text-decoration: line-through; }
    .lc-dot { width: 14px; height: 4px; border-radius: 2px; display: inline-block; }
    .lc-note { font-size: 12px; color: var(--secondary-text-color, #64748b); }
    .seg-sm .seg-btn { font-size: 12.5px; padding: 5px 11px; }
    .seg-btn[disabled] { opacity: 0.4; cursor: default; }
    .ct-legend { font-size: 12.5px; color: var(--secondary-text-color, #64748b); padding: 10px 0 4px; }
    .ct-list, .sd-list { list-style: none; margin: 0; padding: 0; }
    .ct-row, .sd-row { display: flex; align-items: center; gap: 10px; padding: 11px 0; border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.18)); }
    .ct-row:last-child, .sd-row:last-child { border-bottom: 0; }
    .ct-ico { width: 22px; text-align: center; color: #f59e0b; font-weight: 700; }
    .ct-name, .sd-main { flex: 1; min-width: 0; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ct-pill { font-size: 12.5px; padding: 3px 9px; border-radius: 999px; background: var(--secondary-background-color, rgba(128,128,128,0.14)); white-space: nowrap; }
    .ct-kwh { font-weight: 700; white-space: nowrap; min-width: 86px; text-align: right; }
    .ct-total { font-weight: 800; }
    .ct-total .ct-name, .ct-total .ct-kwh { font-weight: 800; }
    .sd-id { font-size: 11.5px; color: var(--secondary-text-color, #64748b); font-weight: 400; overflow: hidden; text-overflow: ellipsis; }
    .sd-val { font-weight: 700; white-space: nowrap; }
    .sd-hum { color: #0ea5e9; font-weight: 600; white-space: nowrap; }
    .sd-bat { font-size: 12.5px; white-space: nowrap; }
    .sd-bat.low { color: #ef4444; font-weight: 700; }
    .sd-ko { color: #ef4444; font-weight: 700; font-size: 12.5px; white-space: nowrap; }
    .sd-row.ko { background: rgba(239, 68, 68, 0.08); margin: 0 -16px; padding-left: 16px; padding-right: 16px; }
    .pw-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
    .pw-card { padding: 12px 14px 8px; }
    .pw-title { font-weight: 600; font-size: 13.5px; }
    .pw-val { font-size: 22px; font-weight: 800; margin: 2px 0 4px; }
    .spark { width: 100%; height: 44px; display: block; }
    .spark-fill { fill: rgba(34, 197, 94, 0.18); stroke: none; }
    .spark-line { fill: none; stroke: #22c55e; stroke-width: 1.8; }
    @media (max-width: 600px) { .pw-grid { grid-template-columns: 1fr 1fr; gap: 10px; } .ct-kwh { min-width: 72px; } .sd-id { display: none; } }
    .year-list { display: flex; flex-direction: column; gap: 6px; }
    .year-row { display: grid; grid-template-columns: 52px 1fr auto; align-items: center; gap: 10px; width: 100%; border: 1px solid transparent; background: transparent; color: inherit; font: inherit; padding: 8px 10px; border-radius: 12px; cursor: pointer; text-align: left; }
    .year-row:hover { background: var(--secondary-background-color, rgba(128,128,128,0.10)); }
    .year-row.active { border-color: var(--primary-color, #0284c7); background: rgba(2,132,199,0.08); }
    .year-lbl { font-weight: 700; }
    .year-row .bar-track { display: block; }
    .year-row .bar-fill { display: block; height: 100%; }
    .year-val { font-weight: 700; text-align: right; white-space: nowrap; }
    .year-val small { display: block; font-weight: 500; font-size: 11.5px; color: var(--secondary-text-color, #64748b); }
    .seg { display: inline-flex; flex-wrap: wrap; padding: 3px; gap: 2px; border-radius: 999px; background: var(--secondary-background-color, rgba(128,128,128,0.14)); }
    .seg-btn { border: 0; background: transparent; color: var(--secondary-text-color, #64748b); font: inherit; font-size: 13px; font-weight: 600; padding: 6px 12px; border-radius: 999px; cursor: pointer; }
    .seg-btn.active { background: var(--card-background-color, #fff); color: var(--primary-color, #0284c7); box-shadow: 0 1px 3px rgba(0,0,0,0.18); }
    .chart-wide { grid-column: 1 / -1; }
    .tl { display: flex; align-items: flex-end; gap: 3px; height: 160px; padding-top: 8px; }
    .tl-col { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; height: 100%; }
    .tl-bar-wrap { flex: 1; width: 100%; display: flex; align-items: flex-end; }
    .tl-bar { width: 100%; border-radius: 4px 4px 1px 1px; min-height: 0; }
    .tl-lbl { font-size: 10.5px; color: var(--secondary-text-color, #64748b); height: 16px; line-height: 16px; white-space: nowrap; }
    .tl-total { float: right; font-weight: 700; color: var(--primary-color, #0284c7); }
    .hist-empty { display: flex; gap: 14px; align-items: center; line-height: 1.45; }
    .empty-ico { font-size: 30px; }
    .muted { color: var(--secondary-text-color, #64748b); font-size: 13px; }
    .empty-mini { color: var(--secondary-text-color, #64748b); font-size: 14px; padding: 10px 2px; }
    .log-filter { font: inherit; font-size: 13px; padding: 7px 10px; border-radius: 10px; border: 1px solid var(--divider-color, rgba(128,128,128,0.3)); background: var(--card-background-color, #fff); color: var(--primary-text-color, #1a202c); max-width: 60%; }
    .log-card { padding: 4px 16px; }
    .log-list { list-style: none; margin: 0; padding: 0; }
    .log-item { display: flex; gap: 12px; align-items: flex-start; padding: 11px 0; border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.18)); }
    .log-item:last-child { border-bottom: 0; }
    .log-ico { width: 30px; height: 30px; flex-shrink: 0; display: grid; place-items: center; border-radius: 50%; background: var(--secondary-background-color, rgba(128,128,128,0.14)); font-size: 15px; }
    .log-main { flex: 1; min-width: 0; }
    .log-text { font-weight: 600; font-size: 14px; }
    .log-where { color: var(--secondary-text-color, #64748b); font-size: 12.5px; margin-top: 2px; }
    .log-time { color: var(--secondary-text-color, #64748b); font-size: 12px; white-space: nowrap; }
    .more-btn { display: block; margin: 6px auto 12px; border: 1px solid var(--divider-color, rgba(128,128,128,0.3)); background: transparent; color: var(--primary-color, #0284c7); font: inherit; font-weight: 600; padding: 8px 18px; border-radius: 999px; cursor: pointer; }
    @media (max-width: 600px) { .section-head { flex-wrap: wrap; } .seg { width: 100%; } .seg-btn, .seg-main .seg-btn { flex: 1; padding: 8px 2px; font-size: 13px; } .period-bar { padding: 8px 10px; gap: 6px; } .log-filter { max-width: 100%; width: 100%; } .tl { height: 130px; } }
    :host {
      display: block;
      min-height: 100vh;
      box-sizing: border-box;
      background: var(--primary-background-color, #f4f6f9);
      color: var(--primary-text-color, #1a202c);
      font-family: var(--paper-font-body1_-_font-family, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif);
      -webkit-font-smoothing: antialiased;
    }
    *, *::before, *::after { box-sizing: border-box; }
    .shell {
      max-width: 1360px;
      margin: 0 auto;
      padding: 20px 24px 48px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .topbar-left { display: flex; align-items: center; gap: 12px; }
    .menu-btn {
      border: 1px solid var(--divider-color, rgba(128,128,128,0.22));
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color, #1a202c);
      border-radius: 10px;
      width: 40px; height: 40px;
      font-size: 20px; cursor: pointer;
    }
    .brand { display: flex; align-items: center; gap: 12px; }
    .brand-icon {
      width: 44px; height: 44px; border-radius: 14px;
      background: linear-gradient(135deg, #ff7043, #ef5350);
      display: grid; place-items: center; font-size: 22px;
      box-shadow: 0 6px 16px rgba(239, 83, 80, 0.25);
    }
    h1 { margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }
    h2 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: -0.01em; }
    .sub { margin: 2px 0 0; font-size: 12.5px; color: var(--secondary-text-color, #64748b); }
    .live-pill {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 600;
      background: var(--card-background-color, #fff);
      border: 1px solid var(--divider-color, rgba(128,128,128,0.2));
    }
    .live-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--success-color, #22c55e); }
    .live-heat { border-color: rgba(239, 83, 80, 0.45); color: #ef5350; }
    .live-heat .live-dot { background: #ef5350; box-shadow: 0 0 8px #ef5350; }

    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
    }
    .kpi, .card {
      background: var(--card-background-color, #ffffff);
      border: 1px solid var(--divider-color, rgba(128, 128, 128, 0.18));
      border-radius: 16px;
      padding: 16px 18px;
      box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(15, 23, 42, 0.04));
    }
    .kpi-label { font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--secondary-text-color, #64748b); }
    .kpi-value { font-size: 26px; font-weight: 800; margin: 6px 0 2px; letter-spacing: -0.02em; }
    .kpi-dim { font-size: 16px; font-weight: 500; color: var(--secondary-text-color, #64748b); }
    .kpi-sub { font-size: 12px; color: var(--secondary-text-color, #64748b); }
    .kpi-heat { border-left: 4px solid #ef5350; }
    .kpi-alert { border-left: 4px solid var(--warning-color, #f59e0b); }
    .kpi-ok { border-left: 4px solid var(--success-color, #22c55e); }

    .alerts-stack { display: flex; flex-direction: column; gap: 8px; }
    .alert-banner {
      display: flex; align-items: flex-start; gap: 12px;
      padding: 12px 16px; border-radius: 12px; border: 1px solid transparent;
    }
    .sev-warn { background: rgba(245, 158, 11, 0.13); border-color: rgba(245, 158, 11, 0.35); }
    .sev-error { background: rgba(239, 68, 68, 0.13); border-color: rgba(239, 68, 68, 0.35); }
    .alert-ico { font-size: 18px; line-height: 1.2; }
    .alert-title { font-size: 13.5px; font-weight: 700; }
    .alert-bld { font-weight: 500; color: var(--secondary-text-color, #64748b); }
    .alert-detail { font-size: 12.5px; color: var(--secondary-text-color, #64748b); margin-top: 2px; }

    .tabs { display: flex; gap: 8px; flex-wrap: wrap; }
    .tab {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 9px 16px; border-radius: 999px; cursor: pointer;
      font-size: 13.5px; font-weight: 600;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color, #1a202c);
      border: 1px solid var(--divider-color, rgba(128,128,128,0.22));
      transition: all 0.15s ease;
    }
    .tab.active {
      background: var(--primary-color, #03a9f4);
      color: #fff; border-color: transparent;
      box-shadow: 0 4px 12px rgba(3, 169, 244, 0.28);
    }
    .tab.active .tab-count { background: rgba(255,255,255,0.22); color: #fff; }
    .tab-count {
      font-size: 11.5px; padding: 2px 7px; border-radius: 999px;
      background: var(--secondary-background-color, rgba(128,128,128,0.14));
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; }
    .dot-heat { background: #ef5350; }
    .dot-vac { background: #f59e0b; }
    .dot-idle { background: #22c55e; }

    .hero-grid {
      display: grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 16px;
    }
    .heating-glow {
      border-color: rgba(239, 83, 80, 0.45);
      box-shadow: 0 4px 18px rgba(239, 83, 80, 0.10);
    }
    .central-top {
      display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap;
    }
    .eyebrow { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--secondary-text-color, #64748b); }
    .central-temps { display: flex; align-items: center; gap: 12px; margin-top: 8px; flex-wrap: wrap; }
    .big-temp { font-size: 32px; font-weight: 800; letter-spacing: -0.03em; }
    .arrow { font-size: 18px; color: var(--secondary-text-color, #94a3b8); }
    .stepper {
      display: inline-flex; align-items: center; gap: 8px;
      background: var(--secondary-background-color, rgba(128,128,128,0.1));
      padding: 4px 8px; border-radius: 12px;
    }
    .stepper.small { padding: 3px 6px; gap: 6px; }
    .step-btn {
      width: 28px; height: 28px; border-radius: 8px; border: none; cursor: pointer;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color, #1a202c);
      font-size: 16px; font-weight: 700; line-height: 1;
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }
    .step-btn:disabled { opacity: 0.4; cursor: default; }
    .target-temp { font-size: 15px; font-weight: 700; min-width: 56px; text-align: center; }

    .status-badges { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
    .pill {
      display: inline-flex; align-items: center; gap: 4px;
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
    }
    .pill-neutral { background: var(--secondary-background-color, rgba(128,128,128,0.14)); }
    .pill-heat { background: rgba(239, 68, 68, 0.16); color: #ef5350; }
    .pill-ok { background: rgba(34, 197, 94, 0.16); color: #16a34a; }
    .pill-warn { background: rgba(245, 158, 11, 0.18); color: #d97706; }
    .pill-vac { background: rgba(245, 158, 11, 0.22); color: #d97706; }
    .pill-motif { background: rgba(59, 130, 246, 0.14); color: var(--primary-color, #0284c7); }

    .control-group { margin-top: 14px; }
    .ctrl-label { font-size: 11.5px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--secondary-text-color, #64748b); margin-bottom: 6px; }
    .pills { display: flex; gap: 6px; flex-wrap: wrap; }
    .ctrl-pill {
      border: 1px solid var(--divider-color, rgba(128,128,128,0.24));
      background: transparent; color: var(--primary-text-color, #1a202c);
      padding: 6px 12px; border-radius: 10px; font-size: 12.5px; font-weight: 600;
      cursor: pointer; transition: all 0.12s ease;
    }
    .ctrl-pill.selected {
      background: var(--primary-color, #03a9f4); color: #fff; border-color: transparent;
    }

    .card-title { font-size: 14px; font-weight: 700; margin-bottom: 12px; }
    .status-row {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 10px 0;
      border-top: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    }
    .status-row:first-of-type { border-top: none; padding-top: 2px; }
    .vac-row.vac-on {
      background: rgba(245, 158, 11, 0.10);
      margin: 0 -10px 4px; padding: 10px; border-radius: 12px; border-top: none;
    }
    .status-name { font-size: 13.5px; font-weight: 600; }
    .status-meta { font-size: 12px; color: var(--secondary-text-color, #64748b); margin-top: 2px; }

    .toggle {
      width: 46px; height: 26px; border-radius: 999px; border: none; padding: 3px;
      background: var(--divider-color, rgba(128,128,128,0.35));
      cursor: pointer; position: relative; transition: background 0.18s ease; flex-shrink: 0;
    }
    .toggle.on { background: #f59e0b; }
    .toggle .knob {
      display: block; width: 20px; height: 20px; border-radius: 50%; background: #fff;
      transition: transform 0.18s ease; box-shadow: 0 1px 3px rgba(0,0,0,0.25);
    }
    .toggle.on .knob { transform: translateX(20px); }

    .section { display: flex; flex-direction: column; gap: 12px; }
    .section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
    .section-meta { font-size: 12.5px; color: var(--secondary-text-color, #64748b); }

    .rooms-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(295px, 1fr));
      gap: 14px;
    }
    .room-card { display: flex; flex-direction: column; gap: 12px; padding: 15px 16px; }
    .room-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
    .room-name { font-size: 15.5px; font-weight: 700; }
    .room-sub { display: flex; align-items: center; gap: 6px; margin-top: 5px; flex-wrap: wrap; }
    .order-chip {
      font-size: 11.5px; font-weight: 700; padding: 2px 8px; border-radius: 6px;
      background: var(--secondary-background-color, rgba(128,128,128,0.16));
    }
    .order-comfort, .order-comfort_-1, .order-comfort_-2 { background: rgba(239, 83, 80, 0.16); color: #ef5350; }
    .order-eco { background: rgba(34, 197, 94, 0.16); color: #16a34a; }
    .order-frost_protection { background: rgba(56, 189, 248, 0.18); color: #0284c7; }
    .motif-txt { font-size: 11.5px; color: var(--secondary-text-color, #64748b); }
    .room-temp-col { text-align: right; flex-shrink: 0; }
    .room-temp { font-size: 21px; font-weight: 800; letter-spacing: -0.02em; white-space: nowrap; }
    .room-action { font-size: 11.5px; color: var(--secondary-text-color, #64748b); margin-top: 2px; }
    .act-heat { color: #ef5350; font-weight: 700; }

    .flags { display: flex; gap: 6px; flex-wrap: wrap; }
    .mini-badge { font-size: 11.5px; font-weight: 600; padding: 3px 8px; border-radius: 8px; }
    .mini-badge.warn { background: rgba(245, 158, 11, 0.16); color: #d97706; }
    .mini-badge.err { background: rgba(239, 68, 68, 0.16); color: #ef4444; }
    .mini-badge.info { background: rgba(59, 130, 246, 0.15); color: #0284c7; }

    .room-metrics { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
    .room-stats { display: flex; gap: 10px; font-size: 12px; color: var(--secondary-text-color, #64748b); font-weight: 600; }

    .room-presets { display: flex; gap: 4px; flex-wrap: wrap; }
    .tiny-pill {
      border: 1px solid var(--divider-color, rgba(128,128,128,0.22));
      background: transparent; color: var(--primary-text-color, #1a202c);
      padding: 4px 8px; border-radius: 8px; font-size: 11.5px; font-weight: 600; cursor: pointer;
    }
    .tiny-pill.selected { background: var(--primary-color, #03a9f4); color: #fff; border-color: transparent; }
    .tiny-pill.auto-btn { border-color: var(--primary-color, #03a9f4); color: var(--primary-color, #03a9f4); }

    .charts-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .bar-list { display: flex; flex-direction: column; gap: 10px; }
    .bar-head { display: flex; justify-content: space-between; font-size: 12.5px; margin-bottom: 4px; }
    .bar-label { font-weight: 600; }
    .bar-val { color: var(--secondary-text-color, #64748b); font-weight: 600; }
    .bar-track { height: 8px; border-radius: 999px; background: var(--secondary-background-color, rgba(128,128,128,0.16)); overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 999px; }
    .fill-energy { background: linear-gradient(90deg, #38bdf8, #0284c7); }
    .fill-heat { background: linear-gradient(90deg, #fb923c, #ef4444); }
    .fill-bld { background: linear-gradient(90deg, #a78bfa, #6366f1); }

    .empty-state { text-align: center; padding: 36px 20px; }

    @media (max-width: 960px) {
      .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .hero-grid { grid-template-columns: 1fr; }
      .charts-grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 520px) {
      .shell { padding: 14px 12px 32px; gap: 14px; }
      .kpi { padding: 12px 14px; }
      .kpi-value { font-size: 21px; }
      .big-temp { font-size: 26px; }
      .rooms-grid { grid-template-columns: 1fr; }
    }
  `;

  class ElectricHeaterPanel extends HTMLElement {
    constructor() {
      super();
      this._hass = null;
      this._narrow = false;
      this._panel = null;
      this._activeBuildingId = null;
      this._lastSig = "";
      this._period = "day";
      this._chartPeriod = "day";
      this._chartYear = null;
      this._series = {};
      this._tempHidden = [];
      this._tempKind = "temperature";
      this._hists = {};
      this._hist = null;
      this._log = null;
      this._logFilter = "all";
      this._logLimit = 15;
      this.attachShadow({ mode: "open" });
      this._styleEl = document.createElement("style");
      this._styleEl.textContent = PANEL_CSS;
      this._rootEl = document.createElement("div");
      this.shadowRoot.append(this._styleEl, this._rootEl);
      this._rootEl.addEventListener("click", (ev) => this._onClick(ev));
      this._rootEl.addEventListener("change", (ev) => this._onChange(ev));
    }

    set hass(value) {
      this._hass = value;
      this._render();
    }

    set narrow(value) {
      this._narrow = Boolean(value);
      this._render(true);
    }

    set panel(value) {
      this._panel = value;
      this._render(true);
    }

    _onClick(ev) {
      const btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
      if (!btn) return;
      if (btn.dataset.tempRoom) {
        const id = btn.dataset.tempRoom;
        this._tempHidden = this._tempHidden.includes(id) ? this._tempHidden.filter((x) => x !== id) : this._tempHidden.concat([id]);
        this._render(true);
        return;
      }
      if (btn.dataset.tempKind) {
        this._tempKind = btn.dataset.tempKind;
        this._render(true);
        return;
      }
      if (btn.dataset.chartYear) {
        this._chartYear = Number(btn.dataset.chartYear);
        this._render(true);
        return;
      }
      if (btn.dataset.chartPeriod) {
        this._chartPeriod = btn.dataset.chartPeriod;
        this._render(true);
        return;
      }
      if (btn.dataset.period) {
        this._period = btn.dataset.period;
        this._chartPeriod = btn.dataset.period;
        this._render(true);
        return;
      }
      if (btn.dataset.action === "logmore") {
        this._logLimit += 20;
        this._render(true);
        return;
      }
      const tab = btn.dataset.tab;
      if (tab) {
        this._activeBuildingId = tab;
        this._render(true);
        return;
      }
      const action = btn.dataset.action;
      if (action === "menu") {
        this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
        return;
      }
      if (!this._hass || !this._hass.callService) return;
      const eid = btn.dataset.entity;
      if (!eid) return;

      if (action === "hvac") {
        this._hass.callService("climate", "set_hvac_mode", { entity_id: eid, hvac_mode: btn.dataset.value });
      } else if (action === "preset") {
        this._hass.callService("climate", "set_preset_mode", { entity_id: eid, preset_mode: btn.dataset.value });
      } else if (action === "temp") {
        const st = this._hass.states && this._hass.states[eid];
        const cur = Number(st?.attributes?.temperature ?? st?.attributes?.consigne);
        const delta = Number(btn.dataset.delta);
        if (Number.isFinite(cur) && Number.isFinite(delta)) {
          const next = Math.round((cur + delta) * 10) / 10;
          this._hass.callService("climate", "set_temperature", { entity_id: eid, temperature: next });
        }
      } else if (action === "vacation") {
        const isOn = btn.dataset.on === "1";
        this._hass.callService("switch", isOn ? "turn_off" : "turn_on", { entity_id: eid });
      }
    }

    _onChange(ev) {
      const t = ev.target;
      if (t && t.dataset && t.dataset.action === "logfilter") {
        this._logFilter = t.value || "all";
        this._logLimit = 15;
        this._render(true);
      }
    }

    /** Statistiques longue durée (recorder) pour la période choisie, rafraîchies toutes les 5 min. */
    _ensureHistory(data, period = this._period) {
      if (!this._hass || typeof this._hass.callWS !== "function") return;
      const ids = statIdsFor(data);
      if (!ids.length) return;
      const key = period + "|" + ids.join(",");
      const now = Date.now();
      const cur = this._hists[period];
      if (cur && cur.key === key && (cur.loading || now - cur.at < 300000)) return;
      const range = periodRange(period, new Date(now));
      const prev = cur && cur.key === key ? cur : null;
      const hist = { key, at: now, loading: true, range, result: prev ? prev.result : null, error: null };
      this._hists[period] = hist;
      if (period === this._period) this._hist = hist;
      this._hass
        .callWS({
          type: "recorder/statistics_during_period",
          start_time: range.start.toISOString(),
          end_time: range.end.toISOString(),
          statistic_ids: ids,
          period: range.statPeriod,
          types: ["change"],
          units: { energy: "kWh" },
        })
        .then((res) => { hist.result = res || {}; })
        .catch((err) => { hist.error = wsError(err); })
        .finally(() => { hist.loading = false; hist.at = Date.now(); if (this._hists[period] === hist) this._render(true); });
    }

    /** Courbes températures / humidité / puissance (statistiques mean/min/max) + consigne (historique, 24 h). */
    _ensureSeries(data) {
      if (!this._hass || typeof this._hass.callWS !== "function") return;
      const ids = seriesIdsFor(data);
      if (!ids.length) return;
      const period = this._period;
      const key = period + "|" + ids.join(",");
      const now = Date.now();
      const cur = this._series[period];
      if (cur && cur.key === key && (cur.loading || now - cur.at < 300000)) return;
      const range = seriesRange(period, new Date(now));
      const view = { key, at: now, loading: true, range, result: cur && cur.key === key ? cur.result : null, setpoints: cur ? cur.setpoints : null, error: null };
      this._series[period] = view;
      const roomIds = data.buildings.flatMap((b) => b.rooms.map((r) => r.id));
      const jobs = [
        this._hass.callWS({ type: "recorder/statistics_during_period", start_time: range.start.toISOString(), end_time: range.end.toISOString(), statistic_ids: ids, period: range.statPeriod, types: ["mean", "min", "max"] })
          .then((res) => { view.result = res || {}; }),
      ];
      if (period === "day" && roomIds.length) {
        jobs.push(
          this._hass.callWS({ type: "history/history_during_period", start_time: range.start.toISOString(), end_time: range.end.toISOString(), entity_ids: roomIds, minimal_response: false, no_attributes: false, significant_changes_only: false })
            .then((res) => { view.setpoints = res || {}; })
            .catch(() => { view.setpoints = {}; })
        );
      }
      Promise.all(jobs)
        .catch((err) => { view.error = wsError(err); })
        .finally(() => { view.loading = false; view.at = Date.now(); if (this._series[period] === view) this._render(true); });
    }

    /** Journal d'activité (logbook) des entités de l'intégration sur 7 jours, rafraîchi chaque minute. */
    _ensureLog(data) {
      if (!this._hass || typeof this._hass.callWS !== "function") return;
      const ids = logIdsFor(data);
      if (!ids.length) return;
      const key = ids.join(",");
      const now = Date.now();
      if (this._log && this._log.key === key && (this._log.loading || now - this._log.at < 60000)) return;
      const log = { key, at: now, loading: true, entries: this._log ? this._log.entries : [], error: null };
      this._log = log;
      this._hass
        .callWS({
          type: "logbook/get_events",
          start_time: new Date(now - 7 * 86400000).toISOString(),
          end_time: new Date(now).toISOString(),
          entity_ids: ids,
        })
        .then((res) => { log.entries = Array.isArray(res) ? res : []; })
        .catch((err) => { log.error = wsError(err); })
        .finally(() => { log.loading = false; log.at = Date.now(); if (this._log === log) this._render(true); });
    }

    _render(force = false) {
      if (!this._hass) return;
      const data = discoverPanelData(this._hass);
      if (!this._activeBuildingId && data.buildings.length) {
        this._activeBuildingId = data.buildings[0].id;
      }
      this._ensureHistory(data, this._period);
      if (this._chartPeriod !== this._period) this._ensureHistory(data, this._chartPeriod);
      this._ensureLog(data);
      this._ensureSeries(data);
      const title = (this._panel && this._panel.title) || "Chauffage";
      const active = data.buildings.find((b) => b.id === this._activeBuildingId) || data.buildings[0];
      const toView = (h) => (h ? { loading: h.loading, error: h.error, range: h.range, result: h.result, model: h.result && active ? buildHistory(data, active, h.result, h.range) : null } : null);
      const history = toView(this._hists[this._period]);
      const chartHistory = this._chartPeriod === this._period ? history : toView(this._hists[this._chartPeriod]);
      const html = renderPanelHtml(data, this._activeBuildingId, {
        narrow: this._narrow, title, period: this._period, history, chartPeriod: this._chartPeriod, chartHistory, chartYear: this._chartYear, series: this._series[this._period] || null, tempHidden: this._tempHidden, tempKind: this._tempKind,
        log: this._log, logFilter: this._logFilter, logLimit: this._logLimit,
      });
      if (!force && html === this._lastSig) return;
      this._lastSig = html;
      this._rootEl.innerHTML = html;
    }
  }

  // Exports pour les tests unitaires Node (sans dépendance)
  ElectricHeaterPanel.discoverPanelData = discoverPanelData;
  ElectricHeaterPanel.renderPanelHtml = renderPanelHtml;
  ElectricHeaterPanel.fmtDuration = fmtDuration;
  ElectricHeaterPanel.motifLabel = motifLabel;
  ElectricHeaterPanel.periodRange = periodRange;
  ElectricHeaterPanel.aggregateStat = aggregateStat;
  ElectricHeaterPanel.buildHistory = buildHistory;
  ElectricHeaterPanel.buildYears = buildYears;
  ElectricHeaterPanel.buildingEnergy = buildingEnergy;
  ElectricHeaterPanel.statIdsFor = statIdsFor;
  ElectricHeaterPanel.logIdsFor = logIdsFor;
  ElectricHeaterPanel.renderLog = renderLog;
  ElectricHeaterPanel.wsError = wsError;
  ElectricHeaterPanel.seriesRange = seriesRange;
  ElectricHeaterPanel.seriesIdsFor = seriesIdsFor;
  ElectricHeaterPanel.buildSeries = buildSeries;
  ElectricHeaterPanel.setpointPoints = setpointPoints;
  ElectricHeaterPanel.renderTemperatures = renderTemperatures;
  ElectricHeaterPanel.renderSondes = renderSondes;
  ElectricHeaterPanel.renderConsoTable = renderConsoTable;
  ElectricHeaterPanel.renderPowerCards = renderPowerCards;

  if (!customElements.get("electric-heater-panel")) {
    customElements.define("electric-heater-panel", ElectricHeaterPanel);
  }
})();
