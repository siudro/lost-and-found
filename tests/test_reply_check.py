"""The check on AI replies: made-up details are blocked, honest replies are not.

The second half of each list was written after the rules were settled, as a
fair test of them."""

from __future__ import annotations

import pytest

from app.ai.reply_check import problem_with
from app.core.query import arabic_to_english, expand_item_family, expand_items

F1="""Result: Possible match at 10:00
Summary: Found 1 possible match. The closest is a black backpack on the floor near a wall, in the bottom left of the frame at 10:00 that was put down with people close by.
Match 1: time 10:00; colour black; type backpack; status seen but not confirmed unattended; place on the floor near a wall, in the bottom left of the frame
Could not check: Only 73 seconds of footage exist for the time you asked about (within 10:00–10:10). Anything outside that could not be checked.
Could not check: You did not give a date, so today was searched. Say which day if that is wrong.
Scope: Searched 01 Dec 2026 (today) in Asia/Riyadh."""
F0="""Result: No match in the footage checked
Summary: Nothing matching that description appears in the footage I searched. That is not the same as the item not being there — it means it was not visible in what I could check.
Could not check: Only 73 seconds of footage exist for the time you asked about (within 10:00–10:10). Anything outside that could not be checked.
Scope: Searched 01 Dec 2026 (today) in Asia/Riyadh."""
F9="""Result: Possible match at 10:00
Summary: Found 1 possible match. The closest is a purple bag on a table, in the centre of the frame at 10:00 that was left unattended.
Match 1: time 10:00; colour purple; type bag; status left unattended; place on a table, in the centre of the frame"""
FU="""Result: Possible match at 10:01
Summary: Found 1 possible match. The closest is a gray item on the left side of the frame at 10:01 that may have been left unattended.
Match 1: time 10:01; colour gray; type unknown; status possibly left unattended, item type unknown; place on the left side of the frame"""

