import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parents[3]
PACKETS_DIR = BASE_DIR / "generated_packets"


def _clean_markdown_to_plain(md_text: str) -> str:
    """Strips markdown syntax into clean plain text for plain-text form fields and .txt exports."""
    if not md_text:
        return ""
    text = re.sub(r"^#{1,6}\s*", "", md_text, flags=re.MULTILINE)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"^---+\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ============================================================================
# Zero-Dependency Typographic PDF 1.4 Renderer (Helvetica + WinAnsiEncoding)
# ============================================================================

_NARROW_CHARS = set("iIl1|.,:;'!jft()[]{} /\\`")
_SEMI_NARROW_CHARS = set("r-\"sJczvxyk*?•")
_WIDE_CHARS = set("wABDGHKNOPQRSTUVXYZ&@+=")
_EXTRA_WIDE_CHARS = set("mMW%—")


def _char_width_em(ch: str, font_key: str = "F1") -> float:
    """Approximate Adobe Helvetica proportional character width in em units."""
    if ch == " ":
        w = 0.278
    elif ch in _NARROW_CHARS:
        w = 0.285
    elif ch in _SEMI_NARROW_CHARS:
        w = 0.480
    elif ch in _EXTRA_WIDE_CHARS:
        w = 0.890
    elif ch in _WIDE_CHARS:
        w = 0.695
    else:
        w = 0.560
    if font_key == "F2":  # Helvetica-Bold is ~6% wider
        w *= 1.06
    return w


def _measure_text_pt(text: str, font_size: float, font_key: str = "F1") -> float:
    return sum(_char_width_em(ch, font_key) for ch in text) * font_size


def _encode_winansi_pdf_literal(text: str) -> str:
    """
    Encodes a Unicode string into a PDF 1.4 literal string content using WinAnsiEncoding (cp1252).
    Preserves typographic en-dash (–), em-dash (—), bullet (•), and curly quotes via octal escapes
    and safely normalizes any unsupported Unicode symbols without emitting '?'.
    """
    if not text:
        return ""
    out_chars: List[str] = []
    for ch in text:
        try:
            b_seq = ch.encode("cp1252")
        except UnicodeEncodeError:
            norm = unicodedata.normalize("NFKD", ch).encode("ascii", errors="ignore").decode("ascii")
            b_seq = (norm or "-").encode("cp1252", errors="ignore")
        for b in b_seq:
            if b == 0x5C:  # \
                out_chars.append("\\\\")
            elif b == 0x28:  # (
                out_chars.append("\\(")
            elif b == 0x29:  # )
                out_chars.append("\\)")
            elif 32 <= b <= 126:
                out_chars.append(chr(b))
            elif b >= 128:
                out_chars.append(f"\\{b:03o}")
    return "".join(out_chars)


def _parse_inline_spans(text: str, default_font: str = "F1") -> List[Tuple[str, str]]:
    """
    Splits a line into `(font_key, text)` spans supporting `**bold**`, `*italic*`, `` `code` ``,
    and `[label](url)` markdown inline formatting.
    """
    clean = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    clean = re.sub(r"`([^`]+)`", r"\1", clean)
    tokens = re.split(r"(\*\*[^*]+\*\*|\*[^*\n]+\*)", clean)
    spans: List[Tuple[str, str]] = []
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            spans.append(("F2", tok[2:-2]))
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            spans.append(("F3", tok[1:-1]))
        else:
            spans.append((default_font, tok))
    return spans or [(default_font, clean)]


def _wrap_spans(
    spans: List[Tuple[str, str]],
    font_size: float,
    max_width_pt: float,
) -> List[List[Tuple[str, str]]]:
    """Word-wraps inline rich-text `(font_key, text)` spans within `max_width_pt`."""
    words: List[Tuple[str, str]] = []
    for f_key, txt in spans:
        parts = re.split(r"(\s+)", txt)
        for p in parts:
            if p:
                words.append((f_key, p))

    lines: List[List[Tuple[str, str]]] = []
    cur_line: List[Tuple[str, str]] = []
    cur_w = 0.0

    for f_key, token in words:
        if token.isspace():
            if not cur_line:
                continue
            space_w = _measure_text_pt(" ", font_size, f_key)
            if cur_w + space_w <= max_width_pt:
                cur_line.append((f_key, " "))
                cur_w += space_w
            continue

        tok_w = _measure_text_pt(token, font_size, f_key)
        if cur_line and (cur_w + tok_w > max_width_pt):
            # Trim trailing space on completed line
            if cur_line and cur_line[-1][1] == " ":
                cur_line.pop()
            lines.append(cur_line)
            cur_line = [(f_key, token)]
            cur_w = tok_w
        else:
            cur_line.append((f_key, token))
            cur_w += tok_w

    if cur_line:
        if cur_line[-1][1] == " ":
            cur_line.pop()
        if cur_line:
            lines.append(cur_line)

    return lines or [[("F1", "")]]


