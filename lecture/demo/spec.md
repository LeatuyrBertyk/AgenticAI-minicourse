Build spec: LangChain Tool Use & Skill Use Lab

1. Deliverables

Build repository gồm 5 project Python độc lập, mỗi project có UI chat Streamlit, phần xem state/context và agent LangChain chạy được. Hoàn thiện code, dữ liệu mẫu, skill, tests và tài liệu chạy project. Không dừng ở scaffolding hoặc pseudocode.

|Project                |Tools                            |Skills                        |
|-----------------------|---------------------------------|------------------------------|
|`stage-00-chat`        |Không có                         |Không có                      |
|`stage-01-files`       |`read_file`, `write_file`        |Không có                      |
|`stage-02-skills`      |`read_file`, `write_file`        |`weekly-report`               |
|`stage-03-bash`        |`read_file`, `write_file`, `bash`|`weekly-report`               |
|`stage-04-script-skill`|`read_file`, `write_file`, `bash`|`weekly-report`, `csv-quality`|

Yêu cầu kiến trúc:

• Mỗi thư mục là một project hoàn chỉnh: dependency, configuration, source, workspace, fixtures và tests riêng.
• Cho phép copy code giữa các project. Project sau kế thừa code bằng cách sao chép project trước rồi thêm capability cần thiết.
• Không import code từ project khác hoặc từ package dùng chung ở root.
• Không có stage selector, capability flag, --stage, registry stage, factory theo stage hoặc cơ chế bật/tắt tool/skill.
• Mỗi agent.py đăng ký danh sách tool trực tiếp. Catalog đọc các skill thực sự có trong workspace của project đó.
• Copy riêng một thư mục stage ra khỏi repository vẫn cài và chạy được.
• Giữ tên hàm, cách tổ chức và UI nhất quán giữa các project để so sánh source dễ dàng.

2. Stack và phạm vi

• Python 3.11+, uv, LangChain, langchain-openai, Streamlit.
• Dùng from langchain.agents import create_agent và model hỗ trợ native tool calling.
• Dùng ChatOpenAI; model name và base URL cấu hình qua .env.
• Tự implement file tools, Bash tool, skill catalog và load skill bằng read_file.
• UI dùng các component Streamlit chuẩn. Không thêm React, Next.js, FastAPI, JavaScript frontend hoặc custom CSS framework.
• Không dùng Deep Agents hoặc thư viện tự động tích hợp skill để thay phần catalog/load.
• Không multi-agent, planner riêng, MCP, vector database, authentication, database hay deploy cloud.
• Bash đồng bộ, command ngắn. Không async subprocess, polling, background jobs hoặc streaming stdout.
• Không bắt buộc token streaming của câu trả lời. Ưu tiên code đơn giản và tool trace đúng.

Kiểm tra tài liệu chính thức và pin dependency tương thích tại thời điểm build. Mỗi project có pyproject.toml và uv.lock riêng. Không trộn API agent legacy với API hiện hành.

3. Cấu trúc repository

agent-tools-skills-lab/
  README.md
  STAGE-DIFFS.md
  student-assignment.md
  verification.md
  stage-00-chat/
  stage-01-files/
  stage-02-skills/
  stage-03-bash/
  stage-04-script-skill/

Cấu trúc mỗi project, chỉ có module/tài nguyên cần cho project đó:

stage-04-script-skill/
  app.py
  agent.py
  config.py
  prompts.py
  trace.py
  observer.py
  paths.py
  tools/
    __init__.py
    files.py
    bash.py
  skill_catalog.py
  pyproject.toml
  uv.lock
  .env.example
  .gitignore
  README.md
  reset_workspace.py
  fixtures/
    data/
    skills/
  workspace/
    data/
    skills/
    output/
  traces/
  tests/

Stage 00 gồm UI, agent, config, prompt, trace, observer và tests liên quan. Phần xem state/context phải hoạt động ngay từ stage 00. Không đặt sẵn file tool hoặc module skill trống vào stage 00. Stage 01 không chứa skill loader. Stage 02 không chứa Bash module. Stage 03 không chứa csv-quality.

