"""Simple text and parameter normalization helpers."""


def normalize_optional_text(value: str | None) -> str | None:
    """Strip surrounding whitespace and convert blank strings to None."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None