def _compact_contact_urls(line: str) -> str:
    """Shortens `https://www.linkedin.com/...` -> `linkedin.com/...` on compact header contact bars."""
    return re.sub(r"https?://(?:www\.)?", "", line)


def _parse_markdown_blocks(markdown_text: str, is_cover_letter: bool = False) -> List[Dict[str, Any]]:
    """Parses structured Markdown into semantic typographic blocks for layout."""
    blocks: List[Dict[str, Any]] = []
    raw_lines = (markdown_text or "").splitlines()
    seen_h1 = False
    just_saw_h1 = False
    just_saw_headline = False

    for raw in raw_lines:
        ln = raw.strip()
        if not ln:
            blocks.append({"kind": "spacer", "pts": 5.0 if is_cover_letter else 2.5})
            just_saw_h1 = False
            just_saw_headline = False
            continue

        if re.match(r"^---+\s*$", ln):
            continue

        if ln.startswith("# "):
            seen_h1 = True
            just_saw_h1 = True
            just_saw_headline = False
            blocks.append({"kind": "h1", "text": ln[2:].strip().strip("*")})
            continue

        if just_saw_h1 and ln.startswith("**") and ln.endswith("**") and "|" not in ln:
            just_saw_h1 = False
            just_saw_headline = True
            blocks.append({"kind": "headline", "text": ln.strip("*").strip()})
            continue

        if (just_saw_h1 or just_saw_headline) and ("|" in ln or "@" in ln):
            just_saw_h1 = False
            just_saw_headline = False
            blocks.append({"kind": "contact", "text": _compact_contact_urls(ln)})
            continue

        just_saw_h1 = False
        just_saw_headline = False

        if ln.startswith("## "):
            blocks.append({"kind": "h2", "text": ln[3:].strip().strip("*")})
            continue

        if ln.startswith("### "):
            hdr = ln[4:].strip()
            blocks.append({"kind": "h3", "text": hdr})
            continue

        # Italicized role/date subheader line: `*Product Service Technician | November 2025 – Present*`
        if ln.startswith("*") and ln.endswith("*") and not ln.startswith("**") and "|" in ln:
            blocks.append({"kind": "role_sub", "text": ln.strip("*").strip()})
            continue

        if re.match(r"^[-•*]\s+", ln):
            b_txt = re.sub(r"^[-•*]\s+", "", ln).strip()
            blocks.append({"kind": "bullet", "text": b_txt})
            continue

        blocks.append({"kind": "para", "text": ln, "seen_h1": seen_h1})

    return blocks


