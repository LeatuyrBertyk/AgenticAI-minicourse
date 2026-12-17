"""Lab Buổi 2 — Bộ Tool chuẩn hoá theo Checklist Tool Contract (Slide 2, tr. 63-74):
- Tên có miền + động từ: shop_get_order_status, shop_check_inventory, shop_create_ticket
- Mô tả 3 phần: làm gì, khi nào dùng / KHÔNG dùng (+ chỉ đích danh tool thay thế), đầu ra & mức tác dụng phụ
- Tham số có kiểu, enum, pattern, ví dụ hợp lệ
- Lỗi có cấu trúc: mọi Tool trả {"ok": bool, ...} với "error" + "hint", tuyệt đối không ném exception
- Tool ghi mức 2 (shop_create_ticket) có idempotency_key chống tạo bản ghi trùng và kiểm tra quyền ở Harness
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TICKETS_FILE = DATA_DIR / "tickets.json"

VALID_CATEGORIES = ("delivery_issue", "product_defect", "size_exchange", "other")
VALID_PRIORITIES = ("low", "normal", "high")
ORDER_ID_PATTERN = re.compile(r"^BN\d{4}$")
PHONE_PATTERN = re.compile(r"^0\d{9}$")
SHOE_SIZE_PATTERN = re.compile(r"^EU\s?(3[5-9]|4[0-6])$")
ACCESSORY_SIZES = {"S", "M", "L", "XL"}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    side_effect_level: int  # 0=read local, 1=read network/service, 2=reversible write, 3=irreversible write
    requires_approval: bool
    handler: Callable[..., dict[str, Any]]
    schema: dict[str, Any]


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def shop_get_order_status(order_id: str) -> dict[str, Any]:
    """Tra cứu trạng thái đơn hàng theo mã đơn chuẩn BN + 4 chữ số. Mức tác dụng phụ: 1."""
    raw = (order_id or "").strip().upper()
    if not ORDER_ID_PATTERN.fullmatch(raw):
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "invalid_order_id",
            "received": order_id,
            "hint": "Mã đơn hàng phải theo định dạng BN + 4 chữ số, ví dụ 'BN1024'. Hãy chuẩn hoá mã đơn rồi gọi lại shop_get_order_status.",
        }

    orders = _load_json(DATA_DIR / "orders.json", {})
    if raw not in orders:
        return {
            "ok": False,
            "error_type": "not_found",
            "error": "order_not_found",
            "order_id": raw,
            "hint": "Không tìm thấy mã đơn này. Hãy báo khách kiểm tra lại mã đơn hoặc hỏi thêm SĐT, KHÔNG gọi lại cùng mã đơn này.",
        }

    order = orders[raw]
    # Chỉ giữ các field gọn, rõ nghĩa để không làm phình Context
    return {
        "ok": True,
        "order_id": raw,
        "customer_name": order["customer_name"],
        "phone": order["phone"],
        "status": order["status"],
        "items": [
            {"sku": it["sku"], "name": it["name"], "size": it["size"], "qty": it["qty"]}
            for it in order["items"]
        ],
        "total_vnd": order["total_vnd"],
        "carrier": order.get("carrier"),
        "tracking_code": order.get("tracking_code"),
        "estimated_delivery": order.get("estimated_delivery"),
        "delivered_at": order.get("delivered_at"),
        "note": order.get("note"),
    }


def shop_check_inventory(
    product_query: str,
    size: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Tra cứu tồn kho và giá bán sản phẩm StrideVN (cắt gọn, bỏ log nội bộ). Mức tác dụng phụ: 0."""
    query = (product_query or "").strip()
    if not query:
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "empty_product_query",
            "hint": "Hãy truyền tên mẫu giày/phụ kiện hoặc mã SKU, ví dụ product_query='Stride Air Pro' hoặc 'SKU-RUN-01'.",
        }

    safe_limit = max(1, min(int(limit or 5), 10))
    normalized_size: str | None = None
    if size is not None and str(size).strip():
        s = str(size).strip().upper()
        if s in ACCESSORY_SIZES:
            normalized_size = s
        elif SHOE_SIZE_PATTERN.fullmatch(s):
            digits = re.sub(r"\D", "", s)
            normalized_size = f"EU {digits}"
        elif re.fullmatch(r"3[5-9]|4[0-6]", s):
            return {
                "ok": False,
                "error_type": "param_error",
                "error": "invalid_size_format",
                "received": size,
                "hint": f"Size giày phải có tiền tố 'EU ', ví dụ 'EU {s}'. Hãy sửa tham số size và gọi lại.",
            }
        else:
            return {
                "ok": False,
                "error_type": "param_error",
                "error": "invalid_size_format",
                "received": size,
                "hint": "Size giày dùng 'EU 38'..'EU 43'; phụ kiện dùng 'S', 'M', 'L'. Hãy kiểm tra lại size rồi gọi lại.",
            }

    inventory = _load_json(DATA_DIR / "inventory.json", [])
    q_lower = query.lower()
    matches = [
        item
        for item in inventory
        if q_lower in item["name"].lower()
        or q_lower in item["sku"].lower()
        or q_lower in item["category"].lower()
    ]

    if not matches:
        catalog_names = [f"{it['name']} ({it['sku']})" for it in inventory]
        return {
            "ok": False,
            "error_type": "not_found",
            "error": "product_not_found",
            "query": query,
            "hint": f"Không tìm thấy sản phẩm khớp '{query}'. Danh mục hiện có: {', '.join(catalog_names)}. Hãy thử lại bằng tên chính xác hoặc báo khách.",
        }

    sliced = matches[:safe_limit]
    items_out: list[dict[str, Any]] = []
    for it in sliced:
        # Chủ động loại bỏ trường kỹ thuật rác như internal_debug_log
        entry: dict[str, Any] = {
            "sku": it["sku"],
            "name": it["name"],
            "color": it["color"],
            "price_vnd": it["price_vnd"],
            "warehouse": it["warehouse"],
        }
        if normalized_size is not None:
            qty = it["stock_by_size"].get(normalized_size)
            entry["size"] = normalized_size
            entry["stock"] = qty if qty is not None else 0
            entry["available"] = bool(qty and qty > 0)
            entry["other_available_sizes"] = [
                sz for sz, cnt in it["stock_by_size"].items() if cnt > 0 and sz != normalized_size
            ]
        else:
            entry["available_sizes"] = {
                sz: cnt for sz, cnt in it["stock_by_size"].items() if cnt > 0
            }
            entry["out_of_stock_sizes"] = [
                sz for sz, cnt in it["stock_by_size"].items() if cnt == 0
            ]
        items_out.append(entry)

    return {
        "ok": True,
        "count": len(items_out),
        "total_matched": len(matches),
        "has_more": len(matches) > safe_limit,
        "items": items_out,
    }


