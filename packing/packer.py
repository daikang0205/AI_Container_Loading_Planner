"""Deterministic 3D bin packing (Extreme-Point heuristic with loading constraints).

Algorithm outline
-----------------
* Every physical package is a separate instance.
* Allowed orthogonal postures are derived from rotation / flip / tilt / up-face constraints.
* Items are placed at extreme points of already placed boxes (plus floor centre candidates for
  balanced loading), checked against container bounds, door opening, body collisions,
  support area (>=60%), stack layers, top-load capacity and payload/gross weight limits.
* Multiple equipment types / mixed fleets are supported. Locked (fixed) placements are kept
  as initial bins and remaining cargo is packed around them.
"""
import copy
import math
import time

from . import ALGORITHM_NAME, ALGORITHM_VERSION
from .i18n import format_issue
from .model import new_id, normalize_attrs
from .rules import (
    SUPPORT_MIN_RATIO, allowed_orientations, door_possible_any, effective_payload,
    orientation_fits_door, orientations_for_container, pad_of, same_cargo_kind,
)
from .validator import (
    CG_LONG_LIMIT_PCT, CG_WIDTH_LIMIT_PCT, overall_status, validate_container,
    warning_fingerprint,
)

POS_EPS = 0.05
TOUCH_TOL = 0.6
OVL_EPS = 1e-3

REASON_CODE_MAP = {
    "size": "unloaded_size",
    "door": "unloaded_door",
    "weight": "unloaded_weight",
    "orientation": "unloaded_orientation",
    "space": "unloaded_space",
    "time": "unloaded_time",
}


def _overlap_xy(ax, ay, adx, ady, q):
    ox = min(ax + adx, q["x"] + q["dx"]) - max(ax, q["x"])
    oy = min(ay + ady, q["y"] + q["dy"]) - max(ay, q["y"])
    if ox > 1e-4 and oy > 1e-4:
        return ox * oy
    return 0.0


