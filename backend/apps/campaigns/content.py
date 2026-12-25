"""Merge fields, spintax and spam-risk scoring (FR-SEQ-04/06/10, FR-DLV-06)."""
import hashlib
import random
import re

FIELDS = ("first_name", "last_name", "full_name", "job_title", "email", "company_name", "industry",
          "geography", "company_domain", "employee_count")
MERGE_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*(?:\|([^{}]*))?\}\}")
SPIN_RE = re.compile(r"(?<!\{)\{([^{}]*\|[^{}]*)\}(?!\})")
SPAM_TERMS = (
    "act now", "buy now", "click here", "limited time", "risk free", "risk-free", "guaranteed", "100% free",
    "free trial", "winner", "congratulations", "urgent", "no obligation", "cash bonus", "earn money",
    "lowest price", "order now", "special promotion", "this is not spam", "double your", "make money",
    "no credit card", "offer expires", "once in a lifetime",
)


def pick(options, seed):
    return options[int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big") % len(options)]


def spin(text, seed):
    """{a|b|c} -> one option, stable for the same seed so previews match what is sent."""
    rng = random.Random(seed)
    for _ in range(3):  # allows limited nesting
        text, n = SPIN_RE.subn(lambda m: rng.choice(m.group(1).split("|")), text)
        if not n:
            break
    return text


def render(text, fields, seed=""):
    """Fill merge fields. Anything unknown or empty without a fallback stays visible so the send is blocked."""
    def fill(match):
        name, fallback = match.group(1), match.group(2)
        value = fields.get(name) if name in FIELDS else None
        if value not in (None, ""):
            return " ".join(str(value).split()).replace("{", "").replace("}", "")
        return fallback.strip() if fallback is not None and name in FIELDS else match.group(0)
    return MERGE_RE.sub(fill, spin(text or "", seed))


def unfilled(*texts):
    found = []
    for text in texts:
        found += [m.group(1) for m in MERGE_RE.finditer(text)]
        if "{{" in MERGE_RE.sub("", text) or "}}" in MERGE_RE.sub("", text):
            found.append("malformed_field")
    return sorted(set(found))


def unknown_fields(*texts):
    return sorted({m.group(1) for t in texts for m in MERGE_RE.finditer(t or "") if m.group(1) not in FIELDS})


def spam_score(subject, body):
    """0 (clean) to 100 (very likely filtered), with the reasons."""
    score, reasons = 0, []

    def add(points, reason):
        nonlocal score
        score += points
        reasons.append(reason)

    text = f"{subject}\n{body}"
    lower = text.lower()
    hits = [t for t in SPAM_TERMS if t in lower]
    if hits:
        add(min(12 * len(hits), 48), "Sales phrases that filters penalise: " + ", ".join(hits[:5]))
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 30 and sum(c.isupper() for c in letters) / len(letters) > 0.3:
        add(20, "Too much capital text.")
    if subject and len(subject) > 3 and subject.upper() == subject and any(c.isalpha() for c in subject):
        add(15, "The subject is all capitals.")
    if text.count("!") > 1:
        add(min(5 * text.count("!"), 20), "Several exclamation marks.")
    links = len(re.findall(r"https?://", text))
    if links > 2:
        add(min(8 * links, 30), "More than two links.")
    if re.search(r"[$£€]{2,}|\d+% off", lower):
        add(12, "Money or discount emphasis.")
    if len(subject) > 70:
        add(8, "The subject is longer than 70 characters.")
    if re.match(r"\s*(re|fwd):", subject, re.I):
        add(10, "A new message should not start with Re: or Fwd:.")
    words = len(body.split())
    if words > 220:
        add(8, "Long message; cold email reads best under 150 words.")
    elif words < 8:
        add(10, "The message is very short.")
    return min(score, 100), reasons
