"""Packing list parsing for XLSX, XLS, CSV, native PDF and scanned PDF (Windows OCR)."""
import csv
import io
import os
import re
import tempfile
import traceback

from .model import DEFAULT_ATTRS, PALETTE, new_id, normalize_rows
from .units import (
    DIM_UNIT_ALIASES, KG_PER, MM_PER, WEIGHT_UNIT_ALIASES,
    detect_unit_in_text, infer_dim_unit, parse_dim_cell, parse_number, parse_weight_cell,
)

# ---------------------------------------------------------------------------
# Header matching
# ---------------------------------------------------------------------------

TOTAL_RE = re.compile(r"\b(grand\s+total|sub\s*-?total|total|sum)\b|合计|总计|小计|总\s*计", re.I)

FH = {
    "net_total": re.compile(r"total\s*(net|n\.?\s*w)|(net|n\.?\s*w\.?)\s*total|总净重|净重合计|合计净重", re.I),
    "net_per": re.compile(r"net\s*[\.]?\s*(wt|weight)|(?<![a-z])net(?![a-z])|n\.?\s*w\.?|neto|нетто|净重|净\s*重", re.I),
    "gross_total": re.compile(r"total\s*(gross|g\.?\s*w)|(gross|g\.?\s*w\.?)\s*total|总毛重|毛重合计|合计毛重|总重量|合计重量|总\s*重", re.I),
    "gross_per": re.compile(r"gross\s*[\.]?\s*(wt|weight)|(?<![a-z])gross(?![a-z])|g\.?\s*w\.?(?![a-z])|peso\s+bruto|вес\s+брутто|毛重|单件毛重|单重|毛\s*重", re.I),
    "generic_weight": re.compile(r"(?<![a-z])(weight|wt\.?)(?![a-z])|重量|peso|(?<![a-zа-яё])вес(?![a-zа-яё])", re.I),
    "cbm": re.compile(r"cbm|volume|(?<![a-z])vol\.?(?![a-z])|measurement|(?<![a-z])meas\.?(?![a-z])|m3|m³|立方|体积|材积|volumen|объ[её]м", re.I),
    "dims": re.compile(r"dimension|dimensions|(?<![a-z])size(?![a-z])|尺寸|长宽高|dimensiones|размер", re.I),
    "length": re.compile(r"length|(?<![a-z])len\.?(?![a-z])|(?<![a-z])l(?![a-z])|长|长度|largo|longitud|длина", re.I),
    "width": re.compile(r"width|(?<![a-z])w(?![a-z])|宽|宽度|ancho|ширина", re.I),
    "height": re.compile(r"height|(?<![a-z])high(?![a-z])|(?<![a-z])h(?![a-z])|高|高度|alto|altura|высота", re.I),
    "pkg_no": re.compile(r"package\s*(no|number|#|id)|pkg\.?\s*(no|#|id)|carton\s*(no|#)|case\s*(no|#)|ctn\s*(no|#)|box\s*(no|#)|^no\.?$|^s/n$|箱号|箱\s*号|包装号|包装编号|件号|唛头|shipping\s*marks?|^marks?$|bulto|paquete|n\.?[º°o]\s*(de\s*)?(bulto|paquete|caja)|№|номер\s*(места|упаковки)|место", re.I),
    "qty": re.compile(r"qty|quantity|q'?ty|packages?|pkgs?|cartons?|ctns?|cases?|(?<![a-z])pcs(?![a-z])|pieces|units?|数量|件数|箱数|包装件数|cantidad|bultos|cajas|количество|мест|шт", re.I),
    "po": re.compile(r"(?<![a-z])p\.?\s*o\.?(?![a-z])|purchase\s*order|order\s*(no|number|#)?|(?<![a-z])group(?![a-z])|batch|订单|组别|批次|合同|orden|pedido|заказ|группа|партия", re.I),
    "description": re.compile(r"descript|item|commodity|product|goods|cargo|(?<![a-z])name(?![a-z])|品名|货物|名称|产品|商品|descripci|наимен|описан|товар|назван", re.I),
    "model": re.compile(r"(?<![a-z])model(?![a-z])|(?<![a-z])modelo(?![a-z])|(?<![a-z])specification(?![a-z])|(?<![a-z])specs?\.?(?![a-z])|型号|规格型号|规格|модель", re.I),
}
FIELD_ORDER = ["net_total", "net_per", "gross_total", "gross_per", "generic_weight", "cbm", "dims",
               "length", "width", "height", "pkg_no", "qty", "po", "description", "model"]


def norm_header(v):
    return re.sub(r"\s+", " ", str(v or "").strip().lower())


def match_field(value, skip=None):
    h = norm_header(value)
    if not h:
        return None
    skip = skip or set()
    for f in FIELD_ORDER:
        if f in skip:
            continue
        if FH[f].search(h):
            if f in ("length",):
                if re.search(r"weight|宽|width|height|qty|数量|thickness", h):
                    continue
            if f == "width":
                if re.search(r"weight|width of|packing", h) and not re.search(r"宽|ancho|ширин", h):
                    continue
            resolved = f
            if f == "generic_weight":
                resolved = "gross_total" if TOTAL_RE.search(h) else "gross_per"
            if resolved in skip:
                continue
            return resolved
    return None


def header_mapping(row):
    mapping = {}
    used = set()
    for j, c in enumerate(row):
        f = match_field(c, used)
        if f and f not in used:
            mapping[j] = f
            used.add(f)
    return mapping


def mapping_score(mapping):
    fields = set(mapping.values())
    score = len(fields)
    if "description" in fields:
        score += 2
    if any(f in fields for f in ("length", "width", "height", "dims")):
        score += 1
    if any(f in fields for f in ("gross_per", "gross_total")):
        score += 1
    return score if len(fields) >= 2 else 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def cell_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        if abs(v - round(v)) < 1e-9:
            return str(int(round(v)))
        return ("%.6f" % v).rstrip("0").rstrip(".")
    return str(v).strip()


def pkg_text(v):
    s = cell_text(v)
    if re.match(r"^\d+\.0+$", s):
        s = s.split(".")[0]
    return re.sub(r"\s+", " ", s).strip()


def is_empty_row(row):
    return all(cell_text(c) == "" for c in row)


def parse_dim_cell_local(v, default_unit=None):
    return parse_dim_cell(v, default_unit)


def parse_weight_cell_local(v, default_unit=None):
    return parse_weight_cell(v, default_unit)


def parse_dims_triple(text):
    if text is None:
        return None, None
    s = str(text)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mm|cm|m|in)?\s*[x×X*]\s*(\d+(?:[.,]\d+)?)\s*(?:mm|cm|m|in)?\s*[x×X*]\s*(\d+(?:[.,]\d+)?)", s)
    if not m:
        return None, None
    unit = detect_unit_in_text(s, DIM_UNIT_ALIASES)
    vals = []
    for g in m.groups():
        vals.append(parse_number(g))
    if any(v is None for v in vals):
        return None, unit
    return vals, unit


def make_note(code, severity="warning", **params):
    return {"code": code, "severity": severity, "params": params}


MODEL_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]*(?:[./-][A-Za-z0-9]+){1,})(?![A-Za-z0-9])")


def _model_like(tok):
    if not tok or not any(ch.isdigit() for ch in tok):
        return False
    seps = tok.count("-") + tok.count("/")
    if seps >= 2:
        return True
    if seps >= 1 and len(tok) >= 7:
        return bool(re.match(r"^[A-Z]{2,}[A-Za-z0-9]*-[A-Za-z0-9]*\d", tok))
    return False