def shop_create_ticket(
    customer_phone: str,
    category: str,
    summary: str,
    idempotency_key: str,
    order_id: str | None = None,
    priority: str = "normal",
) -> dict[str, Any]:
    """Tạo phiếu hỗ trợ (ticket) cho nhân viên xử lý. Mức tác dụng phụ: 2 (ghi hoàn tác được, có idempotency_key)."""
    phone = re.sub(r"[\s.-]", "", (customer_phone or "").strip())
    if not PHONE_PATTERN.fullmatch(phone):
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "invalid_phone",
            "received": customer_phone,
            "hint": "Số điện thoại khách hàng phải gồm 10 chữ số bắt đầu bằng 0, ví dụ '0901234567'. Hãy hỏi khách hoặc chuẩn hoá lại.",
        }

    if category not in VALID_CATEGORIES:
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "invalid_category",
            "received": category,
            "hint": f"category chỉ nhận một trong các giá trị: {', '.join(VALID_CATEGORIES)}.",
        }

    if priority not in VALID_PRIORITIES:
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "invalid_priority",
            "received": priority,
            "hint": f"priority chỉ nhận một trong các giá trị: {', '.join(VALID_PRIORITIES)}.",
        }

    clean_summary = (summary or "").strip()
    if len(clean_summary) < 8:
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "summary_too_short",
            "hint": "summary cần mô tả rõ vấn đề của khách (ít nhất 8 ký tự), ví dụ 'Đơn BN1024 giao chậm, nhờ nhắc GHN'.",
        }

    idem = (idempotency_key or "").strip()
    if not idem:
        return {
            "ok": False,
            "error_type": "param_error",
            "error": "missing_idempotency_key",
            "hint": "Bắt buộc truyền idempotency_key duy nhất cho yêu cầu này (ví dụ 'BN1024-delivery_issue-2026-12-12') để chống tạo ticket trùng.",
        }

    clean_order_id: str | None = None
    if order_id is not None and str(order_id).strip():
        clean_order_id = str(order_id).strip().upper()
        if not ORDER_ID_PATTERN.fullmatch(clean_order_id):
            return {
                "ok": False,
                "error_type": "param_error",
                "error": "invalid_order_id",
                "received": order_id,
                "hint": "Nếu gắn order_id, mã đơn phải có dạng BN + 4 chữ số (ví dụ 'BN1024').",
            }
        orders = _load_json(DATA_DIR / "orders.json", {})
        if clean_order_id not in orders:
            return {
                "ok": False,
                "error_type": "not_found",
                "error": "order_not_found",
                "order_id": clean_order_id,
                "hint": "Không thể gắn ticket vào mã đơn không tồn tại. Hãy xác nhận lại mã đơn hoặc bỏ trống order_id.",
            }

    tickets: list[dict[str, Any]] = _load_json(TICKETS_FILE, [])
    # Chống retry mù tạo bản ghi trùng bằng idempotency_key
    for existing in tickets:
        if existing.get("idempotency_key") == idem:
            return {
                "ok": True,
                "idempotent_replay": True,
                "ticket_id": existing["ticket_id"],
                "status": existing["status"],
                "priority": existing["priority"],
                "summary": existing["summary"],
                "note": "Ticket với idempotency_key này đã tồn tại; trả lại bản ghi cũ, không tạo trùng.",
            }

    ticket_id = f"TK{1001 + len(tickets)}"
    record = {
        "ticket_id": ticket_id,
        "idempotency_key": idem,
        "customer_phone": phone,
        "order_id": clean_order_id,
        "category": category,
        "priority": priority,
        "summary": clean_summary[:240],
        "status": "open_reversible",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    tickets.append(record)
    _save_json(TICKETS_FILE, tickets)

    return {
        "ok": True,
        "idempotent_replay": False,
        "ticket_id": ticket_id,
        "order_id": clean_order_id,
        "category": category,
        "priority": priority,
        "status": record["status"],
        "created_at": record["created_at"],
    }


TOOL_SPECS: dict[str, ToolSpec] = {
    "shop_get_order_status": ToolSpec(
        name="shop_get_order_status",
        side_effect_level=1,
        requires_approval=False,
        handler=shop_get_order_status,
        schema={
            "type": "function",
            "function": {
                "name": "shop_get_order_status",
                "description": (
                    "Tra cứu trạng thái hiện tại, sản phẩm, đơn vị vận chuyển và ngày giao dự kiến của MỘT đơn hàng StrideVN. "
                    "Dùng khi khách hỏi tiến độ giao hàng hoặc chi tiết đơn hàng; KHÔNG dùng để kiểm tra tồn kho sản phẩm (hãy dùng shop_check_inventory) và KHÔNG dùng để gửi khiếu nại (hãy dùng shop_create_ticket). "
                    "Ví dụ: order_id='BN1024'. Trả về JSON gọn có field ok/status/items hoặc lỗi kèm hint. Tác dụng phụ mức 1 (chỉ đọc, không sửa dữ liệu)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {
                            "type": "string",
                            "pattern": "^BN\\d{4}$",
                            "description": "Mã đơn hàng gồm 'BN' + 4 chữ số, ví dụ 'BN1024'.",
                        }
                    },
                    "required": ["order_id"],
                },
            },
        },
    ),
    "shop_check_inventory": ToolSpec(
        name="shop_check_inventory",
        side_effect_level=0,
        requires_approval=False,
        handler=shop_check_inventory,
        schema={
            "type": "function",
            "function": {
                "name": "shop_check_inventory",
                "description": (
                    "Kiểm tra tồn kho, size còn hàng và giá bán của sản phẩm StrideVN theo tên, mã SKU hoặc nhóm hàng. "
                    "Dùng khi khách hỏi mẫu giày/phụ kiện hoặc size có còn không; KHÔNG dùng để tra trạng thái đơn đã đặt (hãy dùng shop_get_order_status). "
                    "Ví dụ: product_query='Stride Air Pro', size='EU 40'. Trả về tối đa limit (mặc định 5) sản phẩm gọn có SKU, giá VND và tồn kho. Tác dụng phụ mức 0 (chỉ đọc cục bộ)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_query": {
                            "type": "string",
                            "description": "Tên sản phẩm, mã SKU hoặc danh mục (ví dụ 'Stride Air Pro', 'SKU-RUN-01', 'running_shoes').",
                        },
                        "size": {
                            "type": "string",
                            "description": "Kích cỡ cần kiểm tra (tuỳ chọn). Giày dùng 'EU 38'..'EU 43', phụ kiện dùng 'S'/'M'/'L'.",
                        },
                        "limit": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 10,
                            "default": 5,
                            "description": "Số lượng sản phẩm tối đa trả về (1..10, mặc định 5).",
                        },
                    },
                    "required": ["product_query"],
                },
            },
        },
    ),
    "shop_create_ticket": ToolSpec(
        name="shop_create_ticket",
        side_effect_level=2,
        requires_approval=False,  # Mức 2: ghi hoàn tác được vào danh sách ticket nháp/mở, kiểm soát bằng idempotency_key ở Harness
        handler=shop_create_ticket,
        schema={
            "type": "function",
            "function": {
                "name": "shop_create_ticket",
                "description": (
                    "Tạo một phiếu hỗ trợ (ticket) cho nhân viên StrideVN xử lý sự cố giao hàng, sản phẩm lỗi hoặc yêu cầu đổi size. "
                    "Chỉ dùng khi khách thực sự yêu cầu hỗ trợ/khiếu nại cần nhân viên theo dõi; KHÔNG dùng cho câu hỏi tra cứu đơn (dùng shop_get_order_status) hoặc hỏi tồn kho (dùng shop_check_inventory), và KHÔNG tự thực hiện hoàn tiền (mức 3 cần người duyệt). "
                    "Ví dụ: customer_phone='0901234567', category='delivery_issue', order_id='BN1024', priority='high', summary='Đơn BN1024 giao chậm, nhờ nhắc GHN', idempotency_key='BN1024-delivery-20261212'. "
                    "Trả về mã ticket (TK1001...) hoặc lỗi kèm hint. Tác dụng phụ mức 2 (ghi hoàn tác được, bắt buộc idempotency_key)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "customer_phone": {
                            "type": "string",
                            "pattern": "^0\\d{9}$",
                            "description": "Số điện thoại 10 chữ số của khách hàng, ví dụ '0901234567'.",
                        },
                        "category": {
                            "type": "string",
                            "enum": list(VALID_CATEGORIES),
                            "description": "Nhóm sự cố: delivery_issue | product_defect | size_exchange | other.",
                        },
                        "summary": {
                            "type": "string",
                            "description": "Tóm tắt ngắn gọn vấn đề cần nhân viên xử lý (tối thiểu 8 ký tự).",
                        },
                        "idempotency_key": {
                            "type": "string",
                            "description": "Khoá chống trùng duy nhất cho yêu cầu này (ví dụ 'BN1024-delivery_issue-2026-12-12').",
                        },
                        "order_id": {
                            "type": "string",
                            "pattern": "^BN\\d{4}$",
                            "description": "Mã đơn hàng liên quan nếu có, ví dụ 'BN1024'.",
                        },
                        "priority": {
                            "type": "string",
                            "enum": list(VALID_PRIORITIES),
                            "default": "normal",
                            "description": "Mức ưu tiên: low | normal | high.",
                        },
                    },
                    "required": ["customer_phone", "category", "summary", "idempotency_key"],
                },
            },
        },
    ),
}

# Danh sách schema cố định theo thứ tự xác định để thân thiện với KV Prefix Cache
STATIC_TOOL_SCHEMAS: list[dict[str, Any]] = [
    TOOL_SPECS[name].schema for name in sorted(TOOL_SPECS.keys())
]
