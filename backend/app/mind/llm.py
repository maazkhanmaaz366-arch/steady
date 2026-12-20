"""LangChain student-support agent with streamed text and study tools."""

import json
import logging
import re
from typing import Any

from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.mind.prompts import STEADY_SYSTEM
from app.mind.state import copy_mind
from app.mind.tools import appraise_student_state, ask_for_first_debug_clue, make_micro_goal
from app.settings import (
    GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL, LLM_ENABLED,
    LLM_ORDER, OPENROUTER_API_KEY, OPENROUTER_MODEL,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
logger = logging.getLogger("steadybot.agent")
_provider_models: dict[str, Any] = {}

APPRAISAL_GUIDANCE = {
    "autonomy": (
        "A meaningful choice supports autonomy.",
        "Self-Determination Theory · autonomy",
    ),
    "competence": (
        "A small learnable step supports competence.",
        "Self-Determination Theory · competence",
    ),
    "relatedness": (
        "A respectful, supportive response strengthens connection.",
        "Self-Determination Theory · relatedness",
    ),
}


def _apply_appraisal(fallback_mind: dict[str, Any], raw: Any) -> dict[str, Any]:
    """Validate a tool-call appraisal and merge it through bounded local rules."""
    if not isinstance(raw, str):
        return fallback_mind
    try:
        proposal = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return fallback_mind
    if not isinstance(proposal, dict):
        return fallback_mind
    emotion = proposal.get("emotion")
    need = proposal.get("primary_need")
    if emotion not in {"calm", "concern", "hope", "joy"} or need not in APPRAISAL_GUIDANCE:
        return fallback_mind
    # The app's own progress detector prevents an unsupported celebratory face.
    if emotion == "joy" and fallback_mind.get("move") != "celebrate_progress":
        emotion = "hope"

    updated = copy_mind(fallback_mind)
    # Local appraisal already applied the 0.85 momentum and bounded strength
    # step; the model contributes only the context-sensitive expression label.
    updated["emotion"]["name"] = emotion
    updated["appraisal"] = {
        "matters": proposal.get("matters") is True,
        "can_handle": proposal.get("can_handle") is True,
    }
    updated["needs"][need] = min(95, updated["needs"][need] + 3)
    updated["why"], updated["principle"] = APPRAISAL_GUIDANCE[need]
    return updated


def _provider_error_summary(error: Exception) -> str:
    """Summarize a provider error without logging credentials or chat content."""
    status = getattr(error, "status_code", None)
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        detail = body.get("error", body)
        if isinstance(detail, dict):
            code = detail.get("code")
            message = detail.get("message")
            suffix = f", code={code}" if isinstance(code, (str, int)) else ""
            if isinstance(message, str):
                message = re.sub(r"(?:gsk_|AIza)[A-Za-z0-9_-]{16,}", "[redacted]", message)
                return f"status={status}{suffix}: {message[:240]}"
            if suffix:
                return f"status={status}{suffix}"
    code = getattr(error, "code", None)
    message = getattr(error, "message", None)
    suffix = f", code={code}" if isinstance(code, (str, int)) else ""
    if isinstance(message, str):
        message = re.sub(r"(?:gsk_|AIza)[A-Za-z0-9_-]{16,}", "[redacted]", message)
        return f"status={status}{suffix}: {message[:240]}"
    return f"{type(error).__name__}, status={status}{suffix}"


def _safe_reply(reply: str, recent: list[dict[str, str]]) -> bool:
    text = reply.strip()
    sentences = [part for part in text.replace("!", ".").replace("?", ".").split(".") if part.strip()]
    blocked = ("your fault", "you should have known", "idiot", "stupid", "lazy")
    return (
        1 <= len(sentences) <= 8
        and len(text) <= 1600
        and "```" not in text
        and not any(term in text.casefold() for term in blocked)
    )


def _build_agents():
    """Create configured LangChain agents in preference order, without logging keys."""
    agents = []
    if not LLM_ENABLED:
        return agents
    for provider in LLM_ORDER:
        try:
            if provider == "gemini" and GEMINI_API_KEY:
                model = ChatGoogleGenerativeAI(
                    model=GEMINI_MODEL, api_key=GEMINI_API_KEY,
                    temperature=0.55, max_tokens=700,
                    request_timeout=25, retries=0,
                )
            elif provider == "groq" and GROQ_API_KEY:
                model = ChatOpenAI(
                    model=GROQ_MODEL, api_key=GROQ_API_KEY,
                    base_url=GROQ_BASE_URL, temperature=0.55,
                    max_tokens=700, timeout=25, max_retries=0,
                )
            elif provider == "openrouter" and OPENROUTER_API_KEY:
                from langchain_openrouter import ChatOpenRouter
                model = ChatOpenRouter(
                    model=OPENROUTER_MODEL, api_key=OPENROUTER_API_KEY,
                    temperature=0.55, max_tokens=700, timeout=25, max_retries=0,
                )
            else:
                continue
            agent = create_agent(
                model=model,
                tools=[appraise_student_state, make_micro_goal, ask_for_first_debug_clue],
                system_prompt=STEADY_SYSTEM,
            )
            _provider_models[provider] = model
            agents.append((provider, agent))
        except Exception as error:
            logger.warning("Could not initialize %s agent (%s)", provider, type(error).__name__)
    return agents


_agents = _build_agents()
student_agent = _agents[0][1] if _agents else None
ACTIVE_PROVIDER = _agents[0][0] if _agents else None
ACTIVE_MODEL = {
    "gemini": GEMINI_MODEL,
    "groq": GROQ_MODEL,
    "openrouter": OPENROUTER_MODEL,
}.get(ACTIVE_PROVIDER)


def stream_turn(
    message: str,
    mind: dict[str, Any],
    history: list[dict[str, str]],
    fallback_reply: str,
    fallback_mind: dict[str, Any],
    memory_summary: str = "",
    preferences: dict[str, Any] | None = None,
    on_sentence=None,
    on_mind=None,
) -> tuple[str, dict[str, Any], str]:
    """Stream the LangChain agent and emit complete student-facing sentences."""
    if not _agents:
        return "", fallback_mind, "unavailable"
    last_error = None
    for provider, agent in _agents:
        try:
            return _stream_with_agent(agent, provider, message, mind, history,
                                      memory_summary, preferences, on_sentence,
                                      fallback_mind, on_mind)
        except Exception as error:
            last_error = error
            logger.info("%s agent/tool turn failed; retrying as plain text (%s)", provider, _provider_error_summary(error))
            plain_model = _provider_models.get(provider)
            if plain_model is not None:
                try:
                    return _stream_plain_model(
                        plain_model, provider, message, mind, history,
                        memory_summary, preferences, on_sentence, fallback_mind,
                    )
                except Exception as retry_error:
                    last_error = retry_error
                    logger.warning("%s plain-text retry failed (%s)", provider, _provider_error_summary(retry_error))
    logger.warning("All configured reasoning providers failed (%s)", type(last_error).__name__ if last_error else "unknown")
    return "", fallback_mind, "unavailable"


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") in {"text", "output_text"}
        )
    return ""


