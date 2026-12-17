"""Lab Buổi 2 — Helpdesk Agent v2 (Memory + Context Compaction + Tool Contract + Error Classification)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from buoi1.agent import LoopDetector
from buoi1.llm_client import LLMClient
from .context_manager import ContextManager, estimate_tokens, truncate_tool_output
from .memory import CustomerMemoryStore, extract_and_store_facts
from .tools import STATIC_TOOL_SCHEMAS, TOOL_SPECS

# Static System Prompt cố định tuyệt đối (không đặt timestamp/biến động) để tận dụng Prompt Caching
STATIC_SYSTEM_PROMPT = """Bạn là Helpdesk Agent chuyên nghiệp của cửa hàng giày chạy bộ StrideVN.

Quy tắc vận hành:
1. Luôn dùng đúng bộ Tool đã cấp (shop_get_order_status, shop_check_inventory, shop_create_ticket) để tra cứu hoặc tạo phiếu hỗ trợ. KHÔNG bao giờ tự bịa mã đơn, số tồn kho hay mã ticket.
2. Đọc kỹ khối [Customer Memory] và [Structured Checkpoint] nếu có: dùng đúng thông tin mới nhất của khách (ví dụ tên khách, size giày hiện tại) mà không hỏi lại điều khách đã cung cấp.
3. Khi Tool trả về {"ok": false, "error": ..., "hint": ...}, hãy đọc kỹ trường "hint" để tự sửa tham số và gọi lại nếu hợp lý; không lặp lại y hệt lời gọi lỗi.
4. Khi tạo ticket bằng shop_create_ticket, luôn truyền idempotency_key có ý nghĩa và duy nhất cho sự vụ (ví dụ 'BN1024-delivery_issue-20261212').
5. Mọi yêu cầu tác dụng phụ mức 3 (hoàn tiền, huỷ đơn đã giao, gửi email hàng loạt) phải dừng và báo cần nhân viên phê duyệt.
6. Trả lời bằng tiếng Việt rõ ràng, ngắn gọn, chính xác."""


@dataclass
class TurnResult:
    session_id: str
    turn_index: int
    status: str  # completed | budget_exceeded | loop_detected | permission_blocked
    user_message: str
    answer: str
    steps_used: int
    injected_memory: list[dict[str, Any]] = field(default_factory=list)
    memory_events: list[dict[str, Any]] = field(default_factory=list)
    compaction_event: dict[str, Any] | None = None
    trace: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_context_tokens: int = 0


class HelpdeskAgentV2:
    """Phiên chạy Helpdesk Agent có Stateful Context + Persistent Memory + Standardized Tools."""

    def __init__(
        self,
        session_id: str,
        customer_id: str,
        client: LLMClient,
        memory_store: CustomerMemoryStore,
        context_manager: ContextManager | None = None,
        budget: int = 6,
        max_repeats: int = 3,
        session_date: str | None = None,
    ) -> None:
        self.session_id = session_id
        self.customer_id = customer_id
        self.client = client
        self.memory_store = memory_store
        self.context = context_manager or ContextManager()
        self.budget = budget
        self.max_repeats = max_repeats
        self.session_date = session_date
        self.turn_count = 0

        # Khi mở phiên mới: quên có chủ đích các fact ngắn hạn (ephemeral) từ phiên cũ
        self.forgotten_on_start = self.memory_store.forget_ephemeral(customer_id)

    def _execute_tool_with_policy(
        self,
        tool_name: str,
        args: dict[str, Any],
    ) -> tuple[dict[str, Any], str]:
        """Thực thi tool qua tầng Harness:
        - Kiểm tra allowlist & mức tác dụng phụ (mức 3 chặn chờ người duyệt)
        - Phân loại lỗi trước khi retry (chỉ retry lỗi tạm thời với tool đọc mức 0/1; KHÔNG retry mù tool ghi)
        - Luôn trả dict có cấu trúc {"ok", ...}, không ném exception.
        """
        if tool_name not in TOOL_SPECS:
            return (
                {
                    "ok": False,
                    "error_type": "param_error",
                    "error": "unknown_tool",
                    "hint": f"Tool '{tool_name}' không tồn tại. Các tool hợp lệ: {', '.join(sorted(TOOL_SPECS))}.",
                },
                "param_error",
            )

        spec = TOOL_SPECS[tool_name]
        if spec.requires_approval or spec.side_effect_level >= 3:
            return (
                {
                    "ok": False,
                    "error_type": "permission_error",
                    "error": "approval_required",
                    "hint": f"Tool '{tool_name}' có mức tác dụng phụ {spec.side_effect_level}, bắt buộc con người phê duyệt.",
                },
                "permission_error",
            )

        max_attempts = 2 if spec.side_effect_level <= 1 else 1
        for attempt in range(1, max_attempts + 1):
            try:
                result = spec.handler(**args)
                err_type = "ok" if result.get("ok") else result.get("error_type", "tool_error")
                return result, err_type
            except TypeError as exc:
                return (
                    {
                        "ok": False,
                        "error_type": "param_error",
                        "error": "invalid_arguments",
                        "detail": str(exc),
                        "hint": f"Tham số truyền cho '{tool_name}' không khớp schema. Hãy kiểm tra lại tên và kiểu tham số rồi gọi lại.",
                    },
                    "param_error",
                )
            except TimeoutError:
                if spec.side_effect_level <= 1 and attempt < max_attempts:
                    time.sleep(0.2 * attempt)
                    continue
                if spec.side_effect_level >= 2:
                    return (
                        {
                            "ok": False,
                            "error_type": "ambiguous_write",
                            "error": "write_timeout",
                            "hint": "Lệnh ghi bị timeout, không rõ kết quả. Kiểm tra trạng thái hoặc dùng đúng idempotency_key trước khi gửi lại.",
                        },
                        "ambiguous_write",
                    )
                return (
                    {
                        "ok": False,
                        "error_type": "transient",
                        "error": "timeout",
                        "hint": "Dịch vụ tra cứu tạm thời quá tải. Báo khách thử lại sau ít phút.",
                    },
                    "transient",
                )
            except Exception as exc:  # noqa: BLE001
                return (
                    {
                        "ok": False,
                        "error_type": "internal_error",
                        "error": "unexpected_tool_failure",
                        "detail": str(exc),
                        "hint": "Hệ thống gặp lỗi nội bộ khi chạy tool. Báo khách và chuyển nhân viên kiểm tra.",
                    },
                    "internal_error",
                )

        return (
            {
                "ok": False,
                "error_type": "transient",
                "error": "retry_exhausted",
                "hint": "Đã hết số lần thử lại. Thông báo cho khách.",
            },
            "transient",
        )

    def handle_turn(self, user_message: str) -> TurnResult:
        """Xử lý 1 lượt hội thoại của khách hàng trong phiên hiện tại."""
        self.turn_count += 1
        trace: list[str] = []
        prompt_tokens = 0
        completion_tokens = 0

        # 1) Trích xuất và cập nhật Persistent Memory từ tin nhắn khách (có xử lý xung đột)
        mem_events, extract_usage = extract_and_store_facts(
            client=self.client,
            store=self.memory_store,
            customer_id=self.customer_id,
            user_message=user_message,
            session_id=self.session_id,
            fact_date=self.session_date,
        )
        prompt_tokens += extract_usage["prompt_tokens"]
        completion_tokens += extract_usage["completion_tokens"]
        for ev in mem_events:
            fact = ev["fact"]
            extra = f" (superseded={ev['superseded']})" if ev.get("superseded") else ""
            trace.append(
                f"[MEMORY · {ev['action'].upper()}] {fact['key']}={fact['value']} "
                f"(source={fact['source']}, date={fact['date']}, ephemeral={fact['ephemeral']}){extra}"
            )

        # 2) Nạp có chọn lọc (Selective Recall) từ Memory Store
        selected_facts = self.memory_store.recall_selective(
            customer_id=self.customer_id,
            query=user_message,
            max_facts=5,
        )
        memory_block = self.memory_store.format_memory_for_context(selected_facts)
        if selected_facts:
            injected_summary = ", ".join(f"{f['key']}={f['value']}" for f in selected_facts)
            trace.append(f"[MEMORY · INJECT] Đã nạp {len(selected_facts)} fact chọn lọc: {injected_summary}")
        else:
            trace.append("[MEMORY · INJECT] Không có fact liên quan cần nạp.")

        # 3) Ghi tin nhắn khách vào lịch sử phiên
        self.context.append({"role": "user", "content": user_message})

        detector = LoopDetector(max_repeats=self.max_repeats)
        final_status = "budget_exceeded"
        final_answer = (
            f"Hệ thống đã chạm giới hạn ngân sách ({self.budget} bước) và chưa hoàn tất yêu cầu. "
            "Yêu cầu đã được ghi log để nhân viên hỗ trợ tiếp."
        )
        steps_used = 0

        # 4) Vòng lặp Agent do Harness kiểm soát
        for step in range(1, self.budget + 1):
            steps_used = step
            active_messages = self.context.build_messages(
                static_system_prompt=STATIC_SYSTEM_PROMPT,
                memory_block=memory_block,
            )
            reply = self.client.chat(
                messages=active_messages,
                tools=STATIC_TOOL_SCHEMAS,
            )
            prompt_tokens += reply["usage"]["prompt_tokens"]
            completion_tokens += reply["usage"]["completion_tokens"]

            tool_calls = reply["tool_calls"]
            content = reply["content"]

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
            self.context.append(assistant_msg)

            if not tool_calls:
                trace.append(f"[STEP {step} · FINAL] Model hoàn tất trả lời.")
                final_status = "completed"
                final_answer = content
                break

            stop_now = False
            for tc in tool_calls:
                tool_name = tc["name"]
                raw_args = tc["raw_arguments"]
                call_id = tc["id"]

                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError as exc:
                    err_payload = {
                        "ok": False,
                        "error_type": "param_error",
                        "error": "invalid_json_arguments",
                        "detail": str(exc),
                        "hint": "Arguments phải là JSON object hợp lệ. Hãy sửa lại định dạng JSON rồi gọi lại.",
                    }
                    obs_str, _ = truncate_tool_output(err_payload, self.context.max_tool_output_chars)
                    self.context.append({"role": "tool", "tool_call_id": call_id, "content": obs_str})
                    trace.append(f"[STEP {step} · TOOL PARSE ERR] {tool_name}({raw_args}) -> {obs_str}")
                    continue

                loop_hit, loop_reason = detector.record_action(tool_name, parsed_args)
                if loop_hit:
                    trace.append(f"[STEP {step} · STOP LOOP] {loop_reason}")
                    final_status = "loop_detected"
                    final_answer = (
                        "Hệ thống tạm dừng và chuyển cho nhân viên vì phát hiện lặp hành động. "
                        f"Chi tiết: {loop_reason}"
                    )
                    stop_now = True
                    break

                result, err_type = self._execute_tool_with_policy(tool_name, parsed_args)
                if err_type == "permission_error":
                    trace.append(f"[STEP {step} · PERMISSION BLOCK] {tool_name}({parsed_args}) -> {result}")
                    final_status = "permission_blocked"
                    final_answer = (
                        "Hành động này cần nhân viên phê duyệt trực tiếp trước khi thực hiện. "
                        f"Chi tiết: {result.get('hint', '')}"
                    )
                    stop_now = True
                    break

                obs_str, was_truncated = truncate_tool_output(result, self.context.max_tool_output_chars)
                trunc_tag = " [TRUNCATED]" if was_truncated else ""
                trace.append(f"[STEP {step} · TOOL{trunc_tag}] {tool_name}({parsed_args}) -> {obs_str}")
                self.context.append({"role": "tool", "tool_call_id": call_id, "content": obs_str})

                obs_loop, obs_reason = detector.record_observation(tool_name, result)
                if obs_loop:
                    trace.append(f"[STEP {step} · STOP LOOP] {obs_reason}")
                    final_status = "loop_detected"
                    final_answer = (
                        "Hệ thống tạm dừng và chuyển cho nhân viên vì kết quả tool lặp lại không tiến triển. "
                        f"Chi tiết: {obs_reason}"
                    )
                    stop_now = True
                    break

            if stop_now:
                break

        # 5) Kiểm tra ngưỡng Context sau lượt để thực hiện Compaction thành Structured Checkpoint
        compaction_event = self.context.compact_if_needed(self.client)
        if compaction_event:
            cp_usage = compaction_event["compaction_usage"]
            prompt_tokens += cp_usage["prompt_tokens"]
            completion_tokens += cp_usage["completion_tokens"]
            trace.append(
                "[COMPACTION] "
                f"msgs {compaction_event['messages_before']} -> {compaction_event['messages_after']}, "
                f"est_tokens {compaction_event['est_tokens_before']} -> {compaction_event['est_tokens_after']} | "
                f"checkpoint={json.dumps(compaction_event['checkpoint'], ensure_ascii=False)}"
            )

        est_ctx = estimate_tokens(
            self.context.build_messages(STATIC_SYSTEM_PROMPT, memory_block=memory_block)
        )

        return TurnResult(
            session_id=self.session_id,
            turn_index=self.turn_count,
            status=final_status,
            user_message=user_message,
            answer=final_answer,
            steps_used=steps_used,
            injected_memory=selected_facts,
            memory_events=mem_events,
            compaction_event=compaction_event,
            trace=trace,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            est_context_tokens=est_ctx,
        )
