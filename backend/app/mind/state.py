from typing import Any


def initial_mind() -> dict[str, Any]:
    return {
        "emotion": {"name": "hope", "strength": 38},
        "appraisal": {"matters": True, "can_handle": True},
        "needs": {"autonomy": 50, "competence": 45, "relatedness": 50},
        "goal": {"text": "Choose one small next step", "minutes": 10, "status": "ready"},
        "student": {"stress": 30, "stuck_minutes": 0, "topic": "study"},
        "move": "offer_choices",
        "why": "A small choice makes the next step feel manageable.",
        "principle": "Self-Determination Theory · autonomy",
    }


def copy_mind(mind: dict[str, Any]) -> dict[str, Any]:
    """Copy the nested session state before applying a turn's rule updates."""
    return {
        **mind,
        "emotion": dict(mind["emotion"]),
        "appraisal": dict(mind["appraisal"]),
        "needs": dict(mind["needs"]),
        "goal": dict(mind["goal"]),
        "student": dict(mind["student"]),
    }


def set_emotion(mind: dict[str, Any], name: str, proposed_strength: int) -> None:
    """Retain 85% of the previous signal and bound each turn's target change."""
    previous = int(mind["emotion"]["strength"])
    target = max(previous - 25, min(previous + 25, int(proposed_strength)))
    mind["emotion"] = {
        "name": name,
        "strength": max(0, min(100, round(previous * 0.85 + target * 0.15))),
    }
