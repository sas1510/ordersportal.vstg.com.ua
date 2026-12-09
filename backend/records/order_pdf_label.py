from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas


def add_order_pdf_label(content, label):
    """Add a header above the first page while preserving the original content."""
    reader = PdfReader(BytesIO(content))
    if not reader.pages:
        return content

    writer = PdfWriter(clone_from=reader)
    page = writer.pages[0]
    if page.rotation:
        page.transfer_rotation_to_content()
    left, bottom, right, top = map(float, page.cropbox)
    height = 25
    overlay = BytesIO()
    header = canvas.Canvas(overlay, pagesize=(right - left, height))
    header.setFont("Helvetica-Bold", 11)
    header.drawString(12, 8, label)
    header.save()
    overlay.seek(0)
    page.merge_translated_page(PdfReader(overlay).pages[0], left, top, expand=True)
    page.cropbox.upper_right = (right, top + height)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
