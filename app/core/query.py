"""Query understanding: turn a sentence into search filters.

Handles the ways people actually talk about lost items — "grey" and "gray",
"hoodie" and "coat", "yesterday" and "this morning" — and refuses to invent
a time when the user did not give one. The distinction between "the user
said yesterday" and "we assumed yesterday" decides whether the answer is
allowed to claim a date at all.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .timeutil import (
    DEFAULT_TIMEZONE,
    DateRange,
    local_day_range,
    resolve_local_hour,
    resolve_relative,
)

# Synonyms collapse to one canonical term, so a search for "hoodie" finds a
# record stored as "jacket". Ordering matters: longer phrases first.
ITEM_SYNONYMS: dict[str, str] = {
    "hoodie": "jacket",
    "hooded sweatshirt": "jacket",
    "sweatshirt": "jacket",
    "coat": "jacket",
    "raincoat": "jacket",
    "parka": "jacket",
    "windbreaker": "jacket",
    "rucksack": "backpack",
    "school bag": "backpack",
    "schoolbag": "backpack",
    "bag": "backpack",
    "satchel": "backpack",
    "rucksack ": "backpack",
    "water bottle": "bottle",
    "flask": "bottle",
    "handbag": "backpack",
    "suitcase": "backpack",
    "briefcase": "backpack",
    "luggage": "backpack",
    "smartphone": "phone",
    "computer": "laptop",
    "headset": "headphones",
    "earphones": "headphones",
    "earbuds": "headphones",
    "airpods": "headphones",
    "cap": "hat",
    "sunglasses": "glasses",
    "glasses case": "glasses",
    "purse": "wallet",
    "key": "keys",
    "lunchbox": "lunch box",
    "mug": "cup",
    "laptop charger": "charger",
    "power bank": "charger",
    "sneakers": "shoes",
}

CANONICAL_ITEMS = {
    "jacket",
    "backpack",
    "bottle",
    "umbrella",
    "book",
    "phone",
    # Things people lose that the describer has no name for. It stores them as
    # "other", so a search for one looks there and never offers a bag instead.
    "laptop", "headphones", "wallet", "keys", "hat", "glasses", "charger",
    "calculator", "pencil case", "lunch box", "notebook", "cup", "ball",
    "box", "folder", "shoes",
}

# What each canonical query term should match among the item types the
# captioner can store (the contract keeps jacket, coat and hoodie distinct).
ITEM_FAMILIES: dict[str, tuple[str, ...]] = {
    "jacket": ("jacket", "coat", "hoodie", "sweater"),
    "backpack": ("backpack", "bag"),
}
STORED_ITEM_TYPES = {"jacket", "coat", "hoodie", "sweater", "backpack", "bag", "bottle", "umbrella", "book", "phone"}


def expand_item_family(terms) -> list[str]:
    out: list[str] = []
    for term in terms:
        for member in ITEM_FAMILIES.get(term, (term,) if term in STORED_ITEM_TYPES else ("other",)):
            if member not in out:
                out.append(member)
    return out


COLOUR_SYNONYMS: dict[str, str] = {
    "grey": "gray",
    "charcoal": "gray",
    "silver": "gray",
    "navy": "navy blue",
    "sky blue": "blue",
    "royal blue": "blue",
    "maroon": "red",
    "burgundy": "red",
    "crimson": "red",
    "mustard": "yellow",
    "cream": "white",
    "ivory": "white",
}

CANONICAL_COLOURS = {
    "black", "white", "gray", "red", "blue", "navy blue", "green",
    "yellow", "orange", "purple", "pink", "brown", "beige",
}

FEATURES = {
    "hood", "zipper", "buttons", "pattern", "logo", "stripes",
    "pocket", "collar", "quilted", "rain shell",
}

RELATIVE_PHRASES = [
    "the day before yesterday",
    "yesterday",
    "today",
]

HOUR_PATTERN = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", re.IGNORECASE)

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# "20 November 2026", "20 Nov 2026", "November 20 2026"
DATE_TEXT_PATTERN = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})\.?\s+(\d{4})\b"
    r"|\b([a-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s+(\d{4})\b",
    re.IGNORECASE,
)

# "2026-11-20" or "20/11/2026" (day/month/year, the venue convention)
DATE_NUMERIC_PATTERN = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


@dataclass
class ParsedQuery:
    """Structured interpretation of one question."""

    raw_text: str
    item_terms: list[str] = field(default_factory=list)
    colours: list[str] = field(default_factory=list)
    features: list[str] = field(default_factory=list)
    location_terms: list[str] = field(default_factory=list)
    date_range: DateRange | None = None
    resolution: str = "none"
    assumed_date: bool = False
    hour_hint: int | None = None

    def to_dict(self) -> dict:
        return {
            "item_terms": self.item_terms,
            "colors": self.colours,
            "features": self.features,
            "location_terms": self.location_terms,
            "date_range": self.date_range.to_dict() if self.date_range else None,
            "resolution": self.resolution,
            "assumed_date": self.assumed_date,
            "hour_hint": self.hour_hint,
        }


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def expand_items(text: str) -> list[str]:
    """Find every item term, expanding synonyms to canonical form."""
    names = {**{c: c for c in CANONICAL_ITEMS}, **{k.strip(): v for k, v in ITEM_SYNONYMS.items()}}
    found: list[str] = []
    for phrase, canonical in sorted(names.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        pattern = rf"\b{re.escape(phrase)}(?:s|es)?\b"
        if re.search(pattern, text):
            text = re.sub(pattern, " ", text)  # "lunch box" is not also a box
            if canonical not in found:
                found.append(canonical)
    return found


def expand_colours(text: str) -> list[str]:
    found: list[str] = []
    for phrase, canonical in sorted(COLOUR_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(phrase)}\b", text) and canonical not in found:
            found.append(canonical)
    for canonical in CANONICAL_COLOURS:
        if re.search(rf"\b{re.escape(canonical)}\b", text) and canonical not in found:
            found.insert(0, canonical)
    return found


def find_features(text: str) -> list[str]:
    return [f for f in FEATURES if re.search(rf"\b{re.escape(f)}\b", text)]


def find_hour(text: str) -> int | None:
    """'4 PM' -> 16. Returns None when no hour is stated."""
    match = HOUR_PATTERN.search(text)
    if not match:
        return None
    hour = int(match.group(1))
    meridiem = match.group(3).lower()
    if meridiem == "pm" and hour != 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    return hour if 0 <= hour <= 23 else None


def find_explicit_day(text: str) -> tuple[int, int, int] | None:
    """Extract an explicit calendar date, if the user gave one.

    Returns (year, month, day) or None. Deliberately strict: a wrong guess
    here produces a confident answer about the wrong day.
    """
    numeric = DATE_NUMERIC_PATTERN.search(text)
    if numeric:
        if numeric.group(1):
            return int(numeric.group(1)), int(numeric.group(2)), int(numeric.group(3))
        return int(numeric.group(6)), int(numeric.group(5)), int(numeric.group(4))

    textual = DATE_TEXT_PATTERN.search(text)
    if textual:
        if textual.group(1):
            day, month_name, year = textual.group(1), textual.group(2), textual.group(3)
        else:
            month_name, day, year = textual.group(4), textual.group(5), textual.group(6)
        month = MONTHS.get(month_name.lower().rstrip("."))
        if month is None:
            return None
        return int(year), month, int(day)

    return None


def parse(
    text: str,
    now: datetime,
    timezone_name: str = DEFAULT_TIMEZONE,
    *,
    default_to_today: bool = True,
) -> ParsedQuery:
    """Parse a question.

    If the user named no day, we search today's footage but record that the
    day was assumed — the answer must say so rather than presenting today as
    something the user asked for.
    """
    normalised = _normalise(text)
    parsed = ParsedQuery(raw_text=text)
    parsed.item_terms = expand_items(normalised)
    parsed.colours = expand_colours(normalised)
    parsed.features = find_features(normalised)
    parsed.hour_hint = find_hour(normalised)

    explicit = find_explicit_day(normalised)
    if explicit is not None:
        year, month, day = explicit
        try:
            parsed.date_range = local_day_range(f"{year:04d}-{month:02d}-{day:02d}", timezone_name)
            parsed.resolution = "day"
            parsed.date_range = DateRange(
                start_utc=parsed.date_range.start_utc,
                end_utc=parsed.date_range.end_utc,
                timezone_used=timezone_name,
                resolved_from=f"{day} {month} {year}",
                was_relative=False,
            )
        except ValueError:
            parsed.date_range = None
        if parsed.date_range is not None:
            return parsed

    for phrase in RELATIVE_PHRASES:
        if phrase in normalised:
            parsed.date_range = resolve_relative(phrase, now, timezone_name)
            parsed.resolution = "day"
            break

    if parsed.date_range is None and parsed.hour_hint is not None:
        # "around 4 PM" with no day: today, one hour either side.
        base = resolve_relative("today", now, timezone_name)
        centre = resolve_local_hour(parsed.hour_hint, base.start_utc, timezone_name)
        from datetime import timedelta

        parsed.date_range = DateRange(
            start_utc=centre - timedelta(hours=1),
            end_utc=centre + timedelta(hours=1),
            timezone_used=timezone_name,
            resolved_from="unstated day with an hour",
            was_relative=True,
        )
        parsed.resolution = "hour"
        parsed.assumed_date = True
        return parsed

    if parsed.date_range is None:
        if default_to_today:
            parsed.date_range = resolve_relative("today", now, timezone_name)
            parsed.resolution = "day"
            parsed.assumed_date = True
        else:
            parsed.date_range = None

    return parsed


def looks_like_scene_question(text: str) -> bool:
    """'What happened near the entrance?' is not an item search."""
    normalised = _normalise(text)
    scene_starts = ("what happened", "what was going on", "who was there")
    return normalised.startswith(scene_starts)


# Found in testing: "نسيت شنطتي السوداء أمس" ("I forgot my black bag
# yesterday") was not understood, because the parser reads English words.
# Common Arabic words for items, colours, times and places are mapped to the
# English words the parser knows; the reply is still written in Arabic.
def _word(stems: str) -> str:
    """A whole Arabic word, with its joined "and/the" and "my/your" endings, so
    a short name is never matched inside a longer word."""
    return rf"(?<![\u0621-\u064A])(?:و)?(?:ال)?(?:{stems})(?:ي|ك|ه|ها)?(?![\u0621-\u064A])"


ARABIC_WORDS = [
    (r"حقيبة ظهر|حقيبه ظهر|شنطة ظهر|شنطه ظهر", "backpack"),
    (r"شنطتي|شنطة|شنطه|شنط|حقيبتي|حقيبة|حقيبه", "bag"),
    (r"جاكيتي|جاكيت|جاكيته|جاكت|معطفي|معطف|جاكيتة", "jacket"),
    (r"هودي|هودية", "hoodie"),
    (r"مظلتي|مظلة|شمسية", "umbrella"),
    (r"السوداء|سوداء|الأسود|الاسود|أسود|اسود|سودا", "black"),
    (r"الرمادية|رمادية|الرمادي|رمادي|رصاصي|رصاصية", "gray"),
    (r"الزرقاء|زرقاء|الأزرق|الازرق|أزرق|ازرق", "blue"),
    (r"الحمراء|حمراء|الأحمر|الاحمر|أحمر|احمر", "red"),
    (r"البيضاء|بيضاء|الأبيض|الابيض|أبيض|ابيض", "white"),
    (r"الخضراء|خضراء|الأخضر|الاخضر|أخضر|اخضر", "green"),
    (r"البني|بني|بنية", "brown"),
    (r"الصفراء|صفراء|الأصفر|الاصفر|أصفر|اصفر", "yellow"),
    (r"البنفسجية|بنفسجية|البنفسجي|بنفسجي|موف", "purple"),
    (r"البرتقالية|برتقالية|البرتقالي|برتقالي", "orange"),
    (r"الوردية|وردية|الوردي|وردي|زهرية|زهري", "pink"),
    (_word("قارورة|قارورت|قنينة|قنينت|مطارة|مطارت"), "bottle"),
    (_word("لابتوب|حاسوب|كمبيوتر"), "laptop"),
    (_word("كتاب"), "book"),
    (_word("دفتر"), "notebook"),
    (_word("هاتف|جوال|موبايل"), "phone"),
    (_word("محفظة|محفظت"), "wallet"),
    (_word("مفتاح|مفاتيح"), "keys"),
    (_word("قبعة|قبعت|كاب"), "hat"),
    (_word("نظارة|نظارت|نظارات"), "glasses"),
    (_word("سماعة|سماعت|سماعات"), "headphones"),
    (_word("شاحن"), "charger"),
    (_word("مقلمة|مقلمت"), "pencil case"),
    (r"(?:آلة|الة|آلتي|التي) (?:ال)?حاسبة", "calculator"),
    (r"علبة طعام|علبة طعامي|علبة الطعام", "lunch box"),
    (_word("كرة|كرت"), "ball"),
    (_word("كوب|فنجان"), "cup"),
    (_word("صندوق"), "box"),
    (_word("حذاء|جزمة"), "shoes"),
    (_word("سترة|سترت"), "jacket"),
    (r"البارحة|أمس|امس", "yesterday"),
    (r"اليوم", "today"),
    (r"الصباح|الصبح|صباحا", "this morning"),
    (r"الفصل|فصل|الصف", "classroom"),
    (r"الكنبة|كنبة|الكنب|الكنبه", "couch"),
    (r"ماذا حدث|ماذا صار|وش صار|ايش صار|إيش صار", "what happened"),
    (r"يناير", "January"), (r"فبراير", "February"), (r"مارس", "March"), (r"أبريل|ابريل", "April"),
    (r"مايو", "May"), (r"يونيو", "June"), (r"يوليو", "July"), (r"أغسطس|اغسطس", "August"),
    (r"سبتمبر", "September"), (r"أكتوبر|اكتوبر", "October"), (r"نوفمبر", "November"), (r"ديسمبر", "December"),
    (r"(?<![\u0600-\u06FF])في(?![\u0600-\u06FF])", "on"),
    (r"هل رأيت|هل شفت|شفتوا|رأيتم", "have you seen"),
    (r"تركت|ترك|متروك|متروكة|منسية|منسي|نسي(?!ت)", "left behind"),
    (r"أخذ|اخذ|أخذت|التقط", "picked up"),
    (r"أي شيء|اي شيء|أي شي|اي شي|شيئا|شيء", "anything"),
    (r"نسيت", "I forgot"),
    (r"أضعت|اضعت|ضيعت|فقدت|ضاعت|ضاع", "I lost"),
    (_word("أين|اين|وين"), "where"),
    (_word("متى"), "when"),
]


def arabic_to_english(text: str) -> str:
    """English search words for an Arabic message; other text is unchanged."""
    if not re.search(r"[\u0600-\u06FF]", text):
        return text
    # Short vowel marks (for example the damma in "تُرك") are dropped first,
    # so a word matches with or without them.
    out = re.sub(r"[\u064B-\u0652\u0670]", "", text)
    for pattern, english in ARABIC_WORDS:
        out = re.sub(pattern, f" {english} ", out)
    out = out.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩؟،", "0123456789  "))
    words = [w for w in out.split() if re.fullmatch(r"[A-Za-z0-9']+", w)]
    return " ".join(words) or text