class Bin:
    def __init__(self, spec, strategy="compact", fixed=None):
        self.spec = spec
        self.L = float(spec.get("length") or 0.0)
        self.W = float(spec.get("width") or 0.0)
        self.H = float(spec.get("height") or 0.0)
        self.category = str(spec.get("category") or "closed")
        self.strategy = strategy
        self.placed = []
        self.total_weight = 0.0
        self.limit = effective_payload(spec)
        self.points = [(0.0, 0.0, 0.0)]
        self._point_set = {(0.0, 0.0, 0.0)}
        self.grid_x = {0.0}
        self.grid_y = {0.0}
        self.fixed_count = 0
        if fixed:
            for fp in sorted(fixed, key=lambda q: (float(q.get("z") or 0), float(q.get("y") or 0), float(q.get("x") or 0))):
                self._insert_fixed(fp)
                self.fixed_count += 1

    # ------------------------------------------------------------------
    def _add_points(self, p):
        pad = pad_of(p["attrs"])
        x, y, z, dx, dy, dz = p["x"], p["y"], p["z"], p["dx"], p["dy"], p["dz"]
        cands = [
            (x + dx + pad, y, z),
            (x, y + dy + pad, z),
            (x, y, z + dz),
            (x + dx + pad, y + dy + pad, z),
        ]
        for pt in cands:
            px, py, pz = round(pt[0], 2), round(pt[1], 2), round(pt[2], 2)
            if px < -0.01 or py < -0.01 or pz < -0.01 or px > self.L + 0.1 or py > self.W + 0.1 or pz > self.H + 0.1:
                continue
            key = (px, py, pz)
            if key not in self._point_set:
                if len(self.points) >= 3000:
                    continue
                self._point_set.add(key)
                self.points.append(key)
        # floor grid corner points (cross-product of placed footprint edges) improve floor utilisation
        if z <= 0.05:
            old_x = set(self.grid_x)
            old_y = set(self.grid_y)
            new_x = [x, x + dx]
            new_y = [y, y + dy]
            grid_cands = []
            for nx in new_x:
                for gy in (old_y | set(new_y)):
                    grid_cands.append((nx, gy, 0.0))
            for ny in new_y:
                for gx in (old_x | set(new_x)):
                    grid_cands.append((gx, ny, 0.0))
            for pt in grid_cands:
                px, py, pz = round(pt[0], 2), round(pt[1], 2), round(pt[2], 2)
                if px < -0.01 or py < -0.01 or px > self.L + 0.1 or py > self.W + 0.1:
                    continue
                key = (px, py, pz)
                if key not in self._point_set and len(self.points) < 3000:
                    self._point_set.add(key)
                    self.points.append(key)
            self.grid_x.update(round(v, 2) for v in new_x)
            self.grid_y.update(round(v, 2) for v in new_y)

    def _insert_fixed(self, fp):
        attrs = normalize_attrs(fp.get("attrs") if isinstance(fp.get("attrs"), dict) else {})
        p = {
            "uid": str(fp.get("uid") or new_id("u")),
            "line_id": fp.get("line_id"),
            "pkg_no": str(fp.get("pkg_no") or ""),
            "name": str(fp.get("name") or ""),
            "po": str(fp.get("po") or ""),
            "color": str(fp.get("color") or "#4CA8F2"),
            "weight": float(fp.get("weight") or 0.0),
            "length": float(fp.get("length") or 0.0),
            "width": float(fp.get("width") or 0.0),
            "height": float(fp.get("height") or 0.0),
            "x": round(float(fp.get("x") or 0.0), 2),
            "y": round(float(fp.get("y") or 0.0), 2),
            "z": round(float(fp.get("z") or 0.0), 2),
            "dx": round(float(fp.get("dx") or 0.0), 2),
            "dy": round(float(fp.get("dy") or 0.0), 2),
            "dz": round(float(fp.get("dz") or 0.0), 2),
            "yaw": int(round(float(fp.get("yaw") or 0))) % 360,
            "up_face": str(fp.get("up_face") or "top"),
            "attrs": attrs,
            "locked": True,
        }
        # support links & level among existing placed boxes
        links = []
        sup = []
        if p["z"] > POS_EPS:
            total_a = 0.0
            for q in self.placed:
                if abs((q["z"] + q["dz"]) - p["z"]) <= TOUCH_TOL:
                    a = _overlap_xy(p["x"], p["y"], p["dx"], p["dy"], q)
                    if a > 0:
                        sup.append((q, a))
                        total_a += a
            if total_a > 0:
                links = [(q, a / total_a) for q, a in sup]
        level = 1
        if links:
            level = 1 + max(q["_level"] for q, _ in links)
        p["_level"] = level
        p["_links"] = links
        p["_load"] = 0.0
        # propagate own weight through supports
        stack = []
        for q, frac in links:
            add = p["weight"] * frac
            q["_load"] += add
            stack.append((q, add))
        while stack:
            q, add = stack.pop()
            for s, f in q["_links"]:
                a2 = add * f
                if a2 > 1e-9:
                    s["_load"] += a2
                    stack.append((s, a2))
        self.placed.append(p)
        self.total_weight += p["weight"]
        self._add_points(p)

    # ------------------------------------------------------------------
    def get_orients(self, item):
        orients = allowed_orientations(item)
        if not orients:
            return []
        if self.category == "closed":
            return [o for o in orients if orientation_fits_door(o, self.spec)]
        return orients

    def try_place(self, item, ori, x, y, z):
        attrs = item["attrs"]
        pad = pad_of(attrs)
        dx, dy, dz = ori["dx"], ori["dy"], ori["dz"]
        L, W, H = self.L, self.W, self.H
        if dx <= 0 or dy <= 0 or dz <= 0:
            return None
        if x < pad - 0.01 or y < pad - 0.01 or z < -0.01:
            return None
        if x + dx + pad > L + 0.01 or y + dy + pad > W + 0.01 or z + dz > H + 0.01:
            return None
        w = float(item["weight"])
        if self.limit is not None and self.total_weight + w > self.limit + 0.05:
            return None
        # collisions with clearance
        for q in self.placed:
            g = max(pad, pad_of(q["attrs"]))
            ox = min(x + dx, q["x"] + q["dx"]) - max(x, q["x"])
            if ox <= -g + OVL_EPS:
                continue
            oy = min(y + dy, q["y"] + q["dy"]) - max(y, q["y"])
            if oy <= -g + OVL_EPS:
                continue
            oz = min(z + dz, q["z"] + q["dz"]) - max(z, q["z"])
            if oz > OVL_EPS:
                return None
        # support & stacking constraints
        links = []
        delta = []
        level = 1
        if z > POS_EPS:
            if attrs["must_floor"]:
                return None
            sup = []
            total_a = 0.0
            for q in self.placed:
                if abs((q["z"] + q["dz"]) - z) <= TOUCH_TOL:
                    a = _overlap_xy(x, y, dx, dy, q)
                    if a > 0.0:
                        sup.append((q, a))
                        total_a += a
            if total_a <= 0.0:
                return None
            if total_a < SUPPORT_MIN_RATIO * dx * dy - 1e-2:
                return None
            # "same cargo only" stacking: neither this item nor any supporter may
            # require a same-kind stack while being a different cargo type.
            for q, _a in sup:
                if (attrs.get("same_type_only") or q["attrs"].get("same_type_only")) and not same_cargo_kind(item, q):
                    return None
            level = 1 + max(q["_level"] for q, _ in sup)
            if level > int(attrs["max_layers"]):
                return None
            # compute load deltas on supporters and their transitive supports
            delta_map = {}
            stack = []
            for q, a in sup:
                share = w * a / total_a
                delta_map[id(q)] = [q, share]
                stack.append((q, share))
            while stack:
                q, d = stack.pop()
                for s, f in q["_links"]:
                    add = d * f
                    if add > 1e-9:
                        if id(s) in delta_map:
                            delta_map[id(s)][1] += add
                        else:
                            delta_map[id(s)] = [s, add]
                        stack.append((s, add))
            # validate affected boxes
            for q, extra in delta_map.values():
                qa = q["attrs"]
                if not qa.get("allow_on_top", False):
                    return None
                if level > int(qa.get("max_layers") or 1):
                    return None
                mt = float(qa.get("max_top_load") or 0.0)
                if mt > 0 and q["_load"] + extra > mt + 0.05:
                    return None
            links = [(q, a / total_a) for q, a in sup]
            delta = list(delta_map.values())
        return {"level": level, "links": links, "delta": delta}

    def placement_score(self, ori, x, y, z):
        L, W = self.L, self.W
        zfirst = 0 if z <= POS_EPS else 1
        upright = ori["upright"]
        if self.strategy == "balanced":
            cx = x + ori["dx"] / 2.0 - L / 2.0
            cy = y + ori["dy"] / 2.0 - W / 2.0
            return (zfirst, round(abs(cx) + 0.5 * abs(cy), 1), round(z, 1), upright, round(y, 1), round(x, 1), ori["dz"])
        if self.strategy == "wide":
            return (zfirst, round(y, 1), round(x, 1), round(z, 1), upright, ori["dz"], ori["dx"])
        if self.strategy == "easy":
            return (zfirst, round(x, 1), round(y, 1), round(z, 1), upright, ori["dz"])
        return (zfirst, round(x, 1), round(y, 1), round(z, 1), upright, ori["dz"])

    def best_placement(self, item, orients):
        attrs = item["attrs"]
        pad = pad_of(attrs)
        L, W = self.L, self.W
        best = None
        best_score = None
        pts = self.points
        for ori in orients:
            dx, dy, dz = ori["dx"], ori["dy"], ori["dz"]
            # extreme points
            for (px, py, pz) in pts:
                x = round(px + pad, 2)
                y = round(py + pad, 2)
                z = round(pz, 2)
                res = self.try_place(item, ori, x, y, z)
                if res is None:
                    continue
                sc = self.placement_score(ori, x, y, z)
                if best_score is None or sc < best_score:
                    best_score = sc
                    best = (sc, ori, x, y, z, res)
            # extra candidates
            extras = []
            if self.strategy == "balanced":
                extras = [
                    ((L - dx) / 2.0, (W - dy) / 2.0, 0.0),
                    (pad, (W - dy) / 2.0, 0.0),
                    (L - dx - pad, (W - dy) / 2.0, 0.0),
                    ((L - dx) / 2.0, pad, 0.0),
                    ((L - dx) / 2.0, W - dy - pad, 0.0),
                    (L - dx - pad, W - dy - pad, 0.0),
                ]
            for (ex, ey, ez) in extras:
                x, y, z = round(ex, 2), round(ey, 2), round(ez, 2)
                res = self.try_place(item, ori, x, y, z)
                if res is None:
                    continue
                sc = self.placement_score(ori, x, y, z)
                if best_score is None or sc < best_score:
                    best_score = sc
                    best = (sc, ori, x, y, z, res)
        return best

    def commit(self, item, ori, x, y, z, sup_info):
        attrs = copy.deepcopy(item["attrs"])
        p = {
            "uid": item["uid"],
            "line_id": item.get("line_id"),
            "pkg_no": item["pkg_no"],
            "name": item.get("name") or "",
            "po": item.get("po") or "",
            "color": item.get("color") or "#4CA8F2",
            "weight": float(item["weight"]),
            "length": float(item.get("length") or 0.0),
            "width": float(item.get("width") or 0.0),
            "height": float(item.get("height") or 0.0),
            "x": round(float(x), 2),
            "y": round(float(y), 2),
            "z": round(float(z), 2),
            "dx": round(float(ori["dx"]), 2),
            "dy": round(float(ori["dy"]), 2),
            "dz": round(float(ori["dz"]), 2),
            "yaw": int(ori["yaw"]) % 360,
            "up_face": ori["up_face"],
            "attrs": attrs,
            "locked": False,
            "_level": sup_info["level"],
            "_links": sup_info["links"],
            "_load": 0.0,
        }
        for q, extra in sup_info["delta"]:
            q["_load"] += extra
        self.placed.append(p)
        self.total_weight += p["weight"]
        self._add_points(p)
        return p


