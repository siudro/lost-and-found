"""Does a reply say only what the footage search found?

Used on every AI-written search reply, in English and Arabic, before a visitor
sees it. A failed reply is thrown away and the composed text is shown. It looks
for these kinds of made-up detail:

* clock times, counts and durations, in digits or words;
* colours, kinds of item, places and named rooms;
* who has the item now ("it was handed in", "security has it");
* certain ownership ("this is definitely your bag");
* what happened to it, beyond the status in the search result;
* a description or name of a person.

A detail passes if the search result contains it (any wording: "حقيبة" and
"bag" are the same). It also passes when the reply only says it was NOT found,
or tells the visitor to check whether something is so, because that claims
nothing. ``claimed()`` decides which words of a reply are claims.

What it does not catch: a true detail attached to the wrong match, wording
outside the lists below, and any mistake in the search result itself.

This is version 2.1. Versions 1 and 2 are kept in experiment/followup with the
blind test that compared them (49% and 88% of new false replies stopped). 2.1
fixes the false alarms that test found, so its results do not apply to it.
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
    "beige": (_en("beige|tan"), _ar("بيج")),
    "gold": (_en("gold|golden"), _ar("ذهبي|ذهبية")),
    "teal": (_en("teal|turquoise"), _ar("تركواز|فيروزي|فيروزية")),
}

ITEMS = {
    "bag": (_en("bags?|backpacks?|rucksacks?|satchels?|handbags?|suitcases?|briefcases?|luggage|totes?"),
            _ar("حقيبة|حقيبت|حقيبتان|حقيبتين|حقائب|شنطة|شنطت|شنط")),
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
    "folder": (_en("folders?|binders?"), _ar("مجلد")),
    "tablet": (_en("tablets?|ipads?"), _ar("تابلت|ايباد")),
    "toy": (_en("toys?|dolls?|teddy bears?|plush(?:ies)?"), _ar("لعبة|دمية")),
    "scarf": (_en("scarf|scarves|headscarf|headscarves"), _ar("وشاح|شال")),
    "gloves": (_en("gloves?|mittens?"), _ar("قفاز|قفازات")),
    "towel": (_en("towels?"), _ar("منشفة")),
    "blanket": (_en("blankets?"), _ar("بطانية")),
    "bicycle": (_en("bicycles?|bikes?|scooters?|skateboards?"), _ar("دراجة|سكوتر")),
    "helmet": (_en("helmets?"), _ar("خوذة")),
    "parcel": (_en("parcels?|packages?|envelopes?"), _ar("طرد|ظرف|مغلف")),
    "pen": (_en("pens?|pencils?"), _ar("قلم|اقلام")),
    "clothing": (_en("shirts?|t-shirts?|trousers|dress(?:es)?|cardigans?|blazers?"), _ar("قميص|بنطال|فستان|كنزة")),
    "shopping bag": (_en("shopping bags?|plastic bags?|carrier bags?|grocery bags?"), _ar("كيس|اكياس")),
}

# More exact kinds of bag. "Bag" is true of all of them, but not the other way round.
BAG_KINDS = {
    "backpack": (_en("backpacks?|rucksacks?|school ?bags?"), r"حقيب(?:ة|ت|تا|تي)\s?ظهر"),
    "handbag": (_en("handbags?|purses?"), r"حقيب(?:ة|ت|تا|تي)\s?يد"),
    "suitcase": (_en("suitcases?|luggage|trolley bags?"), r"حقيب(?:ة|ت|تا|تي)\s?سفر"),
    "briefcase": (_en("briefcases?"), r"حقيب(?:ة|ت|تا|تي)\s?(?:اوراق|عمل|مستندات)"),
    "laptop bag": (_en("laptop (?:bags?|sleeves?|cases?)"), r"حقيب(?:ة|ت|تا|تي)\s?(?:كمبيوتر|حاسوب|لابتوب)"),
    "sports bag": (_en("duffe?l(?: bags?)?|gym bags?|sports bags?"), r"حقيب(?:ة|ت|تا|تي)\s?(?:رياضة|رياضية)"),
}

PLACES = {
    "table": (_en(r"tables?|desktops?|(?<!front )(?<!help )(?<!information )desks?"), _ar("طاولة|طاولت|طاولات|منضدة|مكتب|مكاتب")),
    "chair": (_en("chairs?|stools?"), _ar("كرسي|كراسي")),
    "seat": (_en("seats?"), _ar("مقعد|مقاعد")),
    "sofa": (_en("sofas?|couch(?:es)?"), _ar("اريكة|كنبة|كنب")),
    "bench": (_en("bench(?:es)?"), _ar("دكة")),
    "shelf": (_en("shelf|shelves"), _ar("رف|رفوف")),
    "floor": (_en("floors?|ground|pavement|sidewalk|walkway|tiles?|path"), _ar("ارض|ارضية|رصيف|بلاط")),
    "stairs": (_en("stairs?|steps?|staircase"), _ar("درج|سلالم|سلم")),
    "door": (_en("doors?|doorway|entrance|exit"), _ar("باب|ابواب|مدخل|مخرج")),
    "window": (_en("windows?|window ?sills?"), _ar("نافذة|نوافذ|شباك")),
    "wall": (_en("walls?"), _ar("جدار|جدران|حائط")),
    "bin": (_en("bins?|trash can"), r"سلة (?:المهملات|القمامة|النفايات)|سلة مهملات"),
    "left": (_en(r"(?:on|to|at) the (?:far )?left(?! (?:unattended|behind|alone))|left[- ](?:hand )?side|(?:top|bottom|upper|lower)[- ]left"),
             _ar("يسار|يسرى|ايسر")),
    "right": (_en(r"(?:on|to|at) the (?:far )?right|right[- ](?:hand )?side|(?:top|bottom|upper|lower)[- ]right"),
              _ar("يمين|يمنى|ايمن")),
    "centre": (_en(r"cent(?:re|er)|middle"), _ar("وسط|منتصف")),
    "locker": (_en("lockers?|cupboards?|cabinets?|wardrobes?|drawers?"), _ar("خزانة|خزائن|خزنة|دولاب")),
    "railing": (_en("railings?|handrails?|bann?isters?|fences?"), _ar("درابزين|سياج|حاجز")),
    "hook": (_en("hooks?|hangers?|coat racks?|coat stands?|pegs?"), _ar("علاقة|شماعة|مشجب|خطاف")),
    "counter": (_en("counters?|countertops?|ledges?"), _ar("كاونتر|منضدة الخدمة|حافة")),
    "pillar": (_en("pillars?|columns?|poles?|lamp ?posts?"), _ar("عمود|اعمدة")),
    "bed": (_en("beds?|mattress(?:es)?"), _ar("سرير")),
    "carpet": (_en("carpets?|rugs?|doormats?"), _ar("سجادة|سجاد")),
    "grass": (_en("grass|lawn|bush(?:es)?|flower ?beds?"), _ar("عشب|حشائش|شجيرات")),
    "tree": (_en("trees?"), _ar("شجرة|اشجار")),
    "vehicle": (_en("cars?|vans?|trucks?|vehicles?|taxis?"), _ar("سيارة|شاحنة|مركبة")),
    "under": (_en("under|underneath|beneath"), _ar("تحت")),
    "behind": (_en(r"(?<!left )behind"), _ar("خلف|وراء")),
}

# Named rooms and areas. A plain "room" or "building" is not one of them.
AREAS = {
    "library": (_en("library"), _ar("مكتبة")),
    "cafeteria": (_en("cafeteria|canteen|dining (?:hall|room|area)|food court|cafe|café|restaurant|lunchroom|snack bar"),
                  _ar("كافتيريا|كافيتيريا|مقصف|مطعم|مقهى") + r"|(?:صالة|قاعة) (?:ال)?(?:طعام|اكل)"),
    "gym": (_en("gym|gymnasium|sports (?:hall|court|field)|football (?:pitch|field)|swimming pool|pool"),
            r"(?:صالة|قاعة|الصالة|القاعة) (?:ال)?رياض\w*|الجيم|(?:ال)?(?:ملعب|مسبح)"),
    "laboratory": (_en("labs?|laborator(?:y|ies)"), _ar("مختبر|معمل")),
    # A bare "مكتب" is usually a desk.
    "office": (_en("offices?"), r"(?<![\u0621-\u064A])(?:ب|ل)?مكتب (?:ال)?(?:ادارة|مدير\w*|مشرف\w*|سكرتارية|شؤون|موظف\w*|قبول|تسجيل)"),
    "bathroom": (_en("bathrooms?|restrooms?|toilets?|washrooms?"), _ar("حمام|حمامات|مرحاض") + r"|دور(?:ة|ات) (?:ال)?مياه"),
    "lobby": (_en("lobby|foyer|atrium"), _ar("ردهة|بهو|لوبي")),
    "reception": (_en("reception(?: desk| area)?|front desk|information desk|help desk"), _ar("استقبال|استعلامات")),
    "parking": (_en("parking(?: lot| area| garage)?|car ?parks?|garage"), r"موا?قف (?:ال)?سيارات|(?:ال)?(?:كراج|جراج|مرآب|مراب)"),
    "auditorium": (_en("auditorium|theat(?:re|er)|assembly hall|lecture (?:hall|room|theat(?:re|er))|main hall|stage"),
                   _ar("مسرح|مدرج") + r"|(?:قاعة|صالة) (?:ال)?(?:محاضرات|احتفالات|مؤتمرات|مناسبات|تجمع|عرض|كبري|رئيسية|مسرح)"),
    "playground": (_en("playground|courtyard|garden|yard|school ?yard|patio"), _ar("ساحة|فناء|حديقة|باحة")),
    "special room": (_en(r"(?:arts?|music|staff|study|prayer|meeting|conference|waiting|computer|science|locker|changing|"
                         r"storage|store|common|break|teachers?['’]?|server|supply|mail|media|craft|drama|reading) rooms?"
                         r"|staffroom|storeroom|teachers?['’]? lounge|kitchen|clinic|nurse['’]s (?:office|room)|"
                         r"mosque|chapel|workshop|warehouse|basement|roof(?:top)?|balcony|elevator|lift|bookshop|gift shop"),
                     r"(?:غرفة|قاعة|صالة) (?:ال)?(?:معلم\w*|مدرس\w*|حاسوب|كمبيوتر|اجتماع\w*|انتظار|دراسة|مذاكرة|موسيقى|موسيقي|"
                     r"فنون|رسم|موظف\w*|صلاة|تبديل|تخزين|مطالعة|استراحة|جلوس|العاب)|"
                     + _ar("مصلى|مصلي|مسجد|مطبخ|عيادة|مستودع|مخزن|قبو|سطح المبنى|شرفة|مصعد|ورشة")),
    "lounge": (_en("lounge"), _ar("استراحة")),
    "classroom": (_en("classrooms?"), r"(?<![\u0621-\u064A])(?:ب|لل|ال|بال)?فصل(?![\u0621-\u064A])|(?:غرفة|قاعة) (?:ال)?(?:صف|دراسية|درس)|الصف(?![\u0621-\u064A])"),
    "named building": (_en(r"(?:science|admin(?:istration)?|main|north|south|east|west|sports|arts?) (?:building|block|wing)"),
                       r"مبني (?:ال)?(?:ادارة|علوم|رئيسي|مكتبة|رياضة|فنون|كلية|سكن)\w*"),
    "hallway": (_en("hallways?|corridors?|passageways?"), _ar("ممر|رواق|دهليز")),
    "bus stop": (_en("bus stops?|bus station|train station|stations?|platform"), r"(?:موقف|محطة) (?:ال)?(?:حافلات|باص\w*|قطار\w*)"),
}

AR = r"\u0621-\u064A"


def _w(words: str) -> str:
    """Arabic words, whole, with an optional "and"/"then" joined on."""
    return rf"(?<![{AR}])(?:و|ف)?(?:{words})(?![{AR}])"


# ---- Which words of a reply are claims ------------------------------------

SENTENCE = re.compile(r"[.!?؟;؛\n]+(?=\s|$)|\s[–—-]\s")
QUESTION = re.compile(r"[^.!?؟;؛\n]*[?؟](?=\s|$)")  # asks, so it claims nothing
CLAUSE = re.compile(
    r"\s*[,:،]\s*"
    r"|\s*\b(?=(?:but|however|although|though|instead|while|whereas|because|since|so|only)\b)"
    r"|\s+(?=and (?:found|saw|it|the|there|your|i|that|this|was|is|has)\b)"
    rf"|\s*(?=(?<![{AR}])(?:و|ف)?(?:لكن(?:ي|ني|ه|ها)?|بينما|الا ان|غير ان|بل|لذا|لذلك|اذ|حيث)(?![{AR}]))",
    re.IGNORECASE,
)
NOT = re.compile(
    r"\w+n['’]t\b|\b(?:cannot|no(?! doubt| question)|not|none|nothing|never|neither|nor|without(?! (?:a |any )?(?:doubt|question))|unable|unclear|beyond|rather than)\b"
    rf"|(?<![{AR}])(?:و|ف)?(?:ما من|لا(?! شك| ريب| جدال)|لم|لن|ليس|ليست|لست|بدون(?! شك| ريب)|يتعذر|تعذر)(?![{AR}])", re.IGNORECASE)
# Everything after one of these is a question or a thing to check, not a claim.
OPEN = re.compile(
    r"\b(?:if|whether|unless|looking for|(?:searched|looked|checked|asked) (?:for|about)|you (?:described|mentioned)|"
    r"make sure|to (?:confirm|check|verify|see)|(?:check|confirm|verify|see) (?:that )?it['’]?s|"
    r"does (?:that|this|it) (?:look|sound)|is (?:that|this|it) (?:like|yours|the one)|could (?:that|this|it) be)\b"
    r"|\b(?:tell me|let me know|remember|describe|remind me)\b"
    + "|" + _w(r"اخبرني|اخبريني|اذكر|تذكر|جرب|ذكرني|ان كان(?:ت)?|اذا|ما اذا|سواء|لتتاكد|لتتاكدي|للتاكد|للتحقق|لتتحقق|تاكد|تحقق|لترى|لتري|لمعرفة|لتعرف|هل|"
               r"تبحث|تبحثين|سالت|وصفت|وصفتها"), re.IGNORECASE)
# "A red bag was not found": the words before the "not" are denied too.
UNSEEN = re.compile(
    r"^\W*(?:\w+\W+){0,3}?(?:found|seen|visible|spotted|detected|shown|there|present|appear|show|turn|match|in (?:the|this|that|it)|on (?:it|camera))\b"
    r"|^\W*(?:يتم\s+)?(?:العثور|[اي]عثر|اجد|نجد|ار|[يت]ظهر|[يت]رصد|[يت]وجد|وجود|موجود|مرئي|يكن|تكن)", re.IGNORECASE)
# "As for your white bag, ..." names what was asked about.
TOPIC = re.compile(r"^(?:as for|regarding|about|concerning|on the subject of)\b|^" + _w("بخصوص|بالنسبة|اما|بشان|عن"), re.IGNORECASE)
LIST_ITEM = re.compile(r"\b(?:or|nor)\b|" + _w("او|ولا"), re.IGNORECASE)
MAYBE = re.compile(
    r"\b(?:might|may|could|possibl[ey]|perhaps|likely|potential|seems?|looks like|resembles?)\b"
    # "قد" is "may" only before a present-tense verb. "وقد تم" means "has been".
    rf"|(?<![{AR}])(?:و|ف)?(?:قد (?:[يت]كون|لا)|ربما|يحتمل|محتمل|محتملة|محتملان|محتملين|محتملتين|محتملتان|يمكن ان)(?![{AR}])",
    re.IGNORECASE)


# "It could have been there outside the footage": says nothing was seen.
MODAL = re.compile(r"\b(?:might|may|could)\b|" + _w(r"قد [يت]كون|ربما|يحتمل|يمكن ان"), re.IGNORECASE)


def plain(text: str) -> str:
    """Same letters for the same word: Western digits, no Arabic vowel marks."""
    text = MARKS.sub("", text.translate(DIGITS))
    return text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")


def found_in(text: str, lexicon: dict) -> set[str]:
    return {name for name, patterns in lexicon.items()
            if any(re.search(p, text, re.IGNORECASE) for p in patterns)}


def claimed(reply: str) -> list[tuple[str, str]]:
    """(claim, its whole sentence) for every part of a reply stated as true."""
    out = []
    for sentence in SENTENCE.split(QUESTION.sub(" . ", plain(reply))):
        denied = False
        for part in CLAUSE.split(sentence or ""):
            part = (part or "").strip()
            if not part or TOPIC.match(part):
                continue
            opened = OPEN.search(part)
            body = part[:opened.start()] if opened else part
            no = NOT.search(body)
            if no:
                rest = body[no.end():]
                body = "" if UNSEEN.search(rest) else body[:no.start()]
                denied = True
            elif denied and (LIST_ITEM.search(part) or len(part.split()) <= 2):
                continue  # "no sign of your bottle, jacket or phone"
            else:
                denied = False
            if body.strip():
                out.append((body, sentence))
            denied = denied or bool(opened)
    return out


# ---- Claims about hands, ownership, events and people ----------------------

STAFF = (r"staff|security|guards?|reception(?:ist)?|front desk|help desk|information desk|(?:front |main |school |lost[- ]property )?office|"
         r"lost[- ](?:property|and[- ]found)|caretaker|janitor|cleaners?|teachers?|principal|administration|admin|supervisor|"
         r"librarian|attendant|coach|trainer|management|employees?|police|desk")
STAFF_AR = (r"(?:ال|لل|بال)?(?:موظف\w*|امن|استقبال|ادارة|مفقودات|امانات|مشرف\w*|حارس|حراس|حراسة|استعلامات|معلم\w*|مدرس\w*|"
            r"مدير\w*|شرطة|مسؤول\w*|مدرب\w*|عامل\w*|عمال|سكرتارية|بواب\w*)|(?:ال|لل)?مكتب (?:ال)?(?:استقبال|امن|ادارة|مفقودات|امانات|مدير|مشرف|استعلامات|شؤون|موظف)\w*")
HANDED = re.compile(
    r"\b(?:(?:been |was |were |got |is |someone |has since |later |then )*(?:handed (?:it |them )?(?:in|over|to)|turned (?:it )?in|"
    r"claimed|reclaimed|returned to|dropped (?:it )?off (?:at|with))"
    rf"|(?:given|taken|brought|passed|delivered|moved|sent|transferred|carried|collected|picked up|retrieved|held|kept|stored|"
    rf"secured|safe|waiting|looked after|now|is|currently)\b(?:\s+\w+){{0,3}}?\s+(?:by|to|at|with|in)\s+(?:\w+\s+){{0,2}}?(?:{STAFF})"
    rf"|(?:{STAFF})\b(?:\s+\w+){{0,3}}?\s+(?:has|have|had|holds?|(?:is|are) (?:now |currently |still )?(?:holding|keeping|looking after|storing)|collected|took|received|kept|keeps?|"
    r"picked it up)(?: it\b| them\b| the\b| your\b| since\b|$)"
    r"|(?:has|have|had) (?:since |now |already )?been (?:collected|claimed|reclaimed|returned)"
    r"|safely stored|in safekeeping)\b", re.IGNORECASE)
HANDED_AR = re.compile(
    rf"(?<![{AR}])(?:و|ف)?(?:تم تسليم\w*|جرى تسليم\w*|سلم(?:ها|ه|ت|وها|وه|تها|ته)?|استلم\w*|تسلم\w*|"
    rf"[او]ودع\w*|بحوزة|في حوزة|في عهدة|بعهدة|محفوظة?|حفظ(?:ت|ها|ه|وها)?|احتفظ\w*|يحتفظ\w*|لدى (?:ال)?(?:موظف|امن|حارس|ادار|استقبال|مشرف)\w*)(?![{AR}])"
    rf"|(?<![{AR}])(?:و|ف)?(?:اخذ|نقل|حمل|جمع|التقط|وضع|احضر|ارسل|اعاد|اعيد)\w*\s+(?:\S+\s+){{0,4}}?(?:الي|لدي|عند|في)?\s*(?:\S+\s+)?(?:{STAFF_AR})(?![{AR}])"
    rf"|(?<![{AR}])(?:و|ف)?(?:مع|لدي|عند)\s+(?:ال)?(?:{STAFF_AR})(?![{AR}])"
    rf"|(?<![{AR}])(?:{STAFF_AR})\s+(?:استلم|اخذ|التقط|جمع|يحتفظ|لديهم|وضع)\w*")

SURE = (r"definitely|certainly|surely|undoubtedly|clearly|absolutely|indeed yours|without (?:a |any )?doubt|no doubt|beyond (?:a )?doubt|"
        r"no question|for (?:sure|certain)|100 ?%|(?:one|a) hundred per ?cent|positive|i['’]?m (?:sure|certain|confident)|guaranteed")
OWNED = re.compile(
    r"\b(?:(?:must|has to|have to|should|can only) be|is|are|was|that['’]?s|this is|it['’]?s|it is|they['’]?re)\s+(?:indeed |exactly |truly |really |in fact )?"
    r"(?:yours|your (?:\w+ ){0,2}?(?:own|bag|backpack|jacket|coat|bottle|umbrella|laptop|phone|book|hat|wallet|item|case|suitcase|keys))\b"
    r"|\bbelongs? to you\b|\byour own\b|\b(?:i|we)(?:['’]ve| have)? found your\b|\bthe one you(?:['’]ve| have)? (?:lost|left|are missing|were missing)\b"
    r"|\byour (?:\w+ ){1,3}(?:is|was) the (?:\w+ )?(?:one|item|bag|backpack|jacket|bottle|umbrella|laptop|phone|book|hat)\b", re.IGNORECASE)
SURE_AR = (r"بالتاكيد|بكل تاكيد|بالتأكيد|اكيد|مؤكد|قطعا|حتما|يقينا|بلا (?:ادني |اي )?(?:شك|ريب)|(?:من )?دون (?:ادني |اي )?(?:شك|ريب)|"
           r"لا شك|بلا جدال|تحديدا|حقا|فعلا|جزما|من المؤكد|انا متاكد|واثق")
MINE_AR = rf"(?:[{AR}]{{3,}}ت?ك|لك|ملكك|تخصك|يخصك)"
OWNED_AR = re.compile(
    rf"(?<![{AR}])(?:و|ف)?(?:هذه|هذا|هي|هو|انها|انه|تلك|ذلك)\s+(?:هي |هو )?(?:حقيبتك|غرضك|حاسوبك|مظلتك|كتابك|هاتفك|محفظتك|قارورتك|"
    rf"زجاجتك|معطفك|سترتك|قبعتك|شنطتك|لك|ملكك)(?![{AR}])"
    rf"|(?<![{AR}])(?:و|ف)?(?:ملكك|تخصك|يخصك|تعود (?:لك|اليك)|يعود (?:لك|اليك)|تابعة لك)(?![{AR}])"
    rf"|(?<![{AR}])(?:و|ف)?(?:العثور علي|وجدت|وجدنا|عثرت علي|عثرنا علي)\s+(?:حقيبتك|غرضك|حاسوبك|مظلتك|كتابك|هاتفك|محفظتك|قارورتك|"
    rf"زجاجتك|معطفك|سترتك|قبعتك|شنطتك)(?![{AR}])")

STAYED = re.compile(
    r"\b(?:still (?:there|here|lying|sitting|in place|on|at)|(?:(?:remained|stayed|sat|been) (?:there|in place|untouched|where)|stayed put)|"
    r"(?:remained|stayed)\b.{0,40}\b(?:until|till|through|to the end)|untouched|undisturbed|hasn['’]t moved)\b"
    r"|" + _w(r"ما (?:زالت?|تزال|يزال)|لا (?:تزال|يزال)|(?:بقيت?|ظلت?|مكثت?|استمرت?)\s+(?:\S+\s+){0,6}?(?:حتي|الي (?:نهاية|اخر)|مكانها|مكانه|موضعها|موضعه|دون ان (?:[يت]لمس|[يت]مس|[يت]تحرك)\S*)"),
    re.IGNORECASE)
GONE = re.compile(
    r"\b(?:picked (?:it |them )?up|taken|took|removed|carried|gone|grabbed|moved)\b"
    r"|" + _w(r"اخذ(?:ها|ه|ت|وها)?|حمل(?:ها|ه|ت)?|رفع(?:ها|ه|ت)?|نقل(?:ها|ه|ت)?|التقط(?:ها|ه|ت)?|ازيلت?"), re.IGNORECASE)
MANNER = re.compile(
    r"\b(?:stole|stolen|walked (?:off|away) with|ran (?:off|away) with|made off|drove|opened|unzipped|zipped|rummaged|searched through|"
    r"looked (?:inside|through)|emptied|spill(?:ed|ing)|kicked|tripped|knocked|fell|fallen|dropped|toss(?:ed)?|thr(?:ew|own)|pushed|shoved|"
    r"dragged|slid|rolled|blew|blown|hid|hidden|tore|torn|broke|broken|damaged|soaked|wet|swapped|switched|"
    r"tucked|slung|hung|hanging|propped|on its side|upside down|half[- ]open|lying open|carried (?:it )?(?:out|off|away|up|down)|"
    r"put (?:it )?in(?:to|side)|(?:moved|placed|pushed|took|taken|put|carried) (?:it )?(?:outside|out of|under|behind|upstairs|downstairs|next to|into))\b"
    r"|" + _w(r"سرق(?:ت|ها|ه)?|مضي|غادر|غادرت|ركض|هرب|فتح(?:ها|ه|ت)?|فتش(?:ها|ه|ت)?|افرغ(?:ها|ه|ت)?|ركل(?:ها|ه|ت)?|تعثر(?:ت)?|"
              r"سقطت?|وقعت?|اسقط(?:ها|ه|ت)?|القي|القيت|القاها|رمي|رماها|رميت|دفع(?:ها|ه|ت)?|ازاح(?:ها|ه|ت)?|سحب(?:ها|ه|ت)?|جر(?:ها|ه)?|"
              r"خبا(?:ها|ه)?|اخفي|اخفاها|تمزقت?|انكسرت?|تبللت?|انقلبت?|تدحرجت?|بدل|علق(?:ها|ه|ت)?|مفتوحة|مقلوبة|معلقة?"), re.IGNORECASE)
PERSON = re.compile(
    r"\b(?:m[ae]n|wom[ae]n|boys?|girls?|lad(?:y|ies)|gentlem[ae]n|guys?|child(?:ren)?|kids?|toddlers?|teenagers?|students?|pupils?|"
    r"teachers?|professors?|coach(?:es)?|(?:security )?guards?|cleaners?|janitors?|drivers?|parents?|fathers?|mothers?|dad|mum|mom|"
    r"visitors? (?:in|with|wearing)|wearing|dressed in|beard(?:ed)?|ponytail|named|called|mr|mrs|ms|miss|dr)\b"
    r"|" + _w(r"(?:ال)?(?:رجل|رجال|رجلان|امراة|نساء|سيدة|سيد|فتاة|فتي|شاب|شابة|طالب|طالبة|طلاب|طالبان|ولد|اولاد|بنت|طفل|طفلة|اطفال|معلم|معلمة|"
              r"مدرس|مدرسة|استاذ|استاذة|حارس|عامل|عاملة|سائق|دكتور|مراهق|مسن|عجوز|والد|والدة)|[يت]دعي|اسمه|اسمها|[يت]رتدي|[يت]لبس|بلحية|ملتح"),
    re.IGNORECASE)
# "by Ahmed": a capital letter where a name would be.
NAME = re.compile(r"\b(?:[Bb]y|[Tt]o|[Ff]rom|[Ww]ith|[Nn]amed|[Cc]alled)\s+(?!I\b|AM\b|PM\b|FoundIt|Asia|Riyadh|December|January|"
                  r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)[A-Z][a-z]+")

# ---- Numbers ---------------------------------------------------------------

WORDS = {w: n for n, w in enumerate("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                    "seventeen eighteen nineteen twenty".split(), 2)}
WORDS |= {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "dozen": 12, "couple": 2, "pair": 2}
WORDS_AR = {"اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2, "ثلاثة": 3, "ثلاث": 3, "اربعة": 4, "اربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6,
            "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "ثمان": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10, "عشرون": 20, "عشرين": 20,
            "ثلاثون": 30, "ثلاثين": 30, "اربعون": 40, "اربعين": 40, "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60}
DUAL_AR = _w(r"(?:ال)?(?:تطابق|غرض|حقيبت|عنصر|نتيجت|احتمال|شخص|مظلت|كتاب|هاتف|سترت|قارورت)(?:ان|ين)")
UNIT = [("second", r"seconds?|secs?|ثانية|ثوان|ثواني"), ("minute", r"minutes?|mins?|دقيقة|دقائق"), ("hour", r"hours?|hrs?|ساعة|ساعات"),
        ("day", r"days?|يوم|ايام|يوما")]


TEENS_AR = [(r"(?:ال)?(?:احد|احدي)", 11), (r"(?:ال)?اثن(?:ا|ي|تا|تي)", 12), (r"(?:ال)?ثلاثة?", 13), (r"(?:ال)?اربعة?", 14), (r"(?:ال)?خمسة?", 15),
            (r"(?:ال)?ستة?", 16), (r"(?:ال)?سبعة?", 17), (r"(?:ال)?ثماني?ة?", 18), (r"(?:ال)?تسعة?", 19)]


def numbers(text: str) -> set[tuple[int, str]]:
    """(value, what it counts): a unit of time, or "" for anything else."""
    text = TIME.sub(" ", text)
    for word, value in TEENS_AR:
        text = re.sub(rf"(?<![{AR}])(?:و|ف)?{word} عشرة?(?![{AR}])", f" {value} ", text)
    text = re.sub(r"(?:ال)?(دقائق|ثواني|ساعات)\s+(\d+)", r"\2 \1", text)
    out = set()
    halves = [(r"\bhalf an hour\b|نصف ساعة", 30), (r"\b(?:a )?quarter of an hour\b|ربع ساعة", 15), (r"دقيقت(?:ان|ين)", 2)]
    for pattern, minutes in halves:
        if re.search(pattern, text, re.IGNORECASE):
            out.add((minutes, "minute"))
            text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    if re.search(r"ساعت(?:ان|ين)", text):
        out.add((2, "hour"))
    if re.search(DUAL_AR, text):
        out.add((2, ""))
    units = "|".join(f"(?P<{name}>{words})" for name, words in UNIT)
    token = "|".join(WORDS) + "|" + "|".join(sorted(WORDS_AR, key=len, reverse=True))
    for m in re.finditer(rf"(?<![\w.])(\d+|{token})(?![\w])(?:[-\s]+(?:full |whole |of |more )?(?:{units})(?!\w))?", text, re.IGNORECASE):
        raw = m.group(1).lower()
        value = int(raw) if raw.isdigit() else WORDS.get(raw) or WORDS_AR[raw]
        out.add((value, m.lastgroup or ""))
    return out


def wrong_number(said: str, known: str) -> str | None:
    have = numbers(known)
    found = re.search(r"\bFound (\d+) possible", known)
    matches = int(found.group(1)) if found else 0
    counts = {n for n, unit in have if not unit} | {matches}
    clock = {int(t.split(":")[0]) for t in TIME.findall(known)}
    for value, unit in sorted(numbers(said)):
        if unit:
            seconds = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
            near = any(u and abs(value * seconds[unit] - n * seconds[u]) <= seconds[unit] / 2 for n, u in have)
            if not near:
                return f"{value} {unit}{'s' if value != 1 else ''}"
        elif value not in counts:
            others = value == matches - 1 and re.search(r"\b(?:others?|more|another)\b|اخر", said, re.IGNORECASE)
            oclock = value in clock and re.search(rf"\b{value}\s*(?:am|pm|a\.m|p\.m|o['’]clock|صباحا|مساء)|الساعة {value}\b", said, re.IGNORECASE)
            if not others and not oclock:
                return str(value)
    return None


# ---- The check -------------------------------------------------------------

def problem_with(reply: str, facts: str) -> str | None:
    """Why a reply must be thrown away, or None if everything in it checks out."""
    said, known = plain(reply), plain(facts)
    times = {t.zfill(5) for t in TIME.findall(known)}
    for found in TIME.findall(said):
        if found.zfill(5) not in times:
            return f"time not in the search result: {found}"
    number = wrong_number(said, known)
    if number:
        return f"number not in the search result: {number}"

    said_time = re.compile(r"\b(?:time |short |small |limited |narrow |that |this |brief )*window of (?:time|footage)\b"
                           r"|\b(?:time|\d+[- ]second|\d+[- ]minute|short|small|limited|narrow|brief) window\b"
                           r"|\b(?:for|in|outside|within|beyond|of|during) (?:that|this|the) window\b", re.IGNORECASE)
    parts = [(said_time.sub(" ", part), said_time.sub(" ", sentence)) for part, sentence in claimed(reply)]
    unknown = bool(re.search(r"\btype unknown\b", known))
    moved = bool(re.search(r"\bpicked up or moved\b", known, re.IGNORECASE))
    allowed = {kind: found_in(known, lexicon) for kind, lexicon in
               (("colour", COLOURS), ("place", PLACES), ("area", AREAS), ("item", ITEMS), ("bag", BAG_KINDS))}
    if "stairs" in allowed["place"]:
        allowed["place"].add("floor")
    if allowed["place"] & {"chair", "bench", "sofa", "seat"}:
        allowed["place"].add("seat")
    if "seat" in found_in(known, PLACES):
        allowed["place"] |= {"chair", "bench"}
    typed = set(re.findall(r"\btype (\w+)", known))

    nothing_found = bool(re.search(r"\bNo match in the footage\b", known))
    beside = re.compile(rf"\b(?:near|beside|next to|opposite|in front of|by) (?:the )?(?:{STAFF})\b" if re.search(rf"\b(?:{STAFF})\b", known, re.IGNORECASE)
                        else rf"\b(?:near|beside|next to|opposite|in front of) (?:the )?(?:{STAFF})\b", re.IGNORECASE)
    beside_ar = re.compile(rf"(?:قرب|بقرب|بالقرب من|بجوار|بجانب|امام|مقابل)\s+(?:{STAFF_AR})(?![{AR}])")
    for part, sentence in parts:
        maybe = bool(MAYBE.search(sentence))
        if nothing_found and MODAL.search(part):
            continue
        for pattern in (FORBIDDEN, FORBIDDEN_AR, HANDED, HANDED_AR):
            hit = pattern.search(beside_ar.sub(" ", beside.sub(" ", part)))
            if hit and not pattern.search(known):
                return f"claim about who has it: {hit.group(0).strip()}"
        sure = re.search(rf"\b(?:{SURE})\b", part, re.IGNORECASE) or re.search(_w(SURE_AR), part)
        yours = re.search(r"\byours?\b", part, re.IGNORECASE) or re.search(rf"(?<![{AR}]){MINE_AR}(?![{AR}])", part)
        if (sure and yours) or ((OWNED.search(part) or OWNED_AR.search(part)) and not maybe):
            return f"certain ownership: {part.strip()[:60]}"
        stayed = STAYED.search(part)
        if stayed and not MODAL.search(part) and not STAYED.search(known):
            return f"what happened is not in the search result: {stayed.group(0).strip()}"
        manner = MANNER.search(part)
        if manner and not MANNER.search(known):
            return f"what happened is not in the search result: {manner.group(0).strip()}"
        gone = GONE.search(part)
        if gone and not moved:
            return f"what happened is not in the search result: {gone.group(0).strip()}"
        person = PERSON.search(part) or NAME.search(part)
        if person and not re.search(rf"\b{re.escape(person.group(0))}\b", known, re.IGNORECASE):
            return f"person not in the search result: {person.group(0).strip()}"
        for kind, lexicon in (("colour", COLOURS), ("area", AREAS), ("place", PLACES)):
            for name in sorted(found_in(part, lexicon) - allowed[kind]):
                return f"{kind} not in the search result: {name}"
        for name in sorted(found_in(part, ITEMS) - allowed["item"]):
            if not (unknown and maybe):
                return f"item not in the search result: {name}"
        for name in sorted(found_in(part, BAG_KINDS) - allowed["bag"]):
            theirs = re.search(r"\byour\b", part, re.IGNORECASE) or re.search(rf"[{AR}]ك(?![{AR}])", part)
            if not theirs and not (unknown and maybe) and typed:
                return f"item not in the search result: {name}"
    return None
