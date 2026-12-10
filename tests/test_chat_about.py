"""Questions about FoundIt itself get a direct answer, not a footage search."""
import pytest
from app.core.conversation import small_talk

ABOUT = ["how can you tell when footage was recorded", "How do you know when the video was recorded?",
         "when was the footage recorded", "do you recognise faces?", "does it store my photo",
         "is it private", "how does it work"]
SEARCH = ["I lost my black jacket yesterday", "did anyone leave a bag at the front?",
          "Have you seen a gray item today?", "when was my jacket left behind",
          "what time was my bag picked up", "how long was the bag left alone",
          "do you have footage from yesterday"]

@pytest.mark.parametrize("text", ABOUT)
def test_about_questions_answered_directly(text):
    reply = small_talk(text, [])
    assert reply is not None and reply.kind in ("about", "help")

@pytest.mark.parametrize("text", SEARCH)
def test_searches_still_search(text):
    assert small_talk(text, []) is None

def test_recording_time_answer_explains_source():
    reply = small_talk("how can you tell when footage was recorded", [])
    assert "filmed" in reply.text and "uploaded" in reply.text