def strip_internal(p):
    out = {}
    for k, v in p.items():
        if str(k).startswith("_"):
            continue
        out[k] = copy.deepcopy(v) if isinstance(v, (dict, list)) else v
    return out


# ---------------------------------------------------------------------------
# Plan level packing
# ---------------------------------------------------------------------------

def pack_into_bins(items, specs, types_pref, locked_bins, strategy, time_limit=8.0, fixed_types=None):
    bins = []
    locked_uids = set()
    for lb in (locked_bins or []):
        spec = specs.get(lb.get("container_type"))
        if not spec:
            continue
        fixed = lb.get("placements") or []
        b = Bin(spec, strategy, fixed=fixed)
        for p in fixed:
            locked_uids.add(str(p.get("uid")))
        bins.append(b)
    if fixed_types:
        # Pre-open an exact multiset of equipment types (used to evaluate specific mixed combinations).
        for tid in fixed_types:
            spec = specs.get(tid)
            if spec:
                bins.append(Bin(spec, strategy))
    reason_types = list(fixed_types) if fixed_types else types_pref
    to_pack = [it for it in items if it["uid"] not in locked_uids]
    unloaded = []
    truncated = False
    start = time.time()
    for idx, raw_item in enumerate(to_pack):
        if time.time() - start > time_limit:
            truncated = True
            for rem in to_pack[idx:]:
                unloaded.append({
                    "uid": rem["uid"], "pkg_no": rem["pkg_no"], "name": rem.get("name") or "",
                    "po": rem.get("po") or "", "color": rem.get("color") or "#4CA8F2", "qty": 1,
                    "reason": "unloaded_time",
                    "reason_params": {"pkg": rem["pkg_no"]},
                })
            break
        item = dict(raw_item)
        item["attrs"] = normalize_attrs(raw_item.get("attrs") if isinstance(raw_item.get("attrs"), dict) else {})
        placed = False
        # 1) existing bins (first-fit)
        for b in bins:
            orients = b.get_orients(item)
            if not orients:
                continue
            best = b.best_placement(item, orients)
            if best is not None:
                _sc, ori, x, y, z, sup = best
                b.commit(item, ori, x, y, z, sup)
                placed = True
                break
        if placed:
            continue
        # 2) open a new bin (skipped when evaluating a fixed equipment combination)
        if not fixed_types:
            for tid in types_pref:
                spec = specs.get(tid)
                if not spec:
                    continue
                b = Bin(spec, strategy)
                orients = b.get_orients(item)
                if not orients:
                    continue
                best = b.best_placement(item, orients)
                if best is not None:
                    _sc, ori, x, y, z, sup = best
                    b.commit(item, ori, x, y, z, sup)
                    bins.append(b)
                    placed = True
                    break
        if placed:
            continue
        reason = _unloaded_reason(item, specs, reason_types)
        unloaded.append({
            "uid": item["uid"], "pkg_no": item["pkg_no"], "name": item.get("name") or "",
            "po": item.get("po") or "", "color": item.get("color") or "#4CA8F2", "qty": 1,
            "reason": reason, "reason_params": {"pkg": item["pkg_no"]},
        })
    return bins, unloaded, truncated


def _unloaded_reason(item, specs, types_pref):
    attrs = item["attrs"]
    all_orients = allowed_orientations(item)
    if not all_orients:
        return "unloaded_orientation"
    spec_list = [specs[t] for t in types_pref if t in specs]
    if not spec_list:
        return "unloaded_space"
    pad = pad_of(attrs)
    geom_ok_any = False
    for spec in spec_list:
        or_door = orientations_for_container(item, spec)
        if not or_door:
            continue
        fits = False
        for o in or_door:
            if (o["dx"] + 2 * pad <= float(spec["length"]) + 0.01
                    and o["dy"] + 2 * pad <= float(spec["width"]) + 0.01
                    and o["dz"] <= float(spec["height"]) + 0.05):
                fits = True
                break
        if not fits:
            continue
        geom_ok_any = True
        lim = effective_payload(spec)
        if lim is None or float(item["weight"]) <= lim + 0.05:
            return "unloaded_space"
    if geom_ok_any:
        return "unloaded_weight"
    # Any type where size would fit but door blocks?
    size_ok_without_door = False
    for spec in spec_list:
        for o in all_orients:
            if (o["dx"] + 2 * pad <= float(spec["length"]) + 0.01
                    and o["dy"] + 2 * pad <= float(spec["width"]) + 0.01
                    and o["dz"] <= float(spec["height"]) + 0.05):
                size_ok_without_door = True
                break
        if size_ok_without_door:
            break
    if size_ok_without_door and any(str(s.get("category")) == "closed" for s in spec_list):
        return "unloaded_door"
    return "unloaded_size"


def _freight_list(freight):
    out = {}
    for k, v in (freight or {}).items():
        try:
            f = float(v)
            if f > 0:
                out[str(k)] = f
        except Exception:
            pass
    return out


def build_plan(bins, unloaded, objective, strategy_kind, freight, items, locked_bins=None, strategy="compact"):
    containers = []
    for i, b in enumerate(bins):
        placements = [strip_internal(p) for p in b.placed]
        res = validate_container(b.spec, placements)
        containers.append({
            "id": f"C{i + 1}",
            "index": i,
            "container_type": b.spec["id"],
            "spec": copy.deepcopy(b.spec),
            "placements": placements,
            "metrics": res["metrics"],
            "issues": res["issues"],
            "status": res["status"],
            "errors": res["errors"],
            "warnings": res["warnings"],
        })
    fl = _freight_list(freight)
    used_types = sorted(set(c["container_type"] for c in containers))
    all_rates = all(t in fl for t in used_types) and len(used_types) > 0
    total_cost = round(sum(fl[c["container_type"]] for c in containers), 2) if (all_rates and containers) else None
    plan_issues = []
    statuses = [c["status"] for c in containers]
    unloaded_hard = False
    for u in unloaded:
        if u["reason"] != "unloaded_time":
            unloaded_hard = True
    if unloaded_hard:
        statuses.append("infeasible")
    elif any(u["reason"] == "unloaded_time" for u in unloaded):
        statuses.append("confirm")
        plan_issues.append({"code": "truncated_plan", "severity": "warning", "params": {}})
    if objective == "min_cost" and total_cost is None:
        plan_issues.append({"code": "cost_missing", "severity": "warning", "params": {}})
        statuses.append("confirm")

    # summary metrics
    total_vol_all = sum((float(it.get("length") or 0) * float(it.get("width") or 0) * float(it.get("height") or 0)) / 1e9
                        for it in items)
    total_w_all = sum(float(it.get("weight") or 0) for it in items)
    loaded_weight = sum(c["metrics"]["total_weight_kg"] for c in containers)
    loaded_vol = sum(c["metrics"]["cargo_volume_m3"] for c in containers)
    ref_vol = sum(c["metrics"]["reference_volume_m3"] for c in containers)
    avg_util = round(loaded_vol / ref_vol * 100.0, 1) if ref_vol > 0 else 0.0
    balance_pen = 0.0
    if containers:
        for c in containers:
            m = c["metrics"]
            L = max(m["internal_length_mm"], 1e-6)
            W = max(m["internal_width_mm"], 1e-6)
            if m["total_weight_kg"] > 0:
                balance_pen += abs(m["cg_mm"][0] - L / 2.0) / (L / 2.0) + 0.5 * abs(m["cg_mm"][1] - W / 2.0) / (W / 2.0)
        balance_pen = balance_pen / len(containers)
    loaded_packages = sum(c["metrics"]["package_count"] for c in containers)
    summary = {
        "container_count": len(containers),
        "container_types": [c["container_type"] for c in containers],
        "loaded_packages": loaded_packages,
        "unloaded_count": len(unloaded),
        "total_packages": len(items),
        "total_volume_m3": round(total_vol_all, 4),
        "loaded_volume_m3": round(loaded_vol, 4),
        "total_weight_kg": round(total_w_all, 2),
        "loaded_weight_kg": round(loaded_weight, 2),
        "avg_utilization_pct": avg_util,
        "total_cost": total_cost,
        "balance_penalty": round(balance_pen, 4),
        "errors": sum(c["errors"] for c in containers) + sum(1 for x in plan_issues if x["severity"] == "error"),
        "warnings": sum(c["warnings"] for c in containers) + sum(1 for x in plan_issues if x["severity"] == "warning"),
        "status": overall_status(statuses),
    }
    status = summary["status"]
    plan = {
        "id": new_id("plan"),
        "created_at": int(time.time() * 1000),
        "algorithm": {"name": ALGORITHM_NAME, "version": ALGORITHM_VERSION},
        "objective": objective,
        "strategy_kind": strategy_kind,
        "strategy": strategy,
        "containers": containers,
        "unloaded": unloaded,
        "issues": plan_issues,
        "summary": summary,
        "status": status,
        "recommended": False,
        "auto": True,
    }
    return plan


