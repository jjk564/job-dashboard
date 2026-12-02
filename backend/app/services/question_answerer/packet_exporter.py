import re
from pathlib import Path
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parents[3]
PACKETS_DIR = BASE_DIR / "generated_packets"


def _clean_markdown_to_plain(md_text: str) -> str:
    """Strips markdown syntax into clean plain text for PDF rendering and plain-text form fields."""
    if not md_text:
        return ""
    text = re.sub(r"^#{1,6}\s*", "", md_text, flags=re.MULTILINE)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^---+\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def render_text_to_minimal_pdf(title: str, markdown_text: str) -> bytes:
    """
    Renders markdown/plain text into a valid, standard single-or-multi-line PDF 1.4 document
    using built-in Helvetica font with zero external binary dependencies.
    """
    plain = _clean_markdown_to_plain(markdown_text)
    raw_lines = plain.splitlines()
    wrapped_lines: List[str] = []
    for line in raw_lines:
        line_ascii = line.encode("latin-1", errors="replace").decode("latin-1")
        if len(line_ascii) <= 88:
            wrapped_lines.append(line_ascii)
        else:
            words = line_ascii.split(" ")
            curr = ""
            for w in words:
                if len(curr) + len(w) + 1 <= 88:
                    curr = f"{curr} {w}".strip()
                else:
                    if curr:
                        wrapped_lines.append(curr)
                    curr = w
            if curr:
                wrapped_lines.append(curr)

    # Fit up to 52 lines per page
    lines_per_page = 52
    pages_lines = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    def _esc_pdf(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: List[bytes] = []

    # Object 1: Catalog
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    # Object 2: Pages placeholder (filled after creating page objects)
    num_pages = len(pages_lines)
    first_page_obj_id = 4
    page_kids = " ".join(f"{first_page_obj_id + i * 2} 0 R" for i in range(num_pages))
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{page_kids}] /Count {num_pages} >>\nendobj\n".encode("latin-1")
    )

    # Object 3: Font
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    for idx, p_lines in enumerate(pages_lines):
        page_obj_id = first_page_obj_id + idx * 2
        content_obj_id = page_obj_id + 1

        stream_cmds = ["BT", "/F1 10 Tf", "50 750 Td", "13 TL"]
        for line in p_lines:
            stream_cmds.append(f"({_esc_pdf(line)}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{page_obj_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>\n"
            f"endobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{content_obj_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    # Assemble PDF with xref table
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def export_application_files(
    job_id: int,
    company: str,
    job_title: str,
    resume_markdown: str,
    cover_letter_markdown: str,
    candidate_name: Optional[str] = "Justin Kilpatrick",
) -> Dict[str, str]:
    """
    Writes tailored resume and cover letter files (.pdf, .md, .txt) to disk under
    backend/generated_packets/job_{job_id}/ with professional candidate naming
    (e.g., Justin_Kilpatrick_Resume.pdf) and backwards-compatible legacy aliases.
    """
    safe_company = re.sub(r"[^a-zA-Z0-9_-]+", "_", (company or "Company").strip())[:30].strip("_") or "Company"
    job_dir = PACKETS_DIR / f"job_{job_id}_{safe_company}"
    job_dir.mkdir(parents=True, exist_ok=True)

    raw_name = (candidate_name or "Justin Kilpatrick").strip()
    safe_name = re.sub(r"[^\w\s-]", "", raw_name).strip()
    name_slug = "_".join(safe_name.split()) if safe_name else "Justin_Kilpatrick"

    primary_resume_pdf = job_dir / f"{name_slug}_Resume.pdf"
    primary_resume_md = job_dir / f"{name_slug}_Resume.md"
    primary_resume_txt = job_dir / f"{name_slug}_Resume.txt"

    primary_cover_pdf = job_dir / f"{name_slug}_Cover_Letter.pdf"
    primary_cover_md = job_dir / f"{name_slug}_Cover_Letter.md"
    primary_cover_txt = job_dir / f"{name_slug}_Cover_Letter.txt"

    legacy_resume_pdf = job_dir / "Tailored_Resume.pdf"
    legacy_resume_md = job_dir / "Tailored_Resume.md"
    legacy_resume_txt = job_dir / "Tailored_Resume.txt"

    legacy_cover_pdf = job_dir / "Tailored_Cover_Letter.pdf"
    legacy_cover_md = job_dir / "Tailored_Cover_Letter.md"
    legacy_cover_txt = job_dir / "Tailored_Cover_Letter.txt"

    resume_txt_content = _clean_markdown_to_plain(resume_markdown or "")
    resume_pdf_bytes = render_text_to_minimal_pdf(f"Resume - {job_title}", resume_markdown or "")

    cover_txt_content = _clean_markdown_to_plain(cover_letter_markdown or "")
    cover_pdf_bytes = render_text_to_minimal_pdf(f"Cover Letter - {company}", cover_letter_markdown or "")

    primary_md = resume_markdown or ""
    primary_resume_md.write_text(primary_md, encoding="utf-8")
    primary_resume_txt.write_text(resume_txt_content, encoding="utf-8")
    primary_resume_pdf.write_bytes(resume_pdf_bytes)

    primary_cover_md.write_text(cover_letter_markdown or "", encoding="utf-8")
    primary_cover_txt.write_text(cover_txt_content, encoding="utf-8")
    primary_cover_pdf.write_bytes(cover_pdf_bytes)

    # Legacy aliases so existing references or tests never fail
    legacy_resume_md.write_text(primary_md, encoding="utf-8")
    legacy_resume_txt.write_text(resume_txt_content, encoding="utf-8")
    legacy_resume_pdf.write_bytes(resume_pdf_bytes)

    legacy_cover_md.write_text(cover_letter_markdown or "", encoding="utf-8")
    legacy_cover_txt.write_text(cover_txt_content, encoding="utf-8")
    legacy_cover_pdf.write_bytes(cover_pdf_bytes)

    return {
        "directory": str(job_dir),
        "resume_pdf": str(primary_resume_pdf),
        "resume_md": str(primary_resume_md),
        "resume_txt": str(primary_resume_txt),
        "cover_letter_pdf": str(primary_cover_pdf),
        "cover_letter_md": str(primary_cover_md),
        "cover_letter_txt": str(primary_cover_txt),
        "legacy_resume_pdf": str(legacy_resume_pdf),
        "legacy_cover_letter_pdf": str(legacy_cover_pdf),
    }
