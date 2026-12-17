"""Agent Loop viết tay (dựa trên Demo s1_03 và s1_04):
- Bước 0: Phân loại ý định ra JSON có schema Pydantic (Tính năng 1)
- Vòng lặp 5 chặng do Harness kiểm soát:
  1) Dựng ngữ cảnh
  2) Model đề xuất tool hoặc trả lời cuối
  3) Harness kiểm tra allowlist + schema tham số rồi thực thi
  4) Ghi kết quả (observation) & trace gắn đúng tool_call_id
  5) Xét điều kiện dừng: đạt mục tiêu / hết ngân sách bước / phát hiện lặp (trùng action hoặc trùng observation)
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable

from .llm_client import LLMClient
from .schemas import IntentClassification, classify_intent
from .tools import TOOL_REGISTRY, TOOL_SCHEMAS

SYSTEM_PROMPT = """Bạn là Helpdesk Agent của cửa hàng giày chạy bộ StrideVN.
Nguyên tắc bắt buộc:
1. Luôn dùng tool để tra cứu dữ liệu đơn hàng và tồn kho; TUYỆT ĐỐI không tự bịa trạng thái đơn, giá bán hay số lượng tồn kho.
2. Nếu tool báo không tìm thấy đơn hàng hoặc sản phẩm, hãy thông báo rõ ràng cho khách và nhờ khách kiểm tra lại thông tin — không gọi lặp lại cùng một tool vô ích.
3. Nếu yêu cầu vượt ngoài phạm vi các tool hiện có (ví dụ hoàn tiền, khiếu nại cần nhân viên xử lý), hãy nói rõ giới hạn hiện tại.
4. Trả lời bằng tiếng Việt ngắn gọn, lịch sự, chính xác theo đúng dữ liệu tool trả về."""


class LoopDetector:
    """Bộ phát hiện lặp (dựa trên Slide 1 - s1_04):
    Phát hiện 2 tín hiệu:
    1) Trùng action: cùng (tool_name, canonical_args) xuất hiện >= max_repeats lần.
    2) Trùng observation: cùng (tool_name, hash(observation)) xuất hiện >= max_repeats lần.
    """

    def __init__(self, max_repeats: int = 3) -> None:
        self.max_repeats = max_repeats
        self.action_counts: Counter[tuple[str, str]] = Counter()
        self.observation_counts: Counter[tuple[str, str]] = Counter()

    @staticmethod
    def _canonical(obj: Any) -> str:
        return json.dumps(obj, sort_keys=True, ensure_ascii=False)

    def record_action(self, tool_name: str, args: dict[str, Any]) -> tuple[bool, str]:
        sig = (tool_name, self._canonical(args))
        self.action_counts[sig] += 1
        count = self.action_counts[sig]
        if count >= self.max_repeats:
            return (
                True,
                f"Phát hiện lặp action: {tool_name}({sig[1]}) đã lặp lại {count} lần (ngưỡng {self.max_repeats}).",
            )
        return False, ""

    def record_observation(self, tool_name: str, result: Any) -> tuple[bool, str]:
        obs_hash = hashlib.sha256(self._canonical(result).encode("utf-8")).hexdigest()[:12]
        sig = (tool_name, obs_hash)
        self.observation_counts[sig] += 1
        count = self.observation_counts[sig]
        if count >= self.max_repeats:
            return (
                True,
                f"Phát hiện lặp observation: {tool_name} trả kết quả giống hệt nhau {count} lần (hash={obs_hash}).",
            )
        return False, ""


@dataclass
class AgentRunResult:
    status: str  # completed | budget_exceeded | loop_detected
    user_message: str
    intent: IntentClassification | None
    answer: str
    steps_used: int
    budget: int
    trace: list[str] = field(default_factory=list)
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0


def run_agent(
    user_message: str,
    client: LLMClient | None = None,
    budget: int = 5,
    max_repeats: int = 3,
    tools_registry: dict[str, Callable[..., dict[str, Any]]] | None = None,
    tool_schemas: list[dict[str, Any]] | None = None,
    chat_fn: Callable[[list[dict[str, Any]], list[dict[str, Any]]], dict[str, Any]] | None = None,
    skip_intent: bool = False,
) -> AgentRunResult:
    """Chạy Helpdesk Agent Buổi 1 với vòng lặp kiểm soát bằng Harness."""
    registry = tools_registry if tools_registry is not None else TOOL_REGISTRY
    schemas = tool_schemas if tool_schemas is not None else TOOL_SCHEMAS
    trace: list[str] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0

    intent_obj: IntentClassification | None = None
    if not skip_intent:
        assert client is not None, "Cần LLMClient khi skip_intent=False"
        intent_obj, intent_usage = classify_intent(client, user_message)
        total_prompt_tokens += intent_usage["prompt_tokens"]
        total_completion_tokens += intent_usage["completion_tokens"]
        trace.append(
            f"[STEP 0 · INTENT] {intent_obj.model_dump_json(ensure_ascii=False)}"
        )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    if intent_obj is not None:
        user_payload = (
            "[Harness Intent Triage]\n"
            + intent_obj.model_dump_json(ensure_ascii=False)
            + "\n\n[Tin nhắn khách hàng]\n"
            + user_message
        )
    else:
        user_payload = user_message
    messages.append({"role": "user", "content": user_payload})

    detector = LoopDetector(max_repeats=max_repeats)
    caller = chat_fn if chat_fn is not None else (lambda msgs, sch: client.chat(msgs, tools=sch))  # type: ignore[union-attr]

    for step in range(1, budget + 1):
        reply = caller(messages, schemas)
        usage = reply.get("usage") or {}
        total_prompt_tokens += usage.get("prompt_tokens", 0)
        total_completion_tokens += usage.get("completion_tokens", 0)

        tool_calls = reply.get("tool_calls") or []
        content = reply.get("content") or ""

        # Ghi assistant message vào lịch sử đúng chuẩn OpenAI
        assistant_msg: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": tc["raw_arguments"],
                    },
                }
                for tc in tool_calls
            ]
        messages.append(assistant_msg)

        # Điều kiện dừng 1: Đạt mục tiêu (model không gọi thêm tool)
        if not tool_calls:
            trace.append(f"[STEP {step} · FINAL] Model trả lời cuối cùng.")
            return AgentRunResult(
                status="completed",
                user_message=user_message,
                intent=intent_obj,
                answer=content,
                steps_used=step,
                budget=budget,
                trace=trace,
                total_prompt_tokens=total_prompt_tokens,
                total_completion_tokens=total_completion_tokens,
            )

        # Chặng 3 & 4: Harness kiểm tra quyền, parse args, thực thi tool và ghi observation
        for tc in tool_calls:
            tool_name = tc["name"]
            raw_args = tc["raw_arguments"]
            call_id = tc["id"]

            # Parse arguments an toàn (chặn ảo giác sai JSON)
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError as exc:
                result = {"error": f"Tham số JSON không hợp lệ: {exc}"}
                trace.append(f"[STEP {step} · TOOL ERROR] {tool_name}({raw_args}) -> {result}")
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
                continue

            # Kiểm tra bộ phát hiện lặp (trùng action) TRƯỚC khi thực thi
            loop_hit, loop_reason = detector.record_action(tool_name, args)
            if loop_hit:
                trace.append(f"[STEP {step} · STOP LOOP] {loop_reason}")
                return AgentRunResult(
                    status="loop_detected",
                    user_message=user_message,
                    intent=intent_obj,
                    answer=(
                        "Hệ thống tạm dừng và chuyển yêu cầu cho nhân viên hỗ trợ do phát hiện vòng lặp bất thường. "
                        f"Chi tiết: {loop_reason}"
                    ),
                    steps_used=step,
                    budget=budget,
                    trace=trace,
                    total_prompt_tokens=total_prompt_tokens,
                    total_completion_tokens=total_completion_tokens,
                )

            # Kiểm tra allowlist (chặn ảo giác tên tool không tồn tại)
            if tool_name not in registry:
                result = {
                    "error": f"Tool '{tool_name}' không tồn tại trong danh sách cho phép.",
                    "allowed_tools": list(registry.keys()),
                }
            else:
                try:
                    result = registry[tool_name](**args)
                except Exception as exc:  # noqa: BLE001
                    result = {"error": f"Lỗi khi chạy tool '{tool_name}': {exc}"}

            obs_json = json.dumps(result, ensure_ascii=False)
            trace.append(f"[STEP {step} · TOOL] {tool_name}({args}) -> {obs_json}")
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": obs_json,
                }
            )

            # Kiểm tra lặp observation
            obs_loop, obs_reason = detector.record_observation(tool_name, result)
            if obs_loop:
                trace.append(f"[STEP {step} · STOP LOOP] {obs_reason}")
                return AgentRunResult(
                    status="loop_detected",
                    user_message=user_message,
                    intent=intent_obj,
                    answer=(
                        "Hệ thống tạm dừng và chuyển yêu cầu cho nhân viên hỗ trợ vì kết quả tra cứu lặp lại không tiến triển. "
                        f"Chi tiết: {obs_reason}"
                    ),
                    steps_used=step,
                    budget=budget,
                    trace=trace,
                    total_prompt_tokens=total_prompt_tokens,
                    total_completion_tokens=total_completion_tokens,
                )

    # Điều kiện dừng 2: Hết ngân sách bước (không để chạy vô hạn)
    trace.append(f"[STEP {budget} · STOP BUDGET] Đã hết ngân sách {budget} bước mà chưa có câu trả lời cuối.")
    return AgentRunResult(
        status="budget_exceeded",
        user_message=user_message,
        intent=intent_obj,
        answer=(
            f"Hệ thống đã chạm giới hạn ngân sách ({budget} bước) khi xử lý yêu cầu và chưa thể hoàn tất. "
            "Yêu cầu đã được ghi log để nhân viên hỗ trợ kiểm tra tiếp."
        ),
        steps_used=budget,
        budget=budget,
        trace=trace,
        total_prompt_tokens=total_prompt_tokens,
        total_completion_tokens=total_completion_tokens,
    )
