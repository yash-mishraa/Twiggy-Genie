import re
from enum import StrEnum


class ConfirmationState(StrEnum):
    """Server-owned confirmation authorization state machine."""

    NONE = "NONE"
    PREVIEW_PENDING = "PREVIEW_PENDING"
    HIGH_VALUE_ACKNOWLEDGED = "HIGH_VALUE_ACKNOWLEDGED"
    USER_CONFIRMED = "USER_CONFIRMED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


_NEGATION_OR_AMBIGUOUS_RE = re.compile(
    r"\b(don'?t|do\s+not|never|not|no|nah|nope|cancel|stop|abort|wait|hold\s+on|"
    r"maybe|perhaps|let\s+me\s+think|not\s+sure|looks\s+good|interesting|sounds\s+good|hmm)\b",
    re.IGNORECASE,
)

_EXPLICIT_CONFIRM_RE = re.compile(
    r"\b(yes|yeah|yep|confirm|confirmed|go\s+ahead|place\s+(?:the|my)\s+order|"
    r"proceed|confirm\s+(?:the|my)?\s*order)\b",
    re.IGNORECASE,
)

_HIGH_VALUE_ACK_RE = re.compile(
    r"\b(acknowledge|acknowledged|2000|2,000|high[\s-]?value|higher\s+amount)\b",
    re.IGNORECASE,
)


def is_explicit_order_confirmation(user_message: str) -> bool:
    """Return True only for unambiguous, non-negated affirmative order confirmation."""
    text = user_message.strip()
    if not text or _NEGATION_OR_AMBIGUOUS_RE.search(text):
        return False
    return bool(_EXPLICIT_CONFIRM_RE.search(text))


def is_high_value_acknowledgement(user_message: str) -> bool:
    """Return True only when user explicitly acknowledges a high-value (>₹2000) order."""
    text = user_message.strip()
    if not text or _NEGATION_OR_AMBIGUOUS_RE.search(text):
        return False
    return bool(_HIGH_VALUE_ACK_RE.search(text))


def sanitize_catalog_text(text: str) -> str:
    """Strip control characters from untrusted catalog text before passing to the LLM."""
    return "".join(ch for ch in text if ch >= " " or ch in "\n\t").strip()
