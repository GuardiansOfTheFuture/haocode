"""LangGraph Agent graph definition."""

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from .state import AgentState


def create_agent_graph(llm: BaseChatModel, tools: list[BaseTool]) -> StateGraph:
    """
    Create a LangGraph Agent graph.

    Structure:
        __start__ -> agent -> has tool_calls?
                            Yes -> tools -> agent (loop)
                            No  -> END

    Args:
        llm: LangChain ChatModel instance
        tools: Tool list

    Returns:
        Compiled StateGraph, ready for invoke / stream / astream
    """
    llm_with_tools = llm.bind_tools(tools)

    def agent_node(state: AgentState) -> dict:
        """Call LLM and return response."""
        response = llm_with_tools.invoke(state["messages"])
        return {"messages": [response]}

    def should_use_tools(state: AgentState) -> str:
        """Check if the last message has tool_calls."""
        last_message = state["messages"][-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return END

    tool_node = ToolNode(tools)

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("agent")
    graph.add_conditional_edges(
        "agent",
        should_use_tools,
        {"tools": "tools", END: END},
    )
    graph.add_edge("tools", "agent")

    return graph