def split_description_model(desc, explicit_model=""):
    """Separate model numbers (e.g. LKGKL-34.5-400A-9.366mH) from the plain description.
    Returns (description, model, reference_code)."""
    s = re.sub(r"\s+", " ", str(desc or "")).strip()
    models = []

    def _repl(m):
        tok = m.group(1)
        if _model_like(tok):
            if tok not in models:
                models.append(tok)
            return " "
        return m.group(0)

    s = MODEL_TOKEN_RE.sub(_repl, s)
    ref_code = ""
    if models:
        codes = re.findall(r"(?<![A-Za-z0-9])(\d{6,})(?![A-Za-z0-9])", s)
        if codes:
            ref_code = codes[0]
            s = re.sub(r"(?<![A-Za-z0-9])" + re.escape(ref_code) + r"(?![A-Za-z0-9])", " ", s, count=1)
    s = re.sub(r"\s+", " ", s).strip(" ,;|-")
    model = re.sub(r"\s+", " ", str(explicit_model or "")).strip()
    extra = [m for m in models if m.lower() != model.lower()]
    if extra:
        model = " ".join([p for p in [model] + extra if p]).strip()
    return s, model, ref_code


# ---------------------------------------------------------------------------
# Table -> lines
# ---------------------------------------------------------------------------

