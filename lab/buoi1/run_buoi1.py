"""Chạy Lab Buổi 1:
- 3 câu hỏi mẫu chạy trực tiếp với LLM thật (Qwen-27B qua FIT-AI API)
- 2 bài kiểm thử điều kiện dừng của Harness (hết ngân sách bước như s1_03 và phát hiện lặp như s1_04)
- Lưu toàn bộ output + trace vào runs/buoi1.txt
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import Any

from .agent import AgentRunResult, run_agent
from .llm_client import LLMClient

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"

SAMPLE_QUERIES = [
    (
        "Câu hỏi 1 — Tra cứu đơn hàng có mã đơn + SĐT",
        "Chào shop, kiểm tra giúp mình đơn BN1024 giao tới đâu rồi nhé? SĐT mình là 0901234567.",
    ),
    (
        "Câu hỏi 2 — Tra cứu tồn kho sản phẩm theo mẫu và size",
        "Giày Stride Air Pro size EU 40 còn hàng không shop? Giá bao nhiêu và nếu size EU 39 thì còn không?",
    ),
    (
        "Câu hỏi 3 — Đơn hàng không tồn tại (dừng đúng lúc, báo rõ không tìm thấy)",
        "Mình đặt đơn BN9999 hôm qua mà chưa thấy cập nhật, shop kiểm tra giúp mình với.",
    ),
]


def format_result(title: str, res: AgentRunResult) -> str:
    lines = [
        "=" * 78,
        title,
        "=" * 78,
        f"User   : {res.user_message}",
        f"Status : {res.status} (steps={res.steps_used}/{res.budget})",
        f"Tokens : prompt={res.total_prompt_tokens}, completion={res.total_completion_tokens}",
        "Trace  :",
    ]
    for item in res.trace:
        lines.append(f"  - {item}")
    lines.append("Answer :")
    lines.append(res.answer)
    lines.append("")
    return "\n".join(lines)


def run_harness_stop_demos() -> list[tuple[str, AgentRunResult]]:
    """Kiểm chứng xác định cho 2 điều kiện dừng (dựa trên s1_03 & s1_04):
    1) Chỉ có ngân sách 2 bước với model lặp vô hạn -> dừng vì budget_exceeded.
    2) Ngân sách 8 bước + bộ phát hiện lặp (max_repeats=3) -> dừng ngay ở lần lặp thứ 3 (loop_detected).
    """
    call_counter = {"n": 0}

    def stuck_model(messages: list[dict[str, Any]], schemas: list[dict[str, Any]]) -> dict[str, Any]:
        call_counter["n"] += 1
        return {
            "content": "",
            "tool_calls": [
                {
                    "id": f"call_stuck_{call_counter['n']}",
                    "name": "get_order",
                    "raw_arguments": '{"order_id": "BN9999"}',
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0},
        }

    res_budget = run_agent(
        user_message="Kiểm tra đơn BN9999 (mô phỏng model bị kẹt, budget=2, tắt loop detector)",
        budget=2,
        max_repeats=99,
        chat_fn=stuck_model,
        skip_intent=True,
    )
    res_loop = run_agent(
        user_message="Kiểm tra đơn BN9999 (mô phỏng model bị kẹt, budget=8, bật loop detector ngưỡng 3)",
        budget=8,
        max_repeats=3,
        chat_fn=stuck_model,
        skip_intent=True,
    )
    return [
        ("Kiểm thử Harness A (s1_03) — Hết ngân sách bước (budget=2)", res_budget),
        ("Kiểm thử Harness B (s1_04) — Bộ phát hiện lặp dừng ở lần thứ 3", res_loop),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy Lab Buổi 1: Helpdesk Agent tối thiểu")
    parser.add_argument("--budget", type=int, default=5, help="Ngân sách bước tối đa cho mỗi câu hỏi")
    parser.add_argument(
        "--output",
        type=Path,
        default=RUNS_DIR / "buoi1.txt",
        help="Đường dẫn file lưu log output",
    )
    args = parser.parse_args()

    client = LLMClient()
    sections: list[str] = [
        f"LAB BUỔI 1 · STRIDEVN HELPDESK AGENT TỐI THIỂU",
        f"Thời điểm chạy: {datetime.now().isoformat(timespec='seconds')}",
        f"Model: {client.config.model} ({client.config.base_url})",
        "",
    ]

    for title, query in SAMPLE_QUERIES:
        res = run_agent(user_message=query, client=client, budget=args.budget)
        block = format_result(title, res)
        print(block)
        sections.append(block)

    for title, res in run_harness_stop_demos():
        block = format_result(title, res)
        print(block)
        sections.append(block)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(sections), encoding="utf-8")
    print(f"[OK] Đã lưu toàn bộ log chạy Buổi 1 vào: {args.output}")


if __name__ == "__main__":
    main()