def _plan_sort_key(plan, objective):
    s = plan["summary"]
    uc = 0 if s["unloaded_count"] == 0 else 1
    util = s["avg_utilization_pct"]
    cnt = s["container_count"]
    cost = s["total_cost"]
    if objective == "min_cost":
        return (uc, cost is None, cost if cost is not None else 0.0, cnt, -util)
    if objective == "max_util":
        return (uc, -util, cnt)
    if objective == "balanced":
        return (uc, s["balance_penalty"], cnt, -util)
    if objective == "easy":
        return (uc, cnt, -util)
    # min_containers
    return (uc, cnt, cost if cost is not None else float("inf"), -util)


def _order_items(items, order_name):
    def vol(it):
        return float(it.get("length") or 0) * float(it.get("width") or 0) * float(it.get("height") or 0)

    def area(it):
        return float(it.get("length") or 0) * float(it.get("width") or 0)

    def maxdim(it):
        return max(float(it.get("length") or 0), float(it.get("width") or 0), float(it.get("height") or 0))

    def height(it):
        return float(it.get("height") or 0)

    def weight(it):
        return float(it.get("weight") or 0)

    pkg = lambda it: str(it.get("pkg_no"))
    if order_name == "area":
        return sorted(items, key=lambda it: (-area(it), -vol(it), -weight(it), pkg(it)))
    if order_name == "maxdim":
        return sorted(items, key=lambda it: (-maxdim(it), -vol(it), pkg(it)))
    if order_name == "height":
        return sorted(items, key=lambda it: (-height(it), -vol(it), pkg(it)))
    if order_name == "weight":
        return sorted(items, key=lambda it: (-weight(it), -vol(it), pkg(it)))
    if order_name == "area_weight":
        return sorted(items, key=lambda it: (-area(it), -weight(it), pkg(it)))
    return sorted(items, key=lambda it: (-vol(it), -weight(it), pkg(it)))


def _search_combos(objective):
    if objective == "balanced":
        return [("balanced", "volume"), ("compact", "volume"), ("wide", "area"), ("compact", "area"), ("wide", "height")]
    if objective == "easy":
        return [("easy", "weight"), ("compact", "volume"), ("wide", "area"), ("compact", "area"), ("wide", "volume")]
    return [("compact", "volume"), ("wide", "volume"), ("compact", "area"), ("wide", "area"),
            ("compact", "maxdim"), ("wide", "height"), ("compact", "height"), ("wide", "area_weight")]


def _pack_best(items, specs, types_pref, locked_bins, combos, time_limit, budget):
    """Try several deterministic placement strategies / item orderings and keep the best result."""
    best = None
    best_key = None
    best_strategy = "compact"
    start = time.time()
    for idx, (strategy, order_name) in enumerate(combos):
        elapsed = time.time() - start
        if idx > 0 and elapsed > budget and best is not None:
            break
        ordered = _order_items(items, order_name)
        if idx == 0:
            run_limit = time_limit
        else:
            run_limit = max(0.8, min(time_limit, budget - elapsed + 0.8))
        bins, unloaded, truncated = pack_into_bins(ordered, specs, types_pref, locked_bins, strategy, run_limit)
        hard_unloaded = sum(1 for u in unloaded if u["reason"] != "unloaded_time")
        loaded_vol = 0.0
        for b in bins:
            for p in b.placed:
                loaded_vol += p["dx"] * p["dy"] * p["dz"]
        key = (1 if truncated else 0, hard_unloaded, len(unloaded), len(bins), -round(loaded_vol / 1e6, 2))
        if best_key is None or key < best_key:
            best_key = key
            best = (bins, unloaded, truncated)
            best_strategy = strategy
        if truncated:
            break
    return best, best_strategy


def _ref_volume(spec):
    try:
        v = float(spec.get("volume_ref") or 0.0)
    except Exception:
        v = 0.0
    if v > 0:
        return v
    return float(spec.get("length") or 0) * float(spec.get("width") or 0) * float(spec.get("height") or 0) / 1e9


def _size_class_of(spec):
    v = _ref_volume(spec)
    if v < 45.0:
        return "small"
    if v < 75.5:
        return "medium"
    return "big"


def _items_fit_comp(items, specs, comp, orient_cache):
    """Quick prune: every item must fit geometrically (and by single-unit payload) in at least one unit type."""
    comp_specs = [specs[t] for t in comp if t in specs]
    if not comp_specs:
        return False
    lims = {id(s): effective_payload(s) for s in comp_specs}
    for it in items:
        attrs = normalize_attrs(it.get("attrs") if isinstance(it.get("attrs"), dict) else {})
        pad = pad_of(attrs)
        uid = it.get("uid")
        if uid not in orient_cache:
            probe = dict(it)
            probe["attrs"] = attrs
            orient_cache[uid] = allowed_orientations(probe)
        orients = orient_cache[uid]
        if not orients:
            return False
        w = float(it.get("weight") or 0.0)
        ok_item = False
        for spec in comp_specs:
            lim = lims.get(id(spec))
            if lim is not None and w > lim + 0.05:
                continue
            closed = str(spec.get("category") or "closed") == "closed"
            dw = float(spec.get("door_w") or 0.0)
            dh = float(spec.get("door_h") or 0.0)
            sl = float(spec.get("length") or 0.0)
            sw = float(spec.get("width") or 0.0)
            sh = float(spec.get("height") or 0.0)
            for o in orients:
                if closed and (o["dy"] > dw + 0.01 or o["dz"] > dh + 0.01):
                    continue
                if (o["dx"] + 2 * pad <= sl + 0.01 and o["dy"] + 2 * pad <= sw + 0.01
                        and o["dz"] <= sh + 0.05):
                    ok_item = True
                    break
            if ok_item:
                break
        if not ok_item:
            return False
    return True


