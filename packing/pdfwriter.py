"""Small dependency-free PDF writer with TrueType (CID) embedding, PNG/JPEG images and vector paths.

All public drawing coordinates use a top-left origin in points (1/72 inch), which is converted
internally to PDF's bottom-left coordinate system.
"""
import hashlib
import re
import struct
import zlib

from .fonts import load_fonts

A4_W = 595.276
A4_H = 841.89


# ---------------------------------------------------------------------------
# colours
# ---------------------------------------------------------------------------

def hex_to_rgb(c):
    if isinstance(c, (tuple, list)):
        return tuple(max(0.0, min(1.0, float(v))) for v in c[:3])
    s = str(c or "#000000").strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (0.0, 0.0, 0.0)
    try:
        return (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0)
    except Exception:
        return (0.0, 0.0, 0.0)


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v * 255)))) for v in rgb[:3])


def blend(c1, c2, t):
    a = hex_to_rgb(c1)
    b = hex_to_rgb(c2)
    return rgb_to_hex(tuple(a[i] * (1 - t) + b[i] * t for i in range(3)))


def darken(c, amount):
    return blend(c, "#000000", amount)


def lighten(c, amount):
    return blend(c, "#FFFFFF", amount)


def _fill_cmd(c):
    r, g, b = hex_to_rgb(c)
    return f"{r:.4f} {g:.4f} {b:.4f} rg"


