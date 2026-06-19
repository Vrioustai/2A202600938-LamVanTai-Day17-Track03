# Kế Hoạch Triển Khai Chi Tiết - Day 17: Memory Systems cho AI Agent

Tài liệu này là bản kế hoạch toàn diện (100 điểm theo Rubric) để hoàn thiện bài Lab Day 17. Hệ thống cần chứng minh được sự ưu việt của Agent Advanced (có short-term, persistent, và compact memory) so với Agent Baseline (chỉ có short-term) về mặt **nhớ được thông tin quan trọng** và **tối ưu chi phí token**.

## Mục Tiêu Lab
1. Hoàn thiện hệ thống giả lập môi trường Agent.
2. Thiết kế Memory Layer (Bộ nhớ ngắn hạn, User.md profile, Nén tóm tắt).
3. Đánh giá chất lượng bằng 2 Benchmark: `Standard Benchmark` và `Long-Context Stress Benchmark`.
4. Triển khai Bonus (Điểm 90-100): Tính năng xử lý xung đột thông tin (Conflict Handling).

---

## Lộ Trình Triển Khai Từng Bước

### Bước 1: Cấu hình hệ thống (`src/config.py`)
- **Nhiệm vụ**: Quản lý đường dẫn và tham số chung.
- **Chi tiết**:
  - Tạo logic đọc từ `.env` nếu có.
  - Tự động tạo thư mục `state` bằng `Path.mkdir(exist_ok=True, parents=True)`.
  - Chọn cấu hình mặc định cho Compact Memory: `compact_threshold_tokens = 200`, `compact_keep_messages = 2`. (Ngưỡng nhỏ để dễ dàng trigger compaction trong quá trình benchmark/test).

### Bước 2: Tầng Lưu Trữ Memory (`src/memory_store.py`)
Đây là bước quan trọng nhất, cần code vững chắc.
- **`estimate_tokens(text)`**: Xây dựng thuật toán tính token đơn giản để ước lượng chi phí (heuristic: `len(text.strip()) // 4`).
- **`UserProfileStore`**: 
  - Khởi tạo thư mục chứa profile (ví dụ: `state/profiles/`).
  - Hàm đọc/ghi file `User.md` thông thường.
  - Hàm `edit_text`: Dùng string replace hoặc regex.
- **`extract_profile_updates(message)`**: 
  - **Mục tiêu**: Bóc tách facts ở offline mode. 
  - **Giải pháp**: Dùng Regex nhận diện các mẫu như "Mình tên là", "Tôi làm nghề", "Sở thích của tôi".
  - **Bonus Conflict Handling**: Khi trích xuất được "Nghề nghiệp: Kỹ sư", nếu trong file đã có "Nghề nghiệp: Sinh viên", tự động overwrite thay vì append.
- **`CompactMemoryManager`**: 
  - Xử lý mảng `messages` cho mỗi `thread_id`.
  - Logic append: Nối tin nhắn -> Tính tổng lượng token. Nếu > `threshold_tokens`, lấy toàn bộ các tin nhắn trừ đi `keep_messages` tin mới nhất -> tóm tắt nó (ở offline thì đơn giản là join nội dung với prefix `[SUMMARY]`) -> xóa tin cũ, thay bằng bản summary -> tăng biến `compaction_count`.

### Bước 3: Agent Ngây Thơ (`src/agent_baseline.py`)
- **Nhiệm vụ**: Agent chỉ nhớ trong thread hiện tại.
- **Chi tiết**:
  - Quản lý bộ nhớ bằng một Dictionary đơn giản map từ `thread_id` tới list of messages.
  - Tính `prompt_tokens_processed`: Mỗi lần có message mới, `prompt_tokens` được cộng thêm bằng tổng token của toàn bộ lịch sử trong thread hiện tại.
  - Không truy xuất `User.md`.

### Bước 4: Agent Nâng Cao (`src/agent_advanced.py`)
- **Nhiệm vụ**: Trái tim của bài lab. Cần đấu nối 3 lớp bộ nhớ.
- **Chi tiết hàm `_reply_offline`**:
  1. Gửi message qua `extract_profile_updates` để trích thông tin. Nếu có, update vào `User.md`.
  2. Append message vào `CompactMemoryManager`.
  3. Load context: Đọc `User.md`, đọc nội dung tóm tắt từ compact memory, đọc các list messages đang được giữ lại.
  4. Tính `prompt_tokens_processed`: Tính tổng token của (Profile + Summary + Kept Messages). So với baseline, ở các thread dài, cái này sẽ ít hơn rất nhiều.
  5. Phát sinh câu trả lời: Tìm keyword trong context (vì là chế độ offline).

### Bước 5: Chạy Benchmark (`src/benchmark.py`)
- **Nhiệm vụ**: Chạy 2 file JSON (`conversations.json`, `advanced_long_context.json`) qua 2 agent.
- **Chi tiết**:
  - Đọc file JSON.
  - Mô phỏng quá trình chat theo từng turn. Đo tổng token tiêu thụ.
  - Khi hỏi các câu recall (`Mình tên gì?`), tự động gán điểm nếu agent trả lời đúng các fact kỳ vọng (0 / 0.5 / 1 điểm).
  - Sử dụng thư viện `tabulate` in ra Markdown table 6 cột.
  - Đảm bảo logic làm rõ: Baseline tốn prompt tokens kinh khủng ở Stress Benchmark, trong khi Advanced giữ ở mức ổn định nhờ Compactions > 0.

### Bước 6: Kiểm Thử (`src/test_agents.py`)
- **Nhiệm vụ**: Chứng minh code chạy đúng bằng Pytest.
- **Chi tiết**:
  - Code `test_user_markdown_read_write_edit`: Tạo dummy data vào User.md và test output.
  - Code `test_compact_trigger`: Nhồi text thật dài vào 1 thread, check `compaction_count > 0`.
  - Code `test_cross_session_recall`: Tạo thread A để nói chuyện, thread B để hỏi. Baseline không trả lời được, Advanced trả lời được.
  - Code `test_compact_reduces_prompt_load_on_long_thread`: Push data dài, assert `advanced_prompt_load < baseline_prompt_load`.

---

## Báo Cáo Phân Tích Cuối Cùng
1. **Tại sao Advanced có recall tốt hơn Baseline?** Vì Advanced có `User.md` (Persistent Memory) mang thông tin qua lại giữa các thread, còn Baseline bị xoá sạch trí nhớ khi qua thread mới.
2. **Tại sao Advanced tốn token hơn ở hội thoại ngắn?** Vì mỗi lượt chat đều phải cõng thêm nội dung của `User.md`.
3. **Tại sao Compact Memory giúp ích ở hội thoại dài?** Vì nó chặn sự bùng nổ theo cấp số cộng của prompt context. Chi phí ngữ cảnh duy trì ổn định thay vì tăng vọt mỗi turn.
4. **Rủi ro của hệ thống này?** File `User.md` có thể phình to, và Agent có thể lưu sai fact nếu user nói đùa hoặc hỏi ngược lại. Việc phân biệt giữa "khẳng định" và "câu hỏi" là yếu tố cốt lõi của một hệ thống memory xịn.
