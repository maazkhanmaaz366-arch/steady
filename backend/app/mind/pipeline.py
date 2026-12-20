import re
from typing import Any

from app.mind.state import copy_mind, set_emotion
from app.mind.tools import ask_for_first_debug_clue, make_micro_goal


def study_turn(
    message: str,
    mind: dict[str, Any],
    perception: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Perceive and appraise the study message, then apply motivation rules."""
    text = message.strip()
    lower = text.lower()
    history = history or []
    state = copy_mind(mind)
    recent_student_text = " ".join(
        turn.get("content", "") for turn in history[-6:] if turn.get("role") == "user"
    ).lower()
    asks_for_plan = bool(re.search(
        r"\b(?:make|build|create|give me)\s+(?:a\s+)?(?:small\s+)?plan\b|\bplan\s+(?:it|this|that)\b",
        lower,
    ))
    import_context = bool(re.search(
        r"\b(?:import|module|package|pandas?|modulenotfounderror)\b", lower
    )) or (asks_for_plan and bool(re.search(
        r"\b(?:import|module|package|pandas?|modulenotfounderror)\b", recent_student_text
    )))

    # Emotions and stress settle gradually between turns.
    state["emotion"]["strength"] = max(10, round(state["emotion"]["strength"] * 0.85))
    state["student"]["stress"] = max(0, state["student"]["stress"] - 3)

    stuck = re.search(r"\b(\d+|one|two|three|four|five|six)\s*(?:hours?|hrs?)\b", lower)
    if stuck:
        hours = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.get(
            stuck.group(1), int(stuck.group(1)) if stuck.group(1).isdigit() else 0
        )
        state["student"]["stuck_minutes"] = min(600, hours * 60)
    elif perception:
        state["student"]["stuck_minutes"] = max(
            state["student"]["stuck_minutes"], min(600, int(perception.get("stuck_minutes", 0)))
        )
    topic = next((name for words, name in [
        (("bug", "error", "code", "debug", "null", "traceback", "compile", "compiler", "failing test", "crash", "exception", "react", "useeffect"), "debugging"),
        (("exam", "quiz", "test", "viva", "demo"), "exam or demo preparation"),
        (("deadline", "assignment", "project"), "deadline or assignment"),
        (("study", "revision", "chapter"), "studying"),
    ] if any(word in lower for word in words)), state["student"].get("topic", "study"))
    if perception and perception.get("topic") and perception["topic"].lower() not in {"unknown", "other"}:
        topic = perception["topic"][:80]
    state["student"]["topic"] = topic
    state["appraisal"]["matters"] = (
        bool(perception["matters"]) if perception else any(
            word in lower for word in ("exam", "demo", "viva", "presentation", "deadline", "assignment", "important", "grade")
        )
    )

    win = any(word in lower for word in ("fixed", "solved", "it works", "figured it out", "finished"))
    if perception:
        win = win or bool(perception.get("progress"))
    cannot_solve = bool(re.search(
        r"\b(?:can't|cannot|cant)\s+(?:solve|fix|debug|figure\s+out)\b", lower
    ))
    cannot_study = bool(re.search(
        r"\b(?:can't|cannot|cant|unable to)\s+(?:study|focus|concentrate|learn)\b|"
        r"\b(?:struggling to study|not studying properly|can't study properly)\b", lower
    ))
    explicit_debugging = topic == "debugging" or any(
        word in lower for word in ("bug", "error", "code", "debug", "traceback", "crash", "exception", "react", "useeffect")
    )
    giving_up = cannot_solve or cannot_study or any(word in lower for word in (
        "give up", "can't do this", "cannot do this", "hopeless", "overwhelmed", "stuck"
    ))
    if perception:
        giving_up = giving_up or bool(perception.get("giving_up"))
    model_stress = int(perception.get("stress", 0)) if perception else 0
    stress = max(78 if giving_up else 0, model_stress) if not win else 18
    if not giving_up and not win:
        stress = model_stress if perception else state["student"]["stress"]
    state["student"]["stress"] = stress

    if win:
        set_emotion(state, "joy", min(90, max(48, state["emotion"]["strength"] + 24)))
        state["appraisal"] = {"matters": True, "can_handle": True}
        state["needs"]["competence"] = min(95, state["needs"]["competence"] + 12)
        state["goal"]["status"] = "complete"
        state.update(
            move="celebrate_progress",
            why="You made progress, so competence rises and concern eases.",
            principle="Self-Determination Theory · competence",
        )
        reply = "You stayed with it and made progress. What did you try that helped, and what would you like to do next?"
    elif asks_for_plan and import_context:
        set_emotion(state, "hope", min(72, max(38, state["emotion"]["strength"] + 10)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["autonomy"] = min(95, state["needs"]["autonomy"] + 5)
        state["needs"]["competence"] = min(95, state["needs"]["competence"] + 4)
        state["goal"] = {"text": "Check the exact Python import error", "minutes": 5, "status": "ready"}
        state.update(
            move="set_goal",
            why="A short diagnostic sequence turns the import problem into a specific, manageable goal.",
            principle="Goal-Setting Theory · specific, attainable short goal",
        )
        reply = (
            "Sure. Let’s make a small plan for the Python import error:\n"
            "1. Copy the final line of the traceback.\n"
            "2. Check whether you meant the common pandas library (import pandas as pd) or a different package.\n"
            "3. If it is pandas, check that it is installed in the same Python environment running your code.\n\n"
            "Start by sending me that final error line, and we’ll choose the next step from there."
        )
    elif asks_for_plan:
        set_emotion(state, "hope", min(72, max(38, state["emotion"]["strength"] + 10)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["autonomy"] = min(95, state["needs"]["autonomy"] + 5)
        state["goal"] = {"text": f"Choose one small step for {topic}", "minutes": 5, "status": "ready"}
        state.update(
            move="set_goal",
            why="A student-chosen, time-boxed step makes the plan clear and manageable.",
            principle="Goal-Setting Theory · specific, attainable short goal",
        )
        reply = (
            f"Sure. Let’s keep the plan small for {topic}: first, choose the one part that matters most; "
            "then spend five minutes on just that part; after that, pause and tell me what you found. "
            "Which part should we put first?"
        )
    elif import_context:
        set_emotion(state, "concern", min(82, max(52, state["emotion"]["strength"] + 8)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["competence"] = min(95, state["needs"]["competence"] + 4)
        state["goal"] = {"text": "Read the final line of the import error", "minutes": 3, "status": "ready"}
        state.update(
            move="clarify_problem",
            why="The final traceback line tells us whether the module name or the active Python environment is the issue.",
            principle="Cognitive Appraisal Theory · clarify the demand before choosing a coping step",
        )
        reply = (
            "An import error is a useful clue; we can narrow it down one step at a time. "
            "If you meant Python’s common data library, its package and import name are pandas "
            "(import pandas as pd), not panda. Could you paste the exact final traceback line "
            "so we can check whether that’s the issue?"
        )
    elif cannot_study:
        set_emotion(state, "concern", min(90, max(68, state["emotion"]["strength"] + 18)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["autonomy"] = min(95, state["needs"]["autonomy"] + 4)
        state["goal"] = {"text": "Choose one study item and spend two minutes with it", "minutes": 2, "status": "ready"}
        state.update(
            move="offer_tiny_study_step",
            why="A tiny, chosen starting point lowers the effort needed to begin and supports autonomy.",
            principle="Goal-Setting Theory · specific, attainable short goal",
        )
        reply = _fresh_reply([
            "I hear that studying feels hard right now. For just two minutes, choose one: read a single paragraph or try one question. Which feels lighter?",
            "That sounds frustrating. Let’s make the start very small: open one study item and spend two minutes on it. Would reading or trying a question be easier?",
            "You don’t have to force a full study session right now. Pick one paragraph or one practice question for two minutes; which would you rather start with?",
        ], history)
    elif cannot_solve and explicit_debugging:
        set_emotion(state, "concern", min(88, max(62, state["emotion"]["strength"] + 8)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["competence"] = min(95, state["needs"]["competence"] + 5)
        state["goal"] = {"text": "Read the first error line together", "minutes": 5, "status": "ready"}
        clue_question = ask_for_first_debug_clue.invoke({"topic": topic})
        state.update(
            move="offer_hint",
            why="The whole bug feels too big, so we can focus on one clue and build competence.",
            principle="Self-Determination Theory · competence through a hint ladder",
        )
        reply = f"I hear how stuck you feel. We don’t have to solve the whole bug right now. {clue_question} I’ll help you understand that clue first."
    elif cannot_solve:
        set_emotion(state, "concern", min(85, max(58, state["emotion"]["strength"] + 12)))
        state["needs"]["autonomy"] = min(95, state["needs"]["autonomy"] + 4)
        state["goal"] = {"text": "Name the problem and pick one starting clue", "minutes": 2, "status": "ready"}
        state.update(
            move="clarify_problem",
            why="One concrete detail helps us choose a useful next step without guessing what the problem is.",
            principle="Cognitive Appraisal Theory · clarify the demand before choosing a coping step",
        )
        reply = _fresh_reply([
            "I hear you. What are you trying to solve: a coding bug, an assignment question, or something else? Send just the first line or clue, and we’ll take one step from there.",
            "That sounds discouraging. I don’t know what the problem is yet—is it code, an assignment, or another kind of task? A title or one line is enough to start.",
        ], history)
    elif giving_up or stress >= 70 or state["student"]["stuck_minutes"] >= 120:
        set_emotion(state, "concern", min(95, max(68, state["emotion"]["strength"] + 28)))
        state["appraisal"] = {
            "matters": state["appraisal"]["matters"],
            "can_handle": bool(perception.get("can_handle", True)) if perception else True,
        }
        state["needs"]["relatedness"] = min(95, state["needs"]["relatedness"] + 8)
        goal_text = make_micro_goal.invoke({"topic": topic, "student_stress": stress})
        state["goal"] = {"text": goal_text, "minutes": 5, "status": "ready"}
        state.update(
            move="suggest_break",
            why="The strain sounds high, so a short reset and a smaller choice may help.",
            principle="Lazarus · concern when the demand feels high",
        )
        reply = _fresh_reply([
            "That sounds like a lot right now. Would a one-minute pause or naming the part that feels hardest be easier?",
            "It sounds heavy at the moment. We can pause briefly, or you can tell me what is taking the most effort—which would help more?",
            "You don’t have to handle the whole thing at once. Would you rather take a short reset or describe just the next obstacle?",
        ], history)
    else:
        set_emotion(state, "hope", min(75, max(35, state["emotion"]["strength"] + 8)))
        state["appraisal"] = {"matters": state["appraisal"]["matters"], "can_handle": True}
        state["needs"]["autonomy"] = min(95, state["needs"]["autonomy"] + 5)
        goal_text = make_micro_goal.invoke({"topic": topic, "student_stress": stress})
        state["goal"] = {"text": goal_text, "minutes": 5, "status": "ready"}
        state.update(
            move="offer_choices",
            why="A manageable choice supports autonomy and keeps the next step reachable.",
            principle="Self-Determination Theory · autonomy",
        )
        reply = "Thanks for telling me. We can work through this one step at a time. Would you like a hint, or should we make a small plan together?"
    return reply, state


def _fresh_reply(options: list[str], history: list[dict[str, str]]) -> str:
    """Avoid repeating a recent fallback when the student is still reaching out."""
    recent = {
        turn.get("content", "").strip()
        for turn in history[-6:]
        if turn.get("role") == "assistant"
    }
    return next((option for option in options if option not in recent), options[0])
