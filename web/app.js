(() => {
  const state = {
    view: "image",
    samples: [],
    activeProfile: "fast",
    // Image & Batch
    batchItems: [],
    batchIdx: 0,
    imgFilter: "all",
    imgSelectedId: null,
    imgShowOverlay: true,
    // Video
    jobId: null,
    pollTimer: null,
    lastPreviewSeq: -1,
    videoResult: null,
    vidFilter: "all",
    vidSearch: "",
    vidSelectedId: null,
    vidShowOverlay: true,
    vidRafId: null,
    // Camera
    camRunning: false,
    camStream: null,
    camSimUrl: null,
    camTimer: null,
    camInFlight: false,
    camFeed: [],
    // History
    historyItems: [],
    histClearArmed: false,
    histClearTimer: null,
    // Editing record cache
    editingRecord: null,
  };

  const $ = (id) => document.getElementById(id);

  const el = {
    navItems: document.querySelectorAll(".nav-item"),
    views: document.querySelectorAll(".view-section"),
    navHistCount: $("nav-history-count"),
    profileBtns: document.querySelectorAll("#profile-switcher .seg-btn"),
    profileHint: $("profile-hint"),
    themeBtn: $("theme-toggle-btn"),
    themeText: $("theme-toggle-text"),
    alertBanner: $("global-alert-banner"),
    alertMsg: $("alert-banner-msg"),
    alertGotoHist: $("alert-goto-history"),
    alertClose: $("alert-close-btn"),
    toastContainer: $("toast-container"),

    // Image / Batch
    singleImgInput: $("single-image-input"),
    batchImgInput: $("batch-image-input"),
    emptySingleBtn: $("empty-single-btn"),
    emptyBatchBtn: $("empty-batch-btn"),
    batchStrip: $("batch-strip"),
    compareModelsBtn: $("compare-models-btn"),
    imgStageMeta: $("img-stage-meta"),
    imgOverlayToggle: $("img-overlay-toggle"),
    imgZoomBtn: $("img-zoom-btn"),
    imgDropzone: $("img-dropzone"),
    imgEmptyState: $("img-empty-state"),
    imgSampleSection: $("img-sample-section"),
    imgSampleGallery: $("img-sample-gallery"),
    imgMediaWrap: $("img-media-wrap"),
    imgPreview: $("img-preview"),
    imgOverlay: $("img-overlay"),
    imgVehCount: $("img-veh-count"),
    imgInspectorBox: $("img-inspector-box"),
    imgFilterChips: document.querySelectorAll("[data-img-filter]"),
    imgVehList: $("img-veh-list"),

    // Video
    vidModeSelect: $("video-mode-select"),
    vidUploadInput: $("video-upload-input"),
    vidExportMp4Btn: $("video-export-mp4-btn"),
    vidStageMeta: $("vid-stage-meta"),
    vidOverlayToggle: $("vid-overlay-toggle"),
    vidDropzone: $("vid-dropzone"),
    vidEmptyState: $("vid-empty-state"),
    vidEmptyPickBtn: $("vid-empty-pick-btn"),
    vidSampleSection: $("vid-sample-section"),
    vidSampleList: $("vid-sample-list"),
    vidProcessingState: $("vid-processing-state"),
    vidLivePreviewImg: $("vid-live-preview-img"),
    vidPreviewWait: $("vid-preview-wait"),
    vidProgLabel: $("vid-prog-label"),
    vidProgPct: $("vid-prog-pct"),
    vidProgFill: $("vid-prog-fill"),
    vidProgDetail: $("vid-prog-detail"),
    vidCancelBtn: $("vid-cancel-btn"),
    vidPlayerWrap: $("vid-player-wrap"),
    vidPlayer: $("vid-player"),
    vidOverlay: $("vid-overlay"),
    vidMarkerBar: $("vid-marker-bar"),
    vidClock: $("vid-clock"),
    vidMarkerTrack: $("vid-marker-track"),
    vidPlayhead: $("vid-playhead"),
    vidVehCount: $("vid-veh-count"),
    vidInspectorBox: $("vid-inspector-box"),
    vidSearch: $("vid-search"),
    vidFilterChips: document.querySelectorAll("[data-vid-filter]"),
    vidVehList: $("vid-veh-list"),

    // Camera
    camStartBtn: $("cam-start-webcam-btn"),
    camSimInput: $("cam-sim-video-input"),
    camStopBtn: $("cam-stop-btn"),
    camEmptyWebcamBtn: $("cam-empty-webcam-btn"),
    camEmptySimBtn: $("cam-empty-sim-btn"),
    camStageMeta: $("cam-stage-meta"),
    camAutosave: $("cam-autosave-toggle"),
    camEmptyState: $("cam-empty-state"),
    camMediaWrap: $("cam-media-wrap"),
    camVideo: $("cam-video"),
    camOverlay: $("cam-overlay"),
    camCaptureBuf: $("cam-capture-buf"),
    camLogCount: $("cam-log-count"),
    camFeedList: $("cam-feed-list"),

    // History & Watchlist
    subtabBtns: document.querySelectorAll("[data-subtab]"),
    subtabPanes: document.querySelectorAll(".subtab-pane"),
    histSearch: $("hist-search"),
    histType: $("hist-type"),
    histColor: $("hist-color"),
    histSource: $("hist-source"),
    histWlOnly: $("hist-wl-only"),
    histExportBtn: $("hist-export-btn"),
    histRefreshBtn: $("hist-refresh-btn"),
    histClearBtn: $("hist-clear-btn"),
    histTableBody: $("hist-table-body"),
    wlForm: $("wl-form"),
    wlPlateInput: $("wl-plate-input"),
    wlLabelInput: $("wl-label-input"),
    wlSeveritySelect: $("wl-severity-select"),
    wlNoteInput: $("wl-note-input"),
    wlCount: $("wl-count"),
    wlTableBody: $("wl-table-body"),

    // Dashboard
    dashRefreshBtn: $("dash-refresh-btn"),
    kpiTotal: $("kpi-total"),
    kpiSplit: $("kpi-split"),
    kpiPlateRate: $("kpi-plate-rate"),
    kpiPlateCnt: $("kpi-plate-cnt"),
    kpiWlHits: $("kpi-wl-hits"),
    kpiWlRules: $("kpi-wl-rules"),
    kpiTopBrand: $("kpi-top-brand"),
    kpiTopBrandCnt: $("kpi-top-brand-cnt"),
    chartBrands: $("chart-brands"),
    chartProvinces: $("chart-provinces"),
    chartColors: $("chart-colors"),
    dashRecentGrid: $("dash-recent-grid"),

    // Modals
    editModal: $("edit-modal"),
    editModalBackdrop: $("edit-modal-backdrop"),
    editModalClose: $("edit-modal-close"),
    editVehImg: $("edit-veh-img"),
    editPlateImg: $("edit-plate-img"),
    editNoPlate: $("edit-no-plate"),
    editForm: $("edit-record-form"),
    editRecordId: $("edit-record-id"),
    editType: $("edit-type"),
    editBrand: $("edit-brand"),
    editPlate: $("edit-plate"),
    editColor: $("edit-color"),
    editProvince: $("edit-province"),
    editNote: $("edit-note"),
    editAddWlBtn: $("edit-add-wl-btn"),
    zoomModal: $("zoom-modal"),
    zoomBackdrop: $("zoom-modal-backdrop"),
    zoomClose: $("zoom-modal-close"),
    zoomImg: $("zoom-modal-img"),
    compareModal: $("compare-modal"),
    compareModalBackdrop: $("compare-modal-backdrop"),
    compareModalClose: $("compare-modal-close"),
    compareModalBody: $("compare-modal-body"),
  };

  // =========================================================================
  // HELPERS
  // =========================================================================
  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function pct(val) {
    return `${Math.round((Number(val) || 0) * 1000) / 10}%`;
  }

  function fmtMs(ms) {
    const sTot = Math.max(0, (ms || 0) / 1000);
    const m = Math.floor(sTot / 60);
    const s = (sTot - m * 60).toFixed(2).padStart(5, "0");
    return `${String(m).padStart(2, "0")}:${s}`;
  }

  function typeVi(t) {
    return t === "car" ? "Ô tô" : "Xe máy";
  }

  function sourceVi(s) {
    const map = { image: "Ảnh đơn", batch: "Hàng loạt", video: "Video", camera: "Camera" };
    return map[s] || s;
  }

  function showToast(msg, kind = "info", duration = 3500) {
    const div = document.createElement("div");
    div.className = `toast ${kind}`;
    div.textContent = msg;
    el.toastContainer.appendChild(div);
    setTimeout(() => {
      div.remove();
    }, duration);
  }

  function triggerWatchlistAlert(hits) {
    if (!hits || !hits.length) return;
    const summary = hits.map((h) => `${h.plate} (${h.label})`).join(" · ");
    el.alertMsg.textContent = summary;
    el.alertBanner.classList.remove("hidden");
    showToast(`Cảnh báo phát hiện biển số theo dõi: ${summary}`, "error", 5500);
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Lỗi máy chủ (${res.status})`);
    }
    return data;
  }

  // =========================================================================
  // NAVIGATION, THEME & SYSTEM SETTINGS
  // =========================================================================
  function switchView(viewName) {
    state.view = viewName;
    el.navItems.forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    el.views.forEach((s) => s.classList.toggle("active", s.id === `view-${viewName}`));

    if (viewName === "history") {
      loadHistory();
      loadWatchlist();
    } else if (viewName === "dashboard") {
      loadDashboard();
    } else if (viewName === "image") {
      setTimeout(drawImageOverlay, 50);
    } else if (viewName === "video") {
      setTimeout(updateVideoOverlay, 50);
    }
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("vt_theme", theme);
    el.themeText.textContent = theme === "dark" ? "Chuyển Giao diện Sáng" : "Chuyển Giao diện Tối";
  }

  function updateProfileUI(activeKey) {
    state.activeProfile = activeKey;
    el.profileBtns.forEach((b) => b.classList.toggle("active", b.dataset.profile === activeKey));
    el.profileHint.textContent =
      activeKey === "accurate"
        ? "ConvNeXt-Tiny INT8 (~490ms/xe · Chuẩn)"
        : "EfficientNet-B0 (~55ms/xe · Nhanh)";
  }

  async function refreshSystemInfo() {
    try {
      const info = await apiJson("/api/system/info");
      state.samples = Array.isArray(info.samples) ? info.samples : [];
      if (info.active_profile) updateProfileUI(info.active_profile);
      if (info.summary) el.navHistCount.textContent = String(info.summary.total_vehicles || 0);
      renderSamples();
    } catch (_) {
      // ignore initial offline error
    }
  }

  function renderSamples() {
    const imgSamples = state.samples.filter((s) => s.kind === "image");
    if (imgSamples.length) {
      el.imgSampleSection.classList.remove("hidden");
      el.imgSampleGallery.innerHTML = imgSamples
        .slice(0, 12)
        .map(
          (s) => `
          <button type="button" class="sample-thumb-card" data-sample-img="${esc(s.name)}" title="${esc(s.name)}">
            <img src="${esc(s.url)}" alt="${esc(s.name)}" loading="lazy" />
            <div class="sample-thumb-name">${esc(s.name)}</div>
          </button>`
        )
        .join("");
    }

    const vidSamples = state.samples.filter((s) => s.kind === "video");
    if (vidSamples.length) {
      el.vidSampleSection.classList.remove("hidden");
      el.vidSampleList.innerHTML = vidSamples
        .map(
          (s) =>
            `<button type="button" class="btn btn-sm btn-outline" data-sample-vid="${esc(s.name)}">${esc(s.name)}</button>`
        )
        .join("");
    }
  }

  // =========================================================================
  // CANVAS OVERLAY DRAWING (Dùng chung cho Ảnh, Video & Camera)
  // =========================================================================
  function getContainedRect(mw, mh, cw, ch) {
    if (!mw || !mh || !cw || !ch) return { ox: 0, oy: 0, scale: 1 };
    const scale = Math.min(cw / mw, ch / mh);
    return { ox: (cw - mw * scale) / 2, oy: (ch - mh * scale) / 2, scale };
  }

  function syncCanvas(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    return { ctx, cw: rect.width, ch: rect.height };
  }

  function placeLabelNoOverlap(placed, lx, ty, bw, bh, ch) {
    let curY = ty;
    for (let i = 0; i < 6; i++) {
      const top = curY - bh;
      const overlap = placed.some((r) => !(lx + bw <= r.x || lx >= r.x + r.w || curY <= r.y || top >= r.y + r.h));
      if (!overlap) break;
      const nxt = curY + bh + 3;
      curY = nxt <= ch - 2 ? nxt : Math.max(bh, curY - bh - 3);
    }
    placed.push({ x: lx, y: curY - bh, w: bw, h: bh });
    return curY;
  }

  function drawOverlayBoxes(ctx, cw, ch, ox, oy, scale, entries, selectedId, placedLabels) {
    for (const { box, item } of entries) {
      const x1 = ox + box[0] * scale;
      const y1 = oy + box[1] * scale;
      const bw = (box[2] - box[0]) * scale;
      const bh = (box[3] - box[1]) * scale;

      const isSel = selectedId != null && item.id === selectedId;
      const hasWl = Boolean(item.watchlist_hit);
      const color = hasWl ? "#ef4444" : isSel ? "#f59e0b" : item.type === "car" ? "#38bdf8" : "#34d399";

      ctx.lineWidth = isSel || hasWl ? 3 : 2;
      ctx.strokeStyle = color;
      ctx.strokeRect(x1, y1, bw, bh);

      if (isSel) {
        ctx.fillStyle = "rgba(245, 158, 11, 0.14)";
        ctx.fillRect(x1, y1, bw, bh);
      }

      if (item.plate_bbox && item.plate_bbox.length === 4) {
        const px1 = ox + item.plate_bbox[0] * scale;
        const py1 = oy + item.plate_bbox[1] * scale;
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#fde047";
        ctx.strokeRect(px1, py1, (item.plate_bbox[2] - item.plate_bbox[0]) * scale, (item.plate_bbox[3] - item.plate_bbox[1]) * scale);
      }

      const parts = [`#${item.id}`, typeVi(item.type)];
      if (item.brand && item.brand !== "Other") {
        parts.push(`${item.brand} ${Math.round((item.brand_conf || 0) * 100)}%`);
      }
      if (item.plate_valid && item.plate) parts.push(item.plate);
      if (hasWl) parts.push(`[${item.watchlist_hit.label}]`);
      const lbl = parts.join(" · ");

      ctx.font = "600 12px Segoe UI, sans-serif";
      const tw = ctx.measureText(lbl).width;
      const boxW = tw + 12;
      const boxH = 20;
      const lx = Math.max(2, Math.min(cw - boxW - 2, x1));
      const ty = placeLabelNoOverlap(placedLabels, lx, Math.max(boxH, y1), boxW, boxH, ch);
      ctx.fillStyle = color;
      ctx.fillRect(lx, ty - boxH, boxW, boxH);
      ctx.fillStyle = hasWl ? "#ffffff" : "#0b111b";
      ctx.fillText(lbl, lx + 6, ty - 6);
    }
  }

  // =========================================================================
  // VIEW 1: PHÂN TÍCH ẢNH & HÀNG LOẠT
  // =========================================================================
  function activeImgResult() {
    return state.batchItems[state.batchIdx] || null;
  }

  async function runSingleImage({ file = null, sampleName = null }) {
    const fd = new FormData();
    if (file) fd.append("file", file);
    if (sampleName) fd.append("sample_name", sampleName);

    el.imgStageMeta.textContent = "Đang phân tích hình ảnh...";
    try {
      const res = await apiJson("/api/predict/image", { method: "POST", body: fd });
      state.batchItems = [res];
      state.batchIdx = 0;
      state.imgSelectedId = res.vehicles.length ? res.vehicles[0].id : null;
      renderImageView();
      refreshSystemInfo();
      if (res.watchlist_hits && res.watchlist_hits.length) triggerWatchlistAlert(res.watchlist_hits);
      else showToast(`Phân tích xong ${res.image.filename}: ${res.total_vehicles} xe (${res.image.processing_ms} ms)`, "success");
    } catch (err) {
      el.imgStageMeta.textContent = "Lỗi phân tích ảnh";
      showToast(err.message, "error");
    }
  }

  async function runBatchImages(fileList) {
    const files = Array.from(fileList).slice(0, 30);
    if (!files.length) return;
    if (fileList.length > 30) showToast("Chỉ nhận tối đa 30 ảnh mỗi lượt quét.", "warn");

    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    el.imgStageMeta.textContent = `Đang quét hàng loạt ${files.length} ảnh...`;
    showToast(`Đang phân tích ${files.length} ảnh trên CPU...`, "info");

    try {
      const res = await apiJson("/api/predict/batch", { method: "POST", body: fd });
      const validItems = (res.items || []).filter((it) => it.image && !it.error);
      state.batchItems = validItems;
      state.batchIdx = 0;
      state.imgSelectedId = validItems[0] && validItems[0].vehicles.length ? validItems[0].vehicles[0].id : null;
      renderImageView();
      refreshSystemInfo();
      if (res.watchlist_hits && res.watchlist_hits.length) triggerWatchlistAlert(res.watchlist_hits);
      showToast(
        `Đã quét xong ${res.total_images} ảnh: ${res.total_vehicles} xe, ${res.total_plates} biển (${(res.processing_ms / 1000).toFixed(1)}s)`,
        "success",
        4500
      );
    } catch (err) {
      el.imgStageMeta.textContent = "Quét hàng loạt thất bại";
      showToast(err.message, "error");
    }
  }

  function renderImageView() {
    const cur = activeImgResult();
    if (!cur) {
      el.batchStrip.classList.add("hidden");
      el.imgEmptyState.classList.remove("hidden");
      el.imgMediaWrap.classList.add("hidden");
      el.imgZoomBtn.classList.add("hidden");
      el.imgInspectorBox.classList.add("hidden");
      el.imgVehCount.textContent = "0 xe";
      el.imgVehList.innerHTML = `<div class="list-empty">Chưa có phương tiện nào được phân tích.</div>`;
      return;
    }

    el.imgEmptyState.classList.add("hidden");
    el.imgMediaWrap.classList.remove("hidden");
    el.imgZoomBtn.classList.remove("hidden");

    if (state.batchItems.length > 1) {
      el.batchStrip.classList.remove("hidden");
      el.batchStrip.innerHTML = state.batchItems
        .map((it, idx) => {
          const active = idx === state.batchIdx ? "active" : "";
          return `
            <button type="button" class="batch-item ${active}" data-batch-idx="${idx}">
              <img src="${esc(it.image.original_url)}" alt="${esc(it.image.filename)}" />
              <div class="batch-item-meta">${esc(it.image.filename)} (${it.total_vehicles} xe)</div>
            </button>`;
        })
        .join("");
    } else {
      el.batchStrip.classList.add("hidden");
    }

    el.imgPreview.onload = () => drawImageOverlay();
    el.imgPreview.src = cur.image.original_url || "";
    el.imgStageMeta.textContent = `${cur.image.filename} · ${cur.image.width}x${cur.image.height} · ${cur.image.processing_ms} ms · ${cur.total_vehicles} phương tiện`;

    const allVehs = cur.vehicles || [];
    el.imgVehCount.textContent = `${allVehs.length} xe`;

    const filtered = allVehs.filter((v) => {
      if (state.imgFilter === "car" && v.type !== "car") return false;
      if (state.imgFilter === "motorcycle" && v.type !== "motorcycle") return false;
      if (state.imgFilter === "plate" && !v.plate_valid) return false;
      return true;
    });

    if (!filtered.length) {
      el.imgVehList.innerHTML = `<div class="list-empty">${allVehs.length ? "Không có xe khớp bộ lọc." : "Không phát hiện xe nào trong ảnh."}</div>`;
    } else {
      el.imgVehList.innerHTML = filtered.map((v) => renderSideVehicleCard(v, v.id === state.imgSelectedId, false)).join("");
    }

    const sel = allVehs.find((v) => v.id === state.imgSelectedId) || null;
    renderSideInspector(el.imgInspectorBox, sel, false);
    drawImageOverlay();
  }

  function drawImageOverlay() {
    const cur = activeImgResult();
    if (!cur) return;
    const { ctx, cw, ch } = syncCanvas(el.imgOverlay);
    if (!state.imgShowOverlay) return;
    const iw = el.imgPreview.naturalWidth || cur.image.width;
    const ih = el.imgPreview.naturalHeight || cur.image.height;
    const { ox, oy, scale } = getContainedRect(iw, ih, cw, ch);
    const entries = (cur.vehicles || [])
      .filter((v) => v.bbox)
      .sort((a, b) => Number(a.id === state.imgSelectedId) - Number(b.id === state.imgSelectedId))
      .map((v) => ({ box: v.bbox, item: v }));
    drawOverlayBoxes(ctx, cw, ch, ox, oy, scale, entries, state.imgSelectedId, []);
  }

  function renderSideVehicleCard(v, selected, isVideo) {
    const cls = `${selected ? "selected" : ""} ${v.watchlist_hit ? "wl-alert" : ""}`;
    const thumb = v.veh_crop_url ? `<img src="${esc(v.veh_crop_url)}" alt="#${v.id}" loading="lazy" />` : `<span>—</span>`;
    const brandTxt = v.brand && v.brand !== "Other" ? `${esc(v.brand)} ${pct(v.brand_conf)}` : "Khác";
    const plateHtml = v.plate_valid
      ? `<span class="veh-card-plate">${esc(v.plate)}</span>`
      : `<span class="veh-card-plate empty">Chưa đọc được biển</span>`;
    const subRight = isVideo ? `${esc(v.first_seen_str)} → ${esc(v.last_seen_str)}` : `YOLO ${pct(v.det_conf)}`;
    const wlTag = v.watchlist_hit ? `<span class="tag-badge tag-${esc(v.watchlist_hit.severity)}">${esc(v.watchlist_hit.label)}</span>` : "";

    return `
      <div class="veh-card ${cls}" data-veh-id="${v.id}">
        <div class="veh-card-thumb">${thumb}</div>
        <div class="veh-card-body">
          <div class="veh-card-row1">
            <span class="veh-card-title">#${v.id} · ${typeVi(v.type)}</span>
            <span class="muted-sm">${subRight}</span>
          </div>
          <div class="veh-card-row1">
            ${plateHtml}
            <span class="muted-sm">${brandTxt}</span>
          </div>
          ${wlTag ? `<div>${wlTag}</div>` : ""}
        </div>
      </div>`;
  }

  function renderSideInspector(boxEl, item, isVideo) {
    if (!item) {
      boxEl.classList.add("hidden");
      boxEl.innerHTML = "";
      return;
    }
    boxEl.classList.remove("hidden");
    const plateImg = item.plate_crop_url
      ? `<img src="${esc(item.plate_crop_url)}" alt="Biển số" />`
      : `<span class="muted-sm">Chưa cắt được biển</span>`;
    const vehImg = item.veh_crop_url ? `<img src="${esc(item.veh_crop_url)}" alt="Xe" />` : `<span class="muted-sm">—</span>`;
    const top3Html = (item.brand_top3 || [])
      .slice(0, 3)
      .map((t) => `${esc(t.brand)} (${pct(t.confidence)})`)
      .join(" · ");

    boxEl.innerHTML = `
      <div class="insp-crops">
        <div class="insp-crop-box">${vehImg}</div>
        <div class="insp-crop-box">${plateImg}</div>
      </div>
      <div class="insp-summary">
        <div>
          <div class="insp-plate">${esc(item.plate)}</div>
          <div class="muted-sm">${esc(item.plate_color || "Chưa rõ")} · ${esc(item.province || "Chưa rõ")}</div>
        </div>
        <div class="text-right">
          <strong>${esc(item.brand === "Other" ? "Không xác định" : item.brand)}</strong>
          <div class="muted-sm">${item.brand_conf > 0 ? pct(item.brand_conf) : "—"}</div>
        </div>
      </div>
      ${top3Html ? `<div class="muted-sm">Top dự đoán: ${top3Html}</div>` : ""}
      <div class="insp-btns">
        ${isVideo ? `<button type="button" class="btn btn-sm btn-outline" data-jump-best="${item.id}">Tới khung rõ nhất (${fmtMs(item.best_frame_ms)})</button>` : ""}
        ${item.record_id ? `<button type="button" class="btn btn-sm btn-primary" data-edit-rec="${item.record_id}">Sửa thông tin</button>` : ""}
        ${item.plate_valid ? `<button type="button" class="btn btn-sm btn-outline" data-quick-wl="${esc(item.plate)}">+ Cảnh báo biển này</button>` : ""}
      </div>
    `;
  }

  // =========================================================================
  // VIEW 2: PHÂN TÍCH VIDEO
  // =========================================================================
  function stopVideoPoll() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function startVideoJob({ file = null, sampleName = null }) {
    stopVideoPoll();
    const fd = new FormData();
    if (file) fd.append("file", file);
    if (sampleName) fd.append("sample_name", sampleName);
    fd.append("mode", el.vidModeSelect.value);

    el.vidEmptyState.classList.add("hidden");
    el.vidPlayerWrap.classList.add("hidden");
    el.vidMarkerBar.classList.add("hidden");
    el.vidExportMp4Btn.classList.add("hidden");
    el.vidProcessingState.classList.remove("hidden");
    el.vidLivePreviewImg.classList.add("hidden");
    el.vidPreviewWait.classList.remove("hidden");
    el.vidProgLabel.textContent = "Đang tải video lên...";
    el.vidProgPct.textContent = "0%";
    el.vidProgFill.style.width = "2%";
    el.vidStageMeta.textContent = "Đang phân tích video...";
    state.lastPreviewSeq = -1;

    try {
      const data = await apiJson("/api/video", { method: "POST", body: fd });
      state.jobId = data.job_id;
      pollVideoJob(data.job_id);
    } catch (err) {
      el.vidProcessingState.classList.add("hidden");
      el.vidEmptyState.classList.remove("hidden");
      showToast(err.message, "error");
    }
  }

  function pollVideoJob(jobId) {
    stopVideoPoll();
    const tick = async () => {
      try {
        const p = await apiJson(`/api/video/${jobId}/progress`);
        const pctVal = Number(p.progress_pct || 0);
        el.vidProgLabel.textContent = `Đang quét ${p.processed_frames} khung hình (${p.mode_label})`;
        el.vidProgPct.textContent = `${pctVal.toFixed(0)}%`;
        el.vidProgFill.style.width = `${Math.min(100, Math.max(0, pctVal))}%`;
        el.vidProgDetail.textContent = `Đã phát hiện: ${p.tracks_found} phương tiện`;

        if (p.preview_seq > 0 && p.preview_seq !== state.lastPreviewSeq) {
          state.lastPreviewSeq = p.preview_seq;
          el.vidLivePreviewImg.src = `/api/video/${jobId}/preview?v=${p.preview_seq}`;
          el.vidLivePreviewImg.classList.remove("hidden");
          el.vidPreviewWait.classList.add("hidden");
        }

        if (p.status === "done") {
          stopVideoPoll();
          await loadVideoResult(jobId);
        } else if (p.status === "cancelled" || p.status === "error") {
          stopVideoPoll();
          el.vidProcessingState.classList.add("hidden");
          el.vidEmptyState.classList.remove("hidden");
          el.vidStageMeta.textContent = p.status === "cancelled" ? "Đã hủy phân tích" : "Lỗi phân tích video";
          showToast(p.error || "Tác vụ đã dừng.", p.status === "error" ? "error" : "warn");
        }
      } catch (_) {
        // retry on next tick
      }
    };
    tick();
    state.pollTimer = setInterval(tick, 450);
  }

  async function loadVideoResult(jobId) {
    try {
      const data = await apiJson(`/api/video/${jobId}/result`);
      state.videoResult = data;
      state.vidSelectedId = data.tracks.length ? data.tracks[0].id : null;

      el.vidProcessingState.classList.add("hidden");
      el.vidEmptyState.classList.add("hidden");
      el.vidPlayerWrap.classList.remove("hidden");
      el.vidMarkerBar.classList.remove("hidden");
      el.vidExportMp4Btn.href = data.export_video_url;
      el.vidExportMp4Btn.classList.remove("hidden");

      const v = data.video;
      el.vidStageMeta.textContent = `${v.filename} · ${v.width}x${v.height} · ${v.duration_str} · Quét ${v.sampled_frames} khung trong ${v.processing_sec}s`;

      el.vidPlayer.src = data.media_url;
      el.vidPlayer.load();

      renderVideoMarkers();
      renderVideoList();
      startVideoOverlayLoop();
      refreshSystemInfo();

      if (data.watchlist_hits && data.watchlist_hits.length) triggerWatchlistAlert(data.watchlist_hits);
      else showToast(`Hoàn tất phân tích video: phát hiện ${data.total_vehicles} phương tiện!`, "success");
    } catch (err) {
      el.vidProcessingState.classList.add("hidden");
      el.vidEmptyState.classList.remove("hidden");
      showToast(err.message, "error");
    }
  }

  function renderVideoMarkers() {
    if (!state.videoResult) return;
    const dur = Math.max(100, Number(state.videoResult.video.duration_ms || 1000));
    const tracks = state.videoResult.tracks || [];
    const dotsHtml = tracks
      .map((tr) => {
        const left = Math.max(1, Math.min(99, (tr.best_frame_ms / dur) * 100));
        const sel = tr.id === state.vidSelectedId ? "selected" : "";
        const title = `#${tr.id} ${typeVi(tr.type)} · ${tr.brand}${tr.plate_valid ? " · " + tr.plate : ""} (${fmtMs(tr.best_frame_ms)})`;
        return `<div class="marker-dot ${tr.type} ${sel}" data-marker-id="${tr.id}" style="left:${left.toFixed(2)}%" title="${esc(title)}"></div>`;
      })
      .join("");
    el.vidMarkerTrack.innerHTML = `${dotsHtml}<div class="marker-playhead" id="vid-playhead"></div>`;
  }

  function renderVideoList() {
    if (!state.videoResult) return;
    const all = state.videoResult.tracks || [];
    el.vidVehCount.textContent = `${all.length} xe`;
    const q = state.vidSearch.trim().toLowerCase();
    const filtered = all.filter((tr) => {
      if (state.vidFilter === "car" && tr.type !== "car") return false;
      if (state.vidFilter === "motorcycle" && tr.type !== "motorcycle") return false;
      if (state.vidFilter === "plate" && !tr.plate_valid) return false;
      if (q) {
        const hay = `#${tr.id} ${tr.brand} ${tr.plate} ${tr.province || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (!filtered.length) {
      el.vidVehList.innerHTML = `<div class="list-empty">Không có xe khớp bộ lọc.</div>`;
    } else {
      el.vidVehList.innerHTML = filtered.map((tr) => renderSideVehicleCard(tr, tr.id === state.vidSelectedId, true)).join("");
    }
    const sel = all.find((tr) => tr.id === state.vidSelectedId) || null;
    renderSideInspector(el.vidInspectorBox, sel, true);
  }

  function selectVideoTrack(id, seek = true) {
    if (!state.videoResult) return;
    const tr = (state.videoResult.tracks || []).find((x) => x.id === id) || null;
    state.vidSelectedId = tr ? tr.id : null;
    renderVideoMarkers();
    renderVideoList();
    if (tr && seek) {
      el.vidPlayer.pause();
      el.vidPlayer.currentTime = Math.max(0, (tr.best_frame_ms ?? tr.first_seen_ms ?? 0) / 1000.0);
      updateVideoOverlay();
    }
  }

  function interpBox(timeline, tMs) {
    if (!timeline || !timeline.length) return null;
    if (tMs < timeline[0].t_ms - 220 || tMs > timeline[timeline.length - 1].t_ms + 220) return null;
    if (tMs <= timeline[0].t_ms) return timeline[0].bbox;
    if (tMs >= timeline[timeline.length - 1].t_ms) return timeline[timeline.length - 1].bbox;
    for (let i = 0; i < timeline.length - 1; i++) {
      const a = timeline[i], b = timeline[i + 1];
      if (tMs >= a.t_ms && tMs <= b.t_ms) {
        if (b.t_ms - a.t_ms > 550) {
          return Math.abs(tMs - a.t_ms) < 220 ? a.bbox : Math.abs(b.t_ms - tMs) < 220 ? b.bbox : null;
        }
        const alpha = b.t_ms > a.t_ms ? (tMs - a.t_ms) / (b.t_ms - a.t_ms) : 0;
        return [0, 1, 2, 3].map((k) => a.bbox[k] + (b.bbox[k] - a.bbox[k]) * alpha);
      }
    }
    return null;
  }

  function updateVideoOverlay() {
    if (!state.videoResult) return;
    const vid = el.vidPlayer;
    const durMs = Math.max(100, Number(state.videoResult.video.duration_ms || 1000));
    const curMs = (vid.currentTime || 0) * 1000.0;
    el.vidClock.textContent = `${fmtMs(curMs)} / ${fmtMs(durMs)}`;

    const ph = $("vid-playhead");
    if (ph) {
      ph.style.left = `${Math.max(0, Math.min(100, (curMs / durMs) * 100))}%`;
    }

    const { ctx, cw, ch } = syncCanvas(el.vidOverlay);
    if (!state.vidShowOverlay) return;

    const vw = vid.videoWidth || state.videoResult.video.width;
    const vh = vid.videoHeight || state.videoResult.video.height;
    const { ox, oy, scale } = getContainedRect(vw, vh, cw, ch);

    const entries = [];
    for (const tr of state.videoResult.tracks || []) {
      const bx = interpBox(tr.timeline, curMs);
      if (bx) entries.push({ box: bx, item: tr });
    }
    entries.sort((a, b) => Number(a.item.id === state.vidSelectedId) - Number(b.item.id === state.vidSelectedId));
    drawOverlayBoxes(ctx, cw, ch, ox, oy, scale, entries, state.vidSelectedId, []);
  }

  function startVideoOverlayLoop() {
    if (state.vidRafId) cancelAnimationFrame(state.vidRafId);
    const loop = () => {
      if (state.view === "video" && state.videoResult) updateVideoOverlay();
      state.vidRafId = requestAnimationFrame(loop);
    };
    state.vidRafId = requestAnimationFrame(loop);
  }

  // =========================================================================
  // VIEW 3: CAMERA TRỰC TIẾP (WEBCAM HOẶC GIẢ LẬP MP4)
  // =========================================================================
  function stopCamera() {
    state.camRunning = false;
    if (state.camTimer) {
      clearTimeout(state.camTimer);
      state.camTimer = null;
    }
    if (state.camStream) {
      state.camStream.getTracks().forEach((t) => t.stop());
      state.camStream = null;
    }
    if (state.camSimUrl) {
      URL.revokeObjectURL(state.camSimUrl);
      state.camSimUrl = null;
    }
    el.camVideo.srcObject = null;
    el.camVideo.removeAttribute("src");
    el.camVideo.load();
    el.camStopBtn.classList.add("hidden");
    el.camMediaWrap.classList.add("hidden");
    el.camEmptyState.classList.remove("hidden");
    el.camStageMeta.textContent = "Đã dừng nguồn Camera";
  }

  async function startWebcam() {
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast("Trình duyệt không hỗ trợ Webcam hoặc thiếu quyền truy cập.", "error");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      state.camStream = stream;
      state.camRunning = true;
      el.camVideo.loop = false;
      el.camVideo.srcObject = stream;
      el.camEmptyState.classList.add("hidden");
      el.camMediaWrap.classList.remove("hidden");
      el.camStopBtn.classList.remove("hidden");
      el.camStageMeta.textContent = "Đang chạy Webcam trực tiếp...";
      scheduleNextCameraFrame();
    } catch (err) {
      showToast(`Không mở được Webcam: ${err.message}`, "error");
    }
  }

  function startSimCamera(file) {
    stopCamera();
    const url = URL.createObjectURL(file);
    state.camSimUrl = url;
    state.camRunning = true;
    el.camVideo.srcObject = null;
    el.camVideo.src = url;
    el.camVideo.loop = true;
    el.camVideo.play().catch(() => {});
    el.camEmptyState.classList.add("hidden");
    el.camMediaWrap.classList.remove("hidden");
    el.camStopBtn.classList.remove("hidden");
    el.camStageMeta.textContent = `Luồng giả lập Camera: ${file.name}`;
    scheduleNextCameraFrame();
  }

  function scheduleNextCameraFrame() {
    if (!state.camRunning) return;
    state.camTimer = setTimeout(processCameraTick, 480);
  }

  async function processCameraTick() {
    if (!state.camRunning) return;
    const vid = el.camVideo;
    if (!vid.videoWidth || !vid.videoHeight || vid.paused || vid.ended) {
      scheduleNextCameraFrame();
      return;
    }
    if (state.camInFlight) {
      scheduleNextCameraFrame();
      return;
    }

    state.camInFlight = true;
    try {
      const buf = el.camCaptureBuf;
      const vw = vid.videoWidth;
      const vh = vid.videoHeight;
      const scaleSend = Math.min(1.0, 720 / Math.max(vw, vh));
      buf.width = Math.max(1, Math.round(vw * scaleSend));
      buf.height = Math.max(1, Math.round(vh * scaleSend));
      buf.getContext("2d").drawImage(vid, 0, 0, buf.width, buf.height);

      const blob = await new Promise((resolve) => buf.toBlob(resolve, "image/jpeg", 0.82));
      if (blob && state.camRunning) {
        const fd = new FormData();
        fd.append("file", blob, "frame.jpg");
        fd.append("auto_save", el.camAutosave.checked ? "true" : "false");
        const res = await apiJson("/api/predict/frame", { method: "POST", body: fd });

        const { ctx, cw, ch } = syncCanvas(el.camOverlay);
        const { ox, oy, scale } = getContainedRect(res.image.width, res.image.height, cw, ch);
        const entries = (res.vehicles || []).map((v) => ({ box: v.bbox, item: v }));
        drawOverlayBoxes(ctx, cw, ch, ox, oy, scale, entries, null, []);

        el.camStageMeta.textContent = `Camera đang chạy · ${res.image.processing_ms} ms/khung · Phát hiện ${res.total_vehicles} xe`;
        if (res.watchlist_hits && res.watchlist_hits.length) triggerWatchlistAlert(res.watchlist_hits);

        if (res.newly_logged > 0) {
          refreshSystemInfo();
          res.vehicles
            .filter((v) => v.record_id)
            .forEach((v) => {
              state.camFeed.unshift(v);
            });
          state.camFeed = state.camFeed.slice(0, 30);
          renderCameraFeed();
        }
      }
    } catch (_) {
      // ignore transient frame error
    } finally {
      state.camInFlight = false;
      scheduleNextCameraFrame();
    }
  }

  function renderCameraFeed() {
    el.camLogCount.textContent = `${state.camFeed.length} lượt`;
    if (!state.camFeed.length) {
      el.camFeedList.innerHTML = `<div class="list-empty">Chưa có biển số mới được tự động ghi nhận.</div>`;
      return;
    }
    el.camFeedList.innerHTML = state.camFeed.map((v) => renderSideVehicleCard(v, false, false)).join("");
  }

  // =========================================================================
  // VIEW 4: NHẬT KÝ & WATCHLIST
  // =========================================================================
  function getHistoryQuery() {
    const p = new URLSearchParams();
    if (el.histSearch.value.trim()) p.set("q", el.histSearch.value.trim());
    if (el.histType.value !== "all") p.set("vehicle_type", el.histType.value);
    if (el.histColor.value !== "all") p.set("plate_color", el.histColor.value);
    if (el.histSource.value !== "all") p.set("source_type", el.histSource.value);
    if (el.histWlOnly.checked) p.set("watchlist_only", "true");
    return p.toString();
  }

  async function loadHistory() {
    try {
      const qs = getHistoryQuery();
      const data = await apiJson(`/api/history?${qs}`);
      state.historyItems = data.items || [];
      el.navHistCount.textContent = String(data.total || 0);
      renderHistoryTable();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderHistoryTable() {
    if (!state.historyItems.length) {
      el.histTableBody.innerHTML = `<tr><td colspan="7" class="table-empty">Chưa có bản ghi nào khớp bộ lọc.</td></tr>`;
      return;
    }
    el.histTableBody.innerHTML = state.historyItems
      .map((it) => {
        const imgTag = it.veh_crop_url
          ? `<img class="table-thumb clickable-zoom" src="${esc(it.veh_crop_url)}" alt="#${it.id}" data-zoom-src="${esc(it.veh_crop_url)}" />`
          : `<span class="muted-sm">—</span>`;
        const plateHtml = it.plate_valid
          ? `<strong class="veh-card-plate">${esc(it.plate_display)}</strong>`
          : `<span class="muted-sm">Không đọc được</span>`;
        const typeCls = it.vehicle_type === "car" ? "tag-car" : "tag-bike";
        const wlHtml = it.watchlist_hit
          ? `<span class="tag-badge tag-${esc(it.watchlist_hit.severity)}">${esc(it.watchlist_hit.label)}</span>`
          : it.edited_manually
          ? `<span class="muted-sm">Đã sửa tay</span>`
          : `<span class="muted-sm">Bình thường</span>`;

        return `
          <tr>
            <td>${imgTag}</td>
            <td>${plateHtml}</td>
            <td>
              <span class="tag-badge ${typeCls}">${typeVi(it.vehicle_type)}</span>
              <div><strong>${esc(it.brand)}</strong> <span class="muted-sm">${pct(it.brand_conf)}</span></div>
            </td>
            <td>
              <div>${esc(it.province)}</div>
              <div class="muted-sm">Biển ${esc(it.plate_color)}</div>
            </td>
            <td>
              <div>${sourceVi(it.source_type)} · <span class="muted-sm">${esc(it.source_name)}</span></div>
              <div class="muted-sm">${esc(it.created_at)}</div>
            </td>
            <td>${wlHtml}</td>
            <td class="text-right">
              <button type="button" class="btn btn-sm btn-outline" data-edit-rec="${it.id}">Sửa</button>
              <button type="button" class="btn btn-sm btn-danger-outline" data-del-rec="${it.id}">Xóa</button>
            </td>
          </tr>`;
      })
      .join("");
  }

  async function loadWatchlist() {
    try {
      const data = await apiJson("/api/watchlist");
      const items = data.items || [];
      el.wlCount.textContent = `${items.length} biển`;
      if (!items.length) {
        el.wlTableBody.innerHTML = `<tr><td colspan="5" class="table-empty">Chưa có biển số nào trong danh sách theo dõi.</td></tr>`;
        return;
      }
      el.wlTableBody.innerHTML = items
        .map(
          (w) => `
          <tr>
            <td><strong class="veh-card-plate">${esc(w.plate_display)}</strong></td>
            <td><strong>${esc(w.label)}</strong></td>
            <td><span class="tag-badge tag-${esc(w.severity)}">${w.severity === "alert" ? "Cảnh báo đỏ" : w.severity === "vip" ? "Ưu tiên vàng" : "Thông tin"}</span></td>
            <td class="muted-sm">${esc(w.note || "—")}</td>
            <td class="text-right">
              <button type="button" class="btn btn-sm btn-danger-outline" data-del-wl="${w.id}">Xóa</button>
            </td>
          </tr>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // =========================================================================
  // VIEW 5: THỐNG KÊ TỔNG QUAN
  // =========================================================================
  async function loadDashboard() {
    try {
      const d = await apiJson("/api/dashboard");
      const s = d.summary || {};
      el.navHistCount.textContent = String(s.total_vehicles || 0);
      el.kpiTotal.textContent = String(s.total_vehicles || 0);
      el.kpiSplit.textContent = `${s.cars || 0} Ô tô · ${s.motorcycles || 0} Xe máy`;
      el.kpiPlateRate.textContent = `${s.plate_rate_pct || 0}%`;
      el.kpiPlateCnt.textContent = `${s.plates_valid || 0} biển hợp lệ`;
      el.kpiWlHits.textContent = String(s.watchlist_hits || 0);
      el.kpiWlRules.textContent = `Đang theo dõi ${s.watchlist_rules || 0} biển`;

      const topB = d.top_brands && d.top_brands[0];
      el.kpiTopBrand.textContent = topB ? topB.brand : "—";
      el.kpiTopBrandCnt.textContent = topB ? `${topB.count} lượt xuất hiện` : "Chưa có dữ liệu";

      const maxB = topB ? topB.count : 1;
      el.chartBrands.innerHTML = (d.top_brands || []).length
        ? d.top_brands
            .map(
              (b) => `
            <div class="bar-row">
              <span><strong>${esc(b.brand)}</strong></span>
              <div class="bar-track"><div class="bar-fill" style="width:${((b.count / maxB) * 100).toFixed(1)}%"></div></div>
              <span class="text-right muted-sm">${b.count}</span>
            </div>`
            )
            .join("")
        : `<div class="list-empty">Chưa có dữ liệu hãng xe.</div>`;

      const maxP = d.top_provinces && d.top_provinces[0] ? d.top_provinces[0].count : 1;
      el.chartProvinces.innerHTML = (d.top_provinces || []).length
        ? d.top_provinces
            .map(
              (p) => `
            <div class="bar-row">
              <span>${esc(p.province)}</span>
              <div class="bar-track"><div class="bar-fill green" style="width:${((p.count / maxP) * 100).toFixed(1)}%"></div></div>
              <span class="text-right muted-sm">${p.count}</span>
            </div>`
            )
            .join("")
        : `<div class="list-empty">Chưa có dữ liệu tỉnh thành.</div>`;

      el.chartColors.innerHTML = (d.plate_colors || [])
        .map((c) => `<span class="color-stat-pill">Biển ${esc(c.color)}: ${c.count}</span>`)
        .join("");

      el.dashRecentGrid.innerHTML = (d.recent || []).length
        ? d.recent
            .map(
              (r) => `
            <div class="recent-item">
              ${r.veh_crop_url ? `<img src="${esc(r.veh_crop_url)}" alt="#${r.id}" />` : ""}
              <div>
                <div class="veh-card-plate">${esc(r.plate_display)}</div>
                <div><strong>${esc(r.brand)}</strong> · ${typeVi(r.vehicle_type)}</div>
                <div class="muted-sm">${esc(r.created_at)}</div>
              </div>
            </div>`
            )
            .join("")
        : `<div class="list-empty">Chưa có phương tiện nào được ghi nhận.</div>`;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // =========================================================================
  // MODALS (EDIT & ZOOM)
  // =========================================================================
  function findRecordById(recId) {
    let rec = state.historyItems.find((x) => x.id === recId);
    if (rec) return rec;
    const curImg = activeImgResult();
    if (curImg) {
      const v = (curImg.vehicles || []).find((x) => x.record_id === recId);
      if (v) {
        return {
          id: v.record_id,
          vehicle_type: v.type,
          brand: v.brand,
          plate_display: v.plate,
          plate_color: v.plate_color,
          province: v.province,
          note: "",
          veh_crop_url: v.veh_crop_url,
          plate_crop_url: v.plate_crop_url,
        };
      }
    }
    if (state.videoResult) {
      const tr = (state.videoResult.tracks || []).find((x) => x.record_id === recId);
      if (tr) {
        return {
          id: tr.record_id,
          vehicle_type: tr.type,
          brand: tr.brand,
          plate_display: tr.plate,
          plate_color: tr.plate_color,
          province: tr.province,
          note: "",
          veh_crop_url: tr.veh_crop_url,
          plate_crop_url: tr.plate_crop_url,
        };
      }
    }
    return null;
  }

  function openEditModal(recId) {
    const rec = findRecordById(recId);
    if (!rec) return;
    state.editingRecord = rec;
    el.editRecordId.value = String(rec.id);
    el.editType.value = rec.vehicle_type || "car";
    el.editBrand.value = rec.brand || "";
    el.editPlate.value = rec.plate_display === "Không đọc được" ? "" : rec.plate_display || "";
    el.editColor.value = rec.plate_color || "Chưa rõ";
    el.editProvince.value = rec.province === "Chưa rõ" ? "" : rec.province || "";
    el.editNote.value = rec.note || "";

    el.editVehImg.src = rec.veh_crop_url || "";
    if (rec.plate_crop_url) {
      el.editPlateImg.src = rec.plate_crop_url;
      el.editPlateImg.classList.remove("hidden");
      el.editNoPlate.classList.add("hidden");
    } else {
      el.editPlateImg.classList.add("hidden");
      el.editNoPlate.classList.remove("hidden");
    }
    el.editModal.classList.remove("hidden");
  }

  function closeEditModal() {
    el.editModal.classList.add("hidden");
    state.editingRecord = null;
  }

  function openZoom(srcUrl) {
    if (!srcUrl) return;
    el.zoomImg.src = srcUrl;
    el.zoomModal.classList.remove("hidden");
  }

  function closeZoom() {
    el.zoomModal.classList.add("hidden");
    el.zoomImg.src = "";
  }

  function closeCompareModal() {
    el.compareModal.classList.add("hidden");
  }

  function formatTop3Hint(top3) {
    if (!Array.isArray(top3) || !top3.length) return "";
    return top3.map((x) => `${esc(x.brand)} (${pct(x.conf)})`).join(" · ");
  }

  async function runModelComparison() {
    const cur = activeImgResult();
    const fd = new FormData();
    let label = "";

    if (cur && cur.image && cur.image.original_url) {
      fd.append("image_data_url", cur.image.original_url);
      label = cur.image.filename || "Ảnh hiện tại";
    } else {
      const imgSample = state.samples.find((s) => s.kind === "image");
      if (!imgSample) {
        showToast("Vui lòng chọn hoặc kéo 1 ảnh vào trước khi so sánh 2 mô hình.", "warn");
        return;
      }
      fd.append("sample_name", imgSample.name);
      label = imgSample.name;
    }

    el.compareModal.classList.remove("hidden");
    el.compareModalBody.innerHTML = `<div class="list-empty">Đang chạy song song EfficientNet-B0 và ConvNeXt-Tiny INT8 trên "${esc(label)}"...</div>`;

    try {
      const res = await apiJson("/api/predict/compare", { method: "POST", body: fd });
      const vehicles = Array.isArray(res.vehicles) ? res.vehicles : [];
      const agreeCnt = vehicles.filter((v) => v.agree).length;
      const agreeText = vehicles.length ? `${agreeCnt}/${vehicles.length} xe đồng thuận` : "0 xe phát hiện";

      const rowsHtml = vehicles.length
        ? vehicles
            .map((v) => {
              const fast = v.fast || {};
              const acc = v.accurate || {};
              const typeBadge = v.type === "car" ? `<span class="tag-badge tag-car">Ô tô</span>` : `<span class="tag-badge tag-bike">Xe máy</span>`;
              const matchBadge = v.agree
                ? `<span class="tag-badge tag-bike">Đồng thuận</span>`
                : `<span class="tag-badge tag-vip">Khác biệt</span>`;
              return `
                <tr>
                  <td>${v.crop_url ? `<img class="table-thumb" src="${esc(v.crop_url)}" alt="Xe ${esc(v.id)}" />` : `#${esc(v.id)}`}</td>
                  <td>
                    <div>${typeBadge}</div>
                    <div style="margin-top:4px;font-weight:700;font-size:12px;">${v.plate ? esc(v.plate) : `<span style="color:var(--muted)">Không rõ biển</span>`}</div>
                  </td>
                  <td>
                    <div style="font-weight:700;">${esc(fast.brand || "Không rõ")} <span style="color:var(--muted);font-weight:500;">(${pct(fast.conf)})</span></div>
                    <div style="font-size:11px;color:var(--muted);margin-top:2px;">${fast.ms ?? "-"} ms · ${formatTop3Hint(fast.top3)}</div>
                  </td>
                  <td>
                    <div style="font-weight:700;">${esc(acc.brand || "Không rõ")} <span style="color:var(--muted);font-weight:500;">(${pct(acc.conf)})</span></div>
                    <div style="font-size:11px;color:var(--muted);margin-top:2px;">${acc.ms ?? "-"} ms · ${formatTop3Hint(acc.top3)}</div>
                  </td>
                  <td>${matchBadge}</td>
                </tr>`;
            })
            .join("")
        : `<tr><td colspan="5" class="table-empty">Không phát hiện được phương tiện nào trong ảnh này.</td></tr>`;

      el.compareModalBody.innerHTML = `
        <div style="font-size:12.5px;color:var(--muted);">
          Ảnh kiểm thử: <strong style="color:var(--text)">${esc(res.filename)}</strong> · Dò xe &amp; Biển số (YOLO): <strong>${res.det_ms} ms</strong> · Kết quả: <strong>${agreeText}</strong>
        </div>
        <div class="compare-banner">
          <div class="compare-stat">
            <span style="font-size:11.5px;color:var(--muted);">Mô hình 1 · EfficientNet-B0 (Fast)</span>
            <strong>${res.fast_ms} ms</strong>
          </div>
          <div class="compare-stat">
            <span style="font-size:11.5px;color:var(--muted);">Mô hình 2 · ConvNeXt-Tiny INT8</span>
            <strong>${res.accurate_ms} ms</strong>
          </div>
          <div class="compare-stat">
            <span style="font-size:11.5px;color:var(--muted);">Tỉ lệ tốc độ (EffNet vs ConvNeXt)</span>
            <strong>${res.speedup}x</strong>
          </div>
        </div>
        <div class="table-scroll" style="max-height:52vh;border:1px solid var(--border);border-radius:8px;">
          <table class="data-table">
            <thead>
              <tr>
                <th>Ảnh xe</th>
                <th>Loại &amp; Biển số</th>
                <th>EfficientNet-B0 (Nhanh)</th>
                <th>ConvNeXt-Tiny INT8 (Chuẩn)</th>
                <th>Đối sánh</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>`;
    } catch (err) {
      el.compareModalBody.innerHTML = `<div class="list-empty" style="color:var(--danger);">Lỗi đối sánh: ${esc(err.message)}</div>`;
      showToast(err.message, "error");
    }
  }

  // =========================================================================
  // EVENT WIRING
  // =========================================================================
  el.navItems.forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.view)));

  el.themeBtn.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(cur === "dark" ? "light" : "dark");
  });

  el.profileBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = btn.dataset.profile;
      if (target === state.activeProfile) return;
      try {
        const res = await apiJson("/api/settings/profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ profile: target }),
        });
        updateProfileUI(res.active_profile);
        showToast(
          res.active_profile === "accurate"
            ? "Đã chuyển sang ConvNeXt-Tiny INT8 (Chính xác tối đa)."
            : "Đã chuyển sang EfficientNet-B0 (Tốc độ cao).",
          "success"
        );
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  el.alertClose.addEventListener("click", () => el.alertBanner.classList.add("hidden"));
  el.alertGotoHist.addEventListener("click", () => {
    el.alertBanner.classList.add("hidden");
    switchView("history");
  });

  // Image events
  el.emptySingleBtn.addEventListener("click", () => el.singleImgInput.click());
  el.emptyBatchBtn.addEventListener("click", () => el.batchImgInput.click());
  el.singleImgInput.addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) runSingleImage({ file: f });
    e.target.value = "";
  });
  el.batchImgInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files.length === 1) runSingleImage({ file: e.target.files[0] });
    else if (e.target.files && e.target.files.length > 1) runBatchImages(e.target.files);
    e.target.value = "";
  });

  el.imgSampleGallery.addEventListener("click", (e) => {
    const card = e.target.closest("[data-sample-img]");
    if (card) runSingleImage({ sampleName: card.dataset.sampleImg });
  });

  el.imgDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    el.imgDropzone.classList.add("dragover");
  });
  el.imgDropzone.addEventListener("dragleave", () => el.imgDropzone.classList.remove("dragover"));
  el.imgDropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    el.imgDropzone.classList.remove("dragover");
    const files = e.dataTransfer && e.dataTransfer.files;
    if (!files || !files.length) return;
    if (files.length === 1) runSingleImage({ file: files[0] });
    else runBatchImages(files);
  });

  el.batchStrip.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-batch-idx]");
    if (!btn) return;
    state.batchIdx = Number(btn.dataset.batchIdx);
    const cur = activeImgResult();
    state.imgSelectedId = cur && cur.vehicles.length ? cur.vehicles[0].id : null;
    renderImageView();
  });

  el.imgOverlayToggle.addEventListener("change", () => {
    state.imgShowOverlay = el.imgOverlayToggle.checked;
    drawImageOverlay();
  });

  el.imgOverlay.addEventListener("click", (e) => {
    const cur = activeImgResult();
    if (!cur) return;
    const rect = el.imgOverlay.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;
    const iw = el.imgPreview.naturalWidth || cur.image.width;
    const ih = el.imgPreview.naturalHeight || cur.image.height;
    const { ox, oy, scale } = getContainedRect(iw, ih, rect.width, rect.height);
    const imgX = (cx - ox) / scale;
    const imgY = (cy - oy) / scale;
    const hit = (cur.vehicles || []).find((v) => v.bbox && imgX >= v.bbox[0] && imgX <= v.bbox[2] && imgY >= v.bbox[1] && imgY <= v.bbox[3]);
    if (hit) {
      state.imgSelectedId = hit.id;
      renderImageView();
    }
  });

  el.imgFilterChips.forEach((c) => {
    c.addEventListener("click", () => {
      el.imgFilterChips.forEach((x) => x.classList.remove("active"));
      c.classList.add("active");
      state.imgFilter = c.dataset.imgFilter;
      renderImageView();
    });
  });

  el.imgVehList.addEventListener("click", (e) => {
    const card = e.target.closest("[data-veh-id]");
    if (!card) return;
    state.imgSelectedId = Number(card.dataset.vehId);
    renderImageView();
  });

  el.imgZoomBtn.addEventListener("click", () => {
    const cur = activeImgResult();
    if (!cur) return;
    if (state.imgShowOverlay && el.imgPreview.naturalWidth) {
      const tmp = document.createElement("canvas");
      tmp.width = el.imgPreview.naturalWidth;
      tmp.height = el.imgPreview.naturalHeight;
      const ctx = tmp.getContext("2d");
      ctx.drawImage(el.imgPreview, 0, 0);
      const entries = (cur.vehicles || []).filter((v) => v.bbox).map((v) => ({ box: v.bbox, item: v }));
      drawOverlayBoxes(ctx, tmp.width, tmp.height, 0, 0, 1, entries, state.imgSelectedId, []);
      openZoom(tmp.toDataURL("image/jpeg", 0.92));
    } else {
      openZoom(cur.image.original_url);
    }
  });

  // Video events
  el.vidEmptyPickBtn.addEventListener("click", () => el.vidUploadInput.click());
  el.vidUploadInput.addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) startVideoJob({ file: f });
    e.target.value = "";
  });
  el.vidSampleList.addEventListener("click", (e) => {
    const b = e.target.closest("[data-sample-vid]");
    if (b) startVideoJob({ sampleName: b.dataset.sampleVid });
  });
  el.vidDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    el.vidDropzone.classList.add("dragover");
  });
  el.vidDropzone.addEventListener("dragleave", () => el.vidDropzone.classList.remove("dragover"));
  el.vidDropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    el.vidDropzone.classList.remove("dragover");
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) startVideoJob({ file: f });
  });
  el.vidCancelBtn.addEventListener("click", async () => {
    if (!state.jobId) return;
    try {
      await apiJson(`/api/video/${state.jobId}/cancel`, { method: "POST" });
    } catch (_) {}
  });
  el.vidOverlayToggle.addEventListener("change", () => {
    state.vidShowOverlay = el.vidOverlayToggle.checked;
    updateVideoOverlay();
  });
  el.vidSearch.addEventListener("input", () => {
    state.vidSearch = el.vidSearch.value;
    renderVideoList();
  });
  el.vidFilterChips.forEach((c) => {
    c.addEventListener("click", () => {
      el.vidFilterChips.forEach((x) => x.classList.remove("active"));
      c.classList.add("active");
      state.vidFilter = c.dataset.vidFilter;
      renderVideoList();
    });
  });
  el.vidVehList.addEventListener("click", (e) => {
    const card = e.target.closest("[data-veh-id]");
    if (card) selectVideoTrack(Number(card.dataset.vehId), true);
  });
  el.vidMarkerTrack.addEventListener("click", (e) => {
    if (!state.videoResult) return;
    const dot = e.target.closest("[data-marker-id]");
    if (dot) {
      selectVideoTrack(Number(dot.dataset.markerId), true);
      return;
    }
    const rect = el.vidMarkerTrack.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
    const durMs = Number(state.videoResult.video.duration_ms || 0);
    el.vidPlayer.currentTime = (durMs * frac) / 1000.0;
    updateVideoOverlay();
  });
  el.vidPlayer.addEventListener("loadedmetadata", updateVideoOverlay);
  el.vidPlayer.addEventListener("seeked", updateVideoOverlay);
  el.vidPlayer.addEventListener("timeupdate", updateVideoOverlay);

  // Camera events
  el.camStartBtn.addEventListener("click", startWebcam);
  el.camEmptyWebcamBtn.addEventListener("click", startWebcam);
  el.camEmptySimBtn.addEventListener("click", () => el.camSimInput.click());
  el.camSimInput.addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) startSimCamera(f);
    e.target.value = "";
  });
  el.camStopBtn.addEventListener("click", stopCamera);

  // History & Watchlist events
  el.subtabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      el.subtabBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      el.subtabPanes.forEach((p) => p.classList.toggle("active", p.id === `subtab-${btn.dataset.subtab}`));
      if (btn.dataset.subtab === "records") loadHistory();
      else loadWatchlist();
    });
  });

  let histSearchTimer = null;
  el.histSearch.addEventListener("input", () => {
    clearTimeout(histSearchTimer);
    histSearchTimer = setTimeout(loadHistory, 250);
  });
  [el.histType, el.histColor, el.histSource, el.histWlOnly].forEach((ctrl) =>
    ctrl.addEventListener("change", loadHistory)
  );
  el.histRefreshBtn.addEventListener("click", loadHistory);
  el.histExportBtn.addEventListener("click", () => {
    const qs = getHistoryQuery();
    window.location.href = `/api/history/export?${qs}`;
  });
  el.histClearBtn.addEventListener("click", async () => {
    if (!state.histClearArmed) {
      state.histClearArmed = true;
      el.histClearBtn.textContent = "Bấm lần nữa để XÓA HẾT";
      clearTimeout(state.histClearTimer);
      state.histClearTimer = setTimeout(() => {
        state.histClearArmed = false;
        el.histClearBtn.textContent = "Xóa tất cả";
      }, 3500);
      return;
    }
    state.histClearArmed = false;
    el.histClearBtn.textContent = "Xóa tất cả";
    try {
      await apiJson("/api/history", { method: "DELETE" });
      showToast("Đã xóa toàn bộ nhật ký.", "warn");
      loadHistory();
      refreshSystemInfo();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el.wlForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiJson("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plate_display: el.wlPlateInput.value,
          label: el.wlLabelInput.value,
          severity: el.wlSeveritySelect.value,
          note: el.wlNoteInput.value,
        }),
      });
      el.wlForm.reset();
      showToast("Đã thêm biển số vào Danh sách Theo dõi!", "success");
      loadWatchlist();
      loadHistory();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Delegated actions across Inspector & Tables
  document.addEventListener("click", async (e) => {
    const jumpBtn = e.target.closest("[data-jump-best]");
    if (jumpBtn) {
      selectVideoTrack(Number(jumpBtn.dataset.jumpBest), true);
      return;
    }
    const editBtn = e.target.closest("[data-edit-rec]");
    if (editBtn) {
      openEditModal(Number(editBtn.dataset.editRec));
      return;
    }
    const delRecBtn = e.target.closest("[data-del-rec]");
    if (delRecBtn) {
      const id = Number(delRecBtn.dataset.delRec);
      try {
        await apiJson(`/api/history/${id}`, { method: "DELETE" });
        showToast("Đã xóa bản ghi.", "success");
        loadHistory();
        refreshSystemInfo();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }
    const delWlBtn = e.target.closest("[data-del-wl]");
    if (delWlBtn) {
      const id = Number(delWlBtn.dataset.delWl);
      try {
        await apiJson(`/api/watchlist/${id}`, { method: "DELETE" });
        showToast("Đã xóa khỏi Danh sách Theo dõi.", "success");
        loadWatchlist();
        loadHistory();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }
    const quickWl = e.target.closest("[data-quick-wl]");
    if (quickWl) {
      const plate = quickWl.dataset.quickWl;
      try {
        await apiJson("/api/watchlist", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ plate_display: plate, label: "Xe cần theo dõi", severity: "alert" }),
        });
        showToast(`Đã thêm ${plate} vào Danh sách Cảnh báo!`, "success");
        loadWatchlist();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }
    const zoomEl = e.target.closest("[data-zoom-src]");
    if (zoomEl) {
      openZoom(zoomEl.dataset.zoomSrc);
    }
  });

  // Modals
  el.editModalClose.addEventListener("click", closeEditModal);
  el.editModalBackdrop.addEventListener("click", closeEditModal);
  el.editAddWlBtn.addEventListener("click", async () => {
    const plate = el.editPlate.value.trim();
    if (!plate) {
      showToast("Vui lòng nhập biển số trước.", "warn");
      return;
    }
    try {
      await apiJson("/api/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plate_display: plate, label: "Xe theo dõi", severity: "alert" }),
      });
      showToast(`Đã thêm ${plate} vào Cảnh báo!`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
  el.editForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const recId = Number(el.editRecordId.value);
    try {
      const updated = await apiJson(`/api/history/${recId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          vehicle_type: el.editType.value,
          brand: el.editBrand.value,
          plate_display: el.editPlate.value,
          plate_color: el.editColor.value,
          province: el.editProvince.value,
          note: el.editNote.value,
        }),
      });
      // Sync local UI views
      state.batchItems.forEach((b) => {
        (b.vehicles || []).forEach((v) => {
          if (v.record_id === recId) {
            v.type = updated.vehicle_type;
            v.brand = updated.brand;
            v.plate = updated.plate_display;
            v.plate_valid = updated.plate_valid;
            v.plate_color = updated.plate_color;
            v.province = updated.province;
            v.watchlist_hit = updated.watchlist_hit;
          }
        });
      });
      if (state.videoResult) {
        (state.videoResult.tracks || []).forEach((tr) => {
          if (tr.record_id === recId) {
            tr.type = updated.vehicle_type;
            tr.brand = updated.brand;
            tr.plate = updated.plate_display;
            tr.plate_valid = updated.plate_valid;
            tr.plate_color = updated.plate_color;
            tr.province = updated.province;
            tr.watchlist_hit = updated.watchlist_hit;
          }
        });
      }
      closeEditModal();
      if (state.view === "image") renderImageView();
      else if (state.view === "video") {
        renderVideoMarkers();
        renderVideoList();
      } else if (state.view === "history") loadHistory();
      showToast("Đã cập nhật thông tin phương tiện!", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el.compareModelsBtn.addEventListener("click", runModelComparison);
  el.compareModalClose.addEventListener("click", closeCompareModal);
  el.compareModalBackdrop.addEventListener("click", closeCompareModal);
  el.zoomClose.addEventListener("click", closeZoom);
  el.zoomBackdrop.addEventListener("click", closeZoom);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeEditModal();
      closeZoom();
      closeCompareModal();
    }
  });

  el.dashRefreshBtn.addEventListener("click", loadDashboard);
  window.addEventListener("resize", () => {
    if (state.view === "image") drawImageOverlay();
    if (state.view === "video") updateVideoOverlay();
  });

  // Init
  applyTheme(localStorage.getItem("vt_theme") || "light");
  refreshSystemInfo();
})();
