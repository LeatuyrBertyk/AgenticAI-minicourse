"""Lab Buổi 2 — Quản lý Context Window, Cắt gọn Tool Output và Compaction (Slide 2 tr. 21-38):
- Cắt kết quả Tool (Observation Pruning / Truncation) trước khi đưa vào lịch sử.
- Compaction tạo Structured Checkpoint (goal, current_state, constraints, findings, failed_attempts, next_action)
  khi lịch sử hội thoại vượt ngưỡng token hoặc số message.
- Giữ Static Prefix ổn định ở đầu (system prompt cố định) để thân thiện với Prompt Caching.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from buoi1.llm_client import LLMClient


class StructuredCheckpoint(BaseModel):
    """Schema Checkpoint theo Slide 2 tr. 25 — thay cho bản tóm tắt kể lể đoạn chat."""

    goal: str = Field(description="Mục tiêu chính hiện tại của khách hàng.")
    current_state: str = Field(description="Trạng thái công việc đã làm tới đâu.")
    constraints: list[str] = Field(
        default_factory=list,
        description="Các ràng buộc/yêu cầu bắt buộc của khách cần giữ nguyên (KEEP).",
    )
    findings: list[str] = Field(
        default_factory=list,
        description="Các dữ kiện đã xác minh từ tool: mã đơn, trạng thái, tồn kho, mã ticket (KEEP).",
    )
    failed_attempts: list[str] = Field(
        default_factory=list,
        description="Các lần gọi lỗi hoặc hướng không khả thi đã kết luận (KEEP để không lặp lại).",
    )
    next_action: str = Field(description="Bước tiếp theo cần làm khi khách nhắn tiếp.")


COMPACT_SYSTEM_PROMPT = """Bạn là mô-đun Selective Compaction cho Helpdesk Agent của StrideVN.
Nhiệm vụ: nén đoạn hội thoại và log tool cũ thành một Structured Checkpoint ngắn gọn để Agent tiếp tục chính xác.
Quy tắc Selective Compaction:
- KEEP: mục tiêu của khách, ràng buộc (size giày, giờ giao hàng...), các phát hiện đã xác minh (mã đơn, trạng thái, giá/tồn kho, mã ticket TK...), các lỗi đã gặp để không lặp lại.
- TRUNCATE / DROP: bỏ câu chào hỏi thừa, log tool thô trùng lặp, chi tiết không còn cần thiết.
Trả về JSON đúng schema StructuredCheckpoint."""


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Ước lượng nhanh số token của danh sách messages (~3 ký tự/token cho tiếng Việt + JSON)."""
    total_chars = 0
    for msg in messages:
        content = msg.get("content") or ""
        total_chars += len(str(content))
        if msg.get("tool_calls"):
            total_chars += len(json.dumps(msg["tool_calls"], ensure_ascii=False))
    return max(1, total_chars // 3)


def truncate_tool_output(
    result: dict[str, Any],
    max_chars: int = 900,
) -> tuple[str, bool]:
    """Cắt gọn observation từ Tool trước khi nạp vào active Context (Slide 2 tr. 22 & 68)."""
    raw = json.dumps(result, ensure_ascii=False)
    if len(raw) <= max_chars:
        return raw, False

    # Giữ cấu trúc JSON hợp lệ khi cắt bớt danh sách items nếu quá dài
    compact = dict(result)
    if isinstance(compact.get("items"), list) and len(compact["items"]) > 2:
        original_len = len(compact["items"])
        compact["items"] = compact["items"][:2]
        compact["truncated_notice"] = (
            f"Đã cắt bớt {original_len - 2} mục để giới hạn Context; gọi lại với bộ lọc cụ thể hơn nếu cần."
        )
        candidate = json.dumps(compact, ensure_ascii=False)
        if len(candidate) <= max_chars:
            return candidate, True

    # Fallback: bọc gọn trong JSON báo đã cắt
    trimmed = {
        "ok": result.get("ok", True),
        "truncated": True,
        "preview": raw[: max_chars - 120] + "...[TRUNCATED]",
        "hint": "Kết quả gốc vượt giới hạn Context và đã được cắt gọn.",
    }
    return json.dumps(trimmed, ensure_ascii=False), True


class ContextManager:
    """Quản lý lịch sử hội thoại theo phiên và kích hoạt Compaction khi vượt ngưỡng."""

    def __init__(
        self,
        compact_threshold_tokens: int = 1100,
        compact_threshold_messages: int = 8,
        keep_recent_messages: int = 2,
        max_tool_output_chars: int = 900,
    ) -> None:
        self.compact_threshold_tokens = compact_threshold_tokens
        self.compact_threshold_messages = compact_threshold_messages
        self.keep_recent_messages = keep_recent_messages
        self.max_tool_output_chars = max_tool_output_chars
        self.checkpoint: StructuredCheckpoint | None = None
        self.history: list[dict[str, Any]] = []  # chỉ lưu các message user/assistant/tool (không lưu system)
        self.compaction_count: int = 0

    def append(self, message: dict[str, Any]) -> None:
        self.history.append(message)

    def build_messages(
        self,
        static_system_prompt: str,
        memory_block: str = "",
    ) -> list[dict[str, Any]]:
        """Dựng danh sách messages thân thiện với Prompt Caching:
        - Index 0: Static System Prompt (cố định tuyệt đối giữa các lượt, không chứa timestamp)
        - Tiếp theo: Checkpoint (nếu đã compact) + Selected Memory + History append-only.
        Lưu ý: Một số backend (như Qwen/vLLM) chỉ cho phép 1 system message ở đầu,
        nên Checkpoint và Memory được đặt dưới dạng khối ngữ cảnh ở đầu phần động.
        """
        msgs: list[dict[str, Any]] = [{"role": "system", "content": static_system_prompt}]

        dynamic_prefix_parts: list[str] = []
        if self.checkpoint is not None:
            dynamic_prefix_parts.append(
                "[Structured Checkpoint — Trạng thái sau Compaction]\n"
                + self.checkpoint.model_dump_json(ensure_ascii=False, indent=2)
            )
        if memory_block:
            dynamic_prefix_parts.append(memory_block)

        if dynamic_prefix_parts:
            msgs.append(
                {
                    "role": "user",
                    "content": "\n\n".join(dynamic_prefix_parts),
                }
            )
            msgs.append(
                {
                    "role": "assistant",
                    "content": "Đã tiếp nhận ngữ cảnh bộ nhớ và trạng thái phiên hiện tại.",
                }
            )

        msgs.extend(self.history)
        return msgs

    def needs_compaction(self) -> bool:
        if len(self.history) <= self.keep_recent_messages:
            return False
        est = estimate_tokens(self.history)
        return est >= self.compact_threshold_tokens or len(self.history) >= self.compact_threshold_messages

    def compact_if_needed(self, client: LLMClient) -> dict[str, Any] | None:
        """Nếu lịch sử vượt ngưỡng, tạo Structured Checkpoint và thay thế phần lịch sử cũ."""
        if not self.needs_compaction():
            return None

        tokens_before = estimate_tokens(self.history)
        msgs_before = len(self.history)

        # Đảm bảo cắt ở ranh giới sạch (bắt đầu bằng role='user') để không mồ côi ToolMessage
        split_idx = max(0, len(self.history) - self.keep_recent_messages)
        while split_idx > 0 and self.history[split_idx].get("role") != "user":
            split_idx -= 1
        if split_idx == 0:
            # Nếu toàn bộ là 1 lượt dài, giữ 0 message cũ và nén toàn bộ lịch sử đã hoàn tất
            split_idx = len(self.history)

        to_compact = self.history[:split_idx]
        remaining = self.history[split_idx:]

        compact_input_lines: list[str] = []
        if self.checkpoint is not None:
            compact_input_lines.append("CHECKPOINT TRƯỚC ĐÓ:")
            compact_input_lines.append(self.checkpoint.model_dump_json(ensure_ascii=False))
        compact_input_lines.append("LỊCH SỬ CẦN NÉN:")
        for m in to_compact:
            role = m.get("role", "unknown")
            content = (m.get("content") or "")[:500]
            if m.get("tool_calls"):
                calls = [f"{tc['function']['name']}({tc['function']['arguments']})" for tc in m["tool_calls"]]
                compact_input_lines.append(f"- {role} [tool_calls]: {', '.join(calls)}")
            else:
                compact_input_lines.append(f"- {role}: {content}")

        schema = StructuredCheckpoint.model_json_schema()
        schema["additionalProperties"] = False
        reply = client.chat(
            messages=[
                {"role": "system", "content": COMPACT_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(compact_input_lines)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "StructuredCheckpoint",
                    "strict": True,
                    "schema": schema,
                },
            },
            max_tokens=360,
        )

        raw = reply["content"].strip()
        if raw.startswith("```"):
            raw = "\n".join(raw.splitlines()[1:-1]).strip()

        try:
            new_cp = StructuredCheckpoint.model_validate_json(raw)
        except (ValidationError, json.JSONDecodeError):
            new_cp = StructuredCheckpoint(
                goal="Tiếp tục hỗ trợ khách hàng StrideVN",
                current_state="Đã nén lịch sử hội thoại cũ.",
                constraints=[],
                findings=[line[:160] for line in compact_input_lines[-4:]],
                failed_attempts=[],
                next_action="Trả lời câu hỏi tiếp theo của khách dựa trên thông tin đã có.",
            )

        self.checkpoint = new_cp
        self.history = remaining
        self.compaction_count += 1

        # Tính token sau compaction (gồm checkpoint + remaining)
        after_repr = [{"role": "user", "content": new_cp.model_dump_json(ensure_ascii=False)}] + self.history
        tokens_after = estimate_tokens(after_repr)

        return {
            "compacted": True,
            "compaction_number": self.compaction_count,
            "messages_before": msgs_before,
            "messages_after": len(self.history) + 1,
            "est_tokens_before": tokens_before,
            "est_tokens_after": tokens_after,
            "checkpoint": new_cp.model_dump(),
            "compaction_usage": reply["usage"],
        }
