"""Lab Buổi 2 — Persistent Memory có vòng đời (Tính năng 3, Slide 2 tr. 8-18):
- Lưu fact khách hàng vào file JSON (data/memory.json) kèm source và date.
- Xử lý xung đột khi thông tin thay đổi: đánh dấu fact cũ status='superseded' (không chỉ append mù).
- Quên có chủ đích (forgetting): xoá fact ngắn hạn (ephemeral=True, ví dụ temp_mood) khi sang phiên mới.
- Nạp có chọn lọc (selective recall): chỉ lấy các fact active liên quan tới câu hỏi hiện tại để đưa vào Context.
"""

from __future__ import annotations

import json
import re
from datetime import date as date_cls
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from buoi1.llm_client import LLMClient

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_MEMORY_FILE = DATA_DIR / "memory.json"

FactKey = Literal[
    "customer_name",
    "shoe_size",
    "preferred_style",
    "preferred_delivery",
    "preferred_color",
    "temp_mood",
]

KEY_TAGS: dict[str, list[str]] = {
    "customer_name": ["profile", "customer", "greeting", "order", "ticket", "shoe"],
    "shoe_size": ["shoe", "size", "inventory", "stock", "exchange", "giày", "cỡ", "đổi", "mua"],
    "preferred_style": ["shoe", "style", "running", "trail", "inventory", "giày", "chạy", "mua"],
    "preferred_delivery": ["delivery", "order", "ship", "giao", "đơn", "ticket", "vận chuyển"],
    "preferred_color": ["shoe", "color", "inventory", "màu", "giày"],
    "temp_mood": ["ephemeral", "mood"],
}


class ExtractedFactItem(BaseModel):
    key: FactKey = Field(
        description=(
            "Loại fact: customer_name (tên khách), shoe_size (cỡ giày dạng 'EU 39' hoặc 'EU 40'), "
            "preferred_style (loại giày ưa thích như 'running_shoes' hoặc 'trail_shoes'), "
            "preferred_delivery (khung giờ/yêu cầu giao hàng như 'giờ hành chính'), "
            "preferred_color (màu yêu thích), temp_mood (cảm xúc tạm thời như 'annoyed', 'happy')."
        )
    )
    value: str = Field(description="Giá trị ngắn gọn, chuẩn hoá của fact.")
    ephemeral: bool = Field(
        default=False,
        description="True nếu là thông tin ngắn hạn chỉ dùng trong phiên hiện tại (ví dụ temp_mood); False nếu cần nhớ lâu dài.",
    )


class ExtractedFacts(BaseModel):
    facts: list[ExtractedFactItem] = Field(
        default_factory=list,
        description="Danh sách fact rút ra TRỰC TIẾP từ câu nói của khách. Trả mảng rỗng nếu không có fact mới.",
    )


EXTRACT_SYSTEM_PROMPT = """Bạn là bộ trích xuất bộ nhớ (Memory Extractor) cho Helpdesk Agent của cửa hàng giày chạy bộ StrideVN.
Chỉ trích xuất những thông tin KHÁCH HÀNG TRỰC TIẾP KHẲNG ĐỊNH về bản thân họ trong tin nhắn hiện tại.
Quy tắc:
- customer_name: tên khách tự giới thiệu (ví dụ "Minh Anh" -> "Nguyễn Minh Anh" nếu có họ, hoặc "Minh Anh").
- shoe_size: cỡ giày khách mang/đo lại (chuẩn hoá thành "EU 39", "EU 40"...). Nếu khách nói trước mang EU 39 nhưng giờ đo lại là EU 40 mới vừa, chỉ xuất giá trị MỚI NHẤT là "EU 40".
- preferred_style: dòng giày khách hay dùng/thích (ví dụ "running_shoes", "trail_shoes").
- preferred_delivery: khung giờ nhận hàng ưa thích (ví dụ "giờ hành chính").
- temp_mood: cảm xúc nhất thời (ví dụ "annoyed"), LUÔN đặt ephemeral=true.
- KHÔNG suy đoán hoặc bịa fact không có trong câu nói. Nếu không có fact nào, trả {"facts": []}."""


