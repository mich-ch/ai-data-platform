"""Turn the policy texts (ai/policies/*.md) into PDF files (ai/docs/*.pdf).

    python -m ai.make_policy_pdfs

Why PDFs? Real policies arrive as PDFs. Snowflake reads them with AI_PARSE_DOCUMENT (Day 9, C5).
"""
from pathlib import Path

from fpdf import FPDF

# 1) Folders: the texts you write, and where the PDFs go
HERE = Path(__file__).resolve().parent
SOURCE = HERE / "policies"
TARGET = HERE / "docs"


def to_pdf(md_file: Path, pdf_file: Path) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)  # start a new page automatically
    pdf.add_page()
    # 2) Read the text line by line: "# " = title, "## " = section heading, other lines = normal text
    for line in md_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 18)
            pdf.multi_cell(0, 10, line[2:], new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        elif line.startswith("## "):
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 8, line[3:], new_x="LMARGIN", new_y="NEXT")
        elif line.strip():
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
    # 3) Save the PDF
    pdf.output(str(pdf_file))


if __name__ == "__main__":
    TARGET.mkdir(exist_ok=True)
    for md in sorted(SOURCE.glob("*.md")):
        out = TARGET / (md.stem + ".pdf")
        to_pdf(md, out)
        print(f"Wrote {out.relative_to(HERE.parent)}")