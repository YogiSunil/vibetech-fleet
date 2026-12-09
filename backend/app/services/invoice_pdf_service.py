from __future__ import annotations

import re
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from xml.sax.saxutils import escape as escape_markup

from reportlab import __file__ as reportlab_path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models import Customer, Load, Organization, Truck
from app.schemas.invoice import InvoiceResponse
from app.schemas.invoice_pdf import InvoiceBillingSnapshot


_MAX_TEXT_CHARACTERS = 100_000
logger = logging.getLogger(__name__)
_FONT_NAME = "FleetVera"
_FONT_BOLD_NAME = "FleetVera-Bold"
_FONT_REGISTRATION_LOCK = Lock()
_COLORS = {
    "ink": colors.HexColor("#172033"),
    "muted": colors.HexColor("#526078"),
    "accent": colors.HexColor("#3730a3"),
    "rule": colors.HexColor("#d8deea"),
    "soft": colors.HexColor("#f1f4f9"),
    "danger": colors.HexColor("#991b1b"),
}


class InvoicePdfContentTooLarge(ValueError):
    pass


def _register_fonts() -> None:
    with _FONT_REGISTRATION_LOCK:
        registered = set(pdfmetrics.getRegisteredFontNames())
        font_dir = Path(reportlab_path).parent / "fonts"
        if _FONT_NAME not in registered:
            pdfmetrics.registerFont(TTFont(_FONT_NAME, str(font_dir / "Vera.ttf")))
        if _FONT_BOLD_NAME not in registered:
            pdfmetrics.registerFont(TTFont(_FONT_BOLD_NAME, str(font_dir / "VeraBd.ttf")))


def create_billing_snapshot(
    organization: Organization,
    customer: Customer,
    load: Load,
    truck: Truck | None,
    *,
    source: Literal["invoice_created", "migration_current_records"] = "invoice_created",
) -> dict:
    snapshot = InvoiceBillingSnapshot(
        version=1,
        source=source,
        company={
            "name": organization.name,
            "timezone": organization.timezone,
            "legal_name": organization.legal_name,
            "address": organization.address,
            "email": organization.email,
            "phone": organization.phone,
            "usdot_number": organization.usdot_number,
            "mc_number": organization.mc_number,
        },
        customer={
            "company_name": customer.company_name,
            "billing_address": customer.billing_address,
            "email": customer.email,
            "contact_name": customer.contact_name,
            "phone": customer.phone,
            "usdot_number": customer.usdot_number,
            "mc_number": customer.mc_number,
        },
        shipment={
            "load_number": load.load_number,
            "broker_load_number": load.broker_load_number,
            "pickup_address": load.pickup_address,
            "delivery_address": load.delivery_address,
            "pickup_at": load.pickup_at,
            "delivery_at": load.delivery_at,
            "actual_delivery_at": load.actual_delivery_at,
            "commodity": load.commodity,
            "weight_lbs": load.weight_lbs,
            "equipment_type": truck.equipment_type if truck else None,
            "rc_reference": load.rc_reference,
        },
    )
    return snapshot.model_dump(mode="json")


def invoice_pdf_filename(invoice_number: str) -> str:
    safe_number = re.sub(r"[^A-Za-z0-9._-]+", "-", invoice_number).strip("-.")[:80]
    return f"invoice-{safe_number or 'document'}.pdf"


def _safe_text(value: str) -> str:
    return "".join(character for character in value if character in "\t\n\r" or ord(character) >= 32 and ord(character) != 127)


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    text = _safe_text(value).replace("\r\n", "\n").replace("\r", "\n")
    return Paragraph(escape_markup(text).replace("\n", "<br/>"), style)


