"""Chạy Lab Buổi 2 — 2 phiên liên tiếp (Session 1 -> Session 2) + kiểm chứng Tool Contract:
1. Session 1 (nhiều lượt):
   - Turn 1: Khách giới thiệu tên, size EU 39, tâm trạng bực (ephemeral) và hỏi 'đơn 1024' (kiểm chứng hint tự sửa lỗi).
   - Turn 2: Khách hỏi tồn kho & nêu ràng buộc giao giờ hành chính.
   - Turn 3: Khách cập nhật cỡ giày lên EU 40 (xử lý xung đột Memory: đánh dấu EU 39 superseded) + tạo ticket (create_ticket).
             Ngưỡng lịch sử bị vượt -> Compaction tự động tạo Structured Checkpoint.
   - Turn 4: Khách hỏi lại ngay sau Compaction để chứng minh Agent vẫn giữ đủ fact (mã ticket, size giày).
2. Session 2 (tiến trình/object Agent hoàn toàn mới, lịch sử hội thoại trống):
   - Quên có chủ đích: temp_mood bị xoá khi sang phiên mới.
   - Khách chỉ đưa SĐT '0901234567' và hỏi mua giày chạy bộ 'đúng size của mình' ->
     Chứng minh Session 2 nạp đúng fact đã cập nhật (Minh Anh, shoe_size=EU 40, running_shoes) từ data/memory.json!
3. Kiểm chứng trực tiếp Tool Contract:
   - Lỗi có cấu trúc {"ok", "error", "hint"} thay vì exception
   - Chống tạo ticket trùng bằng idempotency_key
   - Cắt gọn observation khi kết quả tool lớn vượt ngưỡng
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from buoi1.llm_client import LLMClient
from .agent import HelpdeskAgentV2, TurnResult
from .context_manager import ContextManager, truncate_tool_output
from .memory import CustomerMemoryStore
from .tools import TICKETS_FILE, shop_check_inventory, shop_create_ticket, shop_get_order_status

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"
CUSTOMER_PHONE = "0901234567"


def format_turn(res: TurnResult) -> str:
    lines = [
        "-" * 78,
        f"[{res.session_id} · Turn {res.turn_index}] status={res.status} | steps={res.steps_used} "
        f"| tokens(in={res.prompt_tokens}, out={res.completion_tokens}) | est_active_ctx={res.est_context_tokens}",
        "-" * 78,
        f"User  : {res.user_message}",
        "Trace :",
    ]
    for t in res.trace:
        lines.append(f"  - {t}")
    lines.append("Agent :")
    lines.append(res.answer)
    lines.append("")
    return "\n".join(lines)


def run_contract_checks() -> str:
    """Kiểm chứng xác định cho Tool Contract (structured error + hint, idempotency_key, truncation)."""
    bad_order = shop_get_order_status("1024")
    bad_size = shop_check_inventory("Stride Air Pro", size="40")

    idem_key = "CHECK-BN1024-IDEM-DEMO"
    first_ticket = shop_create_ticket(
        customer_phone=CUSTOMER_PHONE,
        category="delivery_issue",
        order_id="BN1024",
        priority="normal",
        summary="Kiểm thử idempotency_key cho đơn BN1024",
        idempotency_key=idem_key,
    )
    second_ticket = shop_create_ticket(
        customer_phone=CUSTOMER_PHONE,
        category="delivery_issue",
        order_id="BN1024",
        priority="normal",
        summary="Kiểm thử idempotency_key cho đơn BN1024 (gọi lại lần 2)",
        idempotency_key=idem_key,
    )

    # Kiểm thử cắt gọn tool output khi trả về danh sách lớn
    huge_payload = {
        "ok": True,
        "items": [
            {"sku": f"SKU-TEST-{i:02d}", "name": f"Mẫu giày test {i}", "desc": "x" * 260}
            for i in range(6)
        ],
    }
    truncated_str, was_truncated = truncate_tool_output(huge_payload, max_chars=500)

    lines = [
        "=" * 78,
        "PHẦN 3 · KIỂM CHỨNG TOOL CONTRACT, IDEMPOTENCY & CẮT GỌN CONTEXT",
        "=" * 78,
        f"1) Gọi sai định dạng mã đơn shop_get_order_status('1024'):",
        f"   {json.dumps(bad_order, ensure_ascii=False)}",
        f"2) Gọi sai định dạng size shop_check_inventory('Stride Air Pro', size='40'):",
        f"   {json.dumps(bad_size, ensure_ascii=False)}",
        f"3) Gọi shop_create_ticket lần 1 (idempotency_key='{idem_key}'):",
        f"   {json.dumps(first_ticket, ensure_ascii=False)}",
        f"4) Gọi lại shop_create_ticket lần 2 cùng idempotency_key (chống tạo trùng):",
        f"   {json.dumps(second_ticket, ensure_ascii=False)}",
        f"5) Cắt gọn observation khi kết quả tool vượt 500 ký tự (was_truncated={was_truncated}, len={len(truncated_str)}):",
        f"   {truncated_str}",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy Lab Buổi 2: Memory, Compaction và Tool Contract")
    parser.add_argument(
        "--output",
        type=Path,
        default=RUNS_DIR / "buoi2.txt",
        help="File lưu log kết quả Buổi 2",
    )
    args = parser.parse_args()

    client = LLMClient()
    store = CustomerMemoryStore()
    # Reset dữ liệu demo để mỗi lần chạy tái lập sạch và rõ ràng
    store.reset()
    TICKETS_FILE.write_text("[]\n", encoding="utf-8")

    sections: list[str] = [
        "LAB BUỔI 2 · STRIDEVN HELPDESK AGENT (MEMORY · COMPACTION · TOOL CONTRACT)",
        f"Thời điểm chạy: {datetime.now().isoformat(timespec='seconds')}",
        f"Model: {client.config.model} ({client.config.base_url})",
        "",
        "=" * 78,
        "PHẦN 1 · PHIÊN 1 (session-1): LƯU FACT, CẬP NHẬT FACT, TẠO TICKET & COMPACTION",
        "=" * 78,
    ]

    # Ngưỡng compaction nhỏ có chủ đích (500 est tokens / 6 messages) để quan sát rõ cơ chế Compaction trong 4 lượt
    ctx_s1 = ContextManager(
        compact_threshold_tokens=500,
        compact_threshold_messages=6,
        keep_recent_messages=2,
        max_tool_output_chars=900,
    )
    agent_s1 = HelpdeskAgentV2(
        session_id="session-1",
        customer_id=CUSTOMER_PHONE,
        client=client,
        memory_store=store,
        context_manager=ctx_s1,
        budget=6,
        session_date="2026-12-12",
    )

    session1_turns = [
        (
            "Chào shop, mình là Nguyễn Minh Anh (SĐT 0901234567). Mình hay mua giày chạy bộ (running_shoes), "
            "thường đi size EU 39. Hôm nay mình hơi bực vì đợi đơn 1024 mãi chưa thấy tới, shop kiểm tra giúp mình đơn 1024 với!"
        ),
        (
            "Cảm ơn shop. Mình thường chỉ nhận hàng được vào giờ hành chính thôi. "
            "Nhân tiện shop kiểm tra tồn kho mẫu Stride Air Pro và Stride Tempo Light giúp mình xem có những size nào còn nhé."
        ),
        (
            "À mình mới đo lại chân thì đi size EU 40 mới thoải mái chứ EU 39 hơi chật. "
            "Còn đơn BN1024 mình muốn shop tạo giúp 1 phiếu hỗ trợ (ticket) ưu tiên cao nhóm delivery_issue "
            "để nhắc GHN giao đúng giờ hành chính nhé."
        ),
        (
            "Ok cảm ơn shop! Nhắc lại ngắn gọn giúp mình mã ticket vừa tạo và đôi Stride Air Pro size mới của mình còn bao nhiêu đôi nhé."
        ),
    ]

    for msg in session1_turns:
        res = agent_s1.handle_turn(msg)
        block = format_turn(res)
        print(block)
        sections.append(block)

    # Hiển thị trạng thái Memory Store sau Session 1 (cho thấy EU 39 đã superseded -> EU 40, và temp_mood đang ephemeral)
    mem_after_s1 = json.dumps(store.get_all_records(CUSTOMER_PHONE), ensure_ascii=False, indent=2)
    s1_mem_block = (
        "[TRẠNG THÁI data/memory.json SAU PHIÊN 1]\n"
        + mem_after_s1
        + "\n"
    )
    print(s1_mem_block)
    sections.append(s1_mem_block)

    # =========================================================================
    # PHIÊN 2: Khởi tạo một Agent + ContextManager HOÀN TOÀN MỚI (history trống)
    # Chỉ đọc lại bộ nhớ từ file data/memory.json trên đĩa!
    # =========================================================================
    sections.extend(
        [
            "=" * 78,
            "PHẦN 2 · PHIÊN 2 (session-2): TIẾN TRÌNH MỚI — CHỨNG MINH NHỚ FACT & QUÊN FACT NGẮN HẠN",
            "=" * 78,
        ]
    )

    store_reloaded = CustomerMemoryStore()  # Đọc mới hoàn toàn từ ổ đĩa
    agent_s2 = HelpdeskAgentV2(
        session_id="session-2",
        customer_id=CUSTOMER_PHONE,
        client=client,
        memory_store=store_reloaded,
        context_manager=ContextManager(),
        budget=6,
        session_date="2026-12-13",
    )
    forgotten_info = (
        f"[KHỞI TẠO PHIÊN 2] Đã quên có chủ đích {len(agent_s2.forgotten_on_start)} fact ngắn hạn (ephemeral): "
        + json.dumps(agent_s2.forgotten_on_start, ensure_ascii=False)
        + "\n"
    )
    print(forgotten_info)
    sections.append(forgotten_info)

    session2_msg = (
        "Chào shop, mình quay lại đây (SĐT 0901234567). "
        "Hôm nay mình muốn mua thêm một đôi giày chạy bộ đúng size của mình, "
        "shop kiểm tra giúp Stride Air Pro và Stride Tempo Light còn size của mình không và lưu ý khung giờ giao giúp mình nhé?"
    )
    res_s2 = agent_s2.handle_turn(session2_msg)
    block_s2 = format_turn(res_s2)
    print(block_s2)
    sections.append(block_s2)

    mem_after_s2 = json.dumps(store_reloaded.get_all_records(CUSTOMER_PHONE), ensure_ascii=False, indent=2)
    s2_mem_block = (
        "[TRẠNG THÁI data/memory.json SAU PHIÊN 2]\n"
        + mem_after_s2
        + "\n"
    )
    print(s2_mem_block)
    sections.append(s2_mem_block)

    # Phần 3: Kiểm chứng Tool Contract & Idempotency
    contract_block = run_contract_checks()
    print(contract_block)
    sections.append(contract_block)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(sections), encoding="utf-8")
    print(f"[OK] Đã lưu toàn bộ log chạy Buổi 2 vào: {args.output}")


if __name__ == "__main__":
    main()
