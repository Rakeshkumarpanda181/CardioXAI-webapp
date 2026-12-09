"""One-page PDF report for a prediction (English)."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from cvdxai.explain import patient_text
from cvdxai.features import BY_NAME, FEATURE_NAMES

INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
LINE = colors.HexColor("#DDE3EA")
BRAND = colors.HexColor("#0B5C8C")


def _fix(v):
    """Helvetica lacks the superscript two."""
    return v.replace("²", "2") if isinstance(v, str) else v


def _table(rows, widths, header=True):
    t = Table([[_fix(c) for c in r] for r in rows], colWidths=widths)
    style = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style += [("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("TEXTCOLOR", (0, 0), (-1, 0), MUTED)]
    t.setStyle(TableStyle(style))
    return t


def build_pdf(p, manifest: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"CardioXAI report #{p.id}", author="CardioXAI")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=16, textColor=BRAND, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11, textColor=INK, spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12, textColor=INK)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10, textColor=MUTED)
    u = p.uncertainty
    story = [
        Paragraph("CardioXAI · Early heart disease screening report", h1),
        Paragraph(f"Prediction #{p.id} · {p.created_at:%d %b %Y %H:%M} UTC · model {p.model_version} · "
                  f"clinician: {p.doctor.name}", small),
        Spacer(1, 6),
        Paragraph(f"<b>Estimated risk of coronary heart disease or MI: {p.risk * 100:.1f}% ({p.band})</b>", body),
        Paragraph(f"Screening threshold {p.threshold * 100:.1f}%. Among {u['neighbours']} validation patients with "
                  f"similar predicted risk, {u['observed_rate'] * 100:.1f}% had the disease (90% interval "
                  f"{u['interval_low'] * 100:.1f}–{u['interval_high'] * 100:.1f}%). Model confidence: {u['confidence']}.",
                  body),
        Paragraph(f"<b>Suggested next step:</b> {p.action}", body),
    ]
    if u.get("unusual_inputs"):
        story.append(Paragraph("Unusual inputs (outside 1st–99th percentile of training data): "
                               + ", ".join(u["unusual_inputs"]), body))

    story.append(Paragraph("Answers entered", h2))
    rows = [["Question", "Answer", "Question", "Answer"]]
    items = [(BY_NAME[n].label, BY_NAME[n].option_label(p.inputs[n])) for n in FEATURE_NAMES]
    for i in range(0, len(items), 2):
        a = items[i]
        b = items[i + 1] if i + 1 < len(items) else ("", "")
        rows.append([Paragraph(a[0], small), a[1], Paragraph(b[0], small), b[1]])
    story.append(_table(rows, [52 * mm, 37 * mm, 52 * mm, 37 * mm]))

    story.append(Paragraph("Which model the system trusted (attention weights)", h2))
    rows = [["Model", "Weight", "Model's own risk"]] + [
        [w["label"], f"{w['weight']:.3f}", f"{w['probability'] * 100:.1f}%"] for w in p.attention["weights"]]
    story.append(_table(rows, [70 * mm, 30 * mm, 40 * mm]))

    if p.explanation_status == "done":
        ex = p.explanation
        story.append(Paragraph("Main factors (SHAP, log-odds vs an average adult)", h2))
        rows = [["Factor", "Patient's value", "Effect"]] + [
            [f["label"], f["value"], f"{f['contribution']:+.2f} ({'raises' if f['contribution'] > 0 else 'lowers'} risk)"]
            for f in ex["factors"][:6]]
        story.append(_table(rows, [80 * mm, 45 * mm, 50 * mm]))
        r = ex["reliability"]
        story.append(Paragraph(f"Explanation reliability: {r['level']} – {r['overlap']} of the top {r['top_k']} "
                               "factors agree between SHAP and LIME.", small))

    if p.counterfactual_status == "done" and p.counterfactuals:
        story.append(Paragraph("What could lower the risk (DiCE counterfactuals)", h2))
        rows = [["Factor set", "Changes", "New risk"]]
        for s in p.counterfactuals["sets"]:
            for c in s["counterfactuals"][:2]:
                ch = _fix("; ".join(f"{x['label']}: {x['from']} → {x['to']}" for x in c["changes"]))
                rows.append([s["set"], Paragraph(ch, small), f"{c['risk_after'] * 100:.1f}%"])
            if not s["counterfactuals"]:
                rows.append([s["set"], Paragraph(s.get("note", "None found"), small), "—"])
        story.append(_table(rows, [28 * mm, 122 * mm, 25 * mm]))
        story.append(Paragraph("Counterfactuals are not causal. Use them as discussion points, not treatment targets.",
                               small))
        best = p.counterfactuals.get("best")
    else:
        best = None

    if p.explanation_status == "done":
        story.append(Paragraph("Explanation for the patient", h2))
        story.append(Paragraph(_fix(patient_text("en", p.risk, p.band, p.explanation["factors"], best)), body))

    story += [Spacer(1, 10), Paragraph(
        "Decision support, not diagnosis. The model was trained on US self-reported survey data (BRFSS 2024) "
        "without blood pressure or cholesterol and detects existing disease rather than predicting future events. "
        "The treating clinician makes the final decision.", small)]
    doc.build(story)
    return buf.getvalue()
