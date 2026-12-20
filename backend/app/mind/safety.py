import re
from typing import Any

from app.mind.state import copy_mind, set_emotion


CRISIS = re.compile(
    r"\b(?:kill myself|end my life|suicid\w*|self[- ]?harm|hurt myself|"
    r"want to die|don't want to live|do not want to live|can't go on living)\b", re.I
)

SAFETY_REPLY = (
    "I’m really sorry this feels so hard. I’m an AI and can’t keep you safe on my own. "
    "Please tell a trusted adult or someone nearby right now, and contact local emergency "
    "services if you may be in immediate danger. Can you reach someone now?"
)


def is_crisis(message: str) -> bool:
    return bool(CRISIS.search(message))


def crisis_turn(mind: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    state = copy_mind(mind)
    set_emotion(state, "concern", 95)
    state.update(
        appraisal={"matters": True, "can_handle": False},
        student={**state["student"], "stress": 100},
        move="connect_to_real_person",
        why="Your safety matters; support from a trusted person is the next step.",
        principle="Safety · connect with real-world support",
    )
    return SAFETY_REPLY, state
