"""Transparent weighted scoring. Missing information is reported as missing, not as poor performance."""

import re
from decimal import Decimal

DEFAULT_WEIGHTS = {
    "price": Decimal(35),
    "compliance": Decimal(25),
    "delivery": Decimal(15),
    "warranty": Decimal(10),
    "payment": Decimal(10),
    "history": Decimal(5),
}
LABELS = {
    "price": "Price competitiveness",
    "compliance": "Specification compliance",
    "delivery": "Delivery lead time",
    "warranty": "Warranty",
    "payment": "Payment terms",
    "history": "Supplier history",
}
NEUTRAL = 50.0  # stands in for a missing criterion when ranking


def credit_days(terms: str | None) -> tuple[int | None, int]:
    """(net credit days, advance percentage) from free-text payment terms."""
    if not terms:
        return None, 0
    t = terms.lower()
    advance = 0
    if m := re.search(r"(\d{1,3})\s*%\s*(?:in\s*)?(?:advance|upfront|deposit|with (?:the )?(?:po|order))", t):
        advance = min(int(m[1]), 100)
    elif re.search(r"\b(?:advance|prepayment|cash with order)\b", t):
        advance = 100
    if m := re.search(r"(\d{1,3})\s*days?", t):
        return int(m[1]), advance
    if advance or re.search(r"cash on delivery|\bcod\b|on delivery|immediate", t):
        return 0, advance
    return None, advance


def evaluate(
    offers: list[dict], weights: dict[str, Decimal], min_warranty: int | None, max_delivery: int | None
):
    """offers: {id, total (base currency or None), compliance (0..1 or None), delivery_days, warranty_months,
    payment_terms, history (0..100 or None), expired, unconfirmed_matches}. Returns them ranked."""
    totals = [o["total"] for o in offers if o["total"]]
    days = [max(o["delivery_days"], 1) for o in offers if o["delivery_days"] is not None]
    months = [o["warranty_months"] for o in offers if o["warranty_months"]]
    credits = [c for o in offers if (c := credit_days(o["payment_terms"])[0]) is not None]
    results = []
    for o in offers:
        scores: dict[str, float | None] = dict.fromkeys(DEFAULT_WEIGHTS)
        why: dict[str, str] = {}
        if o["total"]:
            scores["price"] = float(min(totals) / o["total"]) * 100
            over = (o["total"] / min(totals) - 1) * 100
            why["price"] = (
                "Lowest comparable cost" if not over else f"{over:.1f}% above the lowest comparable cost"
            )
        else:
            why["price"] = "Cannot be compared: an item is unpriced or an exchange rate is missing"
        if o["compliance"] is not None:
            scores["compliance"] = o["compliance"] * 100
            why["compliance"] = f"Meets {o['compliance']:.0%} of the stated requirements"
        if o["delivery_days"] is not None:
            d = max(o["delivery_days"], 1)
            scores["delivery"] = min(days or [d]) / d * 100
            why["delivery"] = f"{o['delivery_days']} days"
            if max_delivery and d > max_delivery:
                why["delivery"] += f", later than the {max_delivery}-day requirement"
        if o["warranty_months"] is not None:
            scores["warranty"] = o["warranty_months"] / max(months) * 100 if months else 0.0
            why["warranty"] = f"{o['warranty_months']} months"
            if min_warranty and o["warranty_months"] < min_warranty:
                why["warranty"] += f", below the {min_warranty}-month requirement"
        net, advance = credit_days(o["payment_terms"])
        if net is not None:
            base = (net / max(credits) if credits and max(credits) else 1.0) * 100
            scores["payment"] = max(0.0, (30 + 0.7 * base) * (1 - advance / 100))
            why["payment"] = f"{o['payment_terms']}"
        if o["history"] is not None:
            scores["history"] = o["history"]
            why["history"] = "From recorded deliveries and invoices"

        total_weight = float(sum(weights.values())) or 1.0
        known = sum(float(weights[k]) * s for k, s in scores.items() if s is not None)
        known_weight = sum(float(weights[k]) for k, s in scores.items() if s is not None)
        missing_weight = total_weight - known_weight
        overall = (known + NEUTRAL * missing_weight) / total_weight
        coverage = known_weight / total_weight
        missing = [LABELS[k] for k, s in scores.items() if s is None and weights[k]]
        for k, s in scores.items():
            if s is None:
                why.setdefault(k, "Not stated / no data")

        blockers = []
        if o["total"] is None:
            blockers.append("cost cannot be compared")
        if o["compliance"] is not None and o["compliance"] < 1:
            blockers.append("does not meet every requirement")
        if max_delivery and o["delivery_days"] and o["delivery_days"] > max_delivery:
            blockers.append("delivery is too late")
        if min_warranty and o["warranty_months"] is not None and o["warranty_months"] < min_warranty:
            blockers.append("warranty is too short")
        if o["expired"]:
            blockers.append("quotation has expired")
        confidence = "high" if coverage >= 0.9 else "medium" if coverage >= 0.7 else "low"
        if o["unconfirmed_matches"]:
            confidence = "low"
            blockers.append("product matches await confirmation")
        results.append(
            {
                "quotation_id": o["id"],
                "score": round(overall, 1),
                "score_range": [
                    round(known / total_weight, 1),
                    round((known + 100 * missing_weight) / total_weight, 1),
                ],
                "criteria": {
                    k: {
                        "score": None if s is None else round(s, 1),
                        "weight": float(weights[k]),
                        "label": LABELS[k],
                        "explanation": why[k],
                    }
                    for k, s in scores.items()
                },
                "coverage": round(coverage, 2),
                "confidence": confidence,
                "missing": missing,
                "blockers": blockers,
                "eligible": not blockers,
            }
        )
    results.sort(key=lambda r: (not r["eligible"], -r["score"]))
    for i, r in enumerate(results, 1):
        r["rank"] = i
    return results
