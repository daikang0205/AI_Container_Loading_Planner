/* Step 4: 3D adjustment, live validation, undo/redo, locks, rotation and re-optimisation. */
(function () {
  'use strict';
  const App = () => window.App;
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  let viewer = null;
  let builtPlanId = null;
  let historyBusy = false;

  const STATUS_COLOR = { feasible: '#16a36a', confirmed: '#16a36a', confirm: '#e0a100', infeasible: '#e5484d' };
  const ICON_REPORT = '<svg class="ns-ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8M8 9h2"/></svg>';

  function t(key, params) { return App().t(key, params); }
  function adj() { return App().S.adj; }
  function curPlan() { return App().activePlan(); }
  function curIdx() {
    const pl = curPlan();
    if (!pl || !pl.containers || !pl.containers.length) return 0;
    const a = adj();
    if (a.containerIdx < 0 || a.containerIdx >= pl.containers.length) a.containerIdx = 0;
    return a.containerIdx;
  }
  function curContainer() {
    const pl = curPlan();
    if (!pl || !pl.containers || !pl.containers.length) return null;
    return pl.containers[curIdx()];
  }
  function attrsOf(p) { return App().normalizeAttrs(p.attrs || {}); }
  function padOf(attrs) {
    let gap = Math.max(0, Number(attrs.gap) || 0);
    if (!attrs.allow_contact) gap = Math.max(gap, 10);
    return gap;
  }
  function errorCount(c) {
    if (typeof c.errors === 'number') return c.errors;
    return (c.issues || []).filter(i => i.severity === 'error').length;
  }
  function updateSaveIndicator() { try { App().setSaveInd('saved'); } catch (e) {} }

  // ------------------------------------------------------------------ icons
  function eyeSvg(hidden) {
    return '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      (hidden ? '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/>'
        : '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>') + '</svg>';
  }
  function lockSvg(locked) {
    return '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      (locked ? '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
        : '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>') + '</svg>';
  }

  // ------------------------------------------------------------------ shell
  function buildShell() {
    const panel = $('#panel-adjust');
    const pl = curPlan();
    if (!pl) { panel.innerHTML = ''; App().setStep(3); return; }
    const c = curContainer();
    const a = adj();
    const st = App().S.project.settings || {};
    const snapOn = st.snap_enabled !== false;
    const step = Number(st.grid_step) || 10;
    a.snap = snapOn; a.snapStep = step; a.labels = true; a.shell = 'glass';
    panel.innerHTML =
      '<div class="adj-head"><div class="adj-head-top"><div><h2>' + App().esc(t('adjust_title')) + '</h2><p>' + App().esc(t('adjust_sub')) + '</p></div><div id="adjHeadBadge">' + App().statusBadge(c ? c.status : pl.status) + '</div></div><div class="adj-tabs" id="adjTabs"></div></div>' +
      '<div class="adj-toolbar" id="adjToolbar">' +
      '<button class="tb-btn" data-tool="view" data-view="iso">' + App().esc(t('view_iso')) + '</button>' +
      '<button class="tb-btn" data-tool="view" data-view="top">' + App().esc(t('view_top')) + '</button>' +
      '<button class="tb-btn" data-tool="view" data-view="left">' + App().esc(t('view_left')) + '</button>' +
      '<button class="tb-btn" data-tool="view" data-view="right">' + App().esc(t('view_right')) + '</button>' +
      '<button class="tb-btn" data-tool="view" data-view="front">' + App().esc(t('view_front')) + '</button>' +
      '<button class="tb-btn" data-tool="view" data-view="back">' + App().esc(t('view_back')) + '</button>' +
      '<button class="tb-btn" data-tool="fit">' + App().esc(t('btn_fit')) + '</button>' +
      '<button class="tb-btn" data-tool="toggleleft" title="' + App().esc(t('toggle_left_panel')) + '">◧</button>' +
      '<button class="tb-btn" data-tool="toggleright" title="' + App().esc(t('toggle_right_panel')) + '">◨</button>' +
      '<button class="tb-btn" data-tool="resetview">' + App().esc(t('btn_reset_view')) + '</button>' +
      '<span class="tb-sep"></span>' +
      '<button class="tb-btn" data-tool="cammode" id="btnCamMode">' + App().esc(t('cam_persp')) + '</button>' +
      '<button class="tb-btn" data-tool="shell" id="btnShellMode">' + App().esc(t('shell_glass')) + '</button>' +
      '<button class="tb-btn" data-tool="labels" id="btnLabels">' + App().esc(t('labels_on')) + '</button>' +
      '<span class="tb-sep"></span>' +
      '<button class="tb-btn" data-tool="snap" id="btnSnap">' + App().esc(t('snap_on')) + '</button>' +
      '<select class="tb-select" id="snapStepSel" title="' + App().esc(t('snap_step')) + '">' + [1, 5, 10, 25, 50, 100].map(v => '<option value="' + v + '"' + (v === step ? ' selected' : '') + '>' + App().esc(t('snap_step')) + ' ' + v + 'mm</option>').join('') + '</select>' +
      '<span class="spacer"></span>' +
      '<button class="tb-btn" data-tool="undo" id="btnUndo">↶ ' + App().esc(t('undo')) + '</button>' +
      '<button class="tb-btn" data-tool="redo" id="btnRedo">↷ ' + App().esc(t('redo')) + '</button>' +
      '<button class="tb-btn danger" data-tool="resetauto" id="btnResetAuto">' + App().esc(t('reset_auto')) + '</button>' +
      '<button class="tb-btn" data-tool="reopt" id="btnReoptLocked">' + App().esc(t('reopt_locked')) + '</button>' +
      '<button class="tb-btn" data-tool="savever" id="btnSaveVer">' + App().esc(t('save_version_btn')) + '</button>' +
      '</div>' +
      '<div class="adj-body">' +
      '<div class="adj-left"><div class="adj-side-title"><span>' + App().esc(t('packages_panel')) + '</span><span id="pkgCount" class="muted tiny"></span></div><div class="pkg-list" id="pkgList"></div><div class="pkg-unloaded hidden" id="pkgUnloaded"></div></div>' +
      '<div class="viewer-wrap" id="viewerWrap"><canvas id="viewerCanvas"></canvas><div class="viewer-top-chips" id="viewerChips"></div><div class="viewer-hint" id="viewerHint">' + App().esc(t('shortcuts_text')) + '</div></div>' +
      '<div class="adj-right"><div class="sec" id="propSec"></div><div class="sec" id="metricSec"></div><div class="sec" id="issueSec"></div><div class="sec"><div class="help">' + App().esc(t('hidden_boxes_note')) + '</div></div></div>' +
      '</div>' +
      '<div class="adj-footer"><button class="btn btn-primary next-step-btn" id="btnGoReport">' + ICON_REPORT + '<span>' + App().esc(t('enter_report_btn')) + '</span><span class="ns-arrow">→</span></button></div>';

    // viewer
    if (viewer) {
      viewer.destroyed = true;
      if (viewer._ro) { try { viewer._ro.disconnect(); } catch (e) {} }
    }
    const canvas = $('#viewerCanvas');
    viewer = new window.Viewer3D(canvas, {
      t: (k) => t(k),
      onSelect: (uid) => { a.selectedUid = uid; onSelectionChanged(); },
      onQuickCheck: (uid, x, y, z) => quickCheck(uid, x, y, z),
      onDrop: (uid, x, y, z) => { applyMove(uid, x, y, z); },
      onInvalidDrop: (uid, reason) => { App().toast(reason || t('drop_reverted', { reason: '' }), 'warning'); renderProps(); },
      onContextMenu: (uid, x, y) => openCtxMenu(uid, x, y),
      onCameraChange: () => updateToolbarState(),
      onDragStart: () => { closeCtxMenu(); hideStatusTip(); },
      onDragMove: (uid, x, y, z, ok, reason) => { showDragStatus(ok, reason); },
      onDragEnd: () => { hideStatusTip(); }
    });
    viewer.setOption('labels', true); // initial render harmless
    viewer.opts.mode = 'persp';
    builtPlanId = pl.id;
    a.loadedKey = null;
    a.undo = []; a.redo = []; a.lastBalance = null;
    bindShell();
    loadScene(true);
  }

  function bindShell() {
    const panel = $('#panel-adjust');
    $('#adjTabs').onclick = (e) => {
      const tab = e.target.closest('[data-cidx]');
      if (!tab) return;
      switchContainer(+tab.dataset.cidx);
    };
    const goReportBtn = $('#btnGoReport');
    if (goReportBtn) goReportBtn.onclick = () => App().setStep(5);
    $('#adjToolbar').onclick = (e) => {
      const btn = e.target.closest('button[data-tool]');
      if (!btn || btn.disabled) return;
      const tool = btn.dataset.tool;
      if (tool === 'view') { viewer.setViewPreset(btn.dataset.view); markActiveView(btn.dataset.view); updateToolbarState(); }
      else if (tool === 'fit') { viewer.fitView(); }
      else if (tool === 'toggleleft') { const b = $('#panel-adjust .adj-body'); if (b) { b.classList.toggle('left-collapsed'); btn.classList.toggle('active', b.classList.contains('left-collapsed')); setTimeout(() => { if (viewer) { viewer.resize(); } }, 60); } }
      else if (tool === 'toggleright') { const b = $('#panel-adjust .adj-body'); if (b) { b.classList.toggle('right-collapsed'); btn.classList.toggle('active', b.classList.contains('right-collapsed')); setTimeout(() => { if (viewer) { viewer.resize(); } }, 60); } }
      else if (tool === 'resetview') { viewer.opts.mode = 'persp'; viewer.resetView(); markActiveView('iso'); updateToolbarState(); }
      else if (tool === 'cammode') { viewer.setCameraMode(viewer.opts.mode === 'persp' ? 'ortho' : 'persp'); updateToolbarState(); }
      else if (tool === 'shell') { adj().shell = adj().shell === 'glass' ? 'wire' : 'glass'; viewer.setOption('shell', adj().shell); updateToolbarState(); }
      else if (tool === 'labels') { adj().labels = !adj().labels; viewer.setOption('labels', adj().labels); updateToolbarState(); }
      else if (tool === 'snap') { setSnap(!adj().snap); }
      else if (tool === 'undo') undo();
      else if (tool === 'redo') redo();
      else if (tool === 'resetauto') resetAuto();
      else if (tool === 'reopt') reoptLocked();
      else if (tool === 'savever') saveVersion();
    };
    $('#snapStepSel').onchange = (e) => {
      const v = Number(e.target.value) || 10;
      adj().snapStep = v;
      App().S.project.settings = Object.assign({}, App().S.project.settings, { grid_step: v });
      App().queueSave({ settings: { grid_step: v } });
      viewer.opts.snapStep = v;
    };
    $('#pkgList').onclick = (e) => {
      const lockBtn = e.target.closest('[data-lock]');
      if (lockBtn) { e.stopPropagation(); toggleLock(lockBtn.dataset.lock); return; }
      const eyeBtn = e.target.closest('[data-eye]');
      if (eyeBtn) { e.stopPropagation(); toggleHidden(eyeBtn.dataset.eye); return; }
      const item = e.target.closest('.pkg-item');
      if (!item) return;
      selectUid(item.dataset.uid);
    };
    $('#propSec').addEventListener('click', (e) => {
      const rotBtn = e.target.closest('[data-rot]');
      if (rotBtn) { const uid = adj().selectedUid; if (uid) rotatePlacement(uid, Number(rotBtn.dataset.rot)); }
    });
    $('#propSec').addEventListener('change', (e) => {
      const uid = adj().selectedUid; if (!uid) return;
      const target = e.target;
      if (target.id === 'propLockChk') { toggleLock(uid); return; }
      if (target.dataset && target.dataset.pos) {
        const vals = {};
        $$('#propSec [data-pos]').forEach(inp => { vals[inp.dataset.pos] = App().numVal(inp.value, NaN); });
        if ([vals.x, vals.y, vals.z].some(v => isNaN(v))) { App().toast(t('toast_error'), 'error'); renderProps(); return; }
        applyMove(uid, vals.x, vals.y, vals.z);
      }
    });
  }
  function setSnap(on) {
    adj().snap = !!on;
    viewer.opts.snap = !!on;
    App().S.project.settings = Object.assign({}, App().S.project.settings, { snap_enabled: !!on });
    App().queueSave({ settings: { snap_enabled: !!on } });
    updateToolbarState();
  }
  function markActiveView(view) {
    $$('#adjToolbar [data-tool="view"]').forEach(b => b.classList.toggle('active', b.dataset.view === view));
  }
  function hideStatusTip() {
    const chip = $('#viewerChips');
    const old = chip && chip.querySelector('.drag-status');
    if (old) old.remove();
  }
  function showDragStatus(ok, reason) {
    // handled visually by the viewer's ghost pill; no extra DOM needed
  }

  // ------------------------------------------------------------------ scene syncing
  function loadScene(resetCamera) {
    const pl = curPlan(); const c = curContainer();
    if (!pl || !c) return;
    const a = adj();
    if (a.containerIdx < 0 || a.containerIdx >= pl.containers.length) a.containerIdx = 0;
    if (!viewer) return;
    if (resetCamera) {
      viewer.opts.mode = 'persp';
      viewer.opts.shell = a.shell || 'glass';
      viewer.opts.labels = true;
      viewer.opts.snap = !!a.snap;
      viewer.opts.snapStep = a.snapStep || 10;
      viewer.setScene(c.spec, c.placements);
      viewer.updatePlacements(c.placements);
      viewer.setSelected(a.selectedUid || null);
      viewer.setHidden(a.hidden || new Set());
      markActiveView('iso');
    } else {
      viewer.updatePlacements(c.placements);
      viewer.setSelected(a.selectedUid || null);
      viewer.setHidden(a.hidden || new Set());
    }
    renderTabs(); renderPkgList(); renderChips(); renderProps(); renderMetrics(); renderIssues(); updateToolbarState();
  }
  function syncAfterChange(updateViewer) {
    const pl = curPlan(); const c = curContainer();
    if (!c) return;
    const a = adj();
    if (a.selectedUid && !c.placements.find(p => p.uid === a.selectedUid)) a.selectedUid = null;
    if (updateViewer && viewer) {
      viewer.updatePlacements(c.placements);
      viewer.setSelected(a.selectedUid || null);
      viewer.setHidden(a.hidden || new Set());
    }
    renderTabs(); renderChips(); renderPkgList(); renderProps(); renderMetrics(); renderIssues(); updateToolbarState();
    const badge = $('#adjHeadBadge'); if (badge) badge.innerHTML = App().statusBadge(c.status);
  }
  function renderTabs() {
    const pl = curPlan(); const holder = $('#adjTabs');
    if (!pl || !holder) return;
    holder.innerHTML = (pl.containers || []).map((c, i) =>
      '<button class="ct-tab' + (i === curIdx() ? ' active' : '') + '" data-cidx="' + i + '"><span class="dot" style="background:' + (STATUS_COLOR[c.status] || '#999') + '"></span>' + App().esc(t('container_n', { n: i + 1 })) + ' · ' + App().esc(c.container_type) + ' <span class="muted">' + App().fmt(c.metrics && c.metrics.volume_utilization_pct, 1) + '%</span></button>').join('');
  }
  function renderChips() {
    const c = curContainer(); const holder = $('#viewerChips');
    if (!c || !holder) return;
    const m = c.metrics || {};
    holder.innerHTML = '<span class="vchip">' + App().esc(t('metric_util')) + ': <b>' + App().fmt(m.volume_utilization_pct, 1) + '%</b></span>' +
      '<span class="vchip">' + App().esc(t('prop_weight')) + ': <b>' + App().fmt1(m.total_weight_kg) + ' kg</b></span>' +
      '<span class="vchip">' + App().esc(t('metric_packages')) + ': <b>' + (m.package_count || 0) + '</b></span>' +
      '<span class="vchip">' + App().statusBadge(c.status) + '</span>';
  }
  function renderPkgList() {
    const c = curContainer(); const holder = $('#pkgList');
    if (!c || !holder) return;
    const a = adj();
    const hidden = a.hidden || new Set();
    const cnt = $('#pkgCount'); if (cnt) cnt.textContent = (c.placements || []).length;
    holder.innerHTML = (c.placements || []).map(p => {
      const isSel = p.uid === a.selectedUid;
      const isHid = hidden.has(p.uid);
      return '<div class="pkg-item' + (isSel ? ' selected' : '') + (isHid ? ' dim' : '') + '" data-uid="' + App().esc(p.uid) + '" title="' + App().esc((p.name || '') + ' · ' + App().fmt(p.dx, 0) + '×' + App().fmt(p.dy, 0) + '×' + App().fmt(p.dz, 0) + ' mm') + '">' +
        '<span class="pk-swatch" style="background:' + App().esc(p.color || '#4CA8F2') + '"></span>' +
        '<span class="pk-name">' + App().esc(p.name || '—') + ' <span class="pk-pkg">' + App().esc(p.pkg_no || '') + '</span></span>' +
        '<button class="pk-ico' + (p.locked ? ' on' : '') + '" data-lock="' + App().esc(p.uid) + '" title="' + App().esc(p.locked ? t('unlock') : t('lock')) + '">' + lockSvg(!!p.locked) + '</button>' +
        '<button class="pk-ico" data-eye="' + App().esc(p.uid) + '" title="' + App().esc(isHid ? t('show') : t('hide')) + '">' + eyeSvg(isHid) + '</button>' +
        '</div>';
    }).join('');
    const un = $('#pkgUnloaded');
    const pl = curPlan();
    if (un) {
      const list = (pl && pl.unloaded) || [];
      if (list.length) {
        un.classList.remove('hidden');
        un.innerHTML = '<b>' + App().esc(t('unloaded_list')) + ' (' + list.length + ')</b>' + list.map(u => '• ' + App().esc(u.pkg_no || '') + ' — ' + App().esc(App().formatIssue({ code: u.reason, params: Object.assign({ pkg: u.pkg_no }, u.reason_params || {}) }))).join('<br>');
      } else { un.classList.add('hidden'); un.innerHTML = ''; }
    }
  }
  function renderProps() {
    const holder = $('#propSec');
    if (!holder) return;
    const c = curContainer(); const a = adj();
    if (!c) { holder.innerHTML = ''; return; }
    const p = a.selectedUid ? (c.placements || []).find(x => x.uid === a.selectedUid) : null;
    if (!p) {
      holder.innerHTML = '<h5>' + App().esc(t('selected_box')) + '</h5><div class="help">' + App().esc(t('no_selection_hint')) + '</div>';
      return;
    }
    const at = attrsOf(p);
    const yawTxt = (p.yaw || 0) + '° / ' + App().esc(t('face_' + (p.up_face || 'top')));
    holder.innerHTML = '<h5>' + App().esc(t('selected_box')) + ' <span class="spacer"></span>' + (p.locked ? '<span class="badge badge-amber no-dot">' + App().esc(t('lock')) + '</span>' : '') + '</h5>' +
      '<div class="prop-kv">' +
      '<div class="k">' + App().esc(t('prop_pkg')) + '</div><div class="v">' + App().esc(p.pkg_no || '') + '</div>' +
      '<div class="k">' + App().esc(t('prop_name')) + '</div><div class="v">' + App().esc(p.name || '—') + '</div>' +
      '<div class="k">' + App().esc(t('prop_po')) + '</div><div class="v">' + App().esc(p.po || '—') + '</div>' +
      '<div class="k">' + App().esc(t('prop_dims')) + '</div><div class="v mono">' + App().fmt(p.dx, 0) + ' × ' + App().fmt(p.dy, 0) + ' × ' + App().fmt(p.dz, 0) + ' mm</div>' +
      '<div class="k">' + App().esc(t('prop_weight')) + '</div><div class="v">' + App().fmt1(p.weight) + ' kg</div>' +
      '<div class="k">' + App().esc(t('prop_yaw')) + '</div><div class="v">' + yawTxt + '</div>' +
      '</div>' +
      '<div style="margin-top:8px"><div class="small muted" style="margin-bottom:3px">' + App().esc(t('prop_pos')) + '</div>' +
      '<div class="pos-grid">' +
      '<div><label>' + App().esc(t('pos_x')) + '</label><input type="number" step="1" data-pos="x" value="' + App().round(p.x, 1) + '"' + (p.locked ? ' disabled' : '') + ' /></div>' +
      '<div><label>' + App().esc(t('pos_y')) + '</label><input type="number" step="1" data-pos="y" value="' + App().round(p.y, 1) + '"' + (p.locked ? ' disabled' : '') + ' /></div>' +
      '<div><label>' + App().esc(t('pos_z')) + '</label><input type="number" step="1" data-pos="z" value="' + App().round(p.z, 1) + '"' + (p.locked ? ' disabled' : '') + ' /></div>' +
      '</div>' +
      '<div class="rotate-row">' +
      '<button class="btn btn-xs btn-outline" data-rot="270"' + (p.locked ? ' disabled' : '') + '>' + App().esc(t('rotate_ccw')) + '</button>' +
      '<button class="btn btn-xs btn-outline" data-rot="90"' + (p.locked ? ' disabled' : '') + '>' + App().esc(t('rotate_cw')) + '</button>' +
      '<button class="btn btn-xs btn-outline" data-rot="180"' + (p.locked ? ' disabled' : '') + '>' + App().esc(t('rotate_180')) + '</button>' +
      '</div>' +
      '<label class="chk" style="margin-top:8px"><input type="checkbox" id="propLockChk"' + (p.locked ? ' checked' : '') + '><span>' + App().esc(t('lock')) + '</span></label>' +
      '<div class="help" style="margin-top:6px">' + App().esc(t('prop_position_hint')) + ' ' + App().esc(t('prop_locked_hint')) + '</div>' +
      '</div>';
  }
  function renderMetrics() {
    const holder = $('#metricSec');
    if (!holder) return;
    const c = curContainer();
    if (!c) { holder.innerHTML = ''; return; }
    const m = c.metrics || {};
    const remPay = (m.remaining_payload_kg !== null && m.remaining_payload_kg !== undefined) ? App().fmtInt(m.remaining_payload_kg) + ' kg' : '—';
    const wu = m.weight_utilization_pct !== null && m.weight_utilization_pct !== undefined ? App().fmt(m.weight_utilization_pct, 1) + '%' : '—';
    const cg = (m.cg_mm || [0, 0, 0]).map(v => App().fmt(v, 0)).join(' / ');
    holder.innerHTML = '<h5>' + App().esc(t('metrics_title')) + '</h5><div class="metric-grid">' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_util')) + '</div><div class="m-val" style="color:#0c8c79">' + App().fmt(m.volume_utilization_pct, 1) + '%</div></div>' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_weight')) + '</div><div class="m-val">' + App().fmt1(m.total_weight_kg) + ' kg / ' + wu + '</div></div>' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_rem_payload')) + '</div><div class="m-val">' + App().esc(remPay) + '</div></div>' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_rem_len')) + '</div><div class="m-val">' + App().fmt(m.remaining_length_mm, 0) + ' mm</div></div>' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_rem_wh')) + '</div><div class="m-val">' + App().fmt(m.remaining_width_mm, 0) + ' / ' + App().fmt(m.remaining_height_mm, 0) + ' mm</div></div>' +
      '<div class="metric-box"><div class="m-label">' + App().esc(t('metric_cg')) + '</div><div class="m-val">' + App().esc(cg) + ' mm</div></div>' +
      '</div>';
  }
  function renderIssues() {
    const holder = $('#issueSec');
    if (!holder) return;
    const c = curContainer();
    if (!c) { holder.innerHTML = ''; return; }
    const issues = c.issues || [];
    let inner = '';
    if (!issues.length) inner = '<div class="issue-item ok"><span class="ii-dot"></span><span>' + App().esc(t('no_issues_container')) + '</span></div>';
    else inner = issues.map(i => '<div class="issue-item ' + App().esc(i.severity) + '"><span class="ii-dot"></span><span>' + App().esc(App().formatIssue(i)) + '</span></div>').join('');
    const nWarn = issues.filter(i => i.severity === 'warning').length;
    const cgWarn = issues.some(i => i.severity === 'warning' && (i.code === 'cg_long' || i.code === 'cg_width'));
    let action = '';
    if (cgWarn && errorCount(c) === 0) {
      action += '<button class="btn btn-outline btn-sm" id="btnAutoBalance" style="width:100%;margin-top:8px">' + App().esc(t('auto_balance_btn')) + '</button>';
    }
    if (canUndoBalance()) {
      action += '<button class="btn btn-outline btn-sm" id="btnUndoBalance" style="width:100%;margin-top:8px">↶ ' + App().esc(t('balance_undo_btn')) + '</button>';
    }
    if (c.status === 'confirm' && nWarn > 0 && errorCount(c) === 0) {
      action += '<button class="btn btn-primary btn-sm" id="btnAckWarn" style="width:100%;margin-top:8px">' + App().esc(t('ack_warnings_btn', { n: nWarn })) + '</button>';
    } else if (c.status === 'confirmed') {
      action += '<div class="row" style="margin-top:8px;gap:8px;align-items:center"><span class="muted tiny" style="flex:1">' + App().esc(t('ack_keep_note')) + '</span><button class="btn btn-xs btn-outline" id="btnAckWarnRevoke">' + App().esc(t('ack_revoke')) + '</button></div>';
    }
    holder.innerHTML = '<h5>' + App().esc(t('issues_title')) + ' <span class="spacer"></span>' + App().statusBadge(c.status) + '</h5><div class="issue-list">' + inner + '</div>' + action;
    const ackBtn = $('#btnAckWarn');
    if (ackBtn) ackBtn.onclick = () => acknowledgeWarnings(true);
    const revBtn = $('#btnAckWarnRevoke');
    if (revBtn) revBtn.onclick = () => acknowledgeWarnings(false);
    const balBtn = $('#btnAutoBalance');
    if (balBtn) balBtn.onclick = () => autoBalance();
    const undoBalBtn = $('#btnUndoBalance');
    if (undoBalBtn) undoBalBtn.onclick = () => undoBalance();
  }
  function canUndoBalance() {
    const a = adj();
    return !!(a.lastBalance && a.undo && a.undo.length && a.undo[a.undo.length - 1] === a.lastBalance.snapshot);
  }
  async function undoBalance() {
    if (!canUndoBalance()) { App().toast(t('undo_empty'), 'info'); return; }
    await undo();
  }
  function balanceText(r) {
    const ini = r.initial || {}, fin = r.final || {};
    const p = {
      il0: App().fmt(ini.long_pct, 1), iw0: App().fmt(ini.width_pct, 1),
      il1: App().fmt(fin.long_pct, 1), iw1: App().fmt(fin.width_pct, 1),
      n: r.tried || 0
    };
    if (r.status === 'already_ok') return t('balance_already_msg', p);
    if (r.status === 'balanced') return t('balance_success_msg', p);
    if (r.status === 'improved') return t('balance_improved_msg', p);
    if (r.status === 'unchanged') return t('balance_unchanged_msg', p);
    return t('balance_no_layout_msg', p);
  }
  async function autoBalance() {
    const pl = curPlan(); const c = curContainer(); const idx = curIdx();
    if (!pl || !c) return;
    const before = snapshotAll();
    App().loading(true, t('balancing'), t('balancing_hint'));
    try {
      await App().flushSaveNow();
      const res = await App().apiFetch('POST', '/api/projects/' + App().S.project.id + '/balance', {
        plan_id: pl.id, container_index: idx, lang: App().S.lang
      });
      App().S.project = res.project;
      const a = adj();
      if (res.result && res.result.applied) {
        if (!a.undo) a.undo = [];
        a.lastBalance = { snapshot: before, planId: pl.id, idx: idx };
        a.undo.push(before);
        if (a.undo.length > 60) a.undo.shift();
        a.redo = [];
        if (a.selectedUid && !(curContainer().placements || []).find(p => p.uid === a.selectedUid)) a.selectedUid = null;
      }
      if (viewer) {
        viewer.updatePlacements(curContainer().placements);
        viewer.setSelected(a.selectedUid || null);
        viewer.setHidden(a.hidden || new Set());
      }
      syncAfterChange(true);
      App().loading(false);
      const r = res.result || {};
      if (r.applied) {
        const act = await App().confirmModal(
          t('balance_result_title'),
          balanceText(r) + '\n\n' + t('balance_undo_note'),
          {
            confirmText: t('balance_keep_btn'), confirmValue: 'keep',
            cancelText: t('balance_undo_btn'), cancelValue: 'undo',
            dismissValue: 'keep'
          }
        );
        if (act === 'undo') await undo();
      } else {
        await App().confirmModal(t('balance_result_title'), balanceText(r), { confirmText: t('confirm'), hideCancel: true });
      }
    } catch (e) { App().loading(false); App().reportError(e); }
  }
  async function acknowledgeWarnings(confirm) {
    const pl = curPlan(); const c = curContainer(); const idx = curIdx();
    if (!pl || !c) return;
    if (confirm) {
      const nWarn = (c.issues || []).filter(i => i.severity === 'warning').length;
      const ok = await App().confirmModal(t('ack_confirm_title'), t('ack_warnings_confirm', { n: nWarn }), { confirmText: t('ack_confirm_ok') });
      if (!ok) return;
    }
    try {
      await App().flushSaveNow();
      const res = await App().apiFetch('POST', '/api/projects/' + App().S.project.id + '/acknowledge', {
        plan_id: pl.id, container_index: idx, confirmed: confirm, lang: App().S.lang
      });
      App().S.project = res.project;
      syncAfterChange(false);
      App().toast(t(confirm ? 'ack_done' : 'ack_revoked'), 'success');
    } catch (e) { App().reportError(e); }
  }
  function updateToolbarState() {
    const a = adj();
    const undoBtn = $('#btnUndo'), redoBtn = $('#btnRedo');
    if (undoBtn) undoBtn.disabled = !(a.undo && a.undo.length) || historyBusy;
    if (redoBtn) redoBtn.disabled = !(a.redo && a.redo.length) || historyBusy;
    const cm = $('#btnCamMode'); if (cm && viewer) { cm.textContent = viewer.opts.mode === 'ortho' ? t('cam_ortho') : t('cam_persp'); cm.classList.toggle('active', viewer.opts.mode === 'ortho'); }
    const sm = $('#btnShellMode'); if (sm) { sm.textContent = a.shell === 'wire' ? t('shell_wire') : t('shell_glass'); sm.classList.toggle('active', a.shell === 'wire'); }
    const lb = $('#btnLabels'); if (lb) { lb.textContent = a.labels ? t('labels_on') : t('labels_off'); lb.classList.toggle('active', !a.labels); }
    const sb = $('#btnSnap'); if (sb) { sb.textContent = a.snap ? t('snap_on') : t('snap_off'); sb.classList.toggle('active', a.snap); }
    const ss = $('#snapStepSel'); if (ss) ss.value = String(a.snapStep || 10);
    const ro = $('#btnReoptLocked');
    if (ro) {
      const pl = curPlan();
      let lockedCount = 0;
      if (pl) (pl.containers || []).forEach(c => (c.placements || []).forEach(p => { if (p.locked) lockedCount++; }));
      ro.disabled = lockedCount === 0;
    }
  }

  // ------------------------------------------------------------------ selection / quick check
  function onSelectionChanged() {
    const a = adj();
    if (viewer) viewer.setSelected(a.selectedUid || null);
    renderProps();
    renderPkgList();
  }
  function selectUid(uid) {
    adj().selectedUid = uid;
    onSelectionChanged();
  }
  function toggleHidden(uid) {
    const a = adj();
    if (!a.hidden) a.hidden = new Set();
    if (a.hidden.has(uid)) a.hidden.delete(uid); else a.hidden.add(uid);
    if (viewer) viewer.setHidden(a.hidden);
    renderPkgList();
  }
  function checkGeom(uid, nx, ny, nz, dx, dy, dz) {
    const c = curContainer();
    if (!c) return { ok: true, reason: '' };
    const spec = c.spec || {};
    const L = +spec.length, W = +spec.width, H = +spec.height;
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return { ok: true, reason: '' };
    const at = attrsOf(p);
    const pad = padOf(at);
    if (nx < pad - 0.05 || ny < pad - 0.05 || nz < -0.05 || nx + dx + pad > L + 0.05 || ny + dy + pad > W + 0.05 || nz + dz > H + 0.05) {
      return { ok: false, reason: t('drag_reason_out_bounds') };
    }
    // collisions with clearance
    for (const q of c.placements) {
      if (q.uid === uid) continue;
      const g = Math.max(pad, padOf(attrsOf(q)));
      const ox = Math.min(nx + dx, q.x + q.dx) - Math.max(nx, q.x);
      if (ox <= -g + 0.001) continue;
      const oy = Math.min(ny + dy, q.y + q.dy) - Math.max(ny, q.y);
      if (oy <= -g + 0.001) continue;
      const oz = Math.min(nz + dz, q.z + q.dz) - Math.max(nz, q.z);
      if (oz > 0.001) return { ok: false, reason: t('drag_reason_collision') };
    }
    // support & basic stacking
    if (nz > 0.05) {
      if (at.must_floor) return { ok: false, reason: t('drag_reason_must_floor') };
      const sups = [];
      let totalA = 0;
      for (const q of c.placements) {
        if (q.uid === uid) continue;
        if (Math.abs((q.z + q.dz) - nz) <= 0.6) {
          const ox = Math.min(nx + dx, q.x + q.dx) - Math.max(nx, q.x);
          const oy = Math.min(ny + dy, q.y + q.dy) - Math.max(ny, q.y);
          if (ox > 0.001 && oy > 0.001) { sups.push(q); totalA += ox * oy; }
        }
      }
      if (!sups.length || totalA < 0.6 * dx * dy - 0.01) return { ok: false, reason: t('drag_reason_support') };
      for (const q of sups) {
        const qa = attrsOf(q);
        if (!qa.allow_on_top) return { ok: false, reason: t('drag_reason_support') };
      }
    }
    return { ok: true, reason: '' };
  }
  function quickCheck(uid, nx, ny, nz) {
    const c = curContainer();
    if (!c) return { ok: true, reason: '' };
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return { ok: true, reason: '' };
    return checkGeom(uid, nx, ny, nz, p.dx, p.dy, p.dz);
  }

  // ------------------------------------------------------------------ history & commits
  function snapshotAll() {
    const pl = curPlan();
    return { planId: pl.id, containers: (pl.containers || []).map(c => ({ index: c.index, placements: App().deepCopy(c.placements) })) };
  }
  function pushUndo() {
    const a = adj();
    if (!a.undo) a.undo = [];
    a.undo.push(snapshotAll());
    if (a.undo.length > 60) a.undo.shift();
    a.redo = [];
    updateToolbarState();
  }
  async function commitChange(newPlacements, prevPlacements, opts) {
    opts = opts || {};
    const pl = curPlan(); const idx = curIdx();
    if (!pl) return false;
    const c = pl.containers[idx];
    const prevErrors = errorCount(c);
    c.placements = newPlacements;
    if (viewer) viewer.updatePlacements(newPlacements);
    try {
      const res = await App().apiFetch('PUT', '/api/projects/' + App().S.project.id + '/plan', {
        plan_id: pl.id, containers: [{ index: idx, placements: newPlacements }], lang: App().S.lang
      });
      const np = res.plan;
      const nc = np.containers[idx];
      if (errorCount(nc) > prevErrors) {
        // rollback local & server
        c.placements = prevPlacements;
        if (viewer) viewer.updatePlacements(prevPlacements);
        try {
          await App().apiFetch('PUT', '/api/projects/' + App().S.project.id + '/plan', {
            plan_id: pl.id, containers: [{ index: idx, placements: prevPlacements }], lang: App().S.lang
          });
        } catch (e2) { /* ignore */ }
        if (opts.undoAdded) { const a = adj(); if (a.undo && a.undo.length) a.undo.pop(); }
        const err = (nc.issues || []).filter(i => i.severity === 'error')[0];
        const reason = err ? App().formatIssue(err) : t('toast_error');
        App().toast(opts.rejectPrefix ? t(opts.rejectPrefix, { reason: reason }) : reason, 'error');
        syncAfterChange(false);
        return false;
      }
      App().S.project = res.project;
      if (opts.successToast) App().toast(opts.successToast, 'success');
      syncAfterChange(true);
      return true;
    } catch (e) {
      c.placements = prevPlacements;
      if (viewer) viewer.updatePlacements(prevPlacements);
      if (opts.undoAdded) { const a = adj(); if (a.undo && a.undo.length) a.undo.pop(); }
      App().reportError(e);
      syncAfterChange(false);
      return false;
    }
  }
  async function applyMove(uid, x, y, z) {
    const c = curContainer();
    if (!c) return;
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return;
    if (p.locked) { App().toast(t('cannot_move_locked'), 'warning'); renderProps(); return; }
    x = App().round(Number(x), 2); y = App().round(Number(y), 2); z = App().round(Number(z), 2);
    if (Math.abs(p.x - x) < 0.005 && Math.abs(p.y - y) < 0.005 && Math.abs(p.z - z) < 0.005) { renderProps(); return; }
    const prev = App().deepCopy(c.placements);
    const next = App().deepCopy(c.placements);
    const q = next.find(v => v.uid === uid);
    q.x = x; q.y = y; q.z = z;
    pushUndo();
    await commitChange(next, prev, { undoAdded: true, rejectPrefix: 'drop_reverted' });
  }
  async function rotatePlacement(uid, deg) {
    const c = curContainer();
    if (!c) return;
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return;
    if (p.locked) { App().toast(t('lock_prevents_rotate'), 'warning'); return; }
    const at = attrsOf(p);
    const allowed = [0].concat(at.allow_rot ? at.rot_angles : []).map(Number);
    const targetYaw = ((Number(p.yaw) || 0) + deg + 360) % 360;
    if (!allowed.includes(targetYaw)) { App().toast(t('rotate_not_allowed'), 'warning'); return; }
    const prev = App().deepCopy(c.placements);
    const next = App().deepCopy(c.placements);
    const q = next.find(v => v.uid === uid);
    q.yaw = targetYaw;
    let nx = p.x, ny = p.y;
    if (deg % 180 !== 0) {
      const ndx = p.dy, ndy = p.dx;
      // prefer keeping the box anchored at its current corner; fall back to centre-preserving
      const cands = [
        [p.x, p.y],
        [App().round(p.x + (p.dx - p.dy) / 2, 2), App().round(p.y + (p.dy - p.dx) / 2, 2)]
      ];
      let chosen = null;
      for (const cxy of cands) {
        if (checkGeom(uid, cxy[0], cxy[1], p.z, ndx, ndy, p.dz).ok) { chosen = cxy; break; }
      }
      if (!chosen) chosen = cands[0];
      q.dx = ndx; q.dy = ndy;
      nx = chosen[0]; ny = chosen[1];
    }
    q.x = App().round(nx, 2); q.y = App().round(ny, 2);
    pushUndo();
    await commitChange(next, prev, { undoAdded: true, rejectPrefix: 'drop_reverted' });
  }
  async function toggleLock(uid) {
    const c = curContainer();
    if (!c) return;
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return;
    const prev = App().deepCopy(c.placements);
    const next = App().deepCopy(c.placements);
    const q = next.find(v => v.uid === uid);
    q.locked = !p.locked;
    pushUndo();
    await commitChange(next, prev, { undoAdded: true });
  }
  async function applySnapshotOf(snap) {
    if (historyBusy) return false;
    historyBusy = true; updateToolbarState();
    try {
      const res = await App().apiFetch('PUT', '/api/projects/' + App().S.project.id + '/plan', {
        plan_id: snap.planId,
        containers: snap.containers.map(c => ({ index: c.index, placements: c.placements })),
        lang: App().S.lang
      });
      App().S.project = res.project;
      syncAfterChange(true);
      return true;
    } catch (e) { App().reportError(e); return false; }
    finally { historyBusy = false; updateToolbarState(); }
  }
  async function undo() {
    const a = adj();
    if (!a.undo || !a.undo.length) { App().toast(t('undo_empty'), 'info'); return; }
    const snap = a.undo.pop();
    a.redo.push(snapshotAll());
    const ok = await applySnapshotOf(snap);
    if (!ok) { a.redo.pop(); a.undo.push(snap); }
    else {
      if (a.lastBalance && a.lastBalance.snapshot === snap) a.lastBalance = null;
      App().toast(t('undo_done'), 'info');
    }
    renderIssues();
    updateToolbarState();
  }
  async function redo() {
    const a = adj();
    if (!a.redo || !a.redo.length) { App().toast(t('redo_empty'), 'info'); return; }
    const snap = a.redo.pop();
    a.undo.push(snapshotAll());
    const ok = await applySnapshotOf(snap);
    if (!ok) { a.undo.pop(); a.redo.push(snap); }
    else { a.lastBalance = null; App().toast(t('redo_done'), 'info'); }
    renderIssues();
    updateToolbarState();
  }

  // ------------------------------------------------------------------ container switching & actions
  function switchContainer(i) {
    const pl = curPlan();
    if (!pl || i < 0 || i >= pl.containers.length) return;
    const a = adj();
    a.containerIdx = i; a.selectedUid = null; a.hidden = new Set(); a.undo = []; a.redo = []; a.lastBalance = null;
    closeCtxMenu();
    loadScene(true);
  }
  async function resetAuto() {
    const pl = curPlan(); const c = curContainer();
    if (!pl || !c) return;
    const ok = await App().confirmModal(t('reset_auto'), t('reset_auto_confirm'), { danger: true });
    if (!ok) return;
    try {
      const res = await App().apiFetch('POST', '/api/projects/' + App().S.project.id + '/reset-auto', { plan_id: pl.id, lang: App().S.lang });
      App().S.project = res.project;
      const a = adj();
      a.undo = []; a.redo = []; a.hidden = new Set(); a.lastBalance = null;
      if (a.selectedUid && !(curContainer().placements || []).find(p => p.uid === a.selectedUid)) a.selectedUid = null;
      if (viewer) { viewer.updatePlacements(curContainer().placements); viewer.setHidden(a.hidden); viewer.setSelected(a.selectedUid || null); }
      syncAfterChange(false);
      App().toast(t('reset_done'), 'success');
    } catch (e) { App().reportError(e); }
  }
  async function reoptLocked() {
    const pl = curPlan();
    if (!pl) return;
    const locked = [];
    (pl.containers || []).forEach(c => {
      const ls = (c.placements || []).filter(p => p.locked);
      if (ls.length) locked.push({ container_type: c.container_type, placements: ls });
    });
    if (!locked.length) { App().toast(t('reopt_no_locks'), 'info'); return; }
    const ok = await App().confirmModal(t('reopt_locked'), t('reopt_locked_confirm'));
    if (!ok) return;
    const project = App().S.project;
    const types = project.selected_containers || [];
    if (!types.length) { App().toast(t('reopt_need_selected'), 'warning'); return; }
    App().loading(true, t('optimizing'), t('optimizing_hint'));
    try {
      await App().flushSaveNow();
      const res = await App().apiFetch('POST', '/api/projects/' + project.id + '/optimize', {
        container_types: types, objective: project.objective || 'min_containers', freight_costs: project.freight_costs || {},
        locked: locked, lang: App().S.lang
      });
      App().S.project = res.project;
      App().S.insights = null;
      App().S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
      App().loading(false);
      builtPlanId = null;
      enter(true);
      App().toast(t('reopt_done') + ' · ' + t('plan_locked_note', { n: locked.length }), 'success');
    } catch (e) { App().loading(false); App().reportError(e); }
  }
  async function saveVersion() {
    const pl = curPlan();
    if (!pl) return;
    try {
      await App().flushSaveNow();
      const res = await App().apiFetch('POST', '/api/projects/' + App().S.project.id + '/versions', { label: t('manually_edited'), plan_id: pl.id });
      App().S.project.versions = res.versions || [];
      App().toast(t('version_saved'), 'success');
    } catch (e) { App().reportError(e); }
  }

  // ------------------------------------------------------------------ context menu
  function openCtxMenu(uid, clientX, clientY) {
    const c = curContainer(); if (!c) return;
    const p = (c.placements || []).find(q => q.uid === uid);
    if (!p) return;
    adj().selectedUid = uid;
    if (viewer) viewer.setSelected(uid);
    renderProps(); renderPkgList();
    const menu = $('#ctxMenu');
    const at = attrsOf(p);
    const allowed = [0].concat(at.allow_rot ? at.rot_angles : []).map(Number);
    const canRot = (deg) => !p.locked && allowed.includes(((Number(p.yaw) || 0) + deg + 360) % 360);
    const isHidden = adj().hidden && adj().hidden.has(uid);
    menu.innerHTML = '<div class="ctx-title">' + App().esc((p.pkg_no || '') + ' · ' + (p.name || '')) + '</div>' +
      '<button data-cact="rot270"' + (canRot(270) ? '' : ' disabled') + '><span>' + App().esc(t('rotate_ccw')) + '</span><span class="muted">↺</span></button>' +
      '<button data-cact="rot90"' + (canRot(90) ? '' : ' disabled') + '><span>' + App().esc(t('rotate_cw')) + '</span><span class="muted">↻</span></button>' +
      '<button data-cact="rot180"' + (canRot(180) ? '' : ' disabled') + '><span>' + App().esc(t('rotate_180')) + '</span><span class="muted">⟳</span></button>' +
      '<div class="ctx-sep"></div>' +
      '<button data-cact="lock"><span>' + App().esc(p.locked ? t('unlock') : t('lock')) + '</span>' + lockSvg(!!p.locked) + '</button>' +
      '<button data-cact="hide"><span>' + App().esc(isHidden ? t('show') : t('hide')) + '</span>' + eyeSvg(isHidden) + '</button>';
    menu.classList.remove('hidden');
    const mw = menu.offsetWidth || 200, mh = menu.offsetHeight || 220;
    menu.style.left = Math.max(8, Math.min(window.innerWidth - mw - 8, clientX)) + 'px';
    menu.style.top = Math.max(8, Math.min(window.innerHeight - mh - 8, clientY)) + 'px';
    menu.onclick = (e) => {
      const b = e.target.closest('button[data-cact]');
      if (!b || b.disabled) return;
      const act = b.dataset.cact;
      closeCtxMenu();
      if (act === 'rot270') rotatePlacement(uid, 270);
      else if (act === 'rot90') rotatePlacement(uid, 90);
      else if (act === 'rot180') rotatePlacement(uid, 180);
      else if (act === 'lock') toggleLock(uid);
      else if (act === 'hide') toggleHidden(uid);
    };
  }
  function closeCtxMenu() {
    const m = $('#ctxMenu');
    if (m) { m.classList.add('hidden'); m.innerHTML = ''; m.onclick = null; }
  }

  // ------------------------------------------------------------------ keyboard
  function onKeyDown(e) {
    const S = App().S;
    if (!S.project || S.step !== 4) return;
    if ($('#modalRoot') && $('#modalRoot').children.length) return;
    const ov = $('#loadingOverlay'); if (ov && !ov.classList.contains('hidden')) return;
    const tgt = e.target;
    if (tgt && (tgt.tagName === 'INPUT' || tgt.tagName === 'TEXTAREA' || tgt.tagName === 'SELECT' || tgt.isContentEditable)) return;
    const a = adj();
    const c = curContainer(); if (!c) return;
    const uid = a.selectedUid;
    const p = uid ? (c.placements || []).find(q => q.uid === uid) : null;
    const key = e.key;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && key.toLowerCase() === 'z') {
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
      return;
    }
    if (mod && key.toLowerCase() === 'y') { e.preventDefault(); redo(); return; }
    if (key === 'Escape') { closeCtxMenu(); if (a.selectedUid) { a.selectedUid = null; onSelectionChanged(); } return; }
    if (!p) return;
    const step = Math.max(1, Number(a.snapStep) || 10) * (e.shiftKey && !['r', 'R', 'l', 'L'].includes(key) ? 10 : 1);
    const tryMove = (nx, ny, nz) => {
      e.preventDefault();
      if (p.locked) { App().toast(t('cannot_move_locked'), 'warning'); return; }
      const chk = quickCheck(uid, nx, ny, nz);
      if (!chk.ok) { App().toast(chk.reason || t('toast_error'), 'warning'); return; }
      applyMove(uid, nx, ny, nz);
    };
    if (key === 'ArrowLeft') tryMove(p.x - step, p.y, p.z);
    else if (key === 'ArrowRight') tryMove(p.x + step, p.y, p.z);
    else if (key === 'ArrowUp') tryMove(p.x, p.y - step, p.z);
    else if (key === 'ArrowDown') tryMove(p.x, p.y + step, p.z);
    else if (key === 'PageUp') tryMove(p.x, p.y, p.z + step);
    else if (key === 'PageDown') tryMove(p.x, p.y, Math.max(0, p.z - step));
    else if (key === 'r' || key === 'R') { e.preventDefault(); rotatePlacement(uid, key === 'R' ? 270 : 90); }
    else if (key === 'l' || key === 'L') { e.preventDefault(); toggleLock(uid); }
  }

  // ------------------------------------------------------------------ public
  function reset() {
    if (viewer) {
      viewer.destroyed = true;
      if (viewer._ro) { try { viewer._ro.disconnect(); } catch (e) {} }
    }
    viewer = null;
    builtPlanId = null;
    closeCtxMenu();
  }
  function enter() {
    const panel = $('#panel-adjust');
    const pl = curPlan();
    if (!pl || !pl.containers || !pl.containers.length) { App().toast(t('step_locked_plan'), 'warning'); App().setStep(3); return; }
    const needRebuild = (!viewer || builtPlanId !== pl.id || !$('#viewerCanvas'));
    if (needRebuild) {
      buildShell();
    } else {
      requestAnimationFrame(() => { if (viewer) { viewer.resize(); } loadScene(false); });
    }
  }
  function onLanguageChange() {
    builtPlanId = null;
    enter();
  }

  window.addEventListener('keydown', onKeyDown);
  window.Adjust = { enter: enter, reset: reset, onLanguageChange: onLanguageChange, getViewer: function () { return viewer; } };
})();
