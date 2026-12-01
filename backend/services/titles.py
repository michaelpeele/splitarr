"""Title normalization used to match filenames against metadata providers.

Both sides of a comparison go through `normalize_title`, so differences that
only exist in punctuation must not survive it: apostrophes are dropped
("Grey's Anatomy" == "Greys Anatomy"), "&" reads as "and", accents are folded
("Shogun") and a parenthesized country marker ("Euphoria (US)") is removed.
"""
import re
import unicodedata
from typing import Optional

_COUNTRY_MARKER_RE = re.compile(r"\((?:us|uk|au|ca)\)")
_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an) ")
_APOSTROPHES = ("'", "\u2018", "\u2019", "\u02bc", "`")


def normalize_title(title: str) -> str:
    """Casefolded, punctuation-free form used for every title comparison."""
    text = unicodedata.normalize("NFKD", title or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.casefold()
    text = _COUNTRY_MARKER_RE.sub(" ", text)
    for mark in _APOSTROPHES:
        text = text.replace(mark, "")
    text = text.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def without_leading_article(normalized: str) -> str:
    """"The Backrooms" and "Backrooms" name the same show."""
    return _LEADING_ARTICLE_RE.sub("", normalized or "")


def title_contains(one: str, two: str) -> bool:
    """True when one normalized title is the other as a whole-word phrase."""
    if not one or not two:
        return False
    padded_one = f" {one} "
    padded_two = f" {two} "
    return padded_one in padded_two or padded_two in padded_one


def year_from_date(value: Optional[str]) -> Optional[int]:
    if isinstance(value, str) and len(value) >= 4 and value[:4].isdigit():
        return int(value[:4])
    return None
