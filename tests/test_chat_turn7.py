"""Fixes from the 10-message test conversation on the live site (28 Nov)."""

from app.core.conversation import small_talk
from app.core.query import arabic_to_english, parse


def test_handover_question_gets_an_honest_fixed_answer():
    for text in ("Was it handed in to the front desk?", "did someone turn it in", "Is it at the reception?"):
        reply = small_talk(text, [])
        assert reply is not None and reply.kind == "handover", text
        assert "can't confirm" in reply.text


def test_thanks_in_a_sentence_is_thanks():
    assert small_talk("Thanks for your help!", []).kind == "thanks"
    assert small_talk("thank you so much for this", []).kind == "thanks"
    assert small_talk("bye for now", []).kind == "bye"


def test_a_search_is_not_mistaken_for_thanks_or_handover():
    assert small_talk("I lost my gray jacket in the classroom today", []) is None


def test_arabic_message_becomes_searchable():
    words = arabic_to_english("نسيت شنطتي السوداء أمس")
    assert words == "I forgot bag black yesterday"
    from datetime import datetime, timezone

    parsed = parse(words, now=datetime(2026, 11, 28, 12, tzinfo=timezone.utc))
    assert "black" in parsed.colours and parsed.item_terms
    assert arabic_to_english("I lost my bag") == "I lost my bag"


def test_prompts_carry_the_new_rules():
    from app.ai import prompts

    assert prompts.prompt_versions()["chat_answer"] == "1.1.0"
    assert "Do not open with a greeting" in prompts.text("chat_answer")
    assert "same language" in prompts.text("chat_smalltalk")