def _pack_fixed_best(items, specs, comp, combos, budget):
    """Try to load all items into an exact pre-defined multiset of equipment types.
    Returns (used_bins, strategy) on success, or (None, None)."""
    start = time.time()
    for idx, (strategy, order_name) in enumerate(combos):
        if idx > 0 and time.time() - start > budget:
            break
        ordered = _order_items(items, order_name)
        bins, unloaded, truncated = pack_into_bins(
            ordered, specs, list(comp), [], strategy, max(0.25, budget), fixed_types=list(comp))
        if unloaded or truncated:
            continue
        used = [b for b in bins if b.placed]
        # An empty bin would duplicate an already-generated smaller composition; skip it.
        if len(used) == len(comp):
            return used, strategy
    return None, None


def _annotate_plans(plans, specs, selected, objective, max_keep):
    """Attach size mix / tags, mark optimizable plans and rank competitive combinations first."""
    for p in plans:
        containers = p.get("containers") or []
        mix = {"big": 0, "medium": 0, "small": 0}
        utils = []
        low = None
        for i, c in enumerate(containers):
            spec = c.get("spec") or specs.get(c.get("container_type")) or {}
            cls = _size_class_of(spec)
            mix[cls] += 1
            u = float((c.get("metrics") or {}).get("volume_utilization_pct") or 0.0)
            utils.append(round(u, 1))
            if len(containers) >= 2 and u < 20.0:
                if low is None or u < low[0]:
                    low = (u, i)
        p["size_mix"] = mix
        p["container_utilizations"] = utils
        p["tags"] = []
        if low is not None:
            p["tags"].append({"code": "low_util_box", "params": {"idx": low[1] + 1, "pct": f"{low[0]:.0f}"}})
        p["_low_util"] = low is not None

    for i, p in enumerate(plans):
        s1 = p["summary"]
        c1, u1 = s1["container_count"], float(s1["avg_utilization_pct"] or 0.0)
        dom_fewer = False
        dom_higher = False
        for j, q in enumerate(plans):
            if i == j:
                continue
            s2 = q["summary"]
            c2, u2 = s2["container_count"], float(s2["avg_utilization_pct"] or 0.0)
            if c2 < c1 and u2 >= u1 - 0.05:
                dom_fewer = True
            elif c2 == c1 and u2 > u1 + 0.05:
                dom_higher = True
        if dom_higher:
            p["tags"].append({"code": "opt_higher_util"})
        if dom_fewer:
            p["tags"].append({"code": "opt_fewer_boxes"})
        p["dominated"] = bool(dom_fewer or dom_higher)
        p["improvable"] = bool(p["dominated"] or p.get("_low_util"))

    def sort_key(p):
        s = p["summary"]
        cost = s.get("total_cost")
        return (
            1 if p.get("improvable") else 0,
            -round(float(s.get("avg_utilization_pct") or 0.0), 1),
            int(s.get("container_count") or 0),
            cost if cost is not None else float("inf"),
            _plan_sort_key(p, objective),
        )

    plans.sort(key=sort_key)
    if len(plans) > max_keep:
        plans = plans[:max_keep]
    for p in plans:
        p.pop("_low_util", None)
    if plans:
        max_util = max(float(p["summary"].get("avg_utilization_pct") or 0.0) for p in plans)
        for p in plans:
            if abs(float(p["summary"].get("avg_utilization_pct") or 0.0) - max_util) < 0.051:
                p["tags"].insert(0, {"code": "best_util"})
                break
        min_cnt = min(int(p["summary"].get("container_count") or 0) for p in plans)
        for p in plans:
            if int(p["summary"].get("container_count") or 0) == min_cnt:
                p["tags"].append({"code": "fewest"})
                break
        costs = [p["summary"].get("total_cost") for p in plans]
        if costs and all(c is not None for c in costs):
            min_cost = min(float(c) for c in costs)
            for p in plans:
                if abs(float(p["summary"].get("total_cost") or 0.0) - min_cost) < 0.01:
                    p["tags"].append({"code": "lowest_cost"})
                    break
    return plans


