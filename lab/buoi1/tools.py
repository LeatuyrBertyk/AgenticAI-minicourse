"""Tính năng 2 (Buổi 1): 2 Tool đọc cơ bản trên dữ liệu giả JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> Any:
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


def get_order(order_id: str) -> dict[str, Any]:
    """Tra cứu thông tin đơn hàng từ data/orders.json theo mã đơn (ví dụ BN1024)."""
    orders = _load_json("orders.json")
    key = (order_id or "").strip().upper()
    if key not in orders:
        return {
            "found": False,
            "order_id": key,
            "message": f"Không tìm thấy đơn hàng '{key}' trong hệ thống.",
        }
    return {"found": True, "order": orders[key]}


def check_inventory(product_name: str, size: str | None = None) -> dict[str, Any]:
    """Tra cứu tồn kho sản phẩm từ data/inventory.json theo tên sản phẩm và size (tuỳ chọn)."""
    inventory = _load_json("inventory.json")
    query = (product_name or "").strip().lower()
    size_query = (size or "").strip().upper()

    matches = [
        item
        for item in inventory
        if query in item["name"].lower() or query in item["sku"].lower()
    ]
    if not matches:
        return {
            "found": False,
            "query": product_name,
            "message": f"Không tìm thấy sản phẩm khớp với '{product_name}'.",
        }

    results = []
    for item in matches:
        entry: dict[str, Any] = {
            "sku": item["sku"],
            "name": item["name"],
            "color": item["color"],
            "price_vnd": item["price_vnd"],
            "warehouse": item["warehouse"],
        }
        if size_query:
            normalized = size_query if size_query.startswith("EU ") or size_query in {"S", "M", "L"} else f"EU {size_query}"
            qty = item["stock_by_size"].get(normalized, item["stock_by_size"].get(size_query))
            entry["requested_size"] = normalized
            entry["stock"] = qty if qty is not None else 0
            entry["available"] = bool(qty and qty > 0)
        else:
            entry["stock_by_size"] = item["stock_by_size"]
        results.append(entry)

    return {"found": True, "results": results}


TOOL_REGISTRY: dict[str, Callable[..., dict[str, Any]]] = {
    "get_order": get_order,
    "check_inventory": check_inventory,
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Tra cứu trạng thái, sản phẩm và lịch giao của một đơn hàng theo mã đơn (ví dụ BN1024).",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Mã đơn hàng, ví dụ BN1024.",
                    }
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": "Kiểm tra tồn kho và giá bán của một sản phẩm theo tên hoặc mã SKU, có thể lọc theo size.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {
                        "type": "string",
                        "description": "Tên sản phẩm hoặc mã SKU, ví dụ 'Stride Air Pro'.",
                    },
                    "size": {
                        "type": "string",
                        "description": "Kích cỡ muốn kiểm tra (tuỳ chọn), ví dụ 'EU 40' hoặc 'M'.",
                    },
                },
                "required": ["product_name"],
            },
        },
    },
]
