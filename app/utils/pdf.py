"""ReportLab PDF builders (prescriptions + demo lab reports)."""
from io import BytesIO
from typing import List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="MediTitle",
            parent=styles["Title"],
            fontSize=20,
            textColor=colors.HexColor("#0f766e"),
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(name="MediSmall", parent=styles["Normal"], fontSize=9, textColor=colors.grey)
    )
    return styles


def build_prescription_pdf(
    patient_name: str,
    age: int,
    gender: str,
    diagnosis: str,
    medicines: List[str],
    advice: str,
    doctor_name: str,
    date_str: str,
) -> bytes:
    """Render a prescription PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Prescription - {patient_name}",
    )
    styles = _styles()
    story = []

    story.append(Paragraph("MediCare AI v3 — e-Prescription", styles["MediTitle"]))
    story.append(
        Paragraph(
            f"Issued on {date_str} &nbsp;|&nbsp; Prescriber: {doctor_name}",
            styles["MediSmall"],
        )
    )
    story.append(Spacer(1, 8 * mm))

    meta = [
        ["Patient Name", patient_name],
        ["Age / Gender", f"{age} / {gender}"],
        ["Working Diagnosis", diagnosis],
    ]
    meta_table = Table(meta, colWidths=[45 * mm, 120 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph("<b>Rx</b>", styles["Heading2"]))
    for idx, med in enumerate(medicines, start=1):
        story.append(Paragraph(f"{idx}. {med}", styles["Normal"]))
        story.append(Spacer(1, 2 * mm))

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("<b>Advice</b>", styles["Heading2"]))
    story.append(Paragraph(advice, styles["Normal"]))

    story.append(Spacer(1, 14 * mm))
    story.append(
        Paragraph(
            "This document was generated automatically for demonstration purposes and does not "
            "constitute medical advice. Always consult a licensed clinician.",
            styles["MediSmall"],
        )
    )
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(f"Dr. {doctor_name}", styles["Normal"]))
    story.append(Paragraph("Signature: ______________________", styles["MediSmall"]))

    doc.build(story)
    return buffer.getvalue()


def build_demo_lab_pdf(patient_name: str, test_name: str, result: str) -> bytes:
    """Simple demo lab report used to seed the database."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm
    )
    styles = _styles()
    story = [
        Paragraph("MediCare AI v3 — Laboratory Report", styles["MediTitle"]),
        Spacer(1, 8 * mm),
        Paragraph(f"<b>Patient:</b> {patient_name}", styles["Normal"]),
        Paragraph(f"<b>Test:</b> {test_name}", styles["Normal"]),
        Paragraph(f"<b>Result:</b> {result}", styles["Normal"]),
        Spacer(1, 6 * mm),
        Paragraph(
            "Analysed by the MediCare demo laboratory. Values shown are mock data.",
            styles["MediSmall"],
        ),
    ]
    doc.build(story)
    return buffer.getvalue()