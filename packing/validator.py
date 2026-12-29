"""Deterministic geometric / weight / constraint validation for a loaded container."""
import hashlib
import json

from .i18n import format_issue
from .model import normalize_attrs
from .rules import (
    SUPPORT_MIN_RATIO, allowed_orientations, boxes_collide, door_possible_any,
    effective_payload, matches_orientation, overlap_xy_area, pad_of, same_cargo_kind,
)

TOL = 0.05          # mm tolerance for bounds / door / dimensions
CONTACT_TOL = 0.6   # mm tolerance for touching faces (support / stacking)
GEOM = 1e-4         # mm2 threshold for XY overlap
CG_LONG_LIMIT_PCT = 15.0   # longitudinal CG deviation warning threshold (%)
CG_WIDTH_LIMIT_PCT = 10.0  # transverse CG deviation warning threshold (%)


def _norm_placement(p, idx):
    a = normalize_attrs(p.get("attrs") if isinstance(p.get("attrs"), dict) else {})
    out = dict(p)
    out["attrs"] = a
    for k in ("x", "y", "z", "dx", "dy", "dz"):
        try:
            out[k] = float(p.get(k) or 0.0)
        except Exception:
            out[k] = 0.0
    try:
        out["weight"] = float(p.get("weight") or 0.0)
    except Exception:
        out["weight"] = 0.0
    try:
        out["yaw"] = int(round(float(p.get("yaw") or 0))) % 360
    except Exception:
        out["yaw"] = 0
    out["up_face"] = str(p.get("up_face") or "top")
    out["pkg_no"] = str(p.get("pkg_no") or f"#{idx + 1}")
    out["name"] = str(p.get("name") or "")
    out["po"] = str(p.get("po") or "")
    out["color"] = str(p.get("color") or "#4CA8F2")
    out["uid"] = str(p.get("uid") or f"p{idx + 1}")
    out["locked"] = bool(p.get("locked", False))
    # original package dimensions are required to derive allowed postures; fall back to current dims
    for k, dk in (("length", "dx"), ("width", "dy"), ("height", "dz")):
        try:
            v = float(out.get(k) or 0)
        except Exception:
            v = 0.0
        if v <= 0:
            v = float(out.get(dk) or 0)
        out[k] = v
    return out


