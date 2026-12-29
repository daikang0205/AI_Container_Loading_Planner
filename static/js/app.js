/* AI Container Loading Planner - frontend application (projects, data, attributes, optimisation, report).
 * Step 4 (3D adjustment) lives in adjust.js and is accessed via window.Adjust.
 */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const DIM_FACTOR = { mm: 1, cm: 10, m: 1000 };
  const WEIGHT_FACTOR = { kg: 1, ton: 1000, lb: 0.45359237 };
  const STATUS_BADGE = { feasible: 'badge-green', confirmed: 'badge-green', confirm: 'badge-amber', infeasible: 'badge-red' };
  const ICON_3D = '<svg class="ns-ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l9 5v10l-9 5-9-5V7z"/><path d="M12 22V12M21 7l-9 5-9-5"/></svg>';
  const LOCALES = { zh: 'zh-CN', en: 'en-GB', es: 'es-ES', ru: 'ru-RU' };
  const PALETTE = ['#2FCF9B', '#8B7BF0', '#4CA8F2', '#FF6B8A', '#F7A43A', '#3FC3D6', '#F2855E', '#9BCB5B', '#BE73D8', '#F4C94E', '#6A9BF5', '#E57373'];
  const DEFAULT_ATTRS = {
    allow_rot: true, rot_angles: [90, 180, 270], allow_flip: false, allow_tilt: false, up_face: 'top',
    bottom_down: true, must_floor: false, allow_on_top: false, same_type_only: false, max_layers: 1, max_top_load: 0,
    allow_contact: true, gap: 0, fragile: false, cg_note: '', forklift_dir: '', fixing: ''
  };

  const S = {
    boot: null, lang: 'zh', serverMsgs: {}, projects: [], project: null, step: 1,
    filter: 'all', search: '', selectedLineIds: new Set(), currentLineId: null,
    dataValidation: null, insights: null, insightsDirty: true,
    adj: { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null },
    report: { previewUrl: null, previewHttpUrl: null, previewLoading: false, logos: null, compare: new Set(), previewTimer: null },
    saving: false, pendingPatch: null, saveTimer: null, lastSaveOk: true
  };

  // ------------------------------------------------------------------ i18n
  function t(key, params) {
    const ui = (window.I18N && window.I18N[S.lang]) || {};
    const zh = (window.I18N && window.I18N.zh) || {};
    const srv = S.serverMsgs[S.lang] || {};
    const srvZh = S.serverMsgs.zh || {};
    let s = ui[key];
    if (s === undefined) s = srv[key];
    if (s === undefined) s = zh[key];
    if (s === undefined) s = srvZh[key];
    if (s === undefined) return key;
    if (params) s = String(s).replace(/\{(\w+)\}/g, (m, k) => (params[k] !== undefined && params[k] !== null ? params[k] : m));
    return s;
  }
  function formatIssue(issue) {
    if (!issue) return '';
    const code = issue.code || '';
    const msgs = S.serverMsgs[S.lang] || {};
    const zh = S.serverMsgs.zh || {};
    let tpl;
    if (code) {
      let key = (msgs[code] !== undefined) ? code : ('issue_' + code);
      tpl = msgs[key];
      if (tpl === undefined) tpl = zh[key];
      if (tpl === undefined) tpl = zh['issue_' + code];
      if (tpl === undefined) {
        const u = t('issue_' + code);
        if (u !== 'issue_' + code) tpl = u;
      }
    }
    if (tpl === undefined) return issue.message || code;
    const params = Object.assign({}, issue.params || {});
    if (params.side) {
      const dk = 'dir_' + params.side;
      params.side = msgs[dk] !== undefined ? msgs[dk] : (zh[dk] !== undefined ? zh[dk] : params.side);
    }
    return String(tpl).replace(/\{(\w+)\}/g, (m, k) => (params[k] !== undefined && params[k] !== null ? params[k] : m));
  }
  async function loadServerMsgs(lang) {
    if (S.serverMsgs[lang]) return;
    try {
      const res = await fetch('/api/i18n/' + lang).then(r => r.json());
      if (res && res.messages) S.serverMsgs[lang] = res.messages;
    } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------------ helpers
  function esc(v) {
    return String(v === undefined || v === null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function deepCopy(o) { return JSON.parse(JSON.stringify(o)); }
  function randId(p) { return p + '_' + Math.random().toString(36).slice(2, 10); }
  function numVal(v, def) { if (v === '' || v === null || v === undefined) return def; const n = parseFloat(String(v).replace(',', '.')); return isNaN(n) ? def : n; }
  function round(v, d) { const m = Math.pow(10, d || 0); return Math.round((v + Number.EPSILON) * m) / m; }
  function fmt(v, dec) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    const d = dec === undefined ? (Math.abs(v) >= 100 ? 0 : 1) : dec;
    return Number(v).toFixed(d).replace(/\.0+$/, m => d > 0 ? '' : m).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }
  function fmtInt(v) { return (v === null || v === undefined || isNaN(v)) ? '—' : Math.round(v).toLocaleString(LOCALES[S.lang] || 'en'); }
  function fmt1(v) { return (v === null || v === undefined || isNaN(v)) ? '—' : Number(v).toLocaleString(LOCALES[S.lang] || 'en', { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }
  function fmtDateTime(ts) { if (!ts) return ''; try { return new Date(ts).toLocaleString(LOCALES[S.lang] || 'en', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; } }
  function fmtDateTimeFull(ts) { if (!ts) return ''; try { return new Date(ts).toLocaleString(LOCALES[S.lang] || 'en'); } catch (e) { return ''; } }
  function dimUnit() { return (S.project && S.project.settings && S.project.settings.dim_unit) || 'mm'; }
  function weightUnit() { return (S.project && S.project.settings && S.project.settings.weight_unit) || 'kg'; }
  function dimDisp(mm) { return round((Number(mm) || 0) / DIM_FACTOR[dimUnit()], 3); }
  function dimInputVal(mm) { const v = dimDisp(mm); return v ? String(v) : ''; }
  function weightDisp(kg) { return round((Number(kg) || 0) / WEIGHT_FACTOR[weightUnit()], 4); }
  function weightInputVal(kg) { const v = weightDisp(kg); return v ? String(v) : ''; }
  function unitLabel(kind) { return t('units_' + (kind === 'dim' ? dimUnit() : weightUnit())); }

  function normalizeAttrs(a) {
    const out = Object.assign({}, DEFAULT_ATTRS, { rot_angles: [90, 180, 270] });
    if (a && typeof a === 'object') {
      ['allow_rot', 'allow_flip', 'allow_tilt', 'bottom_down', 'must_floor', 'allow_on_top', 'same_type_only', 'allow_contact', 'fragile'].forEach(k => { if (k in a) out[k] = !!a[k]; });
      if (Array.isArray(a.rot_angles)) out.rot_angles = a.rot_angles.map(Number).filter(x => [90, 180, 270].includes(x)).filter((x, i, arr) => arr.indexOf(x) === i).sort((x, y) => x - y);
      if (['top', 'bottom', 'front', 'back', 'left', 'right', 'any'].includes(a.up_face)) out.up_face = a.up_face;
      if ('max_layers' in a) out.max_layers = Math.max(1, Math.min(99, Math.round(numVal(a.max_layers, 1))));
      if ('max_top_load' in a) out.max_top_load = Math.max(0, numVal(a.max_top_load, 0));
      if ('gap' in a) out.gap = Math.max(0, Math.min(2000, numVal(a.gap, 0)));
      ['cg_note', 'forklift_dir', 'fixing'].forEach(k => { if (k in a && a[k] !== null && a[k] !== undefined) out[k] = String(a[k]).slice(0, 200); });
    }
    if (!out.allow_rot) out.rot_angles = [];
    if (out.bottom_down) out.up_face = 'top';
    if (out.up_face === 'top') out.bottom_down = true;
    return out;
  }
  function attrsConflict(a) {
    a = normalizeAttrs(a);
    if (a.up_face === 'top' || a.up_face === 'any') return false;
    return !(a.allow_flip || a.allow_tilt);
  }
  function defaultAttrs() {
    return normalizeAttrs((S.project && S.project.settings && S.project.settings.default_attrs) || (S.boot && S.boot.default_attrs) || DEFAULT_ATTRS);
  }

  // ------------------------------------------------------------------ UI primitives
  function toast(msg, type) {
    const root = $('#toastRoot');
    if (!root) return;
    const el = document.createElement('div');
    el.className = 'toast ' + (type || 'info');
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.transition = 'opacity .25s'; el.style.opacity = '0'; setTimeout(() => el.remove(), 260); }, 3600);
  }
  function reportError(e) {
    console.error(e);
    let msg = (e && e.message) || t('toast_error');
    const map = {
      not_confirmed: 'step_locked_confirm', data_errors: 'validation_errors', no_equipment: 'issue_no_equipment',
      no_cargo: 'issue_no_instances', no_plan: 'no_plans_none', 'project not found': 'err_project_not_found',
      'plan not found': 'err_plan_not_found', 'file is required': 'file_required',
      'invalid json': 'err_invalid_json', 'file too large (max 30 MB)': 'err_file_too_large',
      'unsupported_file': 'err_unsupported_file', 'version not found': 'err_version_not_found',
      'invalid version': 'err_invalid_version', 'no_auto_snapshot': 'err_no_auto_snapshot',
      'not_confirmable': 'err_not_confirmable', 'container_index invalid': 'err_container_index_invalid',
      'container_index out of range': 'err_container_index_out_of_range', 'logo not found': 'err_logo_not_found',
      'sample file not available': 'err_sample_unavailable', 'duplicate failed': 'err_duplicate_failed'
    };
    let params = { n: 1 };
    if (msg.indexOf('parse_failed:') === 0) { params = { detail: msg.slice(13).trim() }; msg = 'err_parse_failed'; }
    else if (msg.indexOf('pdf_failed:') === 0) { params = { detail: msg.slice(11).trim() }; msg = 'err_pdf_failed'; }
    else if (msg.indexOf('export_failed:') === 0) { params = { detail: msg.slice(14).trim() }; msg = 'err_export_failed'; }
    else if (msg.indexOf('server_error:') === 0) { params = { detail: msg.slice(13).trim() }; msg = 'err_server_error'; }
    else if (msg.indexOf('invalid_container:') === 0) { params = {}; msg = 'err_invalid_container'; }
    else if (map[msg]) msg = map[msg];
    if (params.detail === undefined && map[msg]) {
      // already mapped key
    } else if (!map[msg] && params.detail === undefined) {
      // unknown raw backend message: try to localise if it is a known server key
      const sk = S.serverMsgs[S.lang] && S.serverMsgs[S.lang][msg] !== undefined ? S.serverMsgs[S.lang][msg]
        : ((S.serverMsgs.zh && S.serverMsgs.zh[msg] !== undefined) ? S.serverMsgs.zh[msg] : null);
      if (sk !== null) { toast(String(sk), 'error'); return; }
    }
    msg = t(msg, params);
    toast(msg, 'error');
  }
  function loading(show, text, sub) {
    const el = $('#loadingOverlay');
    if (!el) return;
    if (show) {
      $('#loadingText').textContent = text || t('loading');
      $('#loadingSub').textContent = sub || '';
      el.classList.remove('hidden');
    } else el.classList.add('hidden');
  }
  function confirmModal(title, message, opts) {
    opts = opts || {};
    return new Promise(resolve => {
      const root = $('#modalRoot');
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      wrap.innerHTML = '<div class="modal modal-sm"><div class="modal-head"><h3>' + esc(title) + '</h3></div><div class="modal-body"><div class="small" style="line-height:1.6;color:#3b4c61;white-space:pre-line">' + esc(message) + '</div></div><div class="modal-foot">' + (opts.hideCancel ? '' : '<button class="btn btn-outline" data-act="cancel">' + esc(opts.cancelText || t('cancel')) + '</button>') + '<button class="btn ' + (opts.danger ? 'btn-danger-solid' : 'btn-primary') + '" data-act="ok">' + esc(opts.confirmText || t('confirm')) + '</button></div></div>';
      root.appendChild(wrap);
      const done = (v) => { wrap.remove(); resolve(v); };
      const cancelVal = opts.cancelValue !== undefined ? opts.cancelValue : false;
      const confirmVal = opts.confirmValue !== undefined ? opts.confirmValue : true;
      const dismissVal = opts.dismissValue !== undefined ? opts.dismissValue : false;
      const cancelBtn = wrap.querySelector('[data-act="cancel"]');
      if (cancelBtn) cancelBtn.onclick = () => done(cancelVal);
      wrap.querySelector('[data-act="ok"]').onclick = () => done(confirmVal);
      wrap.addEventListener('click', e => { if (e.target === wrap) done(dismissVal); });
      const onKey = (e) => {
        if (e.key === 'Escape') {
          document.removeEventListener('keydown', onKey);
          document.removeEventListener('keydown', onKey, true);
          done(dismissVal);
        }
      };
      document.addEventListener('keydown', onKey);
      const okBtn = wrap.querySelector('[data-act="ok"]');
      if (okBtn) setTimeout(() => { try { okBtn.focus(); } catch (e) {} }, 0);
    });
  }
  function closeModal() {
    const root = $('#modalRoot');
    if (root) root.innerHTML = '';
  }
  function closeCtxMenu() { const el = $('#ctxMenu'); if (el) { el.classList.add('hidden'); el.innerHTML = ''; } }

  // ------------------------------------------------------------------ API & saving
  async function apiFetch(method, url, body) {
    const init = { method: method, headers: {} };
    if (body instanceof FormData) init.body = body;
    else if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
    const res = await fetch(url, init);
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-json */ }
    if (!res.ok || (data && data.ok === false)) {
      const err = new Error((data && data.error) || ('HTTP ' + res.status));
      err.data = data; err.status = res.status;
      throw err;
    }
    return data;
  }
  function mergeDeep(a, b) {
    const out = Object.assign({}, a || {});
    for (const k in (b || {})) {
      const v = b[k];
      if (v && typeof v === 'object' && !Array.isArray(v) && out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) out[k] = mergeDeep(out[k], v);
      else out[k] = v;
    }
    return out;
  }
  function setSaveInd(state) {
    S.lastSaveOk = state !== 'error';
    const map = { saving: t('save_saving'), saved: t('save_saved'), error: t('save_error') };
    const txt = map[state] || '';
    const top = $('#saveIndicator');
    if (top) { top.textContent = txt; top.classList.toggle('err', state === 'error'); }
    const side = $('#sideSave');
    if (side) { side.textContent = txt; side.classList.toggle('err', state === 'error'); }
  }
  function queueSave(patch) {
    S.pendingPatch = mergeDeep(S.pendingPatch || {}, patch);
    setSaveInd('saving');
    if (S.saveTimer) clearTimeout(S.saveTimer);
    S.saveTimer = setTimeout(() => { S.saveTimer = null; flushSave(); }, 220);
  }
  async function flushSave() {
    if (S.saving) return;
    if (!S.pendingPatch || !S.project) { setSaveInd('saved'); return; }
    S.saving = true;
    const patch = S.pendingPatch; S.pendingPatch = null;
    const pid = S.project.id;
    try {
      await apiFetch('PUT', '/api/projects/' + pid, patch);
      if (!S.pendingPatch) setSaveInd('saved');
    } catch (e) {
      setSaveInd('error');
      reportError(e);
    } finally {
      S.saving = false;
      if (S.pendingPatch) { clearTimeout(S.saveTimer); S.saveTimer = setTimeout(() => { S.saveTimer = null; flushSave(); }, 60); }
    }
  }
  async function flushSaveNow() {
    if (S.saveTimer) { clearTimeout(S.saveTimer); S.saveTimer = null; }
    await flushSave();
    let guard = 0;
    while (S.saving && guard++ < 100) await new Promise(r => setTimeout(r, 40));
    if (S.pendingPatch) await flushSave();
  }
  function saveLastProject() { try { if (S.project) localStorage.setItem('clp_last_project', S.project.id); } catch (e) {} }

  // ------------------------------------------------------------------ topbar / sidebar / navigation
  function applyStaticI18n() {
    document.documentElement.lang = S.lang;
    $$('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
    $$('[data-i18n-ph]').forEach(el => { el.setAttribute('placeholder', t(el.dataset.i18nPh)); });
    document.title = t('app_title') + ' · ' + t('app_sub');
    const ls = $('#langSelect');
    if (ls) ls.value = S.lang;
    syncUnitSelects();
    renderTopbar();
  }
  function syncUnitSelects() {
    const du = (S.project && S.project.settings && S.project.settings.dim_unit) || 'mm';
    const wu = (S.project && S.project.settings && S.project.settings.weight_unit) || 'kg';
    const ds = $('#dimUnitSelect'), ws = $('#weightUnitSelect');
    if (ds) ds.value = du;
    if (ws) ws.value = wu;
  }
  function renderTopbar() {
    const tp = $('#topProject');
    const uc = $('#unitControls');
    if (!S.project || $('#projectsView') && !$('#projectsView').classList.contains('hidden')) {
      if (tp) tp.innerHTML = '';
      if (uc) uc.style.display = 'none';
      return;
    }
    if (uc) uc.style.display = 'flex';
    if (tp) {
      const p = S.project;
      const meta = [p.customer, p.po].filter(Boolean).join(' · ');
      tp.innerHTML = '<span class="tp-name">' + esc(p.name || '') + '</span>' + (meta ? '<span class="tp-meta">' + esc(meta) + '</span>' : '') + (S.project.archived ? ' <span class="badge badge-gray no-dot">' + esc(t('archive')) + '</span>' : '');
    }
    syncUnitSelects();
  }
  function activePlan() {
    const p = S.project;
    if (!p) return null;
    const plans = p.plans || [];
    for (const pl of plans) if (pl.id === p.active_plan_id) return pl;
    return plans.length ? plans[0] : null;
  }
  function canAccessStep(n) {
    if (!S.project) return false;
    const rows = S.project.rows || [];
    if (n === 1) return true;
    if (n === 2) return rows.length > 0;
    if (n === 3) return rows.length > 0 && !!S.project.data_confirmed;
    return rows.length > 0 && !!activePlan();
  }
  function lockedMsg(n) {
    if (n === 2) return t('step_locked_data');
    if (n === 3) return t('step_locked_confirm');
    return t('step_locked_plan');
  }
  function renderSidebar() {
    const p = S.project;
    if (!p) return;
    const sp = $('#sideProject');
    if (sp) {
      const lines = (p.rows || []).length;
      const pkgs = (p.rows || []).reduce((a, r) => a + (Number(r.qty) || 0), 0);
      sp.innerHTML = '<div class="sp-label">' + esc(t('sidebar_project')) + '</div><div class="sp-name">' + esc(p.name || '—') + '</div><div class="sp-meta">' + esc([p.customer, p.po].filter(Boolean).join(' · ') || '—') + '<br>' + esc(t('card_rows')) + ': ' + lines + ' · ' + esc(t('card_packages')) + ': ' + pkgs + '</div>';
    }
    $$('#stepNav .step-btn').forEach(btn => {
      const n = +btn.dataset.step;
      btn.classList.toggle('active', n === S.step);
      btn.classList.toggle('locked', !canAccessStep(n));
      let done = false;
      if (n === 1) done = !!p.data_confirmed;
      else if (n === 2) done = !!p.data_confirmed;
      else if (n === 3 || n === 4) done = !!activePlan();
      btn.classList.toggle('done', done);
    });
  }
  function setStep(n) {
    if (!S.project) return;
    if (!canAccessStep(n)) { toast(lockedMsg(n), 'warning'); return; }
    closeCtxMenu();
    S.step = n;
    $$('.panel').forEach(p => p.classList.add('hidden'));
    const ids = ['panel-data', 'panel-attrs', 'panel-optimize', 'panel-adjust', 'panel-report'];
    const panel = document.getElementById(ids[n - 1]);
    if (panel) panel.classList.remove('hidden');
    renderSidebar();
    if (n === 1) renderDataPanel();
    else if (n === 2) renderAttrsPanel();
    else if (n === 3) renderOptimizePanel();
    else if (n === 4) { if (window.Adjust) window.Adjust.enter(); }
    else if (n === 5) renderReportPanel();
    if (S.project && S.project.id) saveLastProject();
  }
  function resetProjectState() {
    S.selectedLineIds = new Set();
    S.currentLineId = null;
    S.dataValidation = null;
    S.insights = null; S.insightsDirty = true;
    S.noFeasible = false;
    S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
    S.report.compare = new Set();
    S.report.previewUrl = null; S.report.previewHttpUrl = null; S.report.logos = null;
    ['panel-attrs', 'panel-optimize', 'panel-adjust', 'panel-report'].forEach(id => { const el = document.getElementById(id); if (el) el.innerHTML = ''; });
    if (window.Adjust && window.Adjust.reset) window.Adjust.reset();
  }
  function enterWorkbench(step) {
    $('#projectsView').classList.add('hidden');
    $('#workbench').classList.remove('hidden');
    $('#toastRoot').classList.add('in-workbench');
    applyStaticI18n();
    renderSidebar();
    setSaveInd('saved');
    setStep(step || 1);
  }
  async function goProjects() {
    closeCtxMenu(); closeModal();
    await flushSaveNow();
    S.project = null;
    try { localStorage.removeItem('clp_last_project'); } catch (e) {}
    $('#workbench').classList.add('hidden');
    $('#projectsView').classList.remove('hidden');
    $('#toastRoot').classList.remove('in-workbench');
    $('#topProject').innerHTML = '';
    $('#unitControls').style.display = 'none';
    await refreshProjects();
    renderProjects();
  }

  // ------------------------------------------------------------------ projects view
  async function refreshProjects() {
    try {
      const res = await apiFetch('GET', '/api/projects');
      S.projects = res.projects || [];
    } catch (e) { reportError(e); }
  }
  function statusBadge(st) {
    if (!st) return '';
    return '<span class="badge ' + (STATUS_BADGE[st] || 'badge-gray') + '">' + esc(t('status_' + st)) + '</span>';
  }
  function filteredProjects() {
    const q = (S.search || '').trim().toLowerCase();
    return S.projects.filter(p => {
      if (S.filter === 'active' && p.archived) return false;
      if (S.filter === 'archived' && !p.archived) return false;
      if (!q) return true;
      return ((p.name || '') + ' ' + (p.customer || '') + ' ' + (p.po || '')).toLowerCase().includes(q);
    });
  }
  function renderProjects() {
    const grid = $('#projectsGrid');
    if (!grid) return;
    $$('#projectFilter .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.filter === S.filter));
    const list = filteredProjects();
    if (!S.projects.length) {
      grid.innerHTML = '<div class="empty-state"><div class="empty-ico">▣</div><h3>' + esc(t('empty_projects_title')) + '</h3><div>' + esc(t('empty_projects_sub')) + '</div></div>';
      return;
    }
    if (!list.length) {
      grid.innerHTML = '<div class="empty-state"><h3>' + esc(t('no_projects_match')) + '</h3></div>';
      return;
    }
    grid.innerHTML = list.map(p => {
      const planTxt = p.has_plan ? (esc(String(p.container_count || 0)) + ' × ' + esc((p.plan_status ? t('status_' + p.plan_status) : ''))) : '';
      const utilTxt = (p.utilization_pct !== null && p.utilization_pct !== undefined) ? (Number(p.utilization_pct).toFixed(1) + '%') : '—';
      return '<div class="proj-card' + (p.archived ? ' archived' : '') + '" data-id="' + esc(p.id) + '">' +
        '<div class="proj-card-top"><div><div class="proj-name">' + esc(p.name || '—') + '</div><div class="proj-sub">' + esc([p.customer, p.po].filter(Boolean).join(' · ') || '—') + '</div></div>' +
        (p.has_plan ? statusBadge(p.plan_status) : '<span class="badge badge-gray">' + esc(t('card_noplan')) + '</span>') + '</div>' +
        '<div class="proj-stats"><span>' + esc(t('card_rows')) + ': <b>' + p.rows_count + '</b></span><span>' + esc(t('card_packages')) + ': <b>' + p.packages + '</b></span>' +
        (p.has_plan ? '<span>' + esc(t('card_containers')) + ': <b>' + p.container_count + '</b></span><span>' + esc(t('card_utilization')) + ': <b>' + utilTxt + '</b></span>' : '') +
        '<span>' + (p.data_confirmed ? '<b style="color:#0b7a55">' + esc(t('card_confirmed')) + '</b>' : '<b style="color:#9a6700">' + esc(t('card_unconfirmed')) + '</b>') + '</span></div>' +
        '<div class="proj-foot"><span class="proj-updated">' + esc((p.source_file || '') + ' · ' + t('card_updated') + ' ' + fmtDateTime(p.updated_at)) + '</span>' +
        '<div class="proj-actions">' +
        '<button class="btn btn-outline" data-act="dup" title="' + esc(t('duplicate')) + '">' + esc(t('duplicate')) + '</button>' +
        '<button class="btn btn-outline" data-act="arch" title="' + esc(p.archived ? t('unarchive') : t('archive')) + '">' + esc(p.archived ? t('unarchive') : t('archive')) + '</button>' +
        '<button class="btn btn-danger" data-act="del">' + esc(t('delete')) + '</button>' +
        '</div></div></div>';
    }).join('');
  }
  async function openProjectById(id) {
    loading(true, t('loading'));
    try {
      const res = await apiFetch('GET', '/api/projects/' + id);
      S.project = res.project;
      resetProjectState();
      saveLastProject();
      enterWorkbench(1);
    } catch (e) { reportError(e); }
    finally { loading(false); }
  }

  // ------------------------------------------------------------------ upload modal
  function openUploadModal(mode) {
    const isImport = mode === 'import';
    const root = $('#modalRoot');
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.innerHTML = '<div class="modal modal-lg">' +
      '<div class="modal-head"><h3>' + esc(isImport ? t('import_title') : t('new_upload_title')) + '</h3><p>' + esc(isImport ? t('import_sub') : t('new_upload_sub')) + '</p></div>' +
      '<div class="modal-body">' +
      '<div class="dropzone" id="upDrop"><div class="dz-main">' + esc(t('dropzone_main')) + '</div><div class="dz-hint">' + esc(t('dropzone_hint')) + '</div><div class="dz-file hidden" id="upFileTag"></div><input type="file" id="upFile" class="hidden" accept=".xlsx,.xlsm,.xls,.csv,.txt,.tsv,.pdf" /></div>' +
      '<div class="card-title" style="margin-top:6px"><span class="bar"></span>' + esc(t('parse_options')) + '</div>' +
      '<div class="form-grid-3">' +
      '<div class="form-row"><label>' + esc(t('opt_dim_unit')) + '</label><select class="input" id="upDim"><option value="auto">' + esc(t('opt_auto')) + '</option><option value="mm">mm</option><option value="cm">cm</option><option value="m">m</option></select></div>' +
      '<div class="form-row"><label>' + esc(t('opt_weight_unit')) + '</label><select class="input" id="upWt"><option value="auto">' + esc(t('opt_auto')) + '</option><option value="kg">kg</option><option value="lb">lb</option><option value="ton">ton</option><option value="g">g</option></select></div>' +
      '<div class="form-row"><label>' + esc(t('opt_weight_basis')) + '</label><select class="input" id="upBasis"><option value="auto">' + esc(t('opt_auto')) + '</option><option value="per_package">' + esc(t('opt_per_package')) + '</option><option value="line_total">' + esc(t('opt_line_total')) + '</option></select></div>' +
      '</div>' +
      (isImport ? '' : '<div class="card-title" style="margin-top:14px"><span class="bar"></span>' + esc(t('meta_project_info')) + '</div>' +
        '<div class="form-grid">' +
        '<div class="form-row"><label>' + esc(t('meta_name')) + '</label><input class="input" id="upName" type="text" /></div>' +
        '<div class="form-row"><label>' + esc(t('meta_customer')) + '</label><input class="input" id="upCustomer" type="text" /></div>' +
        '<div class="form-row"><label>' + esc(t('meta_po')) + '</label><input class="input" id="upPo" type="text" /></div>' +
        '<div class="form-row"><label>' + esc(t('meta_notes')) + '</label><input class="input" id="upNotes" type="text" /></div>' +
        '</div>') +
      '</div>' +
      '<div class="modal-foot"><button class="btn btn-outline" data-act="cancel">' + esc(t('cancel')) + '</button><button class="btn btn-primary" data-act="submit">' + esc(isImport ? t('btn_import_upload') : t('btn_parse_upload')) + '</button></div>' +
      '</div>';
    root.appendChild(wrap);
    let chosen = null;
    const fileInput = $('#upFile', wrap), drop = $('#upDrop', wrap), tag = $('#upFileTag', wrap);
    drop.onclick = () => fileInput.click();
    fileInput.onchange = () => { chosen = fileInput.files && fileInput.files[0]; if (chosen) showChosen(); };
    const showChosen = () => { tag.classList.remove('hidden'); tag.textContent = chosen.name + '  (' + (chosen.size / 1024).toFixed(0) + ' KB)'; };
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('drag'); };
    drop.ondragleave = () => drop.classList.remove('drag');
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('drag'); if (e.dataTransfer.files && e.dataTransfer.files.length) { chosen = e.dataTransfer.files[0]; showChosen(); } };
    wrap.querySelector('[data-act="cancel"]').onclick = () => wrap.remove();
    wrap.addEventListener('click', e => { if (e.target === wrap) wrap.remove(); });
    wrap.querySelector('[data-act="submit"]').onclick = async () => {
      if (!chosen) { toast(t('file_required'), 'warning'); return; }
      if (chosen.size > 30 * 1024 * 1024) { toast(t('file_too_large'), 'warning'); return; }
      const fd = new FormData();
      fd.append('file', chosen, chosen.name);
      fd.append('dim_unit', $('#upDim', wrap).value);
      fd.append('weight_unit', $('#upWt', wrap).value);
      fd.append('weight_basis', $('#upBasis', wrap).value);
      fd.append('lang', S.lang);
      if (!isImport) {
        fd.append('name', $('#upName', wrap).value.trim());
        fd.append('customer', $('#upCustomer', wrap).value.trim());
        fd.append('po', $('#upPo', wrap).value.trim());
        fd.append('notes', $('#upNotes', wrap).value.trim());
      }
      loading(true, t('parsing'), t('parsing_hint'));
      try {
        const url = isImport ? ('/api/projects/' + S.project.id + '/import') : '/api/projects';
        const res = await apiFetch('POST', url, fd);
        wrap.remove();
        S.project = res.project;
        resetProjectState();
        saveLastProject();
        loading(false);
        enterWorkbench(1);
        toast(t('toast_saved'), 'success');
      } catch (e) { loading(false); reportError(e); }
    };
  }
  async function loadSampleProject() {
    loading(true, t('parsing'), t('sample_loading') || '');
    try {
      const res = await apiFetch('POST', '/api/projects', { sample: true, lang: S.lang });
      S.project = res.project;
      resetProjectState();
      saveLastProject();
      loading(false);
      enterWorkbench(1);
    } catch (e) { loading(false); reportError(e); }
  }

  // ================================================================== STEP 1: DATA
  function computeTotals(rows) {
    let pkgs = 0, vol = 0, gross = 0, net = 0;
    (rows || []).forEach(r => {
      const q = Number(r.qty) || 0;
      const v = (Number(r.length) || 0) * (Number(r.width) || 0) * (Number(r.height) || 0) / 1e9;
      pkgs += q; vol += v * q; gross += (Number(r.gross_per) || 0) * q; net += (Number(r.net_per) || 0) * q;
    });
    return { packages: pkgs, volume: vol, gross: gross, net: net };
  }
  function rowVolume(row) { return (Number(row.length) || 0) * (Number(row.width) || 0) * (Number(row.height) || 0) / 1e9; }
  function parseNoteList() {
    return (S.project.parse_notes || []).map(n => formatIssue(n));
  }
  function updateDataKpis() {
    const el = $('#dataKpis');
    if (!el || !S.project) return;
    const tt = computeTotals(S.project.rows);
    el.innerHTML = kpiHtml(tt, S.project.rows.length);
  }
  function kpiHtml(tt, lines) {
    return '<div class="kpi k-teal"><div class="k-label">' + esc(t('kpi_packages')) + '</div><div class="k-val">' + fmtInt(tt.packages) + '<small>' + esc(t('pcs')) + '</small></div></div>' +
      '<div class="kpi"><div class="k-label">' + esc(t('kpi_lines')) + '</div><div class="k-val">' + fmtInt(lines) + '</div></div>' +
      '<div class="kpi k-blue"><div class="k-label">' + esc(t('kpi_volume')) + '</div><div class="k-val">' + fmt(tt.volume, 2) + '<small>m³</small></div></div>' +
      '<div class="kpi k-amber"><div class="k-label">' + esc(t('kpi_gross')) + '</div><div class="k-val">' + fmt1(tt.gross) + '<small>kg</small></div></div>' +
      '<div class="kpi k-purple"><div class="k-label">' + esc(t('kpi_net')) + '</div><div class="k-val">' + fmt1(tt.net) + '<small>kg</small></div></div>';
  }
  function rowStateSets() {
    const err = new Set(), warn = new Set();
    if (S.dataValidation && S.dataValidation.issues) {
      S.dataValidation.issues.forEach(iss => {
        if (iss.row === undefined || iss.row === null) return;
        if (iss.severity === 'error') err.add(iss.row); else if (iss.severity === 'warning') warn.add(iss.row);
      });
    }
    return { err, warn };
  }
  function rowHtml(row, idx, dimU, wtU, sets) {
    const sel = S.selectedLineIds.has(row.id);
    const cls = (sel ? 'sel ' : '') + (sets.err.has(idx) ? 'has-error ' : (sets.warn.has(idx) ? 'has-warning' : ''));
    const volPc = rowVolume(row);
    const volTot = volPc * (Number(row.qty) || 0);
    const opts = ' data-idx="' + idx + '"';
    return '<tr class="' + cls + '" data-row="' + idx + '">' +
      '<td class="center"><input type="checkbox" class="row-chk"' + opts + (sel ? ' checked' : '') + '></td>' +
      '<td class="center"><input type="color" class="color-dot-btn row-color"' + opts + ' value="' + esc(row.color || '#4CA8F2') + '" title="' + esc(t('col_color')) + '"></td>' +
      '<td><input class="cell-input pkg" data-field="pkg_no"' + opts + ' value="' + esc(row.pkg_no || '') + '"></td>' +
      '<td><input class="cell-input po" data-field="po"' + opts + ' value="' + esc(row.po || '') + '"></td>' +
      '<td><input class="cell-input desc" data-field="description"' + opts + ' value="' + esc(row.description || '') + '"></td>' +
      '<td><input class="cell-input model" data-field="model"' + opts + ' value="' + esc(row.model || '') + '"></td>' +
      '<td><input class="cell-input num-sm" type="number" min="0" step="1" data-field="qty"' + opts + ' value="' + esc(row.qty) + '"></td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="length"' + opts + ' value="' + esc(dimInputVal(row.length)) + '"></td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="width"' + opts + ' value="' + esc(dimInputVal(row.width)) + '"></td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="height"' + opts + ' value="' + esc(dimInputVal(row.height)) + '"></td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="gross_per"' + opts + ' value="' + esc(weightInputVal(row.gross_per)) + '"></td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="net_per"' + opts + ' value="' + esc(weightInputVal(row.net_per)) + '"></td>' +
      '<td class="calc" data-calc="pc-' + idx + '">' + fmt(volPc, 4) + '</td>' +
      '<td class="calc bold" data-calc="tot-' + idx + '">' + fmt(volTot, 4) + '</td>' +
      '<td><input class="cell-input num" type="number" min="0" step="any" data-field="cbm_original"' + opts + ' value="' + (row.cbm_original !== null && row.cbm_original !== undefined ? esc(round(row.cbm_original, 4)) : '') + '" placeholder="—"></td>' +
      '<td><div class="row-actions"><button class="btn btn-xs btn-outline" data-op="dup"' + opts + ' title="' + esc(t('duplicate')) + '">' + esc(t('duplicate')) + '</button>' +
      '<button class="btn btn-xs btn-outline" data-op="split"' + opts + ' title="' + esc(t('split_row')) + '">' + esc(t('split_row')) + '</button>' +
      '<button class="btn btn-xs btn-danger" data-op="del"' + opts + ' title="' + esc(t('delete')) + '">×</button></div></td>' +
      '</tr>';
  }
  function renderDataTable() {
    const wrap = $('#dataTableWrap');
    if (!wrap || !S.project) return;
    const rows = S.project.rows || [];
    if (!rows.length) {
      wrap.innerHTML = '<div class="empty-state" style="border:0;box-shadow:none"><div class="empty-ico">＋</div><h3>' + esc(t('no_rows_yet')) + '</h3><div>' + esc(t('no_rows_hint')) + '</div><div style="margin-top:12px"><button class="btn btn-primary" data-op="emptyAdd">' + esc(t('add_row')) + '</button></div></div>';
      return;
    }
    const dimU = dimUnit(), wtU = weightUnit(), du = unitLabel('dim'), wu = unitLabel('weight');
    const sets = rowStateSets();
    const cols = [t('col_sel'), t('col_color'), t('col_pkg'), t('col_po'), t('col_desc'), t('col_model'), t('col_qty'),
      t('col_len') + ' (' + du + ')', t('col_wid') + ' (' + du + ')', t('col_hei') + ' (' + du + ')',
      t('col_gross') + ' (' + wu + ')', t('col_net') + ' (' + wu + ')', t('col_vol_pc'), t('col_vol_total'), t('col_cbm_orig'), t('col_ops')];
    const allSel = rows.length > 0 && rows.every(r => S.selectedLineIds.has(r.id));
    wrap.innerHTML = '<table class="grid"><thead><tr>' + cols.map((h, i) =>
      '<th class="' + (i === 1 || i === 2 || i === 6 || i === 12 || i === 13 ? 'center' : '') + '">' +
      (i === 0 ? '<input type="checkbox" id="chkAllRows"' + (allSel ? ' checked' : '') + '>' : esc(h) + (i === 14 ? ' <span class="muted">m³</span>' : '')) + '</th>').join('') + '</tr></thead><tbody>' +
      rows.map((r, i) => rowHtml(r, i, dimU, wtU, sets)).join('') + '</tbody></table>';
  }
  function validationHtml() {
    const p = S.project;
    const val = S.dataValidation;
    const notes = parseNoteList();
    let h = '';
    if (notes.length) {
      h += '<div class="parse-notes"><span class="pn-title">' + esc(t('validation_parse_notes')) + esc(t('punct_colon')) + '</span><ul>' + notes.map(n => '<li>' + esc(n) + '</li>').join('') + '</ul></div>';
    }
    h += '<div class="card" style="margin-bottom:12px"><div class="card-title"><span class="bar"></span>' + esc(t('validation_title')) + '</div><div id="validationBody">';
    if (!val) { h += '<div class="muted small">' + esc(t('loading')) + '</div>'; }
    else {
      h += '<div class="v-summary">' + (val.errors ? '<span class="badge badge-red">' + esc(t('validation_errors', { n: val.errors })) + '</span>' : '') +
        (val.warnings ? '<span class="badge badge-amber">' + esc(t('validation_warnings', { n: val.warnings })) + '</span>' : '') +
        (!val.errors && !val.warnings ? '<span class="badge badge-green">' + esc(t('validation_ok')) + '</span>' : '') +
        '<span class="muted tiny">' + esc(t('table_scroll_hint')) + '</span></div>';
      if (val.issues && val.issues.length) {
        h += '<div class="validate-list">' + val.issues.map(iss => {
          const rowAttr = (iss.row !== undefined && iss.row !== null) ? ' data-row="' + iss.row + '"' : '';
          const rowTxt = (iss.row !== undefined && iss.row !== null) ? t('row_label', { n: iss.row + 1 }) : '';
          return '<div class="v-item ' + iss.severity + '"' + rowAttr + '><span class="v-dot"></span><span>' + esc(formatIssue(iss)) + '</span><span class="v-row">' + esc(rowTxt) + '</span></div>';
        }).join('') + '</div>';
      }
    }
    h += '</div></div>';
    return h;
  }
  function updateRowStateClasses() {
    const sets = rowStateSets();
    $$('#dataTableWrap tbody tr').forEach((tr, i) => {
      tr.classList.toggle('has-error', sets.err.has(i));
      tr.classList.toggle('has-warning', !sets.err.has(i) && sets.warn.has(i));
    });
  }
  function renderValidationSection() {
    const holder = $('#validationHolder');
    if (holder) { holder.innerHTML = validationHtml(); bindValidationClicks(); }
    updateRowStateClasses();
    updateBatchBar();
  }
  function bindValidationClicks() {
    const holder = $('#validationHolder');
    if (!holder) return;
    holder.querySelectorAll('.v-item[data-row]').forEach(el => {
      el.onclick = () => {
        const tr = $('#dataTableWrap tbody tr[data-row="' + el.dataset.row + '"]');
        if (tr) { tr.scrollIntoView({ block: 'center', behavior: 'smooth' }); tr.style.transition = 'background .3s'; tr.style.background = '#fff6d9'; setTimeout(() => tr.style.background = '', 1100); }
      };
    });
  }
  async function refreshValidation() {
    if (!S.project) return null;
    try {
      const res = await apiFetch('POST', '/api/projects/' + S.project.id + '/validate-items', { rows: S.project.rows, lang: S.lang });
      S.dataValidation = res.validation;
      renderValidationSection();
      return res.validation;
    } catch (e) { return S.dataValidation; }
  }
  let validateTimer = null;
  function validateDebounced() {
    if (validateTimer) clearTimeout(validateTimer);
    validateTimer = setTimeout(() => { validateTimer = null; refreshValidation(); }, 280);
  }
  function updateDataBanner() {
    const p = S.project;
    const b = $('#dataBanner');
    if (!b) return;
    if (p.data_confirmed) {
      b.innerHTML = '<div class="banner banner-green">✓ ' + esc(t('confirmed_badge')) + ' — ' + esc(t('confirm_data_ok')) + '</div>';
    } else {
      b.innerHTML = '<div class="banner banner-amber">! ' + esc(t('unconfirmed_badge')) + ' — ' + esc(t('edit_makes_unconfirmed')) + '</div>';
    }
    const btn = $('#btnNextData');
    if (btn) btn.textContent = (p.data_confirmed ? t('next') + ': ' + t('step2') : t('confirm_data')) + ' →';
  }
  function updateBatchBar() {
    const n = S.selectedLineIds.size;
    const lab = $('#batchLabel');
    if (lab) lab.textContent = n ? t('batch_selected', { n: n }) : '';
    ['#btnDupRows', '#btnDelRows', '#btnMergeRows', '#btnSplitRow', '#btnApplyPo'].forEach(sel => {
      const b = $(sel);
      if (!b) return;
      if (sel === '#btnSplitRow' || sel === '#btnMergeRows') b.disabled = (sel === '#btnSplitRow' ? n !== 1 : n < 2);
      else b.disabled = n === 0;
    });
  }
  function updateRowCalcDom(idx) {
    const row = S.project.rows[idx];
    if (!row) return;
    const v = rowVolume(row), tot = v * (Number(row.qty) || 0);
    const a = $('[data-calc="pc-' + idx + '"]'), b = $('[data-calc="tot-' + idx + '"]');
    if (a) a.textContent = fmt(v, 4);
    if (b) b.textContent = fmt(tot, 4);
  }
  function markRowsChanged() {
    const p = S.project;
    p.data_confirmed = false;
    p.plans = []; p.active_plan_id = null; p.auto_snapshot = null;
    updateDataBanner(); renderSidebar();
    queueSave({ rows: p.rows, data_confirmed: false });
    validateDebounced();
    updateDataKpis();
  }
  function renderDataPanel() {
    const p = S.project;
    const panel = $('#panel-data');
    const src = p.source_file || {};
    const meta = p.parse_meta || {};
    const tt = computeTotals(p.rows || []);
    const tol = (p.settings && p.settings.tolerance_pct) || 5;
    panel.innerHTML =
      '<div class="panel-head"><div><h2>' + esc(t('data_title')) + '</h2><p>' + esc(t('data_sub')) + '</p></div><div class="panel-head-actions"><button class="btn btn-outline" id="btnReupload">' + esc(t('reupload')) + '</button></div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('meta_project_info')) + '</div><div class="meta-grid">' +
      '<div class="form-row"><label>' + esc(t('meta_name')) + '</label><input class="input" data-meta="name" value="' + esc(p.name || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_customer')) + '</label><input class="input" data-meta="customer" value="' + esc(p.customer || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_po')) + '</label><input class="input" data-meta="po" value="' + esc(p.po || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_notes')) + '</label><input class="input" data-meta="notes" value="' + esc(p.notes || '') + '" /></div>' +
      '</div></div>' +
      '<div class="data-top"><div class="file-chip"><span class="fc-name">' + esc(src.name || '—') + '</span><span class="fc-type">' + esc((src.ext || '').replace('.', '') || meta.source_type || '') + '</span>' + (meta.ocr_used ? '<span class="badge badge-blue no-dot">' + esc(t('ocr_badge')) + '</span>' : '') + '</div>' +
      '<div class="row"><label class="small muted" for="tolInput">' + esc(t('tolerance_label')) + '</label><input id="tolInput" class="input input-sm" style="width:72px" type="number" min="0" max="50" step="0.5" value="' + esc(tol) + '" /></div>' +
      '<span class="spacer"></span><span class="muted small">' + esc(t('card_rows')) + ': ' + (p.rows || []).length + ' · ' + esc(t('card_packages')) + ': ' + fmtInt(tt.packages) + '</span></div>' +
      '<div class="kpi-row" id="dataKpis">' + kpiHtml(tt, (p.rows || []).length) + '</div>' +
      '<div id="dataBanner"></div>' +
      '<div class="card" style="padding:12px 14px"><div class="toolbar" style="margin-bottom:0">' +
      '<button class="btn btn-primary btn-sm" id="btnAddRow">' + esc(t('add_row')) + '</button>' +
      '<button class="btn btn-outline btn-sm" id="btnDupRows">' + esc(t('dup_rows')) + '</button>' +
      '<button class="btn btn-outline btn-sm" id="btnMergeRows">' + esc(t('merge_rows')) + '</button>' +
      '<button class="btn btn-outline btn-sm" id="btnSplitRow">' + esc(t('split_row')) + '</button>' +
      '<button class="btn btn-danger btn-sm" id="btnDelRows">' + esc(t('del_rows')) + '</button>' +
      '<span class="sep"></span>' +
      '<input class="input input-sm" id="batchPo" style="width:150px" placeholder="' + esc(t('batch_po_placeholder')) + '" />' +
      '<button class="btn btn-outline btn-sm" id="btnApplyPo">' + esc(t('batch_set_po')) + '</button>' +
      '<label class="small muted row" style="gap:5px">' + esc(t('batch_set_color')) + ' <input type="color" id="batchColor" class="color-dot-btn" value="#4CA8F2" /></label>' +
      '<span class="spacer"></span><span class="small muted" id="batchLabel"></span>' +
      '</div></div>' +
      '<div class="table-wrap" id="dataTableWrap"></div>' +
      '<div id="validationHolder" style="margin-top:12px"></div>' +
      '<div class="panel-foot"><span class="muted small">' + esc(t('table_scroll_hint')) + '</span><div class="row"><button class="btn btn-outline" id="btnSaveDraft">' + esc(t('save')) + '</button><button class="btn btn-primary" id="btnNextData">' + esc(t('confirm_data')) + ' →</button></div></div>';

    renderDataTable();
    renderValidationSection();
    updateDataBanner();
    updateBatchBar();

    // bind
    $('#btnReupload').onclick = () => openUploadModal('import');
    $('#btnSaveDraft').onclick = async () => { await flushSaveNow(); toast(t('draft_saved'), 'success'); };
    $('#btnNextData').onclick = () => confirmData();
    panel.querySelectorAll('[data-meta]').forEach(inp => {
      inp.onchange = () => {
        S.project[inp.dataset.meta] = inp.value.trim();
        queueSave({ [inp.dataset.meta]: inp.value.trim() });
        renderTopbar(); renderSidebar();
      };
    });
    $('#tolInput').onchange = (e) => {
      const v = Math.max(0, Math.min(50, numVal(e.target.value, 5)));
      S.project.settings = Object.assign({}, S.project.settings, { tolerance_pct: v });
      queueSave({ settings: { tolerance_pct: v } });
      validateDebounced();
    };
    $('#dataTableWrap').addEventListener('click', (e) => {
      const opBtn = e.target.closest('[data-op]');
      if (opBtn) {
        const op = opBtn.dataset.op;
        if (op === 'emptyAdd') { addNewRow(); return; }
        const idx = +opBtn.dataset.idx;
        if (op === 'dup') duplicateRows([idx]);
        else if (op === 'del') deleteRows([idx]);
        else if (op === 'split') openSplitModal(idx);
      }
    });
    $('#dataTableWrap').addEventListener('change', (e) => {
      const el = e.target;
      if (el.classList.contains('row-chk')) {
        const row = S.project.rows[+el.dataset.idx];
        if (!row) return;
        if (el.checked) S.selectedLineIds.add(row.id); else S.selectedLineIds.delete(row.id);
        const tr = el.closest('tr'); if (tr) tr.classList.toggle('sel', el.checked);
        updateBatchBar();
        return;
      }
      if (el.id === 'chkAllRows') {
        if (el.checked) S.project.rows.forEach(r => S.selectedLineIds.add(r.id)); else S.selectedLineIds.clear();
        renderDataTable(); updateBatchBar();
        return;
      }
      if (el.classList.contains('row-color')) {
        const row = S.project.rows[+el.dataset.idx]; if (!row) return;
        row.color = el.value.toUpperCase();
        markRowsChanged();
        return;
      }
      if (el.dataset.field !== undefined && el.dataset.idx !== undefined) {
        updateRowField(+el.dataset.idx, el.dataset.field, el.value);
      }
    });
    $('#dataTableWrap').addEventListener('input', (e) => {
      if (e.target.classList.contains('row-color')) {
        const row = S.project.rows[+e.target.dataset.idx]; if (row) row.color = e.target.value.toUpperCase();
      }
    });
    $('#btnAddRow').onclick = () => addNewRow();
    $('#btnDupRows').onclick = () => { if (S.selectedLineIds.size) duplicateRows(selectedRowIndexes()); };
    $('#btnDelRows').onclick = () => { if (S.selectedLineIds.size) deleteRows(selectedRowIndexes()); };
    $('#btnMergeRows').onclick = () => mergeSelectedRows();
    $('#btnSplitRow').onclick = () => { const idxs = selectedRowIndexes(); if (idxs.length === 1) openSplitModal(idxs[0]); };
    $('#btnApplyPo').onclick = () => {
      const v = $('#batchPo').value.trim();
      const idxs = selectedRowIndexes();
      if (!v || !idxs.length) return;
      idxs.forEach(i => { S.project.rows[i].po = v; });
      markRowsChanged(); renderDataPanel(); toast(t('batch_po_applied'), 'success');
    };
    $('#batchColor').onchange = (e) => {
      const idxs = selectedRowIndexes();
      if (!idxs.length) return;
      idxs.forEach(i => { S.project.rows[i].color = e.target.value.toUpperCase(); });
      markRowsChanged(); renderDataPanel(); toast(t('batch_color_applied'), 'success');
    };
    bindValidationClicks();
    refreshValidation();
  }
  function selectedRowIndexes() {
    const out = [];
    (S.project.rows || []).forEach((r, i) => { if (S.selectedLineIds.has(r.id)) out.push(i); });
    return out;
  }
  function updateRowField(idx, field, value) {
    const row = S.project.rows[idx];
    if (!row) return;
    if (field === 'pkg_no') row.pkg_no = String(value).trim();
    else if (field === 'po') row.po = String(value).trim();
    else if (field === 'description') row.description = String(value).trim();
    else if (field === 'model') row.model = String(value).trim();
    else if (field === 'qty') row.qty = Math.max(0, Math.round(numVal(value, 0)));
    else if (field === 'length' || field === 'width' || field === 'height') row[field] = round(Math.max(0, numVal(value, 0)) * DIM_FACTOR[dimUnit()], 2);
    else if (field === 'gross_per' || field === 'net_per') row[field] = round(Math.max(0, numVal(value, 0)) * WEIGHT_FACTOR[weightUnit()], 3);
    else if (field === 'cbm_original') { const s = String(value).trim(); row.cbm_original = s === '' ? null : Math.max(0, numVal(s, 0)); }
    updateRowCalcDom(idx);
    markRowsChanged();
  }
  function uniquePkg(base, rows, suffix) {
    const set = new Set(rows.map(r => r.pkg_no));
    let cand = base + (suffix || '-B');
    let n = 2;
    while (set.has(cand)) { cand = base + (suffix || '-B') + n; n++; }
    return cand;
  }
  function addNewRow() {
    const rows = S.project.rows = S.project.rows || [];
    const last = rows[rows.length - 1];
    const color = PALETTE[rows.length % PALETTE.length];
    const newRow = {
      id: randId('line'), pkg_no: uniquePkg('PKG', rows, '-N'), po: last ? (last.po || '') : (S.project.po || ''), description: '', model: '',
      qty: 1, length: last ? last.length : 0, width: last ? last.width : 0, height: last ? last.height : 0,
      gross_per: 0, net_per: 0, cbm_original: null, color: color, attrs: defaultAttrs(), note: ''
    };
    rows.push(newRow);
    markRowsChanged();
    renderDataPanel();
    const tr = $('#dataTableWrap tbody tr:last-child');
    if (tr) { tr.scrollIntoView({ block: 'center' }); const inp = tr.querySelector('[data-field="description"]'); if (inp) inp.focus(); }
  }
  function duplicateRows(indexes) {
    const rows = S.project.rows;
    const clones = [];
    indexes.slice().sort((a, b) => a - b).forEach(i => {
      const r = rows[i]; if (!r) return;
      const c = deepCopy(r);
      c.id = randId('line');
      c.pkg_no = uniquePkg(r.pkg_no || 'PKG', rows.concat(clones), '-C');
      c.attrs = normalizeAttrs(c.attrs);
      clones.push(c);
    });
    clones.forEach(c => rows.push(c));
    S.selectedLineIds.clear();
    markRowsChanged(); renderDataPanel(); toast(t('rows_duplicated'), 'success');
  }
  async function deleteRows(indexes) {
    if (!indexes.length) return;
    const ok = await confirmModal(t('delete') + ' ' + t('row_label', { n: indexes.length }), t('confirm_delete_rows', { n: indexes.length }), { danger: true });
    if (!ok) return;
    const ids = new Set(indexes.map(i => S.project.rows[i] && S.project.rows[i].id));
    S.project.rows = S.project.rows.filter((r, i) => !indexes.includes(i));
    ids.forEach(id => S.selectedLineIds.delete(id));
    markRowsChanged(); renderDataPanel(); toast(t('rows_deleted'), 'success');
  }
  function openSplitModal(idx) {
    const row = S.project.rows[idx]; if (!row) return;
    const qty = Math.round(Number(row.qty) || 0);
    if (qty < 2) { toast(t('split_error', { max: Math.max(0, qty - 1) }), 'warning'); return; }
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.innerHTML = '<div class="modal modal-sm"><div class="modal-head"><h3>' + esc(t('split_modal_title')) + '</h3><p>' + esc(t('split_modal_desc', { pkg: row.pkg_no, qty: qty })) + '</p></div>' +
      '<div class="modal-body"><input class="input" id="splitQty" type="number" min="1" max="' + (qty - 1) + '" step="1" value="1" style="width:120px" /><div class="err-text hidden" id="splitErr" style="margin-top:6px">' + esc(t('split_error', { max: qty - 1 })) + '</div></div>' +
      '<div class="modal-foot"><button class="btn btn-outline" data-act="cancel">' + esc(t('cancel')) + '</button><button class="btn btn-primary" data-act="ok">' + esc(t('confirm')) + '</button></div></div>';
    $('#modalRoot').appendChild(wrap);
    wrap.querySelector('[data-act="cancel"]').onclick = () => wrap.remove();
    wrap.querySelector('[data-act="ok"]').onclick = () => {
      const n = Math.round(numVal($('#splitQty', wrap).value, 0));
      if (!(n >= 1 && n <= qty - 1)) { $('#splitErr', wrap).classList.remove('hidden'); return; }
      const rows = S.project.rows;
      row.qty = qty - n;
      const c = deepCopy(row);
      c.id = randId('line'); c.qty = n; c.pkg_no = uniquePkg(row.pkg_no || 'PKG', rows, '-B'); c.attrs = normalizeAttrs(c.attrs);
      rows.splice(idx + 1, 0, c);
      wrap.remove();
      S.selectedLineIds.clear();
      markRowsChanged(); renderDataPanel(); toast(t('split_ok'), 'success');
    };
  }
  function mergeSelectedRows() {
    const idxs = selectedRowIndexes();
    if (idxs.length < 2) return;
    const rows = S.project.rows;
    const first = rows[idxs[0]];
    for (let k = 1; k < idxs.length; k++) {
      const r = rows[idxs[k]];
      if (!r) continue;
      if (Math.abs(r.length - first.length) > 0.01 || Math.abs(r.width - first.width) > 0.01 || Math.abs(r.height - first.height) > 0.01 || Math.abs(r.gross_per - first.gross_per) > 0.001) {
        toast(t('merge_error_diff'), 'error'); return;
      }
    }
    let totalQty = 0, totalNet = 0;
    idxs.forEach(i => { totalQty += Math.round(Number(rows[i].qty) || 0); totalNet += (Number(rows[i].net_per) || 0) * (Number(rows[i].qty) || 0); });
    first.qty = totalQty;
    first.net_per = totalQty > 0 ? round(totalNet / totalQty, 3) : first.net_per;
    const remove = new Set(idxs.slice(1));
    S.project.rows = rows.filter((r, i) => !remove.has(i));
    S.selectedLineIds.clear();
    markRowsChanged(); renderDataPanel(); toast(t('merge_ok'), 'success');
  }
  async function confirmData() {
    const p = S.project;
    if (!(p.rows || []).length) { toast(t('no_rows_error'), 'warning'); return; }
    let val = S.dataValidation;
    val = await refreshValidation();
    if (!val) return;
    if (val.errors > 0) { toast(t('validation_errors', { n: val.errors }), 'error'); return; }
    const doConfirm = async () => {
      loading(true, t('save_saving'));
      try {
        await flushSaveNow();
        await apiFetch('PUT', '/api/projects/' + p.id, { data_confirmed: true });
        p.data_confirmed = true;
        loading(false);
        toast(t('confirm_data_ok'), 'success');
        renderSidebar(); updateDataBanner();
        setStep(2);
      } catch (e) { loading(false); reportError(e); }
    };
    if (val.warnings > 0) {
      const ok = await confirmModal(t('confirm_with_warnings_title'), t('confirm_with_warnings_msg', { n: val.warnings }), { confirmText: t('confirm_anyway') });
      if (ok) doConfirm();
    } else doConfirm();
  }

  // ================================================================== STEP 2: ATTRIBUTES
  function targetRows() {
    const rows = (S.project && S.project.rows) || [];
    if (S.selectedLineIds.size > 1) return rows.filter(r => S.selectedLineIds.has(r.id));
    if (S.selectedLineIds.size === 1) {
      const r = rows.find(x => S.selectedLineIds.has(x.id));
      if (r) return [r];
    }
    const cur = rows.find(r => r.id === S.currentLineId) || rows[0];
    return cur ? [cur] : [];
  }
  function lineSummaryText(row) {
    const a = normalizeAttrs(row.attrs);
    const pad = Math.max(Number(a.gap) || 0, a.allow_contact ? 0 : 10);
    const parts = [];
    parts.push(a.up_face === 'top' ? t('face_top') : t('face_' + a.up_face));
    if (a.allow_rot && a.rot_angles.length) parts.push('↻' + a.rot_angles.join('/') + '°'); else parts.push(t('legend_no_rot').split('（')[0]);
    if (a.allow_flip) parts.push('⇅'); else parts.push('⊘⇅');
    if (a.allow_on_top) parts.push('⇧' + a.max_layers + (a.max_top_load > 0 ? '·' + Math.round(a.max_top_load) + 'kg' : '·?')); else parts.push(t('legend_nostack').split('（')[0]);
    if (a.same_type_only) parts.push(t('stack_same_type_short'));
    if (pad > 0) parts.push('↔' + Math.round(pad) + 'mm');
    if (a.must_floor) parts.push('⌊0⌋');
    if (a.fragile) parts.push('⚠');
    return parts.join(' · ');
  }
  function cubeSvg(a) {
    const up = a.up_face;
    const any = up === 'any';
    const top = (up === 'top') ? 'active' : (any ? 'active' : '');
    const front = (up === 'front') ? 'active' : (any ? 'active' : '');
    const right = (up === 'right') ? 'active' : (any ? 'active' : '');
    const dash = (up === 'bottom' || up === 'back' || up === 'left') ? ' style="fill:#1f6feb;opacity:.9"' : '';
    const fillDefault = '#c9d6e5';
    return '<svg class="cube-diagram" viewBox="0 0 92 88">' +
      '<polygon class="cube-face ' + top + '" points="46,7 84,25 46,43 8,25" fill="' + (top === 'active' ? '#1f6feb' : fillDefault) + '"/>' +
      '<polygon class="cube-face ' + front + '" points="8,25 46,43 46,82 8,64" fill="' + (front === 'active' ? '#1f6feb' : '#aebfd3') + '"/>' +
      '<polygon class="cube-face ' + right + '" points="46,43 84,25 84,64 46,82" fill="' + (right === 'active' ? '#1f6feb' : '#8fa4bd') + '"/>' +
      '<polygon points="46,43 84,25 84,64 46,82" fill="none" stroke="#ffffff" stroke-width="0.8" opacity=".55"/>' +
      '<polygon points="8,25 46,43 46,82 8,64" fill="none" stroke="#ffffff" stroke-width="0.8" opacity=".45"/>' +
      '<polygon points="46,7 84,25 46,43 8,25" fill="none" stroke="#ffffff" stroke-width="0.8" opacity=".6"/>' +
      '<text x="46" y="28">' + esc(t('face_top').slice(0, 4)) + '</text>' +
      '<text x="25" y="62">' + esc(t('face_front').slice(0, 4)) + '</text>' +
      '<text x="67" y="62">' + esc(t('face_right').slice(0, 4)) + '</text>' +
      (dash ? '<polygon points="46,43 84,25 84,64 46,82" fill="none" stroke="#1f6feb" stroke-width="1.6" stroke-dasharray="3 2"/>' : '') +
      '</svg>';
  }
  function renderLineList() {
    const holder = $('#lineListBody');
    if (!holder) return;
    const prevScroll = holder.scrollTop;
    const rows = S.project.rows || [];
    holder.innerHTML = rows.map(r => {
      const a = normalizeAttrs(r.attrs);
      const isSel = S.selectedLineIds.has(r.id);
      const cur = r.id === S.currentLineId;
      const dims = dimDisp(r.length) + '×' + dimDisp(r.width) + '×' + dimDisp(r.height) + ' ' + unitLabel('dim');
      const wt = fmt(weightDisp(r.gross_per), 2) + ' ' + unitLabel('weight');
      return '<div class="line-item' + (cur ? ' current' : '') + '" data-cur="' + esc(r.id) + '">' +
        '<input type="checkbox" data-sel="' + esc(r.id) + '"' + (isSel ? ' checked' : '') + ' />' +
        '<span class="li-swatch" style="background:' + esc(r.color || '#4CA8F2') + '"></span>' +
        '<div class="li-main"><div class="li-name">' + esc((r.description || '—') + (r.model ? ' · ' + r.model : '')) + '</div>' +
        '<div class="li-meta">' + esc(r.pkg_no || '') + ' ×' + (r.qty || 0) + ' · ' + esc(dims) + ' · ' + esc(wt) + '<br>' + esc(lineSummaryText(r)) + '</div></div></div>';
    }).join('');
    holder.scrollTop = prevScroll;
  }
  function renderAttrEditor() {
    const holder = $('#attrRight');
    if (!holder) return;
    const targets = targetRows();
    if (!targets.length) { holder.innerHTML = '<div class="card muted">' + esc(t('no_rows_error')) + '</div>'; return; }
    const batch = S.selectedLineIds.size > 1;
    const row = targets[0];
    const a = normalizeAttrs(row.attrs);
    const conflict = attrsConflict(a);
    const rotAllowed = a.allow_rot;
    const gapMode = !a.allow_contact || Number(a.gap) > 0;
    const gapVal = Math.max(10, Number(a.gap) || 10);
    const faceBtn = (f) => '<button type="button" class="face-btn' + (a.up_face === f ? ' active' : '') + '" data-face="' + f + '">' + esc(t('face_' + f)) + '</button>';
    const lineLabel = (batch ? t('batch_mode_n', { n: targets.length }) : t('single_mode', { name: (row.description || row.pkg_no || '') + (row.model ? ' · ' + row.model : '') }));
    holder.innerHTML =
      '<div class="card" style="padding:10px 14px;margin-bottom:12px"><div class="row" style="justify-content:space-between;flex-wrap:wrap"><div class="bold" style="color:var(--navy)">' + esc(lineLabel) + '</div>' +
      '<div class="row"><button class="btn btn-outline btn-sm" id="btnApplyDefault">' + esc(t('apply_default_template')) + '</button><button class="btn btn-outline btn-sm" id="btnSetDefault">' + esc(t('set_default_attrs')) + '</button></div></div></div>' +
      (conflict ? '<div class="banner banner-red">! ' + esc(t('face_conflict')) + '</div>' : '') +
      '<div class="attr-card"><h4>' + esc(t('attr_basic')) + '</h4>' +
      '<div class="attr-section-info">' +
      '<div>' + esc(t('attr_desc')) + ': <b>' + esc((row.description || '—') + (row.model ? ' / ' + row.model : '')) + '</b></div>' +
      '<div>' + esc(t('attr_po')) + ': <b>' + esc(row.po || '—') + '</b></div>' +
      '<div>' + esc(t('attr_dims')) + ': <b>' + fmt(dimDisp(row.length), 1) + ' × ' + fmt(dimDisp(row.width), 1) + ' × ' + fmt(dimDisp(row.height), 1) + ' ' + esc(unitLabel('dim')) + '</b></div>' +
      '<div>' + esc(t('attr_weight')) + ': <b>' + fmt(weightDisp(row.gross_per), 2) + ' / ' + fmt(weightDisp(row.net_per), 2) + ' ' + esc(unitLabel('weight')) + '</b></div>' +
      '<div>' + esc(t('attr_qty')) + ': <b>' + (row.qty || 0) + ' ' + esc(t('pcs')) + '</b></div>' +
      '<div class="row">' + esc(t('attr_color')) + ': <input type="color" data-attr-color="1" class="color-dot-btn" value="' + esc(row.color || '#4CA8F2') + '" /> <span class="muted tiny">' + esc(t('face_legend')) + '</span></div>' +
      '</div></div>' +

      '<div class="attr-card"><h4>' + esc(t('attr_rotation')) + '</h4>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="allow_rot"' + (a.allow_rot ? ' checked' : '') + '><b>' + esc(t('allow_rot')) + '</b></label><div class="help">' + esc(t('allow_rot_help')) + '</div></div>' +
      '<div class="ar-ctrl">' + [90, 180, 270].map(deg => '<label class="chk" style="' + (rotAllowed ? '' : 'opacity:.45') + '"><input type="checkbox" data-attr-rot="' + deg + '"' + (rotAllowed && a.rot_angles.includes(deg) ? ' checked' : '') + (rotAllowed ? '' : ' disabled') + '> ' + esc(t('rot_' + deg)) + '</label>').join('') + '</div></div>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="allow_flip"' + (a.allow_flip ? ' checked' : '') + '><b>' + esc(t('allow_flip')) + '</b></label><div class="help">' + esc(t('allow_flip_help')) + '</div></div><div class="ar-ctrl"><span class="badge no-dot ' + (a.allow_flip ? 'badge-teal' : 'badge-gray') + '">' + esc(a.allow_flip ? t('legend_flip_allowed') : t('legend_no_flip')) + '</span></div></div>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="allow_tilt"' + (a.allow_tilt ? ' checked' : '') + '><b>' + esc(t('allow_tilt')) + '</b></label><div class="help">' + esc(t('allow_tilt_help')) + '</div></div><div class="ar-ctrl"><span class="badge no-dot ' + (a.allow_tilt ? 'badge-amber' : 'badge-gray') + '">' + esc(a.allow_tilt ? t('legend_tilt_allowed') : t('legend_no_tilt')) + '</span></div></div>' +
      '</div>' +

      '<div class="attr-card"><h4>' + esc(t('attr_face')) + '</h4>' +
      '<div class="help" style="margin-bottom:8px">' + esc(t('face_select_help')) + '</div>' +
      '<div class="face-selector">' + cubeSvg(a) + '<div><div class="face-buttons">' + ['top', 'bottom', 'front', 'back', 'left', 'right', 'any'].map(faceBtn).join('') + '</div>' +
      '<div class="cube-caption">' + esc(t('face_selected_up')) + esc(t('punct_colon')) + '<b>' + esc(t('face_' + a.up_face)) + '</b></div>' +
      '<label class="chk" style="margin-top:8px"><input type="checkbox" data-attr-toggle="bottom_down"' + (a.bottom_down ? ' checked' : '') + '><span>' + esc(t('bottom_down')) + '</span></label>' +
      '<div class="help" style="max-width:400px">' + esc(t('bottom_down_help')) + '</div></div></div></div>' +

      '<div class="attr-card"><h4>' + esc(t('attr_contact')) + '</h4>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="must_floor"' + (a.must_floor ? ' checked' : '') + '><b>' + esc(t('must_floor')) + '</b></label><div class="help">' + esc(t('must_floor_help')) + '</div></div><div class="ar-ctrl"></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('contact_policy')) + '</b><div class="help">' + esc(t('contact_policy_help')) + '</div></div><div class="ar-ctrl"><div class="contact-mode-wrap">' +
      '<label class="chk"><input type="radio" name="contactPolicy" data-contact-mode="tight"' + (!gapMode ? ' checked' : '') + '><span>' + esc(t('contact_mode_tight')) + '</span></label>' +
      '<label class="chk"><input type="radio" name="contactPolicy" data-contact-mode="gap"' + (gapMode ? ' checked' : '') + '><span>' + esc(t('contact_mode_gap')) + '</span></label>' +
      '</div></div></div>' +
      (gapMode ? '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('contact_gap_mm')) + '</b><div class="help">' + esc(t('contact_gap_help')) + '</div></div><div class="ar-ctrl"><input class="input input-sm" style="width:110px;text-align:right" type="number" min="10" max="2000" step="1" data-contact-gap value="' + esc(gapVal) + '" /> mm</div></div>' : '') +
      '</div>' +

      '<div class="attr-card"><h4>' + esc(t('attr_stack')) + '</h4>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="allow_on_top"' + (a.allow_on_top ? ' checked' : '') + '><b>' + esc(t('allow_on_top')) + '</b></label><div class="help">' + esc(t('allow_on_top_help')) + '</div></div><div class="ar-ctrl"></div></div>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="same_type_only"' + (a.same_type_only ? ' checked' : '') + '><b>' + esc(t('same_type_only')) + '</b></label><div class="help">' + esc(t('same_type_only_help')) + '</div></div><div class="ar-ctrl"></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('max_layers')) + '</b><div class="help">' + esc(t('max_layers_help')) + '</div></div><div class="ar-ctrl"><input class="input input-sm" style="width:84px;text-align:right" type="number" min="1" max="99" step="1" data-attr-num="max_layers" value="' + esc(a.max_layers) + '" /></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('max_top_load')) + '</b><div class="help">' + esc(t('max_top_load_help')) + '</div></div><div class="ar-ctrl"><input class="input input-sm" style="width:110px;text-align:right" type="number" min="0" step="1" data-attr-num="max_top_load" value="' + esc(a.max_top_load) + '" /> kg</div></div>' +
      (a.allow_on_top && !(a.max_top_load > 0) ? '<div class="warn-text" style="padding:2px 0 4px">! ' + esc(t('top_load_unknown_hint')) + '</div>' : '') +
      '</div>' +

      '<div class="attr-card"><h4>' + esc(t('attr_special')) + '</h4>' +
      '<div class="attr-row"><div class="ar-label"><label class="chk"><input type="checkbox" data-attr-toggle="fragile"' + (a.fragile ? ' checked' : '') + '><b>' + esc(t('fragile')) + '</b></label><div class="help">' + esc(t('fragile_help')) + '</div></div><div class="ar-ctrl"></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('cg_note')) + '</b></div><div class="ar-ctrl"><input class="input input-sm" style="width:280px" type="text" data-attr-text="cg_note" value="' + esc(a.cg_note || '') + '" /></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('forklift_dir')) + '</b></div><div class="ar-ctrl"><input class="input input-sm" style="width:280px" type="text" data-attr-text="forklift_dir" value="' + esc(a.forklift_dir || '') + '" /></div></div>' +
      '<div class="attr-row"><div class="ar-label"><b class="small">' + esc(t('fixing')) + '</b></div><div class="ar-ctrl"><input class="input input-sm" style="width:280px" type="text" data-attr-text="fixing" value="' + esc(a.fixing || '') + '" /></div></div>' +
      '</div>' +
      '<div class="panel-foot next-step-foot" style="margin-top:6px"><button class="btn btn-primary next-step-btn" id="btnNextAttrs"><span>' + esc(t('enter_step3_btn')) + '</span><span class="ns-arrow">→</span></button></div>';

    // bind editor events
    holder.querySelectorAll('[data-attr-toggle]').forEach(el => {
      el.onchange = () => {
        const key = el.dataset.attrToggle;
        applyAttrMutation((a2) => {
          a2[key] = el.checked;
          if (key === 'allow_rot' && el.checked && (!a2.rot_angles || !a2.rot_angles.length)) a2.rot_angles = [90, 180, 270];
          if (key === 'allow_on_top' && el.checked && (Number(a2.max_layers) || 1) < 2) a2.max_layers = 2;
          if (key === 'bottom_down' && el.checked) a2.up_face = 'top';
        });
      };
    });
    holder.querySelectorAll('[data-attr-rot]').forEach(el => {
      el.onchange = () => {
        const deg = Number(el.dataset.attrRot);
        applyAttrMutation((a2) => {
          const set = new Set((a2.rot_angles || []).map(Number));
          if (el.checked) set.add(deg); else set.delete(deg);
          a2.rot_angles = Array.from(set).sort((x, y) => x - y);
          if (a2.rot_angles.length) a2.allow_rot = true;
        });
      };
    });
    holder.querySelectorAll('[data-attr-num]').forEach(el => {
      el.onchange = () => {
        const key = el.dataset.attrNum;
        const v = numVal(el.value, 0);
        applyAttrMutation((a2) => {
          if (key === 'gap') a2.gap = Math.max(0, Math.min(2000, v));
          else if (key === 'max_layers') a2.max_layers = Math.max(1, Math.min(99, Math.round(v)));
          else if (key === 'max_top_load') a2.max_top_load = Math.max(0, v);
        });
      };
    });
    holder.querySelectorAll('[data-attr-text]').forEach(el => {
      el.onchange = () => { const key = el.dataset.attrText; const val = el.value.trim(); applyAttrMutation((a2) => { a2[key] = val; }); };
    });
    holder.querySelectorAll('[data-contact-mode]').forEach(el => {
      el.onchange = () => {
        const mode = el.dataset.contactMode;
        applyAttrMutation((a2) => {
          if (mode === 'tight') { a2.allow_contact = true; a2.gap = 0; }
          else { a2.allow_contact = false; a2.gap = Math.max(10, Number(a2.gap) || 10); }
        });
      };
    });
    const contactGapEl = holder.querySelector('[data-contact-gap]');
    if (contactGapEl) contactGapEl.onchange = () => {
      const v = Math.max(10, Math.min(2000, numVal(contactGapEl.value, 10)));
      applyAttrMutation((a2) => { a2.allow_contact = false; a2.gap = v; });
    };
    const colorEl = holder.querySelector('[data-attr-color]');
    if (colorEl) {
      colorEl.oninput = () => {
        targetRows().forEach(r => { r.color = colorEl.value.toUpperCase(); });
        const sw = $('#lineListBody .line-item[data-cur="' + row.id + '"] .li-swatch'); if (sw) sw.style.background = colorEl.value;
      };
      colorEl.onchange = () => { targetRows().forEach(r => { r.color = colorEl.value.toUpperCase(); }); markAttrRowsChanged(); renderLineList(); };
    }
    holder.querySelectorAll('.face-btn').forEach(btn => {
      btn.onclick = () => {
        const f = btn.dataset.face;
        applyAttrMutation((a2) => {
          a2.up_face = f;
          if (f === 'top') a2.bottom_down = true; else a2.bottom_down = false;
        });
      };
    });
    const bSet = $('#btnSetDefault'), bApply = $('#btnApplyDefault');
    if (bSet) bSet.onclick = () => {
      const def = normalizeAttrs(row.attrs);
      S.project.settings = S.project.settings || {};
      S.project.settings.default_attrs = def;
      queueSave({ settings: { default_attrs: def } });
      toast(t('template_saved'), 'success');
    };
    if (bApply) bApply.onclick = () => {
      const tg = targetRows();
      const def = defaultAttrs();
      tg.forEach(r => { r.attrs = normalizeAttrs(def); });
      markAttrRowsChanged();
      renderLineList(); renderAttrEditor();
      toast(t('template_applied', { n: tg.length }), 'success');
    };
    const bn = $('#btnNextAttrs');
    if (bn) bn.onclick = () => setStep(3);
  }
  function markAttrRowsChanged() {
    // attribute edits keep data validation valid, but any existing loading plan becomes stale
    const p = S.project;
    const conf = !!p.data_confirmed;
    p.plans = []; p.active_plan_id = null; p.auto_snapshot = null;
    queueSave({ rows: p.rows, data_confirmed: conf });
    renderSidebar();
  }
  function applyAttrMutation(mutator) {
    const targets = targetRows();
    if (!targets.length) return;
    targets.forEach(r => {
      const a = normalizeAttrs(r.attrs || {});
      mutator(a);
      r.attrs = normalizeAttrs(a);
    });
    markAttrRowsChanged();
    renderLineList();
    renderAttrEditor();
  }
  function renderAttrsPanel() {
    const p = S.project;
    const rows = p.rows || [];
    const panel = $('#panel-attrs');
    if (!rows.length) { panel.innerHTML = '<div class="empty-state"><h3>' + esc(t('no_rows_error')) + '</h3></div>'; return; }
    if (!S.currentLineId || !rows.find(r => r.id === S.currentLineId)) S.currentLineId = rows[0].id;
    const validIds = new Set(rows.map(r => r.id));
    Array.from(S.selectedLineIds).forEach(id => { if (!validIds.has(id)) S.selectedLineIds.delete(id); });
    panel.innerHTML =
      '<div class="panel-head"><div><h2>' + esc(t('attrs_title')) + '</h2><p>' + esc(t('attrs_sub')) + '</p></div></div>' +
      '<div class="attrs-layout"><div class="line-list"><div class="line-list-head"><b>' + esc(t('lines_list')) + ' (' + rows.length + ')</b><div class="row"><button class="btn btn-xs btn-outline" id="btnSelAllLines">' + esc(t('select_all')) + '</button><button class="btn btn-xs btn-outline" id="btnClearLines">' + esc(t('clear_selection')) + '</button></div></div><div class="line-list-body" id="lineListBody"></div></div>' +
      '<div id="attrRight"></div></div>';
    renderLineList();
    renderAttrEditor();
    $('#btnSelAllLines').onclick = () => { rows.forEach(r => S.selectedLineIds.add(r.id)); renderLineList(); renderAttrEditor(); };
    $('#btnClearLines').onclick = () => { S.selectedLineIds.clear(); renderLineList(); renderAttrEditor(); };
    $('#lineListBody').addEventListener('change', (e) => {
      const cb = e.target.closest('[data-sel]');
      if (!cb) return;
      const id = cb.dataset.sel;
      if (cb.checked) S.selectedLineIds.add(id); else S.selectedLineIds.delete(id);
      renderLineList(); renderAttrEditor();
    });
    $('#lineListBody').addEventListener('click', (e) => {
      if (e.target.closest('input[type=checkbox]')) return;
      const item = e.target.closest('[data-cur]');
      if (!item) return;
      S.currentLineId = item.dataset.cur;
      renderLineList(); renderAttrEditor();
    });
  }

  // ================================================================== STEP 3: OPTIMISE
  function getSpec(cid) {
    const cs = (S.project && S.project.container_specs) || (S.boot && S.boot.containers) || [];
    return cs.find(c => c.id === cid) || {};
  }
  function containerI18nKey(field, id) { return 'container_' + field + '_' + String(id || '').replace(/[^A-Za-z0-9]/g, '_'); }
  function containerBaseDefaultText(spec, field) {
    if (!spec) return '';
    const k = containerI18nKey(field, spec.id);
    const tr = t(k);
    if (tr !== k) return tr;
    return String(spec[field] !== undefined && spec[field] !== null ? spec[field] : '');
  }
  function containerFieldText(spec, field) {
    if (!spec) return '';
    const ov = ((S.project && S.project.container_overrides) || {})[spec.id] || {};
    if (ov[field] !== undefined && ov[field] !== null && ov[field] !== '') return String(ov[field]);
    return containerBaseDefaultText(spec, field);
  }
  function specVolume(spec) { return (Number(spec.length) || 0) * (Number(spec.width) || 0) * (Number(spec.height) || 0) / 1e9; }
  function effPayload(spec) {
    const p = Number(spec.payload) || 0, mg = Number(spec.max_gross) || 0, tare = Number(spec.tare) || 0;
    const lims = [];
    if (p > 0) lims.push(p);
    if (mg > 0 && tare > 0) lims.push(mg - tare);
    return lims.length ? Math.max(0, Math.min.apply(null, lims)) : null;
  }
  function compositionText(plan) {
    const counts = {};
    (plan.containers || []).forEach(c => { counts[c.container_type] = (counts[c.container_type] || 0) + 1; });
    return Object.keys(counts).map(k => k + ' ×' + counts[k]).join(' + ');
  }
  function containerCardHtml(spec) {
    const p = S.project;
    const selected = (p.selected_containers || []).includes(spec.id);
    const cat = spec.category || 'closed';
    const freight = (p.freight_costs || {})[spec.id];
    const hasOverride = !!(p.container_overrides || {})[spec.id];
    return '<div class="cont-card' + (selected ? ' selected' : '') + '" data-cid="' + esc(spec.id) + '">' +
      '<div class="cc-head"><span class="cc-check">' + (selected ? '✓' : '') + '</span><span class="cc-name">' + esc(containerFieldText(spec, 'name') || spec.id) + '</span>' +
      '<span class="badge no-dot ' + (cat === 'closed' ? 'badge-blue' : (cat === 'open_top' ? 'badge-amber' : 'badge-teal')) + '">' + esc(t('cat_' + cat)) + '</span>' +
      (spec.custom ? '<span class="badge no-dot badge-gray">' + esc(t('custom_badge')) + '</span>' : '') +
      (hasOverride ? '<span class="cc-used">' + esc(t('edit')) + ' *</span>' : '') + '</div>' +
      '<div class="cc-specs"><div>' + esc(t('spec_l')) + '(mm): <b>' + Math.round(spec.length) + '</b></div><div>' + esc(t('spec_w')) + '(mm): <b>' + Math.round(spec.width) + '</b></div>' +
      '<div>' + esc(t('spec_h')) + '(mm): <b>' + Math.round(spec.height) + '</b></div><div>' + esc(t('spec_payload')) + ': <b>' + fmtInt(effPayload(spec)) + ' kg</b></div>' +
      '<div>' + esc(t('spec_volume')) + ': <b>' + fmt(spec.volume_ref, 1) + ' m³</b></div><div>' + esc(t('spec_door')) + ': <b>' + (cat === 'closed' ? Math.round(spec.door_w) + '×' + Math.round(spec.door_h) : '—') + '</b></div></div>' +
      '<div class="cc-note">' + esc(containerFieldText(spec, 'structure_note') || '') + '</div>' +
      '<div class="cc-foot"><span class="freight">' + esc(t('freight_label')) + ' <input type="number" min="0" step="1" data-freight="' + esc(spec.id) + '" value="' + (freight ? esc(freight) : '') + '" placeholder="—" /></span>' +
      '<span class="spacer"></span><button class="btn btn-xs btn-outline" data-edit-cont="' + esc(spec.id) + '">' + esc(t('edit_params')) + '</button>' +
      (hasOverride ? '<button class="btn btn-xs btn-outline" data-reset-cont="' + esc(spec.id) + '">' + esc(t('reset_params')) + '</button>' : '') +
      '</div></div>';
  }
  function objectiveCardHtml(key) {
    const active = (S.project.objective || 'min_containers') === key;
    return '<div class="obj-card' + (active ? ' active' : '') + '" data-obj="' + key + '"><b>' + esc(t('obj_' + key)) + '</b><small>' + esc(t('obj_desc_' + key)) + '</small></div>';
  }
  function planSizeMixText(pl) {
    const sm = pl && pl.size_mix;
    if (!sm) return '';
    const parts = [];
    [['big', 'plan_size_big'], ['medium', 'plan_size_medium'], ['small', 'plan_size_small']].forEach(pair => {
      const n = Number(sm[pair[0]] || 0);
      if (n > 0) parts.push((n > 1 ? n + '×' : '') + t(pair[1]));
    });
    return parts.join(' + ');
  }
  function planFeasible(pl) {
    const s = (pl && pl.summary) || {};
    return (s.unloaded_count || 0) === 0 && (pl.status || s.status) !== 'infeasible' && !((s.errors || 0) > 0);
  }
  function planTagsHtml(pl) {
    const chips = [];
    const mix = planSizeMixText(pl);
    if (mix) chips.push('<span class="plan-tag tag-size">' + esc(mix) + '</span>');
    (pl.tags || []).forEach(tg => {
      const code = typeof tg === 'string' ? tg : ((tg && tg.code) || '');
      if (!code) return;
      const params = (tg && tg.params) || {};
      let txt = t('plan_tag_' + code, params);
      if (txt === 'plan_tag_' + code) txt = code;
      let cls = '';
      if (code === 'best_util') cls = ' tag-best';
      else if (code === 'lowest_cost') cls = ' tag-cost';
      else if (code.indexOf('opt_') === 0 || code === 'low_util_box') cls = ' tag-warn';
      chips.push('<span class="plan-tag' + cls + '">' + esc(txt) + '</span>');
    });
    return chips.length ? '<span class="plan-tags">' + chips.join('') + '</span>' : '';
  }
  function plansHtml() {
    const allPlans = S.project.plans || [];
    const plans = allPlans.filter(planFeasible);
    if (!allPlans.length) {
      if (S.noFeasible) return '<div class="card"><div class="empty-state" style="border:0;box-shadow:none;padding:26px"><div class="empty-ico">▤</div><h3>' + esc(t('no_feasible_plans')) + '</h3></div></div>';
      return '<div class="card"><div class="empty-state" style="border:0;box-shadow:none;padding:26px"><div class="empty-ico">▤</div><h3>' + esc(t('no_plans_yet')) + '</h3><div>' + esc(t('no_plans_hint')) + '</div></div></div>';
    }
    if (!plans.length) return '<div class="card"><div class="empty-state" style="border:0;box-shadow:none;padding:26px"><div class="empty-ico">▤</div><h3>' + esc(t('no_feasible_plans')) + '</h3></div></div>';
    const activeId = S.project.active_plan_id;
    return '<div class="plans-grid">' + plans.map(pl => {
      const s = pl.summary || {};
      const isActive = pl.id === activeId;
      const comp = compositionText(pl);
      const typeChips = comp.split(' + ').filter(Boolean).map(x => '<span class="chip">' + esc(x) + '</span>').join('');
      const costTxt = (s.total_cost !== null && s.total_cost !== undefined) ? fmt(s.total_cost, 2) : t('not_available');
      return '<div class="plan-card' + (pl.recommended ? ' recommended' : '') + (isActive ? ' active' : '') + '" data-plan="' + esc(pl.id) + '">' +
        '<div class="plan-head"><span class="plan-name">' + esc(pl.name || '') + '</span>' + planTagsHtml(pl) + (pl.recommended ? '<span class="badge badge-teal">' + esc(t('recommended')) + '</span>' : '') + (isActive ? '<span class="badge badge-blue">' + esc(t('selected_plan')) + '</span>' : '') + statusBadge(pl.status || s.status) + '</div>' +
        '<div class="plan-compo">' + typeChips + '</div>' +
        '<div class="plan-metrics">' +
        '<div class="plan-metric"><div class="pm-label">' + esc(t('plan_cost')) + '</div><div class="pm-val">' + esc(costTxt) + '</div></div>' +
        '<div class="plan-metric"><div class="pm-label">' + esc(t('plan_util')) + '</div><div class="pm-val" style="color:#0c8c79">' + fmt(s.avg_utilization_pct, 1) + '%</div></div>' +
        '<div class="plan-metric"><div class="pm-label">' + esc(t('plan_loaded')) + '</div><div class="pm-val">' + (s.loaded_packages || 0) + ' / ' + (s.total_packages || 0) + '</div></div>' +
        '</div>' +
        '<div class="plan-containers">' + (pl.containers || []).map((c, ci) => {
          const cm = c.metrics || {};
          const cu = (pl.container_utilizations || [])[ci];
          return '<div class="plan-cont-row"><span class="pc-id">' + esc(c.id) + '</span><span>' + esc(c.container_type) + '</span>' + statusBadge(c.status) + '<span class="pc-util">' + fmt(cu !== undefined ? cu : cm.volume_utilization_pct, 1) + '%</span></div>';
        }).join('') + '</div>' +
        ((pl.issues || []).length ? '<div class="plan-issues">' + pl.issues.map(i => '• ' + esc(formatIssue(i))).join('<br>') + '</div>' : '') +
        '<div style="margin-top:auto;padding-top:4px"><button class="btn ' + (isActive ? 'btn-outline' : (pl.recommended ? 'btn-primary' : 'btn-outline')) + ' btn-block" data-adopt="' + esc(pl.id) + '"' + (isActive ? ' disabled' : '') + '>' + esc(isActive ? t('selected_plan') : t('select_plan_btn')) + '</button></div>' +
        '</div>';
    }).join('') + '</div>';
  }
  function unusableTypesHtml(p) {
    const list = (p && p.unusable_types) || [];
    if (!list.length) return '';
    const reasonText = (code) => {
      const k = 'diag_' + String(code || '').replace(/^unloaded_/, '');
      let s = t(k);
      if (s === k) s = formatIssue({ code: code });
      return s;
    };
    const rows = list.map(x => {
      const spec = getSpec(x.id) || {};
      const name = containerFieldText(spec, 'name') || x.id;
      const reasons = (x.reasons || []).map(r => {
        const pkgs = r.packages || [];
        const shown = pkgs.slice(0, 8).join(', ');
        const more = pkgs.length > 8 ? ' ' + t('diag_more_packages', { n: pkgs.length }) : '';
        return '<div class="unusable-reason">• ' + esc(reasonText(r.code)) +
          (pkgs.length ? '<span class="muted"> · ' + esc(t('diag_involved_packages', { pkgs: shown + more })) + '</span>' : '') + '</div>';
      }).join('');
      return '<div class="unusable-item"><div class="ui-name"><b>' + esc(name) + '</b><span class="muted tiny">' + esc(x.id) + '</span></div>' + reasons + '</div>';
    }).join('');
    return '<div class="unusable-box"><div class="unusable-title"><span class="bar"></span>' + esc(t('diag_title')) + '</div><div class="unusable-list">' + rows + '</div></div>';
  }
  function insightsHtml() {
    const ins = S.insights;
    if (!ins) return '<div class="muted small">' + esc(t('loading')) + '</div>';
    if (!ins.length) return '<div class="muted small">' + esc(t('no_insights')) + '</div>';
    return '<div class="insights-list">' + ins.map(x => '<div class="insight ' + esc(x.type || 'info') + '"><span class="ins-dot"></span><span>' + esc(x.text) + '</span></div>').join('') + '</div>';
  }
  async function fetchInsights() {
    if (!S.project) return;
    try {
      const res = await apiFetch('GET', '/api/projects/' + S.project.id + '/insights?lang=' + S.lang);
      S.insights = res.insights || [];
      const holder = $('#insightsBox');
      if (holder) holder.innerHTML = insightsHtml();
    } catch (e) { S.insights = []; }
  }
  function renderOptimizePanel() {
    const p = S.project;
    const panel = $('#panel-optimize');
    const specs = p.container_specs || (S.boot && S.boot.containers) || [];
    const selected = p.selected_containers || [];
    const objective = p.objective || 'min_containers';
    const missingFreight = objective === 'min_cost' && !selected.every(id => (p.freight_costs || {})[id] > 0);
    let html = '<div class="panel-head"><div><h2>' + esc(t('optimize_title')) + '</h2><p>' + esc(t('optimize_sub')) + '</p></div></div>';
    if (!p.data_confirmed) html += '<div class="banner banner-amber">! ' + esc(t('edit_makes_unconfirmed')) + ' <button class="btn btn-xs btn-outline" id="btnGoData" style="margin-left:8px">' + esc(t('step1')) + '</button></div>';
    const seaSpecs = specs.filter(s => (s.category || 'closed') !== 'road_flatbed');
    const roadSpecs = specs.filter(s => s.category === 'road_flatbed');
    const groupHtml = (key, titleKey, btnKey, groupSpecs) => {
      if (!groupSpecs.length) return '';
      const selN = groupSpecs.filter(s => selected.includes(s.id)).length;
      return '<div class="cont-group" data-group="' + key + '">' +
        '<div class="cont-group-head"><span class="cgh-title">' + esc(t(titleKey)) + '</span>' +
        '<span class="cgh-count">' + esc(t('cont_group_selected', { n: selN, total: groupSpecs.length })) + '</span>' +
        '<span class="spacer"></span>' +
        '<button class="btn btn-xs btn-soft" data-add-custom="' + key + '">' + esc(t(key === 'road' ? 'cont_add_custom_road' : 'cont_add_custom_sea')) + '</button>' +
        '<button class="btn btn-xs btn-outline" data-select-group="' + key + '">' + esc(t(btnKey)) + '</button></div>' +
        '<div class="containers-grid">' + groupSpecs.map(containerCardHtml).join('') + '</div></div>';
    };
    html += '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('containers_sec')) + '</div>' +
      groupHtml('sea', 'cont_group_sea', 'cont_group_sea_btn', seaSpecs) +
      groupHtml('road', 'cont_group_road', 'cont_group_road_btn', roadSpecs) + '</div>';
    html += '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('objective_sec')) + '</div><div class="obj-grid" id="objGrid">' + ['min_containers', 'min_cost', 'max_util', 'balanced', 'easy'].map(objectiveCardHtml).join('') + '</div>' +
      (missingFreight ? '<div class="warn-text" style="margin-top:8px">! ' + esc(t('freight_missing_warn')) + '</div>' : '') + '</div>';
    html += '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('insights_title')) + ' <small>' + esc(t('insights_sub')) + '</small><span class="spacer"></span><button class="btn btn-xs btn-outline" id="btnRefreshInsights">' + esc(t('refresh_insights')) + '</button></div><div id="insightsBox">' + insightsHtml() + '</div></div>';
    html += '<div class="optimize-cta"><div class="oc-text">' + esc(t('optimizing_hint')) + '</div><button class="btn btn-primary" id="btnOptimize" style="padding:10px 22px;font-size:14px">▶ ' + esc(t('start_optimize')) + '</button></div>';
    html += '<div class="card" style="background:transparent;border:0;box-shadow:none;padding:0"><div class="card-title" style="margin-bottom:8px"><span class="bar"></span>' + esc(t('results_title')) + '<small>' + esc(t('results_sub')) + '</small></div><div id="plansHolder">' + plansHtml() + unusableTypesHtml(p) + '</div></div>';
    html += '<div class="panel-foot next-step-foot"><button class="btn btn-primary next-step-btn" id="btnGoAdjust" ' + (activePlan() ? '' : 'disabled') + '>' + ICON_3D + '<span>' + esc(t('enter_3d_btn')) + '</span><span class="ns-arrow">→</span></button></div>';
    panel.innerHTML = html;
    // bind
    const gd = $('#btnGoData'); if (gd) gd.onclick = () => setStep(1);
    $('#btnGoAdjust').onclick = () => setStep(4);
    $('#btnRefreshInsights').onclick = () => { S.insights = null; $('#insightsBox').innerHTML = '<div class="muted small">' + esc(t('loading')) + '</div>'; fetchInsights(); };
    $$('[data-add-custom]', panel).forEach(btn => {
      btn.onclick = (e) => { e.stopPropagation(); openCustomContainerModal(btn.dataset.addCustom); };
    });
    $$('[data-select-group]', panel).forEach(btn => {
      btn.onclick = (e) => {
        e.stopPropagation();
        const g = btn.dataset.selectGroup;
        const groupSpecs = g === 'road' ? roadSpecs : seaSpecs;
        const ids = groupSpecs.map(s => s.id);
        if (!ids.length) return;
        const order = p.container_ids || S.boot.container_ids || [];
        // Select-all is a mode strategy: it replaces the selection with all units of that transport group.
        p.selected_containers = ids.slice().sort((a, b) => order.indexOf(a) - order.indexOf(b));
        queueSave({ selected_containers: p.selected_containers });
        renderOptimizePanel();
      };
    });
    $$('.containers-grid', panel).forEach(grid => {
      grid.onclick = (e) => {
        const editBtn = e.target.closest('[data-edit-cont]');
        if (editBtn) { e.stopPropagation(); openContainerModal(editBtn.dataset.editCont); return; }
        const resetBtn = e.target.closest('[data-reset-cont]');
        if (resetBtn) { e.stopPropagation(); resetContainerParams(resetBtn.dataset.resetCont); return; }
        if (e.target.closest('input,select,button,label')) return;
        const card = e.target.closest('.cont-card');
        if (!card) return;
        const cid = card.dataset.cid;
        const set = new Set(p.selected_containers || []);
        if (set.has(cid)) { if (set.size === 1) { toast(t('issue_no_equipment'), 'warning'); return; } set.delete(cid); } else set.add(cid);
        const order = p.container_ids || S.boot.container_ids || [];
        p.selected_containers = Array.from(set).sort((a, b) => order.indexOf(a) - order.indexOf(b));
        queueSave({ selected_containers: p.selected_containers });
        renderOptimizePanel();
      };
      grid.addEventListener('change', (e) => {
        const f = e.target.closest('[data-freight]');
        if (!f) return;
        const cid = f.dataset.freight;
        const v = numVal(f.value, 0);
        const fc = Object.assign({}, p.freight_costs || {});
        if (v > 0) fc[cid] = v; else delete fc[cid];
        p.freight_costs = fc;
        queueSave({ freight_costs: fc });
        if (p.objective === 'min_cost') renderOptimizePanel();
      });
      grid.addEventListener('click', (e) => { if (e.target.closest('[data-freight]')) e.stopPropagation(); }, true);
    });
    $('#objGrid').onclick = (e) => {
      const card = e.target.closest('[data-obj]');
      if (!card) return;
      p.objective = card.dataset.obj;
      queueSave({ objective: p.objective });
      renderOptimizePanel();
    };
    $('#plansHolder').onclick = (e) => {
      const btn = e.target.closest('[data-adopt]');
      if (btn) { if (!btn.disabled) adoptPlan(btn.dataset.adopt); return; }
      if (e.target.closest('button, a, input, select, label')) return;
      const card = e.target.closest('.plan-card');
      if (card) adoptPlan(card.dataset.plan);
    };
    $('#btnOptimize').onclick = startOptimize;
    fetchInsights();
  }
  async function startOptimize() {
    const p = S.project;
    if (!p.data_confirmed) { toast(t('step_locked_confirm'), 'warning'); setStep(1); return; }
    const types = p.selected_containers || [];
    if (!types.length) { toast(t('issue_no_equipment'), 'warning'); return; }
    loading(true, t('optimizing'), t('optimizing_hint'));
    try {
      await flushSaveNow();
      const res = await apiFetch('POST', '/api/projects/' + p.id + '/optimize', {
        container_types: types, objective: p.objective || 'min_containers', freight_costs: p.freight_costs || {}, lang: S.lang
      });
      S.project = res.project;
      S.insights = null;
      S.noFeasible = false;
      loading(false);
      if (window.Adjust && window.Adjust.reset) window.Adjust.reset();
      S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
      renderOptimizePanel();
      const panels = $('#panel-optimize .plans-grid'); if (panels) panels.scrollIntoView({ behavior: 'smooth', block: 'start' });
      toast(t('elapsed_time', { s: res.elapsed_s }), 'success');
    } catch (e) {
      loading(false);
      reportError(e);
      if (e && e.message === 'no_plan') {
        S.noFeasible = true;
        try {
          const pr = await apiFetch('GET', '/api/projects/' + p.id);
          S.project = pr.project;
          S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
          renderOptimizePanel();
        } catch (e2) { /* ignore refresh failure */ }
      }
    }
  }
  async function adoptPlan(planId) {
    const p = S.project;
    if (!planId || p.active_plan_id === planId) return;
    try {
      const res = await apiFetch('POST', '/api/projects/' + p.id + '/select-plan', { plan_id: planId });
      S.project = res.project;
      S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
      if (window.Adjust && window.Adjust.reset) window.Adjust.reset();
      const panel = document.getElementById('panel-optimize');
      const st = panel ? panel.scrollTop : 0;
      renderOptimizePanel();
      if (panel) panel.scrollTop = st;
      toast(t('plan_selected_toast'), 'success');
    } catch (e) { reportError(e); }
  }
  function openContainerModal(cid) {
    const spec = getSpec(cid);
    const baseSpec = ((S.boot && S.boot.containers) || []).find(c => c.id === cid) ||
      ((S.project && S.project.custom_containers) || []).find(c => c.id === cid) || spec;
    const textFields = { name: 1, source: 1, updated: 1 };
    const fields = [
      ['name', 'field_name', 'text'], ['category', 'field_category', 'select'], ['length', 'field_length', 'number'], ['width', 'field_width', 'number'],
      ['height', 'field_height', 'number'], ['door_w', 'field_door_w', 'number'], ['door_h', 'field_door_h', 'number'],
      ['roof_length', 'field_roof_length', 'number'], ['roof_width', 'field_roof_width', 'number'], ['payload', 'field_payload', 'number'],
      ['tare', 'field_tare', 'number'], ['max_gross', 'field_max_gross', 'number'], ['volume_ref', 'field_volume_ref', 'number'],
      ['source', 'field_source', 'text'], ['updated', 'field_updated', 'text']
    ];
    const inputHtml = fields.map(([k, lab, type]) => {
      if (type === 'select') {
        return '<div class="form-row"><label>' + esc(t(lab)) + '</label><select class="input" data-cfield="category">' +
          ['closed', 'open_top', 'flat_rack', 'road_flatbed'].map(c => '<option value="' + c + '"' + ((spec.category || 'closed') === c ? ' selected' : '') + '>' + esc(t('cat_' + c)) + '</option>').join('') + '</select></div>';
      }
      const val = textFields[k] ? containerFieldText(spec, k) : (spec[k] !== undefined && spec[k] !== null ? spec[k] : '');
      return '<div class="form-row"><label>' + esc(t(lab)) + '</label><input class="input" data-cfield="' + k + '" type="' + type + '"' + (type === 'number' ? ' step="any" min="0"' : '') + ' value="' + esc(val) + '" /></div>';
    }).join('');
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.innerHTML = '<div class="modal modal-lg"><div class="modal-head"><h3>' + esc(t('modal_edit_container', { name: containerFieldText(spec, 'name') || cid })) + '</h3><p>' + esc(t('modal_param_warn')) + '</p></div>' +
      '<div class="modal-body"><div class="banner banner-amber">! ' + esc(t('ref_values_note')) + '</div><div class="form-grid-3">' + inputHtml + '</div>' +
      '<div class="form-row" style="margin-top:10px"><label>' + esc(t('field_structure_note')) + '</label><textarea class="input" data-cfield="structure_note">' + esc(containerFieldText(spec, 'structure_note')) + '</textarea></div>' +
      '<div class="help" style="margin-top:8px">' + esc(t('modal_param_warn')) + '</div></div>' +
      '<div class="modal-foot">' + (spec.custom ? '<button class="btn btn-danger" data-act="delete-custom" style="margin-right:auto">' + esc(t('delete')) + '</button>' : '') +
      '<button class="btn btn-outline" data-act="cancel">' + esc(t('cancel')) + '</button><button class="btn btn-primary" data-act="save">' + esc(t('save')) + '</button></div></div>';
    $('#modalRoot').appendChild(wrap);
    wrap.querySelector('[data-act="cancel"]').onclick = () => wrap.remove();
    wrap.addEventListener('click', e => { if (e.target === wrap) wrap.remove(); });
    const delBtn = wrap.querySelector('[data-act="delete-custom"]');
    if (delBtn) delBtn.onclick = async () => {
      const ok = await confirmModal(t('delete'), t('confirm_delete_custom_container', { name: containerFieldText(spec, 'name') || cid }), { danger: true, confirmText: t('delete') });
      if (!ok) return;
      try {
        await flushSaveNow();
        const res = await apiFetch('DELETE', '/api/projects/' + S.project.id + '/custom-containers/' + encodeURIComponent(cid));
        S.project = res.project;
        S.adj.loadedKey = null;
        wrap.remove();
        toast(t('custom_deleted'), 'success');
        renderSidebar(); renderOptimizePanel();
      } catch (e) { reportError(e); }
    };
    wrap.querySelector('[data-act="save"]').onclick = async () => {
      const ov = deepCopy(S.project.container_overrides || {});
      const item = {};
      let changed = false;
      $$('[data-cfield]', wrap).forEach(el => {
        const k = el.dataset.cfield;
        if (el.type === 'number') {
          const val = Math.max(0, numVal(el.value, 0));
          const def = Number(baseSpec[k] || 0);
          if (Math.abs(val - def) > 1e-9) { item[k] = val; changed = true; }
        } else if (k === 'category') {
          const val = el.value.trim();
          const def = String(baseSpec.category || 'closed');
          if (val !== def) { item[k] = val; changed = true; }
        } else {
          const val = el.value.trim();
          const def = containerBaseDefaultText(baseSpec, k);
          if (val !== def) { item[k] = val; changed = true; }
        }
      });
      if (changed) { item.id = cid; ov[cid] = item; } else { delete ov[cid]; }
      try {
        await flushSaveNow();
        const res = await apiFetch('PUT', '/api/projects/' + S.project.id, { container_overrides: ov });
        S.project = res.project;
        S.adj.loadedKey = null;
        wrap.remove();
        toast(t('params_saved'), 'success');
        renderSidebar(); renderOptimizePanel();
      } catch (e) { reportError(e); }
    };
  }
  function openCustomContainerModal(group) {
    const isRoad = group === 'road';
    const defCategory = isRoad ? 'road_flatbed' : 'closed';
    const fields = [
      ['name', 'field_name', 'text'], ['category', 'field_category', 'select'],
      ['length', 'field_length', 'number'], ['width', 'field_width', 'number'], ['height', 'field_height', 'number'],
      ['door_w', 'field_door_w', 'number'], ['door_h', 'field_door_h', 'number'],
      ['payload', 'field_payload', 'number'], ['tare', 'field_tare', 'number'], ['max_gross', 'field_max_gross', 'number'],
      ['volume_ref', 'field_volume_ref', 'number'], ['source', 'field_source', 'text']
    ];
    const inputHtml = fields.map(([k, lab, type]) => {
      if (type === 'select') {
        return '<div class="form-row"><label>' + esc(t(lab)) + '</label><select class="input" data-cfield="category">' +
          ['closed', 'open_top', 'flat_rack', 'road_flatbed'].map(c => '<option value="' + c + '"' + (defCategory === c ? ' selected' : '') + '>' + esc(t('cat_' + c)) + '</option>').join('') + '</select></div>';
      }
      const ph = k === 'name' ? ' placeholder="' + esc(t('custom_name_ph')) + '"' : '';
      return '<div class="form-row"><label>' + esc(t(lab)) + '</label><input class="input" data-cfield="' + k + '" type="' + type + '"' + (type === 'number' ? ' step="any" min="0"' : '') + ph + ' value="" /></div>';
    }).join('');
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.innerHTML = '<div class="modal modal-lg"><div class="modal-head"><h3>' + esc(t('custom_container_title')) + '</h3><p>' + esc(t('modal_param_warn')) + '</p></div>' +
      '<div class="modal-body"><div class="banner banner-amber">! ' + esc(t('ref_values_note')) + '</div><div class="form-grid-3">' + inputHtml + '</div>' +
      '<div class="form-row" style="margin-top:10px"><label>' + esc(t('field_structure_note')) + '</label><textarea class="input" data-cfield="structure_note"></textarea></div>' +
      '<div class="help" style="margin-top:8px">' + esc(t('modal_param_warn')) + '</div></div>' +
      '<div class="modal-foot"><button class="btn btn-outline" data-act="cancel">' + esc(t('cancel')) + '</button><button class="btn btn-primary" data-act="save">' + esc(t('save')) + '</button></div></div>';
    $('#modalRoot').appendChild(wrap);
    wrap.querySelector('[data-act="cancel"]').onclick = () => wrap.remove();
    wrap.addEventListener('click', e => { if (e.target === wrap) wrap.remove(); });
    wrap.querySelector('[data-act="save"]').onclick = async () => {
      const data = {};
      $$('[data-cfield]', wrap).forEach(el => {
        const k = el.dataset.cfield;
        if (k === 'category') data[k] = el.value;
        else if (el.type === 'number') data[k] = el.value === '' ? '' : Math.max(0, numVal(el.value, 0));
        else data[k] = el.value.trim();
      });
      if (!data.name || !(Number(data.length) > 0) || !(Number(data.width) > 0) || !(Number(data.height) > 0)) {
        toast(t('err_invalid_container'), 'warning');
        return;
      }
      try {
        await flushSaveNow();
        const res = await apiFetch('POST', '/api/projects/' + S.project.id + '/custom-containers', data);
        S.project = res.project;
        S.adj.loadedKey = null;
        wrap.remove();
        toast(t('params_saved'), 'success');
        renderSidebar(); renderOptimizePanel();
      } catch (e) { reportError(e); }
    };
  }
  async function resetContainerParams(cid) {
    const spec = getSpec(cid);
    const ok = await confirmModal(t('reset_params'), t('reset_params_confirm', { name: containerFieldText(spec, 'name') || cid }));
    if (!ok) return;
    const ov = deepCopy(S.project.container_overrides || {});
    delete ov[cid];
    try {
      await flushSaveNow();
      const res = await apiFetch('PUT', '/api/projects/' + S.project.id, { container_overrides: ov });
      S.project = res.project;
      toast(t('params_reset_ok'), 'success');
      renderOptimizePanel();
    } catch (e) { reportError(e); }
  }

  // ================================================================== STEP 5: REPORT
  function versionComp(v) { return compositionText(v.plan || {}) || '—'; }
  function compareTableHtml(a, b) {
    const rows = [
      [t('compare_container'), a.summary.container_count, b.summary.container_count],
      [t('compare_types'), versionComp(a), versionComp(b)],
      [t('compare_util'), fmt(a.summary.avg_utilization_pct, 1) + '%', fmt(b.summary.avg_utilization_pct, 1) + '%'],
      [t('compare_weight'), fmt1(a.summary.total_weight_kg) + ' kg', fmt1(b.summary.total_weight_kg) + ' kg'],
      [t('compare_cost'), (a.summary.total_cost !== null && a.summary.total_cost !== undefined) ? fmt(a.summary.total_cost, 2) : t('not_available'), (b.summary.total_cost !== null && b.summary.total_cost !== undefined) ? fmt(b.summary.total_cost, 2) : t('not_available')],
      [t('compare_status'), t('status_' + a.summary.status), t('status_' + b.summary.status)],
      [t('compare_unloaded'), a.summary.unloaded_count, b.summary.unloaded_count]
    ];
    return '<div class="compare-box" id="compareBox"><div class="row" style="justify-content:space-between;margin-bottom:6px"><b>' + esc(t('compare_title')) + '</b><button class="btn btn-xs btn-outline" id="btnClearCompare">' + esc(t('compare_clear')) + '</button></div>' +
      '<table><thead><tr><th>' + esc(t('compare_metric')) + '</th><th>' + esc(t('compare_version_a')) + ': ' + esc(fmtDateTime(a.ts)) + '</th><th>' + esc(t('compare_version_b')) + ': ' + esc(fmtDateTime(b.ts)) + '</th></tr></thead><tbody>' +
      rows.map(r => '<tr><td class="muted">' + esc(r[0]) + '</td><td>' + esc(r[1]) + '</td><td>' + esc(r[2]) + '</td></tr>').join('') + '</tbody></table></div>';
  }
  function versionsHtml() {
    const p = S.project;
    const versions = p.versions || [];
    let html = '';
    const cmp = versions.filter(v => S.report.compare.has(v.id));
    if (cmp.length === 2) html += compareTableHtml(cmp[0], cmp[1]);
    else if (versions.length >= 2) html += '<div class="help" style="margin-bottom:6px">' + esc(t('compare_hint')) + '</div>';
    if (!versions.length) return html + '<div class="muted small">' + esc(t('versions_empty')) + '</div>';
    html += '<div class="ver-list">' + versions.map(v => {
      const s = v.summary || {};
      const vtype = v.type === 'auto' ? t('version_auto') : (v.label === 'reset' ? t('version_reset') : t('version_manual'));
      const checked = S.report.compare.has(v.id);
      return '<div class="ver-item" data-ver="' + esc(v.id) + '"><div class="vi-main"><div class="vi-title"><span class="badge no-dot ' + (v.type === 'auto' ? 'badge-blue' : 'badge-gray') + '">' + esc(vtype) + '</span><span>' + esc(fmtDateTimeFull(v.ts)) + '</span>' +
        (v.label && v.label !== 'reset' ? '<span class="muted tiny">' + esc(v.label) + '</span>' : '') + '</div>' +
        '<div class="vi-meta">' + esc(versionComp(v)) + ' · ' + fmt(s.avg_utilization_pct, 1) + '% · ' + esc(t('status_' + (s.status || 'confirm'))) + ' · ' + fmt1(s.total_weight_kg) + ' kg</div></div>' +
        '<div class="vi-actions"><label class="chk small"><input type="checkbox" data-cmp="' + esc(v.id) + '"' + (checked ? ' checked' : '') + '>' + esc(t('version_compare')) + '</label>' +
        '<button class="btn btn-xs btn-outline" data-restore="' + esc(v.id) + '">' + esc(t('restore')) + '</button></div></div>';
    }).join('') + '</div>';
    return html;
  }
  function reportSummaryStrip() {
    const pl = activePlan();
    if (!pl) return '';
    const s = pl.summary || {};
    let issues = (pl.issues || []).length;
    (pl.containers || []).forEach(c => { issues += (c.issues || []).length; });
    return statusBadge(pl.status) + '<span class="vchip">' + esc(compositionText(pl)) + '</span>' +
      '<span class="vchip">' + esc(t('plan_util')) + ': <b>' + fmt(s.avg_utilization_pct, 1) + '%</b></span>' +
      '<span class="vchip">' + (issues ? esc(t('report_warnings_n', { n: issues })) : esc(t('report_no_warnings'))) + '</span>' +
      ((pl.unloaded || []).length ? '<span class="badge badge-red">' + esc(t('report_unloaded_n', { n: pl.unloaded.length })) + '</span>' : '');
  }
  function logosHtml() {
    const p = S.project;
    const rs = p.report_settings || {};
    const logos = S.report.logos || [];
    if (!logos.length) return '<div class="muted small">' + esc(t('logo_none')) + '</div>';
    return '<div class="logo-list">' + logos.map(lg =>
      '<div class="logo-item' + (rs.logo_id === lg.id ? ' active' : '') + '" data-logo="' + esc(lg.id) + '" title="' + esc(lg.name) + '">' +
      '<img src="' + esc(lg.url) + '?t=' + (lg.created_at || '') + '" alt="" />' +
      '<div class="li-name">' + esc(lg.name) + '</div>' + (rs.logo_id === lg.id ? '<div class="li-cur">' + esc(t('logo_current')) + '</div>' : '') +
      '<button class="li-del" data-logo-del="' + esc(lg.id) + '" title="' + esc(t('delete')) + '">×</button></div>').join('') + '</div>';
  }
  function updateReportLogoBox() {
    const box = $('#reportLogoBox');
    if (box) box.innerHTML = logosHtml();
    const cur = $('#reportLogoBox');
    if (cur) bindLogoBox();
  }
  function bindLogoBox() {
    const box = $('#reportLogoBox');
    if (!box) return;
    box.querySelectorAll('[data-logo-del]').forEach(btn => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const id = btn.dataset.logoDel;
        try {
          await apiFetch('DELETE', '/api/logos/' + id);
          const rs = S.project.report_settings;
          if (rs.logo_id === id) { rs.logo_id = null; queueSave({ report_settings: { logo_id: null } }); }
          await refreshLogos();
          updateReportLogoBox();
          schedulePreview();
          toast(t('logo_deleted'), 'success');
        } catch (err) { reportError(err); }
      };
    });
    box.querySelectorAll('[data-logo]').forEach(item => {
      item.onclick = () => {
        const id = item.dataset.logo;
        const rs = S.project.report_settings;
        rs.logo_id = id; rs.show_logo = true;
        const cb = $('#rsShowLogo'); if (cb) cb.checked = true;
        queueSave({ report_settings: { logo_id: id, show_logo: true } });
        updateReportLogoBox();
        schedulePreview();
        toast(t('logo_selected'), 'success');
      };
    });
  }
  async function refreshLogos() {
    try { const res = await apiFetch('GET', '/api/logos'); S.report.logos = res.logos || []; } catch (e) { S.report.logos = S.report.logos || []; }
  }
  async function uploadLogoFile(file) {
    if (!file) return;
    const fd = new FormData(); fd.append('file', file, file.name);
    try {
      const res = await apiFetch('POST', '/api/logos', fd);
      await refreshLogos();
      const rs = S.project.report_settings;
      rs.logo_id = res.logo.id; rs.show_logo = true;
      const cb = $('#rsShowLogo'); if (cb) cb.checked = true;
      queueSave({ report_settings: { logo_id: res.logo.id, show_logo: true } });
      updateReportLogoBox();
      schedulePreview();
      toast(t('logo_uploaded'), 'success');
    } catch (e) { reportError(e); }
  }
  function schedulePreview() {
    if (S.step !== 5) return;
    if (S.report.previewTimer) clearTimeout(S.report.previewTimer);
    S.report.previewTimer = setTimeout(() => { S.report.previewTimer = null; refreshPreview(); }, 450);
  }
  async function refreshPreview() {
    if (S.step !== 5 || !activePlan()) return;
    if (S.report.previewLoading) return;
    S.report.previewLoading = true;
    const rs = S.project.report_settings || {};
    const lang = rs.language || 'zh';
    const empty = $('#previewEmpty');
    const openBtn = $('#btnOpenPreview');
    S.report.previewHttpUrl = null;
    if (openBtn) { openBtn.removeAttribute('href'); openBtn.classList.add('disabled'); openBtn.setAttribute('aria-disabled', 'true'); }
    if (empty) { empty.classList.remove('hidden'); empty.innerHTML = '<div class="spinner" style="width:22px;height:22px;border-width:2px"></div><div>' + esc(t('preview_loading')) + '</div>'; }
    try {
      await flushSaveNow();
      const httpUrl = '/api/projects/' + S.project.id + '/pdf?lang=' + encodeURIComponent(lang) + '&_=' + Date.now();
      const resp = await fetch(httpUrl);
      if (!resp.ok) {
        let msg = 'HTTP ' + resp.status;
        try { const j = await resp.json(); msg = j.error || msg; } catch (e) {}
        throw new Error(msg);
      }
      const blob = await resp.blob();
      if (S.report.previewUrl) { try { URL.revokeObjectURL(S.report.previewUrl); } catch (e) {} }
      S.report.previewUrl = URL.createObjectURL(blob);
      S.report.previewHttpUrl = httpUrl;
      const frame = $('#previewFrame');
      if (frame) { frame.src = S.report.previewUrl; frame.classList.remove('hidden'); }
      if (empty) empty.classList.add('hidden');
      if (openBtn) { openBtn.href = httpUrl; openBtn.classList.remove('disabled'); openBtn.removeAttribute('aria-disabled'); }
      const strip = $('#reportSummaryStrip'); if (strip) strip.innerHTML = reportSummaryStrip();
    } catch (e) {
      if (empty) { empty.classList.remove('hidden'); empty.innerHTML = '<div style="color:#b42318">' + esc(t('preview_failed', { error: (e && e.message) || e })) + '</div>'; }
    } finally { S.report.previewLoading = false; }
  }
  function renderReportPanel() {
    const p = S.project;
    const panel = $('#panel-report');
    const rs = p.report_settings || {};
    const lang = rs.language || 'zh';
    panel.innerHTML =
      '<div class="panel-head"><div><h2>' + esc(t('report_title')) + '</h2><p>' + esc(t('report_sub')) + '</p></div></div>' +
      '<div class="report-layout"><div class="report-col">' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('report_info')) + '</div><div class="form-grid">' +
      '<div class="form-row"><label>' + esc(t('meta_name')) + '</label><input class="input" data-rmeta="name" value="' + esc(p.name || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_customer')) + '</label><input class="input" data-rmeta="customer" value="' + esc(p.customer || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_po')) + '</label><input class="input" data-rmeta="po" value="' + esc(p.po || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('meta_notes')) + '</label><input class="input" data-rmeta="notes" value="' + esc(p.notes || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('report_pdf_title')) + '</label><input class="input" id="rsTitle" maxlength="200" placeholder="' + esc(t('report_pdf_title_ph') + (p.name || p.po ? ' · ' + (p.name || p.po) : '')) + '" value="' + esc(rs.title || '') + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('report_pdf_subtitle')) + '</label><input class="input" id="rsSubtitle" maxlength="200" placeholder="' + esc(t('report_pdf_subtitle_ph', { d: t('report_pdf_default_subtitle') })) + '" value="' + esc(rs.subtitle || '') + '" /></div>' +
      '</div><div class="help" style="margin-top:7px">' + esc(t('report_pdf_head_help')) + '</div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('report_lang')) + '</div>' +
      '<div class="form-row"><select class="input" id="reportLangSelect">' + ['zh', 'en', 'es', 'ru'].map(l => '<option value="' + l + '"' + (l === lang ? ' selected' : '') + '>' + esc((S.boot.lang_names || {})[l] || l) + ' (' + l + ')</option>').join('') + '</select></div>' +
      '<div class="help" style="margin-top:6px">' + esc(t('report_lang_help')) + '</div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('logo_section')) + '<span class="spacer"></span><button class="btn btn-xs btn-soft" id="btnUploadLogo">' + esc(t('logo_upload')) + '</button></div>' +
      '<div id="reportLogoBox">' + logosHtml() + '</div><input type="file" id="logoFile" class="hidden" accept=".png,.jpg,.jpeg,.svg,image/png,image/jpeg,image/svg+xml" />' +
      '<label class="chk" style="margin:9px 0 7px"><input type="checkbox" id="rsShowLogo"' + (rs.show_logo !== false ? ' checked' : '') + '><span>' + esc(t('logo_show')) + '</span></label>' +
      '<div class="form-row" style="margin-bottom:8px"><label>' + esc(t('logo_width')) + '</label><div class="slider-row"><input type="range" id="rsLogoWidthRange" min="10" max="100" step="1" value="' + (Number(rs.logo_width_mm) || 36) + '" /><input type="number" id="rsLogoWidth" min="10" max="120" step="1" value="' + (Number(rs.logo_width_mm) || 36) + '" /></div></div>' +
      '<div class="form-grid"><div class="form-row"><label>' + esc(t('logo_align')) + '</label><select class="input" id="rsLogoAlign">' + ['left', 'center', 'right'].map(x => '<option value="' + x + '"' + ((rs.logo_align || 'right') === x ? ' selected' : '') + '>' + esc(t('align_' + x)) + '</option>').join('') + '</select></div>' +
      '<div class="form-row"><label>' + esc(t('logo_margin_right')) + '</label><input class="input" id="rsLogoMarginRight" type="number" min="0" max="60" step="1" value="' + (Number(rs.logo_margin_right_mm) || 8) + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('logo_margin_top')) + '</label><input class="input" id="rsLogoMarginTop" type="number" min="0" max="60" step="1" value="' + (Number(rs.logo_margin_top_mm) || 6) + '" /></div>' +
      '<div class="form-row"><label>' + esc(t('logo_upload')) + '</label><div class="help">' + esc(t('logo_upload_types')) + '</div></div></div>' +
      '<div class="help" style="margin-top:7px">' + esc(t('logo_help')) + '</div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('report_options')) + '</div><div class="help">' + esc(t('desc_keep_note')) + '</div><div class="help" style="margin-top:5px">' + esc(t('report_formula_note')) + '</div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('export_actions')) + '</div>' +
      '<div class="row-wrap"><button class="btn btn-outline" id="btnPreviewPdf">' + esc(t('preview_pdf')) + '</button><button class="btn btn-primary" id="btnDownloadPdf">' + esc(t('download_pdf')) + '</button>' +
      '<button class="btn btn-outline" id="btnExportXlsx">' + esc(t('export_xlsx')) + '</button><button class="btn btn-outline" id="btnExportCsv">' + esc(t('export_csv')) + '</button>' +
      '<button class="btn btn-outline" id="btnSaveVersion">' + esc(t('save_version')) + '</button></div>' +
      '<div class="help" style="margin-top:8px">' + esc(t('report_no_logo_hint')) + '</div></div>' +
      '<div class="card"><div class="card-title"><span class="bar"></span>' + esc(t('versions_title')) + '</div><div id="versionsBox">' + versionsHtml() + '</div></div>' +
      '</div>' +
      '<div class="report-col"><div class="preview-card"><div class="preview-head"><b>' + esc(t('preview_title')) + '</b><span id="previewLangBadge" class="badge badge-gray no-dot">' + esc((S.boot.lang_names || {})[lang] || lang) + '</span><span class="spacer"></span><a class="btn btn-xs btn-outline disabled" id="btnOpenPreview" target="_blank" rel="noopener" aria-disabled="true">' + esc(t('preview_open_new')) + '</a></div>' +
      '<div class="preview-frame-wrap"><iframe id="previewFrame" class="hidden" title="PDF preview"></iframe><div class="preview-empty" id="previewEmpty">' + esc(t('preview_empty')) + '</div></div>' +
      '<div class="report-summary-strip" id="reportSummaryStrip">' + reportSummaryStrip() + '</div></div></div></div>';

    // bind
    bindLogoBox();
    panel.querySelectorAll('[data-rmeta]').forEach(inp => {
      inp.onchange = () => { S.project[inp.dataset.rmeta] = inp.value.trim(); queueSave({ [inp.dataset.rmeta]: inp.value.trim() }); renderTopbar(); renderSidebar(); schedulePreview(); };
    });
    const saveReportText = (key, el) => {
      const v = String(el.value || '').replace(/\s+/g, ' ').trim().slice(0, 200);
      el.value = v;
      S.project.report_settings[key] = v;
      queueSave({ report_settings: { [key]: v } });
      schedulePreview();
    };
    const rsTitleInput = $('#rsTitle'), rsSubtitleInput = $('#rsSubtitle');
    if (rsTitleInput) rsTitleInput.onchange = () => saveReportText('title', rsTitleInput);
    if (rsSubtitleInput) rsSubtitleInput.onchange = () => saveReportText('subtitle', rsSubtitleInput);
    $('#reportLangSelect').onchange = (e) => {
      const l = e.target.value;
      S.project.report_settings.language = l;
      queueSave({ report_settings: { language: l } });
      const badge = $('#previewLangBadge'); if (badge) badge.textContent = (S.boot.lang_names || {})[l] || l;
      schedulePreview();
    };
    $('#btnUploadLogo').onclick = () => { const f = $('#logoFile'); f.value = ''; f.click(); };
    $('#logoFile').onchange = (e) => { const f = e.target.files && e.target.files[0]; if (f) uploadLogoFile(f); };
    $('#rsShowLogo').onchange = (e) => { S.project.report_settings.show_logo = e.target.checked; queueSave({ report_settings: { show_logo: e.target.checked } }); schedulePreview(); };
    const range = $('#rsLogoWidthRange'), num = $('#rsLogoWidth');
    const setLogoWidth = (v) => {
      v = Math.max(10, Math.min(120, numVal(v, 36)));
      range.value = Math.min(100, v); num.value = v;
      S.project.report_settings.logo_width_mm = v;
      queueSave({ report_settings: { logo_width_mm: v } });
      schedulePreview();
    };
    range.oninput = () => { num.value = range.value; S.project.report_settings.logo_width_mm = Number(range.value); };
    range.onchange = () => setLogoWidth(range.value);
    num.onchange = () => setLogoWidth(num.value);
    $('#rsLogoAlign').onchange = (e) => { S.project.report_settings.logo_align = e.target.value; queueSave({ report_settings: { logo_align: e.target.value } }); schedulePreview(); };
    $('#rsLogoMarginRight').onchange = (e) => { const v = Math.max(0, Math.min(60, numVal(e.target.value, 8))); S.project.report_settings.logo_margin_right_mm = v; queueSave({ report_settings: { logo_margin_right_mm: v } }); schedulePreview(); };
    $('#rsLogoMarginTop').onchange = (e) => { const v = Math.max(0, Math.min(60, numVal(e.target.value, 6))); S.project.report_settings.logo_margin_top_mm = v; queueSave({ report_settings: { logo_margin_top_mm: v } }); schedulePreview(); };
    $('#btnPreviewPdf').onclick = () => refreshPreview();
    $('#btnDownloadPdf').onclick = async () => {
      await flushSaveNow();
      const l = S.project.report_settings.language || 'zh';
      window.open('/api/projects/' + S.project.id + '/pdf?lang=' + l + '&download=1&_=' + Date.now(), '_blank');
      toast(t('report_downloaded'), 'success');
    };
    $('#btnExportXlsx').onclick = async () => { await flushSaveNow(); const l = S.project.report_settings.language || 'zh'; window.open('/api/projects/' + S.project.id + '/export.xlsx?lang=' + l + '&_=' + Date.now(), '_blank'); toast(t('export_done'), 'success'); };
    $('#btnExportCsv').onclick = async () => { await flushSaveNow(); const l = S.project.report_settings.language || 'zh'; window.open('/api/projects/' + S.project.id + '/export.csv?lang=' + l + '&_=' + Date.now(), '_blank'); toast(t('export_done'), 'success'); };
    $('#btnSaveVersion').onclick = saveCurrentVersion;
    $('#btnOpenPreview').onclick = (e) => {
      if (!S.report.previewHttpUrl || !S.report.previewUrl) { e.preventDefault(); return; }
      // Anchor target=_blank opens the real server-side PDF URL directly in a browser tab.
    };
    bindVersionsBox();
    refreshLogos().then(() => { updateReportLogoBox(); });
    refreshPreview();
  }
  async function saveCurrentVersion() {
    try {
      await flushSaveNow();
      const res = await apiFetch('POST', '/api/projects/' + S.project.id + '/versions', { label: t('manually_edited'), plan_id: (activePlan() || {}).id });
      S.project.versions = res.versions || [];
      const box = $('#versionsBox'); if (box) { box.innerHTML = versionsHtml(); bindVersionsBox(); }
      toast(t('version_saved'), 'success');
    } catch (e) { reportError(e); }
  }
  function bindVersionsBox() {
    const box = $('#versionsBox');
    if (!box) return;
    box.querySelectorAll('[data-cmp]').forEach(cb => {
      cb.onchange = () => {
        const id = cb.dataset.cmp;
        if (cb.checked) {
          if (S.report.compare.size >= 2) { const first = Array.from(S.report.compare)[0]; S.report.compare.delete(first); }
          S.report.compare.add(id);
        } else S.report.compare.delete(id);
        box.innerHTML = versionsHtml(); bindVersionsBox();
      };
    });
    box.querySelectorAll('[data-restore]').forEach(btn => {
      btn.onclick = async () => {
        const id = btn.dataset.restore;
        const ok = await confirmModal(t('restore'), t('version_restore_confirm'));
        if (!ok) return;
        loading(true, t('loading'));
        try {
          await flushSaveNow();
          const res = await apiFetch('POST', '/api/projects/' + S.project.id + '/versions/' + id + '/restore', { lang: S.lang });
          S.project = res.project;
          S.report.compare = new Set();
          S.adj = { containerIdx: 0, selectedUid: null, hidden: new Set(), undo: [], redo: [], loadedKey: null, shellKey: null };
          if (window.Adjust && window.Adjust.reset) window.Adjust.reset();
          loading(false);
          renderSidebar();
          renderReportPanel();
          toast(t('version_restored_toast'), 'success');
        } catch (e) { loading(false); reportError(e); }
      };
    });
    const clear = $('#btnClearCompare');
    if (clear) clear.onclick = () => { S.report.compare = new Set(); box.innerHTML = versionsHtml(); bindVersionsBox(); };
  }
  // expose selected methods to Adjust (step 4)
  window.App = {
    S, t, formatIssue, apiFetch, toast, reportError, confirmModal, loading, closeModal, closeCtxMenu, esc, deepCopy,
    randId, numVal, round, fmt, fmt1, fmtInt, dimDisp, weightDisp, unitLabel, dimUnit, weightUnit, activePlan, canAccessStep,
    setStep, renderSidebar, renderTopbar, queueSave, flushSaveNow, setSaveInd, enterWorkbench, renderDataPanel, normalizeAttrs,
    attrsConflict, defaultAttrs, formatDateTime: fmtDateTime, PALETTE, STATUS_BADGE, statusBadge, DIM_FACTOR, WEIGHT_FACTOR,
    renderOptimizePanel, renderReportPanel, refreshPreview
  };

  // ================================================================== global events & init
  async function switchLang(lang) {
    if (!window.I18N[lang]) return;
    S.lang = lang;
    try { localStorage.setItem('clp_lang', lang); } catch (e) {}
    await loadServerMsgs(lang);
    applyStaticI18n();
    if (S.project && $('#workbench') && !$('#workbench').classList.contains('hidden')) {
      renderSidebar();
      if (S.step === 1) renderDataPanel();
      else if (S.step === 2) renderAttrsPanel();
      else if (S.step === 3) { S.insights = null; renderOptimizePanel(); }
      else if (S.step === 4) { if (window.Adjust && window.Adjust.onLanguageChange) window.Adjust.onLanguageChange(); }
      else if (S.step === 5) { renderReportPanel(); }
      if (S.pendingPatch) queueSave({});
    } else {
      await refreshProjects(); renderProjects();
    }
  }
  function populateLangSelect() {
    const sel = $('#langSelect');
    if (!sel) return;
    sel.innerHTML = ['zh', 'en', 'es', 'ru'].map(l => '<option value="' + l + '">' + esc((S.boot && S.boot.lang_names && S.boot.lang_names[l]) || { zh: '简体中文', en: 'English', es: 'Español', ru: 'Русский' }[l]) + '</option>').join('');
    sel.value = S.lang;
  }
  function bindGlobalEvents() {
    $('#langSelect').onchange = (e) => switchLang(e.target.value);
    $('#dimUnitSelect').onchange = (e) => {
      if (!S.project) return;
      S.project.settings = Object.assign({}, S.project.settings, { dim_unit: e.target.value });
      queueSave({ settings: { dim_unit: e.target.value } });
      if (S.step === 1) renderDataPanel(); else if (S.step === 2) renderAttrsPanel();
    };
    $('#weightUnitSelect').onchange = (e) => {
      if (!S.project) return;
      S.project.settings = Object.assign({}, S.project.settings, { weight_unit: e.target.value });
      queueSave({ settings: { weight_unit: e.target.value } });
      if (S.step === 1) renderDataPanel(); else if (S.step === 2) renderAttrsPanel();
    };
    $('#btnProjectsTop').onclick = () => goProjects();
    $('#btnBackProjects').onclick = () => goProjects();
    $('#brandBtn').onclick = () => goProjects();
    $('#btnNewProject').onclick = () => openUploadModal('new');
    $('#btnSampleProject').onclick = () => loadSampleProject();
    $('#projectSearch').oninput = (e) => { S.search = e.target.value; renderProjects(); };
    $('#projectFilter').onclick = (e) => {
      const b = e.target.closest('[data-filter]');
      if (!b) return;
      S.filter = b.dataset.filter; renderProjects();
    };
    $('#projectsGrid').onclick = async (e) => {
      const card = e.target.closest('.proj-card');
      if (!card) return;
      const id = card.dataset.id;
      const actBtn = e.target.closest('[data-act]');
      if (!actBtn) {
        if (e.target.closest('button')) return;
        openProjectById(id); return;
      }
      const act = actBtn.dataset.act;
      const p = S.projects.find(x => x.id === id);
      if (act === 'dup') {
        try { await apiFetch('POST', '/api/projects/' + id + '/duplicate'); toast(t('duplicate_ok'), 'success'); await refreshProjects(); renderProjects(); } catch (err) { reportError(err); }
      } else if (act === 'arch') {
        const arch = !(p && p.archived);
        if (!arch) { const ok = await confirmModal(t('unarchive'), t('confirm_unarchive_project', { name: p.name })); if (!ok) return; }
        else { const ok = await confirmModal(t('archive'), t('confirm_archive_project', { name: p.name })); if (!ok) return; }
        try { await apiFetch('POST', '/api/projects/' + id + '/archive', { archived: arch }); await refreshProjects(); renderProjects(); } catch (err) { reportError(err); }
      } else if (act === 'del') {
        const ok = await confirmModal(t('delete'), t('confirm_delete_project', { name: p ? p.name : '' }), { danger: true, confirmText: t('delete') });
        if (!ok) return;
        try { await apiFetch('DELETE', '/api/projects/' + id); toast(t('delete_project_ok'), 'success'); await refreshProjects(); renderProjects(); } catch (err) { reportError(err); }
      }
    };
    $('#stepNav').onclick = (e) => {
      const btn = e.target.closest('.step-btn');
      if (!btn) return;
      const n = +btn.dataset.step;
      if (!canAccessStep(n)) { toast(lockedMsg(n), 'warning'); return; }
      if (n === 4) {
        const pl = activePlan();
        if (pl && S.adj.shellKey && S.adj.shellKey !== pl.id) { S.adj.loadedKey = null; }
      }
      setStep(n);
    };
    document.addEventListener('click', (e) => {
      const cm = $('#ctxMenu');
      if (cm && !cm.classList.contains('hidden') && !e.target.closest('#ctxMenu')) closeCtxMenu();
    });
    window.addEventListener('beforeunload', () => { if (S.pendingPatch) { try { navigator.sendBeacon && navigator.sendBeacon('/api/projects/' + S.project.id + '/ping'); } catch (e) {} } });
  }
  function canStepDirect(n) {
    if (!S.project) return false;
    const rows = S.project.rows || [];
    if (n === 1) return true;
    if (n === 2) return rows.length > 0;
    if (n === 3) return rows.length > 0 && !!S.project.data_confirmed;
    return rows.length > 0 && !!activePlan();
  }
  async function init() {
    try {
      const boot = await fetch('/api/bootstrap').then(r => r.json());
      S.boot = boot;
    } catch (e) {
      document.body.innerHTML = '<div style="padding:40px;font-family:sans-serif">后端服务不可用 / Backend unavailable: ' + esc(e.message) + '</div>';
      return;
    }
    let savedLang = null;
    try { savedLang = localStorage.getItem('clp_lang'); } catch (e) {}
    S.lang = (savedLang && window.I18N[savedLang]) ? savedLang : 'zh';
    await loadServerMsgs('zh');
    await loadServerMsgs(S.lang);
    populateLangSelect();
    bindGlobalEvents();
    applyStaticI18n();
    // deep link: /?project=<id>&step=<1..5>&lang=<zh|en|es|ru>
    let qs = null;
    try { qs = new URLSearchParams(window.location.search); } catch (e) { qs = null; }
    if (qs && qs.get('lang') && window.I18N[qs.get('lang')]) {
      S.lang = qs.get('lang');
      await loadServerMsgs(S.lang);
      populateLangSelect();
      applyStaticI18n();
    }
    if (qs && qs.get('project')) {
      try {
        const res = await apiFetch('GET', '/api/projects/' + encodeURIComponent(qs.get('project')));
        S.project = res.project;
        resetProjectState();
        saveLastProject();
        const qstep = Math.max(1, Math.min(5, parseInt(qs.get('step') || '1', 10) || 1));
        enterWorkbench(canStepDirect(qstep) ? qstep : 1);
        return;
      } catch (e) { /* fall through to normal flow */ }
    }
    // restore last project if present
    let lastId = null;
    try { lastId = localStorage.getItem('clp_last_project'); } catch (e) {}
    if (lastId) {
      try {
        const res = await apiFetch('GET', '/api/projects/' + lastId);
        S.project = res.project;
        resetProjectState();
        enterWorkbench(1);
        return;
      } catch (e) { /* fall through */ }
    }
    $('#projectsView').classList.remove('hidden');
    $('#workbench').classList.add('hidden');
    $('#toastRoot').classList.remove('in-workbench');
    $('#unitControls').style.display = 'none';
    await refreshProjects();
    renderProjects();
  }
  window.addEventListener('DOMContentLoaded', init);
})();
