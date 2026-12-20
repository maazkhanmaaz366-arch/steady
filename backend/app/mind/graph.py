from typing import Any, TypedDict

try:
    from langchain_core.runnables import RunnableLambda
    from langgraph.graph import END, START, StateGraph
except ImportError:  # Keep the scripted fallback usable if graph extras aren't installed yet.
    RunnableLambda = None
    END = START = StateGraph = None

from app.mind.pipeline import study_turn
from app.mind.safety import crisis_turn, is_crisis
from app.mind.llm import generate_turn


class MindGraphState(TypedDict):
    message: str
    history: list[dict[str, str]]
    memory_summary: str
    preferences: dict[str, Any]
    mind: dict[str, Any]
    fallback_reply: str
    reply: str
    reply_source: str
    safety: bool


def safety_check(state: MindGraphState) -> dict[str, Any]:
    return {"safety": is_crisis(state["message"])}


def route_after_safety(state: MindGraphState) -> str:
    return "safety_response" if state["safety"] else "study_pipeline"


def safety_response(state: MindGraphState) -> dict[str, Any]:
    reply, mind = crisis_turn(state["mind"])
    return {"reply": reply, "mind": mind, "reply_source": "safety"}


study_rules_chain = (
    RunnableLambda(lambda state: dict(zip(("reply", "mind"), study_turn(
        state["message"], state["mind"], state.get("perception"), state.get("history", [])
    ))))
    if RunnableLambda else None
)


def study_pipeline(state: MindGraphState) -> dict[str, Any]:
    # Kept as one deterministic runnable when the graph package is unavailable.
    reply, mind = study_turn(
        state["message"], state["mind"], state.get("perception"), state.get("history", [])
    )
    return {"fallback_reply": reply, "mind": mind}


def motivation_node(state: MindGraphState) -> dict[str, Any]:
    if study_rules_chain:
        result = study_rules_chain.invoke(state)
        return {"fallback_reply": result["reply"], "mind": result["mind"]}
    return study_pipeline(state)


def response_node(state: MindGraphState) -> dict[str, Any]:
    reply, mind, source = generate_turn(
        state["message"],
        state["mind"],
        state.get("history", []),
        state["fallback_reply"],
        state["mind"],
        state.get("memory_summary", ""),
        state.get("preferences", {}),
    )
    return {"reply": reply, "mind": mind, "reply_source": source}


def build_mind_graph():
    if StateGraph is None:
        return None
    graph = StateGraph(MindGraphState)
    graph.add_node("safety_check", safety_check)
    graph.add_node("safety_response", safety_response)
    graph.add_node("appraise_and_motivate", motivation_node)
    graph.add_node("respond", response_node)
    graph.add_edge(START, "safety_check")
    graph.add_conditional_edges("safety_check", route_after_safety, {
        "safety_response": "safety_response",
        "study_pipeline": "appraise_and_motivate",
    })
    graph.add_edge("safety_response", END)
    graph.add_edge("appraise_and_motivate", "respond")
    graph.add_edge("respond", END)
    return graph.compile()


mind_graph = build_mind_graph()
LANGGRAPH_AVAILABLE = mind_graph is not None
