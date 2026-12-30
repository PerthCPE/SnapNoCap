/* ==========================================================================
   SnapNoCap Photo Booth Kiosk Controller (6-Screen Flow)
     1. WELCOME    : "แตะเพื่อเริ่มถ่าย"
     2. SETUP      : Pick Filter -> "เริ่มถ่าย" (LOCKS filter)
     3. SHOOTING   : 10s countdown x 10 shots + SVG ring + BTS recording
     4. SELECTING  : Pick photos + Paginated 10-frame carousel (5/page) -> "ยืนยัน"
     5. GIF_PREVIEW: 1.4x BTS GIF showcase -> "ไปรับรูป" / auto-advance
     6. DONE       : Framed photo + QR Code + single "เสร็จสิ้น" + 60s countdown
   ========================================================================== */

(() => {
  const FRAMES_PER_PAGE = 5;

  const state = {
    config: null,
    session: null,
    filtersById: {},
    framesById: {},
    selectedFrameId: null,
    framePage: 0,
    selectedIndices: [],
    shootingActive: false,
    gifTimer: null,
    resetTimer: null,
    audioCtx: null,
    adjTimer: null,
    adjustments: { brightness: 1.0, exposure: 0.0, contrast: 1.0, saturation: 1.0, warmth: 0.0, mirror_live: true },
  };

  const $ = (id) => document.getElementById(id);

  const views = {
    WELCOME: $("view-welcome"),
    SETUP: $("view-setup"),
    SHOOTING: $("view-shooting"),
    SELECTING: $("view-selecting"),
    RENDERING: $("view-rendering"),
    GIF_PREVIEW: $("view-gif"),
    DONE: $("view-done"),
  };

  // --------------------------------------------------------------------------
  // Proportional 1024x600 Auto-Scaler
  // --------------------------------------------------------------------------
  function fitStage() {
    const vp = $("stage-viewport");
    const stage = $("kiosk-stage");
    if (!vp || !stage) return;
    const availW = vp.clientWidth;
    const availH = vp.clientHeight;
    const scale = Math.min(availW / 1024, availH / 600);
    stage.style.transform = `scale(${scale})`;
  }

  // --------------------------------------------------------------------------
  // Web Audio API Beeps & Shutter
  // --------------------------------------------------------------------------
  function ensureAudio() {
    if (!state.audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) state.audioCtx = new AC();
    }
    if (state.audioCtx && state.audioCtx.state === "suspended") {
      state.audioCtx.resume().catch(() => {});
    }
  }

  function playBeep(freq = 780, duration = 0.09, gainVal = 0.12) {
    try {
      ensureAudio();
      if (!state.audioCtx) return;
      const osc = state.audioCtx.createOscillator();
      const gain = state.audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(gainVal, state.audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, state.audioCtx.currentTime + duration);
      osc.connect(gain);
      gain.connect(state.audioCtx.destination);
      osc.start();
      osc.stop(state.audioCtx.currentTime + duration);
    } catch (_) {}
  }

  function playShutterSound() {
    playBeep(1180, 0.06, 0.16);
    setTimeout(() => playBeep(620, 0.08, 0.12), 55);
  }

  function triggerFlash() {
    const el = $("flash-overlay");
    el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 90);
  }

  function showToast(msg, duration = 2800) {
    const toast = $("toast");
    toast.textContent = msg;
    toast.classList.remove("hidden");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => toast.classList.add("hidden"), duration);
  }

  async function api(path, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  // --------------------------------------------------------------------------
  // Active View & Live View Stream Binding
  // --------------------------------------------------------------------------
  function setActiveView(viewKey) {
    Object.entries(views).forEach(([k, el]) => {
      if (el) el.classList.toggle("active", k === viewKey);
    });

    const setupLV = $("setup-liveview");
    const shootLV = $("shoot-liveview");
    if (viewKey === "SETUP") {
      if (!setupLV.getAttribute("src")) setupLV.src = "/api/liveview";
      shootLV.removeAttribute("src");
    } else if (viewKey === "SHOOTING") {
      setupLV.removeAttribute("src");
      shootLV.src = "/api/liveview";
    } else {
      setupLV.removeAttribute("src");
      shootLV.removeAttribute("src");
    }
  }

  // --------------------------------------------------------------------------
  // SCREEN 2: SETUP (Filter Cards 2x3)
  // --------------------------------------------------------------------------
  function renderFilterButtons() {
    const grid = $("filter-grid");
    grid.innerHTML = "";
    state.config.filters.forEach((f) => {
      const isSelected = state.session.filter_id === f.id;
      const isDark = f.id === "bw_mono";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "filter-card" + (isSelected ? " selected" : "") + (isDark ? " dark-text" : "");
      btn.dataset.filterId = f.id;
      btn.style.background = f.badge_color;
      btn.style.borderColor = isSelected ? "#e8799a" : f.badge_color;
      btn.innerHTML = `
        <span>${f.name_th}</span>
        ${isSelected ? '<span class="check-badge">✓</span>' : ""}
      `;
      btn.addEventListener("click", () => selectFilter(f.id));
      grid.appendChild(btn);
    });
    applyLiveFilterPreview();
  }

  function applyLiveFilterPreview() {
    const f = state.filtersById[state.session.filter_id];
    if (!f) return;
    $("setup-liveview").style.filter = f.css_filter;
    $("shoot-liveview").style.filter = f.css_filter;
    const lockedEl = $("locked-filter-name");
    if (lockedEl) lockedEl.textContent = f.name_th;
  }

  async function selectFilter(filterId) {
    if (state.session.filter_locked) {
      showToast("🔒 ฟิลเตอร์ถูกล็อกแล้ว ไม่สามารถเปลี่ยนได้");
      return;
    }
    try {
      state.session = await api("/api/session/filter", "POST", { filter_id: filterId });
      renderFilterButtons();
      playBeep(880, 0.05, 0.07);
    } catch (err) {
      showToast(err.message);
    }
  }

  // --------------------------------------------------------------------------
  // SCREEN 3: SHOOTING (10s x 10 Shots + Animated SVG Drain Ring)
  // --------------------------------------------------------------------------
  function renderFilmstrip(currentShotIdx) {
    const strip = $("filmstrip");
    strip.innerHTML = "";
    const total = state.session.total_shots;
    for (let i = 1; i <= total; i++) {
      const slot = document.createElement("div");
      const captured = state.session.photos.find((p) => p.index === i);
      slot.className = "film-slot";
      if (captured) {
        slot.classList.add("captured");
        slot.innerHTML = `<img src="${captured.url}" alt="Shot ${i}" />`;
      } else {
        if (i === currentShotIdx) slot.classList.add("active");
        slot.textContent = String(i);
      }
      strip.appendChild(slot);
    }
  }

  async function startShootingFlow() {
    if (state.shootingActive) return;
    ensureAudio();

    try {
      state.session = await api("/api/session/start", "POST");
    } catch (err) {
      showToast(err.message);
      return;
    }

    state.shootingActive = true;
    applyLiveFilterPreview();
    setActiveView("SHOOTING");

    const total = state.session.total_shots;
    const countdownSec = state.session.countdown_seconds;
    $("shot-total").textContent = total;

    const ring = $("countdown-ring");
    const circle = $("countdown-circle");

    try {
      for (let shot = 1; shot <= total; shot++) {
        if (!state.shootingActive) return;

        $("shot-current").textContent = shot;
        $("capturing-banner").classList.add("hidden");
        renderFilmstrip(shot);

        // Animate SVG drain ring smoothly over countdownSec
        ring.style.transition = "none";
        ring.style.strokeDashoffset = "0";
        void ring.getBoundingClientRect();
        ring.style.transition = `stroke-dashoffset ${countdownSec}s linear`;
        ring.style.strokeDashoffset = "100";

        for (let sec = countdownSec; sec >= 1; sec--) {
          if (!state.shootingActive) return;
          $("countdown-number").textContent = sec;
          circle.classList.remove("tick");
          void circle.offsetWidth;
          circle.classList.add("tick");
          if (sec <= 3) playBeep(sec === 1 ? 1040 : 760, 0.1, 0.14);
          await sleep(1000);
        }

        if (!state.shootingActive) return;

        $("capturing-banner").classList.remove("hidden");
        triggerFlash();
        playShutterSound();

        state.session = await api("/api/session/capture", "POST");
        renderFilmstrip(shot + 1);
        await sleep(420);
      }

      state.shootingActive = false;
      enterSelectingView();
    } catch (err) {
      state.shootingActive = false;
      showToast(`เกิดข้อผิดพลาดขณะถ่ายรูป: ${err.message}`, 5000);
    }
  }

  // --------------------------------------------------------------------------
  // SCREEN 4: SELECTING (Photos + Paginated 10-Frame Carousel)
  // --------------------------------------------------------------------------
  function enterSelectingView() {
    setActiveView("SELECTING");
    if (!state.selectedFrameId && state.config.frames.length > 0) {
      state.selectedFrameId = state.config.frames[0].id;
    }
    state.framePage = 0;
    state.selectedIndices = [];
    renderFrameCarousel();
    renderCapturedGrid();
    renderFramePreview();
  }

  function renderFrameCarousel() {
    const frames = state.config.frames || [];
    const totalPages = Math.max(1, Math.ceil(frames.length / FRAMES_PER_PAGE));
    state.framePage = Math.max(0, Math.min(state.framePage, totalPages - 1));

    const start = state.framePage * FRAMES_PER_PAGE;
    const pageFrames = frames.slice(start, start + FRAMES_PER_PAGE);

    const box = $("frame-carousel");
    box.innerHTML = "";
    pageFrames.forEach((fr) => {
      const isSelected = state.selectedFrameId === fr.id;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "frame-thumb-btn" + (isSelected ? " selected" : "");
      btn.title = fr.name_th;
      btn.innerHTML = `
        <img src="${fr.preview_url}" alt="${fr.name}" />
        <span class="frame-thumb-label">${fr.slots.length} รูป</span>
        ${isSelected ? '<span class="check-badge">✓</span>' : ""}
      `;
      btn.addEventListener("click", () => chooseFrame(fr.id));
      box.appendChild(btn);
    });

    $("frame-page-label").textContent = `หน้า ${state.framePage + 1} จาก ${totalPages}`;
    $("btn-frame-prev").disabled = state.framePage <= 0;
    $("btn-frame-next").disabled = state.framePage >= totalPages - 1;
  }

  async function chooseFrame(frameId) {
    state.selectedFrameId = frameId;
    const tpl = state.framesById[frameId];
    if (tpl && state.selectedIndices.length > tpl.slots.length) {
      state.selectedIndices = state.selectedIndices.slice(0, tpl.slots.length);
    }
    try {
      state.session = await api("/api/session/frame", "POST", { frame_id: frameId });
    } catch (_) {}
    renderFrameCarousel();
    renderCapturedGrid();
    renderFramePreview();
    playBeep(820, 0.05, 0.07);
  }

  function togglePhotoPick(photoIndex) {
    const tpl = state.framesById[state.selectedFrameId];
    const maxSlots = tpl ? tpl.slots.length : 4;
    const pos = state.selectedIndices.indexOf(photoIndex);

    if (pos >= 0) {
      state.selectedIndices.splice(pos, 1);
    } else {
      if (state.selectedIndices.length >= maxSlots) {
        showToast(`กรอบนี้เลือกได้สูงสุด ${maxSlots} รูป (คลิกรูปที่เลือกไว้เพื่อเปลี่ยนได้)`);
        return;
      }
      state.selectedIndices.push(photoIndex);
    }

    renderCapturedGrid();
    renderFramePreview();
    playBeep(900, 0.04, 0.06);
  }

  function renderCapturedGrid() {
    const grid = $("captured-grid");
    grid.innerHTML = "";
    state.session.photos.forEach((p) => {
      const order = state.selectedIndices.indexOf(p.index);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "pick-card" + (order >= 0 ? " selected" : "");
      btn.innerHTML = `
        <div class="pick-card-inner">
          <img src="${p.url}" alt="Shot #${p.index}" />
          <span class="pick-num">#${p.index}</span>
        </div>
        ${order >= 0 ? '<span class="check-badge">✓</span>' : ""}
      `;
      btn.addEventListener("click", () => togglePhotoPick(p.index));
      grid.appendChild(btn);
    });
  }

  function renderFramePreview() {
    const tpl = state.framesById[state.selectedFrameId];
    if (!tpl) return;

    const stage = $("frame-preview-stage");
    stage.innerHTML = "";
    stage.style.aspectRatio = `${tpl.canvas_w} / ${tpl.canvas_h}`;

    tpl.slots.forEach((slot, idx) => {
      const chosenPhotoIdx = state.selectedIndices[idx];
      const photoObj = state.session.photos.find((p) => p.index === chosenPhotoIdx);

      const el = document.createElement(photoObj ? "img" : "div");
      el.className = "preview-slot-photo";
      el.style.left = `${(slot.x / tpl.canvas_w) * 100}%`;
      el.style.top = `${(slot.y / tpl.canvas_h) * 100}%`;
      el.style.width = `${(slot.w / tpl.canvas_w) * 100}%`;
      el.style.height = `${(slot.h / tpl.canvas_h) * 100}%`;

      if (photoObj) {
        el.src = photoObj.url;
        el.alt = `Slot ${idx + 1}`;
      } else {
        el.textContent = `${idx + 1}`;
      }
      stage.appendChild(el);
    });

    const overlay = document.createElement("img");
    overlay.className = "preview-frame-overlay";
    overlay.src = tpl.preview_url;
    overlay.alt = tpl.name;
    stage.appendChild(overlay);

    const req = tpl.slots.length;
    $("selected-count").textContent = state.selectedIndices.length;
    $("required-count").textContent = req;
    $("btn-confirm-frame").disabled = state.selectedIndices.length !== req;
  }

  async function confirmFrameSelection() {
    const tpl = state.framesById[state.selectedFrameId];
    if (!tpl || state.selectedIndices.length !== tpl.slots.length) return;

    setActiveView("RENDERING");
    try {
      state.session = await api("/api/session/confirm", "POST", {
        frame_id: state.selectedFrameId,
        selected_indices: state.selectedIndices,
      });

      if (state.session.phase === "GIF_PREVIEW" && state.session.bts_gif_url) {
        enterGifShowcaseView();
      } else {
        enterDoneView();
      }
    } catch (err) {
      showToast(`ไม่สามารถสร้างกรอบรูปได้: ${err.message}`, 4500);
      setActiveView("SELECTING");
    }
  }

  // --------------------------------------------------------------------------
  // SCREEN 5: GIF PREVIEW (1.4x BTS GIF)
  // --------------------------------------------------------------------------
  function enterGifShowcaseView() {
    clearTimeout(state.gifTimer);
    setActiveView("GIF_PREVIEW");

    const speed = state.session.bts_speed_multiplier || 1.4;
    $("gif-speed-badge").textContent = `${speed.toFixed(1)}x`;
    $("bts-gif-img").src = `${state.session.bts_gif_url}?t=${Date.now()}`;

    const rawDur = state.session.bts_gif_duration_ms || 4500;
    const playMs = Math.max(3500, Math.min(rawDur + 400, 18000));

    const bar = $("gif-progress-bar");
    bar.style.transition = "none";
    bar.style.width = "0%";
    void bar.offsetWidth;
    bar.style.transition = `width ${playMs}ms linear`;
    bar.style.width = "100%";

    state.gifTimer = setTimeout(() => finishGifAndShowQr(), playMs);
  }

  async function finishGifAndShowQr() {
    clearTimeout(state.gifTimer);
    try {
      state.session = await api("/api/session/finish-gif", "POST");
    } catch (_) {}
    enterDoneView();
  }

  // --------------------------------------------------------------------------
  // SCREEN 6: DONE (QR CODE + SINGLE "เสร็จสิ้น" BUTTON + 60s COUNTDOWN)
  // --------------------------------------------------------------------------
  function enterDoneView() {
    clearTimeout(state.gifTimer);
    clearInterval(state.resetTimer);
    setActiveView("DONE");

    const ts = Date.now();
    $("result-framed-img").src = `${state.session.framed_url}?t=${ts}`;
    $("result-qr-img").src = `${state.session.qr_url}?t=${ts}`;

    const dl = state.session.download_url || "";
    const linkEl = $("result-download-link");
    if (linkEl) {
      linkEl.href = dl;
      linkEl.textContent = dl;
    }

    let remain = state.config.auto_reset_seconds || 60;
    const hintEl = $("auto-reset-hint");
    hintEl.textContent = `กลับหน้าแรกอัตโนมัติใน ${remain} วินาที`;

    state.resetTimer = setInterval(() => {
      remain -= 1;
      if (remain <= 0) {
        clearInterval(state.resetTimer);
        resetToWelcome();
      } else {
        hintEl.textContent = `กลับหน้าแรกอัตโนมัติใน ${remain} วินาที`;
      }
    }, 1000);
  }

  async function resetToWelcome() {
    state.shootingActive = false;
    clearTimeout(state.gifTimer);
    clearInterval(state.resetTimer);
    try {
      state.session = await api("/api/session/reset", "POST");
      state.selectedIndices = [];
      renderFilterButtons();
      setActiveView("WELCOME");
    } catch (err) {
      showToast(err.message);
    }
  }

  // --------------------------------------------------------------------------
  // Operator Camera & Lighting Controls (Fullscreen / ESC)
  // --------------------------------------------------------------------------
  async function refreshCameras(autoSwitchSony = false) {
    try {
      const data = await api("/api/cameras");
      const sel = $("camera-select");
      sel.innerHTML = "";
      if (!data.cameras || data.cameras.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "ไม่พบกล้อง USB";
        sel.appendChild(opt);
        return;
      }
      data.cameras.forEach((c) => {
        const opt = document.createElement("option");
        opt.value = c.index;
        opt.textContent = c.is_sony ? `⭐ ${c.name}` : c.name;
        sel.appendChild(opt);
      });
      const sony = data.cameras.find((c) => c.is_sony);
      if (autoSwitchSony) {
        const target = sony || data.cameras[0];
        sel.value = target.index;
        const res = await api("/api/camera/switch", "POST", { device_index: target.index });
        const camBadge = $("camera-badge");
        if (camBadge) camBadge.textContent = `📷 ${res.camera_driver}`;
        if ($("view-setup").classList.contains("active")) {
          $("setup-liveview").src = `/api/liveview?t=${Date.now()}`;
        }
        showToast(`เชื่อมต่อกล้องจริงแล้ว: ${res.camera_driver}`);
      } else if (sony) {
        sel.value = sony.index;
      }
    } catch (_) {}
  }

  function applyMirrorPreview(enabled) {
    $("setup-liveview").classList.toggle("mirrored", Boolean(enabled));
    $("shoot-liveview").classList.toggle("mirrored", Boolean(enabled));
  }

  function syncAdjustmentInputs(adj) {
    state.adjustments = { ...state.adjustments, ...adj };
    ["brightness", "exposure", "contrast", "saturation", "warmth"].forEach((key) => {
      const val = Number(state.adjustments[key] ?? 0);
      const inp = $(`adj-${key}`);
      const lbl = $(`val-${key}`);
      if (inp) inp.value = val;
      if (lbl) lbl.textContent = (key === "exposure" || key === "warmth") && val > 0 ? `+${val.toFixed(2)}` : val.toFixed(2);
    });
    const mir = $("adj-mirror");
    if (mir) mir.checked = state.adjustments.mirror_live !== false;
    applyMirrorPreview(state.adjustments.mirror_live !== false);
  }

  function readAdjustmentInputs() {
    return {
      brightness: parseFloat($("adj-brightness").value),
      exposure: parseFloat($("adj-exposure").value),
      contrast: parseFloat($("adj-contrast").value),
      saturation: parseFloat($("adj-saturation").value),
      warmth: parseFloat($("adj-warmth").value),
      mirror_live: Boolean($("adj-mirror")?.checked),
    };
  }

  function scheduleAdjustmentSave() {
    const payload = readAdjustmentInputs();
    syncAdjustmentInputs(payload);
    clearTimeout(state.adjTimer);
    state.adjTimer = setTimeout(async () => {
      try {
        await api("/api/settings/adjustments", "POST", payload);
      } catch (err) {
        showToast(`บันทึกค่าแสงไม่สำเร็จ: ${err.message}`);
      }
    }, 100);
  }

  async function enterCustomerFullscreen() {
    $("operator-settings-drawer").classList.add("hidden");
    try {
      if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
      }
    } catch (err) {
      showToast(`ไม่สามารถเข้าโหมดเต็มหน้าจอได้: ${err.message}`);
    }
  }

  function handleFullscreenChange() {
    const isFs = Boolean(document.fullscreenElement);
    document.body.classList.toggle("kiosk-fullscreen", isFs);
    if (isFs) {
      $("operator-settings-drawer").classList.add("hidden");
    } else {
      showToast("ออกจากโหมดเต็มจอแล้ว — กด ⚙️ ตั้งค่าแสง เพื่อปรับความสว่างกล้องได้", 2600);
    }
    setTimeout(fitStage, 50);
  }

  function initOperatorControls() {
    const drawer = $("operator-settings-drawer");
    $("btn-open-settings").addEventListener("click", () => drawer.classList.toggle("hidden"));
    $("btn-close-settings").addEventListener("click", () => drawer.classList.add("hidden"));
    $("btn-enter-fullscreen").addEventListener("click", enterCustomerFullscreen);
    $("btn-drawer-fullscreen").addEventListener("click", enterCustomerFullscreen);

    ["brightness", "exposure", "contrast", "saturation", "warmth"].forEach((key) => {
      $(`adj-${key}`).addEventListener("input", scheduleAdjustmentSave);
    });
    $("adj-mirror").addEventListener("change", scheduleAdjustmentSave);

    const PRESETS = {
      bright: { brightness: 1.18, exposure: 0.45, contrast: 1.04, saturation: 1.05, warmth: 0.04, mirror_live: true },
      crisp: { brightness: 1.05, exposure: 0.10, contrast: 1.22, saturation: 1.15, warmth: 0.0, mirror_live: true },
      reset: { brightness: 1.0, exposure: 0.0, contrast: 1.0, saturation: 1.0, warmth: 0.0, mirror_live: true },
    };

    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const p = PRESETS[btn.dataset.preset];
        if (!p) return;
        syncAdjustmentInputs(p);
        try {
          await api("/api/settings/adjustments", "POST", p);
          showToast("อัปเดตค่าแสงกล้องแล้ว");
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    document.addEventListener("fullscreenchange", handleFullscreenChange);
  }

  // --------------------------------------------------------------------------
  // Bootstrap
  // --------------------------------------------------------------------------
  async function init() {
    fitStage();
    window.addEventListener("resize", fitStage);
    initOperatorControls();

    // Screen navigation buttons
    $("btn-welcome-start").addEventListener("click", () => {
      ensureAudio();
      playBeep(880, 0.06, 0.08);
      setActiveView("SETUP");
    });
    $("btn-start-shoot").addEventListener("click", startShootingFlow);
    $("btn-top-reset").addEventListener("click", resetToWelcome);
    $("btn-new-session").addEventListener("click", resetToWelcome);
    $("btn-confirm-frame").addEventListener("click", confirmFrameSelection);
    $("btn-skip-gif").addEventListener("click", finishGifAndShowQr);

    $("btn-frame-prev").addEventListener("click", () => {
      if (state.framePage > 0) {
        state.framePage -= 1;
        renderFrameCarousel();
      }
    });
    $("btn-frame-next").addEventListener("click", () => {
      const totalPages = Math.max(1, Math.ceil((state.config?.frames?.length || 0) / FRAMES_PER_PAGE));
      if (state.framePage < totalPages - 1) {
        state.framePage += 1;
        renderFrameCarousel();
      }
    });

    $("btn-refresh-cam").addEventListener("click", () => refreshCameras(true));
    $("camera-select").addEventListener("change", async (ev) => {
      const idx = parseInt(ev.target.value, 10);
      if (Number.isNaN(idx)) return;
      try {
        const res = await api("/api/camera/switch", "POST", { device_index: idx });
        const camBadge = $("camera-badge");
        if (camBadge) camBadge.textContent = `📷 ${res.camera_driver}`;
        if ($("view-setup").classList.contains("active")) {
          $("setup-liveview").src = `/api/liveview?t=${Date.now()}`;
        }
        showToast(`สลับเป็นกล้อง: ${res.camera_driver}`);
      } catch (err) {
        showToast(`สลับกล้องไม่สำเร็จ: ${err.message}`, 4000);
      }
    });

    try {
      const [cfg, sess] = await Promise.all([api("/api/config"), api("/api/session")]);
      state.config = cfg;
      state.session = sess;

      cfg.filters.forEach((f) => (state.filtersById[f.id] = f));
      cfg.frames.forEach((fr) => (state.framesById[fr.id] = fr));

      const camBadgeInit = $("camera-badge");
      if (camBadgeInit) {
        camBadgeInit.textContent = cfg.camera_connected
          ? `📷 ${cfg.camera_driver}`
          : `⚠️ ไม่พบกล้อง (${cfg.camera_driver})`;
      }
      $("cfg-total-shots").textContent = cfg.total_shots;
      $("cfg-countdown").textContent = cfg.countdown_seconds;

      renderFilterButtons();
      if (cfg.adjustments) syncAdjustmentInputs(cfg.adjustments);
      refreshCameras(false);

      if (sess.phase === "SELECTING") {
        enterSelectingView();
      } else if (sess.phase === "GIF_PREVIEW") {
        enterGifShowcaseView();
      } else if (sess.phase === "DONE") {
        enterDoneView();
      } else {
        setActiveView("WELCOME");
      }
    } catch (err) {
      showToast(`ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้: ${err.message}`, 6000);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
