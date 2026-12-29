"""Minimal TrueType parser + subsetter / PDF font embedding support.

Supports TTF and the first font of a TTC (e.g. Microsoft YaHei) with glyf outlines.
Subsetting keeps original glyph IDs, drops unused glyph outlines and rebuilds a standalone
sfnt that can be embedded as a PDF FontFile2 (Identity-H, CIDToGIDMap /Identity).
"""
import math
import os
import struct


def _u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _i16(b, o):
    return struct.unpack_from(">h", b, o)[0]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


class TTFont:
    def __init__(self, path, display_name=None):
        self.path = path
        self.display_name = display_name or os.path.splitext(os.path.basename(path))[0]
        with open(path, "rb") as f:
            self.data = f.read()
        data = self.data
        base = 0
        if data[:4] == b"ttcf":
            base = _u32(data, 12)
        self.base = base
        num_tables = _u16(data, base + 4)
        self.tables = {}
        for i in range(num_tables):
            off = base + 12 + 16 * i
            tag = data[off:off + 4].decode("latin-1")
            checksum, offset, length = struct.unpack_from(">III", data, off + 4)
            self.tables[tag] = (offset, length)
        for req in ("head", "hhea", "maxp", "hmtx", "cmap", "glyf", "loca"):
            if req not in self.tables:
                raise ValueError(f"font {path} missing table {req}")
        self._parse()

    def _parse(self):
        d = self.data
        T = self.tables
        ho, hl = T["head"]
        self.unitsPerEm = _u16(d, ho + 18) or 1000
        self.xMin = _i16(d, ho + 36)
        self.yMin = _i16(d, ho + 38)
        self.xMax = _i16(d, ho + 40)
        self.yMax = _i16(d, ho + 42)
        self.macStyle = _u16(d, ho + 44)
        self.indexToLocFormat = _i16(d, ho + 50)
        mo, ml = T["maxp"]
        self.numGlyphs = _u16(d, mo + 4)
        hho, hhl = T["hhea"]
        self.ascender = _i16(d, hho + 4)
        self.descender = _i16(d, hho + 6)
        self.lineGap = _i16(d, hho + 8)
        self.numHMetrics = _u16(d, hho + 34)
        self.advances = [0] * self.numGlyphs
        hmo, hml = T["hmtx"]
        last_adv = 0
        for g in range(self.numGlyphs):
            if g < self.numHMetrics:
                if hmo + 4 * g + 2 <= hmo + hml:
                    last_adv = _u16(d, hmo + 4 * g)
                self.advances[g] = last_adv
            else:
                self.advances[g] = last_adv
        self.capHeight = int(self.ascender * 0.72)
        self.italicAngle = 0.0
        if "post" in T:
            po, pl = T["post"]
            if pl >= 8:
                raw = struct.unpack_from(">i", d, po + 4)[0]
                self.italicAngle = raw / 65536.0
        if "OS/2" in T:
            oo, ol = T["OS/2"]
            if ol >= 90:
                ch = _i16(d, oo + 88)
                if ch > 0:
                    self.capHeight = ch
        # cmap: Unicode BMP / full
        co, cl = T["cmap"]
        cmap = d[co:co + cl]
        num_sub = _u16(cmap, 2)
        best12 = None
        best4 = None
        best_other = None
        for i in range(num_sub):
            pid, eid, off = struct.unpack_from(">HHI", cmap, 4 + 8 * i)
            if off + 2 > len(cmap):
                continue
            fmt = _u16(cmap, off)
            if fmt == 12:
                if best12 is None or (pid, eid) in ((3, 10), (0, 4), (0, 6)):
                    best12 = off
            elif fmt == 4:
                if best4 is None or (pid, eid) in ((3, 1), (0, 3), (0, 4)):
                    best4 = off
            elif fmt == 6:
                best_other = off
        self.cmap = {}
        if best12 is not None:
            off = best12
            ngroups = _u32(cmap, off + 12)
            for i in range(ngroups):
                s, e, g = struct.unpack_from(">III", cmap, off + 16 + 12 * i)
                if e - s > 0x30000:
                    continue
                for c in range(s, e + 1):
                    gid = g + (c - s)
                    if gid:
                        self.cmap[c] = gid
        elif best4 is not None:
            off = best4
            segc = _u16(cmap, off + 6) // 2
            endo = off + 14
            starto = endo + 2 * segc + 2
            deltao = starto + 2 * segc
            rangeo = deltao + 2 * segc
            for i in range(segc):
                end = _u16(cmap, endo + 2 * i)
                start = _u16(cmap, starto + 2 * i)
                if start > end:
                    continue
                delta = _i16(cmap, deltao + 2 * i)
                ro = _u16(cmap, rangeo + 2 * i)
                for c in range(start, min(end, 0xFFFE) + 1):
                    if ro == 0:
                        g = (c + delta) & 0xFFFF
                    else:
                        gi = rangeo + 2 * i + ro + 2 * (c - start)
                        if gi + 2 > len(cmap):
                            continue
                        g = _u16(cmap, gi)
                        if g:
                            g = (g + delta) & 0xFFFF
                    if g:
                        self.cmap[c] = g
        elif best_other is not None:
            off = best_other
            first = _u16(cmap, off + 6)
            cnt = _u16(cmap, off + 8)
            for i in range(cnt):
                g = _u16(cmap, off + 10 + 2 * i)
                if g:
                    self.cmap[first + i] = g

    def has(self, cp):
        return cp in self.cmap

    def gid(self, cp):
        return self.cmap.get(cp, 0)

    def pdf_width(self, gid):
        """Advance width in 1/1000 em."""
        try:
            adv = self.advances[gid] if 0 <= gid < len(self.advances) else 0
        except Exception:
            adv = 0
        return adv * 1000.0 / float(self.unitsPerEm or 1000)

    def scaled(self, val):
        return val * 1000.0 / float(self.unitsPerEm or 1000)

    # ------------------------------------------------------------------
    def _glyph_data(self, gid, offs, glyf_o, glyf_l):
        a = offs[gid]
        b = offs[gid + 1]
        if b <= a:
            return b""
        a = max(0, min(a, glyf_l))
        b = max(0, min(b, glyf_l))
        return self.data[glyf_o + a: glyf_o + b]

    def _loca_offsets(self):
        d = self.data
        lo, ll = self.tables["loca"]
        n = self.numGlyphs + 1
        offs = [0] * n
        if self.indexToLocFormat == 0:
            for i in range(n):
                if 2 * i + 2 <= ll:
                    offs[i] = _u16(d, lo + 2 * i) * 2
        else:
            for i in range(n):
                if 4 * i + 4 <= ll:
                    offs[i] = _u32(d, lo + 4 * i)
        return offs

    def subset_bytes(self, used_gids):
        """Return a standalone sfnt with only used glyph outlines (original GIDs preserved)."""
        try:
            return self._build_subset(used_gids)
        except Exception:
            return self.data

    def _build_subset(self, used_gids):
        d = self.data
        T = self.tables
        n = self.numGlyphs
        glyf_o, glyf_l = T["glyf"]
        loca_o, loca_l = T["loca"]
        offs = self._loca_offsets()
        need = set(int(g) for g in used_gids if 0 <= int(g) < n)
        need.add(0)
        # expand composite components
        stack = list(need)
        while stack:
            g = stack.pop()
            gd = self._glyph_data(g, offs, glyf_o, glyf_l)
            if len(gd) >= 10:
                nc = struct.unpack_from(">h", gd, 0)[0]
                if nc < 0:
                    p = 10
                    guard = 0
                    while p + 4 <= len(gd) and guard < 64:
                        guard += 1
                        flags, comp_gid = struct.unpack_from(">HH", gd, p)
                        p += 4
                        if comp_gid < n and comp_gid not in need:
                            need.add(comp_gid)
                            stack.append(comp_gid)
                        if flags & 0x0001:
                            p += 4
                        else:
                            p += 2
                        if flags & 0x0008:
                            p += 2
                        elif flags & 0x0040:
                            p += 4
                        elif flags & 0x0080:
                            p += 8
                        if not (flags & 0x0020):
                            break
        new_glyf = bytearray()
        new_loca = [0] * (n + 1)
        for g in range(n):
            new_loca[g] = len(new_glyf)
            if g in need:
                gd = self._glyph_data(g, offs, glyf_o, glyf_l)
                if gd:
                    new_glyf += gd
                    while len(new_glyf) % 4:
                        new_glyf.append(0)
        new_loca[n] = len(new_glyf)
        loca_bytes = b"".join(struct.pack(">I", o) for o in new_loca)
        keep = ["head", "hhea", "maxp", "hmtx", "cmap", "name", "OS/2", "post", "cvt ", "fpgm", "prep", "gasp"]
        new_tables = {}
        for tag in keep:
            if tag in T:
                o, l = T[tag]
                new_tables[tag] = bytearray(d[o:o + l])
        head = new_tables["head"]
        struct.pack_into(">I", head, 8, 0)             # checkSumAdjustment = 0
        struct.pack_into(">h", head, 50, 1)            # long loca offsets
        new_tables["glyf"] = bytearray(new_glyf)
        new_tables["loca"] = bytearray(loca_bytes)
        # recompute hhea numberOfHMetrics unchanged; ensure hmtx long enough for all glyphs
        tags = sorted(new_tables.keys())
        num = len(tags)
        entry_sel = int(math.floor(math.log2(num))) if num > 0 else 0
        search_range = (1 << entry_sel) * 16
        range_shift = num * 16 - search_range
        # layout
        dir_size = 12 + 16 * num
        offset = dir_size
        records = []
        chunks = []
        for tag in tags:
            blob = bytes(new_tables[tag])
            pad = (4 - (len(blob) % 4)) % 4
            padded = blob + b"\x00" * pad
            chk = 0
            for i in range(0, len(padded), 4):
                chk = (chk + struct.unpack_from(">I", padded, i)[0]) & 0xFFFFFFFF
            records.append((tag, chk, offset, len(blob)))
            chunks.append(padded)
            offset += len(padded)
        out = bytearray()
        out += struct.pack(">IHHHH", 0x00010000, num, search_range, entry_sel, range_shift)
        for tag, chk, off, ln in records:
            out += tag.encode("latin-1") + struct.pack(">III", chk, off, ln)
        for c in chunks:
            out += c
        # whole-file checksum adjustment
        total = 0
        if len(out) % 4:
            out += b"\x00" * (4 - len(out) % 4)
        for i in range(0, len(out), 4):
            total = (total + struct.unpack_from(">I", out, i)[0]) & 0xFFFFFFFF
        adj = (0xB1B0AFBA - total) & 0xFFFFFFFF
        # locate head in output
        head_off = None
        for tag, chk, off, ln in records:
            if tag == "head":
                head_off = off
                break
        if head_off is not None:
            struct.pack_into(">I", out, head_off + 8, adj)
        return bytes(out)