def _stroke_cmd(c):
    r, g, b = hex_to_rgb(c)
    return f"{r:.4f} {g:.4f} {b:.4f} RG"


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def jpeg_info(data):
    i = 2
    w = h = None
    comps = 3
    n = len(data)
    while i < n - 1:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        i += 2
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > n:
            break
        seglen = struct.unpack_from(">H", data, i)[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if i + 8 <= n:
                h, w = struct.unpack_from(">HH", data, i + 3)
                comps = data[i + 7]
            break
        if seglen < 2:
            break
        i += seglen
    if not w or not h:
        raise ValueError("Invalid JPEG file")
    return w, h, comps


def decode_png(data):
    """Decode a non-interlaced 8-bit PNG into RGB + optional alpha bytes."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a PNG file")
    pos = 8
    w = h = bit = ctype = interlace = None
    palette = None
    trns = None
    idat = bytearray()
    while pos + 8 <= len(data):
        ln, typ = struct.unpack_from(">I4s", data, pos)
        chunk = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            w, h, bit, ctype, comp, flt, interlace = struct.unpack(">IIBBBBB", chunk[:13])
        elif typ == b"PLTE":
            palette = [tuple(chunk[i:i + 3]) for i in range(0, len(chunk) - 2, 3)]
        elif typ == b"tRNS":
            trns = chunk
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
    if not w or not h:
        raise ValueError("PNG missing IHDR")
    if bit != 8 or interlace != 0:
        raise ValueError("Only non-interlaced 8-bit PNG is supported")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ValueError("Unsupported PNG colour type")
    raw = zlib.decompress(bytes(idat))
    bpp = channels
    stride = w * bpp
    if len(raw) < (stride + 1) * h:
        raise ValueError("Truncated PNG data")
    prev = bytearray(stride)
    rows = []
    p = 0
    for y in range(h):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pp = a + b - c
                pa = abs(pp - a)
                pb = abs(pp - b)
                pc = abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        elif ft != 0:
            raise ValueError("Unsupported PNG filter")
        rows.append(line)
        prev = line
    rgb = bytearray()
    alpha = bytearray()
    has_alpha = ctype in (4, 6) or (ctype == 3 and trns is not None) or (ctype in (0, 2) and trns is not None)
    if ctype == 2:
        for line in rows:
            rgb += line
        alpha = None
    elif ctype == 6:
        for line in rows:
            for x in range(w):
                o = x * 4
                rgb += line[o:o + 3]
                alpha.append(line[o + 3])
    elif ctype == 0:
        tr = None
        if trns and len(trns) >= 2:
            tr = struct.unpack(">H", trns[:2])[0]
        for line in rows:
            for x in range(w):
                v = line[x]
                rgb += bytes((v, v, v))
                if tr is not None:
                    alpha.append(0 if v == tr else 255)
        if tr is None:
            alpha = None
    elif ctype == 4:
        for line in rows:
            for x in range(w):
                v = line[2 * x]
                rgb += bytes((v, v, v))
                alpha.append(line[2 * x + 1])
    elif ctype == 3:
        if palette is None:
            raise ValueError("PNG palette missing")
        tr_list = list(trns) if trns else []
        for line in rows:
            for x in range(w):
                idx = line[x]
                r, g, b = palette[idx] if idx < len(palette) else (0, 0, 0)
                rgb += bytes((r, g, b))
                alpha.append(tr_list[idx] if idx < len(tr_list) else 255)
        if not trns:
            alpha = None
    if has_alpha and alpha is None:
        alpha = None
    if has_alpha and alpha is not None and len(alpha) != w * h:
        alpha = None
    return {"width": w, "height": h, "rgb": bytes(rgb), "alpha": bytes(alpha) if alpha is not None else None}


# ---------------------------------------------------------------------------
# PDF document
# ---------------------------------------------------------------------------

class PDFDoc:
    def __init__(self, width=A4_W, height=A4_H, font_dir=None, title="Container Loading Plan"):
        self.width = float(width)
        self.height = float(height)
        self.pages = []
        self.ops = []
        self.regular, self.bold = load_fonts(font_dir)
        self.fonts = {"regular": self.regular, "bold": self.bold}
        self.used = {"regular": set(), "bold": set()}
        self.cid_unicode = {"regular": {}, "bold": {}}
        self.images = []
        self._image_keys = {}
        self.title = title
        self.creator = "AI Container Loading Planner"
        self.new_page()

    # ------------------------------------------------------------------ pages
    def new_page(self):
        self.ops = []
        self.pages.append({"ops": self.ops, "width": self.width, "height": self.height})
        return self.pages[-1]

    @property
    def page_count(self):
        return len(self.pages)

    def _y(self, y):
        return self.height - float(y)

    def _pt(self, x, y):
        return f"{float(x):.2f} {self.height - float(y):.2f}"

    def raw(self, s):
        self.ops.append(s)

    # ------------------------------------------------------------------ shapes
    def rect(self, x, y, w, h, fill=None, stroke=None, lw=0.5):
        ops = []
        if fill is not None:
            ops.append(_fill_cmd(fill))
        if stroke is not None:
            ops.append(_stroke_cmd(stroke) + f" {lw:.2f} w")
        ops.append(f"{float(x):.2f} {self.height - float(y) - float(h):.2f} {float(w):.2f} {float(h):.2f} re")
        if fill is not None and stroke is not None:
            ops.append("B")
        elif fill is not None:
            ops.append("f")
        else:
            ops.append("S")
        self.raw(" ".join(ops))

    def round_rect(self, x, y, w, h, r, fill=None, stroke=None, lw=0.5):
        r = max(0.0, min(float(r), w / 2.0, h / 2.0))
        x0, y0, x1, y1 = float(x), float(y), float(x) + float(w), float(y) + float(h)
        k = 0.5522847498 * r
        ops = []
        if fill is not None:
            ops.append(_fill_cmd(fill))
        if stroke is not None:
            ops.append(_stroke_cmd(stroke) + f" {lw:.2f} w")
        seg = [
            ("m", x0 + r, y0),
            ("l", x1 - r, y0),
            ("c", x1 - r + k, y0, x1, y0 + r - k, x1, y0 + r),
            ("l", x1, y1 - r),
            ("c", x1, y1 - r + k, x1 - r + k, y1, x1 - r, y1),
            ("l", x0 + r, y1),
            ("c", x0 + r - k, y1, x0, y1 - r + k, x0, y1 - r),
            ("l", x0, y0 + r),
            ("c", x0, y0 + r - k, x0 + r - k, y0, x0 + r, y0),
            ("h",),
        ]
        for s in seg:
            if s[0] == "m":
                ops.append(f"{s[1]:.2f} {self._y(s[2]):.2f} m")
            elif s[0] == "l":
                ops.append(f"{s[1]:.2f} {self._y(s[2]):.2f} l")
            elif s[0] == "c":
                ops.append(f"{s[1]:.2f} {self._y(s[2]):.2f} {s[3]:.2f} {self._y(s[4]):.2f} {s[5]:.2f} {self._y(s[6]):.2f} c")
            else:
                ops.append("h")
        if fill is not None and stroke is not None:
            ops.append("B")
        elif fill is not None:
            ops.append("f")
        else:
            ops.append("S")
        self.raw(" ".join(ops))

    def line(self, x1, y1, x2, y2, color="#333333", lw=0.5, dash=None):
        ops = ["q", _stroke_cmd(color), f"{lw:.2f} w", f"1 J"]
        if dash:
            ops.append(f"[{dash[0]:.1f} {dash[1]:.1f}] 0 d")
        ops.append(f"{x1:.2f} {self._y(y1):.2f} m {x2:.2f} {self._y(y2):.2f} l S Q")
        self.raw(" ".join(ops))

    def polygon(self, points, fill=None, stroke=None, lw=0.5, close=True, join="round"):
        if not points:
            return
        ops = []
        if fill is not None:
            ops.append(_fill_cmd(fill))
        if stroke is not None:
            ops.append(_stroke_cmd(stroke) + f" {lw:.2f} w 1 j")
        first = True
        for (px, py) in points:
            ops.append(f"{px:.2f} {self._y(py):.2f} {'m' if first else 'l'}")
            first = False
        if close:
            ops.append("h")
        if fill is not None and stroke is not None:
            ops.append("B")
        elif fill is not None:
            ops.append("f")
        else:
            ops.append("S")
        self.raw(" ".join(ops))

    def polyline(self, points, color="#333333", lw=0.5, dash=None):
        if len(points) < 2:
            return
        ops = ["q", _stroke_cmd(color), f"{lw:.2f} w", "1 J", "1 j"]
        if dash:
            ops.append(f"[{dash[0]:.1f} {dash[1]:.1f}] 0 d")
        first = True
        for (px, py) in points:
            ops.append(f"{px:.2f} {self._y(py):.2f} {'m' if first else 'l'}")
            first = False
        ops.append("S Q")
        self.raw(" ".join(ops))

    def circle(self, cx, cy, r, fill=None, stroke=None, lw=0.5):
        k = 0.5522847498 * r
        x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
        ops = []
        if fill is not None:
            ops.append(_fill_cmd(fill))
        if stroke is not None:
            ops.append(_stroke_cmd(stroke) + f" {lw:.2f} w")
        ops.append(f"{cx + r:.2f} {self._y(cy):.2f} m")
        ops.append(f"{x1:.2f} {self._y(cy - k):.2f} {cx + k:.2f} {self._y(y0):.2f} {cx:.2f} {self._y(y0):.2f} c")
        ops.append(f"{cx - k:.2f} {self._y(y0):.2f} {x0:.2f} {self._y(cy - k):.2f} {x0:.2f} {self._y(cy):.2f} c")
        ops.append(f"{x0:.2f} {self._y(cy + k):.2f} {cx - k:.2f} {self._y(y1):.2f} {cx:.2f} {self._y(y1):.2f} c")
        ops.append(f"{cx + k:.2f} {self._y(y1):.2f} {x1:.2f} {self._y(cy + k):.2f} {cx + r:.2f} {self._y(cy):.2f} c")
        ops.append("h")
        if fill is not None and stroke is not None:
            ops.append("B")
        elif fill is not None:
            ops.append("f")
        else:
            ops.append("S")
        self.raw(" ".join(ops))

    def draw_path(self, cmds, fill=None, stroke=None, lw=0.5, evenodd=False, close_fill=True):
        """cmds: list of ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x3,y3) ('Z',) in top-left coords."""
        if not cmds:
            return
        ops = ["q"]
        if fill is not None:
            ops.append(_fill_cmd(fill))
        if stroke is not None:
            ops.append(_stroke_cmd(stroke) + f" {lw:.2f} w 1 J 1 j")
        for c in cmds:
            if c[0] == "M":
                ops.append(f"{c[1]:.2f} {self._y(c[2]):.2f} m")
            elif c[0] == "L":
                ops.append(f"{c[1]:.2f} {self._y(c[2]):.2f} l")
            elif c[0] == "C":
                ops.append(f"{c[1]:.2f} {self._y(c[2]):.2f} {c[3]:.2f} {self._y(c[4]):.2f} {c[5]:.2f} {self._y(c[6]):.2f} c")
            elif c[0] == "Z":
                ops.append("h")
        if fill is not None and stroke is not None:
            ops.append("B*" if evenodd else "B")
        elif fill is not None:
            ops.append("f*" if evenodd else "f")
        else:
            ops.append("S")
        ops.append("Q")
        self.raw(" ".join(ops))

    def clip_rect(self, x, y, w, h, inside_callback=None):
        """Use q ... re W n ... Q block; caller must wrap with raw('q')/raw('Q') or use callback."""
        self.raw(f"q {x:.2f} {self.height - y - h:.2f} {w:.2f} {h:.2f} re W n")

    # ------------------------------------------------------------------ text
    def _resolve_char(self, ch, font):
        cp = ord(ch)
        if cp == 0x0A or cp == 0x0D or cp == 0x09:
            cp = 32
        g = font.cmap.get(cp)
        use_ch = ch
        if g is None:
            repl = {"\u00a0": " ", "\u200b": None, "\u2011": "-", "\u2010": "-", "\u2212": "-", "\u00ad": None}
            if ch in repl:
                rc = repl[ch]
                if rc is None:
                    return None, None
                cp = ord(rc)
                use_ch = rc
                g = font.cmap.get(cp)
            if g is None:
                g = font.cmap.get(ord("?"), 0)
                use_ch = "?"
                cp = ord("?")
        return g, use_ch

    def _encode(self, s, style):
        font = self.fonts[style]
        gids = []
        for ch in str(s):
            if ord(ch) < 32 and ch not in "\n\r\t":
                continue
            g, use_ch = self._resolve_char(ch, font)
            if g is None:
                continue
            gids.append(g)
            self.used[style].add(g)
            prev = self.cid_unicode[style].get(g)
            if prev is None or (prev == "?" and use_ch != "?"):
                self.cid_unicode[style][g] = use_ch
        return gids

    def text_width(self, s, size=9.0, style="regular"):
        font = self.fonts[style]
        total = 0.0
        for ch in str(s if s is not None else ""):
            g, use_ch = self._resolve_char(ch, font)
            if g is None:
                continue
            try:
                total += font.advances[g]
            except Exception:
                pass
        return total * float(size) / float(font.unitsPerEm or 1000)

    def text(self, x, y, s, size=9.0, style="regular", color="#1A2233", align="left", max_width=None):
        """Draw text at baseline (x, y) in top-left coordinates. Returns drawn width."""
        s = "" if s is None else str(s)
        if max_width is not None and max_width > 0:
            if self.text_width(s, size, style) > max_width:
                s = self.fit_text(s, size, style, max_width)
        if not s:
            return 0.0
        w = self.text_width(s, size, style)
        if align == "center":
            x = x - w / 2.0
        elif align == "right":
            x = x - w
        gids = self._encode(s, style)
        if not gids:
            return 0.0
        hexstr = "".join(f"{g:04X}" for g in gids)
        font_res = "F1" if style == "regular" else "F2"
        self.raw(f"q {_fill_cmd(color)} BT /{font_res} {float(size):.2f} Tf 1 0 0 1 {float(x):.2f} {self.height - float(y):.2f} Tm <{hexstr}> Tj ET Q")
        return w

    def fit_text(self, s, size, style, max_width):
        s = "" if s is None else str(s)
        if not s:
            return ""
        if max_width <= 0:
            return ""
        if self.text_width(s, size, style) <= max_width:
            return s
        ell = "…"
        ell_w = self.text_width(ell, size, style)
        if ell_w > max_width:
            ell = ".."
            ell_w = self.text_width(ell, size, style)
        if ell_w > max_width:
            return ""
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.text_width(s[:mid], size, style) + ell_w <= max_width:
                lo = mid
            else:
                hi = mid - 1
        return s[:lo].rstrip() + ell

    def wrap_text(self, text, max_width, size=9.0, style="regular"):
        """Wrap text to max_width. CJK characters are breakable individually, Latin by words."""
        text = "" if text is None else str(text)
        if max_width <= 0:
            return []
        out = []
        font = self.fonts[style]
        upem = float(font.unitsPerEm or 1000)

        def cw(ch):
            g, use_ch = self._resolve_char(ch, font)
            if g is None:
                return 0.0
            try:
                return font.advances[g] * float(size) / upem
            except Exception:
                return 0.0

        def is_cjk(ch):
            o = ord(ch)
            return (0x2E80 <= o <= 0x9FFF) or (0x3000 <= o <= 0x303F) or (0xFF00 <= o <= 0xFFEF) or (0xAC00 <= o <= 0xD7AF)

        for para in text.split("\n"):
            if para == "":
                out.append("")
                continue
            units = []
            buf = ""
            for ch in para:
                if ch.isspace():
                    if buf:
                        units.append(buf)
                        buf = ""
                    units.append(" ")
                elif is_cjk(ch):
                    if buf:
                        units.append(buf)
                        buf = ""
                    units.append(ch)
                else:
                    buf += ch
            if buf:
                units.append(buf)
            cur = ""
            cur_w = 0.0
            for u in units:
                if u == " ":
                    if cur:
                        cur += " "
                        cur_w += cw(" ")
                    continue
                uw = sum(cw(c) for c in u)
                if cur_w + uw <= max_width + 1e-6:
                    cur += u
                    cur_w += uw
                else:
                    if cur.strip():
                        out.append(cur.rstrip())
                        cur = ""
                        cur_w = 0.0
                    if uw <= max_width + 1e-6:
                        cur = u
                        cur_w = uw
                    else:
                        # break long token by characters
                        piece = ""
                        pw = 0.0
                        for c in u:
                            w_ch = cw(c)
                            if pw + w_ch > max_width + 1e-6 and piece:
                                out.append(piece)
                                piece = ""
                                pw = 0.0
                            piece += c
                            pw += w_ch
                        cur = piece
                        cur_w = pw
            if cur.strip() or not out:
                out.append(cur.rstrip())
        return out

    # ------------------------------------------------------------------ images
    def register_image_file(self, path):
        with open(path, "rb") as f:
            data = f.read()
        return self.register_image_bytes(data)

    def register_image_bytes(self, data):
        key = hashlib.sha1(data).hexdigest()
        if key in self._image_keys:
            return self._image_keys[key]
        name = f"Im{len(self.images) + 1}"
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            info = decode_png(data)
            self.images.append({"name": name, "kind": "raw", "width": info["width"], "height": info["height"],
                                "rgb": info["rgb"], "alpha": info["alpha"]})
        elif data[:2] == b"\xff\xd8":
            w, h, comps = jpeg_info(data)
            self.images.append({"name": name, "kind": "jpeg", "width": w, "height": h, "data": data, "comps": comps})
        else:
            raise ValueError("Unsupported image format (PNG / JPG required)")
        self._image_keys[key] = name
        return name

    def draw_image(self, name_or_path, x, y, w, h):
        if isinstance(name_or_path, str) and name_or_path.startswith("Im") and name_or_path in [im["name"] for im in self.images]:
            name = name_or_path
        else:
            name = self.register_image_file(name_or_path)
        self.raw(f"q {float(w):.2f} 0 0 {float(h):.2f} {float(x):.2f} {self.height - float(y) - float(h):.2f} cm /{name} Do Q")
        return name

    # ------------------------------------------------------------------ save
    def _make_stream(self, dict_entries, data, compress=True):
        if compress:
            payload = zlib.compress(data, 6)
            filt = " /Filter /FlateDecode"
        else:
            payload = data
            filt = ""
        head = f"<< {dict_entries} /Length {len(payload)}{filt} >>\nstream\n".encode("ascii")
        return head + payload + b"\nendstream"

    def save(self, path=None):
        # font objects
        font_refs = {}
        font_objs = {}   # temp name -> bytes
        obj_specs = []   # list of bytes bodies in id order (1-based index+1)

        def alloc(body=b""):
            obj_specs.append(body)
            return len(obj_specs)

        # reserve 1 catalog, 2 pages
        catalog_id = alloc()
        pages_id = alloc()

        # fonts
        font_resource_refs = {}
        for style in ("regular", "bold"):
            font = self.fonts[style]
            used = set(self.used[style])
            used.add(0)
            base_name = "CLPFont" if style == "regular" else "CLPFont-Bold"
            type0_id = alloc()
            cid_id = alloc()
            desc_id = alloc()
            file_id = alloc()
            tounicode_id = alloc()
            subset = font.subset_bytes(used)
            # W array
            gids = sorted(g for g in self.used[style] if g != 0)
            w_parts = []
            for g in gids:
                w = int(round(font.pdf_width(g)))
                w_parts.append(f"{g} [{w}]")
            w_arr = "[" + " ".join(w_parts) + "]" if w_parts else "[]"
            # descriptor
            bbox = [font.scaled(font.xMin), font.scaled(font.yMin), font.scaled(font.xMax), font.scaled(font.yMax)]
            asc = font.scaled(font.ascender)
            desc = font.scaled(font.descender)
            cap = font.scaled(font.capHeight)
            flags = 4
            desc_body = (
                f"<< /Type /FontDescriptor /FontName /{base_name} /Flags {flags} "
                f"/FontBBox [{bbox[0]:.0f} {bbox[1]:.0f} {bbox[2]:.0f} {bbox[3]:.0f}] "
                f"/ItalicAngle {font.italicAngle:.2f} /Ascent {asc:.0f} /Descent {desc:.0f} "
                f"/CapHeight {cap:.0f} /StemV 80 /FontFile2 {file_id} 0 R >>"
            ).encode("ascii")
            obj_specs[desc_id - 1] = desc_body
            obj_specs[file_id - 1] = self._make_stream(f"/Length1 {len(subset)}", subset, compress=True)
            cid_body = (
                f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{base_name} "
                f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                f"/FontDescriptor {desc_id} 0 R /DW 1000 /W {w_arr} /CIDToGIDMap /Identity >>"
            ).encode("ascii")
            obj_specs[cid_id - 1] = cid_body
            # ToUnicode
            cmap_lines = [
                "/CIDInit /ProcSet findresource begin",
                "12 dict begin",
                "begincmap",
                "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
                "/CMapName /Adobe-Identity-UCS def",
                "/CMapType 2 def",
                "1 begincodespacerange",
                "<0000> <FFFF>",
                "endcodespacerange",
            ]
            mapping = self.cid_unicode[style]
            items = sorted(mapping.items())
            for i in range(0, len(items), 100):
                chunk = items[i:i + 100]
                cmap_lines.append(f"{len(chunk)} beginbfchar")
                for g, ch in chunk:
                    try:
                        uhex = ch.encode("utf-16-be").hex().upper()
                    except Exception:
                        uhex = "003F"
                    cmap_lines.append(f"<{g:04X}> <{uhex}>")
                cmap_lines.append("endbfchar")
            cmap_lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
            cmap_data = "\n".join(cmap_lines).encode("ascii")
            obj_specs[tounicode_id - 1] = self._make_stream("", cmap_data, compress=True)
            type0_body = (
                f"<< /Type /Font /Subtype /Type0 /BaseFont /{base_name} /Encoding /Identity-H "
                f"/DescendantFonts [{cid_id} 0 R] /ToUnicode {tounicode_id} 0 R >>"
            ).encode("ascii")
            obj_specs[type0_id - 1] = type0_body
            font_resource_refs["F1" if style == "regular" else "F2"] = type0_id

        # images
        image_refs = []
        for im in self.images:
            if im["kind"] == "jpeg":
                comps = im["comps"]
                if comps == 1:
                    cs = "/DeviceGray"
                    decode = ""
                elif comps == 4:
                    cs = "/DeviceCMYK"
                    decode = " /Decode [1 0 1 0 1 0 1 0]"
                else:
                    cs = "/DeviceRGB"
                    decode = ""
                body = (f"<< /Type /XObject /Subtype /Image /Width {im['width']} /Height {im['height']} "
                        f"/ColorSpace {cs} /BitsPerComponent 8 /Filter /DCTDecode{decode} /Length {len(im['data'])} >>\nstream\n").encode("ascii") \
                       + im["data"] + b"\nendstream"
                iid = alloc(body)
            else:
                smask_ref = ""
                if im.get("alpha"):
                    sm_id = alloc(self._make_stream(
                        f"/Type /XObject /Subtype /Image /Width {im['width']} /Height {im['height']} /ColorSpace /DeviceGray /BitsPerComponent 8",
                        im["alpha"], compress=True))
                    smask_ref = f" /SMask {sm_id} 0 R"
                body = self._make_stream(
                    f"/Type /XObject /Subtype /Image /Width {im['width']} /Height {im['height']} /ColorSpace /DeviceRGB /BitsPerComponent 8{smask_ref}",
                    im["rgb"], compress=True)
                iid = alloc(body)
            image_refs.append((im["name"], iid))

        font_dict = " ".join(f"/{n} {i} 0 R" for n, i in font_resource_refs.items())
        xobj_dict = " ".join(f"/{n} {i} 0 R" for n, i in image_refs)
        res = f"<< /Font << {font_dict} >>" + (f" /XObject << {xobj_dict} >>" if xobj_dict else "") + " >>"

        # page objects
        page_ids = []
        for pg in self.pages:
            content = "\n".join(pg["ops"]).encode("latin-1", errors="replace")
            cid = alloc(self._make_stream("", content, compress=True))
            w = pg.get("width", self.width)
            h = pg.get("height", self.height)
            pid = alloc(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {w:.3f} {h:.3f}] /Resources {res} /Contents {cid} 0 R >>".encode("ascii"))
            page_ids.append(pid)
        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        obj_specs[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
        obj_specs[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

        def pdf_str(s):
            try:
                return "<FEFF" + str(s).encode("utf-16-be").hex().upper() + ">"
            except Exception:
                return "()"

        info_body = (f"<< /Title {pdf_str(self.title)} /Producer {pdf_str(self.creator)} "
                     f"/Creator {pdf_str(self.creator)} >>").encode("ascii")
        info_id = alloc(info_body)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0] * (len(obj_specs) + 1)
        for i, body in enumerate(obj_specs, start=1):
            offsets[i] = len(out)
            out += f"{i} 0 obj\n".encode("ascii")
            out += body
            out += b"\nendobj\n"
        xref_pos = len(out)
        n = len(obj_specs)
        out += f"xref\n0 {n + 1}\n".encode("ascii")
        out += b"0000000000 65535 f \n"
        for i in range(1, n + 1):
            out += f"{offsets[i]:010d} 00000 n \n".encode("ascii")
        out += (f"trailer\n<< /Size {n + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n").encode("ascii")
        data = bytes(out)
        if path:
            with open(path, "wb") as f:
                f.write(data)
        return data
