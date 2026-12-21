import re

_AMBIGUOUS_PHRASES = (
    "looks good",
    "interesting",
    "maybe",
    "let me think",
    "not sure",
    "hold on",
    "wait",
    "hmm",
)

_AFFIRMATIVE_RE = re.compile(
    r"\b(yes|yeah|yep|confirm|confirmed|go ahead|place(?:\s+the|\s+my)?\s+order|"
    r"proceed|do it|approved|acknowledge|acknowledged)\b",
    re.IGNORECASE,
)


def is_explicit_order_confirmation(user_message: str) -> bool:
    """Return True only when the user explicitly confirms placing an order."""
    lowered = user_message.strip().lower()
    if any(phrase in lowered for phrase in _AMBIGUOUS_PHRASES):
        return False
    return bool(_AFFIRMATIVE_RE.search(lowered))


def sanitize_catalog_text(text: str) -> str:
    """Strip control characters from untrusted catalog text before passing to the LLM."""
    return "".join(ch for ch in text if ch >= " " or ch in "\n\t").strip()