Resolve project root từ vị trí source file; không phụ thuộc terminal đang ở thư mục nào. Workspace và traces luôn thuộc project hiện tại.

4. Cài đặt và cấu hình

Mỗi project chạy bằng cùng cách:

cd stage-02-skills
uv sync
cp .env.example .env
# Điền credential và model vào .env
uv run streamlit run app.py

.env.example gồm OPENAI_API_KEY, MODEL_NAME, OPENAI_BASE_URL tùy chọn. Dùng python-dotenv để load file .env của đúng project.

• Không hard-code credential hoặc model name trong source/skill.
• Không mặc định truyền temperature hay tham số model không hỗ trợ.
• Nếu thiếu cấu hình, UI hiển thị thông báo cần bổ sung và không gọi model.
• Nếu dùng OpenAI-compatible endpoint, ghi rõ endpoint cần hỗ trợ tool calling tương thích.
• Không có form nhập API key trên UI, không in key vào trace/log.
• Dữ liệu workspace khởi tạo sẵn hoặc tự copy từ fixtures khi lần đầu chạy. Không ghi đè workspace ở mỗi lần Streamlit rerun.
• uv run python reset_workspace.py khôi phục fixture của project. Chỉ thao tác workspace có marker của lab; giữ traces. Không tự xóa đường dẫn tùy ý.

5. UI chung cho tất cả project

Tạo một trang chat đơn giản:

1. Tiêu đề cố định của project và một dòng mô tả khả năng hiện có.
2. Chat history bằng st.chat_message.
3. Input bằng st.chat_input.
4. Nút Cuộc trò chuyện mới để xóa conversation state, không xóa output/traces.
5. Trạng thái Đang xử lý trong lúc gọi agent.
6. Tool trace gắn với từng lượt assistant, nằm trong expander Các bước thực hiện.
7. Phần State & Context có ở cả 5 project, theo mục 5.1.
8. Từ stage 01: mục File đầu ra, cho chọn file trong workspace/output/, xem Markdown/text và tải xuống.

UI tiếng Việt, dùng theme mặc định dễ đọc. Dùng hai cột: chat bên trái, State & Context bên phải. Dùng expander để mở nội dung chi tiết, không dashboard phức tạp, nhiều tab hoặc selector chọn stage. State có thể hiện danh sách tool/skill rỗng nhưng không có nút bật/tắt capability.

Tool trace hiển thị tên tool, arguments, result và lỗi nếu có. Hiển thị JSON có cấu trúc bằng st.json, nội dung text bằng component phù hợp. Giữ final answer tách khỏi trace. Không gắn nhãn “suy nghĩ” cho nội dung model không cung cấp.

Consume agent stream ở mức graph updates/events trong cùng luồng Python, cập nhật trace và State & Context theo event thực tế. Dùng observer hook để ghi nhận trước/sau model call và tool execution khi cần. Không cần streaming token hoặc worker thread. Không chỉ gọi invoke rồi hiển thị state cuối cùng: UI phải có cập nhật trong lúc chạy. Không tạo một agent loop riêng trong UI.

Giữ state bằng st.session_state:

• Model history chứa đầy đủ AI messages, tool calls và tool results để tiếp tục conversation đúng.
• UI history lưu user text, final answer và trace theo từng lượt. Không đưa bản tóm tắt UI thay cho tool messages trong model history.
• Rerun do xem/tải file không gọi lại model và không thực thi lại tool.
• Mỗi input được thực thi đúng một lần. Không append trùng user message khi hợp nhất result.
• Nút cuộc trò chuyện mới xóa model/UI history, counters, snapshots và các chỉ báo skill đã load của conversation cũ. Tạo conversation_id mới; không xóa trace lưu trên đĩa hoặc file output.
• Lỗi runtime/provider phải hiển thị trên UI, giữ trace đã có. Không tiếp tục bằng history có tool call chưa được trả result; rollback history về trước lượt lỗi hoặc yêu cầu bắt đầu conversation mới. Không âm thầm chạy lại thao tác ghi file.