def generate_plans(items, specs, selected_types, objective, freight=None, locked_bins=None,
                   time_limit=7.0, max_variants=5, collect=None):
    """Generate feasible plans only (all cargo loaded, no hard errors), including mixed equipment
    combinations, then attach competitiveness tags and rank the most competitive plans first."""
    selected = []
    for t in selected_types or []:
        if t in specs and t not in selected:
            selected.append(t)
    if not selected or not items:
        return []
    locked_bins = locked_bins or []
    fl = _freight_list(freight)
    combos = _search_combos(objective)
    plans = []
    seen_comp = {}
    total_start = time.time()
    deadline = total_start + max(8.0, min(24.0, time_limit * 2.4))
    max_keep = max(int(max_variants or 5), 6)

    def feasible(plan):
        if not plan or not plan.get("containers"):
            return False
        s = plan.get("summary") or {}
        return (s.get("unloaded_count", 0) == 0 and s.get("errors", 0) == 0
                and plan.get("status") != "infeasible")

    def register(plan):
        if not feasible(plan):
            return False
        comp = tuple(sorted(c["container_type"] for c in plan["containers"]))
        if isinstance(collect, dict):
            collect.setdefault("usable_types", set()).update(c["container_type"] for c in plan["containers"])
        if comp in seen_comp:
            idx = seen_comp[comp]
            old = plans[idx]
            nk = (plan["summary"].get("balance_penalty", 0.0), plan["summary"].get("warnings", 0))
            ok = (old["summary"].get("balance_penalty", 0.0), old["summary"].get("warnings", 0))
            if nk < ok:
                plans[idx] = plan
            return False
        seen_comp[comp] = len(plans)
        plans.append(plan)
        return True

    ref_v = {t: _ref_volume(specs[t]) for t in selected}
    ordered_sel = sorted(selected, key=lambda t: (-ref_v[t], t))
    feasible_counts = {}
    per_budget = 1.3 if len(items) <= 40 else 0.9

    # 1) homogeneous plan for every selected equipment type; infeasible ones are dropped
    for t in ordered_sel:
        if time.time() > deadline and plans:
            break
        best, strategy = _pack_best(items, specs, [t], locked_bins, combos, time_limit, per_budget)
        if not best:
            continue
        bins, unloaded, truncated = best
        if not bins and not unloaded:
            continue
        plan = build_plan(bins, unloaded, objective, "single", freight, items, locked_bins, strategy=strategy)
        if feasible(plan):
            feasible_counts[t] = plan["summary"]["container_count"]
            register(plan)

    # 2) greedy mixed preference (also covers cargo items that require different equipment types)
    if len(selected) > 1 and time.time() < deadline:
        if objective == "min_cost" and all(t in fl for t in selected):
            pref = sorted(selected, key=lambda t: fl[t] / max(ref_v[t], 0.1))
        else:
            pref = list(ordered_sel)
        best, strategy = _pack_best(items, specs, pref, locked_bins, combos, time_limit,
                                    max(0.9, per_budget * 0.75))
        if best:
            bins, unloaded, truncated = best
            if bins:
                plan = build_plan(bins, unloaded, objective, "mixed", freight, items, locked_bins, strategy=strategy)
                register(plan)

    # 3) explicit mixed compositions: 一大一小 / 两中 / 一大两小 / 两大一小 etc.
    if len(selected) > 1 and not locked_bins and time.time() < deadline:
        total_vol = sum(
            (float(it.get("length") or 0) * float(it.get("width") or 0) * float(it.get("height") or 0)) / 1e9
            for it in items)
        total_w = sum(float(it.get("weight") or 0) for it in items)
        if feasible_counts:
            n_min = min(feasible_counts.values())
        else:
            n_min = max(2, int(total_vol / max(max(ref_v.values()), 1e-6) + 0.999))
        n_min = max(1, int(n_min))
        if n_min >= 2:
            totals = sorted(set([n_min] + ([n_min + 1] if n_min + 1 <= 5 else [])))
            if n_min > 4:
                totals = [n_min]
            candidates = []
            seen_cand = set()
            orient_cache = {}
            for ai in range(len(ordered_sel)):
                A = ordered_sel[ai]
                nA = feasible_counts.get(A)
                for bi in range(ai + 1, len(ordered_sel)):
                    B = ordered_sel[bi]
                    nB = feasible_counts.get(B)
                    # If a type alone fits all cargo in one unit, pairing it trims back to that same plan.
                    if nA == 1 or nB == 1:
                        continue
                    for total in totals:
                        if total <= 2:
                            splits = [(1, 1)]
                        elif total == 3:
                            splits = [(2, 1), (1, 2)]
                        elif total == 4:
                            splits = [(3, 1), (2, 2), (1, 3)]
                        else:
                            splits = [(total - 1, 1), (total - 2, 2), (1, total - 1)]
                        for a, b in splits:
                            comp = [A] * a + [B] * b
                            key = tuple(sorted(comp, key=lambda t: (-ref_v[t], t)))
                            if key in seen_cand:
                                continue
                            seen_cand.add(key)
                            sum_ref = sum(ref_v[t] for t in comp)
                            if sum_ref + 0.05 < total_vol:
                                continue
                            lims = [effective_payload(specs[t]) for t in comp]
                            if all(l is not None for l in lims) and sum(lims) + 0.05 < total_w:
                                continue
                            if not _items_fit_comp(items, specs, comp, orient_cache):
                                continue
                            candidates.append(((len(comp), sum_ref), comp))
            # Try tighter (fewer units / higher expected utilisation) combinations first.
            candidates.sort(key=lambda x: (x[0][0], x[0][1]))
            for _priority, comp in candidates:
                if time.time() > deadline or len(plans) >= max_keep + 8:
                    break
                used, strategy = _pack_fixed_best(items, specs, comp, combos, 0.75)
                if not used:
                    continue
                plan = build_plan(used, [], objective, "mixed", freight, items, locked_bins, strategy=strategy)
                register(plan)

    if not plans:
        return []
    plans = _annotate_plans(plans, specs, selected, objective, max_keep)
    for i, p in enumerate(plans):
        p["name"] = f"Plan {chr(65 + i)}"
        p["plan_index"] = i
        p["recommended"] = (i == 0)
    return plans


def diagnose_equipment(items, specs, selected_types, usable_types=None):
    """Return selected equipment types that cannot be used, with per-item reasons.
    A type is considered usable if it appears in any feasible plan generated (even if that plan
    is later trimmed from the displayed list); otherwise items that exceed its bounds/door/payload
    are aggregated as reasons."""
    usable = set(usable_types or [])
    out = []
    for tid in selected_types or []:
        if tid in usable or tid not in specs:
            continue
        spec = specs[tid]
        L = float(spec.get("length") or 0.0)
        W = float(spec.get("width") or 0.0)
        H = float(spec.get("height") or 0.0)
        lim = effective_payload(spec)
        reasons = {}
        for it in items or []:
            attrs = normalize_attrs(it.get("attrs") if isinstance(it.get("attrs"), dict) else {})
            pad = pad_of(attrs)
            probe = dict(it)
            probe["attrs"] = attrs
            orients = allowed_orientations(probe)
            code = None
            if not orients:
                code = "unloaded_orientation"
            else:
                door_or = orientations_for_container(probe, spec)
                if not door_or:
                    code = "unloaded_door"
                else:
                    fits = False
                    for o in door_or:
                        if (o["dx"] + 2 * pad <= L + 0.01 and o["dy"] + 2 * pad <= W + 0.01
                                and o["dz"] <= H + 0.05):
                            fits = True
                            break
                    if not fits:
                        code = "unloaded_size"
                    elif lim is not None and float(it.get("weight") or 0.0) > lim + 0.05:
                        code = "unloaded_weight"
            if code:
                reasons.setdefault(code, []).append(str(it.get("pkg_no") or ""))
        if reasons:
            out.append({"id": tid, "reasons": [{"code": c, "packages": pkgs} for c, pkgs in reasons.items()]})
    return out


# ---------------------------------------------------------------------------
# Locked bins extraction helper
# ---------------------------------------------------------------------------

def normalize_locked_bins(raw, specs):
    """Validate/normalise locked payload sent by the client for re-optimisation.
    raw: [{container_type, placements:[...]}]"""
    out = []
    for lb in (raw or []):
        if not isinstance(lb, dict):
            continue
        tid = str(lb.get("container_type") or "")
        if tid not in specs:
            continue
        pls = []
        for p in (lb.get("placements") or []):
            if not isinstance(p, dict):
                continue
            try:
                item = {
                    "uid": str(p.get("uid")), "line_id": p.get("line_id"), "pkg_no": str(p.get("pkg_no") or ""),
                    "name": str(p.get("name") or ""), "po": str(p.get("po") or ""), "color": str(p.get("color") or "#4CA8F2"),
                    "weight": float(p.get("weight") or 0.0), "length": float(p.get("length") or 0.0),
                    "width": float(p.get("width") or 0.0), "height": float(p.get("height") or 0.0),
                    "x": float(p.get("x") or 0.0), "y": float(p.get("y") or 0.0), "z": float(p.get("z") or 0.0),
                    "dx": float(p.get("dx") or 0.0), "dy": float(p.get("dy") or 0.0), "dz": float(p.get("dz") or 0.0),
                    "yaw": int(round(float(p.get("yaw") or 0))) % 360, "up_face": str(p.get("up_face") or "top"),
                    "attrs": normalize_attrs(p.get("attrs") if isinstance(p.get("attrs"), dict) else {}),
                    "locked": True,
                }
            except Exception:
                continue
            pls.append(item)
        if pls:
            out.append({"container_type": tid, "placements": pls})
    return out


