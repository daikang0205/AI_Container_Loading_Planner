"""Shared geometry / constraint rules used by both packer and validator."""
from .containers import eff_payload
from .model import FACES, attrs_conflict, normalize_attrs

EPS = 1e-4
SUPPORT_MIN_RATIO = 0.6
NO_CONTACT_CLEARANCE_MM = 10.0
FACE_LIST = ["top", "bottom", "front", "back", "left", "right"]


def pad_of(attrs):
    """Horizontal clearance required around a package (safety gap and/or no-contact)."""
    a = attrs if isinstance(attrs, dict) else {}
    try:
        gap = float(a.get("gap") or 0.0)
    except Exception:
        gap = 0.0
    if gap < 0:
        gap = 0.0
    if not a.get("allow_contact", True):
        gap = max(gap, NO_CONTACT_CLEARANCE_MM)
    return gap


def same_cargo_kind(a, b):
    """True when two packages represent the same cargo type (same description & base dimensions).

    Used by the "same-type stacking only" rule. Falls back to the cargo line id when
    descriptions are unavailable.
    """
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False

    def _dims(o):
        vals = []
        for k in ("length", "width", "height"):
            try:
                vals.append(round(float(o.get(k) or 0.0), 2))
            except Exception:
                vals.append(0.0)
        return tuple(vals)

    da, db = _dims(a), _dims(b)
    if any(v <= 0 for v in da) or any(v <= 0 for v in db):
        return False
    if da != db:
        return False
    na = str(a.get("name") or "").strip().lower()
    nb = str(b.get("name") or "").strip().lower()
    if na and nb:
        return na == nb
    la = str(a.get("line_id") or "").strip()
    lb = str(b.get("line_id") or "").strip()
    if la and lb:
        return la == lb
    pa = str(a.get("pkg_no") or "").strip()
    pb = str(b.get("pkg_no") or "").strip()
    return bool(pa and pb and pa == pb)


def allowed_orientations(item):
    """Return list of allowed orthogonal orientations for an item.

    item: {length,width,height,attrs}. Orientation dims: dx along container length,
    dy along width, dz height. Deduplicated by (dx,dy,dz,up_face) keeping the first yaw.
    """
    attrs = normalize_attrs(item.get("attrs") if isinstance(item.get("attrs"), dict) else {})
    try:
        L = float(item.get("length") or 0.0)
        W = float(item.get("width") or 0.0)
        H = float(item.get("height") or 0.0)
    except Exception:
        return []
    if L <= 0 or W <= 0 or H <= 0:
        return []
    if attrs_conflict(attrs):
        return []
    if attrs["bottom_down"] or (not attrs["allow_flip"] and not attrs["allow_tilt"]):
        faces = ["top"]
    else:
        uf = attrs.get("up_face", "top")
        if uf == "any":
            faces = list(FACES)
        elif uf in FACES:
            faces = [uf]
        else:
            faces = ["top"]
    if attrs["allow_rot"]:
        angles = sorted(set([0] + [int(a) % 360 for a in (attrs.get("rot_angles") or []) if int(a) % 360 in (90, 180, 270)]))
    else:
        angles = [0]
    out = []
    seen = set()
    for f in faces:
        if f in ("top", "bottom"):
            dz = H
            ba, bb = L, W
        elif f in ("front", "back"):
            dz = L
            ba, bb = H, W
        else:  # left / right
            dz = W
            ba, bb = L, H
        for ang in angles:
            if ang % 180 == 0:
                dx, dy = ba, bb
            else:
                dx, dy = bb, ba
            key = (round(dx, 2), round(dy, 2), round(dz, 2), f)
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "dx": round(dx, 2), "dy": round(dy, 2), "dz": round(dz, 2),
                "yaw": int(ang) % 360, "up_face": f,
                "upright": 0 if f == "top" else (1 if f == "bottom" else 2),
            })
    out.sort(key=lambda o: (o["upright"], o["yaw"]))
    return out


def orientation_fits_door(ori, spec):
    if spec.get("category") == "closed":
        return (float(ori["dy"]) <= float(spec.get("door_w") or 0) + 0.01
                and float(ori["dz"]) <= float(spec.get("door_h") or 0) + 0.01)
    return True


def orientations_for_container(item, spec):
    orients = allowed_orientations(item)
    if spec.get("category") == "closed":
        return [o for o in orients if orientation_fits_door(o, spec)]
    return orients


def door_possible_any(orients, spec):
    if spec.get("category") != "closed":
        return True
    return any(orientation_fits_door(o, spec) for o in orients)


def matches_orientation(placement, orient_list):
    """Check dims + up-face against generated orientations and yaw against allowed horizontal rotations.

    orient_list is deduplicated by (dx,dy,dz,up_face) for packing efficiency, so a valid yaw such as
    270° that yields the same footprint as 90° is accepted here as long as it is in rot_angles.
    """
    try:
        dx = float(placement.get("dx") or 0)
        dy = float(placement.get("dy") or 0)
        dz = float(placement.get("dz") or 0)
        yaw = int(round(float(placement.get("yaw") or 0))) % 360
        up = str(placement.get("up_face") or "top")
    except Exception:
        return False
    attrs = normalize_attrs(placement.get("attrs") if isinstance(placement.get("attrs"), dict) else {})
    yaw_ok = (yaw == 0) or (attrs["allow_rot"] and yaw in [int(a) % 360 for a in (attrs.get("rot_angles") or [])])
    if not yaw_ok:
        return False
    for o in orient_list:
        if (abs(o["dx"] - dx) <= 0.05 and abs(o["dy"] - dy) <= 0.05 and abs(o["dz"] - dz) <= 0.05
                and o["up_face"] == up):
            return True
    return False


def effective_payload(spec):
    return eff_payload(spec)


def overlap_xy_area(a, b):
    ox = min(a["x"] + a["dx"], b["x"] + b["dx"]) - max(a["x"], b["x"])
    oy = min(a["y"] + a["dy"], b["y"] + b["dy"]) - max(a["y"], b["y"])
    if ox > EPS and oy > EPS:
        return ox * oy
    return 0.0


def box_overlap_axis(a, b):
    ox = min(a["x"] + a["dx"], b["x"] + b["dx"]) - max(a["x"], b["x"])
    oy = min(a["y"] + a["dy"], b["y"] + b["dy"]) - max(a["y"], b["y"])
    oz = min(a["z"] + a["dz"], b["z"] + b["dz"]) - max(a["z"], b["z"])
    return ox, oy, oz


def boxes_collide(a, b):
    """Collision test including horizontal clearance (gap / no-contact). Vertical contact is allowed."""
    g = max(pad_of(a.get("attrs") or {}), pad_of(b.get("attrs") or {}))
    ox, oy, oz = box_overlap_axis(a, b)
    if oz <= EPS:
        return False
    # Safe when separated horizontally by at least g on either axis (g=0 => touching allowed)
    if ox <= -g + 1e-3 or oy <= -g + 1e-3:
        return False
    return True
