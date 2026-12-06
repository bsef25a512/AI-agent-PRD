"""Module 6: PDF / DOCX / TXT generation for the 4 downloadable outputs."""
import io, re
from xml.sax.saxutils import escape
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer

def md_blocks(md):
    out, tbl = [], []
    def flush():
        nonlocal tbl
        rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in tbl if not re.match(r"^\|?[\s:\-|]+\|?$", l)]
        if rows: out.append(("t", rows[0], [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]))
        tbl = []
    for l in md.splitlines():
        if l.strip().startswith("|"): tbl.append(l); continue
        flush()
        m = re.match(r"^(#{1,3})\s+(.*)", l)
        if m: out.append(("h", len(m.group(1)), m.group(2)))
        elif l.strip(): out.append(("p", re.sub(r"[*`]", "", l.strip())))
    flush(); return out

def content(kind, r):
    s, sp = r["scores"], r["scores"]["specification"]
    if kind == "prd":
        return "Corrected PRD", md_blocks(r["prd_markdown"])
    if kind == "tests":
        return "Requirements Test Cases", [("p", r["disclaimer"]), ("t", ["Test Case ID", "Requirement ID", "Test Scenario", "Preconditions", "Test Input", "Expected Result", "Status"],
            [[t.get(k, "") for k in ("id", "requirement_id", "scenario", "preconditions", "input", "expected", "status")] for t in r["tests"]])]
    if kind == "trace":
        return "Requirements Traceability Matrix", [("t", ["Original Req ID", "Identified Issue", "Corrected Req ID", "Related Test Case IDs", "Validation Status"],
            [[x.get("original_id", ""), x.get("issue", ""), x.get("corrected_id", ""), ", ".join(x.get("tests", [])), x.get("status", "")] for x in r["traceability"]])]
    b = [("h", 1, "Summary"), ("p", f"Domain: {r['project']['domain']}. {r['project']['summary']}"),
         ("p", f"Overall quality score: {s['overall']}/10 across {s['total']} requirements (requirement average {s['requirements_avg']}, specification average {s['specification_avg']})."),
         ("p", "Specification characteristics: " + ", ".join(f"{k} {v}/10" for k, v in sp.items())), ("p", "Scoring method: " + s["method"]),
         ("h", 1, "Requirement Quality"), ("t", ["ID", "Requirement", "Score", "Status"], [[q["id"], q["text"], str(q["score"]), q["status"]] for q in r["requirements"]]),
         ("h", 1, "Identified Issues"), ("t", ["Issue", "Req", "Category", "Severity", "Explanation", "Corrected requirement"],
            [[i["id"], i["requirement_id"], i["category"], i["severity"], i["explanation"], i.get("corrected_text", "")] for i in r["issues"]]),
         ("h", 1, "Open Questions")] + [("p", "- " + q) for q in r["questions"]] + [("h", 1, "Assumptions")] + [("p", "- " + q) for q in r["assumptions"]] + \
        [("h", 1, "Second Validation Pass"), ("p", ("PASSED. " if r["validation"].get("passed") else "ISSUES FOUND. ") + r["validation"].get("summary", ""))] + \
        [("p", f"- {i.get('requirement_id','')}: {i.get('explanation','')}") for i in r["validation"].get("new_issues", [])]
    return "PRD Analysis Report", b

def to_txt(title, blocks):
    L = [title.upper(), "=" * len(title), ""]
    for b in blocks:
        if b[0] == "h": L += ["", b[2].upper()]
        elif b[0] == "p": L.append(b[1])
        else: L += [" | ".join(b[1])] + [" | ".join(x) for x in b[2]] + [""]
    return "\n".join(L).encode()

def _fld(run, instr):
    for t in ("begin", None, "end"):
        if t: e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t)
        else: e = OxmlElement("w:instrText"); e.text = instr
        run._r.append(e)

def to_docx(title, blocks):
    d = Document(); d.add_heading(title, 0)
    for b in blocks:
        if b[0] == "h": d.add_heading(b[2], min(b[1], 3))
        elif b[0] == "p": d.add_paragraph(b[1])
        else:
            t = d.add_table(rows=1, cols=len(b[1])); t.style = "Table Grid"
            for c, h in zip(t.rows[0].cells, b[1]): c.text = h; c.paragraphs[0].runs[0].bold = True
            for row in b[2]:
                for c, v in zip(t.add_row().cells, row): c.text = str(v)
    f = d.sections[0].footer.paragraphs[0]; f.alignment = 1; f.add_run("Page "); _fld(f.add_run(), "PAGE")
    buf = io.BytesIO(); d.save(buf); return buf.getvalue()

def to_pdf(title, blocks, wide):
    ss, buf = getSampleStyleSheet(), io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if wide else A4, leftMargin=30, rightMargin=30, topMargin=36, bottomMargin=36)
    small = ss["BodyText"].clone("s", fontSize=7, leading=9)
    st = [Paragraph(escape(title), ss["Title"])]
    for b in blocks:
        if b[0] == "h": st.append(Paragraph(escape(b[2]), ss[f"Heading{min(b[1], 3)}"]))
        elif b[0] == "p": st.append(Paragraph(escape(b[1]), ss["BodyText"]))
        else:
            data = [[Paragraph(f"<b>{escape(h)}</b>", small) for h in b[1]]] + [[Paragraph(escape(str(v)), small) for v in r] for r in b[2]]
            t = Table(data, repeatRows=1); t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            st += [t, Spacer(1, 8)]
    pg = lambda c, d: (c.setFont("Helvetica", 8), c.drawCentredString(c._pagesize[0] / 2, 18, f"Page {d.page}"))
    doc.build(st, onFirstPage=pg, onLaterPages=pg); return buf.getvalue()

MIME = {"pdf": "application/pdf", "txt": "text/plain", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
def build(kind, fmt, result):
    title, blocks = content(kind, result)
    if fmt == "txt": return to_txt(title, blocks), MIME[fmt]
    if fmt == "docx": return to_docx(title, blocks), MIME[fmt]
    if fmt == "pdf": return to_pdf(title, blocks, kind in ("tests", "trace")), MIME[fmt]
    raise ValueError("Unsupported format")
