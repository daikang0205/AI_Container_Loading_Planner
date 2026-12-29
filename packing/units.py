"""Unit handling and numeric parsing helpers.

Internal canonical units: dimensions in millimetres (mm), weights in kilograms (kg),
volume in cubic metres (m3).
"""
import math
import re

MM_PER = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, "inch": 25.4, "ft": 304.8}
KG_PER = {"kg": 1.0, "kgs": 1.0, "g": 0.001, "ton": 1000.0, "t": 1000.0, "mt": 1000.0,
          "lb": 0.45359237, "lbs": 0.45359237}
M3_PER = {"m3": 1.0, "m³": 1.0, "cbm": 1.0, "cm3": 1e-6, "mm3": 1e-9, "ft3": 0.028316846592}

DIM_UNIT_ALIASES = {
    "mm": "mm", "millimeter": "mm", "millimeters": "mm", "毫米": "mm", "milimetro": "mm", "мм": "mm",
    "cm": "cm", "centimeter": "cm", "centimeters": "cm", "厘米": "cm", "公分": "cm", "centimetro": "cm", "см": "cm",
    "m": "m", "meter": "m", "meters": "m", "米": "m", "metro": "m", "metros": "m", "м": "m",
    "in": "in", "inch": "in", "inches": "in", "英寸": "in", "pulgada": "in", "дюйм": "in",
    "ft": "ft", "feet": "ft", "foot": "ft", "英尺": "ft", "pie": "ft", "фут": "ft",
}
WEIGHT_UNIT_ALIASES = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "公斤": "kg", "千克": "kg", "kilogramo": "kg", "кг": "kg",
    "g": "g", "gram": "g", "grams": "g", "克": "g", "gramo": "g", "г": "g",
    "ton": "ton", "tons": "ton", "tonne": "ton", "tonnes": "ton", "t": "ton", "mt": "ton", "吨": "ton", "tonelada": "ton", "т": "ton", "тонна": "ton",
    "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb", "磅": "lb", "libra": "lb", "фунт": "lb",
}


def to_mm(value, unit="mm"):
    return float(value) * MM_PER.get(unit, 1.0)


def from_mm(value_mm, unit="mm"):
    return float(value_mm) / MM_PER.get(unit, 1.0)


def to_kg(value, unit="kg"):
    return float(value) * KG_PER.get(unit, 1.0)


def from_kg(value_kg, unit="kg"):
    return float(value_kg) / KG_PER.get(unit, 1.0)


def norm_unit(unit, aliases):
    if unit is None:
        return None
    u = str(unit).strip().lower().strip("()[]")
    return aliases.get(u, aliases.get(u.rstrip("s"), None))


def parse_number(value):
    """Parse a numeric value from messy spreadsheet/PDF text.

    Supports '1,200.50', '1.200,50', '1 200,5', '12 kg', '1.2x0.8x1.0' returns first number.
    Returns None when no number can be parsed.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            f = float(value)
        except Exception:
            return None
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    s = str(value).strip()
    # normalise full-width digits / dots common in OCR output
    s = s.translate(str.maketrans("０１２３４５６７８９．。", "0123456789.."))
    if not s or s in ("-", "--", "—", "N/A", "n/a", "NA", "null", "None"):
        return None
    s = s.replace("\u00a0", " ").replace(" ", "")
    # Keep digits, separators, minus, decimal prefix
    m = re.search(r"[-+]?\d[\d.,]*", s)
    if not m:
        return None
    num = m.group(0)
    # Remove trailing separators
    num = num.rstrip(".,")
    if not num or num in ("-", "+", ".", ","):
        return None
    has_comma = "," in num
    has_dot = "." in num
    if has_comma and has_dot:
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif has_comma:
        parts = num.split(",")
        if len(parts) > 2:
            # Could be 1,234,567 or 1,2,3 -> treat as thousands if all 3-digit groups
            if all(len(p) == 3 for p in parts[1:]):
                num = "".join(parts)
            else:
                num = parts[0] + "." + "".join(parts[1:])
        else:
            frac = parts[1]
            # 1,200 -> thousands; 1,20 -> decimal
            if len(frac) == 3 and parts[0] not in ("0", "") and len(parts[0]) <= 3:
                num = parts[0] + frac
            else:
                num = parts[0] + "." + frac
    try:
        return float(num)
    except Exception:
        try:
            return float(re.sub(r"[^0-9.]", "", num))
        except Exception:
            return None


def detect_unit_in_text(text, aliases):
    if not text:
        return None
    s = str(text).lower()
    # explicit bracket unit first
    for m in re.finditer(r"[\(\[]\s*([a-zA-Zа-яА-ЯёЁ³]+)\s*[\)\]]", s):
        u = norm_unit(m.group(1), aliases)
        if u:
            return u
    # trailing unit after number e.g. '1200mm'
    for m in re.finditer(r"\d\s*([a-zA-Zа-яА-ЯёЁ]+)", s):
        u = norm_unit(m.group(1), aliases)
        if u:
            return u
    return None


def parse_dim_cell(value, default_unit=None):
    """Return (value_in_unit, unit). Unit may be None when no unit found."""
    if value is None:
        return None, None
    unit = detect_unit_in_text(str(value), DIM_UNIT_ALIASES)
    num = parse_number(value)
    if num is None:
        return None, unit
    return num, (unit or default_unit)


def parse_weight_cell(value, default_unit=None):
    unit = detect_unit_in_text(str(value), WEIGHT_UNIT_ALIASES) if value is not None else None
    num = parse_number(value)
    if num is None:
        return None, unit
    return num, (unit or default_unit)


def infer_dim_unit(values):
    """Infer a common dimension unit from a list of raw numeric values.

    Returns (unit, confidence_note_needed).
    """
    vals = [abs(float(v)) for v in values if isinstance(v, (int, float)) and v > 0]
    if not vals:
        return "mm", False
    mx = max(vals)
    if mx > 200:
        return "mm", False
    if mx >= 25:
        return "cm", True
    return "m", True


def round_num(v, nd=3):
    try:
        if v is None:
            return None
        return round(float(v) + 0.0, nd)
    except Exception:
        return v
