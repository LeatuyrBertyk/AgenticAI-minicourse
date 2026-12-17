"""Basic LangChain examples using LCEL (LangChain Expression Language).

Install required packages:
    pip install langchain langchain-openai langchain-core

Run (set your API key first):
    export OPENAI_API_KEY="<your-api-key>"
    python3 test/langchain_demo.py
"""

import os

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

DEFAULT_BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
DEFAULT_MODEL = "Qwen-27B"


def create_llm() -> ChatOpenAI:
    """Initialize an OpenAI-compatible chat model (FIT-AI, 9Router, or OpenAI)."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError(
            "Environment variable OPENAI_API_KEY is not set.\n"
            'Run: export OPENAI_API_KEY="<your-api-key>"'
        )

    return ChatOpenAI(
        # Switch to "http://localhost:20128/v1" if using a local 9Router proxy
        base_url=os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
        api_key=api_key,
        model=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL,
        temperature=0.5,
    )


def demo_basic_chain(llm: ChatOpenAI) -> None:
    """Example 1: Linear LCEL pipeline (Prompt -> LLM -> Output Parser)."""
    print("=== 1. Basic LCEL Chain ===")

    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an AI instructor. Explain concepts clearly and concisely in English."),
        ("user", "Explain {topic} in about {num_sentences} sentences."),
    ])

    # The `|` operator composes components into a runnable pipeline (chain)
    chain = prompt | llm | StrOutputParser()

    result = chain.invoke(
        {"topic": "RAG (Retrieval-Augmented Generation)", "num_sentences": 3}
    )
    print(result)
    print()


def demo_streaming_chain(llm: ChatOpenAI) -> None:
    """Example 2: Stream tokens in real time with LangChain."""
    print("=== 2. Streaming with LangChain ===")

    prompt = ChatPromptTemplate.from_messages([
        ("user", "List 3 practical applications of {topic}, one line per item."),
    ])
    chain = prompt | llm | StrOutputParser()

    for chunk in chain.stream({"topic": "AI Agents"}):
        print(chunk, end="", flush=True)
    print("\n")


def demo_tool_calling(llm: ChatOpenAI) -> None:
    """Example 3: Bind a tool to the LLM so the model decides when to call it."""
    print("=== 3. Basic Tool Calling ===")

    @tool
    def convert_vnd_to_usd(amount_vnd: float) -> str:
        """Convert Vietnamese Dong (VND) to US Dollars (USD) at 25,000 VND = 1 USD."""
        usd = amount_vnd / 25_000
        return f"{amount_vnd:,.0f} VND ≈ {usd:,.2f} USD"

    tools_by_name = {convert_vnd_to_usd.name: convert_vnd_to_usd}
    llm_with_tools = llm.bind_tools(list(tools_by_name.values()))
    response = llm_with_tools.invoke("How much is 500000 VND in USD?")

    if response.tool_calls:
        for call in response.tool_calls:
            tool_name = call["name"]
            tool_args = call["args"]
            print(f"Model requested tool: {tool_name}({tool_args})")
            selected_tool = tools_by_name.get(tool_name)
            if selected_tool is None:
                print(f"Unknown tool requested: {tool_name}")
                continue
            tool_output = selected_tool.invoke(tool_args)
            print(f"Tool output: {tool_output}")
    else:
        print("Direct model reply:", response.content)
    print()


def main() -> None:
    llm = create_llm()
    demo_basic_chain(llm)
    demo_streaming_chain(llm)
    demo_tool_calling(llm)


if __name__ == "__main__":
    main()
