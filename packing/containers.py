"""Container equipment reference database (editable per project).

All dimensions are in millimetres and weights in kilograms. Values are public
reference values; always confirm with the carrier / forwarder before booking.
"""
import copy
import uuid

# category: closed | open_top | flat_rack | road_flatbed
CATEGORIES = ("closed", "open_top", "flat_rack", "road_flatbed")
DEFAULT_CONTAINERS = [
    {
        "id": "20GP",
        "name": "20GP",
        "category": "closed",
        "length": 5898,
        "width": 2352,
        "height": 2393,
        "door_w": 2340,
        "door_h": 2280,
        "roof_length": 0,
        "roof_width": 0,
        "payload": 28130,
        "tare": 2200,
        "max_gross": 30480,
        "volume_ref": 33.2,
        "structure_note": "封闭柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    {
        "id": "40GP",
        "name": "40GP",
        "category": "closed",
        "length": 12032,
        "width": 2352,
        "height": 2393,
        "door_w": 2340,
        "door_h": 2280,
        "roof_length": 0,
        "roof_width": 0,
        "payload": 26700,
        "tare": 3750,
        "max_gross": 30480,
        "volume_ref": 67.7,
        "structure_note": "封闭柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    {
        "id": "40HQ",
        "name": "40HQ",
        "category": "closed",
        "length": 12032,
        "width": 2352,
        "height": 2698,
        "door_w": 2340,
        "door_h": 2585,
        "roof_length": 0,
        "roof_width": 0,
        "payload": 26580,
        "tare": 3900,
        "max_gross": 30480,
        "volume_ref": 76.4,
        "structure_note": "封闭高柜：校验内部尺寸与门洞尺寸，货物须能通过门洞并以允许姿态进入最终位置。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    {
        "id": "40OT",
        "name": "40OT",
        "category": "open_top",
        "length": 12032,
        "width": 2352,
        "height": 2343,
        "door_w": 2340,
        "door_h": 2280,
        "roof_length": 12032,
        "roof_width": 2352,
        "payload": 26580,
        "tare": 3900,
        "max_gross": 30480,
        "volume_ref": 66.3,
        "structure_note": "顶部开口柜：顶部开口尺寸约 12032 × 2352 mm，可吊装入柜；本软件按内部尺寸建立包络模型，不模拟吊装作业、超高/超宽超限及绑扎。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    {
        "id": "40FR",
        "name": "40FR",
        "category": "flat_rack",
        "length": 12192,
        "width": 2438,
        "height": 2698,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 12192,
        "roof_width": 2438,
        "payload": 26460,
        "tare": 5480,
        "max_gross": 31940,
        "volume_ref": 80.2,
        "structure_note": "框架平台柜：开放式平台 + 角柱，无侧壁与顶壁；平台有效区域 12192 × 2438 mm。本软件以可编辑的模型包络高度（默认 2698 mm）限制堆码，未校验超限尺寸、绑扎、角柱结构及船公司接载条件。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    {
        "id": "45HQ",
        "name": "45HQ",
        "category": "closed",
        "length": 13556,
        "width": 2352,
        "height": 2698,
        "door_w": 2340,
        "door_h": 2585,
        "payload": 27600,
        "tare": 4800,
        "max_gross": 32500,
        "volume_ref": 86.1,
        "structure_note": "45 尺高柜：设备及航线可用性因船公司而异，且不同承运人参数差异较大，订舱前须确认。",
        "source": "ISO 668 / 常见船公司公开参数（参考值）",
        "updated": "2024-06-01",
    },
    # ---------- 国际公路运输平板车（开放式平台，无侧壁/顶壁/柜门） ----------
    {
        "id": "13.6M-FB",
        "name": "13.6m 平板半挂车",
        "category": "road_flatbed",
        "length": 13620,
        "width": 2480,
        "height": 2700,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 13620,
        "roof_width": 2480,
        "payload": 25000,
        "tare": 7000,
        "max_gross": 32000,
        "volume_ref": 91.2,
        "structure_note": "国际公路平板半挂车（欧标常用 13.6 m）：开放式平板，无侧壁/顶壁/柜门；按平台有效装载尺寸与模型高度上限（参考总高 4.0 m − 板面高度）校验。装车前须确认道路限高/限重、超限许可、绑扎固定及轴荷分配。",
        "source": "国际公路运输平板半挂车常见公开参数（参考值）",
        "updated": "2026-12-19",
    },
    {
        "id": "12.5M-FB",
        "name": "12.5m 平板半挂车",
        "category": "road_flatbed",
        "length": 12500,
        "width": 2480,
        "height": 2700,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 12500,
        "roof_width": 2480,
        "payload": 25000,
        "tare": 6800,
        "max_gross": 31800,
        "volume_ref": 83.7,
        "structure_note": "国际公路平板半挂车（约 40 尺常见平板）：开放式平板，无侧壁/顶壁/柜门；仅按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、超限许可、绑扎固定及轴荷分配。",
        "source": "国际公路运输平板半挂车常见公开参数（参考值）",
        "updated": "2026-12-19",
    },
    {
        "id": "17.5M-FB",
        "name": "17.5m 低平板半挂车",
        "category": "road_flatbed",
        "length": 17500,
        "width": 2800,
        "height": 2800,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 17500,
        "roof_width": 2800,
        "payload": 30000,
        "tare": 9000,
        "max_gross": 39000,
        "volume_ref": 137.2,
        "structure_note": "17.5 m 低平板半挂车（大件/长途公路运输常用）：低板面、开放式平台；宽度 2800 mm、模型高度 2800 mm 为参考包络，超宽/超高及轴荷须按途经国家道路法规办理许可并确认绑扎方案。",
        "source": "国际公路运输低平板半挂车常见公开参数（参考值）",
        "updated": "2026-12-19",
    },
    {
        "id": "9.6M-FB",
        "name": "9.6m 平板货车",
        "category": "road_flatbed",
        "length": 9600,
        "width": 2450,
        "height": 2600,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 9600,
        "roof_width": 2450,
        "payload": 15000,
        "tare": 9000,
        "max_gross": 24000,
        "volume_ref": 61.2,
        "structure_note": "9.6 m 平板载货车（三轴/四轴刚性车常见尺寸）：开放式平板，无侧壁/顶壁/柜门；按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、绑扎固定及轴荷分配。",
        "source": "国际公路运输平板载货车常见公开参数（参考值）",
        "updated": "2026-12-19",
    },
    {
        "id": "6.2M-FB",
        "name": "6.2m 平板货车",
        "category": "road_flatbed",
        "length": 6200,
        "width": 2400,
        "height": 2500,
        "door_w": 0,
        "door_h": 0,
        "roof_length": 6200,
        "roof_width": 2400,
        "payload": 8000,
        "tare": 4500,
        "max_gross": 12500,
        "volume_ref": 37.2,
        "structure_note": "6.2 m 中轻型平板载货车：开放式平板，无侧壁/顶壁/柜门；仅按平台有效装载尺寸与模型高度上限校验。装车前须确认道路限高/限重、绑扎固定及轴荷分配。",
        "source": "国际公路运输平板载货车常见公开参数（参考值）",
        "updated": "2026-12-19",
    },
]