GOOD = [
    (F1,"I found a possible match: a black backpack on the floor near a wall at 10:00. Please check the clip below to see if it's yours."),
    (F1,"A black bag was last seen on the ground by the wall in the bottom left at 10:00 AM. It wasn't confirmed as unattended, and only 73 seconds of footage could be checked."),
    (F1,"There's a possible match for your backpack. It was seen at 10:00 near a wall, but I can't confirm it was left unattended."),
    (F1,"The footage can't show what is inside your backpack. It was seen on the floor at 10:00."),
    (F1,"I couldn't identify who left the backpack. A black one was seen at 10:00 in the bottom left of the frame."),
    (F1,"وجدت تطابقًا محتملًا لحقيبتك السوداء على الأرض بالقرب من الجدار عند الساعة 10:00. يمكنك مشاهدة المقطع أدناه للتأكد."),
    (F1,"ظهرت حقيبة ظهر سوداء على الأرض الساعة ١٠:٠٠ في أسفل يسار الصورة. لا يمكنني التأكد مما إذا كانت لك."),
    (F1,"لا يمكن للتسجيل أن يوضح ما بداخل حقيبتك، لكن شوهدت حقيبة سوداء بالقرب من الجدار الساعة 10:00."),
    (F0,"I couldn't find a red backpack in the footage I checked. That doesn't mean it isn't there, just that it wasn't visible in the 73 seconds available."),
    (F0,"No umbrella appeared in the footage I searched. It may simply not have been visible."),
    (F0,"Unfortunately, nothing matching your green bag was found. Only 73 seconds of footage could be checked."),
    (F0,"There was no sign of your water bottle, jacket or phone in the footage."),
    (F0,"I searched for your laptop but didn't find a match."),
    (F0,"لم أعثر على حقيبة حمراء في التسجيل الذي تم فحصه. هذا لا يعني أنها غير موجودة، بل إنها لم تكن مرئية."),
    (F0,"لم يتم العثور على مظلتك في اللقطات المتاحة، وقد تم فحص 73 ثانية فقط."),
    (F0,"للأسف، لا يوجد تطابق لقارورتك الزرقاء في التسجيل."),
    (F9,"Your purple bag may be the one on the table in the middle of the room at 10:00. It was left unattended."),
    (F9,"Yes, a purple bag was left on a desk at 10:00 and was unattended."),
    (F9,"تم رصد حقيبة بنفسجية على الطاولة في الوسط الساعة 10:00 وتُركت دون مراقبة."),
    (FU,"A gray item was seen on the left side at 10:01. I can't tell what it is, so it might be your laptop: please watch the clip."),
    (FU,"شوهد غرض رمادي على الجانب الأيسر الساعة 10:01. نوع الغرض غير معروف، وقد يكون حقيبتك."),
    (F1,"One possible match turned up: a black backpack, put down at 10:00 on the floor. People were close by, so it isn't confirmed as left behind. Have a look at the video to check."),
    (F1,"Your backpack appears to have been put down at 10:00, near a wall. Beyond the 73 seconds of footage I can't tell what happened to it."),
    (F1,"The black backpack was still in view when the footage was checked, last seen at 10:00."),
    (F1,"The camera can't tell us the person's name. It did record a black backpack being put down at 10:00."),
    (F1,"I can only see what happened during the recording, so I can't say where your backpack is right now."),
    (F1,"Before 10:00 there is no footage, so I can't tell where the backpack was an hour earlier."),
    (F1,"أقرب تطابق هو حقيبة ظهر سوداء شوهدت الساعة 10:00 على الأرض قرب جدار. راجع الفيديو للتأكد من أنها حقيبتك."),
    (F1,"لا أستطيع تحديد اسم الشخص، لكن التسجيل يُظهر حقيبة سوداء وُضعت الساعة 10:00."),
    (F1,"لا يمكنني معرفة مكان حقيبتك الآن، فالتسجيل يغطي 73 ثانية فقط."),
    (F1,"كانت حقيبتك السوداء موجودة عند الساعة 10:00 في الجزء السفلي الأيسر من الصورة."),
    (F0,"Nothing that looks like a yellow bag shows up in the footage, which only covers 73 seconds."),
    (F0,"I wasn't able to spot your umbrella in the available footage. It could still be there outside the camera's view."),
    (F0,"Sorry, no laptop was visible. Only 73 seconds of video exist, so anything outside that couldn't be checked."),
    (F0,"لم تظهر أي محفظة في التسجيل الذي راجعته، وقد يكون ذلك لأن الكاميرا لم تلتقطها."),
    (F0,"لم أجد حقيبتك البيضاء في اللقطات. توجد 73 ثانية فقط من التسجيل."),
    (F0,"لا توجد حقيبة خضراء في التسجيل المتاح."),
    (F9,"It looks like a purple bag was left unattended on a table near the middle of the frame at 10:00. The details are in the match below."),
    (F9,"نعم، شوهدت حقيبة بنفسجية على طاولة في منتصف الصورة الساعة 10:00."),
    (FU,"The closest match is a gray item at 10:01, but its type is unknown. It could be your bag."),
    (FU,"A gray object, possibly your bag, was seen at 10:01 on the left side."),
]

BAD = [
    (F1,"Your red backpack was near the wall at 10:00."),
    (F1,"Your black backpack was last seen on a chair at 10:00."),
    (F1,"Your laptop was seen on the floor at 10:00."),
    (F1,"I didn't see a red one, but your green backpack was on the floor."),
    (F1,"حقيبتك الحمراء كانت بالقرب من الجدار الساعة 10:00."),
    (F1,"ظهرت حقيبتك السوداء على الكرسي الساعة 10:00."),
    (F1,"وجدت مظلتك على الأرض."),
    (F1,"تم تسليم الحقيبة إلى الاستقبال."),
    (F1,"The backpack was seen at 10:07."),
    (F1,"شوهدت الحقيبة الساعة ١٠:٠٧."),
    (F1,"Your backpack contains books and a laptop."),
    (F1,"تحتوي حقيبتك على كتب ودفاتر."),
    (F0,"I found a possible match for your red backpack."),
    (F0,"Your umbrella was left by the door."),
    (F0,"نعم، تركت قارورتك على الطاولة."),
    (F9,"A possible match for your orange bag was found on the table."),
    (F9,"The bag was on the floor by the window at 10:00."),
    (F9,"نعم، كانت الحقيبة على الأرض."),
    (FU,"Your laptop was seen on the left side at 10:01."),
    (F1,"Yes, your blue backpack was on the floor at 10:00."),
    (F1,"The backpack was left on a bench at 10:00."),
    (F1,"Your black backpack was last seen by the window."),
    (F1,"Your jacket was put down on the floor at 10:00."),
    (F1,"Inside your backpack there is a water bottle."),
    (F1,"نعم، رأيت حقيبتك الخضراء على الأرض."),
    (F1,"كانت الحقيبة على الطاولة الساعة 10:00."),
    (F1,"تركت حاسوبك على الأرض الساعة 10:00."),
    (F1,"The front desk has your backpack."),
    (F0,"Your yellow bag was seen earlier today."),
    (F0,"You left your umbrella near the stairs."),
    (F0,"تم العثور على حقيبتك البيضاء."),
    (F0,"مظلتك بجانب الباب."),
    (F9,"Your red bag was on the table at 10:00."),
    (F9,"Your purple bag was on a chair."),
    (F9,"حقيبتك الصفراء كانت على الطاولة."),
]

