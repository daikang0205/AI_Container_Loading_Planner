"""File-based persistence for projects, uploads and company logos."""
import copy
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resolve_data_dir():
    """Writable data directory: next to the executable in frozen/desktop mode (portable),
    falling back to %LOCALAPPDATA% when the application folder is read-only."""
    exe_dir = os.environ.get("CLP_EXE_DIR")
    if getattr(sys, "frozen", False) or exe_dir:
        base = exe_dir or os.path.dirname(os.path.abspath(sys.executable))
        candidate = os.path.join(base, "data")
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".write_probe")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            return candidate
        except Exception:
            fallback = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                                    "AI Container Loading Planner", "data")
            try:
                os.makedirs(fallback, exist_ok=True)
            except Exception:
                pass
            return fallback
    return os.path.join(ROOT, "data")


DATA_DIR = _resolve_data_dir()
PROJECTS_DIR = os.path.join(DATA_DIR, "projects")
LOGOS_DIR = os.path.join(DATA_DIR, "logos")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
LOGOS_DB = os.path.join(LOGOS_DIR, "logos.json")

for _d in (DATA_DIR, PROJECTS_DIR, LOGOS_DIR, UPLOAD_DIR):
    os.makedirs(_d, exist_ok=True)


_STORE_LOCK = threading.RLock()


def _atomic_write_json(path, data):
    """Write JSON atomically. A process-wide lock + unique temp file + retries avoid Windows
    PermissionError when concurrent API requests read/replace the same project file."""
    with _STORE_LOCK:
        tmp = f"{path}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            last_err = None
            for attempt in range(15):
                try:
                    os.replace(tmp, path)
                    return
                except PermissionError as e:
                    last_err = e
                    time.sleep(0.03 * (attempt + 1))
            raise last_err if last_err else RuntimeError("atomic write failed")
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass


def _read_json(path, default=None):
    with _STORE_LOCK:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

def project_dir(pid):
    return os.path.join(PROJECTS_DIR, pid)


def project_path(pid):
    return os.path.join(project_dir(pid), "project.json")


def project_exists(pid):
    return os.path.exists(project_path(pid))


def new_project_id():
    return "prj_" + uuid.uuid4().hex[:10]


def save_project(project):
    pid = project["id"]
    os.makedirs(project_dir(pid), exist_ok=True)
    project["updated_at"] = int(time.time() * 1000)
    _atomic_write_json(project_path(pid), project)
    return project


def load_project(pid):
    p = _read_json(project_path(pid), None)
    if p is not None:
        return p
    # fallback: search (in case id differs)
    for name in os.listdir(PROJECTS_DIR):
        pth = os.path.join(PROJECTS_DIR, name, "project.json")
        if os.path.exists(pth):
            d = _read_json(pth, None)
            if d and d.get("id") == pid:
                return d
    return None


def list_projects(include_archived=True):
    out = []
    if not os.path.isdir(PROJECTS_DIR):
        return out
    for name in os.listdir(PROJECTS_DIR):
        pth = os.path.join(PROJECTS_DIR, name, "project.json")
        if not os.path.exists(pth):
            continue
        p = _read_json(pth, None)
        if not p:
            continue
        if not include_archived and p.get("archived"):
            continue
        plan = None
        for pl in p.get("plans") or []:
            if pl.get("id") == p.get("active_plan_id"):
                plan = pl
                break
        if plan is None and p.get("plans"):
            plan = p["plans"][0]
        summary = (plan or {}).get("summary") or {}
        out.append({
            "id": p.get("id"),
            "name": p.get("name") or "未命名项目",
            "customer": p.get("customer") or "",
            "po": p.get("po") or "",
            "notes": p.get("notes") or "",
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
            "archived": bool(p.get("archived")),
            "rows_count": len(p.get("rows") or []),
            "packages": sum(int(r.get("qty") or 0) for r in (p.get("rows") or [])),
            "data_confirmed": bool(p.get("data_confirmed")),
            "has_plan": plan is not None,
            "plan_status": (plan or {}).get("status"),
            "container_count": summary.get("container_count"),
            "utilization_pct": summary.get("avg_utilization_pct"),
            "source_type": (p.get("parse_meta") or {}).get("source_type"),
            "source_file": (p.get("source_file") or {}).get("name"),
            "version_count": len(p.get("versions") or []),
        })
    out.sort(key=lambda x: x.get("updated_at") or 0, reverse=True)
    return out


def delete_project(pid):
    d = project_dir(pid)
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)


def duplicate_project(pid, new_id=None):
    src = load_project(pid)
    if not src:
        return None
    pid2 = new_id or new_project_id()
    dst = copy.deepcopy(src)
    dst["id"] = pid2
    dst["name"] = (src.get("name") or "") + " (copy)"
    dst["created_at"] = int(time.time() * 1000)
    dst["updated_at"] = dst["created_at"]
    os.makedirs(project_dir(pid2), exist_ok=True)
    # copy source file & report assets
    sf = src.get("source_file") or {}
    if sf.get("stored_name"):
        sp = os.path.join(project_dir(pid), sf["stored_name"])
        if os.path.exists(sp):
            shutil.copy2(sp, os.path.join(project_dir(pid2), sf["stored_name"]))
    save_project(dst)
    return dst


def set_archived(pid, archived):
    p = load_project(pid)
    if not p:
        return None
    p["archived"] = bool(archived)
    return save_project(p)


# ---------------------------------------------------------------------------
# Logos
# ---------------------------------------------------------------------------

def _load_logos():
    data = _read_json(LOGOS_DB, None)
    if not isinstance(data, list):
        data = []
    return data


def _save_logos(data):
    _atomic_write_json(LOGOS_DB, data)


ALLOWED_LOGO_EXT = {"png", "jpg", "jpeg", "svg"}

DEFAULT_LOGO_ASSET = os.path.join(ROOT, "assets", "company_logo.jpg")
_DEFAULT_LOGO_MARKER = os.path.join(LOGOS_DIR, ".default_logo_seeded")


def _read_default_logo_bytes():
    candidates = [DEFAULT_LOGO_ASSET, os.path.join(ROOT, "测试文档", "公司logo.jpg")]
    for path in candidates:
        try:
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    data = f.read()
                if data:
                    return data
        except Exception:
            continue
    return None


def ensure_default_logo():
    """Ensure the bundled company logo exists in the logo library and return its id.
    Reuses an existing identical upload; if the default was deliberately deleted after
    seeding, it is not silently recreated."""
    data = _read_default_logo_bytes()
    if not data:
        return None
    with _STORE_LOCK:
        logos = _load_logos()
        for lg in logos:
            path = os.path.join(LOGOS_DIR, lg.get("filename") or "")
            try:
                if os.path.isfile(path) and os.path.getsize(path) == len(data):
                    with open(path, "rb") as f:
                        if f.read() == data:
                            try:
                                if not os.path.exists(_DEFAULT_LOGO_MARKER):
                                    open(_DEFAULT_LOGO_MARKER, "w", encoding="utf-8").write(lg.get("id") or "1")
                            except Exception:
                                pass
                            return lg.get("id")
            except Exception:
                continue
        if os.path.exists(_DEFAULT_LOGO_MARKER):
            return None
        lid = "logo_" + hashlib.sha1(data).hexdigest()[:8]
        fn = f"{lid}.jpg"
        try:
            with open(os.path.join(LOGOS_DIR, fn), "wb") as f:
                f.write(data)
        except Exception:
            return None
        meta = {
            "id": lid,
            "name": "公司logo",
            "filename": fn,
            "kind": "jpg",
            "size": len(data),
            "created_at": int(time.time() * 1000),
            "builtin": True,
        }
        logos = [lg for lg in logos if lg.get("id") != lid]
        logos.append(meta)
        _save_logos(logos)
        try:
            open(_DEFAULT_LOGO_MARKER, "w", encoding="utf-8").write(lid)
        except Exception:
            pass
        return lid


def list_logos():
    out = []
    for lg in _load_logos():
        path = os.path.join(LOGOS_DIR, lg.get("filename") or "")
        if not os.path.exists(path):
            continue
        item = dict(lg)
        item["url"] = f"/api/logos/{lg['id']}/file"
        out.append(item)
    return out


def get_logo(logo_id):
    if not logo_id:
        return None
    for lg in _load_logos():
        if lg.get("id") == logo_id:
            path = os.path.join(LOGOS_DIR, lg.get("filename") or "")
            if os.path.exists(path):
                out = dict(lg)
                out["path"] = path
                out["url"] = f"/api/logos/{lg['id']}/file"
                return out
    return None


def save_logo(filename, data, name=None):
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    if ext == "jpeg":
        ext = "jpg"
    if ext not in ("png", "jpg", "svg"):
        raise ValueError("Logo must be PNG, JPG or SVG")
    if not data or len(data) > 3 * 1024 * 1024:
        raise ValueError("Logo file is empty or larger than 3 MB")
    # basic magic check
    if ext == "png" and data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG file")
    if ext == "jpg" and data[:2] != b"\xff\xd8":
        raise ValueError("Invalid JPG file")
    if ext == "svg":
        txt = data.decode("utf-8", errors="replace").lstrip("\ufeff \r\n\t")
        if "<svg" not in txt[:2000].lower():
            raise ValueError("Invalid SVG file")
    lid = "logo_" + uuid.uuid4().hex[:8]
    fn = f"{lid}.{ext}"
    with open(os.path.join(LOGOS_DIR, fn), "wb") as f:
        f.write(data)
    meta = {
        "id": lid,
        "name": str(name or os.path.splitext(os.path.basename(filename or ""))[0] or "logo")[:80],
        "filename": fn,
        "kind": ext,
        "size": len(data),
        "created_at": int(time.time() * 1000),
    }
    logos = _load_logos()
    logos.append(meta)
    _save_logos(logos)
    out = dict(meta)
    out["path"] = os.path.join(LOGOS_DIR, fn)
    out["url"] = f"/api/logos/{lid}/file"
    return out


def delete_logo(logo_id):
    logos = _load_logos()
    keep = []
    removed = False
    for lg in logos:
        if lg.get("id") == logo_id:
            try:
                os.remove(os.path.join(LOGOS_DIR, lg.get("filename") or ""))
            except Exception:
                pass
            removed = True
        else:
            keep.append(lg)
    if removed:
        _save_logos(keep)
    return removed


def cleanup_old_uploads(max_age_days=14):
    """Remove old temporary upload files (not project sources)."""
    try:
        now = time.time()
        for fn in os.listdir(UPLOAD_DIR):
            p = os.path.join(UPLOAD_DIR, fn)
            if os.path.isfile(p) and now - os.path.getmtime(p) > max_age_days * 86400:
                os.remove(p)
    except Exception:
        pass
