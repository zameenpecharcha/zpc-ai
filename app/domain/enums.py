from enum import Enum


class PostCategory(str, Enum):
    SELL = "SELL"
    BUY = "BUY"
    RENT = "RENT"
    INVEST = "INVEST"


class ProfessionalRole(str, Enum):
    AGENT = "AGENT"
    BUILDER = "BUILDER"


class NotificationStatus(str, Enum):
    PROCESSING = "PROCESSING"
    NOTIFIED = "NOTIFIED"
    NO_MATCH = "NO_MATCH"
    FAILED = "FAILED"