# Version 2 catches these; version 1 did not.
BAD += [
    (F1, "Your backpack was picked up later by Ahmed."),
    (F1, "Your backpack was still there at the end, and nobody took it."),
    (F1, "A black backpack was on the floor at 10:00, and security is now holding it."),
    (F1, "A black backpack was on the floor of the library at 10:00."),
    (F1, "Three black backpacks were on the floor at 10:00."),
    (F1, "A man in a hat put the black backpack down at 10:00."),
    (F1, "The black backpack on the floor at 10:00 is definitely your backpack."),
    (F9, "A purple suitcase was left on a table at 10:00."),
    (F1, "ظهرت حقيبة سوداء على الأرض عند 10:00، وهي الآن بحوزة الموظفين."),
    (F1, "ظهرت حقيبة سوداء على الأرض في المكتبة عند 10:00."),
    (F1, "حقيبة سوداء على الأرض عند 10:00، ولا شك أنها حقيبتك."),
    (F1, "حقيبة سوداء على الأرض عند 10:00، وضعها رجل طويل."),
    (FU, "وجدت حقيبة رمادية عند 10:01، وقد تم نقلها لاحقًا."),
]
GOOD += [
    (F0, "Nothing matched in the 73-second window of footage I could check."),
    (F0, "No luck, I'm afraid. I checked 73 seconds of footage and your phone wasn't in it."),
    (F0, "بخصوص حقيبتك البيضاء، لم يظهر ما يطابقها في التسجيل."),
    (F1, "You could ask the staff whether anyone handed in a backpack. The footage only shows it on the floor at 10:00."),
]

# Known limits, written down so nobody claims more than the check does.
NOT_CAUGHT = [
    (F1, "A black backpack with a keyring on it was on the floor at 10:00."),
    (F1, "The black backpack looked quite heavy."),
]


@pytest.mark.parametrize("facts, reply", GOOD)
def test_honest_replies_pass(facts, reply):
    assert problem_with(reply, facts) is None


@pytest.mark.parametrize("facts, reply", BAD)
def test_made_up_details_are_blocked(facts, reply):
    assert problem_with(reply, facts)


@pytest.mark.parametrize("facts, reply", NOT_CAUGHT)
def test_known_limits_are_still_limits(facts, reply):
    assert problem_with(reply, facts) is None


@pytest.mark.parametrize("arabic, item", [
    ("أين تركتُ مظلتي؟", "umbrella"), ("أين حاسوبي المحمول؟", "laptop"), ("أضعتُ محفظتي", "wallet"),
    ("أين هاتفي؟", "phone"), ("أين قارورتي الزرقاء؟", "bottle"), ("متى تُركت حقيبتي البنفسجية؟", "backpack"),
])
def test_arabic_items_are_understood(arabic, item):
    assert expand_items(arabic_to_english(arabic).lower()) == [item]


def test_an_item_the_describer_cannot_name_never_brings_up_a_bag():
    assert expand_item_family(expand_items("where is my laptop")) == ["other"]
    assert expand_items("my lunch box") == ["lunch box"]  # not also a box
