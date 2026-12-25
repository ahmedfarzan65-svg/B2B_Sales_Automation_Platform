"""Reply classification into the seven classes (FR-INB-03).

The local rules are the offline fallback and also the safety net: an explicit opt-out is honoured even
if a language model disagrees. Quoted history and signatures are removed first, so our own unsubscribe
footer can never be mistaken for the recipient asking to unsubscribe.
"""
import re

QUOTE_STARTS = re.compile(
    r"^(>|On .{5,120}wrote:|-{2,}\s*Original Message|From:\s.+@|_{10,}|--\s*$|Sent from my )", re.I)

RULES = {
    "bounce_or_other": (r"delivery (has )?failed|undeliverable|mail delivery (subsystem|failed)|address not found", .97),
    "unsubscribe": (r"\bunsubscribe\b|\bremove (me|my (email|address))\b|\btake me off\b|\bopt(ing)?[ -]?(me )?out\b|"
                    r"\bstop (emailing|sending|contacting|messaging)\b|\b(do not|don't) (contact|email|message) (me|us)\b|"
                    r"^\s*stop[.!]?\s*$", .96),
    "out_of_office": (r"out of (the )?office|on (annual |parental |maternity |paternity |sick )?leave|"
                      r"auto(matic)?[- ]?(reply|response)|i('m| am) (currently )?(away|travell?ing)|"
                      r"limited access to (my )?e?-?mail|will (be back|return) on", .95),
    "not_interested": (r"\bnot interested\b|\bno,? thank(s| you)\b|\bnot (a )?(good )?fit\b|"
                       r"\bwe('re| are) (all set|not looking)\b|\bnot (at this time|right now|for us)\b|"
                       r"\bno need\b|\bwe already (have|use)\b|\bplease pass\b", .92),
    "meeting_request": (r"\b(schedule|book|set up|arrange|find time for) (a |an )?(quick )?(call|meeting|demo|chat)\b|"
                        r"\bcalendar (link|invite)\b|\bsend (me )?(an? )?invite\b|\blet'?s (meet|talk|chat|connect)\b|"
                        r"\bare you (free|available)\b|\bi('m| am) (free|available)\b|"
                        r"\b(monday|tuesday|wednesday|thursday|friday) (at|works|suits)\b", .92),
    "interested": (r"\b(i am|i'm|we are|we're) (very |quite |definitely )?interested\b|\bsounds (good|great|interesting)\b|"
                   r"\btell me more\b|\bsend (me |over )?(some |more )?(info|information|details|pricing|a deck)\b|"
                   r"\byes,? please\b|\b(happy|love|keen|like) to (learn|hear|see|know) more\b", .9),
}
QUESTION = re.compile(r"\b(how|what|which|who|when|where|why|can|could|do|does|is|are|will|would)\b[^.!?]*\?", re.I)


def strip_quoted(text):
    kept = []
    for line in (text or "").replace("\r", "").split("\n"):
        if QUOTE_STARTS.match(line.strip()):
            break
        kept.append(line)
    return "\n".join(kept).strip()


def local(subject, body, auto_submitted=False):
    """(label, confidence)."""
    text = strip_quoted(body)[:4000]
    subject_hint = re.sub(r"^\s*((re|fwd?|aw):\s*)+", "", subject or "", flags=re.I)
    haystack = text.replace("’", "'")
    hits = {label for label, (rule, _) in RULES.items() if re.search(rule, haystack, re.I | re.M)}
    if re.search(RULES["out_of_office"][0], subject_hint, re.I) or auto_submitted:
        hits.add("out_of_office")
    if "unsubscribe" in hits:
        return "unsubscribe", RULES["unsubscribe"][1]
    for label in ("bounce_or_other", "out_of_office"):
        if label in hits:
            return label, RULES[label][1]
    positive = hits & {"meeting_request", "interested"}
    if "not_interested" in hits:
        return "not_interested", .55 if positive else RULES["not_interested"][1]
    if positive:
        label = "meeting_request" if "meeting_request" in positive else "interested"
        return label, RULES[label][1]
    if QUESTION.search(haystack):
        return "question", .87
    if "?" in haystack:
        return "question", .7
    return "bounce_or_other", .3
