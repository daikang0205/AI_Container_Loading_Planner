"""Small SVG -> PDF vector renderer for company logos (paths, basic shapes and text).

Supports the common flat-logo subset: viewBox, groups with transforms, path (M/L/H/V/C/S/Q/T/A/Z),
rect (incl. rounded), circle, ellipse, line, polyline, polygon, basic text, fill/stroke colours
and opacity approximated on a white background. Unsupported features are ignored gracefully.
"""
import math
import re
import xml.etree.ElementTree as ET

from .pdfwriter import blend

NAMED = {
    "black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "green": "#008000", "blue": "#0000FF",
    "yellow": "#FFFF00", "orange": "#FFA500", "purple": "#800080", "gray": "#808080", "grey": "#808080",
    "silver": "#C0C0C0", "navy": "#000080", "teal": "#008080", "maroon": "#800000", "lime": "#00FF00",
    "aqua": "#00FFFF", "cyan": "#00FFFF", "fuchsia": "#FF00FF", "magenta": "#FF00FF", "olive": "#808000",
    "gold": "#FFD700", "darkblue": "#00008B", "darkred": "#8B0000", "darkgreen": "#006400",
    "lightgray": "#D3D3D3", "lightgrey": "#D3D3D3", "darkgray": "#A9A9A9", "darkgrey": "#A9A9A9",
}


def parse_color(value):
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in ("", "none", "transparent"):
        return None
    if s in NAMED:
        return NAMED[s]
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) >= 6:
            try:
                int(h[:6], 16)
                return "#" + h[:6].upper()
            except Exception:
                return None
    m = re.match(r"rgba?\(([^)]+)\)", s)
    if m:
        parts = [p.strip() for p in re.split(r"[,/\s]+", m.group(1)) if p.strip()]
        if len(parts) >= 3:
            vals = []
            for p in parts[:3]:
                try:
                    if p.endswith("%"):
                        vals.append(float(p[:-1]) * 2.55)
                    else:
                        vals.append(float(p))
                except Exception:
                    vals.append(0)
            return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in vals)
    return None


# --------------------------------------------------------------------------
# affine matrices (a,b,c,d,e,f): x' = a*x + c*y + e ; y' = b*x + d*y + f
# --------------------------------------------------------------------------

