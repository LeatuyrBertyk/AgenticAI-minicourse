# StrideVN Helpdesk Agent

---

## 1. Doanh nghiệp hư cấu & 5 loại yêu cầu khách hay gửi

**Doanh nghiệp:** **StrideVN** (bán lẻ giày chạy bộ, giày chạy trail và phụ kiện chạy bộ; mã đơn dạng `BN` + 4 chữ số như `BN1024`, mã ticket dạng `TK1001`).

| # | Mã `intent` | Loại yêu cầu khách hay gửi | Ví dụ câu hỏi |
|---|---|---|---|
| 1 | `order_status` | Tra cứu trạng thái đơn hàng, vận chuyển, ngày giao dự kiến | *"Đơn BN1024 giao tới đâu rồi shop? SĐT 0901234567"* |
| 2 | `inventory_check` | Kiểm tra tồn kho theo mẫu giày, size, giá bán | *"Giày Stride Air Pro size EU 40 còn hàng không?"* |
| 3 | `return_exchange` | Yêu cầu đổi size, đổi mẫu hoặc hoàn trả sản phẩm | *"Mình mua đôi size EU 39 hơi chật, muốn đổi sang EU 40"* |
| 4 | `support_ticket` | Báo lỗi sản phẩm, giao thiếu, giao trễ và tạo phiếu hỗ trợ | *"Đơn BN1025 bị bung keo đế, tạo ticket bảo hành giúp mình"* |
| 5 | `policy_faq` | Hỏi chính sách đổi trả, bảo hành, phí ship, giờ mở cửa | *"Shop hỗ trợ đổi size trong vòng bao nhiêu ngày?"* |

---

## 2. Ma trận quyền bộ Tool

Bộ Tool được gộp theo tác vụ (tổng cộng 5 Tool cho toàn bộ 8 tính năng bắt buộc, $\le 6$ Tool) với phân mức tác dụng phụ rõ ràng ở tầng thực thi (Harness):

| # | Tên Tool | Trạng thái | Mức tác dụng phụ | Lý do phân mức | Phê duyệt (nếu mức 3) |
|---|---|---|---|---|---|
| 1 | `shop_check_inventory` | Đã cài (Buổi 2) | **0 - Chỉ đọc cục bộ** | Chỉ đọc `data/inventory.json`, cắt gọn tối đa `limit` mục, không sửa state | Không cần |
| 2 | `shop_get_order_status` | Đã cài (Buổi 2) | **1 - Đọc dịch vụ/đơn hàng** | Chỉ đọc dữ liệu đơn hàng, giới hạn trường trả về, an toàn retry khi timeout | Không cần |
| 3 | `shop_search_policy` | Dự kiến (Buổi 4 · RAG) | **1 - Đọc tri thức/RAG** | Truy vấn kho chính sách có trích dẫn nguồn, không thay đổi dữ liệu | Không cần |
| 4 | `shop_create_ticket` | Đã cài (Buổi 2) | **2 - Ghi hoàn tác được** | Ghi ticket vào `data/tickets.json` ở trạng thái `open_reversible`, bắt buộc `idempotency_key` chống trùng | Kiểm soát ở Harness (không retry mù) |
| 5 | `shop_process_refund_or_exchange` | Dự kiến (Buổi 5) | **3 - Ghi không hoàn tác được** | Hoàn tiền/xác nhận đổi trả ảnh hưởng trực tiếp tài chính và tồn kho | **Bắt buộc nhân viên CSKH duyệt** tại Approval Gate trước khi thực thi |

---

## 3. Cấu trúc thư mục

