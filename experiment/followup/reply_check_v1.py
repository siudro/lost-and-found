"""Does a reply say only what the footage search found?

Used on every AI-written search reply, in English and Arabic, before a visitor
sees it. It looks for five kinds of made-up detail:

* clock times and numbers;
* claims that something was handed in, or is definitely the visitor's;
* colours;
* kinds of item;
* places.

A detail passes if the search result contains it (any wording: "حقيبة" and
"backpack" are the same item). It also passes when the reply is only saying it
was NOT found ("I couldn't find a red bag"), because that repeats the question
and claims nothing. A failed reply is thrown away and the composed text is shown.

What it does not catch: a true detail attached to the wrong match, a wrong
statement about whether the item was taken, invented names, and wording outside
the lists below.
"""

from __future__ import annotations

import re

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
MARKS = re.compile(r"[\u064B-\u0652\u0670\u0640]")

TIME = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
NUMBER = re.compile(r"\b\d+(?:\.\d+)?\b")
FORBIDDEN = re.compile(
    r"\b(handed (it )?in|turned in|returned to (the )?(front desk|reception|owner)|"
    r"(staff|security|reception|front desk) (has|have|collected|received|is holding|are holding)|"
    r"is (at|with) the front desk|definitely yours|is yours)\b",
    re.IGNORECASE,
)
FORBIDDEN_AR = re.compile(
    r"(تم تسليم|جرى تسليم|سلمت الى|سلم الى|سلمها|سلمه|"
    r"(موجود|موجودة|محفوظ|محفوظة) (في|لدى|عند) (الاستقبال|الامن|الادارة|مكتب)|"
    r"(الموظفون|الموظفين|الامن|الاستقبال) (استلم|استلموا|اخذ|يحتفظ)|"
    r"(هي|هو|انها|انه) (حقيبتك|غرضك|لك) (بالتاكيد|فعلا|قطعا))"
)


def _en(words: str) -> str:
    return rf"\b(?:{words})\b"


def _ar(stems: str) -> str:
    """Whole Arabic words, with the usual joined beginnings and endings."""
    return (rf"(?<![\u0621-\u064A])(?:و|ف)?(?:ب|ل|ك)?(?:ال|لل)?(?:{stems})"
            r"(?:ي|ك|كم|ه|ها|نا|ا|ات|ية)?(?![\u0621-\u064A])")


# Arabic is compared after plain(): no vowel marks, and أإآ -> ا, ى -> ي.
COLOURS = {
    "black": (_en("black"), _ar("اسود|سوداء|سودا")),
    "white": (_en("white|cream|ivory"), _ar("ابيض|بيضاء|بيضا")),
    "gray": (_en("gr[ae]y|silver|charcoal"), _ar("رمادي|رمادية|رصاصي|رصاصية|فضي|فضية")),
    "red": (_en("red|maroon|burgundy|crimson"), _ar("احمر|حمراء|حمرا")),
    "blue": (_en("blue|navy"), _ar("ازرق|زرقاء|زرقا|كحلي|كحلية")),
    "green": (_en("green"), _ar("اخضر|خضراء|خضرا")),
    "yellow": (_en("yellow|mustard"), _ar("اصفر|صفراء|صفرا")),
    "orange": (_en("orange"), _ar("برتقالي|برتقالية")),
    "purple": (_en("purple|violet"), _ar("بنفسجي|بنفسجية|ارجواني|ارجوانية|موف")),
    "pink": (_en("pink"), _ar("وردي|وردية|زهري|زهرية")),
    "brown": (_en("brown"), _ar("بني|بنية")),
    "beige": (_en("beige"), _ar("بيج")),
}

