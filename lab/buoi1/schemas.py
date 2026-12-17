"""Tính năng 1 (Buổi 1): Schema Pydantic cho phân loại ý định & trích thực thể."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .llm_client import LLMClient

IntentType = Literal[
    "order_status",
    "inventory_check",
    "return_exchange",
    "support_ticket",
    "policy_faq",
    "out_of_scope",
]


class IntentClassification(BaseModel):
    """Schema JSON bắt buộc khi phân loại yêu cầu khách hàng StrideVN."""

    intent: IntentType = Field(
        description=(
            "Loại yêu cầu của khách hàng: "
            "order_status (hỏi trạng thái/vận chuyển đơn hàng), "
            "inventory_check (hỏi tồn kho/size/giá sản phẩm), "
            "return_exchange (muốn đổi size/đổi mẫu/hoàn trả), "
            "support_ticket (báo lỗi sản phẩm, giao thiếu/trễ, tạo phiếu hỗ trợ), "
            "policy_faq (hỏi chính sách đổi trả, bảo hành, phí ship), "
            "out_of_scope (không liên quan tới cửa hàng StrideVN)."
        )
    )
    order_id: str | None = Field(
        default=None,
        description="Mã đơn hàng khách đề cập (ví dụ 'BN1024' hoặc số đơn như '1024'), nếu không có thì null.",
    )
    phone: str | None = Field(
        default=None,
        description="Số điện thoại khách hàng nếu được nêu trong tin nhắn (ví dụ '0901234567'), nếu không có thì null.",
    )
    product_query: str | None = Field(
        default=None,
        description="Tên sản phẩm và/hoặc size khách hỏi (ví dụ 'Stride Air Pro EU 40'), nếu không có thì null.",
    )
    reason: str = Field(
        description="Giải thích ngắn gọn (1 câu) dựa trên nội dung tin nhắn."
    )


INTENT_SYSTEM_PROMPT = """Bạn là bộ phân loại ý định (Intent Triage) cho cửa hàng giày chạy bộ StrideVN.
Nhiệm vụ: đọc tin nhắn khách hàng và trả về JSON đúng theo schema đã khai báo.

Quy tắc phân loại:
- order_status: khách hỏi đơn hàng đã giao chưa, đang ở đâu, ngày giao dự kiến, kiểm tra đơn hàng.
- inventory_check: khách hỏi mẫu giày/phụ kiện hoặc size có còn hàng không, giá bao nhiêu.
- return_exchange: khách muốn đổi size, đổi mẫu hoặc hoàn trả hàng.
- support_ticket: khách báo lỗi sản phẩm (bung keo, rách, giao sai/thiếu) hoặc yêu cầu mở ticket hỗ trợ.
- policy_faq: khách hỏi chính sách chung (thời hạn đổi trả, bảo hành, phí vận chuyển).
- out_of_scope: câu hỏi không thuộc phạm vi bán hàng/hỗ trợ của StrideVN.

Ví dụ 1:
Input: "Đơn BN1024 giao chưa shop? SĐT mình 0901234567"
Output: {"intent": "order_status", "order_id": "BN1024", "phone": "0901234567", "product_query": null, "reason": "Khách hỏi tình trạng giao của đơn BN1024."}

Ví dụ 2:
Input: "Stride Air Pro size EU 40 còn hàng không?"
Output: {"intent": "inventory_check", "order_id": null, "phone": null, "product_query": "Stride Air Pro EU 40", "reason": "Khách kiểm tra tồn kho mẫu Stride Air Pro size EU 40."}

Chỉ trả về JSON hợp lệ, không bịa thông tin không có trong tin nhắn khách."""


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def classify_intent(
    client: LLMClient,
    user_message: str,
    max_retries: int = 2,
) -> tuple[IntentClassification, dict[str, int]]:
    """Phân loại ý định dùng Constrained Output + Runtime Validation bằng Pydantic + Retry."""
    schema = IntentClassification.model_json_schema()
    schema["additionalProperties"] = False
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "IntentClassification",
            "strict": True,
            "schema": schema,
        },
    }

    messages: list[dict[str, str]] = [
        {"role": "system", "content": INTENT_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    usage_total = {"prompt_tokens": 0, "completion_tokens": 0}
    last_error = ""

    for attempt in range(1, max_retries + 2):
        reply = client.chat(messages=messages, response_format=response_format, max_tokens=250)
        usage_total["prompt_tokens"] += reply["usage"]["prompt_tokens"]
        usage_total["completion_tokens"] += reply["usage"]["completion_tokens"]

        raw = _strip_code_fence(reply["content"])
        try:
            parsed = IntentClassification.model_validate_json(raw)
            return parsed, usage_total
        except (ValidationError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            messages.append({"role": "assistant", "content": reply["content"]})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Output không hợp lệ theo Pydantic schema (lần {attempt}): {last_error}. "
                        "Hãy sửa lại và trả về đúng JSON hợp lệ."
                    ),
                }
            )

    raise ValueError(f"Không thể phân loại ý định sau {max_retries + 1} lần thử: {last_error}")