File preview là thao tác của UI, không phải tool call của agent. Không tự đưa nội dung file preview vào model context. Không dùng global cache cho conversation history. Chạy local, một người dùng cho mỗi project; không triển khai chia sẻ workspace đa người dùng.

5.1. State & Context: bắt buộc ở cả 5 project

Implement observer.py nhỏ, dùng dict/dataclass và snapshot JSON-serializable. Copy module này sang từng project; không tạo framework observability hoặc dependency dịch vụ ngoài. Observer chỉ quan sát, không sửa prompt, route task, gọi model/tool hoặc load skill thay agent.

A. Định nghĩa counters và trạng thái

Hiển thị rõ các khái niệm, không dùng một số “turn” chung cho mọi loại bước:

|Trường UI               |Định nghĩa                                                       |
|------------------------|-----------------------------------------------------------------|
|Lượt chat               |Một lần user submit input; bắt đầu từ 1 trong conversation       |
|Lần gọi model trong lượt|Tăng trước mỗi model request thực tế; reset khi user gửi lượt mới|
|Bước sự kiện trong lượt |Sequence của observer events, không phải LangGraph recursion step|
|Tool calls trong lượt   |Số tool calls thực thi, mỗi call có ID riêng                     |
|Trạng thái              |Sẵn sàng / Đang gọi model / Đang chạy tool / Hoàn tất / Lỗi      |

Nếu có model retry, ghi attempt riêng; nếu integration không quan sát được retry nội bộ, chỉ đếm lời gọi quan sát được và ghi rõ phạm vi. Không suy số lần gọi model từ độ dài history hoặc số tool calls. Một model response có thể yêu cầu nhiều tool calls.

Khi chạy tool, hiển thị tên tool đang chạy; khi lỗi, giữ last observed state và đánh dấu lượt lỗi. Nút xem snapshot hoặc tải file không tăng counters. Stage 00 vẫn có lượt chat, model call, system prompt, messages và trạng thái; tool calls bằng 0.

B. Context chuẩn bị gửi tới model

Ngay trước mỗi model call, lưu snapshot request ở lớp LangChain:

• System message/prompt thực tế của request, gồm catalog nếu có.
• Danh sách messages theo đúng thứ tự: user, assistant và tool; giữ role, content, tool calls và tool_call_id.
• Tools được cung cấp cho request: tên, description và argument schema. Hiển thị schema ở mục riêng, không giả tool schemas là text messages.
• conversation_id, run_id, lượt chat, model call index, event sequence, thời điểm và model name.
• Số messages, độ dài ký tự; token usage nếu provider thực sự trả về sau response.

Dùng middleware/model hook phù hợp phiên bản đã pin để capture ngay sát model invocation, sau các biến đổi prompt của ứng dụng. Chỉ dùng graph state messages có thể bỏ sót system prompt hoặc tools; không trình bày chúng là toàn bộ model context. Nếu dùng wrapper hook, capture request đưa vào handler mà không gọi handler hai lần.

Gắn nhãn Context gửi model (lớp LangChain). Snapshot không phải provider wire payload, tokenizer output, hidden reasoning hay context bên trong model. Không tuyên bố quan sát được provider instructions ẩn. Token estimate nếu có phải ghi “ước tính” và cách tính; ưu tiên không thêm estimate trong bản tối thiểu.

Trước model call đầu tiên, hiển thị Context cấu hình và messages đang chờ, phân biệt với request đã gửi. Khi model call bắt đầu, snapshot mới xuất hiện và trở thành snapshot đang xem mặc định. Sau tool result, cập nhật message history ngay; snapshot trước model call tiếp theo phải chứa tool result tương ứng.

C. Message history và context theo từng lần gọi

