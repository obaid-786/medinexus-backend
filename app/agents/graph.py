"""Compiled LangGraph agent network."""
from langgraph.graph import END, StateGraph

from . import nodes
from .state import AgentState


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("router", nodes.router_node)
    graph.add_node("diagnostic", nodes.diagnostic_node)
    graph.add_node("safety_critic", nodes.safety_critic_node)
    graph.add_node("recommendation", nodes.recommendation_node)
    graph.add_node("lab", nodes.lab_node)
    graph.add_node("doctor_assistant", nodes.doctor_assistant_node)
    graph.add_node("handoff", nodes.handoff_node)

    graph.set_entry_point("router")

    graph.add_conditional_edges(
        "router",
        nodes.route_selector,
        {
            "diagnostic": "diagnostic",
            "lab": "lab",
            "doctor_assistant": "doctor_assistant",
            "handoff": "handoff",
        },
    )

    graph.add_edge("diagnostic", "safety_critic")
    graph.add_conditional_edges(
        "safety_critic",
        nodes.safety_selector,
        {"handoff": "handoff", "recommendation": "recommendation"},
    )

    graph.add_edge("recommendation", END)
    graph.add_edge("lab", END)
    graph.add_edge("doctor_assistant", END)
    graph.add_edge("handoff", END)

    return graph.compile()


medicare_graph = build_graph()