"""Match supplier line descriptions to requested items: attributes first, fuzzy text second."""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

# Product families imply their brand, so "Latitude 5450" equals "Dell Latitude 5450".
FAMILIES = {
    "latitude": "dell",
    "vostro": "dell",
    "precision": "dell",
    "inspiron": "dell",
    "optiplex": "dell",
    "thinkpad": "lenovo",
    "thinkbook": "lenovo",
    "ideapad": "lenovo",
    "elitebook": "hp",
    "probook": "hp",
    "zbook": "hp",
    "macbook": "apple",
    "travelmate": "acer",
    "expertbook": "asus",
}
BRANDS = sorted(
    {*FAMILIES.values(), "microsoft", "samsung", "toshiba", "dynabook", "msi", "logitech", "cisco"}
)
NOISE = r"\b(?:laptops?|notebooks?|computers?|business|pcs?|the|with|and|new|series|model|unit|brand)\b"
SPEC_LABELS = {
    "ram_gb": "RAM (GB)",
    "storage_gb": "Storage (GB)",
    "screen_in": "Screen (in)",
    "cpu": "Processor",
    "os": "Operating system",
}
# A larger value still satisfies the requirement.
AT_LEAST = {"ram_gb", "storage_gb"}


@dataclass
class Attributes:
    brand: str | None = None
    family: str | None = None
    model: str | None = None
    specs: dict[str, object] = field(default_factory=dict)
    rest: str = ""


def extract(text: str) -> Attributes:
    t = " " + re.sub(r"[,;|()\[\]+]", " ", text.lower()) + " "
    a = Attributes()

    def take(pattern: str):
        nonlocal t
        m = re.search(pattern, t)
        if m:
            t = t[: m.start()] + " " + t[m.end() :]
        return m

    if m := take(r"\b(\d{1,3})\s*gb?\s*/\s*(\d+)\s*(gb|tb)(?:\s*(?:nvme|ssd|hdd))*\b"):  # 16GB/512GB
        a.specs["ram_gb"] = int(m[1])
        a.specs["storage_gb"] = int(m[2]) * (1024 if m[3] == "tb" else 1)
    if m := take(
        r"\b(\d{1,3})\s*gb\s*(?:of\s*)?(?:ddr\d\s*)?(?:ram|memory)\b|\b(?:ram|memory)\s*:?\s*(\d{1,3})\s*gb\b"
    ):
        a.specs["ram_gb"] = int(m[1] or m[2])
    if m := take(
        r"\b(\d+)\s*(gb|tb)\s*(?:pcie\s*)?(?:nvme\s*)?(?:m\.2\s*)?(?:ssd|hdd|storage|nvme)\b|\b(?:ssd|storage)\s*:?\s*(\d+)\s*(gb|tb)\b"
    ):
        size, unit = (m[1], m[2]) if m[1] else (m[3], m[4])
        a.specs["storage_gb"] = int(size) * (1024 if unit == "tb" else 1)
    for m in re.finditer(r"\b(\d+)\s*(gb|tb)\b", t):  # bare sizes: small = memory, large = storage
        size = int(m[1]) * (1024 if m[2] == "tb" else 1)
        a.specs.setdefault("ram_gb" if size <= 96 else "storage_gb", size)
    t = re.sub(r"\b\d+\s*(?:gb|tb)\b|\bddr\d\b|\b(?:ssd|nvme|ram)\b", " ", t)
    if m := take(r"\b(1[0-9](?:\.\d)?)\s*(?:\"|''|-?\s*inch(?:es)?\b|in\b)"):
        a.specs["screen_in"] = float(m[1])
    if m := take(
        r"\b(?:intel\s*)?(?:core\s*)?(ultra\s*[579])(?:\s*-?\s*(\d{3}[a-z]?))?\b|\b(?:intel\s*)?(?:core\s*)?(i[3579])(?:\s*-?\s*(\d{4,5}[a-z]{0,2}))?\b|\bryzen\s*([3579])(?:\s*(?:pro\s*)?(\d{4}[a-z]{0,2}))?\b"
    ):
        if m[1]:
            a.specs["cpu"] = re.sub(r"\s+", " ", m[1])
        elif m[3]:
            a.specs["cpu"] = m[3]
        else:
            a.specs["cpu"] = f"ryzen {m[5]}"
    if m := take(r"\b(?:windows|win)\s*(1[01])\s*(pro|home)?\w*\b"):
        a.specs["os"] = f"windows {m[1]}" + (f" {m[2]}" if m[2] else "")
    take(r"\b\d+\s*(?:-\s*)?(?:years?|yrs?|months?)\s*(?:on-?site\s*)?warranty\b")

    for fam, brand in FAMILIES.items():
        if re.search(rf"\b{fam}\b", t):
            a.family, a.brand = fam, brand
            break
    if not a.brand:
        a.brand = next((b for b in BRANDS if re.search(rf"\b{b}\b", t)), None)
    if m := re.search(r"\b([a-z]{0,3}\d{2,5}[a-z]{0,3}(?:\s*g\d{1,2})?)\b", t):
        a.model = re.sub(r"\s+", " ", m[1])
    a.rest = " ".join(re.sub(NOISE, " ", t).split())
    return a


def score(requested: Attributes, offered: Attributes) -> float:
    """0..1: is this the same product? Specification differences are reported separately."""
    if requested.brand and offered.brand and requested.brand != offered.brand:
        return 0.1
    text = (
        fuzz.token_set_ratio(requested.rest, offered.rest) / 100 if requested.rest and offered.rest else 0.0
    )
    if requested.model and offered.model:
        if requested.model != offered.model:
            return min(0.4, text)
        if requested.brand == offered.brand:
            return 0.98
        # Brand unstated (a conflict returned above). A code mixing letters and digits, e.g. "wd19s",
        # identifies a product on its own; a bare number such as "5450" does not.
        return 0.85 if re.fullmatch(r"(?=.*[a-z])(?=.*\d)[a-z0-9]{4,}", requested.model) else 0.75
    # No model to anchor on: lean on text and shared specifications, and never go high enough to auto-merge.
    shared = requested.specs.keys() & offered.specs.keys()
    agree = sum(requested.specs[k] == offered.specs[k] for k in shared) / len(shared) if shared else 0.0
    combined = 0.7 * text + 0.3 * agree
    return round(combined if not requested.model and text >= 0.95 else min(combined, 0.78), 3)


def spec_differences(requested: Attributes, offered: Attributes) -> list[dict]:
    out = []
    for key, want in requested.specs.items():
        got = offered.specs.get(key)
        if got is None:
            status = "not_stated"
        elif got == want:
            continue
        elif key in AT_LEAST and got > want:
            status = "exceeds"
        elif key == "os" and str(got).startswith(str(want)):
            continue
        else:
            status = "mismatch"
        out.append({"spec": SPEC_LABELS[key], "required": want, "offered": got, "status": status})
    return out


def best_matches(requested: list[tuple[int, str]], lines: list[str], auto: float, review: float):
    """For each line: (request_item_id | None, score, status). Ties are never auto-merged."""
    reqs = [(i, extract(text)) for i, text in requested]
    out = []
    for line in lines:
        offered = extract(line)
        ranked = sorted(((score(r, offered), i) for i, r in reqs), reverse=True)
        if not ranked or ranked[0][0] < review:
            out.append((None, ranked[0][0] if ranked else 0.0, "unmatched"))
            continue
        top, item = ranked[0]
        ambiguous = len(ranked) > 1 and top - ranked[1][0] < 0.05
        out.append((item, top, "auto" if top >= auto and not ambiguous else "review"))
    return out
