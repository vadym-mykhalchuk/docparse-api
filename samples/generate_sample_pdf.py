"""Generate a realistic synthetic PDF invoice for demos and upload tests."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUTPUT = Path(__file__).with_name("sample_invoice.pdf")

LINES = [
    "INVOICE",
    "Invoice No: INV-2026-0891",
    "Issue Date: 2026-12-12",
    "Due Date: 2026-12-26",
    "Vendor: Carpathian Software Lab",
    "Bill To: Dnipro Fleet Operations",
    "",
    "Workflow Automation Audit | 1 | 300.00 | 300.00",
    "Playwright Smoke Suite | 2 | 220.00 | 440.00",
    "Subtotal: $740.00",
    "Tax (0%): $0.00",
    "Total Due: $740.00",
]


def main() -> None:
    pdf = canvas.Canvas(str(OUTPUT), pagesize=A4)
    pdf.setFont("Helvetica", 12)
    y = 780
    for idx, line in enumerate(LINES):
        if idx == 0:
            pdf.setFont("Helvetica-Bold", 18)
        elif idx == 1:
            pdf.setFont("Helvetica", 12)
        pdf.drawString(60, y, line)
        y -= 24
    pdf.save()
    print(f"Generated {OUTPUT}")


if __name__ == "__main__":
    main()
