"""Build the public English CV from the same records as the website.

No separate job or product list is maintained here. PDF generation is part of
the atomic site build, so a failed export cannot replace the last good website.

Sources: data/experience.yaml (roles, summaries and optional highlights),
canonical type: product pages (titles, summaries, tags and release_date), and
site.yaml (name, location and contact links). Article dates remain independent
of release_date; unknown release dates are labelled as publication milestones.
GitHub Actions already runs build.py after installing requirements.txt, so the
export is regenerated on every site build without a second publication step.
"""
import datetime as dt
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

CV_URL = "/downloads/yauhen-panimatchanka-cv.pdf"


def plain(text):
    """Keep punctuation predictable for text extraction and recruitment systems."""
    replacements = {"\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-",
                    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                    "\u00a0": " ", "\u2026": "..."}
    return str(text or "").translate(str.maketrans(replacements))


def build_cv(target, config, experience, collections, page_by_url, site_url):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Vendored, licensed fonts keep accents and text extraction consistent on CI.
    fonts = Path(__file__).parent / "static/assets/fonts/cv"
    for name, file in (("CV", "LiberationSans-Regular.ttf"), ("CV-Bold", "LiberationSans-Bold.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    pdfmetrics.registerFontFamily("CV", normal="CV", bold="CV-Bold", italic="CV", boldItalic="CV-Bold")

    ink, muted, accent = colors.HexColor("#333333"), colors.HexColor("#666666"), colors.HexColor("#bb472a")
    body = ParagraphStyle("body", fontName="CV", fontSize=9.5, leading=13.5, textColor=ink,
                          spaceAfter=5, alignment=TA_LEFT)
    styles = {
        "body": body,
        "name": ParagraphStyle("name", parent=body, fontName="CV-Bold", fontSize=22, leading=27, spaceAfter=5),
        "headline": ParagraphStyle("headline", parent=body, fontSize=12, leading=17, spaceAfter=7),
        "contact": ParagraphStyle("contact", parent=body, fontSize=9, leading=13, spaceAfter=4),
        "section": ParagraphStyle("section", parent=body, fontName="CV-Bold", fontSize=12, leading=17,
                                  textColor=accent, spaceBefore=13, spaceAfter=8, keepWithNext=True),
        "entry": ParagraphStyle("entry", parent=body, fontName="CV-Bold", fontSize=10.2, leading=14,
                                spaceAfter=3, keepWithNext=True),
        "meta": ParagraphStyle("meta", parent=body, fontSize=9, leading=12, textColor=muted, spaceAfter=5),
        "bullet": ParagraphStyle("bullet", parent=body, leftIndent=11, firstLineIndent=-9, spaceAfter=4),
    }

    def p(text, style="body"):
        return Paragraph(escape(plain(text)), styles[style])

    def link(label, url):
        return '<a href="{}" color="#bb472a">{}</a>'.format(escape(url, quote=True), escape(plain(label)))

    def period(date):
        return date.strftime("%b %Y") if date else "Present"

    owner, company = config["owner"], config["company"]
    name = owner["name"]
    site_url = (site_url or "https://" + company["web_label"]).rstrip("/")
    email = next((item["url"].removeprefix("mailto:").split("?")[0]
                  for item in config.get("social", []) if item["url"].startswith("mailto:")), company["email"])
    linkedin = next((url for url in owner.get("same_as", []) if "linkedin.com/" in url), "")
    location = company["locality"] + (", Poland" if company["country"] == "PL" else ", " + company["country"])
    updated = dt.datetime.now(ZoneInfo("Europe/Warsaw")).date()

    story = [p(name, "name"), p(owner["job_title"] + " | Independent consultant, ILTERRA", "headline")]
    contacts = [escape(location), link(email, "mailto:" + email), link(company["web_label"], site_url + "/")]
    story.append(Paragraph(" | ".join(contacts), styles["contact"]))
    if linkedin:
        story.append(Paragraph(link(linkedin.removeprefix("https://").rstrip("/"), linkedin), styles["contact"]))

    current = [e for e in reversed(experience) if not e["end_date"]]
    if current and current[0].get("summary"):
        story += [Spacer(1, 5), p(current[0]["summary"])]
    story.append(p("Alongside client engagements, I develop independent software products under ILTERRA."))
    focus = list(dict.fromkeys(tag for e in reversed(experience) for tag in e.get("tags", [])))
    if focus:
        story.append(p("Core focus: " + ", ".join(focus)))

    story.append(p("Professional Experience", "section"))
    for e in reversed(experience):
        source = page_by_url.get(e.get("page", ""))
        entry = [p(e["company"] + " | " + e["role"], "entry"),
                 p(period(e["start_date"]) + " - " + period(e["end_date"]), "meta")]
        summary = e.get("summary") or (source.description if source else "")
        if summary and not e.get("highlights"):
            entry.append(p(summary))
        for highlight in e.get("highlights", []):
            entry.append(p("- " + highlight, "bullet"))
        entry.append(Spacer(1, 6))
        story.append(KeepTogether(entry))

    referenced = {e.get("page") for e in experience}
    other_clients = [page for page in collections["clients"] if page.url not in referenced]
    if other_clients:
        story.append(p("Additional Client Projects", "section"))
        for page in other_clients:
            story.append(KeepTogether([p(page.title, "entry"), p(page.description), Spacer(1, 5)]))

    story.append(p("Independent Software Products", "section"))
    # Use the same canonical product records and confirmed dates as the timeline.
    products = [item for group in collections["product_years"] for item in group["items"]]
    for item in products:
        product = item["page"]
        date_label = escape(plain(item["date_kind"] + " " + item["date_label"]))
        heading = Paragraph(link(product.title, site_url + product.url) +
                            ' <font name="CV" size="8.5" color="#666666">| ' + date_label + '</font>', styles["entry"])
        entry = [heading, p(product.summary or product.description)]
        if product.tags:
            entry.append(p("Topics: " + ", ".join(product.tags[:3]), "meta"))
        entry.append(Spacer(1, 6))
        story.append(KeepTogether(entry))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#dddddd"))
        canvas.line(doc.leftMargin, 34, A4[0] - doc.rightMargin, 34)
        canvas.setFont("CV", 8)
        canvas.setFillColor(muted)
        canvas.drawString(doc.leftMargin, 21, plain(name + " | Updated " + updated.strftime("%d %b %Y")))
        canvas.drawRightString(A4[0] - doc.rightMargin, 21, str(doc.page))
        canvas.restoreState()

    document = SimpleDocTemplate(str(target), pagesize=A4, rightMargin=42, leftMargin=42,
                                 topMargin=36, bottomMargin=48, title=name + " - Curriculum Vitae",
                                 author=name, subject="Professional experience and independent software products",
                                 pageCompression=1, allowSplitting=1, lang="en-US")
    document.afterPage = lambda: footer(document.canv, document)
    document.build(story)