class CustomerMemoryStore:
    """Kho Persistent Memory lưu trên file JSON với vòng đời đầy đủ: ghi, cập nhật, quên, recall có chọn lọc."""

    def __init__(self, path: Path = DEFAULT_MEMORY_FILE) -> None:
        self.path = path
        self._data: dict[str, list[dict[str, Any]]] = self._load()

    def _load(self) -> dict[str, list[dict[str, Any]]]:
        if not self.path.exists():
            return {}
        with open(self.path, "r", encoding="utf-8") as f:
            raw = json.load(f)
            return raw if isinstance(raw, dict) else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def reset(self) -> None:
        self._data = {}
        self._save()

    def upsert_fact(
        self,
        customer_id: str,
        key: str,
        value: str,
        source: str,
        fact_date: str | None = None,
        ephemeral: bool = False,
    ) -> dict[str, Any]:
        """Ghi hoặc cập nhật fact, xử lý xung đột bằng cách đánh dấu fact cũ 'superseded' kèm nguồn & ngày."""
        today = fact_date or date_cls.today().isoformat()
        records = self._data.setdefault(customer_id, [])

        # Kiểm tra xem có fact active trùng key không
        for rec in records:
            if rec["key"] == key and rec["status"] == "active":
                if rec["value"].strip().lower() == value.strip().lower():
                    # Không đổi giá trị -> chỉ cập nhật last_confirmed_date
                    rec["last_confirmed_date"] = today
                    self._save()
                    return {"action": "unchanged", "fact": rec}

        new_id = f"F{len(records) + 1:03d}"
        replaced_old: list[str] = []
        for rec in records:
            if rec["key"] == key and rec["status"] == "active":
                rec["status"] = "superseded"
                rec["replaced_by"] = new_id
                rec["replaced_at"] = today
                rec["replaced_source"] = source
                replaced_old.append(f"{rec['fact_id']}({rec['value']})")

        new_fact = {
            "fact_id": new_id,
            "key": key,
            "value": value.strip(),
            "tags": KEY_TAGS.get(key, [key]),
            "source": source,
            "date": today,
            "ephemeral": bool(ephemeral),
            "status": "active",
            "replaced_by": None,
        }
        records.append(new_fact)
        self._save()
        action = "updated" if replaced_old else "created"
        return {"action": action, "fact": new_fact, "superseded": replaced_old}

    def forget_ephemeral(self, customer_id: str) -> list[dict[str, Any]]:
        """Quên có chủ đích: xoá các fact ngắn hạn (ephemeral=True) khi bắt đầu phiên mới."""
        records = self._data.get(customer_id, [])
        removed = [r for r in records if r.get("ephemeral") and r.get("status") == "active"]
        if removed:
            self._data[customer_id] = [
                r for r in records if not (r.get("ephemeral") and r.get("status") == "active")
            ]
            self._save()
        return removed

    def get_all_records(self, customer_id: str) -> list[dict[str, Any]]:
        return list(self._data.get(customer_id, []))

    def recall_selective(
        self,
        customer_id: str,
        query: str,
        max_facts: int = 4,
    ) -> list[dict[str, Any]]:
        """Nạp có chọn lọc: chỉ trả về các fact 'active' liên quan tới ngữ cảnh câu hỏi."""
        records = [r for r in self._data.get(customer_id, []) if r.get("status") == "active"]
        if not records:
            return []

        q_lower = (query or "").lower()
        q_tokens = set(re.findall(r"[\w]+", q_lower))

        scored: list[tuple[int, dict[str, Any]]] = []
        for rec in records:
            score = 0
            # customer_name luôn hữu ích nhẹ để chào đúng tên khách quay lại
            if rec["key"] == "customer_name":
                score += 2
            tags = [t.lower() for t in rec.get("tags", [])]
            for tag in tags:
                if tag in q_lower or tag in q_tokens:
                    score += 3
            # Khớp trực tiếp từ khoá miền giày/size/đơn hàng
            if rec["key"] in ("shoe_size", "preferred_style", "preferred_color") and any(
                kw in q_lower for kw in ("giày", "size", "cỡ", "đôi", "stride", "tồn kho", "đổi", "mua")
            ):
                score += 4
            if rec["key"] == "preferred_delivery" and any(
                kw in q_lower for kw in ("giao", "ship", "đơn", "ghn", "ticket", "vận chuyển")
            ):
                score += 4

            if score > 0:
                scored.append((score, rec))

        scored.sort(key=lambda pair: (-pair[0], pair[1]["date"]))
        return [rec for _, rec in scored[:max_facts]]

    def format_memory_for_context(self, facts: list[dict[str, Any]]) -> str:
        """Định dạng gọn các fact đã được chọn để inject vào dynamic suffix của Context."""
        if not facts:
            return ""
        lines = ["[Customer Memory — Selected Active Facts]"]
        for f in facts:
            lines.append(
                f"- {f['key']}: {f['value']} (source={f['source']}, date={f['date']}, id={f['fact_id']})"
            )
        return "\n".join(lines)


def extract_and_store_facts(
    client: LLMClient,
    store: CustomerMemoryStore,
    customer_id: str,
    user_message: str,
    session_id: str,
    fact_date: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Dùng Structured Output để rút trích fact từ lời khách và lưu vào Memory Store."""
    schema = ExtractedFacts.model_json_schema()
    schema["additionalProperties"] = False
    # Đảm bảo strict schema tương thích mọi nhánh con
    for defn in schema.get("$defs", {}).values():
        if isinstance(defn, dict) and defn.get("type") == "object":
            defn["additionalProperties"] = False

    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "ExtractedFacts",
            "strict": True,
            "schema": schema,
        },
    }

    reply = client.chat(
        messages=[
            {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        response_format=response_format,
        max_tokens=260,
    )
    usage = reply["usage"]
    raw = reply["content"].strip()
    if raw.startswith("```"):
        raw = "\n".join(raw.splitlines()[1:-1]).strip()

    try:
        parsed = ExtractedFacts.model_validate_json(raw)
    except (ValidationError, json.JSONDecodeError):
        return [], usage

    events: list[dict[str, Any]] = []
    for item in parsed.facts:
        is_ephemeral = item.ephemeral or item.key == "temp_mood"
        ev = store.upsert_fact(
            customer_id=customer_id,
            key=item.key,
            value=item.value,
            source=session_id,
            fact_date=fact_date,
            ephemeral=is_ephemeral,
        )
        events.append(ev)
    return events, usage