_FONT_CACHE = {}

FONT_CANDIDATES_REGULAR = [
    r"C:\Windows\Fonts\Deng.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_CANDIDATES_BOLD = [
    r"C:\Windows\Fonts\Dengb.ttf",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def find_font_paths(font_dir=None):
    """Return (regular_path, bold_path). font_dir (optional) is searched first."""
    def pick(cands, fallback):
        if font_dir:
            for name in ("regular.ttf", "Regular.ttf", "font.ttf", "font-regular.ttf"):
                p = os.path.join(font_dir, name)
                if os.path.exists(p):
                    return p
            for name in ("bold.ttf", "Bold.ttf", "font-bold.ttf"):
                p = os.path.join(font_dir, name)
                if os.path.exists(p):
                    return p
        for p in cands:
            if os.path.exists(p):
                return p
        return fallback
    reg = pick(FONT_CANDIDATES_REGULAR, None)
    if reg is None:
        # any ttf in C:\Windows\Fonts
        try:
            for fn in os.listdir(r"C:\Windows\Fonts"):
                if fn.lower().endswith(".ttf"):
                    reg = os.path.join(r"C:\Windows\Fonts", fn)
                    break
        except Exception:
            pass
    bold = pick(FONT_CANDIDATES_BOLD, reg)
    return reg, bold


def load_fonts(font_dir=None):
    """Load and cache regular/bold TTFont objects. Raises RuntimeError when no suitable font exists."""
    key = font_dir or ""
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    reg_path, bold_path = find_font_paths(font_dir)
    if not reg_path:
        raise RuntimeError("No usable TrueType font with CJK/Cyrillic coverage was found. "
                           "Place regular.ttf and bold.ttf into assets/fonts/.")
    regular = TTFont(reg_path, display_name="CLPFont")
    bold = None
    if bold_path and bold_path != reg_path:
        try:
            bold = TTFont(bold_path, display_name="CLPFont-Bold")
        except Exception:
            bold = None
    if bold is None:
        bold = TTFont(reg_path, display_name="CLPFont-Bold")
        bold._fake_bold = True
    _FONT_CACHE[key] = (regular, bold)
    return regular, bold