def plan_issue_messages(issues, lang="zh"):
    return [format_issue(x, lang) for x in issues or []]


def recompute_plan(plan, freight=None):
    """Re-validate every container of a plan after manual adjustments and refresh summary/status."""
    containers = plan.get("containers") or []
    for c in containers:
        spec = c.get("spec") or {}
        res = validate_container(spec, c.get("placements") or [])
        c["metrics"] = res["metrics"]
        c["issues"] = res["issues"]
        c["status"] = res["status"]
        c["errors"] = res["errors"]
        c["warnings"] = res["warnings"]
        # any layout re-validation invalidates a previous manual confirmation
        c.pop("ack_fingerprint", None)
        c["acknowledged"] = False
    objective = plan.get("objective") or "min_containers"
    unloaded = plan.get("unloaded") or []
    used_types = sorted(set(c["container_type"] for c in containers))
    old = plan.get("summary") or {}
    if freight is None:
        total_cost = old.get("total_cost")
    else:
        fl = _freight_list(freight)
        all_rates = all(t in fl for t in used_types) and len(used_types) > 0
        total_cost = round(sum(fl[c["container_type"]] for c in containers), 2) if (all_rates and containers) else None
    issues = []
    if any(u.get("reason") == "unloaded_time" for u in unloaded):
        issues.append({"code": "truncated_plan", "severity": "warning", "params": {}})
    if objective == "min_cost" and total_cost is None:
        issues.append({"code": "cost_missing", "severity": "warning", "params": {}})
    plan["issues"] = issues
    statuses = [c["status"] for c in containers]
    if any(u.get("reason") != "unloaded_time" for u in unloaded):
        statuses.append("infeasible")
    elif unloaded:
        statuses.append("confirm")
    if issues:
        statuses.append("confirm")
    loaded_weight = sum(c["metrics"]["total_weight_kg"] for c in containers)
    loaded_vol = sum(c["metrics"]["cargo_volume_m3"] for c in containers)
    ref_vol = sum(c["metrics"]["reference_volume_m3"] for c in containers)
    avg_util = round(loaded_vol / ref_vol * 100.0, 1) if ref_vol > 0 else 0.0
    balance_pen = 0.0
    if containers:
        for c in containers:
            m = c["metrics"]
            L = max(m["internal_length_mm"], 1e-6)
            W = max(m["internal_width_mm"], 1e-6)
            if m["total_weight_kg"] > 0:
                balance_pen += abs(m["cg_mm"][0] - L / 2.0) / (L / 2.0) + 0.5 * abs(m["cg_mm"][1] - W / 2.0) / (W / 2.0)
        balance_pen = balance_pen / len(containers)
    summary = dict(old)
    summary.update({
        "container_count": len(containers),
        "container_types": [c["container_type"] for c in containers],
        "loaded_packages": sum(c["metrics"]["package_count"] for c in containers),
        "unloaded_count": len(unloaded),
        "loaded_volume_m3": round(loaded_vol, 4),
        "loaded_weight_kg": round(loaded_weight, 2),
        "avg_utilization_pct": avg_util,
        "total_cost": total_cost,
        "balance_penalty": round(balance_pen, 4),
        "errors": sum(c.get("errors", 0) for c in containers) + sum(1 for x in issues if x["severity"] == "error"),
        "warnings": sum(c.get("warnings", 0) for c in containers) + sum(1 for x in issues if x["severity"] == "warning"),
        "status": overall_status(statuses),
    })
    plan["summary"] = summary
    plan["status"] = summary["status"]
    return plan


def _refresh_plan_status(plan):
    containers = plan.get("containers") or []
    statuses = [c.get("status") or "confirm" for c in containers]
    unloaded = plan.get("unloaded") or []
    if any(u.get("reason") != "unloaded_time" for u in unloaded):
        statuses.append("infeasible")
    elif any(u.get("reason") == "unloaded_time" for u in unloaded):
        statuses.append("confirm")
    if plan.get("issues"):
        statuses.append("confirm")
    st = overall_status(statuses)
    summary = plan.get("summary")
    if not isinstance(summary, dict):
        summary = {}
        plan["summary"] = summary
    summary["status"] = st
    plan["status"] = st
    return st


def apply_acknowledgement(plan, container_index=None, confirm=True):
    """Mark a container's warning-only validation result as manually confirmed (or revoke it).
    confirmations are only allowed when there are no errors; issue list is kept for audit."""
    containers = plan.get("containers") or []
    if container_index is not None:
        try:
            idx = int(container_index)
        except Exception:
            return False
        if idx < 0 or idx >= len(containers):
            return False
        targets = [containers[idx]]
    else:
        targets = list(containers)
    touched = False
    for c in targets:
        has_err = (c.get("errors") or 0) > 0
        has_warn = (c.get("warnings") or 0) > 0
        if confirm:
            if has_err or not has_warn:
                if container_index is not None:
                    return False
                continue
            c["ack_fingerprint"] = warning_fingerprint(c.get("issues") or [])
            c["acknowledged"] = True
            c["status"] = "confirmed"
            touched = True
        else:
            if c.get("acknowledged") or c.get("status") == "confirmed":
                c.pop("ack_fingerprint", None)
                c["acknowledged"] = False
                c["status"] = "infeasible" if has_err else ("confirm" if has_warn else "feasible")
                touched = True
    if not touched:
        if container_index is not None:
            return False
    _refresh_plan_status(plan)
    return True


# ---------------------------------------------------------------------------
# Automatic centre-of-gravity balancing
# ---------------------------------------------------------------------------

def _cg_stats(res):
    m = res.get("metrics") or {}
    L = float(m.get("internal_length_mm") or 0.0)
    W = float(m.get("internal_width_mm") or 0.0)
    cg = m.get("cg_mm") or [0.0, 0.0, 0.0]
    long_pct = abs(float(cg[0]) - L / 2.0) / (L / 2.0) * 100.0 if L > 0 else 0.0
    width_pct = abs(float(cg[1]) - W / 2.0) / (W / 2.0) * 100.0 if W > 0 else 0.0
    return {
        "long_pct": round(long_pct, 2),
        "width_pct": round(width_pct, 2),
        "long_limit": CG_LONG_LIMIT_PCT,
        "width_limit": CG_WIDTH_LIMIT_PCT,
        "within": bool(long_pct <= CG_LONG_LIMIT_PCT + 1e-9 and width_pct <= CG_WIDTH_LIMIT_PCT + 1e-9),
        "cg_mm": [round(float(v), 1) for v in cg],
    }


def _cg_candidate_score(res):
    st = _cg_stats(res)
    over = 0 if st["within"] else 1
    ratio = max(st["long_pct"] / CG_LONG_LIMIT_PCT, st["width_pct"] / CG_WIDTH_LIMIT_PCT)
    return (over, round(ratio, 5), round(st["long_pct"] + st["width_pct"], 4), int(res.get("warnings") or 0))