def validate_container(spec, placements, lang=None):
    """Validate placements in one container.

    Returns {"status": "feasible"|"confirm"|"infeasible", "issues": [...], "metrics": {...}}
    Issue entries: {code, severity, params}
    """
    P = [_norm_placement(p, i) for i, p in enumerate(placements or [])]
    n = len(P)
    issues = []
    seen = set()

    def add(code, severity, **params):
        key = (code, severity, json.dumps(params, sort_keys=True, ensure_ascii=False))
        if key in seen:
            return
        seen.add(key)
        issues.append({"code": code, "severity": severity, "params": params})

    try:
        L = float(spec.get("length") or 0.0)
        W = float(spec.get("width") or 0.0)
        H = float(spec.get("height") or 0.0)
        category = str(spec.get("category") or "closed")
    except Exception:
        L = W = H = 0.0
        category = "closed"
        add("parse_failed", "error", error="invalid container spec")
    door_w = float(spec.get("door_w") or 0.0)
    door_h = float(spec.get("door_h") or 0.0)

    # --- per-box checks: bounds, gap, orientation, floor, door ---
    for p in P:
        a = p["attrs"]
        pad = pad_of(a)
        pkg = p["pkg_no"]
        x, y, z, dx, dy, dz = p["x"], p["y"], p["z"], p["dx"], p["dy"], p["dz"]
        if (x < -TOL or y < -TOL or z < -TOL or x + dx > L + TOL or y + dy > W + TOL or z + dz > H + TOL
                or x + dx <= TOL or y + dy <= TOL or z + dz <= TOL or dx <= 0 or dy <= 0 or dz <= 0):
            add("out_of_bounds", "error", pkg=pkg)
        elif pad > 0 and (x < pad - TOL or y < pad - TOL or x + dx > L - pad + TOL or y + dy > W - pad + TOL):
            add("gap_wall", "error", pkg=pkg)
        orients = allowed_orientations(p)
        if not matches_orientation(p, orients):
            add("orientation", "error", pkg=pkg)
        if a["must_floor"] and z > TOL:
            add("must_floor", "error", pkg=pkg, z=f"{z:.0f}")
        if category == "closed":
            if not door_possible_any(orients, spec):
                add("door_blocked", "error", pkg=pkg, door_w=f"{door_w:.0f}", door_h=f"{door_h:.0f}")
            elif dy > door_w + TOL or dz > door_h + TOL:
                add("door_rotated", "warning", pkg=pkg)

    # --- pairwise collision ---
    for i in range(n):
        for j in range(i + 1, n):
            if boxes_collide(P[i], P[j]):
                add("collision", "error", a=P[i]["pkg_no"], b=P[j]["pkg_no"])

    # --- support DAG ---
    supporters = [[] for _ in range(n)]   # direct supporters: (idx, area)
    for i, p in enumerate(P):
        if p["z"] > TOL:
            total_area = 0.0
            for j, q in enumerate(P):
                if i == j:
                    continue
                if abs((q["z"] + q["dz"]) - p["z"]) <= CONTACT_TOL:
                    area = overlap_xy_area(p, q)
                    if area > GEOM:
                        supporters[i].append((j, area))
                        total_area += area
            if not supporters[i]:
                add("support_missing", "error", pkg=p["pkg_no"])
            else:
                footprint = max(p["dx"] * p["dy"], 1e-9)
                ratio = total_area / footprint
                if ratio < SUPPORT_MIN_RATIO - 1e-6:
                    add("support_insufficient", "error", pkg=p["pkg_no"], pct=f"{ratio * 100:.0f}")
                for j, _area in supporters[i]:
                    if not P[j]["attrs"]["allow_on_top"]:
                        add("stack_not_allowed", "error", pkg=p["pkg_no"], below=P[j]["pkg_no"])
                    if (p["attrs"].get("same_type_only") or P[j]["attrs"].get("same_type_only")) and not same_cargo_kind(p, P[j]):
                        add("stack_same_type_only", "error", pkg=p["pkg_no"], below=P[j]["pkg_no"])

    # --- stack levels ---
    order = sorted(range(n), key=lambda k: (P[k]["z"], P[k]["z"] + P[k]["dz"]))
    level = [1] * n
    for i in order:
        if supporters[i]:
            level[i] = 1 + max(level[j] for j, _ in supporters[i])
        else:
            level[i] = 1
    top_level = list(level)
    for i in reversed(order):
        for j, _ in supporters[i]:
            if top_level[i] > top_level[j]:
                top_level[j] = top_level[i]
    for i in order:
        max_layers = int(P[i]["attrs"]["max_layers"])
        if top_level[i] > max_layers:
            add("stack_layers", "error", pkg=P[i]["pkg_no"], layers=top_level[i], max=max_layers)

    # --- load transfer (top-down) ---
    load = [0.0] * n
    for i in reversed(order):
        if supporters[i]:
            total_a = sum(a for _, a in supporters[i])
            if total_a <= 0:
                continue
            carried = P[i]["weight"] + load[i]
            for j, a in supporters[i]:
                load[j] += carried * a / total_a
    for i in order:
        if load[i] > 0.01:
            a = P[i]["attrs"]
            if a["allow_on_top"]:
                mt = float(a["max_top_load"] or 0.0)
                if mt > 0:
                    if load[i] > mt + 0.05:
                        add("top_load", "error", pkg=P[i]["pkg_no"], load=f"{load[i]:.1f}", max=f"{mt:.1f}")
                else:
                    add("top_load_unknown", "warning", pkg=P[i]["pkg_no"])

    # --- weight limits ---
    total_weight = sum(p["weight"] for p in P)
    limit = effective_payload(spec)
    if total_weight <= 0 and n > 0:
        add("no_weight_all", "warning")
    if limit is None:
        add("payload_unknown", "warning")
    elif total_weight > limit + 0.05:
        add("overweight", "error", weight=f"{total_weight:.1f}", limit=f"{limit:.1f}")

    # --- centre of gravity / weight distribution ---
    cg = [0.0, 0.0, 0.0]
    front_w = back_w = left_w = right_w = 0.0
    if total_weight > 0:
        for p in P:
            w = p["weight"]
            cg[0] += w * (p["x"] + p["dx"] / 2.0)
            cg[1] += w * (p["y"] + p["dy"] / 2.0)
            cg[2] += w * (p["z"] + p["dz"] / 2.0)
            if p["x"] + p["dx"] / 2.0 <= L / 2.0:
                front_w += w
            else:
                back_w += w
            if p["y"] + p["dy"] / 2.0 <= W / 2.0:
                left_w += w
            else:
                right_w += w
        cg = [c / total_weight for c in cg]
        if L > 0:
            dev = abs(cg[0] - L / 2.0) / (L / 2.0) * 100.0
            if dev > CG_LONG_LIMIT_PCT:
                add("cg_long", "warning", side=("front" if cg[0] < L / 2.0 else "rear"), pct=f"{dev:.1f}")
        if W > 0:
            devw = abs(cg[1] - W / 2.0) / (W / 2.0) * 100.0
            if devw > CG_WIDTH_LIMIT_PCT:
                add("cg_width", "warning", side=("left" if cg[1] < W / 2.0 else "right"), pct=f"{devw:.1f}")

    # --- special equipment notices ---
    cat = category
    if cat == "flat_rack":
        add("special_fr", "warning")
    elif cat == "open_top":
        add("special_ot", "warning")
    elif cat == "road_flatbed":
        add("special_road", "warning")
    if str(spec.get("id") or "") == "45HQ":
        add("special_45hq", "warning")

    # --- metrics ---
    cargo_vol_m3 = sum(p["dx"] * p["dy"] * p["dz"] for p in P) / 1e9
    ref_vol = float(spec.get("volume_ref") or 0.0)
    geom_vol = (L * W * H) / 1e9
    if ref_vol <= 0:
        ref_vol = geom_vol
    util_pct = (cargo_vol_m3 / ref_vol * 100.0) if ref_vol > 0 else 0.0
    if n > 0:
        rem_l = max(0.0, L - max(p["x"] + p["dx"] for p in P))
        rem_w = max(0.0, W - max(p["y"] + p["dy"] for p in P))
        rem_h = max(0.0, H - max(p["z"] + p["dz"] for p in P))
    else:
        rem_l, rem_w, rem_h = L, W, H
    weight_util = (total_weight / limit * 100.0) if (limit and limit > 0) else None
    remaining_payload = max(0.0, limit - total_weight) if limit is not None else None
    metrics = {
        "container_type": spec.get("id"),
        "category": cat,
        "internal_length_mm": round(L, 1),
        "internal_width_mm": round(W, 1),
        "internal_height_mm": round(H, 1),
        "door_w_mm": round(door_w, 1),
        "door_h_mm": round(door_h, 1),
        "reference_volume_m3": round(ref_vol, 3),
        "geometric_volume_m3": round(geom_vol, 3),
        "cargo_volume_m3": round(cargo_vol_m3, 4),
        "volume_utilization_pct": round(util_pct, 1),
        "theoretical_remaining_volume_m3": round(max(0.0, ref_vol - cargo_vol_m3), 3),
        "total_weight_kg": round(total_weight, 2),
        "payload_limit_kg": round(limit, 2) if limit is not None else None,
        "weight_utilization_pct": round(weight_util, 1) if weight_util is not None else None,
        "remaining_payload_kg": round(remaining_payload, 2) if remaining_payload is not None else None,
        "remaining_length_mm": round(rem_l, 1),
        "remaining_width_mm": round(rem_w, 1),
        "remaining_height_mm": round(rem_h, 1),
        "remaining_length_m": round(rem_l / 1000.0, 3),
        "cg_mm": [round(cg[0], 1), round(cg[1], 1), round(cg[2], 1)],
        "weight_front_kg": round(front_w, 2),
        "weight_back_kg": round(back_w, 2),
        "weight_left_kg": round(left_w, 2),
        "weight_right_kg": round(right_w, 2),
        "package_count": n,
        "tare_kg": round(float(spec.get("tare") or 0.0), 1),
        "max_gross_kg": round(float(spec.get("max_gross") or 0.0), 1),
    }

    errs = sum(1 for x in issues if x["severity"] == "error")
    warns = sum(1 for x in issues if x["severity"] == "warning")
    status = "infeasible" if errs > 0 else ("confirm" if warns > 0 else "feasible")
    # errors first then warnings, stable
    issues.sort(key=lambda x: 0 if x["severity"] == "error" else 1)
    out = {"status": status, "issues": issues, "metrics": metrics, "errors": errs, "warnings": warns}
    if lang:
        out["issue_messages"] = [format_issue(x, lang) for x in issues]
    return out


def warning_fingerprint(issues):
    """Stable signature of the warning set; used to keep/revoke manual confirmations."""
    parts = []
    for x in issues or []:
        if x.get("severity") != "warning":
            continue
        parts.append(json.dumps({"code": x.get("code"), "params": x.get("params") or {}},
                                sort_keys=True, ensure_ascii=False))
    parts.sort()
    if not parts:
        return ""
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def overall_status(statuses):
    worst = "feasible"
    for s in statuses:
        if s == "infeasible":
            return "infeasible"
        if s == "confirm":
            worst = "confirm"
        elif s == "confirmed" and worst == "feasible":
            worst = "confirmed"
    return worst
