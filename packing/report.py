"""Visual PDF report generator (A4 portrait, zh / en / es / ru).

Layout per container:
  * Summary / table / orthographic views page(s)
  * Large 3D isometric views (2 angles) + top view + legends + validation notes
Plus a final plan summary page with unloaded cargo and disclaimers.
All views are generated from the same final placement model.
"""
import math
import os

from . import ALGORITHM_NAME, ALGORITHM_VERSION
from .i18n import LANG_NAMES, T, format_issue, tr
from .model import normalize_attrs
from .pdfwriter import (
    A4_H, A4_W, PDFDoc, blend, darken, hex_to_rgb, jpeg_info, decode_png, lighten, rgb_to_hex,
)
from .svgrender import render_svg

# palette
NAVY = "#16324F"
INK = "#1B2430"
MUTED = "#66758C"
LINE = "#E2E7EF"
CARD_BG = "#F6F8FB"
ACCENT = "#0E9F8A"
PRIMARY = "#1F6FEB"

STATUS_COLORS = {
    "feasible": {"bg": "#E3F6EE", "fg": "#0B7A55", "dot": "#16A36A"},
    "confirmed": {"bg": "#E8F1FD", "fg": "#1F5FA8", "dot": "#1F6FEB"},
    "confirm": {"bg": "#FFF2D2", "fg": "#8F5F00", "dot": "#E0A100"},
    "infeasible": {"bg": "#FDE7E7", "fg": "#B42318", "dot": "#E5484D"},
}

ICON_COLORS = {
    "up": "#1F6FEB", "bottom": "#1F6FEB", "floor": "#7C4DDB", "rot": "#0E8A6B", "norot": "#66758C",
    "flip": "#B45309", "noflip": "#B42318", "tilt": "#B45309", "notilt": "#66758C",
    "stack": "#0E8A6B", "nostack": "#B42318", "topload": "#B45309", "topload_unknown": "#B45309",
    "fragile": "#B42318", "gap": "#7C4DDB", "nocontact": "#B42318", "sametype": "#7C3AED",
}

LEGEND_ORDER = [
    ("up", "legend_up", None), ("bottom", "legend_bottom_icon", None), ("floor", "legend_floor_icon", None),
    ("rot", "legend_rot_icon", None), ("norot", "legend_norot_icon", None),
    ("flip", "legend_flip_icon", None), ("noflip", "legend_noflip_icon", None),
    ("tilt", "legend_tilt_icon", None), ("notilt", "legend_notilt_icon", None),
    ("stack", "legend_stack_icon", "3"), ("nostack", "legend_nostack_icon", None), ("sametype", "legend_same_type_icon", None),
    ("topload", "legend_topload_icon", "500kg"), ("topload_unknown", "legend_topload_unknown_icon", None),
    ("fragile", "legend_fragile_icon", None), ("gap", "legend_gap_icon", "20mm"), ("nocontact", "legend_nocontact_icon", None),
]


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------

def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    l = math.sqrt(_dot(a, a))
    if l < 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / l, a[1] / l, a[2] / l)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


class OrthoCam:
    def __init__(self, spec, yaw_deg, pitch_deg, top=False):
        self.L = float(spec["length"])
        self.W = float(spec["width"])
        self.H = float(spec["height"])
        self.center = (self.L / 2.0, self.W / 2.0, self.H / 2.0)
        if top:
            self.v = (0.0, 0.0, 1.0)
            self.right = (1.0, 0.0, 0.0)
            self.up = (0.0, 1.0, 0.0)
        else:
            yaw = math.radians(yaw_deg)
            pitch = math.radians(pitch_deg)
            v = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch))
            f = (-v[0], -v[1], -v[2])
            r = _norm(_cross(f, (0.0, 0.0, 1.0)))
            u = _cross(r, f)
            self.v = v
            self.right = r
            self.up = u

    def project_raw(self, P):
        rel = _sub(P, self.center)
        return (_dot(rel, self.right), _dot(rel, self.up), _dot(rel, self.v))


def _face_fill(base, normal):
    light = _norm((-0.35, -0.55, 0.78))
    inten = 0.80 + 0.20 * max(0.0, _dot(normal, light))
    pastel = blend(base, "#FFFFFF", 0.34)
    r, g, b = hex_to_rgb(pastel)
    return rgb_to_hex((min(1.0, r * inten), min(1.0, g * inten), min(1.0, b * inten)))


_BOX_FACES = [
    # corner indices into [(x,y,z) x 0/1] ordered as (ix,iy,iz)
    ((0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1), (-1, 0, 0)),   # x-
    ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1), (1, 0, 0)),     # x+
    ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1), (0, -1, 0)),    # y-
    ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1), (0, 1, 0)),     # y+
    ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, -1)),    # z-
    ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (0, 0, 1)),     # z+
]


