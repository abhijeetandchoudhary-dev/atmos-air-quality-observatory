/**
 * ATMOS — Polar Meteorological Observatory Controller
 */
(() => {
  const state = {
    view: "observatory",
    theme: localStorage.getItem("atmos_theme") || "light",
    city: "Delhi, India",
    days: 30,
    citiesMeta: {},
    obsData: null,
    fcData: null,
    stationsData: null,
    leafletMap: null,
    leafletLayer: null,
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function catClass(aqi) {
    if (aqi == null || aqi <= 50) return "good";
    if (aqi <= 100) return "moderate";
    if (aqi <= 150) return "sensitive";
    return "unhealthy";
  }

  function aqiColorHex(aqi) {
    if (aqi <= 50) return "#006E2D";
    if (aqi <= 100) return "#00647C";
    if (aqi <= 150) return "#B15F00";
    return "#BA1A1A";
  }

  /* Navigation */
  function updateTabSlider() {
    const active = document.querySelector(`.nav-btn[data-view="${state.view}"]`);
    const slider = $("tab-slider");
    if (!active || !slider) return;
    slider.style.width = `${active.offsetWidth}px`;
    slider.style.transform = `translate3d(${active.offsetLeft - 3}px, 0, 0)`;
  }

  function switchView(nextView) {
    if (!["observatory", "forecast", "stations", "export"].includes(nextView)) return;
    if (state.view === nextView) return;
    state.view = nextView;
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    $(`view-${nextView}`)?.classList.add("active");
    document.querySelectorAll(".nav-btn, .m-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === nextView);
    });
    updateTabSlider();
    window.AtmosFX.animateViewMount(nextView);
    if (nextView === "forecast" && (!state.fcData || state.fcData.city !== state.city)) loadForecast();
    if (nextView === "stations") loadStations();
  }

  /* Theme */
  function applyTheme(theme) {
    state.theme = theme;
    localStorage.setItem("atmos_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);
    $("btn-theme").textContent = theme === "light" ? "☾" : "☀";
  }

  /* Interactive SVG Tooltip Helper */
  function bindSvgDots(container, selector) {
    const tip = $("chart-tooltip");
    if (!tip) return;
    container.querySelectorAll(selector).forEach((el) => {
      el.addEventListener("mouseenter", () => {
        tip.textContent = el.dataset.tip || "";
        tip.classList.remove("hidden");
      });
      el.addEventListener("mousemove", (e) => {
        tip.style.left = `${e.clientX + 12}px`;
        tip.style.top = `${e.clientY - 28}px`;
      });
      el.addEventListener("mouseleave", () => tip.classList.add("hidden"));
    });
  }

  /* Custom SVG Charts */
  function renderTrendChart(daily) {
    const host = $("trend-chart-host");
    if (!daily || !daily.length) return;
    const W = 760, H = 220, padL = 40, padR = 16, padT = 16, padB = 28;
    const vals = daily.flatMap((d) => [d.aqi, d.aqi_rolling]);
    const maxV = Math.max(100, Math.ceil(Math.max(...vals) / 50) * 50);
    const xStep = daily.length > 1 ? (W - padL - padR) / (daily.length - 1) : 1;
    const toY = (v) => padT + (1 - v / maxV) * (H - padT - padB);

    const ptsAqi = daily.map((d, i) => `${(padL + i * xStep).toFixed(1)},${toY(d.aqi).toFixed(1)}`);
    const ptsRoll = daily.map((d, i) => `${(padL + i * xStep).toFixed(1)},${toY(d.aqi_rolling).toFixed(1)}`);
    const areaPts = `${padL},${H - padB} ${ptsAqi.join(" ")} ${padL + (daily.length - 1) * xStep},${H - padB}`;

    const gridYs = [0, 0.25, 0.5, 0.75, 1].map((f) => ({
      y: (padT + f * (H - padT - padB)).toFixed(1),
      lbl: Math.round(maxV * (1 - f)),
    }));

    const dots = daily
      .map((d, i) => {
        const cx = (padL + i * xStep).toFixed(1);
        const cy = toY(d.aqi).toFixed(1);
        return `<circle class="pt-dot" cx="${cx}" cy="${cy}" r="3.2" fill="var(--cyan)" data-tip="${d.date} • AQI ${d.aqi} (7d avg ${d.aqi_rolling})" style="cursor:pointer" />`;
      })
      .join("");

    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;overflow:visible;">
        <defs>
          <linearGradient id="obsArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--cyan)" stop-opacity="0.22" />
            <stop offset="100%" stop-color="var(--cyan)" stop-opacity="0.0" />
          </linearGradient>
        </defs>
        ${gridYs.map((g) => `<line x1="${padL}" x2="${W - padR}" y1="${g.y}" y2="${g.y}" stroke="var(--border-soft)" />
          <text x="6" y="${Number(g.y) + 4}" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="10">${g.lbl}</text>`).join("")}
        <polygon points="${areaPts}" fill="url(#obsArea)" />
        <polyline points="${ptsAqi.join(" ")}" fill="none" stroke="var(--cyan)" stroke-width="2.2" />
        <polyline points="${ptsRoll.join(" ")}" fill="none" stroke="var(--amber)" stroke-width="2" stroke-dasharray="5 4" />
        ${dots}
        <text x="${padL}" y="${H - 6}" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="10">${daily[0].date}</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="10">${daily[daily.length - 1].date}</text>
      </svg>`;
    bindSvgDots(host, ".pt-dot");
  }

  function renderDiurnalChart(hourly) {
    const host = $("diurnal-chart-host");
    if (!hourly || !hourly.length) return;
    const W = 380, H = 175, padL = 34, padR = 12, padT = 12, padB = 24;
    const maxV = Math.max(80, Math.ceil(Math.max(...hourly.map((h) => h.aqi)) / 25) * 25);
    const xStep = (W - padL - padR) / Math.max(1, hourly.length - 1);
    const toY = (v) => padT + (1 - v / maxV) * (H - padT - padB);
    const pts = hourly.map((h, i) => `${(padL + i * xStep).toFixed(1)},${toY(h.aqi).toFixed(1)}`);

    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;">
        <line x1="${padL}" x2="${W - padR}" y1="${H - padB}" y2="${H - padB}" stroke="var(--border)" />
        <polyline points="${pts.join(" ")}" fill="none" stroke="var(--cyan)" stroke-width="2.2" />
        ${hourly
          .map(
            (h, i) =>
              `<circle class="pt-dot" cx="${(padL + i * xStep).toFixed(1)}" cy="${toY(h.aqi).toFixed(1)}" r="3" fill="var(--cyan)" data-tip="${String(h.hour).padStart(2, "0")}:00 • Avg AQI ${h.aqi}" style="cursor:pointer" />`
          )
          .join("")}
        <text x="${padL}" y="${H - 6}" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="9">00:00</text>
        <text x="${W / 2}" y="${H - 6}" text-anchor="middle" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="9">12:00</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="9">23:00</text>
      </svg>`;
    bindSvgDots(host, ".pt-dot");
  }

  function renderWeeklyChart(weekly) {
    const host = $("weekly-chart-host");
    if (!weekly || !weekly.length) return;
    const W = 380, H = 175, padL = 32, padR = 12, padT = 14, padB = 26;
    const maxV = Math.max(80, Math.ceil(Math.max(...weekly.map((w) => w.aqi)) / 25) * 25);
    const slotW = (W - padL - padR) / weekly.length;
    const barW = slotW * 0.56;

    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;">
        ${weekly
          .map((w, i) => {
            const bh = (w.aqi / maxV) * (H - padT - padB);
            const x = padL + i * slotW + (slotW - barW) / 2;
            const y = H - padB - bh;
            return `<g class="pt-dot" data-tip="${w.day} • Avg AQI ${w.aqi}" style="cursor:pointer">
              <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="3" fill="${aqiColorHex(w.aqi)}" opacity="0.86" />
              <text x="${(x + barW / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="9">${w.day}</text>
            </g>`;
          })
          .join("")}
      </svg>`;
    bindSvgDots(host, ".pt-dot");
  }

  function renderForecastChart(obsTail, horizons) {
    const host = $("forecast-chart-host");
    if (!obsTail || !horizons || !horizons.length) return;

    const W = 680, H = 230, padL = 44, padR = 20, padT = 22, padB = 28;
    const allPts = [...obsTail.map((o) => o.aqi), ...horizons.map((h) => h.p90)];
    const maxV = Math.max(120, Math.ceil(Math.max(...allPts) / 50) * 50);
    const totalN = obsTail.length + horizons.length;
    const xStep = (W - padL - padR) / Math.max(1, totalN - 1);
    const toX = (idx) => padL + idx * xStep;
    const toY = (v) => padT + (1 - v / maxV) * (H - padT - padB);

    const obsCoords = obsTail.map((o, i) => `${toX(i).toFixed(1)},${toY(o.aqi).toFixed(1)}`);
    const lastObsIdx = obsTail.length - 1;
    const lastObs = obsTail[lastObsIdx];

    const fcPoints = [
      { idx: lastObsIdx, pred: lastObs.aqi, p10: lastObs.aqi, p90: lastObs.aqi, label: "NOW", date: lastObs.date },
      ...horizons.map((h, i) => ({ idx: lastObsIdx + 1 + i, pred: h.predicted_aqi, p10: h.p10, p90: h.p90, label: h.label, date: h.date })),
    ];

    const fcLine = fcPoints.map((p) => `${toX(p.idx).toFixed(1)},${toY(p.pred).toFixed(1)}`).join(" ");
    const upper = fcPoints.map((p) => `${toX(p.idx).toFixed(1)},${toY(p.p90).toFixed(1)}`);
    const lower = [...fcPoints].reverse().map((p) => `${toX(p.idx).toFixed(1)},${toY(p.p10).toFixed(1)}`);

    const gridYs = [0, 0.25, 0.5, 0.75, 1].map((f) => ({
      y: (padT + f * (H - padT - padB)).toFixed(1),
      lbl: Math.round(maxV * (1 - f)),
    }));

    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;overflow:visible;">
        ${gridYs.map((g) => `<line x1="${padL}" x2="${W - padR}" y1="${g.y}" y2="${g.y}" stroke="var(--border-soft)" />
          <text x="6" y="${Number(g.y) + 4}" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="10">${g.lbl}</text>`).join("")}
        <line x1="${toX(lastObsIdx).toFixed(1)}" x2="${toX(lastObsIdx).toFixed(1)}" y1="${padT}" y2="${H - padB}" stroke="var(--border)" stroke-dasharray="3 3" />
        <polygon points="${upper.join(" ")} ${lower.join(" ")}" fill="var(--band-fill)" />
        <polyline points="${obsCoords.join(" ")}" fill="none" stroke="var(--ink)" stroke-width="2.2" />
        <polyline points="${fcLine}" fill="none" stroke="var(--cyan)" stroke-width="2.4" stroke-dasharray="5 3" />
        ${fcPoints
          .map(
            (p) => `<g class="pt-dot" data-tip="${p.label} (${p.date}): ${p.pred} AQI (p10–p90: ${p.p10}–${p.p90})" style="cursor:pointer">
              <circle cx="${toX(p.idx).toFixed(1)}" cy="${toY(p.pred).toFixed(1)}" r="4" fill="var(--cyan)" stroke="var(--surface)" stroke-width="1.5" />
              <text x="${toX(p.idx).toFixed(1)}" y="${H - 6}" text-anchor="middle" fill="var(--ink-subtle)" font-family="IBM Plex Mono" font-size="9">${p.label}</text>
            </g>`
          )
          .join("")}
      </svg>`;
    bindSvgDots(host, ".pt-dot");
  }

  function renderPollutantMatrix(pollutants) {
    const grid = $("pollutant-matrix");
    grid.innerHTML = (pollutants || [])
      .map((p) => {
        const pts = (p.sparkline || []).length
          ? p.sparkline
              .map((v, i, arr) => {
                const maxS = Math.max(...arr, 1);
                const x = (i / Math.max(1, arr.length - 1)) * 100;
                const y = 21 - (v / maxS) * 18;
                return `${x.toFixed(1)},${y.toFixed(1)}`;
              })
              .join(" ")
          : "0,12 100,12";
        const barColor = p.severity === "GOOD" ? "var(--viridian)" : p.severity === "ELEV" ? "var(--amber)" : "var(--coral)";
        return `<article class="poll-card ${p.severity}">
          <div class="poll-top"><span>${p.label}</span><span style="color:${barColor}">${p.severity}</span></div>
          <div><span class="poll-val">${p.value}</span> <span class="poll-unit">${p.unit}</span></div>
          <svg class="poll-spark" viewBox="0 0 100 24"><polyline points="${pts}" fill="none" stroke="${barColor}" stroke-width="1.7" /></svg>
          <div>
            <div class="poll-bar-bg"><div class="poll-bar-fill" style="width:${p.pct}%;background:${barColor}"></div></div>
            <span class="mono-sm" style="display:block;margin-top:4px;">WHO Ref: ${p.who_ref}</span>
          </div>
        </article>`;
      })
      .join("");
  }

  function renderCorrelationMatrix(corr) {
    const host = $("corr-matrix-host");
    if (!corr || !corr.labels || !corr.labels.length) {
      host.innerHTML = `<div class="empty-cell">Insufficient pollutant columns.</div>`;
      return;
    }
    const n = corr.labels.length;
    const cols = n + 1;
    let html = `<div class="corr-grid" style="grid-template-columns:repeat(${cols}, minmax(0, 1fr));">`;
    html += `<div></div>` + corr.labels.map((l) => `<div class="corr-cell mono-sm">${l.toUpperCase()}</div>`).join("");
    corr.matrix.forEach((row, rIdx) => {
      html += `<div class="corr-cell mono-sm">${corr.labels[rIdx].toUpperCase()}</div>`;
      row.forEach((val) => {
        const alpha = Math.min(0.65, Math.abs(val) * 0.6);
        const bg = val >= 0 ? `rgba(0, 100, 124, ${alpha.toFixed(2)})` : `rgba(186, 26, 26, ${alpha.toFixed(2)})`;
        const fg = alpha > 0.35 ? "#ffffff" : "var(--ink)";
        html += `<div class="corr-cell" style="background:${bg};color:${fg}">${val.toFixed(2)}</div>`;
      });
    });
    html += `</div>`;
    host.innerHTML = html;
  }

  /* Data Loaders */
  async function loadObservatory() {
    const res = await fetch(`/api/observatory?city=${encodeURIComponent(state.city)}&days=${state.days}`);
    if (!res.ok) return;
    const d = await res.json();
    state.obsData = d;

    $("station-city-name").textContent = d.city;
    $("station-id-label").textContent = `STATION // ${d.meta.country}-${d.meta.cpcb ? "CPCB" : "GLOBAL"}`;
    $("city-coords").textContent = `${d.meta.lat.toFixed(2)}°N ${d.meta.lon.toFixed(2)}°E`;
    $("window-tag").textContent = `${d.days}d`;
    $("obs-source-tag").textContent = d.source.toUpperCase();

    const aqi = d.stats.current_aqi ?? 0;
    const badge = $("station-cat-pill");
    badge.textContent = d.stats.current_category || "Unknown";
    badge.className = `cat-badge ${catClass(aqi)}`;

    window.AtmosFX.setPollutionLevel(aqi);
    window.AtmosFX.animateGauge(aqi);

    const delta = d.stats.trend_pct || 0;
    const deltaEl = $("hero-trend-delta");
    deltaEl.textContent = `${delta > 0 ? "▲ +" : delta < 0 ? "▼ " : "▬ "}${delta}% vs prior 7d`;
    deltaEl.className = `gauge-delta ${delta > 0 ? "coral" : "viridian"}`;

    $("advisory-text").textContent = d.advisory.advice;
    $("stat-avg-aqi").textContent = d.stats.avg_aqi;
    $("stat-max-aqi").textContent = d.stats.max_aqi;
    $("stat-trend-word").textContent = d.stats.trend;

    renderPollutantMatrix(d.pollutants);
    renderTrendChart(d.daily);
    renderDiurnalChart(d.hourly_pattern);
    renderWeeklyChart(d.weekly_pattern);
    renderCorrelationMatrix(d.correlation);

    if (d.peaks?.length) {
      $("peak-hours-label").textContent =
        "Peak hours: " + d.peaks.map((p) => `${String(p.hour).padStart(2, "0")}:00 (${p.aqi})`).join(" • ");
    }

    // Export Preview Table
    $("export-meta-line").textContent = `${d.city} • ${d.stats.data_points} hourly records cached`;
    $("raw-tbody").innerHTML = (d.recent_rows || [])
      .map(
        (r) => `<tr>
          <td style="font-family:var(--font-mono)">${r.datetime}</td>
          <td class="num">${r.pm25 ?? "—"}</td>
          <td class="num">${r.pm10 ?? "—"}</td>
          <td class="num">${r.no2 ?? "—"}</td>
          <td class="num">${r.o3 ?? "—"}</td>
          <td class="num"><strong>${r.aqi ?? "—"}</strong></td>
          <td><span class="cat-badge ${catClass(r.aqi)}">${escapeHtml(r.category)}</span></td>
        </tr>`
      )
      .join("");
  }

  async function loadForecast() {
    $("benchmark-tbody").innerHTML = `<tr><td colspan="4" class="empty-cell">Running 3-model TimeSeriesSplit benchmark...</td></tr>`;
    const res = await fetch(`/api/forecast?city=${encodeURIComponent(state.city)}&days=${Math.max(30, state.days)}`);
    if (!res.ok) return;
    const d = await res.json();
    state.fcData = d;

    $("fc-best-model").textContent = d.best_model;
    $("fc-cv-folds").textContent = `${d.cv_folds}-Fold (${d.train_days}d)`;

    renderForecastChart(d.observed_tail, d.horizons);

    $("horizon-cards").innerHTML = d.horizons
      .map(
        (h) => `<article class="hz-card" style="border-left-color:${aqiColorHex(h.predicted_aqi)}">
          <div class="hz-card-top">
            <span>${h.label} (${h.horizon_tag})</span>
            <span class="cat-badge ${catClass(h.predicted_aqi)}">${h.category}</span>
          </div>
          <div class="hz-val">${h.predicted_aqi}</div>
          <div class="mono-sm">${h.date}</div>
          <div class="hz-meta"><span>p10–p90: ${h.p10}–${h.p90}</span><span>${h.primary_pollutant}</span></div>
        </article>`
      )
      .join("");

    $("benchmark-tbody").innerHTML = d.leaderboard
      .map(
        (row) => `<tr class="${row.is_best ? "best-row" : ""}">
          <td><strong>${escapeHtml(row.model)}</strong> ${row.is_best ? '<span class="cat-badge moderate">BEST</span>' : ""}</td>
          <td class="num">${row.mae}</td>
          <td class="num">${row.rmse}</td>
          <td class="num"><strong>${row.r2}</strong></td>
        </tr>`
      )
      .join("");

    const maxImp = Math.max(...d.feature_drivers.map((x) => x.importance), 0.01);
    $("drivers-list").innerHTML = d.feature_drivers
      .slice(0, 6)
      .map(
        (drv) => `<div class="driver-row">
          <div class="driver-top"><span>${escapeHtml(drv.feature)}</span><span>${(drv.importance * 100).toFixed(1)}%</span></div>
          <div class="driver-bar-bg"><div class="driver-bar-fill" style="width:${((drv.importance / maxImp) * 100).toFixed(1)}%"></div></div>
        </div>`
      )
      .join("");
  }

  async function loadStations() {
    const res = await fetch("/api/stations");
    if (!res.ok) return;
    const d = await res.json();
    state.stationsData = d.stations || [];

    $("station-rank-list").innerHTML = state.stationsData
      .map(
        (st) => `<div class="rank-item" data-city="${escapeHtml(st.city)}">
          <div>
            <strong>${escapeHtml(st.city)}</strong>
            <div class="mono-sm">PM2.5: ${st.pm25} µg/m³ &bull; 7d Avg: ${st.avg_7d}</div>
          </div>
          <span class="cat-badge ${catClass(st.aqi)}">${st.aqi ?? "—"} AQI</span>
        </div>`
      )
      .join("");

    document.querySelectorAll(".rank-item").forEach((el) => {
      el.addEventListener("click", () => {
        state.city = el.dataset.city;
        $("city-select").value = state.city;
        switchView("observatory");
        loadObservatory();
      });
    });

    // Render Leaflet map if available
    if (window.L && $("leaflet-map")) {
      if (!state.leafletMap) {
        state.leafletMap = L.map("leaflet-map").setView([23.0, 79.0], 3);
        L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
          attribution: "&copy; OpenStreetMap &copy; CARTO",
        }).addTo(state.leafletMap);
        state.leafletLayer = L.layerGroup().addTo(state.leafletMap);
      }
      state.leafletLayer.clearLayers();
      state.stationsData.forEach((st) => {
        const marker = L.circleMarker([st.lat, st.lon], {
          radius: 9,
          color: aqiColorHex(st.aqi || 50),
          fillColor: aqiColorHex(st.aqi || 50),
          fillOpacity: 0.78,
          weight: 2,
        }).bindPopup(`<strong>${escapeHtml(st.city)}</strong><br>AQI: ${st.aqi} (${st.category})<br>PM2.5: ${st.pm25} µg/m³`);
        marker.addTo(state.leafletLayer);
      });
      setTimeout(() => state.leafletMap.invalidateSize(), 200);
    }
  }

  function bindEvents() {
    document.querySelectorAll("[data-view]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        if (btn.tagName === "A") e.preventDefault();
        switchView(btn.dataset.view);
      });
    });

    $("city-select").addEventListener("change", async (e) => {
      state.city = e.target.value;
      state.fcData = null;
      await loadObservatory();
      if (state.view === "forecast") await loadForecast();
    });

    document.querySelectorAll(".hz-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        document.querySelectorAll(".hz-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.days = Number(btn.dataset.days);
        state.fcData = null;
        await loadObservatory();
        if (state.view === "forecast") await loadForecast();
      });
    });

    $("btn-theme").addEventListener("click", () => {
      const next = state.theme === "light" ? "dark" : "light";
      window.AtmosFX.triggerAtmosphereSwitch(next, () => applyTheme(next));
    });

    $("btn-fx").addEventListener("click", (e) => {
      const next = !window.AtmosFX.isEnabled();
      window.AtmosFX.setEnabled(next);
      e.currentTarget.classList.toggle("active", next);
    });

    $("btn-refresh-stations").addEventListener("click", loadStations);
    $("btn-dl-csv").addEventListener("click", () => {
      window.location.href = `/api/export?city=${encodeURIComponent(state.city)}&days=${state.days}&fmt=csv`;
    });
    $("btn-dl-md").addEventListener("click", () => {
      window.location.href = `/api/export?city=${encodeURIComponent(state.city)}&days=${state.days}&fmt=md`;
    });

    window.addEventListener("resize", updateTabSlider);
  }

  async function init() {
    applyTheme(state.theme);
    bindEvents();
    window.AtmosFX.init();

    const hRes = await fetch("/api/health");
    const h = await hRes.json();
    const sel = $("city-select");
    sel.innerHTML = (h.cities || []).map((c) => `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`).join("");
    sel.value = state.city;

    requestAnimationFrame(updateTabSlider);
    await loadObservatory();
  }

  init();
})();
