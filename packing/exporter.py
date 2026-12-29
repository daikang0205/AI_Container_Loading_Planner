"""Structured Excel / CSV export of the packing plan."""
import csv
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .i18n import LANG_NAMES, format_issue, tr
from .model import normalize_attrs, normalize_rows, row_totals

HEADER_FILL = PatternFill("solid", fgColor="16324F")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(color="16324F", bold=True, size=14)
THIN = Side(style="thin", color="D9E0EA")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


def _style_header(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def _autosize(ws, max_width=48):
    widths = {}
    for row in ws.iter_rows():
        for cell in row:
            v = "" if cell.value is None else str(cell.value)
            longest = max((len(x) for x in v.split("\n")), default=0)
            # CJK chars count roughly double
            weight = sum(2 if ord(ch) > 0x2E80 else 1 for ch in v)
            longest = max(longest, min(weight // 2 + 1, max_width))
            widths[cell.column] = max(widths.get(cell.column, 8), min(longest + 2, max_width))
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def restriction_summary(attrs, lang="zh"):
    a = normalize_attrs(attrs if isinstance(attrs, dict) else {})
    parts = []
    parts.append(tr(lang, "legend_up") if a["bottom_down"] or a["up_face"] == "top" else tr(lang, "legend_flip_allowed"))
    if a["allow_rot"] and a["rot_angles"]:
        parts.append(tr(lang, "legend_rot", angles="/".join(str(x) for x in a["rot_angles"])))
    else:
        parts.append(tr(lang, "legend_no_rot"))
    parts.append(tr(lang, "legend_flip_allowed") if a["allow_flip"] else tr(lang, "legend_no_flip"))
    parts.append(tr(lang, "legend_tilt_allowed") if a["allow_tilt"] else tr(lang, "legend_no_tilt"))
    if a["must_floor"]:
        parts.append(tr(lang, "legend_keep_floor"))
    if a["allow_on_top"]:
        parts.append(tr(lang, "legend_stackable", layers=a["max_layers"]))
        if a["max_top_load"] > 0:
            parts.append(tr(lang, "legend_topload", load=f"{a['max_top_load']:.0f}"))
        else:
            parts.append(tr(lang, "legend_topload_unknown"))
    else:
        parts.append(tr(lang, "legend_nostack"))
    if a.get("same_type_only"):
        parts.append(tr(lang, "legend_same_type"))
    if a["gap"] > 0:
        parts.append(tr(lang, "legend_gap", gap=f"{a['gap']:.0f}"))
    if not a["allow_contact"]:
        parts.append(tr(lang, "legend_nocontact"))
    if a["fragile"]:
        parts.append(tr(lang, "legend_fragile"))
    return "; ".join(parts)


def export_xlsx(project, plan, lang="zh"):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    rows = normalize_rows(project.get("rows") or [])
    ws["A1"] = f"{tr(lang, 'doc_subtitle')} — {project.get('name') or ''}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"{tr(lang, 'project_name')}: {project.get('name') or ''}"
    ws["A3"] = f"{tr(lang, 'customer')}: {project.get('customer') or ''}"
    ws["A4"] = f"{tr(lang, 'po_number')}: {project.get('po') or ''}"
    ws["A5"] = f"{tr(lang, 'report_language')}: {LANG_NAMES.get(lang, lang)}"
    ws["A6"] = f"{tr(lang, 'generated_by')}: AI Container Loading Planner; {tr(lang, 'algorithm')}: {(plan.get('algorithm') or {}).get('name', '')}"
    ws["A8"] = tr(lang, "plan_summary_title")
    ws["A8"].font = Font(bold=True, size=12, color="16324F")
    headers = [tr(lang, k) for k in ("col_container", "col_type", "col_internal_dims", "col_util", "col_weight",
                                     "status_" + "feasible")]  # placeholder replaced below
    headers = [tr(lang, "col_container"), tr(lang, "col_type"), tr(lang, "col_internal_dims"),
               tr(lang, "col_util"), tr(lang, "col_weight"), tr(lang, "col_status"),
               tr(lang, "col_length") + "/" + tr(lang, "col_width") + "/" + tr(lang, "col_height") + " " + tr(lang, "col_notes")]
    hr = 9
    for ci, h in enumerate(headers, start=1):
        ws.cell(row=hr, column=ci, value=h)
    _style_header(ws, hr, len(headers))
    r = hr + 1
    for c in plan.get("containers") or []:
        m = c["metrics"]
        vals = [c.get("id"), c["container_type"],
                f"{m['internal_length_mm']:.0f} x {m['internal_width_mm']:.0f} x {m['internal_height_mm']:.0f} mm",
                f"{m['volume_utilization_pct']:.1f}%", f"{m['total_weight_kg']:.1f} kg",
                tr(lang, "status_" + c["status"]),
                f"{len(c.get('issues') or [])} issue(s); rem L {m['remaining_length_mm']:.0f} mm; CG {m['cg_mm']}"]
        for ci, v in enumerate(vals, start=1):
            cell = ws.cell(row=r, column=ci, value=v)
            cell.border = BORDER
            cell.alignment = WRAP
        r += 1
    s = plan.get("summary") or {}
    r += 1
    ws.cell(row=r, column=1, value=tr(lang, "total_containers", n=s.get("container_count", 0))).font = Font(bold=True)
    r += 1
    ws.cell(row=r, column=1, value=f"{tr(lang, 'plan_total_cost')}: " + (
        f"{s['total_cost']:.2f}" if s.get("total_cost") is not None else tr(lang, "not_available")))
    r += 2
    ws.cell(row=r, column=1, value=tr(lang, "warnings_title")).font = Font(bold=True, color="B45309")
    r += 1
    for iss in (plan.get("issues") or []):
        ws.cell(row=r, column=1, value=f"[{iss.get('severity')}] {format_issue(iss, lang)}")
        r += 1
    for c in plan.get("containers") or []:
        for iss in (c.get("issues") or []):
            ws.cell(row=r, column=1, value=f"[{c.get('container_type')} {c.get('id')}] [{iss.get('severity')}] {format_issue(iss, lang)}")
            r += 1
    r += 1
    for key in ("disclaimer", "disclaimer_volume", "disclaimer_weight"):
        ws.cell(row=r, column=1, value=tr(lang, key)).alignment = WRAP
        r += 1
    _autosize(ws, 60)

    # ---- Cargo sheet
    ws2 = wb.create_sheet("Cargo")
    title = [tr(lang, "col_pkg"), tr(lang, "po_number"), tr(lang, "col_desc"), tr(lang, "col_model"), tr(lang, "col_count"),
             tr(lang, "col_length"), tr(lang, "col_width"), tr(lang, "col_height"), tr(lang, "col_weight"),
             "Net weight (kg)", "Volume/pc (m3)", "Volume total (m3)", "Original CBM", tr(lang, "col_restrictions"),
             tr(lang, "legend_colors_title")]
    for ci, h in enumerate(title, start=1):
        ws2.cell(row=1, column=ci, value=h)
    _style_header(ws2, 1, len(title))
    for ri, row in enumerate(rows, start=2):
        t = row_totals(row)
        vals = [row.get("pkg_no"), row.get("po"), row.get("description"), row.get("model"), row.get("qty"),
                row.get("length"), row.get("width"), row.get("height"), row.get("gross_per"),
                row.get("net_per"), round(t["volume_per_m3"], 5), round(t["volume_total_m3"], 5),
                row.get("cbm_original"), restriction_summary(row.get("attrs") or {}, lang), row.get("color")]
        for ci, v in enumerate(vals, start=1):
            cell = ws2.cell(row=ri, column=ci, value=v)
            cell.border = BORDER
            cell.alignment = WRAP
    ws2.freeze_panes = "A2"
    _autosize(ws2, 56)

    # ---- Placements sheet
    ws3 = wb.create_sheet("Placements")
    ptitle = [tr(lang, "col_container"), tr(lang, "col_type"), tr(lang, "col_pkg"), tr(lang, "col_desc"),
              tr(lang, "po_number"), "X (mm)", "Y (mm)", "Z (mm)", "dX (mm)", "dY (mm)", "dZ (mm)",
              "Yaw (deg)", "Up face", "Locked", "Weight (kg)", tr(lang, "col_restrictions"),
              "Container status", "Volume utilization %", "Total weight kg", "CG X/Y/Z mm",
              "Remaining L/W/H mm"]
    for ci, h in enumerate(ptitle, start=1):
        ws3.cell(row=1, column=ci, value=h)
    _style_header(ws3, 1, len(ptitle))
    ri = 2
    for c in plan.get("containers") or []:
        m = c["metrics"]
        for p in c.get("placements") or []:
            vals = [c.get("id"), c["container_type"], p.get("pkg_no"), p.get("name"), p.get("po"),
                    p.get("x"), p.get("y"), p.get("z"), p.get("dx"), p.get("dy"), p.get("dz"),
                    p.get("yaw"), p.get("up_face"), "Y" if p.get("locked") else "N", p.get("weight"),
                    restriction_summary(p.get("attrs") or {}, lang), tr(lang, "status_" + c["status"]),
                    m["volume_utilization_pct"], m["total_weight_kg"], "/".join(str(v) for v in m["cg_mm"]),
                    f"{m['remaining_length_mm']:.0f}/{m['remaining_width_mm']:.0f}/{m['remaining_height_mm']:.0f}"]
            for ci, v in enumerate(vals, start=1):
                cell = ws3.cell(row=ri, column=ci, value=v)
                cell.border = BORDER
                cell.alignment = WRAP
            ri += 1
    ws3.freeze_panes = "A2"
    _autosize(ws3, 50)

    # ---- Unloaded sheet
    ws4 = wb.create_sheet("Unloaded")
    ut = [tr(lang, "col_pkg"), tr(lang, "col_desc"), tr(lang, "po_number"), tr(lang, "col_count"), tr(lang, "col_reason")]
    for ci, h in enumerate(ut, start=1):
        ws4.cell(row=1, column=ci, value=h)
    _style_header(ws4, 1, len(ut))
    for ui, u in enumerate(plan.get("unloaded") or [], start=2):
        reason = format_issue({"code": u.get("reason"), "params": u.get("reason_params") or {"pkg": u.get("pkg_no", "")}}, lang)
        for ci, v in enumerate([u.get("pkg_no"), u.get("name"), u.get("po"), u.get("qty", 1), reason], start=1):
            cell = ws4.cell(row=ui, column=ci, value=v)
            cell.border = BORDER
            cell.alignment = WRAP
    _autosize(ws4, 60)

    # ---- Validation sheet
    ws5 = wb.create_sheet("Validation")
    vt = [tr(lang, "col_container"), tr(lang, "col_type"), "Severity", "Code", "Message"]
    for ci, h in enumerate(vt, start=1):
        ws5.cell(row=1, column=ci, value=h)
    _style_header(ws5, 1, len(vt))
    vi = 2
    for c in plan.get("containers") or []:
        for iss in c.get("issues") or []:
            for ci, v in enumerate([c.get("id"), c["container_type"], iss.get("severity"), iss.get("code"), format_issue(iss, lang)], start=1):
                cell = ws5.cell(row=vi, column=ci, value=v)
                cell.border = BORDER
                cell.alignment = WRAP
            vi += 1
    for iss in plan.get("issues") or []:
        for ci, v in enumerate(["PLAN", "-", iss.get("severity"), iss.get("code"), format_issue(iss, lang)], start=1):
            cell = ws5.cell(row=vi, column=ci, value=v)
            cell.border = BORDER
            cell.alignment = WRAP
        vi += 1
    _autosize(ws5, 80)

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def export_csv(project, plan, lang="zh"):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([tr(lang, "col_container"), tr(lang, "col_type"), tr(lang, "col_pkg"), tr(lang, "col_desc"),
                tr(lang, "po_number"), tr(lang, "col_count"), "X_mm", "Y_mm", "Z_mm", "dX_mm", "dY_mm", "dZ_mm",
                "Yaw_deg", "Up_face", "Locked", "Weight_kg", "Color", "Restrictions",
                "Container_status", "Volume_utilization_pct", "Cargo_volume_m3", "Total_weight_kg",
                "Remaining_payload_kg", "Remaining_length_mm", "Remaining_width_mm", "Remaining_height_mm",
                "CG_X_mm", "CG_Y_mm", "CG_Z_mm"])
    for c in plan.get("containers") or []:
        m = c["metrics"]
        for p in c.get("placements") or []:
            w.writerow([c.get("id"), c["container_type"], p.get("pkg_no"), p.get("name"), p.get("po"),
                        p.get("qty", 1), p.get("x"), p.get("y"), p.get("z"), p.get("dx"), p.get("dy"), p.get("dz"),
                        p.get("yaw"), p.get("up_face"), "Y" if p.get("locked") else "N", p.get("weight"),
                        p.get("color"), restriction_summary(p.get("attrs") or {}, lang),
                        tr(lang, "status_" + c["status"]), m["volume_utilization_pct"], m["cargo_volume_m3"],
                        m["total_weight_kg"], m.get("remaining_payload_kg"), m["remaining_length_mm"],
                        m["remaining_width_mm"], m["remaining_height_mm"],
                        m["cg_mm"][0], m["cg_mm"][1], m["cg_mm"][2]])
    for u in plan.get("unloaded") or []:
        reason = format_issue({"code": u.get("reason"), "params": u.get("reason_params") or {"pkg": u.get("pkg_no", "")}}, lang)
        w.writerow(["UNLOADED", "", u.get("pkg_no"), u.get("name"), u.get("po"), u.get("qty", 1),
                    "", "", "", "", "", "", "", "", "", "", u.get("color", ""), reason, "unloaded"])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