def table_to_lines(table_rows, source_sheet="", opts=None, notes=None, default_attrs=None,
                   color_offset=0, counters=None):
    """Convert one raw table (list of rows) to cargo lines.

    Appends human/AI notes into `notes`; returns (lines, meta).
    """
    opts = opts or {}
    notes = notes if notes is not None else []
    counters = counters if counters is not None else {"lines": 0, "pkg_seq": 0}
    raw_rows = [[cell_text(c) for c in r] for r in table_rows]
    # remove fully empty rows at ends
    while raw_rows and is_empty_row(raw_rows[0]):
        raw_rows.pop(0)
    while raw_rows and is_empty_row(raw_rows[-1]):
        raw_rows.pop()
    meta = {"header_found": False, "header_row": None, "fallback_heuristic": False}
    if not raw_rows:
        return [], meta

    def row_is_data(r):
        vals = [c for c in r if c]
        if any(re.fullmatch(r"\d+\s*/\s*\d+", c) for c in vals):
            return True
        return sum(1 for c in vals if _is_pure_numeric_cell(c)) >= 3

    header_limit = min(len(raw_rows), 45)
    max_cols = max((len(r) for r in raw_rows[:header_limit]), default=0)
    cands = []

    def add_cand(score, top, bottom, m, labels, span):
        if score > 0:
            cands.append((score, span, top, bottom, m, labels))

    for i, r in enumerate(raw_rows[:header_limit]):
        m = header_mapping(r)
        add_cand(mapping_score(m), i, i, m, r, 1)
    # Multi-row / merged header blocks (e.g. Weight(kg) over Gross/Net,
    # Dimensions(mm) over Length/Width/Height, Description over Model columns).
    for i in range(header_limit):
        for span in (2, 3):
            if i + span > header_limit:
                continue
            block = raw_rows[i:i + span]
            if any(row_is_data(r) for r in block):
                continue
            if not any(any(match_field(c) for c in r) for r in block):
                continue
            synth = []
            for j in range(max_cols):
                b = block[-1][j] if j < len(block[-1]) else ""
                txt = b
                if not match_field(b):
                    for rr in reversed(block[:-1]):
                        cj = rr[j] if j < len(rr) else ""
                        if match_field(cj):
                            txt = cj
                            break
                synth.append(txt)
            m = header_mapping(synth)
            add_cand(mapping_score(m), i, i + span - 1, m, synth, span)

    best = None
    for c in cands:
        key = (c[0], c[1], -c[2])
        if best is None or key > best[0]:
            best = (key, c)
    cb = best[1] if best else None
    best_score = cb[0] if cb else 0
    best_mapping = cb[4] if cb else {}
    lines = []
    inv = {}
    header_idx = None
    header_top = None
    mapping = {}
    eff_header = None
    if cb is not None and best_score >= 4:
        header_top, header_idx, mapping, eff_header = cb[2], cb[3], best_mapping, list(cb[5])
        inv = {f: j for j, f in mapping.items()}
        meta["header_found"] = True
        meta["header_row"] = header_idx
    else:
        # Try a weaker header (>=2 fields) only if it includes description or dims
        if cb is not None and best_score >= 2 and (
                "description" in best_mapping.values() or any(f in best_mapping.values() for f in ("dims", "length", "gross_per", "gross_total", "qty"))):
            header_top, header_idx, mapping, eff_header = cb[2], cb[3], best_mapping, list(cb[5])
            inv = {f: j for j, f in mapping.items()}
            meta["header_found"] = True
            meta["header_row"] = header_idx
        else:
            meta["fallback_heuristic"] = True
            return heuristic_table_to_lines(raw_rows, source_sheet, opts, notes, default_attrs, color_offset, counters)

    if header_top is None:
        header_top = header_idx
    header_row = eff_header if eff_header is not None else raw_rows[header_idx]
    header_count = len(header_row)

    # When two adjacent columns sit under one "Description & Specification" header,
    # the second column usually holds the model / specification code.
    if "model" not in inv and "description" in inv:
        desc_j = inv["description"]
        if desc_j + 1 < len(header_row) and (desc_j + 1) not in mapping:
            sample_vals = []
            for ri in range(header_idx + 1, min(len(raw_rows), header_idx + 61)):
                r = raw_rows[ri]
                if desc_j + 1 < len(r):
                    v = r[desc_j + 1].strip()
                    if v and not row_is_data([v]):
                        sample_vals.append(v)
                if len(sample_vals) >= 12:
                    break
            def _modelish(v):
                return bool(_model_like(v) or (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)
                                               and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./_-]{3,}", v)))
            if sample_vals and sum(1 for v in sample_vals if _modelish(v)) >= max(1, int(len(sample_vals) * 0.6)):
                mapping[desc_j + 1] = "model"
                inv["model"] = desc_j + 1
                meta["model_col_inferred"] = True

    # sheet metadata above the header (PO / order number, item description / model)
    meta_po = ""
    meta_model_hint = ""
    for rr in range(0, header_idx):
        txt = " ".join(x for x in raw_rows[rr] if x).strip()
        if not txt:
            continue
        if not meta_po:
            m_po = re.search(r"(?:order\s*no\.?|p\.?\s*o\.?\s*(?:no\.?|#)?|purchase\s*order(?:\s*no\.?)?|订单号?|合同号?)\s*[:：#]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]*)", txt, re.I)
            if m_po:
                meta_po = m_po.group(1).strip(" .:-")
        if not meta_model_hint:
            m_md = re.search(r"(?:item\s*description|description|model|型号)\s*[:：]\s*([A-Za-z0-9][A-Za-z0-9\-/_.]*)", txt, re.I)
            if m_md and _model_like(m_md.group(1)):
                meta_model_hint = m_md.group(1)
    if meta_po:
        meta["po_hint"] = meta_po
    if meta_model_hint:
        meta["model_hint"] = meta_model_hint

    # column headers / units
    def hdr_of(field):
        j = inv.get(field)
        if j is None:
            return ""
        return header_row[j] if j < len(header_row) else ""

    def hdr_ctx(field):
        j = inv.get(field)
        if j is None:
            return ""
        parts = []
        start = max(0, header_top - 2)
        for rr in range(start, header_idx + 1):
            r = raw_rows[rr]
            if rr < header_idx and row_is_data(r):
                continue
            if j < len(r):
                v = r[j].strip()
                if v and v not in parts:
                    parts.append(v)
        v = hdr_of(field).strip()
        if v and v not in parts:
            parts.append(v)
        return " ".join(parts)

    gross_mode = None
    if "gross_per" in inv:
        gross_mode = "per"
    elif "gross_total" in inv:
        gross_mode = "total"
    net_mode = None
    if "net_per" in inv:
        net_mode = "per"
    elif "net_total" in inv:
        net_mode = "total"
    # explicit override "all weights are line totals"
    if opts.get("weight_basis") == "line_total" and gross_mode == "per":
        gross_mode = "total"
        if net_mode == "per":
            net_mode = "total"

    header_dims_unit = {}
    for f in ("length", "width", "height"):
        header_dims_unit[f] = detect_unit_in_text(hdr_ctx(f), DIM_UNIT_ALIASES)
    header_weight_unit = detect_unit_in_text(hdr_ctx("gross_per") or hdr_ctx("gross_total"), WEIGHT_UNIT_ALIASES)
    header_net_unit = detect_unit_in_text(hdr_ctx("net_per") or hdr_ctx("net_total"), WEIGHT_UNIT_ALIASES)
    header_cbm_unit = None
    dims_hdr_unit = detect_unit_in_text(hdr_ctx("dims"), DIM_UNIT_ALIASES)

    opt_dim_unit = opts.get("dim_unit") if opts.get("dim_unit") in ("mm", "cm", "m", "in") else None
    opt_weight_unit = opts.get("weight_unit") if opts.get("weight_unit") in KG_PER else None

    # First pass to collect raw dimension values for unit inference
    data_rows = []
    for ri in range(header_idx + 1, len(raw_rows)):
        r = raw_rows[ri]
        if is_empty_row(r):
            continue
        # repeated header?
        m2 = header_mapping(r)
        if mapping_score(m2) >= max(4, mapping_score(mapping) - 2):
            continue
        data_rows.append((ri, r))

    raw_dim_vals = []
    for ri, r in data_rows:
        for f in ("length", "width", "height"):
            j = inv.get(f)
            if j is not None and j < len(r):
                v, u = parse_dim_cell_local(r[j], None)
                if v is not None and v > 0 and u is None:
                    raw_dim_vals.append(v)
        j = inv.get("dims")
        if j is not None and j < len(r):
            vals, u = parse_dims_triple(r[j])
            if vals and u is None:
                hdr_u = dims_hdr_unit
                if not hdr_u:
                    raw_dim_vals.extend([v for v in vals if v and v > 0])
    fallback_unit = opt_dim_unit
    inferred_unit = None
    if fallback_unit is None:
        if raw_dim_vals:
            fallback_unit, need_note = infer_dim_unit(raw_dim_vals)
            if need_note:
                inferred_unit = fallback_unit
        else:
            fallback_unit = "mm"
    else:
        # explicit override still only applies to columns/cells without unit
        pass

    prev_po = ""
    skipped_totals = []
    auto_cbm_rows = []
    for ri, r in data_rows:
        def get(field):
            j = inv.get(field)
            if j is None or j >= len(r):
                return ""
            return r[j]

        joined = " ".join(x for x in r if x).strip()
        if not joined:
            continue
        # total / subtotal row detection
        non_empty = [x for x in r if x]
        first_text = ""
        for x in non_empty:
            if re.search(r"[A-Za-z\u4e00-\u9fff\u0400-\u04ff]", x):
                first_text = x
                break
        if TOTAL_RE.search(first_text) and len(non_empty) <= max(4, header_count // 2 + 1):
            # if there's a real description column value, only treat as total when desc looks like a total label
            desc_cell = get("description")
            if not desc_cell or TOTAL_RE.search(desc_cell):
                skipped_totals.append(joined[:80])
                continue

        # completely text-only lines (foot notes / headers / disclaimers) carry no numeric data
        if not any(ch.isdigit() for ch in joined):
            continue

        desc = re.sub(r"\s+", " ", get("description")).strip()
        desc, model, ref_code = split_description_model(desc, get("model") or meta_model_hint)
        pkg = pkg_text(get("pkg_no"))
        po = cell_text(get("po")).strip()
        if po:
            prev_po = po
        elif "po" in inv and prev_po:
            po = prev_po
        if not po and meta_po:
            po = meta_po

        qty_raw = parse_number(get("qty"))
        if qty_raw is None:
            qty = 1
        else:
            qty = int(round(qty_raw))
        qty_eff = max(1, qty)

        dims_raw = {}
        dims_unit_used = {}
        for f in ("length", "width", "height"):
            j = inv.get(f)
            v = None
            u = None
            if j is not None and j < len(r):
                v, u = parse_dim_cell_local(r[j], None)
            dims_raw[f] = v if (v is not None and v > 0) else 0.0
            unit_use = u or header_dims_unit.get(f) or fallback_unit
            dims_unit_used[f] = unit_use
        if inv.get("dims") is not None and not any(dims_raw.values()):
            vals, u = parse_dims_triple(get("dims"))
            if vals:
                unit_use = u or dims_hdr_unit or fallback_unit
                dims_raw = {"length": vals[0], "width": vals[1], "height": vals[2]}
                dims_unit_used = {"length": unit_use, "width": unit_use, "height": unit_use}
        L = dims_raw["length"] * MM_PER.get(dims_unit_used["length"], 1.0)
        W = dims_raw["width"] * MM_PER.get(dims_unit_used["width"], 1.0)
        H = dims_raw["height"] * MM_PER.get(dims_unit_used["height"], 1.0)

        # weights
        gross_val = None
        gross_unit = None
        if gross_mode:
            col = "gross_per" if gross_mode == "per" else "gross_total"
            j = inv.get(col)
            if j is not None and j < len(r):
                gross_val, gut = parse_weight_cell_local(r[j], None)
                gross_unit = gut or header_weight_unit or opt_weight_unit or "kg"
        gross_kg = 0.0
        weight_basis = "per_package"
        if gross_val is not None:
            gross_kg = gross_val * KG_PER.get(gross_unit, 1.0)
            if gross_mode == "total":
                gross_kg = gross_kg / qty_eff
                weight_basis = "line_total"
        net_val = None
        net_unit = None
        if net_mode:
            col = "net_per" if net_mode == "per" else "net_total"
            j = inv.get(col)
            if j is not None and j < len(r):
                net_val, nut = parse_weight_cell_local(r[j], None)
                net_unit = nut or header_net_unit or header_weight_unit or opt_weight_unit or "kg"
        net_kg = 0.0
        if net_val is not None:
            net_kg = net_val * KG_PER.get(net_unit, 1.0)
            if net_mode == "total":
                net_kg = net_kg / qty_eff

        # cbm
        cbm_val = None
        jc = inv.get("cbm")
        if jc is not None and jc < len(r):
            cbm_val = parse_number(r[jc])
        calc_per = (L * W * H) / 1e9 if L > 0 and W > 0 and H > 0 else 0.0
        cbm_original = None
        cbm_auto = False
        if cbm_val is not None and cbm_val > 0:
            cbm_original = cbm_val
            calc_total = calc_per * qty_eff
            hdr_cbm = norm_header(hdr_of("cbm"))
            if qty > 1 and calc_per > 0 and not TOTAL_RE.search(hdr_cbm) and not re.search(r"total|total\s*cbm|合计|总", hdr_cbm):
                # value likely per package when it matches single-package volume but not line total
                if abs(cbm_val - calc_total) > 0.15 * calc_total and abs(cbm_val - calc_per) <= 0.2 * max(calc_per, 1e-9):
                    cbm_original = cbm_val * qty_eff
                    cbm_val = cbm_original
        elif calc_per > 0 and qty_eff > 0:
            # No CBM column/value in the packing list: compute volume from L×W×H (m³, line total)
            cbm_original = round(calc_per * qty_eff, 5)
            cbm_auto = True

        # total / subtotal rows that were not mapped to the numeric columns (e.g. free-form PDF totals)
        if (L <= 0 and W <= 0 and H <= 0 and gross_val is None and cbm_val is None
                and (TOTAL_RE.search(first_text or "") or TOTAL_RE.search(desc or "") or TOTAL_RE.search(pkg or "")
                     or any(TOTAL_RE.search(str(x)) for x in non_empty[:2]))):
            skipped_totals.append(joined[:80])
            continue

        # filter meaningless rows (sub-header / note lines)
        if not desc and not pkg and L <= 0 and W <= 0 and H <= 0 and gross_kg <= 0:
            continue
        if not desc and L <= 0 and W <= 0 and H <= 0 and gross_kg <= 0 and pkg and not po:
            # maybe a sub-header line like "PO#" / "Page" – skip if no numbers at all
            continue

        counters["lines"] += 1
        row_no = counters["lines"]
        generated_pkg = False
        if not pkg:
            counters["pkg_seq"] += 1
            pkg = f"PKG-{counters['pkg_seq']:03d}"
            generated_pkg = True
            notes.append(make_note("pkg_no_generated", "warning", line=row_no, pkg=pkg))
        if weight_basis == "line_total" and gross_val is not None:
            notes.append(make_note("weight_basis_note", "info", line=row_no))

        if cbm_auto:
            auto_cbm_rows.append(row_no)
        note_text = f"Ref: {ref_code}" if ref_code else ""
        line = {
            "id": new_id("line"),
            "pkg_no": pkg,
            "po": po[:120],
            "description": desc[:300],
            "model": model[:120],
            "qty": qty,
            "length": round(L, 2),
            "width": round(W, 2),
            "height": round(H, 2),
            "gross_per": round(gross_kg, 3),
            "net_per": round(net_kg, 3),
            "cbm_original": round(cbm_original, 5) if cbm_original is not None else None,
            "color": PALETTE[(color_offset + len(lines)) % len(PALETTE)],
            "attrs": dict(default_attrs or DEFAULT_ATTRS),
            "source_sheet": source_sheet,
            "source_row": ri + 1,
            "generated_pkg_no": generated_pkg,
            "weight_basis": weight_basis,
            "note": note_text,
        }
        lines.append(line)

    if skipped_totals:
        uniq = []
        for s in skipped_totals:
            if s not in uniq:
                uniq.append(s)
        for s in uniq[:5]:
            notes.append(make_note("total_row_skipped", "info", text=s))
    if inferred_unit and lines:
        col_names = []
        if "length" in inv or "width" in inv or "height" in inv or "dims" in inv:
            col_names = ["L/W/H"]
        notes.append(make_note("unit_inferred", "warning", line=f"1-{len(lines)}", unit=inferred_unit.upper()))
    if auto_cbm_rows:
        notes.append(make_note("cbm_auto_calculated", "info", n=len(auto_cbm_rows)))
    meta["data_rows"] = len(lines)
    return lines, meta


# ---------------------------------------------------------------------------
# Heuristic fallback (no header / plain text / OCR)
# ---------------------------------------------------------------------------

def heuristic_line_values(line_text):
    """Best-effort extraction from a single un-tabulated text line.
    Returns dict or None."""
    s = re.sub(r"\s+", " ", str(line_text or "")).strip()
    if not s or len(s) < 5:
        return None
    if TOTAL_RE.search(s) and len(re.findall(r"\d", s)) < 3:
        return None
    num_re = re.compile(r"(?<![\w.])[-+]?\d[\d.,]*(?:\s*(?:mm|cm|m|in|kg|kgs|lb|g|ton|m3|m³|cbm))?", re.I)
    matches = list(num_re.finditer(s))
    if len(matches) < 4:
        return None
    vals = []
    for m in matches:
        txt = m.group(0)
        if re.fullmatch(r"po\s*\d+", txt, re.I):
            continue
        num = parse_number(txt)
        if num is None:
            continue
        unit = detect_unit_in_text(txt, {**DIM_UNIT_ALIASES, **WEIGHT_UNIT_ALIASES})
        vals.append((num, unit, m.start(), m.end()))
    if len(vals) < 4:
        return None
    # description = text before the first numeric token (letters only for the first chunk)
    first_pos = vals[0][2]
    desc = s[:first_pos].strip(" -|:;,.")
    # if description is empty, use alphabetic words from the line
    if not re.search(r"[A-Za-z\u4e00-\u9fff\u0400-\u04ff]", desc):
        words = [w for w in re.findall(r"[A-Za-z\u4e00-\u9fff\u0400-\u04ff][A-Za-z\u4e00-\u9fff\u0400-\u04ff0-9\-_/]*", s)
                 if not re.search(r"\d", w)]
        desc = " ".join(words[:4])
    if not desc:
        desc = s[:60]
    # decide qty & dims
    qty = 1
    start = 0
    v0 = vals[0][0]
    if float(v0).is_integer() and 0 < v0 <= 50000 and len(vals) >= 5:
        # a leading integer that is not obviously a dimension
        if not (v0 > 20000):
            qty = int(v0)
            start = 1
    dims_units = []
    dims = []
    for k in range(start, min(start + 3, len(vals))):
        dims.append(vals[k][0])
        dims_units.append(vals[k][1])
    if len(dims) < 3:
        return None
    return {
        "desc": desc[:200], "qty": qty, "dims": dims, "dim_units": dims_units,
        "rest": [v[0] for v in vals[start + 3:]],
        "rest_units": [v[1] for v in vals[start + 3:]],
    }


def heuristic_rows_from_lines(text_lines):
    """Return a synthetic table [header, ...rows] from free text lines."""
    data = []
    for ln in text_lines:
        v = heuristic_line_values(ln)
        if v:
            dim_vals = []
            # per-value units, else infer common
            units = [u if u in ("mm", "cm", "m", "in") else None for u in v["dim_units"]]
            if all(u is None for u in units):
                inferred, _ = infer_dim_unit(v["dims"])
                units = [inferred] * 3
            else:
                # mixed: fill missing with inferred from others
                known = [u for u in units if u]
                fallback = known[0] if known else "mm"
                units = [u or fallback for u in units]
            dim_vals = [v["dims"][i] * MM_PER.get(units[i], 1.0) for i in range(3)]
            width_val = None
            if v["rest"]:
                wv = v["rest"][0]
                wu = v["rest_units"][0] if v["rest_units"][0] in KG_PER else None
                if wu is None:
                    # guess unit from magnitude/suffix
                    wu = "kg"
                width_val = wv * KG_PER.get(wu, 1.0)
            cbm = v["rest"][1] if len(v["rest"]) > 1 else None
            data.append([v["desc"], str(v["qty"]), dim_vals[0], dim_vals[1], dim_vals[2],
                         width_val if width_val is not None else "", cbm if cbm is not None else ""])
    if not data:
        return []
    header = ["Description", "Qty", "Length (mm)", "Width (mm)", "Height (mm)", "Gross Weight (kg)", "CBM"]
    return [header] + data


def heuristic_table_to_lines(raw_rows, source_sheet, opts, notes, default_attrs, color_offset, counters):
    lines = []
    text_lines = []
    for r in raw_rows:
        joined = " ".join(x for x in r if x).strip()
        if joined:
            text_lines.append(joined)
    synth = heuristic_rows_from_lines(text_lines)
    if not synth:
        return [], {"header_found": False, "fallback_heuristic": True, "data_rows": 0}
    notes.append(make_note("header_not_found", "warning"))
    # Build fake header mapping by direct column order
    header, data = synth[0], synth[1:]
    parsed, meta = table_to_lines([header] + data, source_sheet, opts, notes, default_attrs, color_offset, counters)
    meta["fallback_heuristic"] = True
    return parsed, meta


# ---------------------------------------------------------------------------
# Readers: xlsx / xls / csv
# ---------------------------------------------------------------------------

def read_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    tables = []
    for ws in wb.worksheets:
        # Hidden / very-hidden sheets are usually per-package detail templates or old copies;
        # importing them would duplicate and pollute the visible summary packing list.
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue
        max_r = min(ws.max_row or 0, 5000)
        max_c = min(ws.max_column or 0, 80)
        if max_r <= 0 or max_c <= 0:
            continue
        grid = [[None] * max_c for _ in range(max_r)]
        for row in ws.iter_rows(min_row=1, max_row=max_r, min_col=1, max_col=max_c, values_only=False):
            for cell in row:
                grid[cell.row - 1][cell.column - 1] = cell.value
        # fill merged ranges
        for mr in list(ws.merged_cells.ranges):
            try:
                r0, c0 = mr.min_row - 1, mr.min_col - 1
                val = grid[r0][c0]
                for rr in range(mr.min_row - 1, min(mr.max_row, max_r)):
                    for cc in range(mr.min_col - 1, min(mr.max_col, max_c)):
                        if grid[rr][cc] is None:
                            grid[rr][cc] = val
            except Exception:
                continue
        tables.append({"sheet": ws.title, "rows": grid})
    wb.close()
    return tables


def read_xls(path):
    import xlrd
    wb = xlrd.open_workbook(path)
    tables = []
    for sh in wb.sheets():
        if getattr(sh, "visibility", 0) != 0:
            continue
        nr, nc = sh.nrows, min(sh.ncols, 80)
        if nr <= 0 or nc <= 0:
            continue
        grid = [[sh.cell_value(r, c) for c in range(nc)] for r in range(nr)]
        try:
            for (rlo, rhi, clo, chi) in sh.merged_cells:
                val = grid[rlo][clo]
                for rr in range(rlo, min(rhi, nr)):
                    for cc in range(clo, min(chi, nc)):
                        if grid[rr][cc] in ("", None):
                            grid[rr][cc] = val
        except Exception:
            pass
        tables.append({"sheet": sh.name, "rows": grid})
    return tables


def read_csv(path):
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc not in ("utf-8-sig", "utf-8") and "\ufffd" in text:
                continue
            break
        except Exception:
            continue
    if text is None:
        text = raw.decode("latin-1", errors="replace")
    sample = text[:5000]
    delim = ","
    counts = {d: sample.count(d) for d in [",", ";", "\t", "|"]}
    delim = max(counts, key=counts.get) if max(counts.values()) > 0 else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    grid = [row for row in reader]
    return [{"sheet": "CSV", "rows": grid}]


# ---------------------------------------------------------------------------
# PDF text parsing
# ---------------------------------------------------------------------------

def split_layout_cells(line):
    """Split a layout-preserved text line into (text, start, end) cells using runs of 2+ spaces."""
    s = line.rstrip()
    cells = []
    for m in re.finditer(r"\S+(?: \S+)*?(?=\s{2,}|$)", s):
        txt = m.group(0).strip()
        if txt:
            cells.append((txt, m.start(), m.end()))
    return cells


NUMERIC_FIELDS = {"qty", "gross_per", "gross_total", "net_per", "net_total", "cbm", "length", "width", "height"}
PAGE_FOOTER_RE = re.compile(r"^\s*(page\s+\d+|第\s*\d+\s*页|generated|printed|prepared)\b", re.I)


def _is_pure_numeric_cell(txt):
    s = str(txt).strip()
    if not s:
        return False
    return bool(re.fullmatch(r"[-+]?\d[\d.,]*(?:\s*(?:kg|kgs|g|ton|lb|mm|cm|m|in))?", s, re.I))


def _looks_like_data_cells(cells):
    if not cells:
        return False
    texts = [c[0] for c in cells]
    if any(re.fullmatch(r"\d+\s*/\s*\d+", t) for t in texts):
        return True
    return sum(1 for t in texts if _is_pure_numeric_cell(t)) >= 4


def _unit_suffix(text):
    m = re.search(r"[\(\[（]\s*([A-Za-zА-Яа-яёЁ³0-9]+)\s*[\)\]）]", str(text or ""))
    return f"({m.group(1)})" if m else ""


def _combine_header_block(block):
    """Combine a multi-line table header (e.g. Weight(kg) over Gross Net, Dimensions(mm)
    over Length Width Height, Package over No.:) into a single list of positioned columns."""
    base = []
    for txt, x0, x1 in block[-1]:
        base.append({"text": txt, "x0": float(x0), "x1": float(x1), "stack": [], "groups": []})
    extras = []
    group_word_re = re.compile(r"weight|wt|重量|peso|вес|dimension|dimensions|size|尺寸|размер", re.I)
    for line in block[:-1]:
        for txt, x0, x1 in line:
            x0 = float(x0)
            x1 = float(x1)
            related = []
            for bc in base:
                ov = min(x1, bc["x1"]) - max(x0, bc["x0"])
                bc_center = (bc["x0"] + bc["x1"]) / 2.0
                if ov > 0 or (x0 - 6 <= bc_center <= x1 + 6):
                    related.append(bc)
            if not related:
                extras.append({"text": txt, "x0": x0, "x1": x1, "field": match_field(txt)})
                continue
            is_group = len(related) >= 2
            if not is_group and group_word_re.search(txt):
                bf = match_field(related[0]["text"])
                if bf in ("gross_per", "net_per", "length", "width", "height", "gross_total", "net_total"):
                    is_group = True
            if is_group:
                for bc in related:
                    bc["groups"].append(txt)
            else:
                related[0]["stack"].append(txt)
    cols = []
    for bc in base:
        label = " ".join(bc["stack"] + [bc["text"]]) if bc["stack"] else bc["text"]
        f = match_field(label)
        if bc["groups"]:
            gtxt = " ".join(bc["groups"])
            unit = _unit_suffix(gtxt)
            if f in ("gross_per", "gross_total", "net_per", "net_total"):
                label = bc["text"] + ("" if "weight" in bc["text"].lower() else " Weight") + unit
            elif f in ("length", "width", "height"):
                label = bc["text"] + unit
            elif f is None:
                label = label + unit
            f = match_field(label) or f
        cols.append({"text": label, "x0": bc["x0"], "x1": bc["x1"], "field": f})
    cols.extend(extras)
    cols.sort(key=lambda c: c["x0"])
    return cols


def _detect_multiline_header(line_cells):
    best = None
    n = len(line_cells)
    for i in range(min(n, 45)):
        for span in (2, 3):
            if i + span > n:
                continue
            block = line_cells[i:i + span]
            if any(_looks_like_data_cells(b) for b in block):
                continue
            # every line of a header block must contain at least one recognisable column label
            # (rejects title/manufacturer/metadata lines above the table)
            if any(not any(match_field(c[0]) for c in b) for b in block):
                continue
            cols = _combine_header_block(block)
            fields = set(c["field"] for c in cols if c.get("field"))
            core = fields & {"gross_per", "net_per", "length", "width", "height"}
            if len(core) < 3:
                continue
            score = (len(fields) * 2 + len(core) + (2 if "description" in fields else 0)
                     + (1 if "pkg_no" in fields else 0))
            if best is None or score > best[0] or (score == best[0] and span < best[2]):
                best = (score, i, span, cols)
    return best


def _canonical_col_header(col):
    f = col.get("field")
    raw = col.get("text", "")
    if f == "pkg_no":
        return "Package No."
    if f == "description":
        return "Description"
    if f == "model":
        return "Model"
    if f == "po":
        return "PO"
    if f == "qty":
        return "Qty"
    if f == "cbm":
        return "CBM"
    if f in ("gross_per", "gross_total", "net_per", "net_total"):
        u = detect_unit_in_text(raw, WEIGHT_UNIT_ALIASES)
        base = {"gross_per": "Gross Weight", "gross_total": "Gross Weight Total",
                "net_per": "Net Weight", "net_total": "Net Total"}[f]
        return base + (f" ({u})" if u else "")
    if f in ("length", "width", "height"):
        u = detect_unit_in_text(raw, DIM_UNIT_ALIASES)
        base = {"length": "Length", "width": "Width", "height": "Height"}[f]
        return base + (f" ({u})" if u else "")
    if f == "dims":
        u = detect_unit_in_text(raw, DIM_UNIT_ALIASES)
        return "Dimensions" + (f" ({u})" if u else "")
    return raw


def _multiline_page_to_table(lines, line_cells, best):
    _, hi, span, cols = best
    seen = set()
    mcols = []
    for c in sorted([c for c in cols if c.get("field")], key=lambda c: c["x0"]):
        if c["field"] not in seen:
            seen.add(c["field"])
            mcols.append(c)
    headers = [_canonical_col_header(c) for c in mcols]
    numeric_cols = [c for c in mcols if c["field"] in NUMERIC_FIELDS]
    pkg_col = next((c for c in mcols if c["field"] == "pkg_no"), None)
    desc_hdr_idx = headers.index("Description") if "Description" in headers else None
    num_left = (min(c["x0"] for c in numeric_cols) - 10.0) if numeric_cols else 1e9
    unmapped = [c for c in cols if not c.get("field") and c.get("text")]
    table = [headers]
    for li in range(hi + span, len(lines)):
        cells = line_cells[li]
        if not cells:
            continue
        rawline = lines[li].rstrip()
        if len(rawline) < 60 and PAGE_FOOTER_RE.match(rawline.strip()):
            continue
        rowvals = {}
        used = set()
        # trailing numeric columns (Gross/Net/Length/Width/Height/…): align from the right
        if numeric_cols:
            nidx = []
            for i, c in enumerate(cells):
                cc = (c[1] + c[2]) / 2.0
                if _is_pure_numeric_cell(c[0]) and cc >= num_left:
                    nidx.append(i)
            if len(nidx) > len(numeric_cols):
                nidx = nidx[-len(numeric_cols):]
            for col, idx in zip(reversed(numeric_cols), reversed(nidx)):
                rowvals[col["field"]] = cells[idx][0]
                used.add(idx)
        # package number
        if pkg_col:
            pc = (pkg_col["x0"] + pkg_col["x1"]) / 2.0
            tol = max(8.0, (pkg_col["x1"] - pkg_col["x0"]) / 2.0 + 6.0)
            best_pkg = None
            for i, c in enumerate(cells):
                if i in used:
                    continue
                cc = (c[1] + c[2]) / 2.0
                d = abs(cc - pc)
                if d <= tol and not re.search(r"\s", c[0]):
                    if best_pkg is None or d < best_pkg[0]:
                        best_pkg = (d, i)
            if best_pkg:
                rowvals["pkg_no"] = cells[best_pkg[1]][0]
                used.add(best_pkg[1])
        # explicit mapped text columns (PO / Model) if present
        for col in [c for c in mcols if c["field"] in ("po", "model")]:
            c0 = (col["x0"] + col["x1"]) / 2.0
            for i, c in enumerate(cells):
                if i in used:
                    continue
                cc = (c[1] + c[2]) / 2.0
                if abs(cc - c0) <= max(10.0, (col["x1"] - col["x0"]) / 2.0 + 8.0):
                    rowvals[col["field"]] = c[0]
                    used.add(i)
                    break
        # remaining cells to the left of numeric region form the merged description cell;
        # ignore cells that belong to unmapped columns such as "Packing Type"
        desc_parts = []
        for i, c in enumerate(cells):
            if i in used:
                continue
            txt, x0, x1 = c
            in_unmapped = False
            for u in unmapped:
                if not (x1 < u["x0"] - 1 or x0 > u["x1"] + 1):
                    in_unmapped = True
                    break
            if not in_unmapped:
                desc_parts.append((x0, txt))
        desc_text = " ".join(t for _, t in sorted(desc_parts)).strip()
        if not rowvals and not desc_text:
            continue
        if not rowvals and TOTAL_RE.search(desc_text):
            continue
        has_key = ("pkg_no" in rowvals) or any(c["field"] in rowvals for c in numeric_cols)
        if not has_key:
            if desc_text and len(table) > 1 and desc_hdr_idx is not None and not TOTAL_RE.search(desc_text):
                prev = table[-1]
                prev[desc_hdr_idx] = (prev[desc_hdr_idx] + " " + desc_text).strip()
            continue
        row = [rowvals.get(c["field"], "") for c in mcols]
        if desc_hdr_idx is not None:
            row[desc_hdr_idx] = desc_text
        table.append(row)
    return table if len(table) > 1 else []


def text_page_to_table(text):
    """Parse one page of layout-preserved PDF text into a table (list of rows) if a header exists."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    line_cells = [split_layout_cells(ln) for ln in lines]
    # Multi-row / grouped PDF headers (Weight(kg): Gross Net; Dimensions(mm): Length Width Height)
    ml = _detect_multiline_header(line_cells)
    if ml is not None:
        tbl = _multiline_page_to_table(lines, line_cells, ml)
        if tbl:
            return tbl
    header_idx = None
    header_cells = None
    header_map = None
    for i, ln in enumerate(lines):
        cells = line_cells[i]
        row = [c[0] for c in cells]
        if len(row) < 3:
            continue
        m = header_mapping(row)
        sc = mapping_score(m)
        if sc >= 5:
            header_idx = i
            header_cells = cells
            header_map = m
            break
    if header_idx is None:
        return []
    ncol = len(header_cells)
    starts = [c[1] for c in header_cells]
    ends = [c[2] for c in header_cells]
    # boundaries: midpoints between end of previous and start of next
    bounds = []
    for k in range(ncol - 1):
        bounds.append((ends[k] + starts[k + 1]) / 2.0)
    table = [[c[0] for c in header_cells]]
    for li in range(header_idx + 1, len(lines)):
        ln = lines[li]
        if not ln.strip():
            continue
        s = ln.rstrip()
        # stop at footers / page numbers
        if PAGE_FOOTER_RE.match(s.strip()) and len(s) < 60:
            continue
        cells = line_cells[li]
        # map each cell midpoint to nearest column by position
        row = [""] * ncol
        for txt, st, en in cells:
            mid = (st + en) / 2.0
            col = 0
            while col < ncol - 1 and mid > bounds[col]:
                col += 1
            # if cell overlaps a wide numeric region, keep in col
            if row[col]:
                row[col] += " " + txt
            else:
                row[col] = txt
        if any(x.strip() for x in row):
            table.append(row)
    return table


def parse_pdf_text(path):
    from pypdf import PdfReader
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        t = ""
        try:
            t = page.extract_text(extraction_mode="layout") or ""
        except TypeError:
            try:
                t = page.extract_text() or ""
            except Exception:
                t = ""
        except Exception:
            try:
                t = page.extract_text() or ""
            except Exception:
                t = ""
        pages.append(t)
    return pages


# ---------------------------------------------------------------------------
# Scanned PDF: extract embedded images and OCR
# ---------------------------------------------------------------------------

def _write_bmp(raw, w, h, channels, path):
    if w <= 0 or h <= 0 or len(raw) < w * h * channels:
        return False
    row_size = (w * 3 + 3) // 4 * 4
    data_size = row_size * h
    file_size = 54 + data_size
    hdr = bytearray()
    hdr += b"BM" + int(file_size).to_bytes(4, "little") + (0).to_bytes(4, "little") + (54).to_bytes(4, "little")
    hdr += (40).to_bytes(4, "little") + int(w).to_bytes(4, "little", signed=True) + int(h).to_bytes(4, "little", signed=True)
    hdr += (1).to_bytes(2, "little") + (24).to_bytes(2, "little") + (0).to_bytes(4, "little") + int(data_size).to_bytes(4, "little")
    hdr += (2835).to_bytes(4, "little") + (2835).to_bytes(4, "little") + (0).to_bytes(4, "little") + (0).to_bytes(4, "little")
    body = bytearray()
    pad = b"\x00" * (row_size - w * 3)
    for y in range(h - 1, -1, -1):
        base = y * w * channels
        if channels == 3:
            for x in range(w):
                p = base + x * 3
                body.append(raw[p + 2])
                body.append(raw[p + 1])
                body.append(raw[p])
        else:
            for x in range(w):
                v = raw[base + x]
                body.append(v)
                body.append(v)
                body.append(v)
        body += pad
    with open(path, "wb") as f:
        f.write(hdr)
        f.write(body)
    return True


def extract_page_images(page, outdir, page_no):
    """Extract candidate raster images from a PDF page. Returns list of (area, filepath, w, h)."""
    results = []
    try:
        resources = page.get("/Resources")
        if resources is None:
            return results
        xobj = resources.get("/XObject")
        if xobj is None:
            return results
        xobj = xobj.get_object() if hasattr(xobj, "get_object") else xobj
        for name, ref in xobj.items():
            try:
                obj = ref.get_object()
            except Exception:
                continue
            if str(obj.get("/Subtype")) != "/Image":
                continue
            w = int(obj.get("/Width") or 0)
            h = int(obj.get("/Height") or 0)
            if w < 60 or h < 60:
                continue
            flt = obj.get("/Filter")
            filters = []
            if flt is not None:
                try:
                    flt = flt.get_object()
                except Exception:
                    pass
                if isinstance(flt, list):
                    filters = [str(x) for x in flt]
                else:
                    filters = [str(flt)]
            cs = obj.get("/ColorSpace")
            try:
                cs = cs.get_object()
            except Exception:
                pass
            path = None
            try:
                if "/DCTDecode" in filters:
                    data = obj._data
                    path = os.path.join(outdir, f"p{page_no}_{name[1:] if str(name).startswith('/') else name}.jpg")
                    with open(path, "wb") as f:
                        f.write(data)
                elif "/JPXDecode" in filters:
                    data = obj._data
                    path = os.path.join(outdir, f"p{page_no}_{str(name).strip('/')}.jp2")
                    with open(path, "wb") as f:
                        f.write(data)
                elif "/FlateDecode" in filters and not any(x in filters for x in ("/CCITTFaxDecode", "/JBIG2Decode")):
                    bits = int(obj.get("/BitsPerComponent") or 8)
                    csname = str(cs)
                    if bits == 8 and csname in ("/DeviceRGB", "/DeviceGray", "/CalRGB", "/CalGray"):
                        raw = obj.get_data()
                        channels = 1 if "Gray" in csname else 3
                        path = os.path.join(outdir, f"p{page_no}_{str(name).strip('/')}.bmp")
                        if not _write_bmp(raw, w, h, channels, path):
                            path = None
            except Exception:
                path = None
            if path and os.path.exists(path) and os.path.getsize(path) > 200:
                results.append((w * h, path, w, h))
    except Exception:
        pass
    results.sort(key=lambda x: -x[0])
    return results


def ocr_words_to_table(res):
    """Reconstruct a table from OCR words with bounding boxes."""
    lines = res.get("lines") or []
    words = []
    for ln in lines:
        if isinstance(ln, dict) and ln.get("words"):
            for w in ln["words"]:
                t = str(w.get("text") or "").strip()
                if t:
                    words.append({"text": t, "x": float(w.get("x") or 0), "y": float(w.get("y") or 0),
                                  "w": float(w.get("w") or 0), "h": float(w.get("h") or 0)})
    if not words:
        # fallback to line texts
        text = "\n".join(str(ln.get("text") if isinstance(ln, dict) else ln) for ln in lines)
        synth = heuristic_rows_from_lines(text.splitlines())
        return synth
    heights = sorted(w["h"] for w in words if w["h"] > 0) or [20.0]
    med_h = heights[len(heights) // 2] or 20.0
    # group into rows
    words.sort(key=lambda w: (w["y"] + w["h"] / 2.0, w["x"]))
    rows = []
    for w in words:
        yc = w["y"] + w["h"] / 2.0
        placed = False
        if rows:
            last = rows[-1]
            if abs(yc - last["yc"]) <= med_h * 0.65:
                last["words"].append(w)
                last["yc"] = sum(x["y"] + x["h"] / 2.0 for x in last["words"]) / len(last["words"])
                placed = True
        if not placed:
            rows.append({"yc": yc, "words": [w]})
    for r in rows:
        r["words"].sort(key=lambda w: w["x"])
    # merge words into header cells (tight intra-word gaps joined without spaces)
    def merge_row(row_words, gap_factor=1.15):
        cells = []
        for w in row_words:
            if cells and (w["x"] - (cells[-1]["x1"])) < med_h * gap_factor:
                gap = w["x"] - cells[-1]["x1"]
                if gap < med_h * 0.3:
                    cells[-1]["text"] += w["text"]
                else:
                    cells[-1]["text"] += " " + w["text"]
                cells[-1]["x1"] = max(cells[-1]["x1"], w["x"] + w["w"])
            else:
                cells.append({"text": w["text"], "x0": w["x"], "x1": w["x"] + w["w"]})
        return cells
    best = None
    for ri, r in enumerate(rows):
        cells = merge_row(r["words"])
        mapping = {}
        used = set()
        for ci, c in enumerate(cells):
            f = match_field(c["text"])
            if f and f not in used:
                mapping[ci] = f
                used.add(f)
        sc = mapping_score(mapping)
        if sc >= 4 and (best is None or sc > best[0]):
            best = (sc, ri, cells, mapping)
    if best is None:
        # fallback to per-row heuristic
        texts = []
        for r in rows:
            texts.append(" ".join(w["text"] for w in r["words"]))
        return heuristic_rows_from_lines(texts)
    _, hri, hcells, hmapping = best
    ncol = len(hcells)
    col_ranges = [(c["x0"] - med_h * 0.4, c["x1"] + med_h * 0.4) for c in hcells]
    header = [c["text"] for c in hcells]
    table = [header]

    def norm_ocr_token(t):
        t = str(t).strip()
        trans = str.maketrans("０１２３４５６７８９．。Ｏｏ", "0123456789..Oo")
        return t.translate(trans)

    def join_cell_words(words):
        """Join OCR words inside one table cell, repairing lost decimal points / letter splits."""
        words = sorted(words, key=lambda w: w["x"])
        out = ""
        prev_x1 = None
        prev_tok = ""
        for w in words:
            tok = norm_ocr_token(w["text"])
            if not tok:
                continue
            gap = (w["x"] - prev_x1) if prev_x1 is not None else 999.0
            if not out:
                out = tok
            elif tok in (".", ",", ";", ":", "-"):
                out += tok
            elif tok in ("℃", "°C", "oC") and re.search(r"\d$", out):
                out += ".0"
                tok = ".0"
            elif re.fullmatch(r"\d{1,4}", prev_tok or "") and re.fullmatch(r"\d+", tok) and gap < med_h * 0.75:
                if len(tok) == 1 and tok == "0" and out[-1].isdigit() and gap > 0.5:
                    out += "." + tok
                elif prev_tok == "0" and len(tok) == 3 and out.endswith("0"):
                    out += "." + tok
                elif gap < med_h * 0.25:
                    out += tok
                else:
                    out += " " + tok
            elif gap < med_h * 0.42:
                out += tok
            else:
                out += " " + tok
            prev_x1 = w["x"] + w["w"]
            if tok not in (".", ","):
                prev_tok = tok
        return out.strip()

    for r in rows[hri + 1:]:
        col_words = [[] for _ in range(ncol)]
        for w in r["words"]:
            xc = w["x"] + w["w"] / 2.0
            bestc = 0
            bestscore = -1e18
            for ci, (a, b) in enumerate(col_ranges):
                overlap = min(b, w["x"] + w["w"]) - max(a, w["x"])
                cen = (a + b) / 2.0
                score = overlap if overlap > 0 else -abs(xc - cen)
                if score > bestscore:
                    bestscore = score
                    bestc = ci
            col_words[bestc].append(w)
        row = [join_cell_words(cw) for cw in col_words]
        if any(x.strip() for x in row):
            table.append(row)
    return table


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_file(path, filename="", opts=None, default_attrs=None):
    """Parse a packing list file.

    Returns dict:
      rows: normalised cargo lines
      notes: list of {code, severity, params}
      meta: {source_type, sheets, ocr_used, pages, ...}
      po_hint, name_hint
    """
    opts = opts or {}
    notes = []
    meta = {"source_type": "unknown", "sheets": [], "ocr_used": False, "pages": 0,
            "tables": 0, "fallback_heuristic": False, "ocr_error": None,
            "raw_text_preview": ""}
    ext = os.path.splitext(filename or path)[1].lower()
    tables = []
    try:
        if ext in (".xlsx", ".xlsm"):
            tables = read_xlsx(path)
            meta["source_type"] = "xlsx"
        elif ext == ".xls":
            tables = read_xls(path)
            meta["source_type"] = "xls"
        elif ext in (".csv", ".txt", ".tsv"):
            tables = read_csv(path)
            meta["source_type"] = "csv"
        elif ext == ".pdf":
            pages = []
            try:
                pages = parse_pdf_text(path)
            except Exception as e:
                meta["pdf_error"] = str(e)[:200]
            meta["pages"] = len(pages)
            total_chars = sum(len(re.sub(r"\s", "", t)) for t in pages)
            meta["raw_text_preview"] = "\n".join(pages)[:600]
            if total_chars >= 30:
                for pi, txt in enumerate(pages):
                    tbl = text_page_to_table(txt)
                    if tbl and len(tbl) > 1:
                        tables.append({"sheet": f"PDF p{pi + 1}", "rows": tbl})
                if tables:
                    meta["source_type"] = "pdf_text"
                else:
                    # free-text heuristic on all pages
                    synth = heuristic_rows_from_lines("\n".join(pages).splitlines())
                    if synth:
                        tables.append({"sheet": "PDF", "rows": synth})
                        meta["source_type"] = "pdf_text"
                        meta["fallback_heuristic"] = True
                        notes.append(make_note("pdf_heuristic", "warning"))
            if not tables:
                # OCR path for scanned PDFs
                meta["ocr_used"] = True
                from .ocr import ocr_image
                tmpdir = tempfile.mkdtemp(prefix="clp_ocr_")
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(path)
                    ocr_pages = 0
                    for pi, page in enumerate(reader.pages[:20]):
                        imgs = extract_page_images(page, tmpdir, pi + 1)
                        if not imgs:
                            continue
                        area, img_path, w, h = imgs[0]
                        res = ocr_image(img_path, "zh-Hans-CN")
                        if not res.get("ok"):
                            # retry English engine
                            res = ocr_image(img_path, "en-US")
                        if not res.get("ok"):
                            meta["ocr_error"] = str(res.get("error") or "OCR failed")[:200]
                            continue
                        ocr_pages += 1
                        tbl = ocr_words_to_table(res)
                        if tbl and len(tbl) > 1:
                            tables.append({"sheet": f"OCR p{pi + 1}", "rows": tbl})
                    if tables:
                        meta["source_type"] = "pdf_ocr"
                        notes.append(make_note("ocr_used", "warning", pages=ocr_pages))
                    elif meta.get("ocr_error"):
                        notes.append(make_note("ocr_failed", "error", error=meta["ocr_error"]))
                    else:
                        notes.append(make_note("ocr_no_result", "error"))
                finally:
                    try:
                        import shutil
                        shutil.rmtree(tmpdir, ignore_errors=True)
                    except Exception:
                        pass
        else:
            notes.append(make_note("unsupported_file", "error", ext=ext))
    except Exception as e:
        traceback.print_exc()
        notes.append(make_note("parse_failed", "error", error=str(e)[:200]))
        meta["error"] = str(e)[:300]

    all_lines = []
    counters = {"lines": 0, "pkg_seq": 0}
    color_offset = 0
    for tbl in tables:
        sheet = tbl.get("sheet", "")
        rows = tbl.get("rows") or []
        meta["sheets"].append(sheet)
        note_start = len(notes)
        lines, tmeta = table_to_lines(rows, sheet, opts, notes, default_attrs, color_offset, counters)
        if tmeta.get("fallback_heuristic") and lines:
            meta["fallback_heuristic"] = True
            if "header_not_found" not in [n.get("code") for n in notes]:
                notes.append(make_note("header_not_found", "warning"))
        elif tmeta.get("fallback_heuristic") and not lines:
            # non-tabular extra sheet (notes etc.) produced no data rows: drop noisy notes
            notes[note_start:] = [n for n in notes[note_start:] if n.get("code") not in ("header_not_found", "total_row_skipped")]
        color_offset += len(lines)
        all_lines.extend(lines)
    meta["tables"] = len(tables)
    rows = normalize_rows(all_lines)
    if not rows:
        if "no_rows" not in [n.get("code") for n in notes]:
            notes.append(make_note("no_rows", "error"))
    # PO hint
    pos = []
    for r in rows:
        if r.get("po") and r["po"] not in pos:
            pos.append(r["po"])
    po_hint = " + ".join(pos[:4]) if pos else ""
    name_hint = os.path.splitext(os.path.basename(filename or path))[0].strip()
    name_hint = re.sub(r"[_]+", " ", name_hint).strip()
    if len(name_hint) > 90:
        name_hint = name_hint[:90]
    if not name_hint:
        name_hint = po_hint or "未命名项目"
    if not po_hint:
        m = re.search(r"\bP\.?O\.?\s*[#:：]?\s*([A-Z0-9][A-Z0-9\-/]+)", (filename or "") + " " + meta.get("raw_text_preview", ""), re.I)
        if m:
            po_hint = "PO " + m.group(1)
    return {"rows": rows, "notes": notes, "meta": meta, "po_hint": po_hint, "name_hint": name_hint}
