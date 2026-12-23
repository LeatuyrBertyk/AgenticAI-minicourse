# Agentic Engineering Mini-Course

Course materials, runnable demos, hands-on labs, interactive Streamlit stages, and quick API test scripts for the **Agentic Engineering (AE)** mini-course at HCMUS.

## Repository Structure

```text
AgenticAI-minicourse/
├── pyproject.toml
├── README.md
├── slides/                              # 5 lecture slide decks (PDF)
│   ├── AE_CNTN_Buoi01_Nen_tang_LLM_va_Agent.pdf
│   ├── AE_CNTN_Buoi02_Context_Memory_Tool_Use.pdf
│   ├── AE_CNTN_Buoi03_Skills_Kiem_chung_Danh_gia.pdf
│   ├── AE_CNTN_Buoi04_RAG_va_MCP.pdf
│   └── AE_CNTN_Buoi05_Workflow_MultiAgent_An_toan.pdf
├── demo_agentic_engineering/            # Session 1–5 Python demos (offline by default, optional --real)
│   ├── common/                          # Shared LLM wrapper (fake offline model + OpenAI-compatible real mode)
│   ├── session1/                        # Structured output, function calling, agent loop, stop conditions
│   ├── session2/                        # Context compaction, memory lifecycle, prompt caching, tool contracts
│   ├── session3/                        # Progressive skill loading, verifiers, evals
│   ├── session4/                        # Mini RAG, retrieval eval, FastMCP server & MCP agent
│   └── session5/                        # LangGraph workflows, multi-agent patterns, prompt injection guard
├── lab/                                 # StrideVN Helpdesk Agent hands-on labs (Sessions 1–2)
│   ├── README.md
│   ├── buoi1/                           # Minimal helpdesk agent (schema, tools, loop, stop conditions)
│   ├── buoi2/                           # Memory lifecycle, context compaction, normalized tool contracts
│   ├── data/                            # Mock orders, inventory, tickets, and persistent memory JSON files
│   └── runs/                            # Sample execution logs
├── lecture/                             # Interactive 5-stage LangChain + Streamlit lab & HTML explainers
│   ├── demo/agent-tools-skills-lab/     # stage-00-chat -> stage-04-script-skill (managed with uv)
│   └── explainers/                      # Visual HTML explainers for stages 00–04
└── test/                                # Quick-test scripts for OpenAI SDK, LangChain, and LangGraph
    ├── openai_demo.py                   # Direct OpenAI SDK (chat completion, streaming, optional vision)
    ├── langchain_demo.py                # LangChain LCEL (basic chain, streaming, tool calling)
    └── langgraph_demo.py                # LangGraph stateful agent (tool loop + MemorySaver checkpointer)
```

## Getting started

Clone the repository:

```bash
git clone https://github.com/LeatuyrBertyk/AgenticAI-minicourse.git
cd AgenticAI-minicourse
```

All packaging metadata and dependencies are managed solely in [`pyproject.toml`](pyproject.toml). Core modules require **Python 3.11+** (`openai`, `pydantic`, `langchain`, `langgraph`, and `fastmcp`).

Set up a local environment with **one** of the following:

<details open>
<summary><b>pip / venv (Recommended)</b></summary>

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -e ".[dev]"           # Use `pip install -e .` for runtime only
```

</details>

<details>
<summary><b>uv</b></summary>

```bash
uv venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"
```

</details>

<details>
<summary><b>Conda</b></summary>

```bash
conda create -n agentic-ai-minicourse python=3.11 -y
conda activate agentic-ai-minicourse
pip install -e ".[dev]"
```

</details>

## API configuration (FIT-AI Gateway)

Set your OpenAI-compatible credentials in the shell before running live API commands or scripts:

```bash
export OPENAI_API_KEY="<your-api-key>"
export OPENAI_BASE_URL="https://api-fit.hcmus.edu.vn/v1"
export OPENAI_MODEL="Qwen-27B"
```

> **Note:** Replace `<your-api-key>` with your actual FIT-AI (or OpenAI / local 9Router) API key. Never commit real keys to version control.

## Quick API Examples

### Example 1: List available models (`curl`)

```bash
curl -sX GET "${OPENAI_BASE_URL}/models" \
  -H "Authorization: Bearer ${OPENAI_API_KEY}" | jq '.data[].id'
```

### Example 2: Send a chat completion request (`curl`)

```bash
curl -sX POST "${OPENAI_BASE_URL}/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${OPENAI_API_KEY}" \
  -d '{
    "model": "Qwen-27B",
    "messages": [
      {"role": "system", "content": "You are a helpful academic assistant."},
      {"role": "user", "content": "Briefly explain the attention mechanism in the Transformer architecture."}
    ],
    "max_tokens": 1000,
    "temperature": 0.7,
    "stream": true
  }'
```

### Example 3: Call the API with Python (`openai` SDK)

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url=os.environ.get("OPENAI_BASE_URL", "https://api-fit.hcmus.edu.vn/v1"),
    api_key=os.environ["OPENAI_API_KEY"],
)

response = client.chat.completions.create(
    model=os.environ.get("OPENAI_MODEL", "Qwen-27B"),
    messages=[
        {"role": "system", "content": "You are a helpful academic assistant."},
        {"role": "user", "content": "Briefly explain the attention mechanism in the Transformer architecture."},
    ],
    max_tokens=1000,
    temperature=0.7,
)
print(response.choices[0].message.content)
```

## Running the quick test scripts (`test/`)

With your environment activated, run each demo from the repository root:

```bash
# 1. OpenAI SDK demo (chat completion, streaming, optional --image for vision)
python3 test/openai_demo.py
python3 test/openai_demo.py --image path/to/chart.png

# 2. LangChain LCEL demo (basic chain, streaming, tool calling)
python3 test/langchain_demo.py

# 3. LangGraph demo (stateful tool-calling agent with MemorySaver)
python3 test/langgraph_demo.py
```

## Running other course modules

### 1. Session demos (`demo_agentic_engineering/`)

All demos run offline by default with a deterministic fake model (no API key required). Pass `--real` to use a live OpenAI-compatible endpoint configured in `demo_agentic_engineering/.env` or environment variables:

```bash
cd demo_agentic_engineering
python3 session1/s1_01_structured_output.py
python3 session1/s1_03_agent_loop.py --real
```

### 2. Helpdesk Agent labs (`lab/`)

See [lab/README.md](lab/README.md) for full details:

```bash
cd lab
python3 -m buoi1.run_buoi1
python3 -m buoi2.run_buoi2
```

### 3. Interactive Agent tools & Skills lab (`lecture/demo/agent-tools-skills-lab/`)

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/). See [lecture/demo/agent-tools-skills-lab/README.md](lecture/demo/agent-tools-skills-lab/README.md) for details:

```bash
cd lecture/demo/agent-tools-skills-lab
uv sync --all-packages --locked
cd stage-02-skills
cp -n .env.example .env
uv run streamlit run app.py
```
