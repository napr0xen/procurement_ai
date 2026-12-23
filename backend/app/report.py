"""Downloadable comparison report."""

import io
from datetime import UTC, datetime
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def comparison_pdf(result: dict, organisation: str, author: str) -> bytes:
    styles = getSampleStyleSheet()
    small = styles["BodyText"]
    small.fontSize, small.leading = 8, 10
    P = lambda s, st=small: Paragraph(escape(str(s)), st)  # supplier text is untrusted markup
    base = result["base_currency"]
    suppliers = result["suppliers"]

    def table(rows, first=140):
        width = (770 - first) / max(len(rows[0]) - 1, 1)
        return Table(
            [[P(c) for c in r] for r in rows],
            colWidths=[first] + [width] * (len(rows[0]) - 1),
            repeatRows=1,
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d1dc")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            ),
        )

    def amount(v):
        return "not comparable" if v is None else f"{Decimal(v):,.2f}"

    story = [
        P(f"Supplier comparison: {result['request']['title']}", styles["Title"]),
        P(f"{organisation} · prepared by {author} · {datetime.now(UTC):%Y-%m-%d %H:%M} UTC"),
        Spacer(1, 10),
        P("Recommendation", styles["Heading2"]),
        P(result["summary"], styles["BodyText"]),
        P("Decision support only. Approval and purchase require an authorised person."),
        Spacer(1, 10),
        P("Comparison", styles["Heading2"]),
    ]
    if suppliers:
        head = [""] + [f"{s['rank']}. {s['supplier']['name']}" for s in suppliers]
        rows = [
            head,
            ["Overall score (range)"]
            + [f"{s['score']} ({s['score_range'][0]}–{s['score_range'][1]})" for s in suppliers],
            ["Confidence"] + [s["confidence"] for s in suppliers],
            [f"Comparable total, {base} {result['basis']}"]
            + [amount(s["comparable_total"]) for s in suppliers],
            ["Quoted currency total incl. VAT"]
            + [f"{s['currency']} {amount(s['cost']['total_inc_vat'])}" for s in suppliers],
            ["VAT"] + [amount(s["cost"]["vat"]) for s in suppliers],
            ["Delivery charge"] + [amount(s["cost"]["delivery"]) for s in suppliers],
            ["Exchange rate used"]
            + [
                "n/a"
                if not s["exchange_rate"]
                else f"{s['exchange_rate']['rate']} "
                f"({s['exchange_rate']['source']}, {s['exchange_rate']['as_of'][:10]})"
                for s in suppliers
            ],
        ]
        for key, first in suppliers[0]["criteria"].items():
            rows.append(
                [f"{first['label']} (weight {first['weight']:g})"]
                + [
                    f"{'missing' if s['criteria'][key]['score'] is None else s['criteria'][key]['score']} · "
                    f"{s['criteria'][key]['explanation']}"
                    for s in suppliers
                ]
            )
        for label, key in (
            ("Blocking issues", "blockers"),
            ("Missing information", "missing"),
            ("Risks", "risks"),
            ("Notes and assumptions", "notes"),
        ):
            rows.append([label] + ["; ".join(s[key]) or "none" for s in suppliers])
        story.append(table(rows))
        story += [Spacer(1, 10), P("Line items", styles["Heading2"])]
        for item in result["items"]:
            rows = [
                ["Supplier", "Quoted description", "Unit price", "Line total (requested qty)", "Differences"]
            ]
            for s in suppliers:
                it = next(i for i in s["items"] if i["request_item_id"] == item["id"])
                line = it["line"]
                rows.append(
                    [
                        s["supplier"]["name"],
                        line["description"] if line else "not quoted",
                        f"{s['currency']} {amount(line['unit_price'])}" if line else "–",
                        amount(it["line_total"]) if it["line_total"] else "–",
                        "; ".join(
                            f"{d['spec']}: required {d['required']}, offered {d['offered'] or 'not stated'}"
                            for d in it["differences"]
                        )
                        or ("none" if line else "–"),
                    ]
                )
            story += [
                P(f"{item['description']} × {Decimal(item['quantity']).normalize():f}", styles["Heading3"]),
                table(rows),
                Spacer(1, 6),
            ]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=36, rightMargin=36).build(story)
    return out.getvalue()
