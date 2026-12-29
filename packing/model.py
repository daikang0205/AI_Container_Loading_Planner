"""Project data model helpers: cargo defaults, palettes, validation, instance expansion."""
import copy
import hashlib
import re
import time
import uuid

from .i18n import tr

DEFAULT_TOLERANCE_PCT = 5.0

PALETTE = [
    "#2FCF9B", "#8B7BF0", "#4CA8F2", "#FF6B8A", "#F7A43A", "#3FC3D6",
    "#F2855E", "#9BCB5B", "#BE73D8", "#F4C94E", "#6A9BF5", "#E57373",
]

FACES = ["top", "bottom", "front", "back", "left", "right"]
FACE_LABEL_KEYS = {
    "top": "face_top", "bottom": "face_bottom", "front": "face_front",
    "back": "face_back", "left": "face_left", "right": "face_right", "any": "face_any",
}

DEFAULT_ATTRS = {
    "allow_rot": True,
    "rot_angles": [90, 180, 270],
    "allow_flip": False,
    "allow_tilt": False,
    "up_face": "top",
    "bottom_down": True,
    "must_floor": False,
    "allow_on_top": False,
    "same_type_only": False,
    "max_layers": 1,
    "max_top_load": 0.0,
    "allow_contact": True,
    "gap": 0.0,
    "fragile": False,
    "cg_note": "",
    "forklift_dir": "",
    "fixing": "",
}


def new_id(prefix="id"):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _to_float(v, default=0.0):
    if v is None or v == "":
        return default
    try:
        return float(v)
    except Exception:
        try:
            return float(str(v).replace(",", "."))
        except Exception:
            return default


def _to_int(v, default=1):
    try:
        f = float(v)
        if f != f:
            return default
        return int(round(f))
    except Exception:
        return default


def normalize_attrs(attrs):
    out = copy.deepcopy(DEFAULT_ATTRS)
    if isinstance(attrs, dict):
        for k in ("allow_rot", "allow_flip", "allow_tilt", "bottom_down", "must_floor",
                  "allow_on_top", "same_type_only", "allow_contact", "fragile"):
            if k in attrs:
                out[k] = bool(attrs[k])
        if "rot_angles" in attrs and isinstance(attrs["rot_angles"], (list, tuple)):
            angles = []
            for a in attrs["rot_angles"]:
                try:
                    ai = int(float(a)) % 360
                except Exception:
                    continue
                if ai in (90, 180, 270) and ai not in angles:
                    angles.append(ai)
            out["rot_angles"] = sorted(angles)
        if "up_face" in attrs and str(attrs["up_face"]) in FACES + ["any"]:
            out["up_face"] = str(attrs["up_face"])
        if "max_layers" in attrs:
            out["max_layers"] = max(1, min(99, _to_int(attrs["max_layers"], 1)))
        if "max_top_load" in attrs:
            out["max_top_load"] = max(0.0, _to_float(attrs["max_top_load"], 0.0))
        if "gap" in attrs:
            out["gap"] = max(0.0, min(2000.0, _to_float(attrs["gap"], 0.0)))
        for k in ("cg_note", "forklift_dir", "fixing"):
            if k in attrs and attrs[k] is not None:
                out[k] = str(attrs[k])[:200]
    if not out["allow_rot"]:
        out["rot_angles"] = []
    if out["rot_angles"] and not out["allow_rot"]:
        out["allow_rot"] = True
    if out["bottom_down"]:
        out["up_face"] = "top"
    if out["up_face"] == "top":
        out["bottom_down"] = True
    return out


def attrs_conflict(attrs):
    """True when orientation constraints cannot be satisfied by any orthogonal posture."""
    a = normalize_attrs(attrs)
    if a["up_face"] in ("top", "any"):
        return False
    if a["up_face"] == "bottom":
        return not (a["allow_flip"] or a["allow_tilt"])
    return not (a["allow_flip"] or a["allow_tilt"])


def infer_pkg_no(row, idx):
    s = str(row.get("pkg_no") or "").strip()
    return s