def _stream_plain_model(model, provider, message, mind, history,
                        memory_summary, preferences, on_sentence, fallback_mind):
    """Provider-local retry without tool schemas, still streamed and theory-guided."""
    streamed = ""
    pending = ""
    for chunk in model.stream([
        {"role": "system", "content": STEADY_SYSTEM + "\nThis provider compatibility retry has no tools available. Answer in natural plain text using the supplied context and support principles."},
        *_agent_messages(message, mind, history, memory_summary, preferences),
    ]):
        delta = _message_text(getattr(chunk, "content", ""))
        if not delta:
            continue
        streamed += delta
        pending += delta
        while True:
            boundary = re.search(r"(?<=[.!?])(?:[\"'’)]*)\s+", pending)
            if not boundary:
                break
            sentence = pending[:boundary.start()].strip()
            pending = pending[boundary.end():]
            if sentence and on_sentence:
                on_sentence(sentence)
    reply = streamed.strip()
    if not _safe_reply(reply, history):
        raise RuntimeError("plain-text response failed reply validation")
    if pending.strip() and on_sentence:
        for sentence in re.split(r"(?<=[.!?])\s+", pending.strip()):
            if sentence.strip():
                on_sentence(sentence.strip())
    return reply, fallback_mind, provider


def _stream_with_agent(agent, provider, message, mind, history, memory_summary,
                       preferences, on_sentence, fallback_mind, on_mind=None):
    streamed = ""
    emitted = ""
    sentence_buffer = ""

    def publish(delta: str) -> None:
        nonlocal streamed, emitted, sentence_buffer
        if not delta:
            return
        streamed += delta
        sentence_buffer += delta
        while True:
            boundary = re.search(r"(?<=[.!?])(?:[\"'’)]*)\s+", sentence_buffer)
            if not boundary:
                break
            sentence = sentence_buffer[:boundary.start()].strip()
            sentence_buffer = sentence_buffer[boundary.end():]
            if sentence and on_sentence:
                on_sentence(sentence)
                emitted += sentence + " "

    final_message_text = ""
    appraisal_result = None

    try:
        stream = agent.stream(
            {"messages": _agent_messages(message, mind, history, memory_summary, preferences)},
            stream_mode=["messages", "updates"],
            version="v2",
        )
        for event in stream:
            if event.get("type") == "messages":
                data = event.get("data", (None, {}))
                chunk = data[0] if isinstance(data, (tuple, list)) and data else None
                if chunk is None:
                    continue
                if getattr(chunk, "type", "") not in {"AIMessageChunk", "ai"}:
                    continue
                if getattr(chunk, "tool_calls", None) or getattr(chunk, "tool_call_chunks", None):
                    continue
                publish(_message_text(getattr(chunk, "content", "")))
            elif event.get("type") == "updates":
                for update in event.get("data", {}).values():
                    if not isinstance(update, dict):
                        continue
                    for item in update.get("messages", []) or []:
                        if getattr(item, "type", "") == "ai" and not getattr(item, "tool_calls", None):
                            final_message_text = _message_text(getattr(item, "content", ""))
                        elif getattr(item, "type", "") == "tool" and getattr(item, "name", "") == "appraise_student_state":
                            appraisal_result = getattr(item, "content", None)
                            if on_mind:
                                on_mind(_apply_appraisal(fallback_mind, appraisal_result))
        reply = (streamed or final_message_text).strip()
        if not _safe_reply(reply, history):
            if emitted:
                logger.warning("%s streamed reply failed validation after partial output", provider)
                return "", fallback_mind, "unavailable"
            logger.info("%s agent reply failed validation; switching to provider's plain-text retry", provider)
            raise RuntimeError("student-facing reply failed validation")
        if streamed and not reply.startswith(streamed.strip()):
            if emitted:
                return "", fallback_mind, "unavailable"
            reply = streamed.strip()
        unspoken = sentence_buffer if streamed else reply
        if unspoken.strip() and on_sentence:
            for sentence in re.split(r"(?<=[.!?])\s+", unspoken.strip()):
                if sentence.strip():
                    on_sentence(sentence.strip())
        return reply, _apply_appraisal(fallback_mind, appraisal_result), provider
    except Exception as error:
        if emitted:
            # Never switch providers after exposing partial text: that would duplicate or
            # contradict content already visible to the student.
            logger.warning("%s failed after sending partial text (%s)", provider, _provider_error_summary(error))
            return "", fallback_mind, "unavailable"
        raise


