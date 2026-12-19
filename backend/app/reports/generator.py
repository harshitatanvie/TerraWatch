import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

LEGAL_DISCLAIMER = (
    "LEGAL DISCLAIMER: An AI detection or geographical polygon overlap reported by TerraWatch "
    "is solely an indicator of potential encroachment requiring human field verification and "
    "official ownership/permission checks. It must never be treated as legal proof of "
    "unauthorized occupation."
)


def _tw_pdf_header_footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(colors.HexColor("#0f172a"))
    canvas.rect(0, h - 18 * mm, w, 18 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor("#10b981"))
    canvas.rect(0, h - 19.2 * mm, w, 1.2 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(16 * mm, h - 12 * mm, "TERRAWATCH")
    canvas.setFillColor(colors.HexColor("#94a3b8"))
    canvas.setFont("Helvetica", 8.5)
    canvas.drawString(47 * mm, h - 12 * mm, "Government Land Encroachment Monitoring Platform")
    canvas.drawRightString(w - 16 * mm, h - 12 * mm, f"Page {doc.page}")

    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(16 * mm, 9 * mm, "Indicator Only — Requires Human Verification & Official Record Review")
    canvas.drawRightString(
        w - 16 * mm,
        9 * mm,
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
    )
    canvas.restoreState()


def generate_pdf_report(
    output_path: Path,
    title: str,
    report_type: str,
    summary_items: List[tuple[str, str]],
    table_headers: List[str],
    table_rows: List[List[str]],
    notes: List[str] | None = None,
    is_demo: bool = True,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=26 * mm,
        bottomMargin=18 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TWTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "TWSubtitle",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "TWSection",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "TWBody",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
    )
    disclaimer_style = ParagraphStyle(
        "TWDisclaimer",
        parent=styles["Normal"],
        fontSize=8.2,
        leading=11.5,
        textColor=colors.HexColor("#9a3412"),
    )

    story = [
        Paragraph(title, title_style),
        Paragraph(
            f"Report Type: <b>{report_type}</b> &nbsp;|&nbsp; "
            f"Dataset Classification: <b>{'DEMO MODE (Fictional Sample Data)' if is_demo else 'OPERATIONAL'}</b>",
            subtitle_style,
        ),
        HRFlowable(width="100%", thickness=0.75, color=colors.HexColor("#cbd5e1")),
        Spacer(1, 8),
    ]

    # Summary key-value grid
    if summary_items:
        kv_rows = []
        for i in range(0, len(summary_items), 2):
            left = summary_items[i]
            right = summary_items[i + 1] if i + 1 < len(summary_items) else ("", "")
            kv_rows.append(
                [
                    Paragraph(f"<b>{left[0]}</b>", body_style),
                    Paragraph(str(left[1]), body_style),
                    Paragraph(f"<b>{right[0]}</b>" if right[0] else "", body_style),
                    Paragraph(str(right[1]) if right[0] else "", body_style),
                ]
            )
        kv_tbl = Table(kv_rows, colWidths=[38 * mm, 51 * mm, 38 * mm, 51 * mm])
        kv_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(kv_tbl)

    if table_headers and table_rows:
        story.append(Paragraph("Detailed Records", section_style))
        data = [table_headers] + [[Paragraph(str(c), ParagraphStyle("Cell", fontSize=7.5, leading=9.5)) for c in row] for row in table_rows]
        col_w = (178 * mm) / max(1, len(table_headers))
        tbl = Table(data, colWidths=[col_w] * len(table_headers), repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 7.8),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tbl)

    if notes:
        story.append(Paragraph("Analytical Notes & Risk Explanations", section_style))
        for note in notes:
            story.append(Paragraph(f"• {note}", body_style))
            story.append(Spacer(1, 3))

    story.append(Spacer(1, 14))
    disc_tbl = Table([[Paragraph(LEGAL_DISCLAIMER, disclaimer_style)]], colWidths=[178 * mm])
    disc_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff7ed")),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#ea580c")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(disc_tbl)

    doc.build(story, onFirstPage=_tw_pdf_header_footer, onLaterPages=_tw_pdf_header_footer)
    return output_path


def generate_csv_report(
    output_path: Path,
    headers: List[str],
    rows: List[List[Any]],
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    output_path.write_text(buf.getvalue(), encoding="utf-8")
    return output_path


def generate_geojson_report(
    output_path: Path,
    features: List[Dict[str, Any]],
    metadata: Dict[str, Any] | None = None,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    collection = {
        "type": "FeatureCollection",
        "metadata": {
            "platform": "TerraWatch",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "legal_disclaimer": LEGAL_DISCLAIMER,
            **(metadata or {}),
        },
        "features": features,
    }
    output_path.write_text(json.dumps(collection, indent=2), encoding="utf-8")
    return output_path