def _date(value: date | datetime | None, timezone_name: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            logger.warning("Invalid timezone in invoice billing snapshot; using UTC")
            zone = timezone.utc
        value = value.astimezone(zone)
    return value.strftime("%b %d, %Y").replace(" 0", " ")


def _money(value: Decimal, currency: str) -> str:
    return f"{currency} {value:,.2f}"


def _character_count(snapshot: InvoiceBillingSnapshot) -> int:
    def count(value: object) -> int:
        if isinstance(value, str):
            return len(value)
        if isinstance(value, dict):
            return sum(count(item) for item in value.values())
        if isinstance(value, list):
            return sum(count(item) for item in value)
        return 0

    return count(snapshot.model_dump(mode="json"))


def render_invoice_pdf(
    invoice: InvoiceResponse,
    snapshot: InvoiceBillingSnapshot,
) -> bytes:
    if _character_count(snapshot) > _MAX_TEXT_CHARACTERS:
        raise InvoicePdfContentTooLarge

    _register_fonts()
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "FleetInvoiceTitle",
        parent=styles["Title"],
        fontName=_FONT_BOLD_NAME,
        fontSize=20,
        leading=25,
        textColor=_COLORS["ink"],
        alignment=TA_LEFT,
        spaceAfter=8,
    )
    heading = ParagraphStyle(
        "FleetInvoiceHeading",
        parent=styles["Heading2"],
        fontName=_FONT_BOLD_NAME,
        fontSize=10,
        leading=14,
        textColor=_COLORS["accent"],
        spaceBefore=7,
        spaceAfter=3,
    )
    body = ParagraphStyle(
        "FleetInvoiceBody",
        parent=styles["BodyText"],
        fontName=_FONT_NAME,
        fontSize=9,
        leading=13,
        textColor=_COLORS["ink"],
        spaceAfter=1,
        splitLongWords=True,
    )
    small = ParagraphStyle(
        "FleetInvoiceSmall",
        parent=body,
        fontSize=8,
        leading=10,
        textColor=_COLORS["muted"],
        spaceAfter=1,
    )
    table_header = ParagraphStyle(
        "FleetInvoiceTableHeader",
        parent=small,
        fontName=_FONT_BOLD_NAME,
        textColor=colors.white,
    )
    amount_style = ParagraphStyle(
        "FleetInvoiceAmount",
        parent=body,
        alignment=TA_RIGHT,
    )
    bold_amount_style = ParagraphStyle(
        "FleetInvoiceBoldAmount",
        parent=amount_style,
        fontName=_FONT_BOLD_NAME,
        textColor=_COLORS["ink"],
    )

    company = snapshot.company
    customer = snapshot.customer
    shipment = snapshot.shipment
    billing_timezone = company.timezone
    invoice_label = escape(_safe_text(invoice.invoice_number))
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.62 * inch,
        leftMargin=0.62 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
        title=f"Invoice {invoice.invoice_number}",
        author=company.legal_name or company.name,
        subject=f"Freight invoice {invoice.invoice_number}",
    )
    story = [
        Paragraph("FREIGHT INVOICE", title),
    ]

    identity = Table(
        [[
            Paragraph(
                escape(_safe_text(company.legal_name or company.name)),
                ParagraphStyle(
                    "FleetCompanyName",
                    parent=body,
                    fontName=_FONT_BOLD_NAME,
                    fontSize=13,
                    leading=17,
                    textColor=_COLORS["ink"],
                ),
            ),
            Paragraph(
                f"<b>Invoice</b><br/>{invoice_label}<br/>"
                f"<b>Issue date</b> {invoice.issue_date:%b %d, %Y}<br/>"
                f"<b>Due date</b> {invoice.due_date:%b %d, %Y}<br/>"
                f"<b>Terms</b> {_date_terms(invoice.issue_date, invoice.due_date)}<br/>"
                f"<b>Currency</b> {escape(invoice.currency)}",
                ParagraphStyle(
                    "FleetInvoiceMeta",
                    parent=small,
                    alignment=TA_RIGHT,
                    leading=13,
                    textColor=_COLORS["ink"],
                ),
            ),
        ]],
        colWidths=[3.9 * inch, 2.85 * inch],
    )
    identity.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 1, _COLORS["rule"]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.extend([identity, Spacer(1, 4)])

    company_details = [
        f"{label}: {value}"
        for label, value in (
            ("Address", company.address),
            ("Email", company.email),
            ("Phone", company.phone),
            ("USDOT", company.usdot_number),
            ("MC", company.mc_number),
        )
        if value
    ]
    if company_details:
        story.append(_paragraph(" · ".join(company_details), small))

    story.append(Paragraph("Bill to", heading))
    story.append(_paragraph(customer.company_name, body))
    customer_details = [
        f"{label}: {value}"
        for label, value in (
            ("Billing address", customer.billing_address),
            ("Email", customer.email),
            ("Contact", customer.contact_name),
            ("Phone", customer.phone),
            ("USDOT", customer.usdot_number),
            ("MC", customer.mc_number),
        )
        if value
    ]
    if customer_details:
        story.append(_paragraph(" · ".join(customer_details), small))

    story.append(Paragraph("Shipment details", heading))
    for label, value in (
        ("Load", shipment.load_number),
        ("Broker reference", shipment.broker_load_number),
        ("Pickup", shipment.pickup_address),
        ("Delivery", shipment.delivery_address),
        ("Pickup date", _date(shipment.pickup_at, billing_timezone)),
        ("Scheduled delivery", _date(shipment.delivery_at, billing_timezone)),
        ("Actual delivery", _date(shipment.actual_delivery_at, billing_timezone)),
        ("Commodity", shipment.commodity),
        ("Weight", f"{shipment.weight_lbs:,.2f} lb" if shipment.weight_lbs is not None else None),
        ("Equipment", shipment.equipment_type.replace("_", " ").title() if shipment.equipment_type else None),
        ("Rate confirmation reference", shipment.rc_reference),
    ):
        if value:
            story.append(_paragraph(f"{label}: {value}", small))

    description = f"Freight transportation services for load {shipment.load_number}"
    if shipment.commodity:
        description += f" — {shipment.commodity}"
    item_table = Table(
        [[_paragraph("Description", table_header), _paragraph("Amount", table_header)],
         [_paragraph(description, body), _paragraph(_money(invoice.amount, invoice.currency), amount_style)]],
        colWidths=[5.3 * inch, 1.45 * inch],
        repeatRows=1,
    )
    item_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _COLORS["accent"]),
        ("BACKGROUND", (0, 1), (-1, -1), _COLORS["soft"]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, _COLORS["rule"]),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([Spacer(1, 6), item_table, Spacer(1, 8)])

    status_text = "VOID" if invoice.is_void else invoice.payment_status.replace("_", " ").title()
    if invoice.is_void:
        status_text += " (payment status retained: " + invoice.payment_status.replace("_", " ") + ")"
    if invoice.is_overdue:
        status_text += " · OVERDUE"
    if invoice.is_disputed:
        status_text += " · DISPUTED"
    summary_rows = [
        [_paragraph("Invoice total", body), _paragraph(_money(invoice.amount, invoice.currency), amount_style)],
        [_paragraph("Payments received", body), _paragraph(_money(invoice.total_paid, invoice.currency), amount_style)],
        [_paragraph("Outstanding balance", body), _paragraph(_money(invoice.outstanding_balance, invoice.currency), bold_amount_style)],
        [_paragraph("Status", body), _paragraph(status_text, amount_style)],
    ]
    summary = Table(summary_rows, colWidths=[5.3 * inch, 1.45 * inch])
    summary.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, _COLORS["rule"]),
        ("LINEBELOW", (0, -2), (-1, -2), 1, _COLORS["rule"]),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TEXTCOLOR", (1, 3), (1, 3), _COLORS["danger"] if invoice.is_void else _COLORS["ink"]),
    ]))
    story.append(KeepTogether([summary, Spacer(1, 8), _paragraph("Thank you for your business.", small)]))

    def footer(canvas, document) -> None:
        canvas.saveState()
        canvas.setStrokeColor(_COLORS["rule"])
        canvas.setLineWidth(0.5)
        canvas.line(document.leftMargin, 0.48 * inch, letter[0] - document.rightMargin, 0.48 * inch)
        canvas.setFont(_FONT_NAME, 7)
        canvas.setFillColor(_COLORS["muted"])
        canvas.drawString(document.leftMargin, 0.31 * inch, f"Please reference {_safe_text(invoice.invoice_number)} when remitting payment.")
        canvas.drawRightString(letter[0] - document.rightMargin, 0.31 * inch, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _date_terms(issue_date: date, due_date: date) -> str:
    days = (due_date - issue_date).days
    return "Due on issue date" if days == 0 else f"Net {days} days"
