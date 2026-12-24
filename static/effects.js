/**
 * AtmosFX — Laminar Wind-Tunnel Streamlines, Barometric Diagonal Wipe,
 * Magnetic Telemetry Buttons & Radar Ping Click Mechanics
 */
window.AtmosFX = (() => {
  let enabled = true;
  let rafId = 0;
  let mouseX = window.innerWidth * 0.5;
  let mouseY = window.innerHeight * 0.3;
  let currentAqi = 80;
  let streams = [];
  let sweepBeam = null;

  const prefersReduced = () =>
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function sizeHiDPICanvas(c) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = window.innerWidth;
    const h = window.innerHeight;
    if (c.width !== Math.floor(w * dpr) || c.height !== Math.floor(h * dpr)) {
      c.width = Math.floor(w * dpr);
      c.height = Math.floor(h * dpr);
    }
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function rebuildStreams(count) {
    const w = window.innerWidth;
    const h = window.innerHeight;
    streams = Array.from({ length: count }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      speed: 38 + Math.random() * 54,
      len: 14 + Math.random() * 24,
      angleOff: (Math.random() - 0.5) * 0.14,
      width: 0.9 + Math.random() * 1.1,
      alpha: 0.1 + Math.random() * 0.18,
    }));
  }

  function setPollutionLevel(aqi) {
    currentAqi = Math.max(10, Math.min(400, Number(aqi) || 60));
    const targetCount = window.innerWidth < 820 ? 18 : Math.round(24 + (currentAqi / 300) * 34);
    if (Math.abs(streams.length - targetCount) > 6) rebuildStreams(targetCount);
  }

  function startAerosolLoop() {
    const c = document.getElementById("aerosol-canvas");
    if (!c || !enabled || prefersReduced() || rafId) return;
    if (!streams.length) rebuildStreams(window.innerWidth < 820 ? 18 : 34);

    let last = performance.now();
    const tick = (now) => {
      if (!enabled || prefersReduced() || document.hidden) {
        rafId = 0;
        return;
      }
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      const { ctx, w, h } = sizeHiDPICanvas(c);
      ctx.clearRect(0, 0, w, h);

      const speedScale = 0.72 + (currentAqi / 260) * 0.95;
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      let rgb = isDark ? "63, 224, 127" : "0, 110, 45";
      if (currentAqi > 150) rgb = isDark ? "255, 123, 123" : "186, 26, 26";
      else if (currentAqi > 100) rgb = isDark ? "255, 183, 107" : "141, 75, 0";
      else if (currentAqi > 50) rgb = isDark ? "78, 210, 245" : "0, 100, 124";

      for (const s of streams) {
        const dx = s.x - mouseX;
        const dy = s.y - mouseY;
        const dist = Math.hypot(dx, dy);
        let curl = s.angleOff + Math.sin((s.y / Math.max(1, h)) * Math.PI * 2 + now * 0.0005) * 0.06;
        if (dist > 4 && dist < 140) {
          curl += ((dy >= 0 ? 1 : -1) * ((140 - dist) / 140)) * 0.35;
        }
        const vx = Math.cos(curl) * s.speed * speedScale;
        const vy = Math.sin(curl) * s.speed * speedScale;
        s.x += vx * dt;
        s.y += vy * dt;

        if (s.x > w + 40) s.x = -40;
        if (s.y < -30) s.y = h + 30;
        if (s.y > h + 30) s.y = -30;

        ctx.strokeStyle = `rgba(${rgb}, ${s.alpha})`;
        ctx.lineWidth = s.width;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(s.x - Math.cos(curl) * s.len, s.y - Math.sin(curl) * s.len);
        ctx.lineTo(s.x, s.y);
        ctx.stroke();
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
  }

  function setEnabled(v) {
    enabled = Boolean(v);
    const c = document.getElementById("aerosol-canvas");
    const g = document.getElementById("atmos-cursor-glow");
    if (!enabled || prefersReduced()) {
      if (c) c.style.opacity = "0";
      if (g) g.style.opacity = "0";
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    } else {
      if (c) c.style.opacity = "1";
      startAerosolLoop();
    }
  }

  function isEnabled() {
    return enabled;
  }

  function ensureSweepBeam() {
    if (sweepBeam) return sweepBeam;
    sweepBeam = document.createElement("div");
    sweepBeam.className = "atmos-sweep-beam";
    sweepBeam.setAttribute("aria-hidden", "true");
    document.body.appendChild(sweepBeam);
    return sweepBeam;
  }

  /**
   * Barometric Diagonal Wind-Shear Wipe (12deg slant across screen) + Laser Beam
   * Completely distinct from circular/radial fades.
   */
  function triggerAtmosphereSwitch(nextTheme, onMidpoint) {
    const themeBtn = document.getElementById("btn-theme");
    if (themeBtn && !prefersReduced()) {
      themeBtn.animate(
        [
          { transform: "rotate(0deg) scale(1)" },
          { transform: "rotate(180deg) scale(1.16)" },
          { transform: "rotate(360deg) scale(1)" },
        ],
        { duration: 540, easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
      );
    }

    if (!enabled || prefersReduced() || typeof document.startViewTransition !== "function") {
      if (onMidpoint) onMidpoint();
      return;
    }

    const fromRight = nextTheme === "dark";
    const startPoly = fromRight
      ? "polygon(115% 0%, 115% 0%, 130% 100%, 130% 100%)"
      : "polygon(-15% 0%, -15% 0%, -30% 100%, -30% 100%)";
    const endPoly = "polygon(-18% 0%, 125% 0%, 115% 100%, -30% 100%)";

    const beam = ensureSweepBeam();
    beam.style.opacity = "1";
    beam.animate(
      [
        { transform: `translate3d(${fromRight ? "105vw" : "-12vw"}, 0, 0) skewX(-10deg)`, opacity: 0.9 },
        { transform: `translate3d(${fromRight ? "-12vw" : "105vw"}, 0, 0) skewX(-10deg)`, opacity: 0 },
      ],
      { duration: 540, easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
    );

    const vt = document.startViewTransition(() => {
      if (onMidpoint) onMidpoint();
    });
    vt.ready
      .then(() => {
        document.documentElement.animate(
          { clipPath: [startPoly, endPoly] },
          {
            duration: 540,
            easing: "cubic-bezier(0.16, 1, 0.3, 1)",
            pseudoElement: "::view-transition-new(root)",
          }
        );
      })
      .catch(() => {});
  }

  function animateViewMount(viewId) {
    if (!enabled || prefersReduced()) return;
    const host = document.getElementById(`view-${viewId}`);
    if (!host) return;
    const cards = host.querySelectorAll(".card-surface");
    cards.forEach((card, i) => {
      card.animate(
        [
          { opacity: 0, transform: "translate3d(0, 12px, 0) scale(0.992)" },
          { opacity: 1, transform: "translate3d(0, 0, 0) scale(1)" },
        ],
        {
          duration: 360,
          delay: Math.min(220, i * 40),
          easing: "cubic-bezier(0.16, 1, 0.3, 1)",
          fill: "backwards",
        }
      );
    });
  }

  function initTactileTelemetryControls() {
    const fine = window.matchMedia && window.matchMedia("(pointer: fine)").matches;
    const interactiveSel = ".nav-btn, .hz-btn, .ctrl-icon, .btn-primary, .btn-outline, .rank-item";

    document.addEventListener("pointermove", (e) => {
      if (!fine || !enabled || prefersReduced()) return;
      const btn = e.target.closest(".btn-primary, .btn-outline, .ctrl-icon");
      document.querySelectorAll("[data-mag='1']").forEach((el) => {
        if (el !== btn) {
          el.style.transform = "";
          el.removeAttribute("data-mag");
        }
      });
      if (btn) {
        const r = btn.getBoundingClientRect();
        const mx = Math.max(-3.5, Math.min(3.5, ((e.clientX - r.left) / r.width - 0.5) * 7));
        const my = Math.max(-2.5, Math.min(2.5, ((e.clientY - r.top) / r.height - 0.5) * 5));
        btn.setAttribute("data-mag", "1");
        btn.style.transform = `translate3d(${mx.toFixed(1)}px, ${my.toFixed(1)}px, 0)`;
      }
    }, { passive: true });

    document.addEventListener("click", (e) => {
      const target = e.target.closest(interactiveSel);
      if (!target || !enabled || prefersReduced()) return;
      const rect = target.getBoundingClientRect();
      const ping = document.createElement("span");
      ping.className = "atmos-radar-ping";
      ping.style.left = `${e.clientX - rect.left}px`;
      ping.style.top = `${e.clientY - rect.top}px`;
      target.appendChild(ping);
      ping.addEventListener("animationend", () => ping.remove(), { once: true });
    });
  }

  function animateGauge(targetAqi) {
    const fill = document.getElementById("gauge-fill");
    const numEl = document.getElementById("hero-aqi-num");
    if (!fill || !numEl) return;

    const totalLen = fill.getTotalLength ? fill.getTotalLength() : 460;
    fill.setAttribute("stroke-dasharray", totalLen.toFixed(1));
    const clamped = Math.max(0, Math.min(300, Number(targetAqi) || 0));
    const offset = totalLen * (1 - clamped / 300);
    fill.style.strokeDashoffset = offset.toFixed(1);

    const startVal = parseFloat(numEl.textContent) || 0;
    const endVal = Number(targetAqi) || 0;
    if (!enabled || prefersReduced()) {
      numEl.textContent = endVal.toFixed(0);
      return;
    }
    const t0 = performance.now();
    const dur = 680;
    function step(now) {
      const p = Math.min(1, (now - t0) / dur);
      const ease = 1 - Math.pow(1 - p, 3);
      numEl.textContent = Math.round(startVal + (endVal - startVal) * ease);
      if (p < 1) requestAnimationFrame(step);
      else numEl.textContent = endVal.toFixed(1);
    }
    requestAnimationFrame(step);
  }

  function init() {
    window.addEventListener(
      "pointermove",
      (e) => {
        mouseX = e.clientX;
        mouseY = e.clientY;
        const glow = document.getElementById("atmos-cursor-glow");
        if (glow && enabled && !prefersReduced()) {
          glow.style.opacity = "1";
          glow.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0) translate3d(-50%, -50%, 0)`;
        }
      },
      { passive: true }
    );

    if (window.matchMedia && window.matchMedia("(pointer: fine)").matches) {
      document.querySelectorAll(".tilt-card").forEach((card) => {
        card.addEventListener("pointermove", (e) => {
          if (!enabled || prefersReduced()) return;
          const r = card.getBoundingClientRect();
          const px = (e.clientX - r.left) / r.width - 0.5;
          const py = (e.clientY - r.top) / r.height - 0.5;
          card.style.transform = `perspective(950px) rotateX(${(-py * 3.5).toFixed(2)}deg) rotateY(${(px * 4).toFixed(2)}deg)`;
        });
        card.addEventListener("pointerleave", () => {
          card.style.transform = "perspective(950px) rotateX(0deg) rotateY(0deg)";
        });
      });
    }

    initTactileTelemetryControls();

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && enabled && !prefersReduced()) startAerosolLoop();
    });
    startAerosolLoop();
  }

  return {
    init,
    isEnabled,
    setEnabled,
    setPollutionLevel,
    triggerAtmosphereSwitch,
    animateViewMount,
    animateGauge,
  };
})();