def _layout_pdf_operations(
    blocks: List[Dict[str, Any]],
    scale: float = 1.0,
    is_cover_letter: bool = False,
) -> List[List[str]]:
    """
    Converts semantic blocks into per-page PDF drawing command lists.
    Coordinates: US Letter 612 x 792 pt.
    """
    page_w = 612.0
    page_h = 792.0
    margin_x = 46.0
    margin_top = 40.0 * scale + 6.0
    margin_bottom = 36.0 * scale + 6.0
    content_w = page_w - 2 * margin_x
    right_x = page_w - margin_x

    base_size = (10.0 if is_cover_letter else 9.2) * max(0.88, min(1.0, scale ** 0.45))
    base_lead = base_size * (1.38 if is_cover_letter else 1.27) * max(0.86, scale)

    pages: List[List[str]] = [[]]
    y = page_h - margin_top

    def _new_page() -> None:
        nonlocal y
        pages.append([])
        y = page_h - margin_top

    def _ensure_space(needed_pt: float) -> None:
        nonlocal y
        if y - needed_pt < margin_bottom:
            _new_page()

    def _draw_spans_line(x_start: float, y_pos: float, line_spans: List[Tuple[str, str]], f_size: float, rgb: Tuple[float, float, float] = (0.11, 0.13, 0.16)) -> None:
        cmds = [f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg", "BT", f"{x_start:.2f} {y_pos:.2f} Td"]
        for f_key, seg in line_spans:
            if not seg:
                continue
            enc = _encode_winansi_pdf_literal(seg)
            cmds.append(f"/{f_key} {f_size:.2f} Tf ({enc}) Tj")
        cmds.append("ET")
        pages[-1].append(" ".join(cmds))

    def _draw_right_aligned(y_pos: float, txt: str, f_key: str, f_size: float, rgb: Tuple[float, float, float] = (0.28, 0.32, 0.38)) -> float:
        w = _measure_text_pt(txt, f_size, f_key)
        x_pos = max(margin_x + 180.0, right_x - w)
        enc = _encode_winansi_pdf_literal(txt)
        pages[-1].append(
            f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg BT /{f_key} {f_size:.2f} Tf {x_pos:.2f} {y_pos:.2f} Td ({enc}) Tj ET"
        )
        return w

    prev_kind = ""
    for blk in blocks:
        kind = blk["kind"]

        if kind == "spacer":
            if prev_kind not in ("", "spacer", "h1", "headline", "contact", "h2"):
                y -= blk["pts"] * scale
            prev_kind = kind
            continue

        if kind == "h1":
            h1_size = 17.5 * max(0.90, scale ** 0.3)
            _ensure_space(h1_size + 14.0)
            y -= h1_size * 0.75
            _draw_spans_line(margin_x, y, [("F2", blk["text"])], h1_size, rgb=(0.07, 0.12, 0.21))
            y -= 4.5 * scale
            prev_kind = kind
            continue

        if kind == "headline":
            hl_size = 10.4 * max(0.90, scale ** 0.3)
            y -= hl_size
            _draw_spans_line(margin_x, y, [("F2", blk["text"])], hl_size, rgb=(0.16, 0.30, 0.47))
            y -= 3.0 * scale
            prev_kind = kind
            continue

        if kind == "contact":
            c_size = 8.4 * max(0.90, scale ** 0.3)
            wrapped = _wrap_spans([("F1", blk["text"])], c_size, content_w)
            for w_line in wrapped:
                y -= c_size * 1.25
                _draw_spans_line(margin_x, y, w_line, c_size, rgb=(0.27, 0.31, 0.37))
            # Crisp accent divider under header block
            rule_y = y - 5.5 * scale
            pages[-1].append(f"0.85 w 0.16 0.30 0.47 RG {margin_x:.2f} {rule_y:.2f} m {right_x:.2f} {rule_y:.2f} l S")
            y = rule_y - (8.0 if is_cover_letter else 4.0) * scale
            prev_kind = kind
            continue

        if kind == "h2":
            h2_size = 9.8 * max(0.90, scale ** 0.3)
            if prev_kind not in ("", "contact"):
                y -= 6.5 * scale
            # Keep section header + at least 2 lines together on same page
            _ensure_space(h2_size + base_lead * 2.4 + 10.0)
            y -= h2_size
            _draw_spans_line(margin_x, y, [("F2", blk["text"].upper())], h2_size, rgb=(0.08, 0.16, 0.28))
            rule_y = y - 3.2 * scale
            pages[-1].append(f"0.55 w 0.74 0.78 0.84 RG {margin_x:.2f} {rule_y:.2f} m {right_x:.2f} {rule_y:.2f} l S")
            y = rule_y - 3.0 * scale
            prev_kind = kind
            continue

        if kind == "h3":
            h3_size = base_size * 1.04
            if prev_kind not in ("h2", ""):
                y -= 4.2 * scale
            _ensure_space(h3_size + base_lead * 1.8)
            raw_hdr = blk["text"]

            # Case A: `Company | Location` -> bold left, clean right-aligned location
            if "|" in raw_hdr and "(" not in raw_hdr:
                left_part, right_part = [p.strip() for p in raw_hdr.split("|", 1)]
                y -= h3_size * 1.12
                right_w = _draw_right_aligned(y, right_part, "F1", base_size * 0.96, rgb=(0.28, 0.32, 0.38))
                left_wrapped = _wrap_spans([("F2", left_part)], h3_size, content_w - right_w - 14.0)
                _draw_spans_line(margin_x, y, left_wrapped[0], h3_size, rgb=(0.09, 0.12, 0.17))
            # Case B: `Project Name — Subtitle (Tech Stack)` -> Bold project title + italic tech stack
            elif raw_hdr.endswith(")") and "(" in raw_hdr:
                paren_idx = raw_hdr.rfind("(")
                proj_title = raw_hdr[:paren_idx].strip()
                tech_stack = raw_hdr[paren_idx:].strip()
                spans = [("F2", proj_title + "  "), ("F3", tech_stack)]
                wrapped = _wrap_spans(spans, h3_size * 0.98, content_w)
                for idx_l, w_line in enumerate(wrapped):
                    y -= h3_size * (1.14 if idx_l == 0 else 1.18)
                    _ensure_space(base_lead)
                    _draw_spans_line(margin_x, y, w_line, h3_size * 0.98, rgb=(0.09, 0.12, 0.17))
            else:
                wrapped = _wrap_spans(_parse_inline_spans(raw_hdr, default_font="F2"), h3_size, content_w)
                for w_line in wrapped:
                    y -= h3_size * 1.15
                    _ensure_space(base_lead)
                    _draw_spans_line(margin_x, y, w_line, h3_size, rgb=(0.09, 0.12, 0.17))

            y -= 1.2 * scale
            prev_kind = kind
            continue

        if kind == "role_sub":
            sub_size = base_size * 0.98
            raw_sub = blk["text"]
            y -= sub_size * 1.18
            if "|" in raw_sub:
                role_left, date_right = [p.strip() for p in raw_sub.split("|", 1)]
                _draw_right_aligned(y, date_right, "F3", sub_size * 0.96, rgb=(0.26, 0.30, 0.36))
                _draw_spans_line(margin_x, y, [("F3", role_left)], sub_size, rgb=(0.16, 0.20, 0.26))
            else:
                _draw_spans_line(margin_x, y, [("F3", raw_sub)], sub_size, rgb=(0.16, 0.20, 0.26))
            y -= 1.2 * scale
            prev_kind = kind
            continue

        if kind == "bullet":
            bullet_x = margin_x + 4.0
            text_x = margin_x + 13.5
            avail_w = right_x - text_x
            spans = _parse_inline_spans(blk["text"], default_font="F1")
            wrapped = _wrap_spans(spans, base_size, avail_w)
            _ensure_space(base_lead * min(len(wrapped), 2))
            for idx_l, w_line in enumerate(wrapped):
                _ensure_space(base_lead)
                y -= base_lead
                if idx_l == 0:
                    _draw_spans_line(bullet_x, y, [("F2", "•")], base_size, rgb=(0.16, 0.30, 0.47))
                _draw_spans_line(text_x, y, w_line, base_size, rgb=(0.12, 0.14, 0.18))
            y -= 1.0 * scale
            prev_kind = kind
            continue

        if kind == "para":
            spans = _parse_inline_spans(blk["text"], default_font="F1")
            wrapped = _wrap_spans(spans, base_size, content_w)
            for w_line in wrapped:
                _ensure_space(base_lead)
                y -= base_lead
                _draw_spans_line(margin_x, y, w_line, base_size, rgb=(0.12, 0.14, 0.18))
            y -= (3.0 if is_cover_letter else 1.2) * scale
            prev_kind = kind

    return [p for p in pages if p] or [[]]


def render_text_to_minimal_pdf(title: str, markdown_text: str) -> bytes:
    """
    Renders Markdown into an executive-grade, ATS-parseable PDF 1.4 document using standard
    Type1 Helvetica / Helvetica-Bold / Helvetica-Oblique with WinAnsiEncoding (zero external dependencies).
    Automatically fits 1-page resumes cleanly without orphan overflow lines.
    """
    is_cover = "cover" in (title or "").lower() or "dear hiring" in (markdown_text or "").lower()
    blocks = _parse_markdown_blocks(markdown_text or "", is_cover_letter=is_cover)

    # First pass at 1.0 scale; if a resume spills slightly onto page 2, tighten spacing cleanly to fit 1 page
    pages_cmds = _layout_pdf_operations(blocks, scale=1.0, is_cover_letter=is_cover)
    if len(pages_cmds) == 2 and not is_cover:
        for trial_scale in (0.94, 0.89, 0.85):
            candidate_pages = _layout_pdf_operations(blocks, scale=trial_scale, is_cover_letter=False)
            if len(candidate_pages) == 1:
                pages_cmds = candidate_pages
                break

    objects: List[bytes] = []

    # Object 1: Catalog
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    # Object 2: Pages dictionary
    num_pages = len(pages_cmds)
    first_page_obj_id = 6
    page_kids = " ".join(f"{first_page_obj_id + i * 2} 0 R" for i in range(num_pages))
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{page_kids}] /Count {num_pages} >>\nendobj\n".encode("ascii")
    )

    # Objects 3, 4, 5: Helvetica Regular, Bold, Oblique with WinAnsiEncoding
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n"
    )
    objects.append(
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>\nendobj\n"
    )
    objects.append(
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>\nendobj\n"
    )

    for idx, p_cmds in enumerate(pages_cmds):
        page_obj_id = first_page_obj_id + idx * 2
        content_obj_id = page_obj_id + 1
        stream_bytes = "\n".join(p_cmds).encode("ascii")

        page_obj = (
            f"{page_obj_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
            f"/Contents {content_obj_id} 0 R >>\n"
            f"endobj\n"
        ).encode("ascii")
        content_obj = (
            f"{content_obj_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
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