ITEMS = {
    "bag": (_en("bags?|backpacks?|rucksacks?|satchels?|handbags?|suitcases?|briefcases?|luggage|totes?"),
            _ar("حقيبة|حقيبت|حقائب|شنطة|شنطت|شنط")),
    "jacket": (_en("jackets?|coats?|hoodies?|sweaters?|sweatshirts?"), _ar("جاكيت|جاكيتة|معطف|هودي|سترة|سترت")),
    "bottle": (_en("bottles?|flasks?"), _ar("قارورة|قارورت|قنينة|قنينت|زجاجة|زجاجت|مطارة|مطارت")),
    "umbrella": (_en("umbrellas?"), _ar("مظلة|مظلت|شمسية|شمسيت")),
    "book": (_en("books?"), _ar("كتاب|كتب")),
    "notebook": (_en("notebooks?"), _ar("دفتر|دفاتر")),
    "phone": (_en("phones?|smartphones?|iphones?"), _ar("هاتف|هواتف|جوال|موبايل")),
    "laptop": (_en("laptops?|macbooks?"), _ar("لابتوب|حاسوب|كمبيوتر")),
    "wallet": (_en("wallets?|purses?"), _ar("محفظة|محفظت")),
    "keys": (_en("keys"), _ar("مفتاح|مفاتيح")),
    "hat": (_en("hats?|caps?"), _ar("قبعة|قبعت|كاب")),
    "glasses": (_en("glasses|sunglasses"), _ar("نظارة|نظارت|نظارات")),
    "headphones": (_en("headphones?|headsets?|earphones?|earbuds?|airpods"), _ar("سماعة|سماعت|سماعات")),
    "charger": (_en("chargers?"), _ar("شاحن")),
    "calculator": (_en("calculators?"), _ar("حاسبة|حاسبت")),
    "pencil case": (_en("pencil cases?"), _ar("مقلمة|مقلمت")),
    "lunch box": (_en("lunch ?box(?:es)?"), r"علبة طعام|علبت طعام"),
    "shoes": (_en("shoes?|sneakers?"), _ar("حذاء|احذية|جزمة")),
    "ball": (_en("balls?"), _ar("كرة|كرت")),
    "cup": (_en("cups?|mugs?"), _ar("كوب|اكواب|فنجان")),
    "box": (_en("box(?:es)?"), _ar("صندوق|صناديق")),
    "folder": (_en("folders?"), _ar("مجلد")),
}

PLACES = {
    "table": (_en(r"tables?|desktops?|(?<!front )(?<!help )(?<!information )desks?"), _ar("طاولة|طاولت|طاولات|منضدة")),
    "chair": (_en("chairs?|seats?"), _ar("كرسي|كراسي|مقعد|مقاعد")),
    "sofa": (_en("sofas?|couch(?:es)?"), _ar("اريكة|كنبة|كنب")),
    "bench": (_en("bench(?:es)?"), _ar("دكة")),
    "shelf": (_en("shelf|shelves"), _ar("رف|رفوف")),
    "floor": (_en("floors?|ground|pavement|sidewalk|walkway|tiles?|path"), _ar("ارض|ارضية|رصيف|بلاط|ممر")),
    "stairs": (_en("stairs?|steps?|staircase"), _ar("درج|سلالم|سلم")),
    "door": (_en("doors?|doorway|entrance|exit"), _ar("باب|ابواب|مدخل|مخرج")),
    "window": (_en("windows?|windowsill"), _ar("نافذة|نوافذ|شباك")),
    "wall": (_en("walls?"), _ar("جدار|جدران|حائط")),
    "bin": (_en("bins?|trash can"), r"سلة (?:المهملات|القمامة|النفايات)|سلة مهملات"),
    "left": (_en(r"(?:on|to|at) the (?:far )?left(?! (?:unattended|behind|alone))|left[- ](?:hand )?side|(?:top|bottom|upper|lower)[- ]left"),
             _ar("يسار|يسرى|ايسر")),
    "right": (_en(r"(?:on|to|at) the (?:far )?right|right[- ](?:hand )?side|(?:top|bottom|upper|lower)[- ]right"),
              _ar("يمين|يمنى|ايمن")),
    "centre": (_en(r"cent(?:re|er)|middle"), _ar("وسط|منتصف")),
}

