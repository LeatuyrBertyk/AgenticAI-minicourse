"""Basic LangGraph example: stateful agent graph with a tool-calling loop and checkpointer.

Install required packages:
    pip install langgraph langchain-openai langchain-core

Run (set your API key first):
    export OPENAI_API_KEY="<your-api-key>"
    python3 test/langgraph_demo.py
"""

import os
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

DEFAULT_BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
DEFAULT_MODEL = "Qwen-27B"


# 1. Define tools that the agent can call
@tool
def multiply(a: float, b: float) -> float:
    """Multiply two numbers a and b."""
    return a * b


@tool
def get_course_info(topic: str) -> str:
    """Look up a short summary for a topic covered in the AI course."""
    knowledge = {
        "langchain": "LangChain is a framework for building LLM pipelines (prompts, RAG, tools).",
        "langgraph": "LangGraph builds stateful AI agents as graphs with branching, loops, and checkpoints.",
        "9router": "9Router is a local LLM proxy/gateway supporting fallback and multi-provider routing.",
    }
    return knowledge.get(
        topic.lower().strip(),
        f"No internal course notes found for topic '{topic}'.",
    )


# 2. Define the shared state passed between graph nodes
class AgentState(TypedDict):
    # `add_messages` appends new messages to the history instead of overwriting it
    messages: Annotated[list, add_messages]


def build_agent():
    """Create and compile the LangGraph agent workflow."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError(
            "Environment variable OPENAI_API_KEY is not set.\n"
            'Run: export OPENAI_API_KEY="<your-api-key>"'
        )

    llm = ChatOpenAI(
        # Switch to "http://localhost:20128/v1" if using a local 9Router proxy
        base_url=os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
        api_key=api_key,
        model=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL,
        temperature=0,
    )

    tools = [multiply, get_course_info]
    llm_with_tools = llm.bind_tools(tools)

    # 3. Define graph nodes
    def agent_node(state: AgentState) -> dict:
        """Main agent node: inspect message history and either reply or call a tool."""
        response = llm_with_tools.invoke(state["messages"])
        return {"messages": [response]}

    tool_node = ToolNode(tools)

    # 4. Assemble the graph
    # Flow: START -> agent -> (if tool_calls) -> tools -> agent -> ... -> END
    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)

    graph.add_edge(START, "agent")
    # Conditional routing: go to "tools" if the model requested tool calls, otherwise END
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    # Return to "agent" after executing tools so the model can observe the results
    graph.add_edge("tools", "agent")

    # 5. Attach an in-memory checkpointer to persist conversation state per thread_id
    memory = MemorySaver()
    return graph.compile(checkpointer=memory)


def main() -> None:
    app = build_agent()
    # `thread_id` allows LangGraph to preserve conversation memory across turns
    config = {"configurable": {"thread_id": "demo-session-1"}}

    prompts = [
        "Please calculate 123.5 * 48 and look up the course info for langgraph.",
        "Now multiply the previous result by 2.",
    ]

    for turn, user_text in enumerate(prompts, start=1):
        print(f"\n--- Turn {turn} | User: {user_text} ---")
        result = app.invoke({"messages": [HumanMessage(content=user_text)]}, config=config)
        final_message = result["messages"][-1]
        print(f"Agent: {final_message.content}")


if __name__ == "__main__":
    main()