```text
lab/
├── README.md
├── data/
│   ├── orders.json              # Dữ liệu giả đơn hàng (BN1024..BN1027)
│   ├── inventory.json           # Dữ liệu giả tồn kho sản phẩm (kèm trường kỹ thuật cần lọc bỏ)
│   ├── tickets.json             # Phiếu hỗ trợ được tạo bởi shop_create_ticket (Buổi 2)
│   └── memory.json              # Persistent Memory lưu fact khách hàng có source, date, status (Buổi 2)
├── buoi1/                       # Lab Buổi 1: Helpdesk Agent tối thiểu
│   ├── llm_client.py            # Wrapper gọi API chuẩn OpenAI (FIT-AI / Qwen-27B)
│   ├── schemas.py               # Tính năng 1: Schema Pydantic IntentClassification + constrained output + retry
│   ├── tools.py                 # Tính năng 2: 2 Tool đọc cơ bản (get_order, check_inventory)
│   ├── agent.py                 # Vòng lặp viết tay (s1_03) + ngân sách bước + LoopDetector (s1_04)
│   └── run_buoi1.py             # Chạy 3 câu hỏi mẫu + 2 bài kiểm thử điều kiện dừng -> runs/buoi1.txt
├── buoi2/                       # Lab Buổi 2: Memory, Compaction và Bộ Tool chuẩn hoá
│   ├── tools.py                 # Tính năng 4: 3 Tool theo Checklist Tool Contract + lỗi {"ok","error","hint"} + idempotency_key
│   ├── memory.py                # Tính năng 3: Memory Lifecycle (ghi, cập nhật superseded, quên ephemeral, nạp chọn lọc)
│   ├── context_manager.py       # Cắt gọn Tool output + Compaction tạo StructuredCheckpoint + giữ Static Prefix
│   ├── agent.py                 # Helpdesk Agent v2 tích hợp đầy đủ Harness Buổi 2
│   └── run_buoi2.py             # Chạy 2 phiên liên tiếp (Session 1 -> Session 2) + kiểm chứng Contract -> runs/buoi2.txt
└── runs/
    ├── buoi1.txt                # Log chạy thực tế Lab Buổi 1
    └── buoi2.txt                # Log chạy thực tế Lab Buổi 2
```

---

## 4. Hướng dẫn cài đặt và chạy

### Cấu hình môi trường

Cài đặt dependencies từ thư mục gốc repository (`pip install -e .`, xem [`../README.md`](../README.md)) và thiết lập biến môi trường:

```bash
export OPENAI_API_KEY="<your-api-key>"
export OPENAI_BASE_URL="https://api-fit.hcmus.edu.vn/v1"
export OPENAI_MODEL="Qwen-27B"
```

### Chạy Lab buổi 1

```bash
cd lab
python3 -m buoi1.run_buoi1
```

Kết quả được ghi vào `runs/buoi1.txt` gồm:
- 3 câu hỏi mẫu thực tế (tra cứu đơn hàng có mã đơn + SĐT, tra cứu tồn kho theo mẫu & size, tra cứu đơn không tồn tại và dừng đúng lúc).
- 2 bài kiểm thử xác định cho Harness (`budget_exceeded` kiểu `s1_03` và `loop_detected` dừng ở lần lặp thứ 3 kiểu `s1_04`).

### Chạy Lab buổi 2

```bash
cd lab
python3 -m buoi2.run_buoi2
```

Kết quả được ghi vào `runs/buoi2.txt` gồm:
- **Phiên 1 (`session-1`):** Ghi nhận fact khách hàng kèm `source` và `date`, cập nhật cỡ giày `EU 39 -> EU 40` (đánh dấu fact cũ `superseded`), tạo ticket `TK1001` qua `shop_create_ticket`, và kích hoạt **Compaction** tạo `StructuredCheckpoint` khi vượt ngưỡng lịch sử.
- **Phiên 2 (`session-2`):** Khởi tạo phiên mới hoàn toàn trống lịch sử, quên có chủ đích fact ngắn hạn (`temp_mood`), nạp có chọn lọc từ `data/memory.json` và chứng minh Agent dùng đúng `shoe_size=EU 40`, tên khách và khung giờ giao hàng từ Phiên 1.
- **Kiểm chứng Tool Contract:** Lỗi có cấu trúc `{"ok", "error", "hint"}`, chống tạo ticket trùng bằng `idempotency_key`, và cắt gọn observation khi kết quả Tool vượt ngưỡng.