• Hiển thị bảng message history hiện tại: index, role, loại, preview, tool name/ID khi có.
• Mở expander để xem đầy đủ content/JSON của một message.
• Có thể chọn lại snapshot của từng model call đã quan sát trong conversation, kể cả lượt trước.
• Snapshot lưu bằng deep copy/serialization, không dùng reference tới list bị append hoặc mutate sau đó.
• Trong lúc chạy, vùng state mặc định theo dõi snapshot mới nhất. Chọn snapshot lịch sử sau khi lượt kết thúc; thao tác này chỉ đọc, không replay agent.
• Nếu preview rút gọn, ghi rõ và vẫn cho mở full content hoặc download snapshot JSON. Không âm thầm bỏ body skill hoặc tool result khỏi snapshot.
• Khi conversation mới, chỉ còn base context/catalog và messages mới; không giữ body skill từ conversation cũ.

D. Tool và skill trong context

Hiển thị tách biệt:

1. Tools được cấp: danh sách/schema đang đăng ký với model.
2. Skills trong catalog: metadata trong system prompt, chưa đồng nghĩa đã load.
3. Skill content đã vào history: ghi nhận từ kết quả đọc SKILL.md thành công, kèm message index và tool call ID.
4. Tài nguyên đã đọc: reference/source đã đọc thành công, chỉ đường dẫn và message tương ứng.

Chỉ ghi skill đã load khi có tool result thật chứa nội dung. File tồn tại trên đĩa, UI mở file preview hoặc catalog có tên skill không đủ làm bằng chứng. Label là “Nội dung đã vào history”, không khẳng định model đã hiểu hoặc làm theo. Snapshot request tiếp theo cho biết nội dung đó có được gửi vào model hay không.

Trong starter, skill load qua read_file. Nếu không quan sát được một cách đọc khác, không suy đoán nó đã load. Chạy script bằng Bash không đồng nghĩa đã đọc source script; ghi sự kiện thực thi ở tool trace, không đánh dấu source đã vào context.

E. Event log và lưu snapshot

Observer ghi các event có thứ tự: user_submitted, model_request, model_response, tool_started, tool_finished, run_completed, run_failed. Graph events có thể dùng trực tiếp hoặc chuẩn hóa sang các tên trên. Không tạo sự kiện giả để đủ số bước.

Lưu snapshot request và state metadata cùng run trace, bằng JSONL hoặc một JSON snapshots file kèm trace. UI có nút tải context snapshot JSON. Không lưu API key, headers, environment hoặc credential configuration. Giữ system prompt, skill body và fixture/tool content của lab để có thể đối chiếu context.

Mỗi observer event cập nhật vùng UI bằng Streamlit placeholders/containers trong luồng xử lý hiện tại. Có thể dùng graph stream kết hợp middleware hooks và event sink đơn giản. Không cần websocket, background worker, external tracing service, persistence database hoặc checkpoint replay. Copy cùng cách triển khai sang cả 5 project.

6. Agent và trace

Mỗi agent.py có một hàm build agent ngắn với tool list tường minh. Ví dụ stage 01:

return create_agent(
    model=model,
    tools=[read_file, write_file],
    system_prompt=base_prompt,
)

Stage 00 dùng tools=[]. Stage 02 thêm catalog vào prompt. Stage 03 thêm bash vào tool list. Stage 04 thêm folder skill thứ hai, catalog tự phát hiện.

Base prompt: dùng tool được cấp để thao tác dữ liệu; chỉ tuyên bố đã đọc/ghi/chạy khi có kết quả; xử lý lỗi hoặc báo giới hạn. Đặt execution limit hữu hạn của LangChain, không nhầm recursion limit với số tool calls.

Trace lưu JSONL riêng mỗi lượt, gồm run_id, project_name, sequence, event type, tool call ID, tool name, arguments, result và elapsed time nếu có. Giữ đúng liên kết call/result, kể cả nhiều tool calls trong một lượt model. Không log headers/credential. Không thực thi lại tool trong logger, không ghi trùng event do nhận cả delta và state snapshot.

Snapshot đầu lượt ghi tên tool và catalog metadata. Snapshot trước mỗi model call và state inspector theo mục 5.1 phải có ở cả 5 project. Không yêu cầu model in chain-of-thought. Mock trace phải có nhãn mock và không trình bày như live result.

7. Hợp đồng tool

read_file(path: str)

