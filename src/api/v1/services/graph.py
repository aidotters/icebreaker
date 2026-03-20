from langgraph.graph import END, START, StateGraph

from src.api.v1.services.state import FirstMessageState
from src.api.v1.services.nodes.apply_guardrails import apply_guardrails
from src.api.v1.services.nodes.close_node import close_node
from src.api.v1.services.nodes.decide_next_node import decide_after_guardrails, decide_after_llm_eval
from src.api.v1.services.nodes.evaluate_fetch_results import evaluate_fetch_results
from src.api.v1.services.nodes.evaluate_llm_results import evaluate_llm_results
from src.api.v1.services.nodes.fail_node import fail_node
from src.api.v1.services.nodes.fetch_longterm_memory import fetch_longterm_memory
from src.api.v1.services.nodes.fetch_user_attributes import fetch_user_attributes
from src.api.v1.services.nodes.load_preset_first_messages import load_preset_first_messages
from src.api.v1.services.nodes.make_first_messages_all import make_first_messages_all
from src.api.v1.services.nodes.next_round import next_round
from src.api.v1.services.nodes.parse_for_prompt import parse_for_prompt


def build_graph() -> StateGraph:
    graph = StateGraph(FirstMessageState)

    graph.add_node("fetch_user_attributes", fetch_user_attributes)
    graph.add_node("fetch_longterm_memory", fetch_longterm_memory)
    graph.add_node("evaluate_fetch_results", evaluate_fetch_results)
    graph.add_node("parse_for_prompt", parse_for_prompt)
    graph.add_node("make_first_messages_all", make_first_messages_all)
    graph.add_node("evaluate_llm_results", evaluate_llm_results)
    graph.add_node("apply_guardrails", apply_guardrails)
    graph.add_node("load_preset", load_preset_first_messages)
    graph.add_node("close_node", close_node)
    graph.add_node("next_round", next_round)
    graph.add_node("fail_node", fail_node)

    # 並列実行: START から fetch_user_attributes と fetch_longterm_memory へファンアウト
    graph.add_edge(START, "fetch_user_attributes")
    graph.add_edge(START, "fetch_longterm_memory")

    # ファンイン: 両方の fetch ノードから evaluate_fetch_results へ合流
    graph.add_edge("fetch_user_attributes", "evaluate_fetch_results")
    graph.add_edge("fetch_longterm_memory", "evaluate_fetch_results")

    graph.add_edge("evaluate_fetch_results", "parse_for_prompt")
    graph.add_edge("parse_for_prompt", "make_first_messages_all")
    graph.add_edge("make_first_messages_all", "evaluate_llm_results")

    graph.add_conditional_edges(
        "evaluate_llm_results",
        decide_after_llm_eval,
        {
            "apply_guardrails": "apply_guardrails",
            "load_preset": "load_preset",
            "fail_node": "fail_node",
        },
    )

    graph.add_conditional_edges(
        "apply_guardrails",
        decide_after_guardrails,
        {
            "close_node": "close_node",
            "next_round": "next_round",
        },
    )
    graph.add_edge("next_round", "make_first_messages_all")
    graph.add_edge("load_preset", "close_node")
    graph.add_edge("close_node", END)
    graph.add_edge("fail_node", END)

    return graph


compiled_graph = build_graph().compile()