def normalize_row(row, idx=0, keep_attrs=True):
    r = row if isinstance(row, dict) else {}
    color = r.get("color") or PALETTE[idx % len(PALETTE)]
    if not re.match(r"^#[0-9a-fA-F]{6}$", str(color)):
        color = PALETTE[idx % len(PALETTE)]
    length = _to_float(r.get("length"), 0.0)
    width = _to_float(r.get("width"), 0.0)
    height = _to_float(r.get("height"), 0.0)
    qty = _to_int(r.get("qty"), 1)
    if qty < 0:
        qty = 0
    gross = _to_float(r.get("gross_per"), 0.0)
    net = _to_float(r.get("net_per"), 0.0)
    cbm_orig = r.get("cbm_original")
    if cbm_orig in (None, ""):
        cbm_orig = None
    else:
        cbm_orig = _to_float(cbm_orig, 0.0)
        if cbm_orig <= 0:
            cbm_orig = None
    pkg_no = str(r.get("pkg_no") or "").strip() or f"PKG-{idx + 1:03d}"
    out = {
        "id": str(r.get("id") or new_id("line")),
        "pkg_no": pkg_no[:80],
        "po": str(r.get("po") or "").strip()[:120],
        "description": str(r.get("description") or "").strip()[:300],
        "model": str(r.get("model") or "").strip()[:120],
        "qty": qty,
        "length": round(length, 2),
        "width": round(width, 2),
        "height": round(height, 2),
        "gross_per": round(gross, 3),
        "net_per": round(net, 3),
        "cbm_original": round(cbm_orig, 5) if cbm_orig is not None else None,
        "color": str(color).upper(),
        "attrs": normalize_attrs(r.get("attrs")) if keep_attrs else copy.deepcopy(DEFAULT_ATTRS),
        "source_sheet": str(r.get("source_sheet") or "")[:80],
        "source_row": r.get("source_row"),
        "generated_pkg_no": bool(r.get("generated_pkg_no", False)),
        "weight_basis": str(r.get("weight_basis") or "per_package")[:20],
        "note": str(r.get("note") or "")[:200],
    }
    return out


def normalize_rows(rows):
    if not isinstance(rows, list):
        return []
    out = []
    used_ids = set()
    used_pkgs = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        r = normalize_row(row, i)
        if r["id"] in used_ids:
            r["id"] = new_id("line")
        used_ids.add(r["id"])
        if r["pkg_no"] in used_pkgs:
            base = r["pkg_no"]
            n = 2
            while f"{base}-{n}" in used_pkgs:
                n += 1
            r["pkg_no"] = f"{base}-{n}"
        used_pkgs.add(r["pkg_no"])
        out.append(r)
    return out


def row_volume_per_m3(row):
    try:
        return (float(row.get("length") or 0) * float(row.get("width") or 0) * float(row.get("height") or 0)) / 1e9
    except Exception:
        return 0.0


def row_totals(row):
    qty = max(1, _to_int(row.get("qty"), 1))
    v_per = row_volume_per_m3(row)
    return {
        "qty": qty,
        "volume_per_m3": v_per,
        "volume_total_m3": v_per * qty,
        "gross_total": _to_float(row.get("gross_per"), 0.0) * qty,
        "net_total": _to_float(row.get("net_per"), 0.0) * qty,
    }


def row_label(row):
    return str(row.get("pkg_no") or row.get("id") or "")