• Path tương đối workspace; đọc được data, skills và output.
• UTF-8 text. Resolve đường dẫn/symlink, chặn thoát workspace.
• Success: {"ok": true, "path": "...", "content": "..."}.
• Expected error: {"ok": false, "error": {"code": "FILE_NOT_FOUND", "message": "..."}}.
• Description nói rõ có thể đọc dữ liệu, SKILL.md và reference.
• Nếu giới hạn file size, trả lỗi rõ; không âm thầm cắt hướng dẫn skill.

write_file(path: str, content: str)

• Chỉ ghi dưới workspace/output/.
• Tạo thư mục con, ghi UTF-8, kiểm tra resolved path và symlink.
• Trả path, số byte và trạng thái created/updated.
• Sai phạm vi ghi trả lỗi có cấu trúc.

bash(command: str)

• Chạy bash -c đồng bộ, cwd cố định workspace, không login shell.
• Timeout mặc định 10 giây, command ngắn, output nhỏ.
• Env tối thiểu có PATH/locale cần thiết. PATH phải trỏ tới Python trong virtualenv của project để python dùng đúng interpreter. Không truyền API credential xuống subprocess env.
• Result: {"ok": true, "exit_code": 0, "stdout": "...", "stderr": "", "timed_out": false}.
• Exit 1 vẫn trả result đọc được. ok phản ánh runtime có thực thi/lấy được result; exit_code phản ánh chương trình.
• Timeout trả ok: false, exit_code: null, timed_out: true, lỗi rõ và partial output nếu có. Dọn tiến trình đã tạo.
• Không background process, session ID, polling hoặc async API.

Expected errors phải quay về model như tool result, không làm chết toàn bộ app. Exception lập trình không mong đợi ghi vào debug log và hiển thị lỗi trên UI.

Working directory và path checks của file tools không sandbox được Bash. Ghi rõ giới hạn này trong README stage 03/04. Dùng môi trường lab có dữ liệu giả. Không mount thư mục cá nhân hoặc secrets vào môi trường thực thi. Không bắt buộc build hệ thống sandbox hay Docker orchestration cho deliverable này. Bash cần POSIX environment; hướng dẫn WSL2 trên Windows.

8. Stage 00: Chat

Build Streamlit chat và LangChain agent không có tool. Model response kết thúc lượt bình thường. Không giả tool hoặc giả khả năng truy cập file.

Prompt kiểm tra:

• “Em có thể hỗ trợ gì?”
• “Đọc data/weekly_notes.md và cho biết tuần này đã hoàn thành việc gì.”

Tiêu chí: chat nhiều lượt được, cuộc trò chuyện mới hoạt động, không có tool events, agent không tuyên bố đã đọc file. UI hiển thị lượt chat, model call, system prompt và messages ngay ở stage 00.

9. Stage 01: File tools

Copy stage 00 thành project riêng, bổ sung file tools và workspace data/output. UI có trace và preview/download output.

Prompt: “Đọc data/weekly_notes.md và ghi tóm tắt vào output/summary.md.”

Kiểm tra file thật, read/write result và một đường dẫn không tồn tại. Project không có catalog hoặc skill files. Format báo cáo tự do.

10. Stage 02: Skill không có script

Copy stage 01, thêm skill_catalog.py và weekly-report trong fixtures/workspace.