CONTAINER_BY_ID = {c["id"]: c for c in DEFAULT_CONTAINERS}
CONTAINER_IDS = [c["id"] for c in DEFAULT_CONTAINERS]

EDITABLE_FIELDS = [
    "name", "category", "length", "width", "height", "door_w", "door_h",
    "roof_length", "roof_width", "payload", "tare", "max_gross", "volume_ref",
    "structure_note", "source", "updated",
]
NUMERIC_FIELDS = ["length", "width", "height", "door_w", "door_h", "roof_length", "roof_width",
                  "payload", "tare", "max_gross", "volume_ref"]


def eff_payload(spec):
    """Effective cargo weight limit = min(payload, max_gross - tare) when available."""
    payload = float(spec.get("payload") or 0)
    max_gross = float(spec.get("max_gross") or 0)
    tare = float(spec.get("tare") or 0)
    limits = []
    if payload > 0:
        limits.append(payload)
    if max_gross > 0 and tare > 0:
        limits.append(max_gross - tare)
    if not limits:
        return None
    return max(0.0, min(limits))


def apply_override(base_spec, ov):
    base = copy.deepcopy(base_spec)
    if isinstance(ov, dict):
        for k in EDITABLE_FIELDS:
            if k in ov and ov[k] is not None:
                if k in NUMERIC_FIELDS:
                    try:
                        base[k] = float(ov[k])
                    except Exception:
                        pass
                else:
                    base[k] = str(ov[k])
        if base.get("category") not in CATEGORIES:
            base["category"] = "closed"
    return base