def _poly_area(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _point_in_poly(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


# ---------------------------------------------------------------------------
# icon drawing
# ---------------------------------------------------------------------------

def draw_icon(doc, kind, x, y, label=None, icon_only=False):
    """Draw a 10x10 restriction icon at top-left (x,y); returns total width consumed."""
    c = ICON_COLORS.get(kind, INK)
    s = 10.0
    if kind in ("up", "bottom"):
        doc.round_rect(x + 0.8, y + 0.8, 8.4, 8.4, 1.4, fill=None, stroke=c, lw=0.7)
        doc.line(x + 5, y + 7.4, x + 5, y + 3.0, color=c, lw=0.9)
        doc.polygon([(x + 3.1, y + 4.3), (x + 6.9, y + 4.3), (x + 5, y + 1.7)], fill=c)
        if kind == "bottom":
            doc.line(x + 2.2, y + 8.7, x + 7.8, y + 8.7, color=c, lw=1.2)
    elif kind == "floor":
        doc.line(x + 1.0, y + 8.6, x + 9.0, y + 8.6, color=c, lw=1.3)
        doc.line(x + 5, y + 1.6, x + 5, y + 6.4, color=c, lw=0.9)
        doc.polygon([(x + 3.2, y + 4.9), (x + 6.8, y + 4.9), (x + 5, y + 7.6)], fill=c)
    elif kind in ("rot", "norot"):
        pts = []
        for i in range(0, 15):
            a = math.radians(40 + i * (290 - 40) / 14.0)
            pts.append((x + 5 + 3.2 * math.cos(a), y + 5 - 3.2 * math.sin(a)))
        doc.polyline(pts, color=c, lw=0.85)
        ex, ey = pts[-1]
        doc.polygon([(ex + 0.4, ey - 2.4), (ex - 2.5, ey - 0.5), (ex + 0.6, ey + 0.9)], fill=c)
        if kind == "norot":
            doc.line(x + 1.2, y + 8.8, x + 8.8, y + 1.2, color=c, lw=1.0)
    elif kind in ("flip", "noflip"):
        pts = []
        for i in range(0, 11):
            a = math.radians(155 + i * (385 - 155) / 10.0)
            pts.append((x + 5 + 3.3 * math.cos(a), y + 7.2 - 4.2 * math.sin(a) * 0.75))
        doc.polyline(pts, color=c, lw=0.85)
        ex, ey = pts[-1]
        doc.polygon([(ex - 2.2, ey - 1.0), (ex + 0.2, ey - 2.0), (ex + 0.3, ey + 0.9)], fill=c)
        doc.line(x + 1.2, y + 7.4, x + 8.8, y + 7.4, color=c, lw=0.6, dash=(1.2, 1.0))
        if kind == "noflip":
            doc.line(x + 1.0, y + 9.0, x + 9.0, y + 1.0, color="#D14343", lw=0.9)
    elif kind in ("tilt", "notilt"):
        doc.round_rect(x + 2.0, y + 2.4, 6.2, 6.2, 1.0, fill=None, stroke=c, lw=0.8)
        doc.line(x + 2.8, y + 6.6, x + 7.2, y + 4.0, color=c, lw=0.8)
        if kind == "notilt":
            doc.line(x + 1.0, y + 9.0, x + 9.0, y + 1.0, color="#D14343", lw=0.9)
    elif kind in ("stack", "nostack"):
        doc.round_rect(x + 1.2, y + 5.2, 6.0, 3.8, 0.7, fill=lighten(c, 0.82), stroke=c, lw=0.7)
        doc.round_rect(x + 2.9, y + 1.2, 6.0, 3.8, 0.7, fill=lighten(c, 0.6), stroke=c, lw=0.7)
        if kind == "nostack":
            doc.line(x + 1.0, y + 9.2, x + 9.0, y + 0.8, color="#D14343", lw=1.0)
    elif kind == "sametype":
        doc.round_rect(x + 0.9, y + 5.4, 5.2, 3.4, 0.7, fill=lighten(c, 0.82), stroke=c, lw=0.7)
        doc.round_rect(x + 3.9, y + 1.4, 5.2, 3.4, 0.7, fill=lighten(c, 0.6), stroke=c, lw=0.7)
        doc.text(x + 5, y + 9.6, "=", size=6.0, style="bold", color=c, align="center")
    elif kind in ("topload", "topload_unknown"):
        doc.round_rect(x + 1.4, y + 5.8, 7.2, 3.4, 0.7, fill=lighten(c, 0.84), stroke=c, lw=0.7)
        if kind == "topload":
            doc.line(x + 5, y + 1.3, x + 5, y + 3.9, color=c, lw=0.9)
            doc.polygon([(x + 3.4, y + 2.9), (x + 6.6, y + 2.9), (x + 5, y + 5.0)], fill=c)
        else:
            doc.text(x + 5, y + 4.9, "?", size=7.0, style="bold", color=c, align="center")
    elif kind == "fragile":
        doc.draw_path([
            ("M", x + 2.4, y + 1.1), ("L", x + 7.6, y + 1.1), ("L", x + 7.2, y + 3.4),
            ("C", x + 7.0, y + 4.7, x + 5.9, y + 5.2, x + 5.0, y + 5.2),
            ("C", x + 4.1, y + 5.2, x + 3.0, y + 4.7, x + 2.8, y + 3.4), ("Z",),
        ], stroke=c, lw=0.8)
        doc.line(x + 5, y + 5.2, x + 5, y + 8.2, color=c, lw=0.8)
        doc.line(x + 3.1, y + 8.5, x + 6.9, y + 8.5, color=c, lw=0.9)
    elif kind == "gap":
        doc.line(x + 1.3, y + 1.0, x + 1.3, y + 9.0, color=c, lw=1.2)
        doc.line(x + 8.7, y + 1.0, x + 8.7, y + 9.0, color=c, lw=1.2)
        doc.line(x + 2.6, y + 5.0, x + 7.4, y + 5.0, color=c, lw=0.8)
        doc.polygon([(x + 3.5, y + 3.6), (x + 3.5, y + 6.4), (x + 2.0, y + 5.0)], fill=c)
        doc.polygon([(x + 6.5, y + 3.6), (x + 6.5, y + 6.4), (x + 8.0, y + 5.0)], fill=c)
    elif kind == "nocontact":
        doc.round_rect(x + 0.8, y + 2.4, 3.1, 5.2, 0.5, fill=lighten(c, 0.82), stroke=c, lw=0.7)
        doc.round_rect(x + 6.1, y + 2.4, 3.1, 5.2, 0.5, fill=lighten(c, 0.82), stroke=c, lw=0.7)
        doc.line(x + 1.0, y + 9.0, x + 9.0, y + 1.0, color="#D14343", lw=0.9)
    total = s
    if label and not icon_only:
        doc.text(x + s + 1.2, y + 7.4, label, size=5.3, style="bold", color="#475467")
        total += 1.2 + doc.text_width(label, 5.3, "bold")
    return total


def restriction_descriptors(attrs):
    a = normalize_attrs(attrs if isinstance(attrs, dict) else {})
    out = []
    if a["bottom_down"] or a["up_face"] == "top":
        out.append(("up", None))
    else:
        out.append(("flip", None))
    if a["allow_rot"] and a["rot_angles"]:
        out.append(("rot", None))
    else:
        out.append(("norot", None))
    if not a["allow_flip"]:
        out.append(("noflip", None))
    if a["allow_tilt"]:
        out.append(("tilt", None))
    if a["must_floor"]:
        out.append(("floor", None))
    if a["allow_on_top"]:
        out.append(("stack", f"{int(a['max_layers'])}"))
        if a["max_top_load"] > 0:
            out.append(("topload", f"{int(round(a['max_top_load']))}kg"))
        else:
            out.append(("topload_unknown", None))
    else:
        out.append(("nostack", None))
    if a.get("same_type_only"):
        out.append(("sametype", None))
    if a["gap"] > 0:
        out.append(("gap", f"{int(round(a['gap']))}mm"))
    if not a["allow_contact"]:
        out.append(("nocontact", None))
    if a["fragile"]:
        out.append(("fragile", None))
    return out


def icon_width(doc, desc):
    kind, label = desc
    w = 10.0
    if label:
        w += 1.2 + doc.text_width(label, 5.3, "bold")
    return w + 2.6


# ---------------------------------------------------------------------------
# main builder
# ---------------------------------------------------------------------------

class ReportBuilder:
    def __init__(self, project, plan, lang="zh", logo=None, font_dir=None):
        self.project = project or {}
        self.plan = plan or {}
        self.lang = lang if lang in LANG_NAMES else "zh"
        self.logo = logo
        self.rs = self.project.get("report_settings") or {}
        self.t = lambda key, **kw: tr(self.lang, key, **kw)
        self.doc = PDFDoc(width=A4_W, height=A4_H, font_dir=font_dir, title=self._doc_title())
        self.doc.pages = []
        self.doc.ops = []
        self.page_w = A4_W
        self.page_h = A4_H
        self.ml = 32.0
        self.mr = 32.0
        self.mt = 24.0
        self.mb = 42.0
        self.cw = self.page_w - self.ml - self.mr
        self.label = ""
        self.container_index = 0
        self.container_count = len(self.plan.get("containers") or [])
        self.logo_layout = self._compute_logo_layout()

    def _report_title(self):
        custom = str(self.rs.get("title") or "").strip()
        if custom:
            return custom
        return str(self.project.get("name") or self.project.get("po") or tr(self.lang, "project_name"))

    def _report_subtitle(self):
        custom = str(self.rs.get("subtitle") or "").strip()
        if custom:
            return custom
        return tr(self.lang, "doc_subtitle")

    def _doc_title(self):
        title = self._report_title()
        subtitle = self._report_subtitle()
        return f"{title} - {subtitle}" if subtitle else title

    def _fit_font_size(self, text, base_size, min_size, style, max_width, step=0.5):
        size = float(base_size)
        while size > min_size + 1e-6 and self.doc.text_width(text, size, style) > max_width:
            size = max(min_size, size - step)
        return size

    # ------------------------------------------------------------------ logo/header
    def _compute_logo_layout(self):
        rs = self.rs
        show = bool(rs.get("show_logo", True)) and bool(self.logo) and os.path.exists(str((self.logo or {}).get("path") or ""))
        try:
            width_mm = float(rs.get("logo_width_mm") or 36.0)
        except Exception:
            width_mm = 36.0
        width_mm = max(10.0, min(120.0, width_mm))
        try:
            mt_mm = float(rs.get("logo_margin_top_mm") or 6.0)
        except Exception:
            mt_mm = 6.0
        try:
            mr_mm = float(rs.get("logo_margin_right_mm") or 8.0)
        except Exception:
            mr_mm = 8.0
        align = str(rs.get("logo_align") or "right")
        img_x = img_y = img_w = img_h = 0.0
        aspect = 2.0
        if self.logo:
            path = str(self.logo.get("path") or "")
            kind = str(self.logo.get("kind") or os.path.splitext(path)[1].lstrip(".")).lower()
            try:
                if kind in ("svg",):
                    import re as _re
                    txt = open(path, "r", encoding="utf-8", errors="replace").read()
                    m = _re.search(r"viewBox\s*=\s*[\"']([^\"']+)[\"']", txt)
                    if m:
                        nums = [float(v) for v in _re.split(r"[,\s]+", m.group(1).strip()) if v]
                        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
                            aspect = nums[2] / nums[3]
                    else:
                        wm = _re.search(r"width\s*=\s*[\"']([\d.]+)", txt)
                        hm = _re.search(r"height\s*=\s*[\"']([\d.]+)", txt)
                        if wm and hm and float(hm.group(1)) > 0:
                            aspect = float(wm.group(1)) / float(hm.group(1))
                else:
                    data = open(path, "rb").read()
                    if data[:8] == b"\x89PNG\r\n\x1a\n":
                        info = decode_png(data)
                        aspect = info["width"] / float(info["height"])
                    elif data[:2] == b"\xff\xd8":
                        w, h, _c = jpeg_info(data)
                        aspect = w / float(h)
            except Exception:
                aspect = 2.0
        max_w = min(width_mm * 2.8346457, 190.0)
        max_h = 46.0
        w = max_w
        h = w / max(aspect, 0.05)
        if h > max_h:
            h = max_h
            w = h * aspect
        img_w, img_h = w, h
        region_w = max(96.0, img_w + 10.0)
        right_limit = self.page_w - min(self.mr, max(mr_mm * 2.8346457, 10.0)) if mr_mm > 0 else self.page_w - self.mr
        right_limit = min(right_limit, self.page_w - 14.0)
        region_x = right_limit - region_w
        if align == "left":
            img_x = region_x
        elif align == "center":
            img_x = region_x + (region_w - img_w) / 2.0
        else:
            img_x = right_limit - img_w
        img_y = max(14.0, mt_mm * 2.8346457)
        return {"show": show, "path": (self.logo or {}).get("path"), "kind": (self.logo or {}).get("kind"),
                "x": img_x, "y": img_y, "w": img_w, "h": img_h, "region_x": region_x,
                "right": right_limit}

    def _draw_logo(self):
        lg = self.logo_layout
        if not lg["show"]:
            return
        try:
            if str(lg["kind"]).lower() == "svg":
                render_svg(self.doc, lg["path"], lg["x"], lg["y"], lg["w"], lg["h"])
            else:
                name = self.doc.register_image_file(lg["path"])
                self.doc.draw_image(name, lg["x"], lg["y"], lg["w"], lg["h"])
        except Exception:
            pass

    def _full_header(self):
        doc = self.doc
        lg = self.logo_layout
        x = self.ml
        title_max = max(120.0, lg["region_x"] - self.ml - 14.0)
        name = self._report_title()
        subtitle = self._report_subtitle()
        title_size = self._fit_font_size(name, 17.0, 10.5, "bold", title_max)
        sub_size = self._fit_font_size(subtitle, 9.0, 6.8, "regular", title_max, step=0.25) if subtitle else 9.0
        doc.text(x, 46, name, size=title_size, style="bold", color=NAVY, max_width=title_max)
        if subtitle:
            doc.text(x, 61, subtitle, size=sub_size, style="regular", color=ACCENT, max_width=title_max)
        meta_parts = []
        po = self.project.get("po") or ""
        if po:
            meta_parts.append(f"{self.t('po_number')}: {po}")
        cust = self.project.get("customer") or ""
        if cust:
            meta_parts.append(f"{self.t('customer')}: {cust}")
        date_str = self._date_str()
        meta_parts.append(f"{self.t('date')}: {date_str}")
        meta_parts.append(f"{self.t('report_language')}: {LANG_NAMES.get(self.lang, self.lang)}")
        meta = "  ·  ".join(meta_parts)
        doc.text(x, 74, meta, size=7.2, style="regular", color=MUTED, max_width=title_max)
        # right top small tag in logo-free space (subtle)
        self._draw_logo()
        doc.line(self.ml, 88, self.page_w - self.mr, 88, color=LINE, lw=0.8)
        doc.rect(self.ml, 86.5, 52, 2.4, fill=ACCENT)
        return 104.0

    def _compact_header(self):
        doc = self.doc
        name = self._report_title()
        # show a manually specified subtitle on continuation pages as well
        custom_sub = str(self.rs.get("subtitle") or "").strip()
        if custom_sub:
            doc.text(self.ml, 22, name, size=8.2, style="bold", color=NAVY,
                     max_width=self.cw * 0.55)
            doc.text(self.ml, 31, custom_sub, size=6.8, style="regular", color=MUTED,
                     max_width=self.cw * 0.55)
            if self.label:
                doc.text(self.page_w - self.mr, 25, self.label, size=7.6, style="regular", color=MUTED, align="right")
            doc.line(self.ml, 36, self.page_w - self.mr, 36, color=LINE, lw=0.6)
            return 47.0
        doc.text(self.ml, 25, name, size=8.2, style="bold", color=NAVY,
                 max_width=self.cw * 0.55)
        if self.label:
            doc.text(self.page_w - self.mr, 25, self.label, size=7.6, style="regular", color=MUTED, align="right")
        doc.line(self.ml, 33, self.page_w - self.mr, 33, color=LINE, lw=0.6)
        return 44.0

    def _date_str(self):
        import datetime
        try:
            return datetime.date.today().isoformat()
        except Exception:
            return ""

    def _new_page(self, header=True):
        self.doc.new_page()
        if header:
            return self._compact_header()
        return 44.0

    def _bottom(self):
        return self.page_h - self.mb

    def _ensure(self, y, need, title_text=None):
        """Ensure at least `need` points remain before bottom; otherwise start new page."""
        if y + need > self._bottom():
            y = self._new_page(True)
            if title_text:
                y = self._section_title(title_text, y)
        return y

    # ------------------------------------------------------------------ primitives
    def _section_title(self, text, y, sub=None, size=11.0):
        doc = self.doc
        doc.rect(self.ml, y + 1.0, 3.0, size + 0.5, fill=ACCENT)
        doc.text(self.ml + 8.0, y + size, text, size=size, style="bold", color=NAVY, max_width=self.cw - 12)
        yy = y + size + 4.0
        if sub:
            doc.text(self.ml + 8.0, yy + 5.0, sub, size=7.0, style="regular", color=MUTED, max_width=self.cw - 12)
            yy += 11.0
        return yy + 2.0

    def _status_pill(self, x, y, status, align_right=False):
        doc = self.doc
        sc = STATUS_COLORS.get(status, STATUS_COLORS["confirm"])
        txt = self.t("status_" + status) if status in STATUS_COLORS else str(status)
        tw = doc.text_width(txt, 7.6, "bold")
        w = tw + 22.0
        h = 15.0
        if align_right:
            x = x - w
        doc.round_rect(x, y, w, h, 7.5, fill=sc["bg"], stroke=None)
        doc.circle(x + 8.0, y + h / 2.0, 2.4, fill=sc["dot"])
        doc.text(x + 14.0, y + 10.3, txt, size=7.6, style="bold", color=sc["fg"])
        return w

    def _pill_label(self, x, y, text, fg="#0B6B5C", bg="#E6F6F2", size=6.4, align="left"):
        doc = self.doc
        tw = doc.text_width(text, size, "bold")
        w = tw + 8.0
        h = size + 4.0
        if align == "right":
            x = x - w
        elif align == "center":
            x = x - w / 2.0
        doc.round_rect(x, y, w, h, h / 2.0, fill=bg)
        doc.text(x + 4.0, y + size + 1.3, text, size=size, style="bold", color=fg)
        return w

    # ------------------------------------------------------------------ container title & cards
    def _container_title(self, y, container):
        doc = self.doc
        idx = container.get("index", self.container_index) + 1
        title = f"{self.t('container_of', i=idx, n=self.container_count)} · {container['container_type']}"
        doc.text(self.ml, y + 13, title, size=13.0, style="bold", color=NAVY)
        cat = (container.get("spec") or {}).get("category") or container["metrics"].get("category") or "closed"
        cat_label = self.t({"closed": "cat_closed", "open_top": "cat_open_top", "flat_rack": "cat_flat_rack", "road_flatbed": "cat_road_flatbed"}.get(cat, "cat_closed"))
        tx = self.ml + doc.text_width(title, 13.0, "bold") + 8.0
        doc.round_rect(tx, y + 3.0, doc.text_width(cat_label, 6.8, "bold") + 10, 12.0, 3.0, fill="#EDF3FA")
        doc.text(tx + 5.0, y + 11.5, cat_label, size=6.8, style="bold", color="#35598A")
        self._status_pill(self.page_w - self.mr, y + 1.5, container.get("status", "confirm"), align_right=True)
        doc.line(self.ml, y + 20.0, self.page_w - self.mr, y + 20.0, color=LINE, lw=0.6)
        return y + 26.0

    def _draw_cards(self, y, container):
        doc = self.doc
        m = container["metrics"]
        spec = container.get("spec") or {}
        gap = 7.0
        cw3 = (self.cw - 2 * gap) / 3.0
        ch = 50.0
        lang = self.lang
        cat = spec.get("category") or m.get("category") or "closed"
        if cat == "closed":
            door_sub = f"{self.t('door_clearance')} {m['door_w_mm']:.0f} × {m['door_h_mm']:.0f} mm"
        else:
            door_sub = self.t("cat_" + cat)

        def fmt_mm(v):
            return f"{v:,.0f}".replace(",", " ")

        dims_val = f"{fmt_mm(m['internal_length_mm'])} × {fmt_mm(m['internal_width_mm'])} × {fmt_mm(m['internal_height_mm'])} mm"
        vol_util = m["volume_utilization_pct"]
        vol_val = f"{vol_util:.1f}%"
        vol_sub = f"{self.t('cargo_volume')} {m['cargo_volume_m3']:.2f} {self.t('unit_m3')} / {m['reference_volume_m3']:.1f} {self.t('unit_m3')}"
        w_util = m.get("weight_utilization_pct")
        w_val = f"{w_util:.1f}%" if w_util is not None else "—"
        lim = m.get("payload_limit_kg")
        w_sub = f"{self.t('cargo_weight')} {m['total_weight_kg']:,.0f} / {lim:,.0f} {self.t('unit_kg')}" if lim is not None else self.t("issue_payload_unknown")
        rem_len = m["remaining_length_m"]
        rem_txt = f"{rem_len:.2f} {self.t('unit_m')}  ({m['remaining_length_mm']:.0f} mm)"
        rem_sub = f"{self.t('remaining_width')} {m['remaining_width_mm']:.0f} · {self.t('remaining_height')} {m['remaining_height_mm']:.0f} mm"
        rp = m.get("remaining_payload_kg")
        rp_txt = f"{rp:,.0f} {self.t('unit_kg')}" if rp is not None else "—"
        rp_sub = f"{self.t('remaining_space_vol')} {m['theoretical_remaining_volume_m3']:.2f} {self.t('unit_m3')}"
        cg = m.get("cg_mm") or [0, 0, 0]
        cg_txt = f"{cg[0] / 1000.0:.2f} / {cg[1] / 1000.0:.2f} / {cg[2] / 1000.0:.2f} {self.t('unit_m')}"
        tw = max(m["total_weight_kg"], 1e-9)
        f_pct = m["weight_front_kg"] / tw * 100.0 if m["total_weight_kg"] > 0 else 0.0
        b_pct = 100.0 - f_pct if m["total_weight_kg"] > 0 else 0.0
        l_pct = m["weight_left_kg"] / tw * 100.0 if m["total_weight_kg"] > 0 else 0.0
        r_pct = 100.0 - l_pct if m["total_weight_kg"] > 0 else 0.0
        cg_sub = f"{self.t('weight_dist_short')}: {f_pct:.0f}/{b_pct:.0f}% · {l_pct:.0f}/{r_pct:.0f}%"

        cards = [
            (self.t("dims_label"), dims_val, door_sub, "#35598A"),
            (self.t("volume_util"), vol_val, vol_sub, ACCENT),
            (self.t("weight_util"), w_val, w_sub, "#F08C2E"),
            (self.t("remaining_length"), rem_txt, rem_sub, PRIMARY),
            (self.t("remaining_payload"), rp_txt, rp_sub, "#7C4DDB"),
            (self.t("cg_label"), cg_txt, cg_sub, "#0B7285"),
        ]
        for i, (lab, val, sub, accent) in enumerate(cards):
            col = i % 3
            row = i // 3
            x = self.ml + col * (cw3 + gap)
            yy = y + row * (ch + gap)
            doc.round_rect(x, yy, cw3, ch, 4.5, fill=CARD_BG, stroke="#E5EAF2", lw=0.6)
            doc.round_rect(x, yy + 6, 2.2, ch - 12, 1.1, fill=accent)
            doc.text(x + 8, yy + 12.5, lab, size=6.5, style="regular", color=MUTED, max_width=cw3 - 14)
            vstyle = "bold"
            vsize = 12.0
            if doc.text_width(val, vsize, vstyle) > cw3 - 14:
                vsize = 10.2
            if doc.text_width(val, vsize, vstyle) > cw3 - 14:
                vsize = 9.0
            doc.text(x + 8, yy + 28.5, val, size=vsize, style=vstyle, color=INK, max_width=cw3 - 14)
            doc.text(x + 8, yy + 41.5, sub, size=5.9, style="regular", color=MUTED, max_width=cw3 - 14)
        return y + 2 * ch + gap + 9.0

    # ------------------------------------------------------------------ table
    def _loaded_rows_info(self, container):
        loaded = {}
        for p in container.get("placements") or []:
            lid = p.get("line_id")
            loaded[lid] = loaded.get(lid, 0) + 1
        rows = []
        for r in self.project.get("rows") or []:
            c = loaded.get(r.get("id"), 0)
            if c > 0:
                rows.append((r, c))
        groups = []
        gmap = {}
        for r, c in rows:
            key = (r.get("po") or "").strip() or "__none__"
            if key not in gmap:
                gmap[key] = {"po": (r.get("po") or "").strip(), "rows": [], "color": r.get("color") or "#4CA8F2"}
                groups.append(gmap[key])
            gmap[key]["rows"].append((r, c))
        return rows, groups

    def _table_columns(self):
        widths = [self.cw - (34 + 44 + 44 + 44 + 52 + 110), 34, 44, 44, 44, 52, 110]
        headers = [self.t("col_item"), self.t("col_count"), self.t("col_length"), self.t("col_width"),
                   self.t("col_height"), self.t("col_weight"), self.t("col_restrictions")]
        xs = [self.ml]
        for w in widths[:-1]:
            xs.append(xs[-1] + w)
        return widths, xs, headers

    def _draw_table_header(self, y, repeat=False):
        doc = self.doc
        widths, xs, headers = self._table_columns()
        h = 16.0
        doc.rect(self.ml, y, self.cw, h, fill=NAVY)
        if repeat:
            doc.text(self.ml + 6, y + 11, self.t("table_title"), size=7.0, style="bold", color="#CFE0F5")
        for i, htxt in enumerate(headers):
            if i == 0:
                doc.text(xs[i] + 6, y + 11, htxt, size=7.2, style="bold", color="#FFFFFF", max_width=widths[i] - 8)
            else:
                doc.text(xs[i] + widths[i] / 2.0, y + 11, htxt, size=6.7, style="bold", color="#FFFFFF", align="center", max_width=widths[i] - 3)
        return y + h

    def _draw_item_row(self, y, row, count, widths, xs, alt=False):
        doc = self.doc
        color = row.get("color") or "#4CA8F2"
        desc = " ".join(p for p in [str(row.get("description") or "").strip(),
                                    str(row.get("model") or "").strip()] if p) or "—"
        item_w = widths[0]
        name_lines = doc.wrap_text(desc, item_w - 20.0, size=7.3, style="regular")
        if len(name_lines) > 3:
            name_lines = name_lines[:3]
            name_lines[2] = doc.fit_text(name_lines[2] + "…", 7.3, "regular", item_w - 20.0)
        if not name_lines:
            name_lines = ["—"]
        pkg_txt = f"#{row.get('pkg_no') or ''}  ×{count}"
        descs = restriction_descriptors(row.get("attrs") or {})
        icon_lines = []
        cur = []
        cur_w = 0.0
        max_icon_w = widths[6] - 8.0
        for d in descs:
            w = icon_width(doc, d)
            if cur and cur_w + w > max_icon_w:
                icon_lines.append(cur)
                cur = []
                cur_w = 0.0
            cur.append(d)
            cur_w += w
        if cur:
            icon_lines.append(cur)
        h1 = len(name_lines) * 9.1 + 7.0 + 4.0
        h2 = len(icon_lines) * 11.0 + 5.0
        rh = max(16.0, h1, h2)
        if alt:
            doc.rect(self.ml, y, self.cw, rh, fill="#FAFBFD")
        # color bar / dot
        doc.round_rect(xs[0] + 4.5, y + 4.2, 3.0, min(rh - 8.4, max(9.0, len(name_lines) * 9.1)), 1.2, fill=color)
        ty = y + 11.0
        for ln in name_lines:
            doc.text(xs[0] + 12.5, ty, ln, size=7.3, style="regular", color=INK, max_width=item_w - 16.0)
            ty += 9.1
        doc.text(xs[0] + 12.5, ty - 1.0, pkg_txt, size=5.9, style="regular", color=MUTED, max_width=item_w - 16.0)
        # numeric columns
        vals = [str(count), f"{float(row.get('length') or 0):.0f}", f"{float(row.get('width') or 0):.0f}",
                f"{float(row.get('height') or 0):.0f}", f"{float(row.get('gross_per') or 0) * count:,.1f}"]
        for k, v in enumerate(vals):
            col = k + 1
            doc.text(xs[col] + widths[col] / 2.0, y + 11.5, v, size=7.2, style=("bold" if k == 0 else "regular"),
                     color=INK, align="center", max_width=widths[col] - 3)
        # icons
        iy = y + 3.3
        for line in icon_lines:
            ix = xs[6] + 4.0
            for d in line:
                w = draw_icon(doc, d[0], ix, iy, d[1])
                ix += w + 2.6
            iy += 11.0
        doc.line(self.ml, y + rh, self.page_w - self.mr, y + rh, color="#EDF0F5", lw=0.4)
        return y + rh

    def _draw_table(self, y, container):
        doc = self.doc
        widths, xs, headers = self._table_columns()
        rows, groups = self._loaded_rows_info(container)
        y = self._section_title(self.t("table_title"), y, self.t("table_unit_note") + " · " + self.t("table_note_weight"))
        y = self._draw_table_header(y)
        total_cnt = 0
        total_wt = 0.0
        total_vol = 0.0
        alt = False
        bottom_limit = self._bottom()
        for gi, g in enumerate(groups):
            grows = g["rows"]
            g_cnt = sum(c for _r, c in grows)
            g_wt = sum(float(r.get("gross_per") or 0) * c for r, c in grows)
            g_vol = sum((float(r.get("length") or 0) * float(r.get("width") or 0) * float(r.get("height") or 0)) / 1e9 * c for r, c in grows)
            total_cnt += g_cnt
            total_wt += g_wt
            total_vol += g_vol
            # ensure group header + first row fits
            if y + 14.0 + 22.0 > bottom_limit:
                y = self._new_page(True)
                y = self._draw_table_header(y, repeat=True)
            # group header row
            gcolor = g["color"]
            doc.rect(self.ml, y, self.cw, 14.0, fill=blend(gcolor, "#FFFFFF", 0.86))
            doc.rect(self.ml, y, 3.0, 14.0, fill=gcolor)
            gname = g["po"] if g["po"] else self.t("group_label")
            doc.text(self.ml + 8.0, y + 10.0, gname, size=7.4, style="bold", color=darken(gcolor, 0.55), max_width=widths[0] * 0.55)
            sub = f"{self.t('group_subtotal')}: {g_cnt} {self.t('unit_pcs')}  ·  {g_vol:.3f} {self.t('unit_m3')}  ·  {g_wt:,.1f} {self.t('unit_kg')}"
            doc.text(self.page_w - self.mr - 6.0, y + 10.0, sub, size=6.7, style="bold", color="#3D4B5C", align="right")
            y += 14.0
            alt = False
            for r, c in grows:
                # estimate row height to test page break
                h_est = 16.0
                # compute actual by dry logic: use 30 max guard and pre-check via helper
                # simple: measure lines as in _draw_item_row
                desc = " ".join(p for p in [str(r.get("description") or "").strip(),
                                            str(r.get("model") or "").strip()] if p) or "—"
                nl = doc.wrap_text(desc, widths[0] - 20.0, size=7.3, style="regular")
                nl = min(len(nl), 3)
                descs = restriction_descriptors(r.get("attrs") or {})
                il = 1
                cw_acc = 0.0
                for d in descs:
                    w = icon_width(doc, d)
                    if cw_acc and cw_acc + w > widths[6] - 8.0:
                        il += 1
                        cw_acc = 0.0
                    cw_acc += w
                rh = max(16.0, nl * 9.1 + 11.0, il * 11.0 + 5.0)
                if y + rh > bottom_limit:
                    y = self._new_page(True)
                    y = self._draw_table_header(y, repeat=True)
                y = self._draw_item_row(y, r, c, widths, xs, alt=alt)
                alt = not alt
        # grand total row
        if y + 18.0 > bottom_limit:
            y = self._new_page(True)
            y = self._draw_table_header(y, repeat=True)
        doc.rect(self.ml, y, self.cw, 17.0, fill="#EBF0F6")
        doc.line(self.ml, y, self.page_w - self.mr, y, color="#C9D4E2", lw=0.6)
        doc.text(self.ml + 6.0, y + 11.5,
                 f"{self.t('grand_total')}  ·  {total_vol:.3f} {self.t('unit_m3')}",
                 size=7.4, style="bold", color=NAVY, max_width=widths[0] - 6.0)
        doc.text(xs[1] + widths[1] / 2.0, y + 11.5, str(total_cnt), size=7.4, style="bold", color=NAVY, align="center")
        doc.text(xs[5] + widths[5] / 2.0, y + 11.5, f"{total_wt:,.1f}", size=7.4, style="bold", color=NAVY, align="center")
        doc.text(self.page_w - self.mr - 6.0, y + 11.5,
                 f"{self.t('loaded_pcs')}: {total_cnt} {self.t('unit_pcs')}",
                 size=6.6, style="regular", color="#3D4B5C", align="right", max_width=widths[6] - 8.0)
        return y + 24.0

    # ------------------------------------------------------------------ 3D views
    def _draw_iso_scene(self, x, y, w, h, spec, placements, yaw, pitch, top=False):
        doc = self.doc
        cam = OrthoCam(spec, yaw, pitch, top=top)
        L, W, H = cam.L, cam.W, cam.H
        # compute fit over container corners
        raw_corners = [cam.project_raw((px, py, pz)) for px in (0, L) for py in (0, W) for pz in (0, H)]
        xs_ = [c[0] for c in raw_corners]
        ys_ = [c[1] for c in raw_corners]
        pad = 14.0
        sc = min((w - 2 * pad) / max(max(xs_) - min(xs_), 1e-6), (h - 2 * pad) / max(max(ys_) - min(ys_), 1e-6))
        midx = (min(xs_) + max(xs_)) / 2.0
        midy = (min(ys_) + max(ys_)) / 2.0
        cx, cy = x + w / 2.0, y + h / 2.0

        def proj(P):
            px, py, d = cam.project_raw(P)
            return (cx + (px - midx) * sc, cy - (py - midy) * sc, d)

        v = cam.v
        # viewport background
        doc.round_rect(x, y, w, h, 5.0, fill="#FBFCFE", stroke="#E4E9F1", lw=0.6)
        # container interior floor + grid + far walls
        def poly3(pts3):
            return [proj(p)[:2] for p in pts3]

        floor_pts = poly3([(0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)])
        if not top:
            # far walls (seen from inside)
            walls = [
                (((0, 0, 0), (0, W, 0), (0, W, H), (0, 0, H)), (-1, 0, 0)),
                (((L, 0, 0), (L, W, 0), (L, W, H), (L, 0, H)), (1, 0, 0)),
                (((0, 0, 0), (L, 0, 0), (L, 0, H), (0, 0, H)), (0, -1, 0)),
                (((0, W, 0), (L, W, 0), (L, W, H), (0, W, H)), (0, 1, 0)),
                (((0, 0, H), (L, 0, H), (L, W, H), (0, W, H)), (0, 0, 1)),
            ]
            if str(spec.get("category")) not in ("flat_rack", "road_flatbed"):
                for quad, n in walls:
                    if _dot(n, v) < -0.01:
                        doc.polygon(poly3(quad), fill="#F1F4F9", stroke=None)
            doc.polygon(floor_pts, fill="#E4E9F0", stroke=None)
        else:
            doc.polygon(floor_pts, fill="#E8ECF2", stroke=None)
        # floor grid every 1000 mm
        step = 1000.0
        gx = 0.0
        while gx <= L + 0.1:
            a = proj((gx, 0, 0))
            b = proj((gx, W, 0))
            doc.line(a[0], a[1], b[0], b[1], color="#D3DBE5", lw=0.22)
            gx += step
        gy = 0.0
        while gy <= W + 0.1:
            a = proj((0, gy, 0))
            b = proj((L, gy, 0))
            doc.line(a[0], a[1], b[0], b[1], color="#D3DBE5", lw=0.22)
            gy += step
        # boxes -> faces
        faces = []
        label_faces = []
        for p in placements:
            px0, py0, pz0 = p["x"], p["y"], p["z"]
            dx, dy, dz = p["dx"], p["dy"], p["dz"]
            base = p.get("color") or "#4CA8F2"
            box_faces = []
            for (c0, c1, c2, c3, n) in _BOX_FACES:
                if _dot(n, v) <= 0.001:
                    continue
                pts3 = []
                for (ix, iy, iz) in (c0, c1, c2, c3):
                    pts3.append((px0 + dx * ix, py0 + dy * iy, pz0 + dz * iz))
                pr = [proj(q) for q in pts3]
                pts2 = [(q[0], q[1]) for q in pr]
                area = _poly_area(pts2)
                if area < 0.08:
                    continue
                depth = sum(q[2] for q in pr) / 4.0
                fill = _face_fill(base, n)
                stroke = darken(base, 0.24)
                box_faces.append({"pts": pts2, "depth": depth, "fill": fill, "stroke": stroke,
                                  "area": area, "n": n, "p": p, "bbox": _bbox(pts2)})
            if box_faces:
                if top:
                    lf = max(box_faces, key=lambda f: f["area"])
                else:
                    tops = [f for f in box_faces if f["n"] == (0, 0, 1)]
                    good_tops = [f for f in tops if f["area"] >= 90.0]
                    lf = good_tops[0] if good_tops else max(box_faces, key=lambda f: f["area"])
                label_faces.append(lf)
            faces.extend(box_faces)
        faces.sort(key=lambda f: f["depth"])
        for f in faces:
            doc.polygon(f["pts"], fill=f["fill"], stroke=f["stroke"], lw=0.32)
        # labels: near-to-far, skipped when the anchor is hidden behind a nearer face
        self._pdf_label_rects = []
        label_faces.sort(key=lambda f: -f["depth"])
        for lf in label_faces:
            x0, y0, x1, y1 = lf["bbox"]
            anc = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
            occluded = False
            for f in faces:
                if f is lf or f["p"] is lf["p"]:
                    continue
                if f["depth"] > lf["depth"] + 0.8 and _point_in_poly(anc, f["pts"]):
                    occluded = True
                    break
            if occluded:
                continue
            self._draw_face_label(lf, w, h)
        # container wireframe
        def edge(p1, p2, color="#8D99AE", lw=0.5):
            a = proj(p1)
            b = proj(p2)
            doc.line(a[0], a[1], b[0], b[1], color=color, lw=lw)

        is_open_platform = str(spec.get("category")) in ("flat_rack", "road_flatbed")
        is_road = str(spec.get("category")) == "road_flatbed"
        corners = [(ix, iy, iz) for ix in (0, L) for iy in (0, W) for iz in (0, H)]
        edges = []
        for i in range(8):
            for j in range(i + 1, 8):
                ci, cj = corners[i], corners[j]
                diff = sum(1 for k in range(3) if abs(ci[k] - cj[k]) > 1e-6)
                if diff == 1:
                    edges.append((ci, cj))
        for ci, cj in edges:
            # skip top face edges for open platform equipment; keep subtle
            if is_open_platform and ci[2] > 0 and cj[2] > 0:
                continue
            edge(ci, cj, color="#8D99AE" if not top else "#9AA6B8", lw=0.5)
        # door frame highlight
        if not is_open_platform:
            d_h = H
            for p1, p2 in [((L, 0, 0), (L, W, 0)), ((L, W, 0), (L, W, d_h)), ((L, W, d_h), (L, 0, d_h)), ((L, 0, d_h), (L, 0, 0))]:
                edge(p1, p2, color=ACCENT, lw=0.9)
        else:
            for p1, p2 in [((0, 0, 0), (L, 0, 0)), ((L, 0, 0), (L, W, 0)), ((L, W, 0), (0, W, 0)), ((0, W, 0), (0, 0, 0))]:
                edge(p1, p2, color=ACCENT, lw=1.0)
        # container labels (door / closed end, or tail / head for road flatbeds)
        tail_label = self.t("label_tail") if is_road else self.t("label_door")
        head_label = self.t("label_head") if is_road else self.t("label_closed_end")
        if top:
            door_pt = proj((L, W * 0.5, 0))
            closed_pt = proj((0, W * 0.5, 0))
            self._pill_text_clipped(door_pt[0] - 34, y + h - 13, tail_label, x + 3, y + 3, x + w - 3, y + h - 3)
            self._pill_text_clipped(closed_pt[0] + 4, y + h - 13, head_label, x + 3, y + 3, x + w - 3, y + h - 3)
            door_pt2 = proj((L, W * 0.5, 0))
            doc.line(door_pt2[0], door_pt2[1], door_pt2[0], y + h - 14, color=ACCENT, lw=0.7, dash=(1.5, 1.5))
        else:
            dp = proj((L, W * 0.5, 0))
            cp = proj((0, W * 0.5, 0))
            self._pill_text_clipped(dp[0] + 2, min(y + h - 14, dp[1] + 3), tail_label, x + 3, y + 3, x + w - 3, y + h - 3)
            self._pill_text_clipped(max(x + 4, cp[0] - 54), min(y + h - 14, cp[1] + 3), head_label, x + 3, y + 3, x + w - 3, y + h - 3)
        # axis gizmo
        self._draw_axis_gizmo(cam, x + 20.0, y + h - 17.0)

    def _pill_text_clipped(self, px, py, text, xmin, ymin, xmax, ymax, fg="#0B7A66", bg="#E8F7F3"):
        doc = self.doc
        size = 5.8
        tw = doc.text_width(text, size, "bold")
        w = tw + 7.0
        h = 9.6
        px = max(xmin, min(xmax - w, px))
        py = max(ymin, min(ymax - h, py))
        doc.round_rect(px, py, w, h, 2.2, fill=bg)
        doc.text(px + 3.5, py + 6.9, text, size=size, style="bold", color=fg)

    def _draw_face_label(self, f, view_w, view_h):
        doc = self.doc
        p = f["p"]
        x0, y0, x1, y1 = f["bbox"]
        bw, bh = x1 - x0, y1 - y0
        if f["area"] < 70.0 or bw < 19.0 or bh < 7.5:
            return
        # only label faces that are reasonably face-on (avoid extreme slivers)
        name = str(p.get("name") or "").strip()
        pkg = str(p.get("pkg_no") or "")
        maxw = bw - 3.0
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        color = "#15202F"
        line1 = None
        line2 = None
        size1 = 5.8
        use_name = False
        if name and bw >= 32.0 and bh >= 10.0 and len(name) <= 30 and doc.text_width(name, 5.6, "regular") <= maxw:
            line1 = name
            size1 = 5.6
            use_name = True
        elif pkg:
            cand = doc.fit_text(pkg, 5.0, "bold", maxw)
            if cand and len(cand) >= 2 and doc.text_width(cand, 5.0, "bold") <= maxw:
                line1 = cand
                size1 = 5.0
        if not line1:
            return
        if use_name and bh >= 20.0 and pkg and pkg != name:
            if doc.text_width(pkg, 4.8, "regular") <= maxw:
                line2 = pkg
        # collision avoidance between labels (keep names / box numbers readable)
        w1 = doc.text_width(line1, size1, "bold" if not use_name else "regular")
        w2 = doc.text_width(line2, 4.8, "regular") if line2 else 0.0
        rw = max(w1, w2) + 3.0
        rh = 14.5 if line2 else (size1 + 3.0)
        rx = cx - rw / 2.0
        ry = cy - (7.4 if line2 else (rh / 2.0))
        rects = getattr(self, "_pdf_label_rects", None)
        if rects is None:
            rects = []
            self._pdf_label_rects = rects
        for (px, py, pw, ph) in rects:
            ox = min(rx + rw, px + pw) - max(rx, px)
            oy = min(ry + rh, py + ph) - max(ry, py)
            if ox > 0 and oy > 0 and ox * oy > 0.25 * min(rw * rh, pw * ph):
                return
        rects.append((rx, ry, rw, rh))
        if line2:
            doc.text(cx, cy - 0.8, line1, size=size1, style="regular", color=color, align="center", max_width=maxw)
            doc.text(cx, cy + 5.6, line2, size=4.8, style="regular", color="#4B5565", align="center", max_width=maxw)
        else:
            doc.text(cx, cy + size1 * 0.34, line1, size=size1, style=("bold" if not use_name else "regular"),
                     color=color, align="center", max_width=maxw)

    def _draw_axis_gizmo(self, cam, ox, oy):
        doc = self.doc
        axes = [((1, 0, 0), "#E5484D", "X"), ((0, 1, 0), "#16A36A", "Y"), ((0, 0, 1), "#1F6FEB", "Z")]
        L = 14.0
        for axis, color, lab in axes:
            sx = _dot(axis, cam.right)
            sy = -_dot(axis, cam.up)
            mag = math.hypot(sx, sy)
            if mag < 0.08:
                doc.circle(ox, oy, 1.8, fill=color)
                doc.text(ox + 3.5, oy + 2.2, lab, size=5.4, style="bold", color=color)
                continue
            ex = ox + sx / mag * L
            ey = oy + sy / mag * L
            doc.line(ox, oy, ex, ey, color=color, lw=1.15)
            doc.text(ex + (3.2 if sx >= 0 else -3.2), ey + (2.2 if sy >= -0.2 else 5.0), lab, size=5.6, style="bold", color=color,
                     align=("left" if sx >= 0 else "right"))

    def _draw_iso_view(self, y, container, title_key, yaw, pitch, top=False, height=205.0):
        doc = self.doc
        y = self._ensure(y, height + 22.0)
        self._sub_caption(self.ml, y, self.t(title_key))
        y += 11.0
        self._draw_iso_scene(self.ml, y, self.cw, height, container.get("spec") or {},
                             container.get("placements") or [], yaw, pitch, top=top)
        return y + height + 8.0

    def _sub_caption(self, x, y, text, right_text=None):
        doc = self.doc
        doc.text(x, y + 7, text, size=7.4, style="bold", color="#31465F")
        if right_text:
            doc.text(x + self.cw, y + 7, right_text, size=6.3, style="regular", color=MUTED, align="right")

    # ------------------------------------------------------------------ orthographic views
    def _draw_ortho_scene(self, x, y, w, h, spec, placements, mode):
        doc = self.doc
        L, W, H = float(spec["length"]), float(spec["width"]), float(spec["height"])
        if mode in ("left", "right"):
            ww, wh = L, H
        else:
            ww, wh = W, H
        pad = 8.0
        sc = min((w - 2 * pad) / max(ww, 1e-6), (h - 2 * pad) / max(wh, 1e-6))
        ox = x + (w - ww * sc) / 2.0
        oy = y + (h - wh * sc) / 2.0
        doc.round_rect(x, y, w, h, 4.0, fill="#FBFCFE", stroke="#E4E9F1", lw=0.5)

        def to_screen(u, v):
            return (ox + u * sc, oy + (wh - v) * sc)

        if mode == "left":
            normal = (0, -1, 0)
            def u0v0(p):
                return p["x"], p["z"]
            order = sorted(placements, key=lambda p: -(p["y"] + p["dy"] / 2.0))
        elif mode == "right":
            normal = (0, 1, 0)
            def u0v0(p):
                return L - (p["x"] + p["dx"]), p["z"]
            order = sorted(placements, key=lambda p: p["y"] + p["dy"] / 2.0)
        elif mode == "front":
            normal = (-1, 0, 0)
            def u0v0(p):
                return p["y"], p["z"]
            order = sorted(placements, key=lambda p: -(p["x"] + p["dx"] / 2.0))
        else:  # back
            normal = (1, 0, 0)
            def u0v0(p):
                return W - (p["y"] + p["dy"]), p["z"]
            order = sorted(placements, key=lambda p: p["x"] + p["dx"] / 2.0)
        # container outline
        rx0, ry0 = to_screen(0, wh)
        rx1, ry1 = to_screen(ww, 0)
        doc.rect(rx0, ry0, rx1 - rx0, ry1 - ry0, fill="#F8FAFC", stroke="#8D99AE", lw=0.7)
        doc.line(rx0, ry1, rx1, ry1, color="#B8C3D2", lw=1.4)
        drawn_rects = []
        for p in order:
            # compute corners explicitly for each mode
            if mode in ("left", "right"):
                if mode == "left":
                    ua, ub = p["x"], p["x"] + p["dx"]
                else:
                    ua, ub = L - (p["x"] + p["dx"]), L - p["x"]
            else:
                if mode == "front":
                    ua, ub = p["y"], p["y"] + p["dy"]
                else:
                    ua, ub = W - (p["y"] + p["dy"]), W - p["y"]
            va, vb = p["z"], p["z"] + p["dz"]
            sx0, sy1 = to_screen(ua, va)
            sx1, sy0 = to_screen(ub, vb)
            base = p.get("color") or "#4CA8F2"
            doc.rect(sx0, sy0, sx1 - sx0, sy1 - sy0, fill=_face_fill(base, normal), stroke=darken(base, 0.24), lw=0.35)
            drawn_rects.append((sx0, sy0, sx1 - sx0, sy1 - sy0, p))
        # labels after all rectangles so that nearer boxes are not cut by far labels
        placed_labels = []
        for i, (lx, ly, bw, bh, p) in enumerate(drawn_rects):
            if bw < 13.0 or bh < 6.5:
                continue
            cx, cy = lx + bw / 2.0, ly + bh / 2.0
            covered = False
            for j in range(i + 1, len(drawn_rects)):
                ox, oy, ow, oh, _op = drawn_rects[j]
                if ox + 1.0 < cx < ox + ow - 1.0 and oy + 1.0 < cy < oy + oh - 1.0:
                    covered = True
                    break
            if covered:
                continue
            name = str(p.get("name") or "").strip()
            pkg = str(p.get("pkg_no") or "")
            maxw = max(4.0, bw - 4.0)
            label = None   # (kind, text1, text2, rect)
            if name and bw >= 32.0 and bh >= 10.0 and len(name) <= 26 and doc.text_width(name, 5.2, "regular") <= maxw:
                tw = doc.text_width(name, 5.2, "regular")
                if bh >= 18.0 and pkg and pkg != name and doc.text_width(pkg, 4.4, "regular") <= maxw:
                    tw2 = doc.text_width(pkg, 4.4, "regular")
                    wmax = max(tw, tw2)
                    label = ("two", name, pkg, (cx - wmax / 2.0 - 1.0, cy - 8.0, wmax + 2.0, 15.5))
                else:
                    label = ("one", name, None, (cx - tw / 2.0 - 1.0, cy - 5.0, tw + 2.0, 9.2))
            elif pkg:
                lbl = doc.fit_text(pkg, 4.4, "bold", maxw)
                if lbl and doc.text_width(lbl, 4.4, "bold") <= maxw:
                    tw = doc.text_width(lbl, 4.4, "bold")
                    label = ("pkg", lbl, None, (cx - tw / 2.0 - 1.0, cy - 4.6, tw + 2.0, 8.4))
            if not label:
                continue
            kind, l1, l2, rect = label
            rx, ry, rw, rh = rect
            conflict = False
            for (px, py, pw, ph) in placed_labels:
                ox = min(rx + rw, px + pw) - max(rx, px)
                oy = min(ry + rh, py + ph) - max(ry, py)
                if ox > 0 and oy > 0 and ox * oy > 0.08 * min(rw * rh, pw * ph):
                    conflict = True
                    break
            if conflict:
                continue
            placed_labels.append(rect)
            if kind == "two":
                doc.text(cx, cy - 1.2, l1, size=5.2, style="regular", color="#15202F", align="center", max_width=maxw)
                doc.text(cx, cy + 4.9, l2, size=4.4, style="regular", color="#4B5565", align="center", max_width=maxw)
            elif kind == "one":
                doc.text(cx, cy + 1.8, l1, size=5.2, style="regular", color="#15202F", align="center", max_width=maxw)
            else:
                doc.text(cx, cy + 1.5, l1, size=4.4, style="bold", color="#15202F", align="center", max_width=maxw)
        # door marker on side views
        if mode in ("left", "right"):
            marker_key = "label_tail" if str(spec.get("category")) == "road_flatbed" else "label_door"
            if mode == "left":
                txt = self.t(marker_key)
                doc.text(rx1 - 2.0, ry0 - 1.5 if ry0 - 1.5 > y + 6 else ry0 + 8.0, txt, size=5.2, style="bold", color=ACCENT, align="right")
                doc.line(rx0, ry1 + 1.0, rx1, ry1 + 1.0, color=ACCENT, lw=0.8)
            else:
                txt = self.t(marker_key)
                doc.text(rx0 + 2.0, ry0 - 1.5 if ry0 - 1.5 > y + 6 else ry0 + 8.0, txt, size=5.2, style="bold", color=ACCENT)
                doc.line(rx0, ry1 + 1.0, rx1, ry1 + 1.0, color=ACCENT, lw=0.8)

    def _draw_ortho_block(self, y, container):
        doc = self.doc
        spec = container.get("spec") or {}
        title = self.t("ortho_title")
        sub = self.t("ortho_sub")
        # block height: title + 2 rows of (caption 11 + view 84) + gap
        block_h = 22.0 + 2.0 * (11.0 + 86.0 + 6.0) + 2.0
        if y + block_h > self._bottom():
            y = self._new_page(True)
        y = self._section_title(title, y, sub)
        gap = 10.0
        cw2 = (self.cw - gap) / 2.0
        vh = 86.0
        is_road = str(spec.get("category")) == "road_flatbed"
        modes = [("left", "view_left"), ("right", "view_right"),
                 ("front", "view_front_road" if is_road else "view_front"),
                 ("back", "view_back_road" if is_road else "view_back")]
        for i, (mode, key) in enumerate(modes):
            col = i % 2
            row = i // 2
            x = self.ml + col * (cw2 + gap)
            yy = y + row * (11.0 + vh + 6.0)
            # caption + dims hint
            doc.text(x, yy + 7.0, self.t(key), size=7.3, style="bold", color="#31465F")
            if mode in ("left", "right"):
                hint = f"L {spec.get('length', 0):.0f} × H {spec.get('height', 0):.0f} mm"
            else:
                hint = f"W {spec.get('width', 0):.0f} × H {spec.get('height', 0):.0f} mm"
            doc.text(x + cw2, yy + 7.0, hint, size=5.8, style="regular", color=MUTED, align="right")
            self._draw_ortho_scene(x, yy + 11.0, cw2, vh, spec, container.get("placements") or [], mode)
        return y + 22.0 + 2.0 * (11.0 + vh + 6.0)

    # ------------------------------------------------------------------ legends & warnings
    def _measure_legend(self, width, cols=2, size=6.6):
        doc = self.doc
        col_w = (width - (cols - 1) * 12.0) / cols
        entries = []
        for kind, key, sample in LEGEND_ORDER:
            txt = self.t(key)
            lines = doc.wrap_text(txt, col_w - 16.0, size=size, style="regular")
            entries.append((kind, sample, lines, max(11.0, len(lines) * (size + 2.2))))
        rows = []
        for i in range(0, len(entries), cols):
            chunk = entries[i:i + cols]
            rows.append((chunk, max(e[3] for e in chunk)))
        total_h = 14.0 + sum(r[1] + 2.0 for r in rows)
        return rows, col_w, total_h

    def _draw_legend(self, y, cols=2, size=6.6):
        doc = self.doc
        rows, col_w, total_h = self._measure_legend(self.cw, cols, size)
        y = self._ensure(y, total_h + 4.0)
        y = self._section_title(self.t("legend_title"), y)
        # re-measure with actual widths (same)
        for chunk, rh in rows:
            for ci, (kind, sample, lines, h) in enumerate(chunk):
                x = self.ml + ci * (col_w + 12.0)
                draw_icon(doc, kind, x, y + 0.5, None)
                ty = y + 8.0
                for ln in lines:
                    doc.text(x + 14.0, ty, ln, size=size, style="regular", color="#334155")
                    ty += size + 2.2
            y += rh + 2.0
        return y + 4.0

    def _draw_issues(self, y, issues, title=None):
        doc = self.doc
        items = []
        for iss in issues or []:
            txt = format_issue(iss, self.lang)
            sev = iss.get("severity", "warning")
            items.append((sev, txt))
        if not items:
            items = [("ok", self.t("no_warnings"))]
        # measure
        def measure(width):
            hs = []
            for sev, txt in items:
                lines = doc.wrap_text(txt, width - 16.0, size=7.3, style="regular")
                hs.append(max(11.0, len(lines) * 9.4 + 1.5))
            return hs
        width = self.cw
        hs = measure(width)
        head_h = 18.0 if title is not None else 0.0
        if y + head_h + sum(hs) + 6.0 > self._bottom():
            y = self._new_page(True)
        if title is not None:
            y = self._section_title(title, y)
        for (sev, txt), h in zip(items, hs):
            sc = STATUS_COLORS["feasible"] if sev in ("ok", "info") else STATUS_COLORS.get("confirm" if sev == "warning" else "infeasible")
            doc.circle(self.ml + 3.2, y + 4.6, 2.1, fill=sc["dot"])
            lines = doc.wrap_text(txt, width - 16.0, size=7.3, style="regular")
            ty = y + 7.2
            for ln in lines:
                doc.text(self.ml + 10.0, ty, ln, size=7.3, style="regular", color="#334155")
                ty += 9.4
            y += h
        return y + 4.0

    def _color_legend(self, y, container):
        """Colour legend for cargo in this container, derived from project rows."""
        doc = self.doc
        rows, _groups = self._loaded_rows_info(container)
        if not rows:
            return y
        entries = []
        for r, c in rows:
            desc = " ".join(p for p in [str(r.get("description") or "").strip(),
                                        str(r.get("model") or "").strip()] if p) or "—"
            entries.append((r.get("color") or "#4CA8F2", f"{desc}  ×{c}"))
        cols = 3 if len(entries) > 4 else 2
        col_w = (self.cw - (cols - 1) * 10.0) / cols
        # wrap names
        items = []
        for color, txt in entries:
            lines = doc.wrap_text(txt, col_w - 22.0, size=6.8, style="regular")
            if not lines:
                lines = ["—"]
            if len(lines) > 2:
                lines = lines[:2]
                lines[1] = doc.fit_text(lines[1] + "…", 6.8, "regular", col_w - 22.0)
            items.append((color, lines, max(12.0, len(lines) * 8.8 + 2.0)))
        row_chunks = []
        for i in range(0, len(items), cols):
            chunk = items[i:i + cols]
            row_chunks.append((chunk, max(it[2] for it in chunk)))
        total_h = 16.0 + sum(ch[1] for ch in row_chunks)
        y = self._ensure(y, total_h + 4.0)
        y = self._section_title(self.t("legend_colors_title"), y)
        for chunk, rh in row_chunks:
            for ci, (color, lines, h) in enumerate(chunk):
                x = self.ml + ci * (col_w + 10.0)
                doc.round_rect(x, y + 1.0, 8.0, 8.0, 1.6, fill=color, stroke=darken(color, 0.2), lw=0.35)
                ty = y + 7.2
                for ln in lines:
                    doc.text(x + 12.0, ty, ln, size=6.8, style="regular", color="#334155")
                    ty += 8.8
            y += rh
        return y + 4.0

    # ------------------------------------------------------------------ 3D section
    def _draw_3d_section(self, y, container):
        doc = self.doc
        spec = container.get("spec") or {}
        cat = str(spec.get("category") or "closed")
        idx = container.get("index", 0) + 1
        title = f"{self.t('views3d_title')} · {self.t('container_of', i=idx, n=self.container_count)} · {container['container_type']}"
        doc.text(self.ml, y + 12, title, size=12.5, style="bold", color=NAVY, max_width=self.cw - 80)
        self._status_pill(self.page_w - self.mr, y + 0.5, container.get("status", "confirm"), align_right=True)
        y += 19.0
        doc.text(self.ml, y + 7, self.t("views3d_sub"), size=7.0, style="regular", color=MUTED, max_width=self.cw)
        y += 16.0
        # two isometric views
        k_iso1 = "view_iso1_road" if cat == "road_flatbed" else "view_iso1"
        k_iso2 = "view_iso2_road" if cat == "road_flatbed" else "view_iso2"
        y = self._draw_iso_view(y, container, k_iso1, -45.0, 30.0, height=170.0)
        y = self._draw_iso_view(y, container, k_iso2, -135.0, 28.0, height=170.0)
        # top view
        y = self._draw_iso_view(y, container, "view_top", 0.0, 90.0, top=True, height=90.0)
        # legends & warnings
        y = self._color_legend(y + 2.0, container)
        y = self._draw_legend(y, cols=2)
        # issues (container + plan-level on first container)
        issues = list(container.get("issues") or [])
        if idx == 1:
            issues = list(self.plan.get("issues") or []) + issues
        y = self._ensure(y, 46.0)
        y = self._section_title(self.t("warnings_title"), y)
        # draw issues with pagination
        doc = self.doc
        items = [(i.get("severity", "warning"), format_issue(i, self.lang)) for i in issues]
        if not items:
            items = [("ok", self.t("no_warnings"))]
        for sev, txt in items:
            lines = doc.wrap_text(txt, self.cw - 16.0, size=7.3, style="regular")
            need = len(lines) * 9.4 + 4.0
            if y + need > self._bottom():
                y = self._new_page(True)
                y = self._section_title(self.t("warnings_title") + " (cont.)", y)
            sc = STATUS_COLORS["feasible"] if sev in ("ok", "info") else STATUS_COLORS.get("confirm" if sev == "warning" else "infeasible")
            doc.circle(self.ml + 3.2, y + 4.6, 2.1, fill=sc["dot"])
            ty = y + 7.2
            for ln in lines:
                doc.text(self.ml + 10.0, ty, ln, size=7.3, style="regular", color="#334155")
                ty += 9.4
            y += need
        return y

    # ------------------------------------------------------------------ plan summary & unloaded
    def _draw_summary_page(self):
        doc = self.doc
        self.label = self.t("plan_summary_title")
        y = self._new_page(True)
        y = self._section_title(self.t("plan_summary_title"), y)
        # objective line
        objective_label = self.t("obj_" + str(self.plan.get("objective") or "min_containers"))
        algo = self.plan.get("algorithm") or {}
        strat_key = "strategy_" + str(self.plan.get("strategy") or "compact")
        if strat_key not in T:
            strat_key = "strategy_compact"
        meta = self.t("report_plan_meta", objective=objective_label, strategy=self.t(strat_key),
                      algo=algo.get("name") or ALGORITHM_NAME, ver=algo.get("version") or ALGORITHM_VERSION)
        doc.text(self.ml, y + 6, meta, size=6.8, style="regular", color=MUTED, max_width=self.cw)
        y += 15.0
        # summary table
        cols = [("col_container", 58), ("col_type", 52), ("col_internal_dims", 118), ("col_util", 56),
                ("col_weight", 72), ("col_status", 74), ("col_notes", 101)]
        widths = [w for _k, w in cols]
        scale = self.cw / sum(widths)
        widths = [w * scale for w in widths]
        xs = [self.ml]
        for w in widths[:-1]:
            xs.append(xs[-1] + w)
        hh = 16.0
        doc.rect(self.ml, y, self.cw, hh, fill=NAVY)
        for i, (k, _w) in enumerate(cols):
            if i in (0, 2):
                doc.text(xs[i] + 5, y + 11, self.t(k), size=6.8, style="bold", color="#FFFFFF", max_width=widths[i] - 6)
            else:
                doc.text(xs[i] + widths[i] / 2.0, y + 11, self.t(k), size=6.8, style="bold", color="#FFFFFF", align="center", max_width=widths[i] - 4)
        y += hh
        for ci, c in enumerate(self.plan.get("containers") or []):
            m = c["metrics"]
            wtxt = f"{m['internal_length_mm']:.0f} × {m['internal_width_mm']:.0f} × {m['internal_height_mm']:.0f}"
            util = f"{m['volume_utilization_pct']:.1f}%"
            wgt = f"{m['total_weight_kg']:,.0f} {self.t('unit_kg')}"
            notes_parts = []
            errs = c.get("errors", 0)
            warns = c.get("warnings", 0)
            if errs:
                notes_parts.append(f"{self.t('status_infeasible')}: {errs}")
            if warns:
                wkey = "status_confirmed" if c.get("status") == "confirmed" else "status_confirm"
                notes_parts.append(f"{self.t(wkey)}: {warns}")
            note_txt = " · ".join(notes_parts) if notes_parts else "—"
            rh = 18.0
            if y + rh > self._bottom():
                y = self._new_page(True)
            if ci % 2 == 1:
                doc.rect(self.ml, y, self.cw, rh, fill="#FAFBFD")
            doc.text(xs[0] + 5, y + 12, c.get("id", f"C{ci + 1}"), size=7.6, style="bold", color=NAVY)
            doc.text(xs[1] + widths[1] / 2.0, y + 12, c["container_type"], size=7.4, style="bold", color=INK, align="center")
            doc.text(xs[2] + 5, y + 12, wtxt, size=6.8, style="regular", color=INK, max_width=widths[2] - 6)
            doc.text(xs[3] + widths[3] / 2.0, y + 12, util, size=7.4, style="bold", color=ACCENT, align="center")
            doc.text(xs[4] + widths[4] / 2.0, y + 12, wgt, size=6.9, style="regular", color=INK, align="center", max_width=widths[4] - 4)
            self._status_pill(xs[5] + widths[5] / 2.0 - (doc.text_width(self.t("status_" + c["status"]), 7.0, "bold") + 22.0) / 2.0,
                              y + 2.2, c["status"])
            # shrink pill text is drawn at 7.6 -> fine, centre approximate
            doc.text(xs[6] + 4, y + 12, note_txt, size=6.4, style="regular", color=MUTED, max_width=widths[6] - 6)
            doc.line(self.ml, y + rh, self.page_w - self.mr, y + rh, color="#EDF0F5", lw=0.4)
            y += rh
        s = self.plan.get("summary") or {}
        total_txt = self.t("total_containers", n=s.get("container_count", len(self.plan.get("containers") or [])))
        doc.text(self.ml, y + 12, total_txt, size=8.0, style="bold", color=NAVY)
        cost_txt = (f"{self.t('plan_total_cost')}: {s['total_cost']:,.2f}" if s.get("total_cost") is not None
                    else f"{self.t('plan_total_cost')}: {self.t('not_available')}")
        doc.text(self.page_w - self.mr, y + 12, cost_txt, size=7.2, style="regular", color="#334155", align="right")
        y += 22.0
        # unloaded items
        unloaded = self.plan.get("unloaded") or []
        if unloaded:
            y = self._ensure(y, 60.0)
            y = self._section_title(self.t("unloaded_title"), y, self.t("unloaded_note"))
            # header
            if y + 16 > self._bottom():
                y = self._new_page(True)
            ucols = [self.t("col_pkg"), self.t("col_desc"), self.t("col_qty"), self.t("col_reason")]
            uw = [76.0, self.cw - 76.0 - 32.0 - 200.0, 32.0, 200.0]
            ux = [self.ml, self.ml + uw[0], self.ml + uw[0] + uw[1], self.ml + uw[0] + uw[1] + uw[2]]
            doc.rect(self.ml, y, self.cw, 15.0, fill="#B42318")
            doc.text(ux[0] + 5, y + 10.4, ucols[0], size=6.9, style="bold", color="#FFFFFF")
            doc.text(ux[1] + 5, y + 10.4, ucols[1], size=6.9, style="bold", color="#FFFFFF")
            doc.text(ux[2] + uw[2] / 2.0, y + 10.4, ucols[2], size=6.9, style="bold", color="#FFFFFF", align="center")
            doc.text(ux[3] + 5, y + 10.4, ucols[3], size=6.9, style="bold", color="#FFFFFF")
            y += 15.0
            for u in unloaded:
                reason = format_issue({"code": u.get("reason"), "params": u.get("reason_params") or {"pkg": u.get("pkg_no", "")}}, self.lang)
                rlines = doc.wrap_text(reason, uw[3] - 10.0, size=6.8, style="regular")
                dlines = doc.wrap_text(str(u.get("name") or "—"), uw[1] - 10.0, size=6.9, style="regular")
                nl = max(len(rlines), len(dlines), 1)
                rh = max(16.0, nl * 8.8 + 5.0)
                if y + rh > self._bottom():
                    y = self._new_page(True)
                doc.rect(ux[0], y + 3.0, 2.6, rh - 6.0, fill=u.get("color") or "#4CA8F2")
                doc.text(ux[0] + 7, y + 11.0, str(u.get("pkg_no") or ""), size=7.0, style="bold", color=INK, max_width=uw[0] - 9)
                ty = y + 11.0
                for ln in dlines:
                    doc.text(ux[1] + 5, ty, ln, size=6.9, style="regular", color=INK)
                    ty += 8.8
                doc.text(ux[2] + uw[2] / 2.0, y + 11.0, str(u.get("qty", 1)), size=6.9, style="regular", color=INK, align="center")
                ty = y + 11.0
                for ln in rlines:
                    doc.text(ux[3] + 5, ty, ln, size=6.8, style="regular", color="#B42318")
                    ty += 8.8
                doc.line(self.ml, y + rh, self.page_w - self.mr, y + rh, color="#EDF0F5", lw=0.4)
                y += rh
            y += 8.0
        # status legend + disclaimer / notes
        y = self._ensure(y, 110.0)
        y = self._section_title(self.t("status_legend_title"), y)
        for st in ("feasible", "confirmed", "confirm", "infeasible"):
            w = self._status_pill(self.ml, y, st)
            desc = doc.wrap_text(self.t("feasibility_" + st), self.cw - w - 14.0, size=6.9, style="regular")
            ty = y + 10.2
            for ln in desc:
                doc.text(self.ml + w + 8.0, ty, ln, size=6.9, style="regular", color="#334155")
                ty += 9.0
            y = max(y + 17.0, ty + 2.0)
        y += 4.0
        y = self._ensure(y, 60.0)
        y = self._section_title(self.t("disclaimer_title"), y)
        for key in ("disclaimer", "disclaimer_volume", "disclaimer_weight"):
            txt = self.t(key)
            lines = doc.wrap_text(txt, self.cw - 26.0, size=6.9, style="regular")
            need = len(lines) * 9.2 + 4.0
            if y + need > self._bottom():
                y = self._new_page(True)
            doc.circle(self.ml + 4.0, y + 4.4, 1.5, fill=ACCENT)
            ty = y + 7.2
            for ln in lines:
                doc.text(self.ml + 11.0, ty, ln, size=6.9, style="regular", color="#475467")
                ty += 9.2
            y = ty + 2.0
        return y

    # ------------------------------------------------------------------ container flow
    def _draw_container(self, container):
        doc = self.doc
        self.container_index = container.get("index", 0)
        idx = self.container_index + 1
        self.label = f"{self.t('container_of', i=idx, n=self.container_count)} · {container['container_type']}"
        # ----- summary page 1
        doc.new_page()
        y = self._full_header()
        y = self._container_title(y, container)
        y = self._draw_cards(y, container)
        y = self._draw_table(y, container)
        y = self._draw_ortho_block(y + 2.0, container)
        # ----- 3D page(s)
        doc.new_page()
        y = self._compact_header()
        y = self._draw_3d_section(y, container)
        # node: ortho may have overflowed onto its own page; new_page starts 3D fresh.
        return y

    # ------------------------------------------------------------------ footer & build
    def _draw_footers(self):
        doc = self.doc
        saved_ops = doc.ops
        total = len(doc.pages)
        tagline = self.t("footer_tagline", ver=ALGORITHM_VERSION)
        for i, pg in enumerate(doc.pages):
            doc.ops = pg["ops"]
            yb = self.page_h - 24.0
            doc.line(self.ml, yb - 8.0, self.page_w - self.mr, yb - 8.0, color=LINE, lw=0.5)
            doc.text(self.ml, yb, tagline, size=6.0, style="regular", color=MUTED, max_width=self.cw - 80.0)
            doc.text(self.page_w - self.mr, yb, self.t("page_of", page=i + 1, total=total), size=6.4, style="regular",
                     color=MUTED, align="right")
        doc.ops = saved_ops

    def build(self):
        containers = self.plan.get("containers") or []
        if not containers:
            # produce a minimal info page
            doc = self.doc
            self.label = ""
            doc.new_page()
            y = self._full_header()
            y = self._section_title(self.t("warnings_title"), y)
            y = self._draw_issues(y, self.plan.get("issues") or [], None)
            if self.plan.get("unloaded"):
                self._draw_summary_page()
        else:
            for c in containers:
                self._draw_container(c)
            self._draw_summary_page()
        self._draw_footers()
        return self.doc.save()


def build_report_pdf(project, plan, lang="zh", logo=None, font_dir=None):
    """Render the full multilingual PDF report and return bytes."""
    rb = ReportBuilder(project, plan, lang=lang, logo=logo, font_dir=font_dir)
    return rb.build()