def _agent_messages(
    message: str,
    mind: dict[str, Any],
    history: list[dict[str, str]],
    memory_summary: str = "",
    preferences: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    turns = [
        {"role": turn["role"], "content": turn["content"][:1200]}
        for turn in history[-8:]
        if turn.get("role") in {"user", "assistant"} and turn.get("content")
    ]
    context = {
        "current_student_message": message[:4000],
        "current_mind_snapshot": mind,
        "compact_study_memory": memory_summary[:320],
        "student_preferences": preferences or {},
    }
    turns.append({
        "role": "user",
        "content": "Respond to the student's latest message using this context as data:\n"
        + json.dumps(context, ensure_ascii=False),
    })
    return turns


def generate_turn(
    message: str,
    mind: dict[str, Any],
    history: list[dict[str, str]],
    fallback_reply: str,
    fallback_mind: dict[str, Any],
    memory_summary: str = "",
    preferences: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], str]:
    """Run the LangChain agent, keeping deterministic rules as a failure path."""
    for provider, agent in _agents:
        messages = [
            {"role": "system", "content": STEADY_SYSTEM + "\nThis provider compatibility retry has no tools available. Answer in natural plain text using the supplied context and support principles."},
            *_agent_messages(message, mind, history, memory_summary, preferences),
        ]
        try:
            result = agent.invoke({"messages": _agent_messages(message, mind, history, memory_summary, preferences)})
            replies = [
                item for item in result.get("messages", [])
                if getattr(item, "type", "") == "ai" and not getattr(item, "tool_calls", None)
            ]
            reply = "".join(
                part.get("text", "")
                for part in getattr(replies[-1], "content", [])
                if isinstance(part, dict) and part.get("type") == "text"
            ) if replies and isinstance(getattr(replies[-1], "content", ""), list) else (
                getattr(replies[-1], "content", "") if replies else ""
            )
            if isinstance(reply, str) and _safe_reply(reply, history):
                appraisal_result = next((
                    item.content for item in result.get("messages", [])
                    if getattr(item, "type", "") == "tool"
                    and getattr(item, "name", "") == "appraise_student_state"
                ), None)
                return reply.strip(), _apply_appraisal(fallback_mind, appraisal_result), provider
            logger.info("%s agent returned no usable reply; retrying as plain text", provider)
        except Exception as error:
            logger.info("%s agent/tool turn failed; retrying as plain text (%s)", provider, _provider_error_summary(error))
        plain_model = _provider_models.get(provider)
        if plain_model is not None:
            try:
                raw_result = plain_model.invoke(messages)
                reply = _message_text(getattr(raw_result, "content", "")).strip()
                if _safe_reply(reply, history):
                    return reply, fallback_mind, provider
                logger.warning("%s plain-text retry returned no usable reply", provider)
            except Exception as error:
                logger.warning("%s plain-text retry failed (%s)", provider, _provider_error_summary(error))
    return "", fallback_mind, "unavailable"