def get_container(type_id, overrides=None):
    if type_id not in CONTAINER_BY_ID:
        raise KeyError(type_id)
    ov = (overrides or {}).get(type_id) if overrides else None
    return apply_override(CONTAINER_BY_ID[type_id], ov)


def make_custom_container(data, type_id=None):
    """Build a sanitised custom equipment spec from user input (project level)."""
    if not isinstance(data, dict):
        raise ValueError("invalid container data")
    name = str(data.get("name") or "").strip()[:80]
    if not name:
        raise ValueError("name is required")
    cat = str(data.get("category") or "closed").strip()
    if cat not in CATEGORIES:
        cat = "closed"

    def num(k, default=0.0):
        v = data.get(k)
        if v is None or v == "":
            v = default
        try:
            return max(0.0, float(v))
        except Exception:
            return max(0.0, float(default))

    length, width, height = num("length"), num("width"), num("height")
    if length <= 0 or width <= 0 or height <= 0:
        raise ValueError("length, width and height must be greater than 0")
    payload, tare, max_gross = num("payload"), num("tare"), num("max_gross")
    door_w, door_h = num("door_w"), num("door_h")
    if cat == "closed":
        if door_w <= 0:
            door_w = width
        if door_h <= 0:
            door_h = height
        door_w = min(door_w, width)
        door_h = min(door_h, height)
    else:
        door_w = 0.0
        door_h = 0.0
    roof_length, roof_width = num("roof_length"), num("roof_width")
    if cat in ("open_top",) and roof_length <= 0:
        roof_length, roof_width = length, width
    volume_ref = num("volume_ref")
    if volume_ref <= 0:
        volume_ref = round(length * width * height / 1e9, 2)
    cid = str(type_id or ("custom_" + uuid.uuid4().hex[:8]))
    if cid in CONTAINER_BY_ID:
        cid = "custom_" + uuid.uuid4().hex[:8]
    return {
        "id": cid,
        "name": name,
        "category": cat,
        "length": length,
        "width": width,
        "height": height,
        "door_w": door_w,
        "door_h": door_h,
        "roof_length": roof_length,
        "roof_width": roof_width,
        "payload": payload,
        "tare": tare,
        "max_gross": max_gross,
        "volume_ref": volume_ref,
        "structure_note": str(data.get("structure_note") or "").strip()[:500],
        "source": str(data.get("source") or "").strip()[:200],
        "updated": str(data.get("updated") or "").strip()[:40],
        "custom": True,
    }


def all_containers(overrides=None):
    return [get_container(cid, overrides) for cid in CONTAINER_IDS]


def cleanup_override(ov):
    """Sanitise an override dict coming from the client."""
    out = {}
    if not isinstance(ov, dict):
        return out
    for k in EDITABLE_FIELDS:
        if k in ov and ov[k] is not None:
            if k in NUMERIC_FIELDS:
                try:
                    v = float(ov[k])
                    if v < 0:
                        v = 0.0
                    out[k] = v
                except Exception:
                    pass
            else:
                s = str(ov[k])
                if k == "category" and s not in CATEGORIES:
                    continue
                out[k] = s[:500]
    return out
