"""Small LangChain tools for student-safe study moves; no external side effects."""

import json
from typing import Literal

from langchain_core.tools import tool


@tool
def appraise_student_state(
    emotion: Literal["calm", "concern", "hope", "joy"],
    matters: bool,
    can_handle: bool,
    primary_need: Literal["autonomy", "competence", "relatedness"],
) -> str:
    """Record a cautious study-support appraisal before replying to the student.

    Use the student's latest words and conversation. Treat emotion as an interface
    cue, never a diagnosis. Choose joy only when the student reports real progress.
    Choose the need that best guides the next response: choice, a small learnable
    step, or supportive connection.
    """
    return json.dumps({
        "emotion": emotion,
        "matters": matters,
        "can_handle": can_handle,
        "primary_need": primary_need,
    })


@tool
def make_micro_goal(topic: str, student_stress: int) -> str:
    """Make one reachable five-minute study goal for the student's topic."""
    if student_stress >= 70:
        return f"Take a short reset, then read only the first clue in {topic}"
    return f"Try one small step on {topic}"


@tool
def ask_for_first_debug_clue(topic: str) -> str:
    """Ask for one observable debugging clue without giving the solution."""
    return f"What is the exact first error line for the {topic} issue?"
