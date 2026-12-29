"""AI Container Loading Planner - Flask backend entry point."""
import copy
import io
import json
import os
import re
import socket
import threading
import time
import traceback
import urllib.parse
import webbrowser

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

from packing import ALGORITHM_NAME, ALGORITHM_VERSION, __version__
from packing.containers import (
    CONTAINER_IDS, all_containers, apply_override, cleanup_override, get_container,
    make_custom_container,
)
from packing.exporter import export_csv, export_xlsx
from packing.i18n import LANG_NAMES, LANGUAGES, T, format_issue, tr
from packing.model import (
    DEFAULT_ATTRS, PALETTE, expand_instances, new_id, new_project_skeleton, normalize_attrs,
    normalize_rows, validate_rows,
)
from packing.ocr import ocr_available
from packing.packer import (
    apply_acknowledgement, balance_container, diagnose_equipment, generate_plans,
    normalize_locked_bins, recompute_plan, strip_internal,
)
from packing.parser import parse_file
from packing.report import build_report_pdf
from packing import store
from packing.validator import validate_container

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
SAMPLE_DIR = os.path.join(ROOT, "sample_data")

app = Flask(__name__, static_folder=STATIC, static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024
app.config["JSON_AS_ASCII"] = False
app.json.ensure_ascii = False

ALLOWED_EXT = {".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".tsv", ".pdf"}
OBJECTIVES = ["min_containers", "min_cost", "max_util", "balanced", "easy"]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def jerr(message, code=400, **extra):
    payload = {"ok": False, "error": message}
    payload.update(extra)
    return jsonify(payload), code


def get_lang(default="zh"):
    lang = request.args.get("lang") or (request.get_json(silent=True) or {}).get("lang") or default
    return lang if lang in LANGUAGES else "zh"


def load_or_404(pid):
    p = store.load_project(pid)
    if not p:
        return None, jerr("project not found", 404)
    return p, None


def localize_issues(issues, lang):
    return [format_issue(x, lang) for x in (issues or [])]


def version_summary(plan):
    s = plan.get("summary") or {}
    return {
        "container_count": s.get("container_count"),
        "container_types": s.get("container_types") or [],
        "avg_utilization_pct": s.get("avg_utilization_pct"),
        "total_weight_kg": s.get("loaded_weight_kg"),
        "total_cost": s.get("total_cost"),
        "unloaded_count": s.get("unloaded_count"),
        "status": plan.get("status"),
        "objective": plan.get("objective"),
    }


def add_version(project, vtype, plan, label=None):
    v = {
        "id": new_id("ver"),
        "ts": int(time.time() * 1000),
        "type": vtype,
        "label": label or "",
        "summary": version_summary(plan),
        "plan": copy.deepcopy(plan),
    }
    versions = project.get("versions") or []
    versions.insert(0, v)
    project["versions"] = versions[:25]


def active_plan(project):
    for pl in project.get("plans") or []:
        if pl.get("id") == project.get("active_plan_id"):
            return pl
    plans = project.get("plans") or []
    return plans[0] if plans else None


def sanitize_settings(project, incoming):
    if not isinstance(incoming, dict):
        return
    st = project.setdefault("settings", {})
    for k in ("dim_unit", "weight_unit"):
        if k in incoming and incoming[k] in ("mm", "cm", "m", "in", "kg", "lb", "ton", "g"):
            st[k] = incoming[k]
    if "tolerance_pct" in incoming:
        try:
            st["tolerance_pct"] = max(0.0, min(50.0, float(incoming["tolerance_pct"])))
        except Exception:
            pass
    if "grid_step" in incoming:
        try:
            st["grid_step"] = max(0.1, min(1000.0, float(incoming["grid_step"])))
        except Exception:
            pass
    if "snap_enabled" in incoming:
        st["snap_enabled"] = bool(incoming["snap_enabled"])
    if "default_attrs" in incoming and isinstance(incoming["default_attrs"], dict):
        st["default_attrs"] = normalize_attrs(incoming["default_attrs"])


def sanitize_report_settings(project, incoming):
    if not isinstance(incoming, dict):
        return
    rs = project.setdefault("report_settings", {})
    if "language" in incoming and incoming["language"] in LANGUAGES:
        rs["language"] = incoming["language"]
    for k in ("title", "subtitle"):
        if k in incoming:
            rs[k] = re.sub(r"\s+", " ", str(incoming.get(k) or "")).strip()[:200]
    if "show_logo" in incoming:
        rs["show_logo"] = bool(incoming["show_logo"])
    if "logo_id" in incoming:
        rs["logo_id"] = incoming["logo_id"] or None
    if "logo_align" in incoming and incoming["logo_align"] in ("left", "center", "right"):
        rs["logo_align"] = incoming["logo_align"]
    for k, lo, hi in (("logo_width_mm", 10.0, 120.0), ("logo_margin_top_mm", 0.0, 60.0), ("logo_margin_right_mm", 0.0, 60.0)):
        if k in incoming:
            try:
                rs[k] = max(lo, min(hi, float(incoming[k])))
            except Exception:
                pass
    for k in ("translate_desc",):
        if k in incoming:
            rs[k] = bool(incoming[k])
    for k in ("dim_unit", "weight_unit"):
        if k in incoming and incoming[k] in ("mm", "cm", "m", "in", "kg", "lb", "ton", "g"):
            rs[k] = incoming[k]


def sanitize_freight(incoming, allowed=None):
    out = {}
    if not isinstance(incoming, dict):
        return out
    allowed_set = set(allowed) if allowed is not None else set(CONTAINER_IDS)
    for cid, v in incoming.items():
        if cid not in allowed_set:
            continue
        try:
            f = float(v)
            if f > 0:
                out[cid] = round(f, 2)
        except Exception:
            continue
    return out


def project_container_ids(project):
    ids = list(CONTAINER_IDS)
    for c in project.get("custom_containers") or []:
        cid = c.get("id")
        if cid and cid not in ids:
            ids.append(cid)
    return ids


def project_container_specs(project):
    overrides = project.get("container_overrides") or {}
    specs = all_containers(overrides)
    for c in project.get("custom_containers") or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        spec = apply_override(c, overrides.get(c["id"]))
        spec["custom"] = True
        specs.append(spec)
    return specs


def parse_opts_from_request():
    data = request.form if request.form else (request.get_json(silent=True) or {})
    opts = {}
    du = str(data.get("dim_unit") or "auto").lower()
    if du in ("mm", "cm", "m", "in"):
        opts["dim_unit"] = du
    wu = str(data.get("weight_unit") or "auto").lower()
    if wu in ("kg", "g", "lb", "ton"):
        opts["weight_unit"] = wu
    wb = str(data.get("weight_basis") or "auto").lower()
    if wb in ("line_total", "per_package"):
        opts["weight_basis"] = wb
    return opts


def _attach_default_logo(project):
    """Select the bundled company logo by default when a project has no logo configured."""
    rs = project.setdefault("report_settings", {})
    if rs.get("logo_id"):
        return
    lid = store.ensure_default_logo()
    if lid:
        rs["logo_id"] = lid
        rs.setdefault("show_logo", True)


def project_public(project):
    """Attach derived container specs for the frontend."""
    out = copy.deepcopy(project)
    specs = project_container_specs(project)
    out["container_specs"] = specs
    out["container_ids"] = [s["id"] for s in specs]
    out["unusable_types"] = project.get("unusable_types") or []
    rs = out.get("report_settings")
    if isinstance(rs, dict) and not rs.get("logo_id"):
        lid = store.ensure_default_logo()
        if lid:
            rs["logo_id"] = lid
    return out


# ---------------------------------------------------------------------------
# static
# ---------------------------------------------------------------------------

@app.after_request
def add_no_cache(resp):
    if request.path == "/" or request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.route("/favicon.ico")
def favicon():
    path = os.path.join(STATIC, "favicon.ico")
    if os.path.exists(path):
        return send_from_directory(STATIC, "favicon.ico")
    return ("", 204)


# ---------------------------------------------------------------------------
# bootstrap / projects
# ---------------------------------------------------------------------------

@app.route("/api/bootstrap", methods=["GET"])
def api_bootstrap():
    return jsonify({
        "ok": True,
        "version": __version__,
        "algorithm": {"name": ALGORITHM_NAME, "version": ALGORITHM_VERSION},
        "containers": all_containers(),
        "container_ids": CONTAINER_IDS,
        "palette": PALETTE,
        "objectives": OBJECTIVES,
        "languages": LANGUAGES,
        "lang_names": LANG_NAMES,
        "default_attrs": DEFAULT_ATTRS,
        "sample_available": os.path.exists(os.path.join(SAMPLE_DIR, "sample_packing_list.xlsx")),
        "ocr_available": ocr_available(),
        "max_upload_mb": 30,
        "faces": ["top", "bottom", "front", "back", "left", "right", "any"],
    })


@app.route("/api/i18n/<lang>", methods=["GET"])
def api_i18n(lang):
    if lang not in LANGUAGES:
        lang = "zh"
    return jsonify({"ok": True, "lang": lang, "messages": {k: tr(lang, k) for k in T}})


@app.route("/api/projects", methods=["GET"])
def api_projects_list():
    include_archived = request.args.get("archived", "1") != "0"
    return jsonify({"ok": True, "projects": store.list_projects(include_archived=include_archived)})


def _create_project_from_file(file_storage, form, name=None, customer=None, po=None, notes=None, opts=None):
    filename = file_storage.filename or "upload.xlsx"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return None, jerr("unsupported_file", 400, ext=ext)
    pid = store.new_project_id()
    pdir = store.project_dir(pid)
    os.makedirs(pdir, exist_ok=True)
    stored_name = "source" + ext
    path = os.path.join(pdir, stored_name)
    file_storage.save(path)
    size = os.path.getsize(path)
    project = new_project_skeleton(pid, name or os.path.splitext(os.path.basename(filename))[0] or "未命名项目")
    project["customer"] = (customer or form.get("customer") or "").strip()
    project["po"] = (po or form.get("po") or "").strip()
    project["notes"] = (notes or form.get("notes") or "").strip()
    _attach_default_logo(project)
    project["source_file"] = {
        "name": os.path.basename(filename), "stored_name": stored_name, "ext": ext, "size": size,
        "imported_at": int(time.time() * 1000), "options": opts or {},
    }
    try:
        parsed = parse_file(path, filename, opts or {}, project["settings"]["default_attrs"])
    except Exception as e:
        traceback.print_exc()
        store.delete_project(pid)
        return None, jerr("parse_failed: " + str(e)[:200], 500)
    project["rows"] = parsed["rows"]
    project["parse_meta"] = parsed["meta"]
    project["parse_notes"] = parsed["notes"]
    if not project["name"] or project["name"] == "未命名项目":
        project["name"] = parsed.get("name_hint") or "未命名项目"
    if not project["po"]:
        project["po"] = parsed.get("po_hint") or ""
    store.save_project(project)
    return project, None


@app.route("/api/projects", methods=["POST"])
def api_projects_create():
    # sample project (JSON) or upload (multipart)
    if request.is_json:
        data = request.get_json(silent=True) or {}
        if data.get("sample"):
            sample_path = os.path.join(SAMPLE_DIR, "sample_packing_list.xlsx")
            if not os.path.exists(sample_path):
                return jerr("sample file not available", 404)
            pid = store.new_project_id()
            pdir = store.project_dir(pid)
            os.makedirs(pdir, exist_ok=True)
            stored = "source.xlsx"
            with open(sample_path, "rb") as f:
                content = f.read()
            with open(os.path.join(pdir, stored), "wb") as f:
                f.write(content)
            project = new_project_skeleton(pid, tr(get_lang(), "sample_project_name"))
            project["customer"] = "Demo Export Co., Ltd."
            _attach_default_logo(project)
            project["source_file"] = {"name": "sample_packing_list.xlsx", "stored_name": stored, "ext": ".xlsx",
                                      "size": len(content), "imported_at": int(time.time() * 1000), "options": {}}
            parsed = parse_file(os.path.join(pdir, stored), "sample_packing_list.xlsx", {}, project["settings"]["default_attrs"])
            project["rows"] = parsed["rows"]
            project["parse_meta"] = parsed["meta"]
            project["parse_notes"] = parsed["notes"]
            project["po"] = parsed.get("po_hint") or "PO 24402 + PO 24478"
            val = validate_rows(project["rows"], project["settings"]["tolerance_pct"])
            project["data_confirmed"] = val["errors"] == 0
            store.save_project(project)
            return jsonify({"ok": True, "project": project_public(project)})
        return jerr("file is required", 400)
    if "file" not in request.files:
        return jerr("file is required", 400)
    fs = request.files["file"]
    if not fs or not fs.filename:
        return jerr("file is required", 400)
    opts = parse_opts_from_request()
    project, err = _create_project_from_file(
        fs, request.form, name=request.form.get("name"), customer=request.form.get("customer"),
        po=request.form.get("po"), notes=request.form.get("notes"), opts=opts)
    if err:
        return err
    return jsonify({"ok": True, "project": project_public(project)})


@app.route("/api/projects/<pid>", methods=["GET"])
def api_project_get(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    return jsonify({"ok": True, "project": project_public(p)})


@app.route("/api/projects/<pid>", methods=["PUT"])
def api_project_update(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jerr("invalid json", 400)
    valid_ids = set(project_container_ids(p))
    changed_rows = False
    if "rows" in body and isinstance(body["rows"], list):
        p["rows"] = normalize_rows(body["rows"])
        changed_rows = True
    for k in ("name", "customer", "po", "notes"):
        if k in body:
            p[k] = str(body[k] or "")[:500]
    if "archived" in body:
        p["archived"] = bool(body["archived"])
    if "selected_containers" in body and isinstance(body["selected_containers"], list):
        sel = [c for c in body["selected_containers"] if c in valid_ids]
        p["selected_containers"] = sel or p.get("selected_containers") or ["40HQ"]
    if "objective" in body and body["objective"] in OBJECTIVES:
        p["objective"] = body["objective"]
    if "freight_costs" in body:
        p["freight_costs"] = sanitize_freight(body["freight_costs"], valid_ids)
    overrides_changed = False
    if "container_overrides" in body and isinstance(body["container_overrides"], dict):
        ov = {}
        for cid, val in body["container_overrides"].items():
            if cid in valid_ids and isinstance(val, dict):
                cleaned = cleanup_override(val)
                if cleaned:
                    ov[cid] = cleaned
        if ov != (p.get("container_overrides") or {}):
            overrides_changed = True
        p["container_overrides"] = ov
    if changed_rows or overrides_changed:
        p["plans"] = []
        p["active_plan_id"] = None
        p["auto_snapshot"] = None
        p["unusable_types"] = []
    if "settings" in body:
        sanitize_settings(p, body["settings"])
    if "report_settings" in body:
        sanitize_report_settings(p, body["report_settings"])
    if changed_rows and "data_confirmed" not in body:
        p["data_confirmed"] = False
    if "data_confirmed" in body:
        if body["data_confirmed"]:
            val = validate_rows(p.get("rows") or [], (p.get("settings") or {}).get("tolerance_pct", 5.0))
            if val["errors"] > 0:
                return jerr("data_errors", 400, validation=val)
            p["data_confirmed"] = True
        else:
            p["data_confirmed"] = False
    if "active_plan_id" in body:
        if any(pl.get("id") == body["active_plan_id"] for pl in (p.get("plans") or [])):
            p["active_plan_id"] = body["active_plan_id"]
    store.save_project(p)
    return jsonify({"ok": True, "project": project_public(p)})


@app.route("/api/projects/<pid>/custom-containers", methods=["POST"])
def api_custom_container_create(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    try:
        spec = make_custom_container(body)
    except Exception as e:
        return jerr("invalid_container: " + str(e)[:200], 400)
    existing_ids = set(project_container_ids(p))
    cid = spec["id"]
    while cid in existing_ids:
        cid = "custom_" + os.urandom(4).hex()
    spec["id"] = cid
    p.setdefault("custom_containers", []).append(spec)
    sel = list(p.get("selected_containers") or ["40HQ"])
    if cid not in sel:
        sel.append(cid)
    p["selected_containers"] = sel
    store.save_project(p)
    return jsonify({"ok": True, "container": spec, "project": project_public(p)})


@app.route("/api/projects/<pid>/custom-containers/<cid>", methods=["PUT", "DELETE"])
def api_custom_container_modify(pid, cid):
    p, err = load_or_404(pid)
    if err:
        return err
    customs = p.get("custom_containers") or []
    target = None
    for c in customs:
        if c.get("id") == cid:
            target = c
            break
    if target is None:
        return jerr("container not found", 404)
    if request.method == "DELETE":
        p["custom_containers"] = [c for c in customs if c.get("id") != cid]
        p["selected_containers"] = [c for c in (p.get("selected_containers") or []) if c != cid] or ["40HQ"]
        ov = p.get("container_overrides") or {}
        ov.pop(cid, None)
        p["container_overrides"] = ov
        fc = p.get("freight_costs") or {}
        fc.pop(cid, None)
        p["freight_costs"] = fc
        p["plans"] = []
        p["active_plan_id"] = None
        p["auto_snapshot"] = None
        p["unusable_types"] = []
        store.save_project(p)
        return jsonify({"ok": True, "project": project_public(p)})
    body = request.get_json(silent=True) or {}
    merged = dict(target)
    merged.update(body if isinstance(body, dict) else {})
    try:
        updated = make_custom_container(merged, type_id=cid)
    except Exception as e:
        return jerr("invalid_container: " + str(e)[:200], 400)
    for i, c in enumerate(customs):
        if c.get("id") == cid:
            customs[i] = updated
            break
    p["custom_containers"] = customs
    ov = p.get("container_overrides") or {}
    ov.pop(cid, None)
    p["container_overrides"] = ov
    p["plans"] = []
    p["active_plan_id"] = None
    p["auto_snapshot"] = None
    p["unusable_types"] = []
    store.save_project(p)
    return jsonify({"ok": True, "container": updated, "project": project_public(p)})


@app.route("/api/projects/<pid>", methods=["DELETE"])
def api_project_delete(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    store.delete_project(pid)
    return jsonify({"ok": True})


@app.route("/api/projects/<pid>/duplicate", methods=["POST"])
def api_project_duplicate(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    dst = store.duplicate_project(pid)
    if not dst:
        return jerr("duplicate failed", 500)
    return jsonify({"ok": True, "project": project_public(dst)})


@app.route("/api/projects/<pid>/archive", methods=["POST"])
def api_project_archive(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    archived = bool(body.get("archived", not p.get("archived")))
    p = store.set_archived(pid, archived)
    return jsonify({"ok": True, "archived": archived, "project": project_public(p)})


@app.route("/api/projects/<pid>/import", methods=["POST"])
def api_project_import(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    if "file" not in request.files:
        return jerr("file is required", 400)
    fs = request.files["file"]
    filename = fs.filename or "upload.xlsx"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return jerr("unsupported_file", 400, ext=ext)
    pdir = store.project_dir(pid)
    os.makedirs(pdir, exist_ok=True)
    # remove old source files
    sf = p.get("source_file") or {}
    if sf.get("stored_name"):
        try:
            os.remove(os.path.join(pdir, sf["stored_name"]))
        except Exception:
            pass
    stored_name = "source" + ext
    path = os.path.join(pdir, stored_name)
    fs.save(path)
    opts = parse_opts_from_request()
    parsed = parse_file(path, filename, opts, (p.get("settings") or {}).get("default_attrs") or DEFAULT_ATTRS)
    p["source_file"] = {"name": os.path.basename(filename), "stored_name": stored_name, "ext": ext,
                        "size": os.path.getsize(path), "imported_at": int(time.time() * 1000), "options": opts}
    p["rows"] = parsed["rows"]
    p["parse_meta"] = parsed["meta"]
    p["parse_notes"] = parsed["notes"]
    if parsed.get("po_hint"):
        p["po"] = parsed["po_hint"]
    if not p.get("name"):
        p["name"] = parsed.get("name_hint") or p.get("name")
    p["data_confirmed"] = False
    p["plans"] = []
    p["active_plan_id"] = None
    p["auto_snapshot"] = None
    store.save_project(p)
    return jsonify({"ok": True, "project": project_public(p)})


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

@app.route("/api/projects/<pid>/validate-items", methods=["POST"])
def api_validate_items(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    rows = normalize_rows(body["rows"]) if "rows" in body and isinstance(body["rows"], list) else (p.get("rows") or [])
    tol = (p.get("settings") or {}).get("tolerance_pct", 5.0)
    try:
        if "tolerance_pct" in body:
            tol = float(body["tolerance_pct"])
    except Exception:
        pass
    val = validate_rows(rows, tol)
    messages = localize_issues(val["issues"], lang)
    for iss, msg in zip(val["issues"], messages):
        iss["message"] = msg
    return jsonify({"ok": True, "validation": val, "parse_notes": p.get("parse_notes") or [],
                    "note_messages": localize_issues(p.get("parse_notes") or [], lang)})


# ---------------------------------------------------------------------------
# optimize / manual adjustments / versions
# ---------------------------------------------------------------------------

@app.route("/api/projects/<pid>/optimize", methods=["POST"])
def api_optimize(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    rows = normalize_rows(p.get("rows") or [])
    tol = (p.get("settings") or {}).get("tolerance_pct", 5.0)
    val = validate_rows(rows, tol)
    if val["errors"] > 0:
        return jerr("data_errors", 400, validation=val)
    if not p.get("data_confirmed") and not body.get("ignore_unconfirmed"):
        return jerr("not_confirmed", 409)
    items = expand_instances(rows)
    if not items:
        return jerr("no_cargo", 400)
    all_specs = project_container_specs(p)
    specs = {s["id"]: s for s in all_specs}
    selected = body.get("container_types") or p.get("selected_containers") or ["40HQ"]
    selected = [c for c in selected if c in specs]
    if not selected:
        return jerr("no_equipment", 400)
    objective = body.get("objective") or p.get("objective") or "min_containers"
    if objective not in OBJECTIVES:
        objective = "min_containers"
    freight = sanitize_freight(body.get("freight_costs", p.get("freight_costs") or {}), specs.keys())
    locked_bins = normalize_locked_bins(body.get("locked") or [], specs) if body.get("locked") else []
    try:
        tl = float(body.get("time_limit") or 7.0)
        tl = max(1.0, min(30.0, tl))
    except Exception:
        tl = 7.0
    t0 = time.time()
    collect = {"usable_types": set()}
    plans = generate_plans(items, specs, selected, objective, freight, locked_bins, time_limit=tl,
                           max_variants=6, collect=collect)
    diags = diagnose_equipment(items, specs, selected, collect.get("usable_types"))
    if not plans:
        p["plans"] = []
        p["active_plan_id"] = None
        p["auto_snapshot"] = None
        p["unusable_types"] = diags
        store.save_project(p)
        return jerr("no_plan", 422, unusable_types=diags)
    p["selected_containers"] = selected
    p["objective"] = objective
    p["freight_costs"] = freight
    p["plans"] = plans
    p["unusable_types"] = diags
    active = plans[0]
    active["recommended"] = True
    p["active_plan_id"] = active["id"]
    p["auto_snapshot"] = copy.deepcopy(active)
    add_version(p, "auto", active)
    store.save_project(p)
    for pl in plans:
        pl["issue_messages_plan"] = localize_issues(pl.get("issues") or [], lang)
        for c in pl.get("containers") or []:
            for iss, msg in zip(c.get("issues") or [], localize_issues(c.get("issues") or [], lang)):
                iss["message"] = msg
            for u in []:
                pass
    for u in plans[0].get("unloaded") or []:
        u["message"] = format_issue({"code": u.get("reason"), "params": u.get("reason_params") or {"pkg": u.get("pkg_no")}}, lang)
    return jsonify({"ok": True, "plans": plans, "active_plan_id": active["id"], "project": project_public(p),
                    "elapsed_s": round(time.time() - t0, 2), "locked_bins_used": len(locked_bins)})


def _find_plan(project, plan_id=None):
    pid = plan_id or project.get("active_plan_id")
    for pl in project.get("plans") or []:
        if pl.get("id") == pid:
            return pl
    plans = project.get("plans") or []
    return plans[0] if plans else None


@app.route("/api/projects/<pid>/select-plan", methods=["POST"])
def api_select_plan(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    p["active_plan_id"] = plan["id"]
    p["auto_snapshot"] = copy.deepcopy(plan)
    store.save_project(p)
    return jsonify({"ok": True, "active_plan_id": plan["id"], "project": project_public(p)})


@app.route("/api/projects/<pid>/validate", methods=["POST"])
def api_validate_layout(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    try:
        idx = int(body.get("container_index", 0))
    except Exception:
        idx = 0
    containers = plan.get("containers") or []
    if idx < 0 or idx >= len(containers):
        return jerr("container_index out of range", 400)
    c = containers[idx]
    spec = c.get("spec") or get_container(c.get("container_type"), p.get("container_overrides") or {})
    placements = body.get("placements")
    if placements is None:
        placements = c.get("placements") or []
    res = validate_container(spec, placements)
    msgs = localize_issues(res["issues"], lang)
    for iss, msg in zip(res["issues"], msgs):
        iss["message"] = msg
    res["issue_messages"] = msgs
    return jsonify({"ok": True, "result": res})


@app.route("/api/projects/<pid>/plan", methods=["PUT"])
def api_plan_update(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    containers = plan.get("containers") or []
    upd = body.get("containers")
    if isinstance(upd, list):
        for u in upd:
            if not isinstance(u, dict):
                continue
            try:
                idx = int(u.get("index"))
            except Exception:
                continue
            if idx < 0 or idx >= len(containers):
                continue
            pls = u.get("placements")
            if isinstance(pls, list):
                containers[idx]["placements"] = [strip_internal(x) for x in pls if isinstance(x, dict)]
    if "container_index" in body and isinstance(body.get("placements"), list):
        try:
            idx = int(body["container_index"])
            if 0 <= idx < len(containers):
                containers[idx]["placements"] = [strip_internal(x) for x in body["placements"] if isinstance(x, dict)]
        except Exception:
            pass
    recompute_plan(plan, p.get("freight_costs") or {})
    for c in containers:
        msgs = localize_issues(c.get("issues") or [], lang)
        for iss, msg in zip(c.get("issues") or [], msgs):
            iss["message"] = msg
    if body.get("save_version"):
        add_version(p, "manual", plan, label=body.get("label"))
    p["active_plan_id"] = plan["id"]
    store.save_project(p)
    return jsonify({"ok": True, "plan": plan, "project": project_public(p)})


@app.route("/api/projects/<pid>/balance", methods=["POST"])
def api_balance_container(pid):
    """Attempt to automatically reduce CG deviation of one container within all constraints."""
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    try:
        ci = int(body.get("container_index"))
    except Exception:
        return jerr("container_index invalid", 400)
    try:
        tl = float(body.get("time_limit") or 1.5)
        tl = max(0.4, min(5.0, tl))
    except Exception:
        tl = 1.5
    result = balance_container(plan, ci, time_limit=tl, freight=p.get("freight_costs") or {})
    if result is None:
        return jerr("container_index out of range", 400)
    for c in plan.get("containers") or []:
        msgs = localize_issues(c.get("issues") or [], lang)
        for iss, msg in zip(c.get("issues") or [], msgs):
            iss["message"] = msg
    if result.get("applied"):
        p["active_plan_id"] = plan["id"]
        store.save_project(p)
    return jsonify({"ok": True, "result": result, "plan": plan, "project": project_public(p)})


@app.route("/api/projects/<pid>/acknowledge", methods=["POST"])
def api_acknowledge(pid):
    """Manually confirm (or revoke confirmation of) warning-only validation results."""
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    confirm = body.get("confirmed", True) is not False
    ci = body.get("container_index")
    if ci is not None:
        try:
            ci = int(ci)
        except Exception:
            return jerr("container_index invalid", 400)
    if not apply_acknowledgement(plan, ci, confirm):
        return jerr("not_confirmable", 400)
    for c in plan.get("containers") or []:
        msgs = localize_issues(c.get("issues") or [], lang)
        for iss, msg in zip(c.get("issues") or [], msgs):
            iss["message"] = msg
    if body.get("save_version"):
        add_version(p, "manual", plan, label=body.get("label"))
    p["active_plan_id"] = plan["id"]
    store.save_project(p)
    return jsonify({"ok": True, "plan": plan, "project": project_public(p)})


@app.route("/api/projects/<pid>/reset-auto", methods=["POST"])
def api_reset_auto(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    lang = get_lang()
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    snap = p.get("auto_snapshot")
    if not snap or not snap.get("containers"):
        return jerr("no_auto_snapshot", 404)
    if len(snap.get("containers") or []) != len(plan.get("containers") or []):
        return jerr("no_auto_snapshot", 404)
    for i, c in enumerate(plan["containers"]):
        sc = snap["containers"][i]
        if sc.get("container_type") == c.get("container_type"):
            c["placements"] = copy.deepcopy(sc.get("placements") or [])
    recompute_plan(plan, p.get("freight_costs") or {})
    for c in plan["containers"]:
        for iss, msg in zip(c.get("issues") or [], localize_issues(c.get("issues") or [], lang)):
            iss["message"] = msg
    add_version(p, "manual", plan, label="reset")
    store.save_project(p)
    return jsonify({"ok": True, "plan": plan, "project": project_public(p)})


@app.route("/api/projects/<pid>/versions", methods=["POST"])
def api_version_create(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    plan = _find_plan(p, body.get("plan_id"))
    if not plan:
        return jerr("plan not found", 404)
    add_version(p, "manual", plan, label=body.get("label") or "")
    store.save_project(p)
    return jsonify({"ok": True, "versions": p.get("versions") or []})


@app.route("/api/projects/<pid>/versions/<vid>/restore", methods=["POST"])
def api_version_restore(pid, vid):
    p, err = load_or_404(pid)
    if err:
        return err
    lang = get_lang()
    ver = None
    for v in p.get("versions") or []:
        if v.get("id") == vid:
            ver = v
            break
    if not ver:
        return jerr("version not found", 404)
    plan = copy.deepcopy(ver.get("plan") or {})
    if not plan or not plan.get("containers"):
        return jerr("invalid version", 400)
    plan["id"] = new_id("plan")
    plan["restored_from"] = vid
    plan["created_at"] = int(time.time() * 1000)
    plan["auto"] = False
    recompute_plan(plan, p.get("freight_costs") or {})
    for c in plan.get("containers") or []:
        for iss, msg in zip(c.get("issues") or [], localize_issues(c.get("issues") or [], lang)):
            iss["message"] = msg
    plans = [pl for pl in (p.get("plans") or []) if pl.get("id") != p.get("active_plan_id")]
    plans.insert(0, plan)
    p["plans"] = plans[:8]
    p["active_plan_id"] = plan["id"]
    p["auto_snapshot"] = copy.deepcopy(plan)
    store.save_project(p)
    return jsonify({"ok": True, "plan": plan, "project": project_public(p)})


# ---------------------------------------------------------------------------
# report / export
# ---------------------------------------------------------------------------

@app.route("/api/projects/<pid>/pdf", methods=["GET"])
def api_pdf(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    lang = request.args.get("lang")
    rs = p.get("report_settings") or {}
    if lang not in LANGUAGES:
        lang = rs.get("language") if rs.get("language") in LANGUAGES else "zh"
    plan = _find_plan(p, request.args.get("plan_id"))
    if not plan or not plan.get("containers"):
        return jerr("no_plan", 404)
    logo = None
    logo_id = rs.get("logo_id")
    if not logo_id and rs.get("show_logo", True):
        logo_id = store.ensure_default_logo()
    if rs.get("show_logo", True) and logo_id:
        lg = store.get_logo(logo_id)
        if lg:
            logo = {"path": lg["path"], "kind": lg.get("kind"), "name": lg.get("name")}
    try:
        pdf = build_report_pdf(p, plan, lang=lang, logo=logo)
    except Exception as e:
        traceback.print_exc()
        return jerr("pdf_failed: " + str(e)[:300], 500)
    download = request.args.get("download") == "1"
    disp = "attachment" if download else "inline"
    fn = f"loading_plan_{pid}_{lang}.pdf"
    resp = Response(pdf, mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'{disp}; filename="{fn}"'
    resp.headers["Content-Length"] = str(len(pdf))
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/projects/<pid>/export.xlsx", methods=["GET"])
def api_export_xlsx(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    lang = get_lang()
    plan = _find_plan(p, request.args.get("plan_id"))
    if not plan:
        return jerr("no_plan", 404)
    try:
        data = export_xlsx(p, plan, lang)
    except Exception as e:
        traceback.print_exc()
        return jerr("export_failed: " + str(e)[:200], 500)
    fn = f"loading_plan_{pid}_{lang}.xlsx"
    resp = Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp.headers["Content-Disposition"] = f'attachment; filename="{fn}"'
    return resp


@app.route("/api/projects/<pid>/export.csv", methods=["GET"])
def api_export_csv(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    lang = get_lang()
    plan = _find_plan(p, request.args.get("plan_id"))
    if not plan:
        return jerr("no_plan", 404)
    data = export_csv(p, plan, lang)
    fn = f"loading_plan_{pid}_{lang}.csv"
    resp = Response(data, mimetype="text/csv; charset=utf-8")
    resp.headers["Content-Disposition"] = f'attachment; filename="{fn}"'
    return resp


# ---------------------------------------------------------------------------
# logos
# ---------------------------------------------------------------------------

@app.route("/api/logos", methods=["GET"])
def api_logos_list():
    return jsonify({"ok": True, "logos": store.list_logos()})


@app.route("/api/logos", methods=["POST"])
def api_logos_upload():
    if "file" not in request.files:
        return jerr("file is required", 400)
    fs = request.files["file"]
    try:
        data = fs.read()
        lg = store.save_logo(fs.filename or "logo", data, name=request.form.get("name"))
    except Exception as e:
        return jerr(str(e), 400)
    return jsonify({"ok": True, "logo": lg})


@app.route("/api/logos/<lid>/file", methods=["GET"])
def api_logo_file(lid):
    lg = store.get_logo(lid)
    if not lg:
        return ("", 404)
    return send_file(lg["path"])


@app.route("/api/logos/<lid>", methods=["DELETE"])
def api_logo_delete(lid):
    ok = store.delete_logo(lid)
    if not ok:
        return jerr("logo not found", 404)
    # clear references in projects
    try:
        for pr in store.list_projects(include_archived=True):
            p = store.load_project(pr["id"])
            if p and (p.get("report_settings") or {}).get("logo_id") == lid:
                p["report_settings"]["logo_id"] = None
                store.save_project(p)
    except Exception:
        pass
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# rule-based insights (explainable planning assistant)
# ---------------------------------------------------------------------------

@app.route("/api/projects/<pid>/insights", methods=["GET"])
def api_insights(pid):
    p, err = load_or_404(pid)
    if err:
        return err
    lang = get_lang()
    rows = p.get("rows") or []
    val = validate_rows(rows, (p.get("settings") or {}).get("tolerance_pct", 5.0))
    totals = val["totals"]
    tips = []
    overrides = p.get("container_overrides") or {}
    specs = [get_container(c, overrides) for c in (p.get("selected_containers") or ["40GP", "40HQ"])]
    if rows:
        best_lines = []
        for sp in specs:
            eff = (float(sp.get("payload") or 0))
            mg = float(sp.get("max_gross") or 0)
            tare = float(sp.get("tare") or 0)
            if mg > 0 and tare > 0:
                eff = min(eff, mg - tare) if eff > 0 else mg - tare
            util = totals["volume_m3"] / max(float(sp.get("volume_ref") or 1), 1e-6) * 100
            best_lines.append((sp["id"], util, eff))
        if best_lines:
            sp = specs[0]
            msg = tr(lang, "insight_volume", volume=f"{totals['volume_m3']:.2f}", ref=f"{sp.get('volume_ref', 0):.1f}", util=f"{best_lines[0][1]:.0f}")
            tips.append({"type": "info", "text": msg})
        for sp in specs:
            eff_limit = None
            try:
                tot = float(sp.get("payload") or 0)
                mg = float(sp.get("max_gross") or 0)
                tare = float(sp.get("tare") or 0)
                lims = []
                if tot > 0:
                    lims.append(tot)
                if mg > 0 and tare > 0:
                    lims.append(mg - tare)
                eff_limit = min(lims) if lims else None
            except Exception:
                eff_limit = None
            if eff_limit is not None and totals["gross_kg"] > eff_limit:
                tips.append({"type": "warning", "text": tr(lang, "insight_overweight", ctype=sp["id"], weight=f"{totals['gross_kg']:.0f}", limit=f"{eff_limit:.0f}")})
                break
        # non-stackable default tip
        nonstack = sum(1 for r in rows if not (r.get("attrs") or {}).get("allow_on_top"))
        if nonstack == len(rows):
            tips.append({"type": "info", "text": tr(lang, "insight_stack_tip")})
        if any(r.get("cbm_original") is None for r in rows):
            tips.append({"type": "info", "text": tr(lang, "insight_cbm_note")})
        heavy = [r for r in rows if float(r.get("gross_per") or 0) > 0.3 * max([float(x.get("gross_per") or 0) for x in rows] or [1])]
        if len(heavy) < len(rows):
            tips.append({"type": "info", "text": tr(lang, "insight_heavy_tip")})
    plan = active_plan(p)
    if plan:
        for c in plan.get("containers") or []:
            for iss in c.get("issues") or []:
                if iss.get("severity") in ("error", "warning"):
                    tips.append({"type": "warning", "text": format_issue(iss, lang), "container": c.get("id")})
    if val["errors"] > 0:
        tips.insert(0, {"type": "error", "text": tr(lang, "insight_data_errors", n=val["errors"])})
    return jsonify({"ok": True, "insights": tips, "engine": "rule-based-assistant", "llm_used": False})


# ---------------------------------------------------------------------------
# error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(413)
def err_413(e):
    return jerr("file too large (max 30 MB)", 413)


@app.errorhandler(404)
def err_404(e):
    if request.path.startswith("/api/"):
        return jerr("not found", 404)
    return send_from_directory(STATIC, "index.html")


@app.errorhandler(Exception)
def err_500(e):
    traceback.print_exc()
    if request.path.startswith("/api/"):
        return jerr("server_error: " + str(e)[:300], 500)
    return ("Internal Server Error", 500)


def _find_port(preferred=5000):
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def main():
    from packing.samplegen import ensure_sample_files
    try:
        ensure_sample_files()
    except Exception:
        traceback.print_exc()
    store.cleanup_old_uploads()
    port = int(os.environ.get("CLP_PORT") or 0) or _find_port(5000)
    host = "127.0.0.1"
    url = f"http://{host}:{port}/"
    print("=" * 64)
    print(" AI Container Loading Planner  |  AI 智能集装箱装箱规划软件")
    print(f" Open in browser: {url}")
    print("=" * 64)
    if not os.environ.get("CLP_NO_BROWSER") and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