# Where one statement ends and the next begins.
CLAUSES = re.compile(
    r"[.!?؟;؛\n]+(?:\s|$)|\s[–—-]\s"
    r"|\b(?:but|however|although|though|instead|while|whereas)\b|\b(?=only\b)"
    r"|,\s*(?=(?:the|there|it|your|that|this|i|which|and)\b)"
    r"|\band (?=(?:found|saw|it|the|there|your|i)\b)"
    r"|(?<![\u0621-\u064A])(?:و?لكن(?:ي|ني|ه|ها)?|بينما|الا ان|غير ان|بل)(?![\u0621-\u064A])"
    r"|،\s*(?=و?(?:كان|كانت|يوجد|توجد|هناك|اقرب|ظهر|ظهرت|وجد|وجدت|حقيبتك|غرضك)(?![\u0621-\u064A]))",
    re.IGNORECASE,
)
# A clause that says something was not found, or repeats what was asked for.
NOT_A_CLAIM = re.compile(
    r"n['’]t\b|\b(?:no|not|none|nothing|never|neither|nor|without|cannot|unable|unclear|if|whether|"
    r"looking for|(?:searched|looked|checked) for|asked (?:about|for)|you described|you mentioned)\b"
    r"|(?<![\u0621-\u064A])(?:و|ف)?(?:لا|لم|لن|ليس|ليست|لست|بدون|يتعذر|تعذر|اذا|سواء|تبحث|تبحثين|سالت|وصفت|وصفتها)(?![\u0621-\u064A])",
    re.IGNORECASE,
)
HEDGE = re.compile(
    r"\b(?:might|may|could|possibly|perhaps|possible)\b"
    r"|(?<![\u0621-\u064A])(?:و|ف)?(?:قد|ربما|يحتمل|محتمل|محتملة|يمكن)(?![\u0621-\u064A])",
    re.IGNORECASE,
)
FRONT_DESK = re.compile(r"\b(?:front|help|information) desk\b", re.IGNORECASE)


def plain(text: str) -> str:
    """Same letters for the same word: Western digits, no Arabic vowel marks."""
    text = MARKS.sub("", text.translate(DIGITS))
    return text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")


def found_in(text: str, lexicon: dict) -> set[str]:
    return {name for name, patterns in lexicon.items()
            if any(re.search(p, text, re.IGNORECASE) for p in patterns)}


def claims(reply: str, lexicon: dict) -> list[tuple[str, str]]:
    """(detail, clause) for every detail the reply states as true."""
    out = []
    for clause in CLAUSES.split(plain(reply)):
        if clause and not NOT_A_CLAIM.search(clause):
            out += [(name, clause) for name in sorted(found_in(clause, lexicon))]
    return out


def problem_with(reply: str, facts: str) -> str | None:
    """Why a reply must be thrown away, or None if everything in it checks out."""
    said, known = plain(reply), plain(facts)
    claim = FORBIDDEN.search(said) or FORBIDDEN_AR.search(said)
    if claim:
        return f"forbidden claim: {claim.group(0)}"
    times = set(TIME.findall(known))
    for found in TIME.findall(said):
        if found not in times and found.zfill(5) not in times:
            return f"time not in the search result: {found}"
    numbers = set(NUMBER.findall(TIME.sub(" ", known)))
    for found in NUMBER.findall(TIME.sub(" ", said)):
        if found not in numbers:
            return f"number not in the search result: {found}"

    known = FRONT_DESK.sub(" ", known)
    for kind, lexicon in (("colour", COLOURS), ("place", PLACES)):
        allowed = found_in(known, lexicon)
        for name, _ in claims(FRONT_DESK.sub(" ", reply), lexicon):
            if name not in allowed:
                return f"{kind} not in the search result: {name}"
    allowed = found_in(known, ITEMS)
    kind_unknown = bool(re.search(r"\btype unknown\b", known))
    for name, clause in claims(reply, ITEMS):
        if name not in allowed and not (kind_unknown and HEDGE.search(clause)):
            return f"item not in the search result: {name}"
    return None