def validate_rows(rows, tolerance_pct=DEFAULT_TOLERANCE_PCT):
    """Validate cargo rows. Returns dict with issues (code/severity/params/line_id), totals."""
    issues = []
    seen_pkg = {}
    any_weight = False
    for i, row in enumerate(rows):
        pkg = row_label(row)
        lid = row.get("id")
        L = _to_float(row.get("length"), 0.0)
        W = _to_float(row.get("width"), 0.0)
        H = _to_float(row.get("height"), 0.0)
        qty = _to_int(row.get("qty"), 0)
        gross = _to_float(row.get("gross_per"), 0.0)

        if L <= 0 or W <= 0 or H <= 0:
            if (row.get("length") in (None, "", 0, "0") or row.get("width") in (None, "", 0, "0")
                    or row.get("height") in (None, "", 0, "0")):
                # distinguish missing (all zeros) vs invalid negative
                if L < 0 or W < 0 or H < 0:
                    issues.append({"code": "dim_invalid", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
                else:
                    issues.append({"code": "dim_missing", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
            else:
                issues.append({"code": "dim_invalid", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
        if qty < 1:
            issues.append({"code": "qty_invalid", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
        if gross <= 0:
            if row.get("gross_per") in (None, ""):
                issues.append({"code": "weight_missing", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
            else:
                issues.append({"code": "weight_invalid", "severity": "error", "params": {"pkg": pkg}, "line_id": lid, "row": i})
        else:
            any_weight = True
        if not str(row.get("description") or "").strip():
            issues.append({"code": "desc_missing", "severity": "warning", "params": {"pkg": pkg}, "line_id": lid, "row": i})
        base_pkg = str(row.get("pkg_no") or "")
        if base_pkg:
            if base_pkg in seen_pkg:
                issues.append({"code": "dup_pkg", "severity": "warning", "params": {"pkg": base_pkg}, "line_id": lid, "row": i})
            else:
                seen_pkg[base_pkg] = i
        v_per = row_volume_per_m3(row)
        calc_total = v_per * max(qty, 1)
        cbm_orig = row.get("cbm_original")
        if cbm_orig is not None and cbm_orig > 0 and calc_total > 0:
            pct = abs(cbm_orig - calc_total) / cbm_orig * 100.0
            if pct > float(tolerance_pct) + 1e-9:
                issues.append({
                    "code": "cbm_mismatch", "severity": "warning",
                    "params": {"pkg": pkg, "original": f"{cbm_orig:.3f}", "calc": f"{calc_total:.3f}",
                               "pct": f"{pct:.1f}", "tol": f"{float(tolerance_pct):.1f}"},
                    "line_id": lid, "row": i,
                })
        if gross > 0 and v_per > 0:
            density = gross / v_per
            if density > 6000 or (v_per < 0.001 and gross > 500) or density < 8:
                issues.append({"code": "weight_suspicious", "severity": "warning",
                               "params": {"pkg": pkg, "weight": f"{gross:.1f}"}, "line_id": lid, "row": i})
        if max(L, W, H) > 13556 or (L > 0 and W > 0 and H > 0 and sorted([L, W, H])[-2] > 2352):
            issues.append({"code": "dims_large", "severity": "warning",
                           "params": {"pkg": pkg, "dims": f"{L:.0f} × {W:.0f} × {H:.0f}"}, "line_id": lid, "row": i})
        # orientation consistency
        if attrs_conflict(row.get("attrs") or {}):
            issues.append({"code": "unit_conflict", "severity": "error",
                           "params": {"pkg": pkg, "up_face": tr("zh", FACE_LABEL_KEYS.get((row.get('attrs') or {}).get('up_face', 'top'), 'face_top'))},
                           "line_id": lid, "row": i})
    if rows and not any_weight:
        issues.append({"code": "no_weight_all", "severity": "warning", "params": {}, "line_id": None, "row": None})
    if not rows:
        issues.append({"code": "no_rows", "severity": "error", "params": {}, "line_id": None, "row": None})
    totals = {"lines": len(rows), "packages": 0, "volume_m3": 0.0, "gross_kg": 0.0, "net_kg": 0.0}
    for row in rows:
        t = row_totals(row)
        totals["packages"] += t["qty"]
        totals["volume_m3"] += t["volume_total_m3"]
        totals["gross_kg"] += t["gross_total"]
        totals["net_kg"] += t["net_total"]
    totals["volume_m3"] = round(totals["volume_m3"], 4)
    totals["gross_kg"] = round(totals["gross_kg"], 2)
    totals["net_kg"] = round(totals["net_kg"], 2)
    errors = sum(1 for x in issues if x["severity"] == "error")
    warnings = sum(1 for x in issues if x["severity"] == "warning")
    return {"issues": issues, "totals": totals, "errors": errors, "warnings": warnings, "ok": errors == 0}


def expand_instances(rows):
    """Expand cargo lines into individual physical package instances."""
    instances = []
    for i, row in enumerate(rows):
        qty = max(1, _to_int(row.get("qty"), 1))
        base = str(row.get("pkg_no") or "").strip() or f"PKG-{i+1:03d}"
        attrs = normalize_attrs(row.get("attrs"))
        display_name = " ".join(p for p in [str(row.get("description") or "").strip(),
                                            str(row.get("model") or "").strip()] if p)
        for k in range(qty):
            pkg = base if qty == 1 else f"{base}-{k+1}"
            instances.append({
                "uid": f"{row.get('id')}#{k+1}",
                "line_id": row.get("id"),
                "index": k + 1,
                "pkg_no": pkg,
                "base_pkg": base,
                "name": display_name,
                "description": row.get("description") or "",
                "model": row.get("model") or "",
                "po": row.get("po") or "",
                "color": row.get("color") or PALETTE[i % len(PALETTE)],
                "length": _to_float(row.get("length"), 0.0),
                "width": _to_float(row.get("width"), 0.0),
                "height": _to_float(row.get("height"), 0.0),
                "weight": _to_float(row.get("gross_per"), 0.0),
                "net_weight": _to_float(row.get("net_per"), 0.0),
                "attrs": attrs,
                "line_qty": qty,
                "line_idx": i,
            })
    return instances


def group_key(row):
    po = str(row.get("po") or "").strip()
    return po if po else "__none__"


def sha_short(text):
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:8]


def new_project_skeleton(project_id, name="未命名项目"):
    ts = int(time.time() * 1000)
    return {
        "id": project_id,
        "name": name,
        "customer": "",
        "po": "",
        "notes": "",
        "created_at": ts,
        "updated_at": ts,
        "archived": False,
        "source_file": None,
        "parse_meta": {},
        "parse_notes": [],
        "raw_tables": [],
        "rows": [],
        "data_confirmed": False,
        "settings": {
            "dim_unit": "mm",
            "weight_unit": "kg",
            "tolerance_pct": DEFAULT_TOLERANCE_PCT,
            "grid_step": 10.0,
            "snap_enabled": True,
            "default_attrs": copy.deepcopy(DEFAULT_ATTRS),
        },
        "container_overrides": {},
        "selected_containers": ["20GP", "40GP", "40HQ"],
        "freight_costs": {},
        "objective": "min_containers",
        "plans": [],
        "active_plan_id": None,
        "auto_snapshot": None,
        "versions": [],
        "report_settings": {
            "language": "zh",
            "title": "",
            "subtitle": "",
            "logo_id": None,
            "show_logo": True,
            "logo_width_mm": 36.0,
            "logo_align": "right",
            "logo_margin_top_mm": 6.0,
            "logo_margin_right_mm": 8.0,
            "translate_desc": False,
            "dim_unit": "mm",
            "weight_unit": "kg",
        },
    }