def balance_container(plan, container_index, time_limit=1.5, freight=None):
    """Try to reduce the CG deviation of one container while keeping every hard constraint.

    Candidates: (1) translate the whole (or unlocked) layout inside available clearances so
    the centre of gravity moves toward the geometric centre; (2) deterministic re-packing with
    balanced / width-first / compact strategies and several cargo orderings.  The best feasible
    candidate (no errors) is applied.  The result explicitly distinguishes "balanced" (both
    deviations now within thresholds), "improved" (better but still over threshold),
    "unchanged", "no_feasible_layout" and "already_ok".
    """
    containers = plan.get("containers") or []
    try:
        idx = int(container_index)
    except Exception:
        return None
    if idx < 0 or idx >= len(containers):
        return None
    c = containers[idx]
    spec = c.get("spec") or {}
    raw = [strip_internal(p) for p in (c.get("placements") or [])]
    cur_res = validate_container(spec, raw)
    initial = _cg_stats(cur_res)
    initial["errors"] = cur_res["errors"]
    initial["warnings"] = cur_res["warnings"]
    if cur_res["errors"] == 0 and initial["within"]:
        return {"status": "already_ok", "applied": False, "initial": initial, "final": initial,
                "tried": 0, "feasible": 0, "method": ""}
    if raw and all(p.get("locked") for p in raw):
        return {"status": "no_feasible_layout", "applied": False, "initial": initial,
                "final": initial, "tried": 0, "feasible": 0, "method": ""}

    L = float(spec.get("length") or 0.0)
    W = float(spec.get("width") or 0.0)
    tried = 0
    feasible = 0
    best = None

    def consider(placements, label):
        nonlocal tried, feasible, best
        tried += 1
        clean = [strip_internal(p) for p in placements]
        res = validate_container(spec, clean)
        if res["errors"] > 0:
            return
        feasible += 1
        sc = _cg_candidate_score(res)
        if best is None or sc < best[0]:
            best = (sc, clean, res, label)

    # --- candidate family 1: translate layout toward centred CG -------------------------
    if raw and L > 0 and W > 0:
        total_w = sum(float(p.get("weight") or 0.0) for p in raw)
        cg = cur_res.get("metrics", {}).get("cg_mm") or [0.0, 0.0, 0.0]
        unlocked_idx = [i for i, p in enumerate(raw) if not p.get("locked")]
        subsets = []
        if not any(p.get("locked") for p in raw):
            subsets = [list(range(len(raw)))]
        elif unlocked_idx:
            subsets = [unlocked_idx]
        for subset in subsets:
            sub_w = sum(float(raw[i].get("weight") or 0.0) for i in subset)
            if total_w <= 0 or sub_w <= 0 or not subset:
                continue
            lo_x = -1e18
            hi_x = 1e18
            lo_y = -1e18
            hi_y = 1e18
            for i in subset:
                p = raw[i]
                pad = pad_of(normalize_attrs(p.get("attrs") if isinstance(p.get("attrs"), dict) else {}))
                x = float(p.get("x") or 0.0)
                y = float(p.get("y") or 0.0)
                dx = float(p.get("dx") or 0.0)
                dy = float(p.get("dy") or 0.0)
                lo_x = max(lo_x, pad - x)
                hi_x = min(hi_x, L - pad - (x + dx))
                lo_y = max(lo_y, pad - y)
                hi_y = min(hi_y, W - pad - (y + dy))
            if lo_x > hi_x + 1e-6 or lo_y > hi_y + 1e-6:
                continue
            need_x = (L / 2.0 - float(cg[0])) * (total_w / sub_w)
            need_y = (W / 2.0 - float(cg[1])) * (total_w / sub_w)
            ddx = max(lo_x, min(hi_x, need_x))
            ddy = max(lo_y, min(hi_y, need_y))
            for sx, sy, label in ((ddx, ddy, "shift_xy"), (ddx, 0.0, "shift_x"), (0.0, ddy, "shift_y")):
                if abs(sx) < 1e-6 and abs(sy) < 1e-6:
                    continue
                cand = [dict(p) for p in raw]
                for i in subset:
                    cand[i]["x"] = round(float(cand[i]["x"]) + sx, 2)
                    cand[i]["y"] = round(float(cand[i]["y"]) + sy, 2)
                consider(cand, label)

    # --- candidate family 2: deterministic re-packing with balanced strategies ----------
    cid = str(spec.get("id") or c.get("container_type") or "")
    if cid and raw:
        items = []
        for p in raw:
            items.append({
                "uid": str(p.get("uid") or ""),
                "line_id": p.get("line_id"),
                "pkg_no": str(p.get("pkg_no") or ""),
                "name": str(p.get("name") or ""),
                "po": str(p.get("po") or ""),
                "color": str(p.get("color") or "#4CA8F2"),
                "weight": float(p.get("weight") or 0.0),
                "length": float(p.get("length") or p.get("dx") or 0.0),
                "width": float(p.get("width") or p.get("dy") or 0.0),
                "height": float(p.get("height") or p.get("dz") or 0.0),
                "attrs": normalize_attrs(p.get("attrs") if isinstance(p.get("attrs"), dict) else {}),
            })
        locked_pl = [p for p in raw if p.get("locked")]
        locked_bins = [{"container_type": cid, "placements": locked_pl}] if locked_pl else []
        combos = [("balanced", "weight"), ("balanced", "volume"), ("balanced", "maxdim"),
                  ("balanced", "area"), ("wide", "weight"), ("balanced", "area_weight"),
                  ("compact", "weight"), ("easy", "weight")]
        start = time.time()
        budget = max(0.4, float(time_limit or 1.5))
        for strategy, order_name in combos:
            if time.time() - start > budget:
                break
            remaining = max(0.2, budget - (time.time() - start))
            ordered = _order_items(items, order_name)
            bins, unloaded, truncated = pack_into_bins(
                ordered, {cid: spec}, [cid], locked_bins, strategy, remaining)
            if truncated or unloaded or len(bins) != 1:
                continue
            cand = [strip_internal(p) for p in bins[0].placed]
            if {str(p.get("uid")) for p in cand} != {str(p.get("uid")) for p in raw}:
                continue
            consider(cand, f"repack_{strategy}_{order_name}")

    if best is None:
        return {"status": "no_feasible_layout", "applied": False, "initial": initial,
                "final": initial, "tried": tried, "feasible": feasible, "method": ""}

    best_score, best_placements, best_res, label = best
    base_score = _cg_candidate_score(cur_res) if cur_res["errors"] == 0 else (2, 999.0, 999.0, 999)
    if cur_res["errors"] == 0 and not (best_score < base_score):
        return {"status": "unchanged", "applied": False, "initial": initial, "final": initial,
                "tried": tried, "feasible": feasible, "method": ""}

    c["placements"] = best_placements
    recompute_plan(plan, freight)
    c2 = plan["containers"][idx]
    final = _cg_stats({"metrics": c2.get("metrics") or {}})
    final["errors"] = c2.get("errors", 0)
    final["warnings"] = c2.get("warnings", 0)
    status = "balanced" if (final["within"] and final["errors"] == 0) else "improved"
    return {"status": status, "applied": True, "initial": initial, "final": final,
            "tried": tried, "feasible": feasible, "method": label}
