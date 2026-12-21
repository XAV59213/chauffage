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
    const globalEnergyTotal = findGlobal("global_conso_totale");
    const globalHeatDay = findGlobal("global_temps_chauffe_jour");
    const globalHeatTotal = findGlobal("global_temps_chauffe_total");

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
      const energyTotal = findOwn("conso_compteurs") || findOwn("maison_conso_totale");
      const heatDay = findOwn("maison_temps_chauffe_jour");
      const heatTotal = findOwn("maison_temps_chauffe_total");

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
          const rHeatDay = numState(rfind("temps_chauffe_jour"));
          const rKwhDay = numState(rfind("conso_compteur_jour")) ?? numState(rfind("conso_jour"));
          // Pile de la sonde ou détecteur si présente dans le même appareil ou les états
          const sensorId = rattrs.temperature_sensor;
          let lowBattery = false;
          if (sensorId && states[sensorId] && typeof states[sensorId].attributes?.battery === "number") {
            lowBattery = states[sensorId].attributes.battery <= 20;
          }
          return {
            id: rid,
            name: cleanRoomName(rst, rid),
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

  function renderPanelHtml(data, activeBuildingId, { narrow = false, title = "Chauffage" } = {}) {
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
    const kpiHtml = `
      <section class="kpi-grid">
        <div class="kpi ${global.totalHeating > 0 ? "kpi-heat" : ""}">
          <div class="kpi-label">Pièces en chauffe</div>
          <div class="kpi-value">${global.totalHeating} <span class="kpi-dim">/ ${global.totalRooms}</span></div>
          <div class="kpi-sub">${global.totalHeating > 0 ? "Chauffage actif" : "Tout est à la consigne"}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Chauffe aujourd'hui</div>
          <div class="kpi-value">${esc(fmtDuration(global.heatDay))}</div>
          <div class="kpi-sub">Total : ${esc(fmtDuration(global.heatTotal))}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Conso aujourd'hui</div>
          <div class="kpi-value">${esc(fmtKwh(global.kwhDay))}</div>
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
                    <span title="Temps de chauffe du jour">⏱ ${esc(fmtDuration(r.heatDay))}</span>
                    <span title="Consommation du jour">⚡ ${esc(fmtKwh(r.kwhDay))}</span>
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

    const chartsHtml = charts.length
      ? `<section class="section"><div class="section-head"><h2>Répartition & Historique du jour</h2></div><div class="charts-grid">${charts.join("")}</div></section>`
      : "";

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

        ${kpiHtml}
        ${alertsHtml}
        ${tabsHtml}
        ${buildingHeroHtml}
        ${roomsHtml}
        ${chartsHtml}
      </div>`;
  }

  const PANEL_CSS = `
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
      this.attachShadow({ mode: "open" });
      this._styleEl = document.createElement("style");
      this._styleEl.textContent = PANEL_CSS;
      this._rootEl = document.createElement("div");
      this.shadowRoot.append(this._styleEl, this._rootEl);
      this._rootEl.addEventListener("click", (ev) => this._onClick(ev));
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

    _render(force = false) {
      if (!this._hass) return;
      const data = discoverPanelData(this._hass);
      if (!this._activeBuildingId && data.buildings.length) {
        this._activeBuildingId = data.buildings[0].id;
      }
      const title = (this._panel && this._panel.title) || "Chauffage";
      const html = renderPanelHtml(data, this._activeBuildingId, { narrow: this._narrow, title });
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

  if (!customElements.get("electric-heater-panel")) {
    customElements.define("electric-heater-panel", ElectricHeaterPanel);
  }
})();