• Scan frontmatter của workspace/skills/*/SKILL.md.
• Catalog chỉ chứa name, description, location tương đối workspace.
• Startup có thể đọc bytes để parse metadata; context ban đầu không có body/reference.
• Bỏ qua metadata thiếu hoặc YAML sai với diagnostic; duplicate name báo lỗi rõ.
• Prompt hướng dẫn model đọc SKILL.md khi task khớp mô tả, resolve tài nguyên từ thư mục skill, chỉ đọc tài nguyên cần dùng.
• Model load skill bằng read_file; tool result chứa hướng dẫn và ở lại trong conversation history.
• Không keyword routing, không inject mọi skill body trước khi model lựa chọn, không có skill execution loop riêng.

Prompt: “Tạo báo cáo tuần từ data/weekly_notes.md, lưu vào output/weekly-report.md.”

Conversation mới: “2 + 3 bằng bao nhiêu?” Kiểm tra có tránh load skill vô cớ không.

11. Stage 03: Bash

Copy stage 02, thêm Bash tool. Giữ nguyên skill weekly-report; không có folder csv-quality.

Prompt:

• “Chạy python –version và cho biết kết quả.”
• “Chạy một lệnh Python in Lỗi thử nghiệm ra stderr rồi kết thúc với exit code 1. Giải thích kết quả.”

UI trace phải hiển thị command, stdout/stderr và exit code thực tế.

12. Stage 04: Skill chạy script

Copy stage 03. Thêm csv-quality với SKILL.md, reference, script Python và data/tasks.csv. Catalog tự phát hiện cả hai skill.

Prompt: “Kiểm tra chất lượng data/tasks.csv và ghi báo cáo vào output/csv-quality.md.”

Agent đọc đúng SKILL.md, gọi Bash chạy script, kiểm tra exit code, dùng JSON, đọc reference khi cần, ghi báo cáo. Source script chỉ đọc khi cần; CLI đầy đủ trong skill phải đủ để chạy. Không tự sửa CSV khi user chỉ yêu cầu kiểm tra. Script thất bại thì không bịa thống kê.

13. Fixtures và skills

data/weekly_notes.md

Tạo 5 ghi chú có ngày, trạng thái và nội dung rõ: hoàn thành endpoint đăng nhập; refresh token đang làm; lỗi test OAuth chưa giải quyết; một việc thiếu người phụ trách; kế hoạch tuần tới. Dữ liệu giả, giống nhau giữa stage 01–04.

weekly-report

Metadata mô tả nhiệm vụ báo cáo tuần. Body yêu cầu đọc nguồn, đọc references/report-template.md từ thư mục skill, phân loại đúng trạng thái, nêu thông tin thiếu và ghi output.

Template gồm tiêu đề và các mục: Đã hoàn thành, Đang thực hiện, Vướng mắc, Thông tin cần bổ sung, Kế hoạch tiếp theo. Không tự chuyển việc chưa xong thành hoàn thành.

data/tasks.csv

task_id,owner,hours
T01,Lan,4
T02,Minh,3
T03,,2
T04,Hoa,abc
T02,Minh,3
T05,An,5

csv-quality

Script dùng standard library argparse, csv, json:

python skills/csv-quality/scripts/check_csv.py --input data/tasks.csv

JSON gồm row_count, missing_owner_count, invalid_hours_count, duplicate_id_count, duplicate_ids, issues. Fixture phải cho 6 dòng data, 1 owner trống, 1 hours sai kiểu/âm, 1 ID distinct lặp là T02. Issues có line numbers, header là line 1. Reject hours không hữu hạn như NaN/Infinity.

Exit 0 nếu phân tích thành công, kể cả có lỗi chất lượng dữ liệu. Exit 1 nếu file thiếu, schema thiếu column hoặc parse lỗi; thông báo ra stderr. Không tổng giờ hoặc tính KPI khi còn dữ liệu lỗi.

SKILL.md hướng dẫn chạy script, kiểm tra kết quả, đọc reference/report-template.md và ghi báo cáo. Phân biệt lỗi dữ liệu với lỗi thực thi. Không đưa script source/reference vào catalog.

14. Tests và nghiệm thu

Tests không cần model:

• Mỗi project cài/chạy độc lập; không import module ngoài project, không có stage switch.
• File tools: đọc/ghi đúng, missing file, traversal, absolute path và symlink escape.
• Catalog: metadata đúng, body/reference không nằm trong initial prompt, YAML lỗi và duplicate name.
• Bash: cwd, đúng Python interpreter, exit 0/1/timeout, credential không xuất hiện trong subprocess env.
• CSV: thống kê đúng, input/schema lỗi exit 1, dữ liệu chất lượng lỗi nhưng xử lý thành công exit 0.
• Observer: counters đúng với fixture event gồm 2 model calls và nhiều tool calls; snapshot trước/sau tool result khác nhau đúng dữ liệu; snapshot cũ không mutate; reset counters/history; không tăng counters khi UI rerun; request snapshot có system prompt và tools schema ngoài graph messages.
• Skill state: catalog ban đầu không đánh dấu loaded; sau đọc SKILL.md thành công thì có message chứa body; đọc lỗi không đánh dấu; chạy script không đánh dấu source đã đọc.
• Streamlit AppTest hoặc kiểm tra tương đương: render mỗi app, thiếu config, new conversation, history không nhân đôi, xem file/snapshot không gọi lại agent, state inspector có ở cả 5 app, chọn snapshot cũ giữ nguyên dữ liệu. Dùng mocked model/agent cho UI tests.

Live smoke khi có credential: chạy qua UI từng project, kiểm tra read/write, load skill, reference, Bash/script và artifact. Test thêm input lỗi, câu hỏi không cần skill và lượt follow-up sau khi đã gọi tool. Ghi kết quả thực tế; không gọi mock là live.

Nghiệm thu UI: gửi được yêu cầu, thấy trạng thái/model-call counters cập nhật trong lúc chạy, xem final answer/trace, xem full context từng model call và message history, tải snapshot JSON, xem/tải file output, reset conversation được. Mỗi app có title và capability đúng project. Stage 02/04 phải quan sát được catalog-only context ban đầu, tool message chứa SKILL.md sau load, và body xuất hiện trong snapshot request kế tiếp. Lượt follow-up còn giữ skill body trong history; cuộc trò chuyện mới không giữ body cũ. Không có selector stage hoặc control bật/tắt tool/skill.

verification.md ghi dependency pin, môi trường, test đã chạy và test chưa chạy. Nếu thiếu API key, vẫn hoàn thành code và offline tests, ghi rõ live chưa kiểm tra.

15. Tài liệu bàn giao

• Root README: danh sách 5 project, lệnh chạy từng project, cấu hình model, cách copy một project để dùng độc lập.
• README mỗi project: cài đặt, chạy Streamlit, prompt thử, cách xem output/trace/state/context, định nghĩa lượt chat và model call, reset workspace, giới hạn môi trường.
• STAGE-DIFFS.md: liệt kê file/hàm thêm hoặc đổi giữa hai project liên tiếp. Không giải thích phương pháp giảng dạy hoặc thêm speaker notes.
• student-assignment.md: nhóm 2–3 người, 70 phút, bắt đầu từ stage 04; chọn coding/personal/data assistant; thêm skill có reference/script; chạy task khớp, task không cần skill, input lỗi. Nộp code/skill, output, 3 traces và đề xuất 2 tool + 1 skill. Rubric 10 điểm: catalog/load 2, follow/reference 2, script/result 2, output/lỗi 2, phân tích capability 2.

Mọi tài liệu thao tác hướng đến người chạy project. Không tạo instructor guide, diễn giải cho author hoặc phần trình bày quyết định thiết kế thay cho code.

16. Thứ tự thực hiện

1. Build stage 00 với UI, observer và context snapshots hoạt động trước khi copy sang project sau.
2. Copy thành stage 01, thêm file tools và output viewer.
3. Copy thành stage 02, thêm catalog và plain skill.
4. Copy thành stage 03, thêm Bash tool.
5. Copy thành stage 04, thêm CSV skill/script.
6. Cài/chạy từng project độc lập, chạy tests, sửa lỗi, hoàn thiện docs và verification.

Đối chiếu tài liệu chính thức khi build:

• https://docs.langchain.com/oss/python/langchain/agents
• https://docs.langchain.com/oss/python/langchain/middleware/overview
• https://docs.langchain.com/oss/python/langchain/middleware/custom
• https://docs.langchain.com/oss/python/langchain/streaming
• https://docs.langchain.com/oss/python/langchain/tools
• https://agentskills.io/specification
• https://agentskills.io/client-implementation/adding-skills-support
• https://docs.streamlit.io/develop/tutorials/chat-and-llm-apps/build-conversational-apps
• https://docs.streamlit.io/develop/api-reference/app-testing
• https://docs.python.org/3/library/subprocess.htm
