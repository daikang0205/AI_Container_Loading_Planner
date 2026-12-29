/* Custom Canvas-2D 3D container viewer (no external dependencies).
 * World axes: X = container length (0 = closed end, L = door end), Y = width, Z = height (mm).
 */
(function () {
  'use strict';
  const DEG = Math.PI / 180;
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const len = (a) => Math.sqrt(dot(a, a));
  const norm = (a) => { const l = len(a); return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 0]; };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  function padForPlacement(p) {
    const a = (p && p.attrs) || {};
    let pad = Math.max(0, Number(a.gap) || 0);
    if (a.allow_contact === false) pad = Math.max(pad, 10);
    return pad;
  }

  const FACES = [
    { c: [[0, 0, 0], [0, 1, 0], [0, 1, 1], [0, 0, 1]], n: [-1, 0, 0] },
    { c: [[1, 0, 0], [1, 1, 0], [1, 1, 1], [1, 0, 1]], n: [1, 0, 0] },
    { c: [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], n: [0, -1, 0] },
    { c: [[0, 1, 0], [1, 1, 0], [1, 1, 1], [0, 1, 1]], n: [0, 1, 0] },
    { c: [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], n: [0, 0, -1] },
    { c: [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], n: [0, 0, 1] },
  ];

  function hexToRgb(hex) {
    let s = String(hex || '#4CA8F2').replace('#', '');
    if (s.length === 3) s = s.split('').map((c) => c + c).join('');
    const n = parseInt(s, 16);
    if (isNaN(n)) return [76, 168, 242];
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function rgbCss(c, a) {
    return 'rgba(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ',' + (a === undefined ? 1 : a) + ')';
  }
  function shadeRgb(base, n, alpha) {
    const light = norm([-0.35, -0.55, 0.78]);
    const inten = 0.82 + 0.18 * Math.max(0, dot(n, light));
    // pastel blend toward white 0.18 for a clean industrial look
    const r = (base[0] * 0.82 + 255 * 0.18) * inten;
    const g = (base[1] * 0.82 + 255 * 0.18) * inten;
    const b = (base[2] * 0.82 + 255 * 0.18) * inten;
    return rgbCss([Math.min(255, r), Math.min(255, g), Math.min(255, b)], alpha);
  }
  function darkenRgb(base, amt) {
    return [base[0] * (1 - amt), base[1] * (1 - amt), base[2] * (1 - amt)];
  }
  function pointInPoly(px, py, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i].x, yi = poly[i].y, xj = poly[j].x, yj = poly[j].y;
      if (((yi > py) !== (yj > py)) && (px < (xj - xi) * (py - yi) / ((yj - yi) || 1e-12) + xi)) inside = !inside;
    }
    return inside;
  }

  class Viewer3D {
    constructor(canvas, callbacks) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.cb = callbacks || {};
      this.spec = null;
      this.L = 0; this.W = 0; this.H = 0; this.category = 'closed';
      this.placements = [];
      this.hidden = new Set();
      this.selected = null;
      this.opts = { labels: true, shell: 'glass', snap: true, snapStep: 10, mode: 'persp' };
      this.yaw = -45 * DEG;
      this.pitch = 30 * DEG;
      this.zoom = 1;
      this.orthoZoom = 1;
      this.panX = 0;
      this.panY = 0;
      this.fov = 32 * DEG;
      this.dragState = null;
      this.dragPreview = null;
      this.dragValid = true;
      this.dragReason = '';
      this.w = 800; this.h = 520; this.dpr = 1;
      this._bind();
      this.resize();
      if (window.ResizeObserver) {
        this._ro = new ResizeObserver(() => this.resize());
        this._ro.observe(canvas.parentElement || canvas);
      }
    }

    // ------------------------------------------------------------ sizing
    resize() {
      if (!this.canvas || this.destroyed) return;
      const parent = this.canvas.parentElement || this.canvas;
      if (!parent || !parent.getBoundingClientRect || (parent.isConnected === false)) return;
      const rect = parent.getBoundingClientRect();
      if (!rect || rect.width <= 0 || rect.height <= 0) return;
      const dpr = window.devicePixelRatio || 1;
      const w = Math.max(320, Math.floor(rect.width));
      const h = Math.max(320, Math.floor(rect.height));
      this.w = w; this.h = h; this.dpr = dpr;
      this.canvas.width = Math.floor(w * dpr);
      this.canvas.height = Math.floor(h * dpr);
      this.canvas.style.width = w + 'px';
      this.canvas.style.height = h + 'px';
      this.render();
    }

    setScene(spec, placements) {
      this.spec = spec;
      this.L = +spec.length; this.W = +spec.width; this.H = +spec.height;
      this.category = spec.category || 'closed';
      this.placements = placements || [];
      this.hidden = new Set();
      this.selected = null;
      this.dragState = null;
      this.dragPreview = null;
      this.resetView();
    }

    updatePlacements(placements) {
      this.placements = placements || [];
      if (this.selected && !this._box(this.selected)) this.selected = null;
      this.render();
    }

    _box(uid) {
      for (const p of this.placements) if (p.uid === uid) return p;
      return null;
    }

    setSelected(uid) { this.selected = uid || null; this.render(); }
    setHidden(set) { this.hidden = set || new Set(); this.render(); }
    setOption(k, v) { this.opts[k] = v; this.render(); }

    resetView() {
      this.yaw = -45 * DEG; this.pitch = 30 * DEG; this.zoom = 1; this.orthoZoom = 1;
      this.panX = 0; this.panY = 0;
      this.render();
    }

    fitView() { this.zoom = 1; this.orthoZoom = 1; this.panX = 0; this.panY = 0; this.render(); }

    setViewPreset(name) {
      this.panX = 0; this.panY = 0;
      if (name === 'iso') { this.opts.mode = 'persp'; this.yaw = -45 * DEG; this.pitch = 30 * DEG; this.zoom = 1; }
      else if (name === 'iso2') { this.opts.mode = 'persp'; this.yaw = -135 * DEG; this.pitch = 28 * DEG; this.zoom = 1; }
      else if (name === 'top') { this.opts.mode = 'ortho'; this.yaw = -90 * DEG; this.pitch = 88.5 * DEG; this.orthoZoom = 1; }
      else if (name === 'left') { this.opts.mode = 'ortho'; this.yaw = -90 * DEG; this.pitch = 4 * DEG; this.orthoZoom = 1; }
      else if (name === 'right') { this.opts.mode = 'ortho'; this.yaw = 90 * DEG; this.pitch = 4 * DEG; this.orthoZoom = 1; }
      else if (name === 'front') { this.opts.mode = 'ortho'; this.yaw = 180 * DEG; this.pitch = 4 * DEG; this.orthoZoom = 1; }
      else if (name === 'back') { this.opts.mode = 'ortho'; this.yaw = 0; this.pitch = 4 * DEG; this.orthoZoom = 1; }
      if (this.cb.onCameraChange) this.cb.onCameraChange(this.opts.mode);
      this.render();
    }

    setCameraMode(mode) {
      this.opts.mode = mode === 'ortho' ? 'ortho' : 'persp';
      this.panX = 0; this.panY = 0;
      this.render();
    }

    // ------------------------------------------------------------ math / projection
    _basis() {
      const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch), cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
      const v = [cp * cy, cp * sy, sp];
      const f = [-v[0], -v[1], -v[2]];
      let r = cross(f, [0, 0, 1]);
      if (len(r) < 1e-5) r = [Math.cos(this.yaw), Math.sin(this.yaw), 0];
      r = norm(r);
      const u = norm(cross(r, f));
      return { v, f, right: r, up: u, center: [this.L / 2, this.W / 2, this.H / 2] };
    }

    _computeProjector() {
      const b = this._basis();
      const center = b.center;
      const cx = this.w / 2, cy = this.h / 2;
      if (this.opts.mode === 'ortho') {
        let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
        for (const x of [0, this.L]) for (const y of [0, this.W]) for (const z of [0, this.H]) {
          const rel = [x - center[0], y - center[1], z - center[2]];
          const px = dot(rel, b.right), py = dot(rel, b.up);
          if (px < minX) minX = px; if (px > maxX) maxX = px;
          if (py < minY) minY = py; if (py > maxY) maxY = py;
        }
        const scale = Math.min((this.w * 0.84) / Math.max(maxX - minX, 1), (this.h * 0.80) / Math.max(maxY - minY, 1)) * this.orthoZoom;
        const midX = (minX + maxX) / 2, midY = (minY + maxY) / 2;
        const proj = (P) => {
          const rel = [P[0] - center[0], P[1] - center[1], P[2] - center[2]];
          const px = dot(rel, b.right) - midX, py = dot(rel, b.up) - midY;
          return { x: cx + this.panX + px * scale, y: cy + this.panY - py * scale, d: -dot(rel, b.v) };
        };
        return { b, proj, scale, midX, midY, mode: 'ortho', camPos: add(center, mul(b.v, 1e6)), focal: null, dist: 1e6 };
      }
      const R = 0.5 * Math.sqrt(this.L * this.L + this.W * this.W + this.H * this.H) || 1000;
      const aspect = this.w / this.h;
      const fovV = this.fov;
      const fovH = 2 * Math.atan(Math.tan(fovV / 2) * aspect);
      const fovMin = Math.min(fovV, fovH);
      const fitDist = (R / Math.sin(fovMin / 2)) * 1.03;
      const dist = fitDist / this.zoom;
      const camPos = add(center, mul(b.v, dist));
      const focal = (this.h / 2) / Math.tan(fovV / 2);
      const proj = (P) => {
        const rel = [P[0] - camPos[0], P[1] - camPos[1], P[2] - camPos[2]];
        const fw = dot(rel, b.f);
        const safe = Math.max(fw, 1);
        const px = dot(rel, b.right), py = dot(rel, b.up);
        return { x: cx + this.panX + (px / safe) * focal, y: cy + this.panY - (py / safe) * focal, d: fw };
      };
      return { b, proj, focal, dist, camPos, mode: 'persp', scale: null, midX: 0, midY: 0 };
    }

    _ray(sx, sy) {
      const pr = this._computeProjector();
      const b = pr.b, center = b.center;
      if (pr.mode === 'persp') {
        const ax = (sx - this.panX - this.w / 2) / pr.focal;
        const ay = -(sy - this.panY - this.h / 2) / pr.focal;
        const dir = norm(add(add(b.f, mul(b.right, ax)), mul(b.up, ay)));
        return { o: pr.camPos, d: dir, pr };
      }
      const rawX = (sx - this.panX - this.w / 2) / pr.scale + pr.midX;
      const rawY = -(sy - this.panY - this.h / 2) / pr.scale + pr.midY;
      const o = add(add(add(center, mul(b.right, rawX)), mul(b.up, rawY)), mul(b.v, 1e6));
      return { o, d: mul(b.v, -1), pr };
    }

    _planePoint(sx, sy, zPlane) {
      const ray = this._ray(sx, sy);
      if (!ray || Math.abs(ray.d[2]) < 1e-6) return null;
      const t = (zPlane - ray.o[2]) / ray.d[2];
      if (!isFinite(t) || t <= 0) return null;
      return add(ray.o, mul(ray.d, t));
    }

    _pickAt(sx, sy) {
      const ray = this._ray(sx, sy);
      if (!ray) return null;
      let best = null;
      for (const p of this.placements) {
        if (this.hidden.has(p.uid)) continue;
        const minX = p.x, minY = p.y, minZ = p.z;
        const maxX = p.x + p.dx, maxY = p.y + p.dy, maxZ = p.z + p.dz;
        let tmin = -Infinity, tmax = Infinity;
        const axes = [0, 1, 2];
        let ok = true;
        for (const a of axes) {
          const o = ray.o[a], d = ray.d[a];
          const lo = a === 0 ? minX : a === 1 ? minY : minZ;
          const hi = a === 0 ? maxX : a === 1 ? maxY : maxZ;
          if (Math.abs(d) < 1e-9) {
            if (o < lo || o > hi) { ok = false; break; }
          } else {
            let t1 = (lo - o) / d, t2 = (hi - o) / d;
            if (t1 > t2) { const tt = t1; t1 = t2; t2 = tt; }
            if (t1 > tmin) tmin = t1;
            if (t2 < tmax) tmax = t2;
            if (tmin > tmax) { ok = false; break; }
          }
        }
        if (!ok || tmax < 0) continue;
        const t = tmin >= 0 ? tmin : tmax;
        if (best === null || t < best.t) best = { uid: p.uid, t, p };
      }
      return best;
    }

    // ------------------------------------------------------------ pointer handling
    _pos(e) {
      if (!this.canvas) return { x: 0, y: 0 };
      const r = this.canvas.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    }

    _bind() {
      const cv = this.canvas;
      cv.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        const pos = this._pos(e);
        const hit = this._pickAt(pos.x, pos.y);
        if (hit && this.cb.onContextMenu) this.cb.onContextMenu(hit.uid, e.clientX, e.clientY);
      });
      cv.addEventListener('pointerdown', (e) => {
        if (!this.spec) return;
        const pos = this._pos(e);
        try { if (cv.setPointerCapture) cv.setPointerCapture(e.pointerId); } catch (err) { /* synthetic pointer */ }
        if (e.button === 1 || (e.button === 0 && e.shiftKey) || (e.button === 2 && !this._pickAt(pos.x, pos.y))) {
          this.pointer = { mode: 'pan', sx: pos.x, sy: pos.y, panX: this.panX, panY: this.panY, moved: false };
          cv.style.cursor = 'grabbing';
          return;
        }
        if (e.button !== 0) return;
        const hit = this._pickAt(pos.x, pos.y);
        if (hit) {
          const p = hit.p;
          if (this.cb.onSelect) this.cb.onSelect(p.uid);
          if (p.locked) {
            this.pointer = { mode: 'none' };
            return;
          }
          const grab = this._planePoint(pos.x, pos.y, p.z);
          this.pointer = {
            mode: 'maybeDrag', uid: p.uid, sx: pos.x, sy: pos.y, cx: pos.x, cy: pos.y,
            orig: { x: p.x, y: p.y, z: p.z, dx: p.dx, dy: p.dy, dz: p.dz },
            lastValid: { x: p.x, y: p.y, z: p.z },
            grab: grab || [0, 0, 0], alt: !!e.altKey, grabZ: p.z,
          };
          cv.style.cursor = 'grab';
        } else {
          this.pointer = { mode: 'orbit', sx: pos.x, sy: pos.y, cx: pos.x, cy: pos.y, yaw: this.yaw, pitch: this.pitch };
          cv.style.cursor = 'move';
        }
      });
      cv.addEventListener('pointermove', (e) => {
        if (!this.spec) return;
        const pos = this._pos(e);
        const ptr = this.pointer;
        if (!ptr) {
          // hover cursor only (cheap)
          if (!this._hoverThrottle) {
            this._hoverThrottle = true;
            requestAnimationFrame(() => {
              this._hoverThrottle = false;
              const hit = this._pickAt(pos.x, pos.y);
              cv.style.cursor = hit ? 'pointer' : 'grab';
            });
          }
          return;
        }
        const dx = pos.x - ptr.cx, dy = pos.y - ptr.cy;
        ptr.cx = pos.x; ptr.cy = pos.y;
        if (ptr.mode === 'pan') {
          this.panX = ptr.panX + (pos.x - ptr.sx);
          this.panY = ptr.panY + (pos.y - ptr.sy);
          this.render();
          return;
        }
        if (ptr.mode === 'orbit') {
          // Grab-style orbit: the scene follows the mouse in both axes
          // (drag right -> view turns right; drag down -> view tilts down).
          this.yaw = ptr.yaw - (pos.x - ptr.sx) * 0.007;
          this.pitch = clamp(ptr.pitch + (pos.y - ptr.sy) * 0.007, 3 * DEG, 88.5 * DEG);
          this.render();
          return;
        }
        if (ptr.mode === 'maybeDrag') {
          if (Math.hypot(pos.x - ptr.sx, pos.y - ptr.sy) > 3) {
            ptr.mode = 'drag';
            cv.style.cursor = 'grabbing';
            if (this.cb.onDragStart) this.cb.onDragStart(ptr.uid);
          } else return;
        }
        if (ptr.mode === 'drag') {
          const orig = ptr.orig;
          let nx = orig.x, ny = orig.y, nz = orig.z;
          if (e.altKey || ptr.alt) {
            // vertical-only adjustment using vertical pixel movement
            const pr = this._computeProjector();
            let worldPerPx;
            if (pr.mode === 'persp') worldPerPx = (2 * pr.dist * Math.tan(this.fov / 2)) / this.h;
            else worldPerPx = 1 / pr.scale;
            nz = orig.z - (pos.y - ptr.sy) * worldPerPx;
            if (this.opts.snap) nz = Math.round(nz / this.opts.snapStep) * this.opts.snapStep;
            nz = Math.max(0, nz);
          } else {
            const cur = this._planePoint(pos.x, pos.y, ptr.grabZ);
            const grab = ptr.grab;
            if (cur) {
              nx = orig.x + (cur[0] - grab[0]);
              ny = orig.y + (cur[1] - grab[1]);
              if (this.opts.snap) {
                const edges = this._snapEdges(ptr.uid, orig.dx, orig.dy);
                nx = this._snapCoord(nx, edges.x);
                ny = this._snapCoord(ny, edges.y);
              }
            }
          }
          // Dragging beyond container bounds: snap to the boundary limit
          // (respecting the cargo's horizontal clearance / safety gap).
          const origP = this.placements.find((q) => q.uid === ptr.uid);
          const pad = padForPlacement(origP);
          const minX = pad, maxX = this.L - pad - orig.dx;
          const minY = pad, maxY = this.W - pad - orig.dy;
          const maxZ = Math.max(0, this.H - orig.dz);
          nx = (minX <= maxX + 1e-6) ? clamp(nx, minX, maxX) : orig.x;
          ny = (minY <= maxY + 1e-6) ? clamp(ny, minY, maxY) : orig.y;
          nz = clamp(nz, 0, maxZ);
          // Collisions / insufficient clearance: stop at the obstacle limit
          // (and slide along the obstacle edge) instead of rejecting the drag.
          if (ptr.lastValid) {
            const res = this._resolveDragCollisions(ptr.uid, ptr.lastValid, { x: nx, y: ny, z: nz }, orig, pad);
            nx = res.x; ny = res.y; nz = res.z;
          }
          nx = (minX <= maxX + 1e-6) ? clamp(nx, minX, maxX) : orig.x;
          ny = (minY <= maxY + 1e-6) ? clamp(ny, minY, maxY) : orig.y;
          nz = clamp(nz, 0, maxZ);
          // keep 2-decimal rounding on the safe side of obstacle limits (toward the valid start)
          const safeStart = ptr.lastValid || orig;
          const roundAxis = (v, s) => {
            if (Math.abs(v - s) < 1e-9) return Math.round(s * 100) / 100;
            return v > s ? Math.floor(v * 100 + 1e-7) / 100 : Math.ceil(v * 100 - 1e-7) / 100;
          };
          nx = roundAxis(nx, safeStart.x); ny = roundAxis(ny, safeStart.y); nz = roundAxis(nz, safeStart.z);
          const check = this.cb.onQuickCheck ? this.cb.onQuickCheck(ptr.uid, nx, ny, nz) : { ok: true, reason: '' };
          this.dragValid = !!(check && check.ok);
          this.dragReason = (check && check.reason) || '';
          if (this.dragValid) ptr.lastValid = { x: nx, y: ny, z: nz };
          this.dragPreview = { x: nx, y: ny, z: nz, dx: orig.dx, dy: orig.dy, dz: orig.dz, valid: this.dragValid, reason: this.dragReason };
          this.render();
          if (this.cb.onDragMove) this.cb.onDragMove(ptr.uid, nx, ny, nz, this.dragValid, this.dragReason);
        }
      });
      const endPointer = (e) => {
        const ptr = this.pointer;
        this.pointer = null;
        if (!ptr) return;
        cv.style.cursor = 'default';
        if (ptr.mode === 'drag') {
          const prev = this.dragPreview;
          this.dragState = null;
          if (this.dragPreview && this.dragPreview.valid) {
            const nx = this.dragPreview.x, ny = this.dragPreview.y, nz = this.dragPreview.z;
            this.dragPreview = null;
            if (this.cb.onDrop) this.cb.onDrop(ptr.uid, nx, ny, nz);
          } else {
            const reason = this.dragPreview ? this.dragPreview.reason : '';
            this.dragPreview = null;
            this.render();
            if (this.cb.onInvalidDrop) this.cb.onInvalidDrop(ptr.uid, reason);
          }
        }
        this.dragPreview = null;
        if (this.cb.onDragEnd) this.cb.onDragEnd();
      };
      cv.addEventListener('pointerup', endPointer);
      cv.addEventListener('pointercancel', endPointer);
      cv.addEventListener('pointerleave', () => { if (!this.pointer) cv.style.cursor = 'default'; });
      cv.addEventListener('wheel', (e) => {
        if (!this.spec) return;
        e.preventDefault();
        const factor = Math.exp(-e.deltaY * 0.0012);
        if (this.opts.mode === 'ortho') this.orthoZoom = clamp(this.orthoZoom * factor, 0.25, 9);
        else this.zoom = clamp(this.zoom * factor, 0.35, 5);
        this.render();
      }, { passive: false });
    }

    _resolveDragCollisions(uid, start, target, orig, pad) {
      // Axis-separated stopping at obstacle limits: from a valid start position move
      // toward the target, stop flush against the first colliding obstacle (with its
      // required horizontal clearance) and slide along the remaining free axis.
      const EPS = 0.001, SLACK = 0.02;
      const dx = orig.dx, dy = orig.dy, dz = orig.dz;
      const others = this.placements.filter((q) => q.uid !== uid);
      let x = target.x, y = target.y, z = target.z;
      if (Math.abs(target.x - start.x) > 1e-9) {
        const right = target.x > start.x;
        for (const q of others) {
          if (Math.min(z + dz, q.z + q.dz) - Math.max(z, q.z) <= EPS) continue;
          const g = Math.max(pad, padForPlacement(q));
          const oy = Math.min(start.y + dy, q.y + q.dy) - Math.max(start.y, q.y);
          if (oy <= -g + EPS) continue;
          const Lf = q.x - g - dx, Rf = q.x + q.dx + g;
          if (right && start.x <= Lf + SLACK && target.x > Lf - EPS) x = Math.min(x, Lf);
          else if (!right && start.x >= Rf - SLACK && target.x < Rf + EPS) x = Math.max(x, Rf);
        }
      }
      if (Math.abs(target.y - start.y) > 1e-9) {
        const down = target.y > start.y;
        for (const q of others) {
          if (Math.min(z + dz, q.z + q.dz) - Math.max(z, q.z) <= EPS) continue;
          const g = Math.max(pad, padForPlacement(q));
          const ox = Math.min(x + dx, q.x + q.dx) - Math.max(x, q.x);
          if (ox <= -g + EPS) continue;
          const Lf = q.y - g - dy, Rf = q.y + q.dy + g;
          if (down && start.y <= Lf + SLACK && target.y > Lf - EPS) y = Math.min(y, Lf);
          else if (!down && start.y >= Rf - SLACK && target.y < Rf + EPS) y = Math.max(y, Rf);
        }
      }
      if (Math.abs(target.z - start.z) > 1e-9) {
        const up = target.z > start.z;
        for (const q of others) {
          const g = Math.max(pad, padForPlacement(q));
          const ox = Math.min(x + dx, q.x + q.dx) - Math.max(x, q.x);
          const oy = Math.min(y + dy, q.y + q.dy) - Math.max(y, q.y);
          if (ox <= -g + EPS || oy <= -g + EPS) continue;
          const Lf = q.z - dz, Rf = q.z + q.dz;
          if (up && start.z <= Lf + SLACK && target.z > Lf - EPS) z = Math.min(z, Lf);
          else if (!up && start.z >= Rf - SLACK && target.z < Rf + EPS) z = Math.max(z, Rf);
        }
      }
      return { x, y, z };
    }

    _snapEdges(uid, dx, dy) {
      const xs = [0, this.L - dx], ys = [0, this.W - dy];
      for (const p of this.placements) {
        if (p.uid === uid || this.hidden.has(p.uid)) continue;
        xs.push(p.x, p.x + p.dx, p.x - dx, p.x + p.dx - dx);
        ys.push(p.y, p.y + p.dy, p.y - dy, p.y + p.dy - dy);
      }
      return { x: xs, y: ys };
    }

    _snapCoord(val, edges) {
      const step = this.opts.snapStep || 10;
      let base = Math.round(val / step) * step;
      let best = base, bestD = Infinity;
      for (const e of edges) {
        const d = Math.abs(e - val);
        if (d < step * 0.8 && d < bestD) { bestD = d; best = e; }
      }
      return best;
    }

    // ------------------------------------------------------------ rendering
    render() {
      const ctx = this.ctx;
      const dpr = this.dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, this.w, this.h);
      ctx.fillStyle = '#eef1f6';
      ctx.fillRect(0, 0, this.w, this.h);
      if (!this.spec || this.L <= 0) return;
      const pr = this._computeProjector();
      const b = pr.b;
      const v = b.v;
      const proj = pr.proj;
      const P = (x, y, z) => proj([x, y, z]);
      const L = this.L, W = this.W, H = this.H;
      const isOpenPlatform = this.category === 'flat_rack' || this.category === 'road_flatbed';
      const isRoadFlatbed = this.category === 'road_flatbed';

      const drawPoly = (pts, fill, stroke, lw, dash) => {
        if (!pts.length) return;
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y);
        for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
        ctx.closePath();
        if (fill) { ctx.fillStyle = fill; ctx.fill(); }
        if (stroke) {
          ctx.strokeStyle = stroke; ctx.lineWidth = lw || 1; ctx.setLineDash(dash || []);
          ctx.lineJoin = 'round'; ctx.stroke(); ctx.setLineDash([]);
        }
      };
      const drawLine = (a, bpt, color, lw, dash) => {
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(bpt.x, bpt.y);
        ctx.strokeStyle = color; ctx.lineWidth = lw || 1; ctx.setLineDash(dash || []);
        ctx.stroke(); ctx.setLineDash([]);
      };
      const drawPill = (px, py, text, bg, fg, size, align) => {
        size = size || 10;
        ctx.font = '600 ' + size + 'px "Segoe UI", "Microsoft YaHei", sans-serif';
        const tw = ctx.measureText(text).width;
        const w = tw + 10, h = size + 6;
        let x = px;
        if (align === 'right') x = px - w; else if (align === 'center') x = px - w / 2;
        const y = py;
        ctx.fillStyle = bg;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, y, w, h, 4); else ctx.rect(x, y, w, h);
        ctx.fill();
        ctx.fillStyle = fg;
        ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(text, x + 5, y + h / 2 + 0.5);
        return w;
      };

      // ---- interior floor / far walls / grid
      const floorPts = [P(0, 0, 0), P(L, 0, 0), P(L, W, 0), P(0, W, 0)];
      if (this.category === 'closed' || this.category === 'open_top' || isOpenPlatform) {
        if (!isOpenPlatform) {
          const walls = [
            { q: [[0, 0, 0], [0, W, 0], [0, W, H], [0, 0, H]], n: [-1, 0, 0] },
            { q: [[L, 0, 0], [L, W, 0], [L, W, H], [L, 0, H]], n: [1, 0, 0] },
            { q: [[0, 0, 0], [L, 0, 0], [L, 0, H], [0, 0, H]], n: [0, -1, 0] },
            { q: [[0, W, 0], [L, W, 0], [L, W, H], [0, W, H]], n: [0, 1, 0] },
            { q: [[0, 0, H], [L, 0, H], [L, W, H], [0, W, H]], n: [0, 0, 1] },
          ];
          for (const wl of walls) {
            if (dot(wl.n, v) < -0.01) {
              drawPoly(wl.q.map((q) => P(q[0], q[1], q[2])), 'rgba(241,244,249,0.92)', null);
            }
          }
        }
        drawPoly(floorPts, isOpenPlatform ? '#dde4ec' : '#e2e7ee', null);
        // floor grid
        const step = 1000;
        ctx.strokeStyle = 'rgba(160,174,194,0.35)';
        ctx.lineWidth = 0.7;
        for (let gx = 0; gx <= L + 0.1; gx += step) drawLine(P(gx, 0, 0), P(gx, W, 0), 'rgba(160,174,194,0.32)', 0.7);
        for (let gy = 0; gy <= W + 0.1; gy += step) drawLine(P(0, gy, 0), P(L, gy, 0), 'rgba(160,174,194,0.32)', 0.7);
      }

      // ---- boxes -> faces
      const faces = [];
      const camPos = pr.camPos;
      for (const p of this.placements) {
        if (this.hidden.has(p.uid)) continue;
        const baseRgb = hexToRgb(p.color);
        const x0 = p.x, y0 = p.y, z0 = p.z, dx = p.dx, dy = p.dy, dz = p.dz;
        const boxFaces = [];
        for (const fdef of FACES) {
          const pts3 = fdef.c.map((c) => [x0 + dx * c[0], y0 + dy * c[1], z0 + dz * c[2]]);
          const centerW = [x0 + dx * (0.5 + 0.5 * fdef.n[0]), y0 + dy * (0.5 + 0.5 * fdef.n[1]), z0 + dz * (0.5 + 0.5 * fdef.n[2])];
          const toViewer = pr.mode === 'persp' ? norm(sub(camPos, centerW)) : v;
          if (dot(fdef.n, toViewer) <= 0.002) continue;
          const prj = pts3.map((q) => proj(q));
          let area = 0;
          for (let i = 0, n = prj.length; i < n; i++) {
            const a = prj[i], c = prj[(i + 1) % n];
            area += a.x * c.y - c.x * a.y;
          }
          area = Math.abs(area) / 2;
          if (area < 0.4) continue;
          let depth = 0;
          for (const q of prj) depth += q.d;
          depth /= prj.length;
          let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
          for (const q of prj) { if (q.x < minX) minX = q.x; if (q.x > maxX) maxX = q.x; if (q.y < minY) minY = q.y; if (q.y > maxY) maxY = q.y; }
          const selected = p.uid === this.selected;
          boxFaces.push({
            pts: prj, n: fdef.n, depth, area, p, selected,
            bbox: { x: minX, y: minY, w: maxX - minX, h: maxY - minY },
            fill: shadeRgb(baseRgb, fdef.n),
            stroke: selected ? '#F59E0B' : rgbCss(darkenRgb(baseRgb, 0.26), 0.95),
            lw: selected ? 2.0 : 0.8,
          });
        }
        if (boxFaces.length) {
          const tops = boxFaces.filter((f) => f.n[0] === 0 && f.n[1] === 0 && f.n[2] === 1 && f.area > 60);
          let lf = tops.length ? tops[0] : boxFaces.reduce((a, c) => (c.area > a.area ? c : a), boxFaces[0]);
          lf.isLabel = true;
          faces.push.apply(faces, boxFaces);
        }
      }
      // far -> near (larger depth = farther)
      faces.sort((a, c) => c.depth - a.depth);
      for (const f of faces) drawPoly(f.pts, f.fill, f.stroke, f.lw);
      // labels: near-to-far, occluded or overlapping labels are skipped
      this._labelRects = [];
      if (this.opts.labels) {
        const labelFaces = faces.filter(f => f.isLabel);
        labelFaces.sort((a, c) => a.depth - c.depth);
        for (const lf of labelFaces) {
          const ancX = lf.bbox.x + lf.bbox.w / 2, ancY = lf.bbox.y + lf.bbox.h / 2;
          let occluded = false;
          for (const f of faces) {
            if (f === lf || f.p.uid === lf.p.uid) continue;
            if (f.depth < lf.depth - 0.8 && pointInPoly(ancX, ancY, f.pts)) { occluded = true; break; }
          }
          if (!occluded) this._drawFaceLabel(ctx, lf);
        }
      }

      // ---- locked boxes: dashed amber wireframe
      for (const p of this.placements) {
        if (!p.locked || this.hidden.has(p.uid)) continue;
        this._drawBoxEdges(ctx, P, p, 'rgba(217,119,6,0.95)', 1.3, [5, 4]);
      }

      // ---- semi-transparent near walls (glass shell)
      if (!isOpenPlatform && this.opts.shell === 'glass') {
        const walls = [
          { q: [[0, 0, 0], [0, W, 0], [0, W, H], [0, 0, H]], n: [-1, 0, 0] },
          { q: [[L, 0, 0], [L, W, 0], [L, W, H], [L, 0, H]], n: [1, 0, 0] },
          { q: [[0, 0, 0], [L, 0, 0], [L, 0, H], [0, 0, H]], n: [0, -1, 0] },
          { q: [[0, W, 0], [L, W, 0], [L, W, H], [0, W, H]], n: [0, 1, 0] },
          { q: [[0, 0, H], [L, 0, H], [L, W, H], [0, W, H]], n: [0, 0, 1] },
        ];
        for (const wl of walls) {
          if (dot(wl.n, v) > 0.01) {
            drawPoly(wl.q.map((q) => P(q[0], q[1], q[2])), 'rgba(214,223,236,0.10)', null);
          }
        }
      }

      // ---- ghost preview while dragging
      if (this.dragPreview) {
        const g = this.dragPreview;
        const good = g.valid;
        const cFace = good ? 'rgba(22,163,106,0.34)' : 'rgba(229,72,77,0.34)';
        const cEdge = good ? '#0E9F8A' : '#E5484D';
        const corners = [];
        for (let ix = 0; ix < 2; ix++) for (let iy = 0; iy < 2; iy++) for (let iz = 0; iz < 2; iz++) {
          corners.push(P(g.x + g.dx * ix, g.y + g.dy * iy, g.z + g.dz * iz));
        }
        const ghostBox = { x: g.x, y: g.y, z: g.z, dx: g.dx, dy: g.dy, dz: g.dz };
        // draw faces semi-transparent
        const gFaces = [];
        for (const fdef of FACES) {
          const pts3 = fdef.c.map((c) => [g.x + g.dx * c[0], g.y + g.dy * c[1], g.z + g.dz * c[2]]);
          const centerW = [g.x + g.dx * (0.5 + 0.5 * fdef.n[0]), g.y + g.dy * (0.5 + 0.5 * fdef.n[1]), g.z + g.dz * (0.5 + 0.5 * fdef.n[2])];
          const toViewer = pr.mode === 'persp' ? norm(sub(camPos, centerW)) : v;
          if (dot(fdef.n, toViewer) <= 0.002) continue;
          const prj = pts3.map((q) => proj(q));
          let depth = 0; for (const q of prj) depth += q.d; depth /= prj.length;
          gFaces.push({ pts: prj, depth });
        }
        gFaces.sort((a, c) => c.depth - a.depth);
        for (const f of gFaces) drawPoly(f.pts, cFace, cEdge, 1.2, [5, 3]);
        this._drawBoxEdges(ctx, P, ghostBox, cEdge, 1.2, [5, 3]);
        if (g.reason) {
          const c = proj([g.x + g.dx / 2, g.y + g.dy / 2, g.z + g.dz]);
          drawPill(c.x, c.y - 26, g.reason, 'rgba(180,35,24,0.94)', '#fff', 10.5, 'center');
        }
      }

      // ---- container wireframe
      const cornersW = [];
      for (const ix of [0, L]) for (const iy of [0, W]) for (const iz of [0, H]) cornersW.push([ix, iy, iz]);
      const edges = [];
      for (let i = 0; i < 8; i++) for (let j = i + 1; j < 8; j++) {
        const ci = cornersW[i], cj = cornersW[j];
        let diff = 0;
        for (let k = 0; k < 3; k++) if (Math.abs(ci[k] - cj[k]) > 1e-6) diff++;
        if (diff === 1) edges.push([ci, cj]);
      }
      for (const e of edges) {
        if (isOpenPlatform && e[0][2] > 0 && e[1][2] > 0) continue;
        drawLine(P(e[0][0], e[0][1], e[0][2]), P(e[1][0], e[1][1], e[1][2]), 'rgba(122,136,158,0.85)', 1.0);
      }
      // door frame highlight
      if (!isOpenPlatform) {
        const dh = H;
        const pairs = [[[L, 0, 0], [L, W, 0]], [[L, W, 0], [L, W, dh]], [[L, W, dh], [L, 0, dh]], [[L, 0, dh], [L, 0, 0]]];
        for (const pr2 of pairs) drawLine(P(pr2[0][0], pr2[0][1], pr2[0][2]), P(pr2[1][0], pr2[1][1], pr2[1][2]), '#0E9F8A', 2.0);
      } else {
        const pairs = [[[0, 0, 0], [L, 0, 0]], [[L, 0, 0], [L, W, 0]], [[L, W, 0], [0, W, 0]], [[0, W, 0], [0, 0, 0]]];
        for (const pr2 of pairs) drawLine(P(pr2[0][0], pr2[0][1], pr2[0][2]), P(pr2[1][0], pr2[1][1], pr2[1][2]), '#0E9F8A', 2.0);
      }
      // door / closed end labels (tail / head for road flatbeds)
      const doorP = P(L, W * 0.5, 0);
      const closedP = P(0, W * 0.5, 0);
      const tailKey = isRoadFlatbed ? 'viewer_tail' : 'viewer_door';
      const headKey = isRoadFlatbed ? 'viewer_head' : 'viewer_closed_end';
      const tx = (this.cb.t ? this.cb.t(tailKey) : (isRoadFlatbed ? 'REAR' : 'DOOR'));
      const cx2 = (this.cb.t ? this.cb.t(headKey) : (isRoadFlatbed ? 'FRONT' : 'CLOSED END'));
      const pillW1 = drawPill(clamp(doorP.x - 14, 56, this.w - 94), clamp(doorP.y + 6, 8, this.h - 26), tx, 'rgba(232,247,243,0.96)', '#0B7A66', 9.5, 'left');
      drawPill(clamp(closedP.x - 52, 56, this.w - 96), clamp(closedP.y + 6, 8, this.h - 26), cx2, 'rgba(236,242,250,0.96)', '#35598A', 9.5, 'left');

      // ---- axis gizmo
      const ax = 42, ay = this.h - 36;
      const axes = [[[1, 0, 0], '#E5484D', 'X'], [[0, 1, 0], '#16A36A', 'Y'], [[0, 0, 1], '#2F6FEB', 'Z']];
      ctx.font = '700 11px "Segoe UI", sans-serif';
      for (const a of axes) {
        const sx = dot(a[0], b.right), sy = -dot(a[0], b.up);
        const mag = Math.hypot(sx, sy);
        if (mag < 0.08) {
          ctx.fillStyle = a[1]; ctx.beginPath(); ctx.arc(ax, ay, 2.6, 0, Math.PI * 2); ctx.fill();
          ctx.fillText(a[2], ax + 5, ay + 4);
          continue;
        }
        const ex = ax + sx / mag * 27, ey = ay + sy / mag * 27;
        drawLine({ x: ax, y: ay }, { x: ex, y: ey }, a[1], 2.0);
        ctx.fillStyle = a[1]; ctx.textAlign = sx >= 0 ? 'left' : 'right'; ctx.textBaseline = 'middle';
        ctx.fillText(a[2], ex + (sx >= 0 ? 4 : -4), ey + (sy > 0 ? 4 : -4));
      }
      ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    }

    _drawBoxEdges(ctx, P, p, color, lw, dash) {
      const x0 = p.x, y0 = p.y, z0 = p.z, x1 = p.x + p.dx, y1 = p.y + p.dy, z1 = p.z + p.dz;
      const c = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]];
      const pr = c.map((q) => P(q[0], q[1], q[2]));
      const ed = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
      ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.setLineDash(dash || []); ctx.lineJoin = 'round';
      ctx.beginPath();
      for (const e of ed) { ctx.moveTo(pr[e[0]].x, pr[e[0]].y); ctx.lineTo(pr[e[1]].x, pr[e[1]].y); }
      ctx.stroke(); ctx.setLineDash([]);
    }

    _drawFaceLabel(ctx, f) {
      const p = f.p;
      const bw = f.bbox.w, bh = f.bbox.h;
      if (f.area < 110 || bw < 24 || bh < 11) return;
      const name = String(p.name || '').trim();
      const pkg = String(p.pkg_no || '');
      const cx = f.bbox.x + bw / 2, cy = f.bbox.y + bh / 2;
      let text = null;
      let size = 10.5;
      let bold = false;
      ctx.font = '600 10.5px "Segoe UI", "Microsoft YaHei", sans-serif';
      if (name && name.length <= 28 && ctx.measureText(name).width <= bw - 8) text = name;
      else if (pkg) {
        ctx.font = '700 10px "Segoe UI", sans-serif';
        if (ctx.measureText(pkg).width <= bw - 6) { text = pkg; size = 10; bold = true; }
      }
      if (!text) return;
      const tw = ctx.measureText(text).width;
      const w = tw + 8, h = size + 5;
      const x = cx - w / 2, y = cy - h / 2;
      // avoid overlapping labels (keep numbers / names readable in crowded views)
      const rects = this._labelRects || (this._labelRects = []);
      for (const r of rects) {
        const ox = Math.min(x + w, r.x + r.w) - Math.max(x, r.x);
        const oy = Math.min(y + h, r.y + r.h) - Math.max(y, r.y);
        if (ox > 0 && oy > 0 && ox * oy > 0.3 * Math.min(w * h, r.w * r.h)) return;
      }
      rects.push({ x, y, w, h });
      ctx.fillStyle = 'rgba(255,255,255,0.80)';
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, w, h, 3); else ctx.rect(x, y, w, h);
      ctx.fill();
      ctx.fillStyle = '#182230';
      ctx.font = (bold ? '700 ' : '500 ') + size + 'px "Segoe UI", "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(text, cx, cy + 0.5);
      ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    }
  }

  window.Viewer3D = Viewer3D;
})();