def mat_mul(m1, m2):
    """m1 after m2."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def apply_m(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def parse_transform(s):
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not s:
        return m
    for name, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", s):
        nums = [float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", args)]
        t = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        if name == "matrix" and len(nums) >= 6:
            t = tuple(nums[:6])
        elif name == "translate" and nums:
            t = (1.0, 0.0, 0.0, 1.0, nums[0], nums[1] if len(nums) > 1 else 0.0)
        elif name == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) > 1 else sx
            t = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif name == "rotate" and nums:
            a = math.radians(nums[0])
            ca, sa = math.cos(a), math.sin(a)
            r = (ca, sa, -sa, ca, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                t = mat_mul((1, 0, 0, 1, cx, cy), mat_mul(r, (1, 0, 0, 1, -cx, -cy)))
            else:
                t = r
        elif name == "skewX" and nums:
            t = (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif name == "skewY" and nums:
            t = (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)
        m = mat_mul(m, t)
    return m


def _len_attr(v, default=0.0):
    if v is None:
        return default
    s = str(v).strip().lower()
    m = re.match(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", s)
    val = float(m.group(0)) if m else default
    if s.endswith("mm"):
        return val * 3.779527559
    if s.endswith("pt"):
        return val * 1.333333333
    return val


# --------------------------------------------------------------------------
# path parsing
# --------------------------------------------------------------------------

def _arc_to_cubics(x1, y1, rx, ry, phi_deg, large_arc, sweep, x2, y2):
    """Convert SVG elliptical arc to a list of cubic bezier tuples (c1x,c1y,c2x,c2y,x,y)."""
    if rx == 0 or ry == 0 or (abs(x1 - x2) < 1e-12 and abs(y1 - y2) < 1e-12):
        return [(x1, y1, x2, y2, x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg % 360.0)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx2 + sp * dy2
    y1p = -sp * dx2 + cp * dy2
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    if den == 0:
        return [(x1, y1, x2, y2, x2, y2)]
    coef = math.sqrt(max(0.0, num / den))
    if large_arc == sweep:
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0

    def angle(ux, uy, vx, vy):
        dot = ux * vx + uy * vy
        ln = math.hypot(ux, uy) * math.hypot(vx, vy)
        if ln == 0:
            return 0.0
        a = math.acos(max(-1.0, min(1.0, dot / ln)))
        if ux * vy - uy * vx < 0:
            a = -a
        return a

    theta1 = angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dtheta = angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dtheta > 0:
        dtheta -= 2 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2 * math.pi
    segs = max(1, int(math.ceil(abs(dtheta) / (math.pi / 2.0) - 1e-9)))
    delta = dtheta / segs
    t = (4.0 / 3.0) * math.tan(delta / 4.0)
    out = []
    th = theta1
    for _ in range(segs):
        c1 = math.cos(th)
        s1 = math.sin(th)
        th2 = th + delta
        c2 = math.cos(th2)
        s2 = math.sin(th2)
        p1 = (c1 - t * s1, s1 + t * c1)
        p2 = (c2 + t * s2, s2 - t * c2)
        pe = (c2, s2)
        pts = []
        for (ux, uy) in (p1, p2, pe):
            ex, ey = rx * ux, ry * uy
            pts.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
        out.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], pts[2][0], pts[2][1]))
        th = th2
    return out


_NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")


def parse_path(d):
    """Parse SVG path data into absolute commands: ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x,y) ('Z',)."""
    if not d:
        return []
    tks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", str(d))
    i = 0
    n = len(tks)
    cmds = []
    cx = cy = 0.0
    sx = sy = 0.0
    prev_cmd = ""
    last_ctrl = None
    cmd = ""
    while i < n:
        t = tks[i]
        if t.isalpha():
            cmd = t
            i += 1
        else:
            if not cmd:
                break
            if cmd in "Mm":
                cmd = "L" if cmd == "M" else "l"
            elif cmd in "Zz":
                break

        def take(k):
            nonlocal i
            if i + k > n:
                return None
            vals = []
            for _ in range(k):
                try:
                    vals.append(float(tks[i]))
                except Exception:
                    return None
                i += 1
            return vals

        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = (cx, cy) if rel else (0.0, 0.0)
        if C == "M":
            v = take(2)
            if v is None:
                break
            cx, cy = v[0] + ox, v[1] + oy
            sx, sy = cx, cy
            cmds.append(("M", cx, cy))
            last_ctrl = None
            prev_cmd = cmd
            cmd = "l" if rel else "L"
        elif C == "L":
            v = take(2)
            if v is None:
                break
            cx, cy = v[0] + ox, v[1] + oy
            cmds.append(("L", cx, cy))
            last_ctrl = None
            prev_cmd = cmd
        elif C == "H":
            v = take(1)
            if v is None:
                break
            cx = v[0] + (cx if rel else 0.0)
            cmds.append(("L", cx, cy))
            last_ctrl = None
            prev_cmd = cmd
        elif C == "V":
            v = take(1)
            if v is None:
                break
            cy = v[0] + (cy if rel else 0.0)
            cmds.append(("L", cx, cy))
            last_ctrl = None
            prev_cmd = cmd
        elif C == "C":
            v = take(6)
            if v is None:
                break
            p = [(v[0] + ox, v[1] + oy), (v[2] + ox, v[3] + oy), (v[4] + ox, v[5] + oy)]
            cmds.append(("C", p[0][0], p[0][1], p[1][0], p[1][1], p[2][0], p[2][1]))
            last_ctrl = p[1]
            cx, cy = p[2]
            prev_cmd = cmd
        elif C == "S":
            v = take(4)
            if v is None:
                break
            if last_ctrl is not None and prev_cmd.upper() in ("C", "S"):
                c1 = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1])
            else:
                c1 = (cx, cy)
            p1 = (v[0] + ox, v[1] + oy)
            p2 = (v[2] + ox, v[3] + oy)
            cmds.append(("C", c1[0], c1[1], p1[0], p1[1], p2[0], p2[1]))
            last_ctrl = p1
            cx, cy = p2
            prev_cmd = cmd
        elif C == "Q":
            v = take(4)
            if v is None:
                break
            q = (v[0] + ox, v[1] + oy)
            p = (v[2] + ox, v[3] + oy)
            c1 = (cx + 2.0 / 3.0 * (q[0] - cx), cy + 2.0 / 3.0 * (q[1] - cy))
            c2 = (p[0] + 2.0 / 3.0 * (q[0] - p[0]), p[1] + 2.0 / 3.0 * (q[1] - p[1]))
            cmds.append(("C", c1[0], c1[1], c2[0], c2[1], p[0], p[1]))
            last_ctrl = q
            cx, cy = p
            prev_cmd = cmd
        elif C == "T":
            v = take(2)
            if v is None:
                break
            if last_ctrl is not None and prev_cmd.upper() in ("Q", "T"):
                q = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1])
            else:
                q = (cx, cy)
            p = (v[0] + ox, v[1] + oy)
            c1 = (cx + 2.0 / 3.0 * (q[0] - cx), cy + 2.0 / 3.0 * (q[1] - cy))
            c2 = (p[0] + 2.0 / 3.0 * (q[0] - p[0]), p[1] + 2.0 / 3.0 * (q[1] - p[1]))
            cmds.append(("C", c1[0], c1[1], c2[0], c2[1], p[0], p[1]))
            last_ctrl = q
            cx, cy = p
            prev_cmd = cmd
        elif C == "A":
            v = take(7)
            if v is None:
                break
            rx, ry, rot, la, sw, x2, y2 = v
            x2 = x2 + ox
            y2 = y2 + oy
            for seg in _arc_to_cubics(cx, cy, rx, ry, rot, int(la) != 0, int(sw) != 0, x2, y2):
                cmds.append(("C", seg[0], seg[1], seg[2], seg[3], seg[4], seg[5]))
            cx, cy = x2, y2
            last_ctrl = None
            prev_cmd = cmd
        elif C == "Z":
            cmds.append(("Z",))
            cx, cy = sx, sy
            last_ctrl = None
            prev_cmd = cmd
            cmd = ""
        else:
            break
    return cmds


def _shape_to_cmds(tag, el):
    def f(name, default=0.0):
        v = el.get(name)
        if v is None:
            return default
        m = _NUM_RE.search(str(v).replace(",", " "))
        return float(m.group(0)) if m else default

    t = tag.lower()
    if t == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        if w <= 0 or h <= 0:
            return []
        rx = f("rx", None) if el.get("rx") is not None else (f("ry", 0.0) if el.get("ry") is not None else 0.0)
        ry = f("ry", None) if el.get("ry") is not None else rx
        rx = min(max(rx or 0.0, 0.0), w / 2.0)
        ry = min(max(ry or 0.0, 0.0), h / 2.0)
        if rx <= 0 or ry <= 0:
            return [("M", x, y), ("L", x + w, y), ("L", x + w, y + h), ("L", x, y + h), ("Z",)]
        k = 0.5522847498
        return [
            ("M", x + rx, y), ("L", x + w - rx, y),
            ("C", x + w - rx + k * rx, y, x + w, y + ry - k * ry, x + w, y + ry),
            ("L", x + w, y + h - ry),
            ("C", x + w, y + h - ry + k * ry, x + w - rx + k * rx, y + h, x + w - rx, y + h),
            ("L", x + rx, y + h),
            ("C", x + rx - k * rx, y + h, x, y + h - ry + k * ry, x, y + h - ry),
            ("L", x, y + ry),
            ("C", x, y + ry - k * ry, x + rx - k * rx, y, x + rx, y),
            ("Z",),
        ]
    if t in ("circle", "ellipse"):
        cx, cy = f("cx"), f("cy")
        if t == "circle":
            rx = ry = f("r")
        else:
            rx, ry = f("rx"), f("ry")
        if rx <= 0 or ry <= 0:
            return []
        k = 0.5522847498
        return [
            ("M", cx + rx, cy),
            ("C", cx + rx, cy + k * ry, cx + k * rx, cy + ry, cx, cy + ry),
            ("C", cx - k * rx, cy + ry, cx - rx, cy + k * ry, cx - rx, cy),
            ("C", cx - rx, cy - k * ry, cx - k * rx, cy - ry, cx, cy - ry),
            ("C", cx + k * rx, cy - ry, cx + rx, cy - k * ry, cx + rx, cy),
            ("Z",),
        ]
    if t == "line":
        return [("M", f("x1"), f("y1")), ("L", f("x2"), f("y2"))]
    if t in ("polyline", "polygon"):
        nums = [float(x) for x in _NUM_RE.findall(str(el.get("points") or ""))]
        pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if len(pts) < 2:
            return []
        cmds = [("M", pts[0][0], pts[0][1])] + [("L", p[0], p[1]) for p in pts[1:]]
        if t == "polygon":
            cmds.append(("Z",))
        return cmds
    if t == "path":
        return parse_path(el.get("d") or "")
    return []


def _parse_style_attr(s):
    out = {}
    if not s:
        return out
    for part in str(s).split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _opacity_blend(color, opacity):
    if color is None:
        return None
    op = max(0.0, min(1.0, opacity))
    if op >= 0.999:
        return color
    return blend("#FFFFFF", color, op)


def render_svg(doc, svg_source, x, y, w, h):
    """Render SVG (bytes/str/path) into rect (x,y,w,h) in top-left PDF coordinates, aspect preserved."""
    if isinstance(svg_source, str) and ("<svg" not in svg_source) and len(svg_source) < 500:
        try:
            with open(svg_source, "rb") as f:
                data = f.read()
        except Exception:
            data = svg_source.encode("utf-8")
    elif isinstance(svg_source, bytes):
        data = svg_source
    else:
        data = str(svg_source).encode("utf-8")
    # strip BOM / XML declaration handled by parser; remove DOCTYPE for safety
    txt = data.decode("utf-8", errors="replace")
    txt = re.sub(r"<!DOCTYPE[^>]*>", "", txt)
    root = ET.fromstring(txt)

    def local(tag):
        return tag.split("}")[-1] if isinstance(tag, str) else ""

    if local(root.tag) != "svg":
        # find nested svg
        found = None
        for el in root.iter():
            if local(el.tag) == "svg":
                found = el
                break
        if found is None:
            raise ValueError("Not an SVG document")
        root = found
    vb = root.get("viewBox")
    if vb:
        nums = [float(v) for v in re.split(r"[,\s]+", vb.strip()) if v]
        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
            vx, vy, vw, vh = nums
        else:
            vx, vy, vw, vh = 0.0, 0.0, 100.0, 100.0
    else:
        vw = _len_attr(root.get("width"), 100.0) or 100.0
        vh = _len_attr(root.get("height"), 100.0) or 100.0
        vx, vy = 0.0, 0.0
    scale = min(float(w) / vw, float(h) / vh)
    ox = float(x) + (float(w) - vw * scale) / 2.0 - vx * scale
    oy = float(y) + (float(h) - vh * scale) / 2.0 - vy * scale
    root_m = (scale, 0.0, 0.0, scale, ox, oy)

    doc.clip_rect(float(x), float(y), float(w), float(h))

    default_style = {"fill": "#000000", "stroke": None, "stroke-width": 1.0, "fill-opacity": 1.0,
                     "stroke-opacity": 1.0, "opacity": 1.0, "font-size": 12.0, "font-weight": "normal"}

    def eff_style(el, parent):
        st = dict(parent)
        attrs = {
            "fill": el.get("fill"), "stroke": el.get("stroke"), "stroke-width": el.get("stroke-width"),
            "fill-opacity": el.get("fill-opacity"), "stroke-opacity": el.get("stroke-opacity"),
            "opacity": el.get("opacity"), "font-size": el.get("font-size"),
            "font-weight": el.get("font-weight"), "font-family": el.get("font-family"),
        }
        css = _parse_style_attr(el.get("style"))
        for k in list(attrs.keys()):
            if k in css:
                attrs[k] = css[k]
        if attrs["fill"] is not None:
            st["fill"] = parse_color(attrs["fill"])
        if attrs["stroke"] is not None:
            st["stroke"] = parse_color(attrs["stroke"])
        for k in ("stroke-width", "fill-opacity", "stroke-opacity", "opacity", "font-size"):
            if attrs.get(k) not in (None, ""):
                try:
                    st[k] = float(_NUM_RE.search(str(attrs[k]).replace("px", "")).group(0))
                except Exception:
                    pass
        if attrs.get("font-weight"):
            st["font-weight"] = str(attrs["font-weight"]).lower()
        return st

    def walk(el, parent_m, parent_style, depth=0):
        if depth > 30:
            return
        tag = local(el.tag)
        if tag in ("defs", "clipPath", "mask", "title", "desc", "metadata", "style", "linearGradient",
                   "radialGradient", "filter", "pattern", "symbol", "marker"):
            return
        st = eff_style(el, parent_style)
        m = mat_mul(parent_m, parse_transform(el.get("transform")))
        if tag in ("svg", "g", "a", "switch"):
            for child in list(el):
                walk(child, m, st, depth + 1)
            return
        if tag == "use":
            return
        if tag == "text":
            txt_content = "".join(el.itertext()).strip()
            if not txt_content:
                return
            tx = _len_attr(el.get("x"), 0.0)
            ty = _len_attr(el.get("y"), 0.0)
            px, py = apply_m(m, tx, ty)
            det = abs(m[0] * m[3] - m[1] * m[2])
            fs = max(1.0, st.get("font-size", 12.0) * math.sqrt(det))
            fill = _opacity_blend(st.get("fill") or "#000000", st.get("opacity", 1.0) * st.get("fill-opacity", 1.0))
            style_name = "bold" if ("bold" in str(st.get("font-weight", "")) or str(st.get("font-weight", "")).isdigit() and int(str(st.get("font-weight"))) >= 600) else "regular"
            anchor = el.get("text-anchor") or "start"
            align = {"middle": "center", "end": "right"}.get(anchor, "left")
            if fill is not None:
                doc.text(px, py, txt_content, size=fs, style=style_name, color=fill, align=align)
            return
        cmds = _shape_to_cmds(tag, el)
        if not cmds:
            return
        # transform to PDF coords
        out = []
        for c in cmds:
            if c[0] == "Z":
                out.append(("Z",))
            elif c[0] in ("M", "L"):
                px, py = apply_m(m, c[1], c[2])
                out.append((c[0], px, py))
            elif c[0] == "C":
                p1 = apply_m(m, c[1], c[2])
                p2 = apply_m(m, c[3], c[4])
                p3 = apply_m(m, c[5], c[6])
                out.append(("C", p1[0], p1[1], p2[0], p2[1], p3[0], p3[1]))
        scale_det = math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
        op = st.get("opacity", 1.0)
        fill = _opacity_blend(st.get("fill"), op * st.get("fill-opacity", 1.0)) if tag != "line" else None
        if tag in ("line", "polyline") and st.get("stroke") is None and tag == "line":
            fill = None
        stroke = _opacity_blend(st.get("stroke"), op * st.get("stroke-opacity", 1.0))
        lw = max(0.05, st.get("stroke-width", 1.0) * scale_det)
        closed = any(c[0] == "Z" for c in cmds) or tag in ("polygon", "rect", "circle", "ellipse")
        if tag == "path":
            closed = any(c[0] == "Z" for c in cmds)
        if tag == "polyline":
            closed = False
        doc.draw_path(out, fill=fill, stroke=stroke, lw=lw, evenodd=False)
        if closed and fill is not None and stroke is None and not any(c[0] == "Z" for c in cmds):
            pass

    for child in list(root):
        walk(child, root_m, default_style, 0)
    doc.raw("Q")
