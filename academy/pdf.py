"""A4 report card built in memory. No remote layout engine or external assets."""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .templatetags.ui import score

FONTS = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(FONTS / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBold", str(FONTS / "VeraBd.ttf")))
NAVY = colors.HexColor("#173B63")
MUTED = colors.HexColor("#53647B")
LINE = colors.HexColor("#DBE3ED")
PALE = colors.HexColor("#F5F8FC")


def paragraph(text, *, size=9, bold=False, color=NAVY, center=False):
    style = ParagraphStyle(
        "cell",
        fontName="VeraBold" if bold else "Vera",
        fontSize=size,
        leading=size * 1.38,
        textColor=color,
        alignment=TA_CENTER if center else 0,
        splitLongWords=True,
    )
    return Paragraph(escape(str(text)), style)


def grade_table(rows):
    headings = ("No.", "Mata Pelajaran", "Tugas", "UTS", "UAS", "Akhir", "Predikat")
    data = [
        [
            paragraph(label, size=8.5, center=(i != 1), color=colors.white, bold=True)
            for i, label in enumerate(headings)
        ]
    ]
    for i, (subject, grade, value, predicate) in enumerate(rows, 1):
        parts = (grade.task, grade.midterm, grade.exam) if grade else (None,) * 3
        data.append(
            [
                paragraph(i, center=True),
                paragraph(subject.name),
                *[paragraph(score(part), center=True) for part in parts],
                paragraph(score(value), center=True, bold=True),
                paragraph(predicate or "—", center=True),
            ]
        )
    table = Table(data, colWidths=[n * mm for n in (11, 61, 20, 17, 17, 21, 23)], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("BOX", (0, 1), (-1, -1), 0.5, LINE),
            ]
        )
    )
    return table


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(20 * mm, 17 * mm, 190 * mm, 17 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Vera", 8)
    canvas.drawString(20 * mm, 11 * mm, "SIAKAD · CLC SMPT Nabawan")
    canvas.drawRightString(190 * mm, 11 * mm, f"Halaman {doc.page}")
    canvas.restoreState()


def build_pdf(report):
    member = report["member"]
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=17 * mm,
        rightMargin=17 * mm,
        topMargin=15 * mm,
        bottomMargin=20 * mm,
        title="Rapor Akademik · CLC SMPT Nabawan",
        author="SIAKAD",
    )
    story = [
        paragraph("CLC SMPT NABAWAN", size=16, bold=True, center=True),
        paragraph("Sabah, Malaysia", color=MUTED, center=True),
        Spacer(1, 5 * mm),
        paragraph("RAPOR AKADEMIK", size=12, bold=True, center=True),
        Spacer(1, 5 * mm),
    ]
    if report["demo"]:
        story.extend(
            [
                paragraph("DEMO · DATA FIKTIF", center=True, bold=True, color=MUTED),
                Spacer(1, 3 * mm),
            ]
        )
    facts = [
        ("Nama siswa", member.student.name),
        ("NIS", member.student.nis),
        ("Kelas", member.classroom.name),
        ("Tahun ajaran", member.year.name),
        ("Semester", report["period"].name),
    ]
    profile = Table(
        [[paragraph(k, color=MUTED), paragraph(v, bold=True)] for k, v in facts],
        colWidths=[36 * mm, 134 * mm],
    )
    profile.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)])
    )
    story.extend([profile, Spacer(1, 5 * mm)])
    if report["rows"]:
        story.append(grade_table(report["rows"]))
    else:
        story.append(paragraph("Belum ada mata pelajaran pada semester ini.", color=MUTED))
    totals = "   ·   ".join(f"{label}: {count}" for _, label, count in report["totals"])
    story.extend(
        [
            Spacer(1, 5 * mm),
            paragraph(f"Presensi per sesi   ·   {totals}", bold=True, size=8.5),
            Spacer(1, 3 * mm),
            paragraph(report["legend"], size=8, color=MUTED),
        ]
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer
