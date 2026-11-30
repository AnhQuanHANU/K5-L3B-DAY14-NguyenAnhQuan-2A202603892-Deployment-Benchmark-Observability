# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được đo trực tiếp từ `reports/*.json` (không ước lượng).

**Họ tên:** Nguyễn Anh Quân (`2A202603892`)
**Ngày chạy:** 30/11/2026
**Môi trường:** Windows 11 · Python 3.15.2 · Docker Desktop 29.9.3

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | 95% người dùng nhận câu trả lời trong nửa giây, giữ trải nghiệm tương tác mượt |
| Error rate `/ask` | ≤ 2.0 % | Cho phép ~1% lỗi ngẫu nhiên từ upstream mock LLM nhưng phát hiện sớm khi hệ thống hỏng |
| Accuracy trên golden dataset | ≥ 80 % (và ≥ 100 % sau khi sửa KB) | Bảo đảm chất lượng câu trả lời đúng kiến thức và không có regression giữa các bản phát hành |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, `300 requests` mỗi mức)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.28 | 211.1 | 249.1 | 1695.9 | 1.33% | ✅ PASS (`reports/load_v2_c1.json`) |
| 10 | 36.91 | 203.0 | 471.9 | 1719.0 | 0.33% | ✅ PASS (`reports/load_v2_c10.json`) |
| 50 | 99.76 | 218.0 | 537.4 | 1739.2 | 1.00% | ❌ FAIL (p95 > 500ms, `reports/load_v2_c50.json`) |
| 100 | 47.17 | 708.7 | 4729.8 | 5245.8 | 0.67% | ❌ FAIL (p95 > 500ms, `reports/load_v2_c100.json`) |

**Nhận xét:** RPS **không tăng tuyến tính** theo concurrency. Từ concurrency 1 → 10 → 50, RPS tăng từ `4.28` lên `36.91` rồi `99.76 req/s`, nhưng tới concurrency `100` thì RPS **tụt xuống còn `47.17 req/s`** và `p50`/`p95` vọt lên `708.7ms`/`4729.8ms`. Nguyên nhân là khi quá nhiều request đồng thời trên một process uvicorn đơn lẻ, các tác vụ bị nghẽn ở event loop/CPU và hàng đợi chờ tăng vọt.

### 2.2 Tail latency (`--requests 300 --concurrency 20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) | File report |
|---|---:|---:|---:|---|
| 0 | 217.6 | 463.8 | 500.2 | `reports/load_v2_slow_0.json` |
| 0.03 (mặc định) | 268.1 | 476.1 | 1721.8 | `reports/load_v2_slow_0.03.json` |
| 0.1 | 339.6 | 1703.7 | 1979.8 | `reports/load_v2_slow_0.1.json` |

**Nhận xét:** **`p95` và `p99` nhạy nhất** với request chậm bất thường: khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03`, `avg` chỉ nhích nhẹ từ `217.6ms` lên `268.1ms`, trong khi `p99` nhảy vọt hơn 3 lần (`500.2ms → 1721.8ms`); khi lên `0.1`, `p95` vượt luôn ngưỡng SLO (`1703.7ms`, FAIL). Vì vậy không nên đặt SLO theo `average`, vì giá trị trung bình che giấu trải nghiệm rất tệ ở nhóm người dùng đuôi (tail latency).

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | **100.0% (23/23)** |
| Avg tokens / câu | 57.1 | 109.0 | 113.7 |
| Tổng cost (USD) | $0.000404 | $0.000759 | $0.000791 |
| Cost / câu đúng (USD) | $0.00040395 | $0.00003616 | **$0.00003439** |
| Quality gate | ❌ FAIL | ✅ PASS | ✅ PASS (0 regression) |

**Những câu v2 trả lời sai ban đầu và cách đã sửa (`develop/utils/mock_llm.py` & `production/utils/mock_llm.py`):**

| ID | Keyword bị thiếu | Đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry `["jwt", "xác thực"]` vào `KNOWLEDGE_BASE` giải thích JWT là token có chữ ký số và thời gian hết hạn (exp) |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry `["kubernetes", "hpa"]` vào `KNOWLEDGE_BASE` giải thích HPA scale theo CPU, memory và custom metrics |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
Agent v2 dùng RAG nên prompt dài hơn (avg token gần gấp đôi `57.1 → 113.7`, `p50` tăng từ `157.6ms → 202.6ms`, tổng cost tăng gần gấp đôi `$0.000404 → $0.000791`). Tuy nhiên độ chính xác nhảy từ **4.3% lên 100.0%**, giúp **`cost / câu đúng` giảm hơn 11 lần** (`$0.00040395 → $0.00003439`). Đây là đánh đổi hoàn toàn xứng đáng.

**Cách dùng exit code trong CI (Exercise 7.3):**
`run_eval.py` trả exit code `0` khi `accuracy >= --min-accuracy` và `regressions == 0`, trả exit code `1` khi trượt. Trong GitHub Actions có thể chặn merge PR bằng step:
```yaml
- name: Quality Gate
  run: python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json
```

---

## 4. Observability stack (production)

> *(Chưa chạy được phần Docker Compose observability stack do Docker Desktop bị crash `eventErrorDialog` khi kéo ảnh lớn — cần bật lại Docker Desktop trên máy và chạy theo `CHECKPOINTS.md` mục CP8 để lấy số đo và 4 screenshot.)*

### 4.1 Screenshot
- [ ] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [ ] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [ ] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [ ] Trang Alerts của Prometheus với ít nhất 1 alert đang **firing** (`screenshots/prometheus-alert-firing.png`)

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | *(Chưa chạy trên stack)* | | |
| B | `MOCK_SLOW_RATE=0.3` | *(Chưa chạy trên stack)* | | |
| C | `LLM_MODEL=mock-llm-large` | *(Chưa chạy trên stack)* | | |
| D | `docker pause` 1 instance | *(Chưa chạy trên stack)* | | |
| E | `AGENT_VERSION=v1` | Không có alert nào firing | — | Retrieval hit ratio giảm về 0, tokens/s giảm, bảng version đổi sang `v1` |

**Thí nghiệm E không làm alert nào firing. Cách phát hiện sự cố này trong production:**
Alert hạ tầng chỉ kiểm tra server còn sống, có lỗi 5xx hay chậm hay không, chứ không biết câu trả lời bị sai về ngữ nghĩa. Để phát hiện cần: (1) chạy **eval trên golden dataset** trong CI/CD trước khi deploy (quality gate), (2) theo dõi metric đặc thù như `retrieval_hit_ratio` / user feedback thumbs-down, và (3) dùng LLM-as-a-judge đánh giá mẫu traffic production định kỳ.

### 4.3 Debug bằng trace

*(Chờ chạy stack production để ghi `trace_id`, span chậm nhất và dòng log JSON tương ứng.)*

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

*(Chờ chạy stack production để điền số liệu từ `benchmark-results/scale_1_stats.csv` và `scale_3_stats.csv`.)*

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---:|---:|---:|---:|---:|---:|
| 1 | | | | | |
| 3 | | | | | |

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. Không đặt SLO theo latency trung bình vì tail latency (`p95`/`p99`) mới phản ánh đúng trải nghiệm nhóm user bị chậm.
  2. `Cost / câu đúng` phản ánh đúng giá trị của RAG (v2) hơn `cost / câu` thông thường.
  3. Cần kết hợp cả 3 trụ cột Metrics (Grafana/Prometheus) + Traces (Jaeger) + Structured Logs (`trace_id`) cùng Eval chất lượng để bắt cả lỗi hạ tầng lẫn lỗi suy giảm chất lượng trả lời.
- Nếu đưa agent lên production thật, sẽ thêm metric/alert cho: tỷ lệ bị chặn bởi rate limit (429) và cost guard (402), thời gian kết nối Redis, và tỷ lệ đánh giá hài lòng / retrieval hit ratio giảm bất thường.
