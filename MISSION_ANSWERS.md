# Day 14 Lab — Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns trong `01-localhost-vs-production/develop/app.py`
1. **Hardcode secrets trong mã nguồn (dòng 17–18):** `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@..."` — push lên GitHub là lộ secret ngay lập tức.
2. **Hardcode cấu hình môi trường (dòng 21–22):** `DEBUG = True`, `MAX_TOKENS = 500` không đọc từ biến môi trường, không phân tách được dev / staging / production.
3. **Dùng `print()` thay cho structured logging và log cả secret (dòng 33–34):** `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` làm lộ API key ra stdout và khó parse/lọc trên hệ thống log tập trung.
4. **Thiếu endpoint health check (`/health`, `/ready`):** Khi process treo hoặc mất kết nối phụ thuộc, load balancer / cloud platform không biết để ngừng gửi traffic hoặc restart container.
5. **Bind `host="localhost"`, cố định `port=8000` và bật `reload=True` (dòng 50–53):** Không nhận traffic từ bên ngoài container, không nhận `$PORT` do Railway/Render cấp, và `reload=True` gây tốn tài nguyên / mất ổn định trên production.

### Exercise 1.2: Kết quả chạy bản develop (`01-localhost-vs-production/develop/app.py`)
```bash
curl -X POST "http://localhost:8000/ask?question=Hello"
# HTTP 200
# {"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

### Exercise 1.3: Bảng so sánh Develop vs Production (`01-localhost-vs-production/production/app.py`)

| Feature | Develop (`develop/app.py`) | Production (`production/app.py`) | Tại sao quan trọng? |
|---|---|---|---|
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG=True` trong code | Đọc qua `config.py` từ biến môi trường (12-Factor) | Không lộ secret khi push Git; cùng một code/image chạy được ở dev, staging, prod |
| **Logging** | `print("[DEBUG] ...")`, in cả API key ra stdout | Structured JSON logging (`logging` + `json.dumps`), không log secret | Dễ thu thập, tìm kiếm theo field (`event`, `status`, `ms`) trên Loki/Datadog |
| **Health & Readiness** | Không có `/health` và `/ready` | Có `GET /health` (liveness) và `GET /ready` (readiness) | Platform biết container còn sống để restart (`/health`), LB biết instance sẵn sàng nhận request (`/ready`) |
| **Lifecycle / Shutdown** | Tắt đột ngột, không dọn kết nối | Dùng `lifespan` của FastAPI (`is_ready = False`, hoàn thành in-flight requests trước khi thoát) | Tránh cắt ngang request của user khi deploy hoặc scale down |
| **Network & Server** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, đọc `PORT` từ env, không bật `reload`, có CORS rõ ràng | Container nhận được traffic ngoài và chạy đúng port do nền tảng cloud cấp |

---

## Part 2: Docker Containerization

### Exercise 2.1: Đọc `02-docker/develop/Dockerfile`
1. **Base image:** `python:3.11` (chứa OS + Python 3.11 runtime đầy đủ).
2. **Working directory:** `/app` (`WORKDIR /app`).
3. **Tại sao `COPY 02-docker/develop/requirements.txt .` trước `COPY` code:** Để tận dụng Docker layer cache. Khi chỉ sửa code (`app.py`) mà không đổi `requirements.txt`, Docker dùng lại layer đã `pip install`, build lại rất nhanh.
4. **CMD vs ENTRYPOINT khác nhau thế nào:** `CMD` là lệnh/tham số mặc định có thể bị ghi đè dễ dàng khi chạy `docker run <image> <cmd_khác>`, còn `ENTRYPOINT` cố định file/lệnh thực thi chính của container (các tham số truyền thêm ở `docker run` sẽ nối vào sau `ENTRYPOINT`).

### Exercise 2.2 & 2.3: Build, test và so sánh kích thước image (đo thật bằng `docker images`)
- Lệnh build từ thư mục gốc repo:
  - `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .`
  - `docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .`
- **Stage 1 (`builder`):** dùng `python:3.11-slim`, cài `gcc`, `libpq-dev` và `pip install --user -r requirements.txt` vào `/root/.local`.
- **Stage 2 (`runtime`):** dùng `python:3.11-slim` sạch, chỉ copy `/root/.local` và code cần thiết, tạo non-root user `appuser`, cấu hình `HEALTHCHECK` và chạy `uvicorn`. Không mang `gcc`, build tools hay cache `apt` vào image cuối nên nhẹ và ít lỗ hổng hơn hẳn.
- **Kích thước đo được (`docker images`):**
  - `my-agent:develop`: **1.67 GB** (`1670 MB`)
  - `my-agent:advanced`: **240 MB**
  - **Mức giảm:** giảm **85.6%** (`(1670 - 240) / 1670 ≈ 85.6%`).

### Exercise 2.4: Kiến trúc Docker Compose stack (`02-docker/production/docker-compose.yml`)
```text
Client ──▶ Nginx (:80 / :443) ──▶ Agent (:8000) ──▶ Redis (:6379)
                                       │
                                       └──────────▶ Qdrant (:6333)
```
- **Các service chạy trong stack:** `nginx` (reverse proxy, public port 80/443), `agent` (FastAPI service trong mạng `internal`), `redis` (cache/session/rate-limit, có healthcheck `redis-cli ping`), `qdrant` (vector DB cho RAG, có healthcheck TCP `:6333`).
- Các service giao tiếp nội bộ qua mạng Docker `internal` bằng tên service (`redis://redis:6379/0`, `http://qdrant:6333`), chỉ `nginx` mở port ra ngoài.

---

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deploy Agent Part 6 (`06-lab-complete/`)
- **URL Public:** *(Chờ cập nhật sau khi deploy lên Railway / Render — xem `DEPLOYMENT.md`)*
- **Screenshot:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

### So sánh `railway.toml` vs `render.yaml`
- **`railway.toml`:** Dùng định dạng TOML ngắn gọn, khai báo phần `[build]` (`builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"`) và `[deploy]` (`healthcheckPath = "/health"`, `restartPolicyType = "ON_FAILURE"`). Biến môi trường và add-on Redis được cấu hình trên Railway Dashboard/CLI, không nằm chung trong file config.
- **`render.yaml`:** Dùng định dạng YAML (Infrastructure as Code / Blueprint), khai báo đầy đủ cả `services` (`type: web`, `runtime: docker`, `healthCheckPath: /health`) lẫn danh sách `envVars` (`generateValue: true` tự sinh secret, `sync: false` nhập thủ công trên dashboard) và có thể định nghĩa kèm service Redis ngay trong cùng một file.

### Exercise 3.3: Pipeline CI/CD GCP Cloud Run (`cloudbuild.yaml` & `service.yaml`)
Pipeline trong `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` chạy tự động theo 4 bước tuần tự (`waitFor`):
1. **Test (`python:3.11-slim`):** Cài dependencies và chạy `pytest tests/ -v`, chặn pipeline nếu test fail.
2. **Build (`gcr.io/cloud-builders/docker`):** Build Docker image gắn tag `$COMMIT_SHA` và `latest` (dùng `--cache-from` để tăng tốc).
3. **Push:** Đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy (`gcloud run deploy`):** Triển khai lên Cloud Run region `asia-southeast1` với `min-instances=1`, `max-instances=10`, `512Mi` RAM, tiêm secret từ Secret Manager (`--set-secrets`) và cấu hình trong `service.yaml` gồm `livenessProbe` (`/health`) + `startupProbe` (`/ready`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)
```bash
# Thiếu X-API-Key -> HTTP 401
HTTP 401: {"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

# Đủ header X-API-Key: [REDACTED] -> HTTP 200
HTTP 200: {"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/app.py`)
- Lấy JWT token qua `POST /auth/token` với tài khoản `student` / `demo123` (giới hạn 10 request/phút):
```bash
# POST /auth/token -> HTTP 200 (trả access_token)
# Gửi vòng lặp POST /ask với header Authorization: Bearer <TOKEN_REDACTED>
Req #1:  HTTP 200 {"question":"Hello",...,"usage":{"requests_remaining":9,...}}
...
Req #10: HTTP 200 {"question":"Hello",...,"usage":{"requests_remaining":0,...}}
Req #11: HTTP 429 {"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost Guard Implementation
- **Cách triển khai:** Trước khi gọi LLM (`check_budget()`), hệ thống đọc tổng chi phí hiện tại trong ngày/tháng lưu ở Redis (`budget:daily:{YYYY-MM-DD}`, `budget:monthly:{YYYY-MM}`). Nếu vượt `DAILY_BUDGET_USD` hoặc `MONTHLY_BUDGET_USD` thì chặn ngay với **HTTP 402 Payment Required**. Sau khi gọi LLM thành công (`record_cost()`), tính chi phí theo số token input/output và cộng dồn vào Redis bằng `INCRBYFLOAT` kèm TTL tự hết hạn.
- **Lý do cần cả Rate Limit và Cost Guard:** Rate limit chặn spam theo tốc độ (requests/phút), nhưng kẻ tấn công hoặc người dùng hợp lệ vẫn có thể gửi prompt cực dài/model đắt để đốt tiền trong giới hạn tốc độ; Cost guard bảo vệ trực tiếp trần chi phí (USD/ngày, tháng).

---

## Part 5: Scaling & Reliability

### Exercise 5.1 – 5.3: Health/Readiness, Graceful Shutdown & Stateless Design
- **Liveness (`/health`) vs Readiness (`/ready`):** `/health` luôn trả `200` khi process FastAPI còn sống (kể cả khi Redis tạm mất, tránh bị platform restart vòng lặp vô ích). `/ready` ping Redis (`redis_healthy()`); khi Redis mất kết nối thì trả `503` để load balancer tạm ngừng điều hướng traffic tới instance đó.
- **Graceful Shutdown:** Dùng `lifespan` của FastAPI + chạy `uvicorn` làm PID 1 (`exec uvicorn ...` trong Dockerfile). Khi nhận `SIGTERM` (`docker stop`), `uvicorn` ngừng nhận kết nối mới, chờ các request in-flight hoàn thành rồi mới đóng kết nối Redis và thoát với exit code `0`.
- **Stateless Design:** Không lưu rate limit counter hay budget spend trong biến Python trên RAM của từng worker; lưu toàn bộ state tập trung ở **Redis** để mọi worker/instance dùng chung và không bị mất trạng thái khi restart hoặc scale ngang.

### Exercise 5.4 & 5.5: Load Balancing & Test Stateless (`05-scaling-reliability/production/`, `--scale agent=3`)
Chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` và `python test_stateless.py`:
```text
Session ID: 693a3001-d691-4204-abaa-89705b7ffa53

Request 1: [instance-0527bf]
Request 2: [instance-ba8142]
Request 3: [instance-6af457]
Request 4: [instance-0527bf]
Request 5: [instance-ba8142]

Total requests: 5
Instances used: {'instance-6af457', 'instance-ba8142', 'instance-0527bf'}
✅ All requests served despite different instances!
Total messages: 10
✅ Session history preserved across all instances via Redis!
```
**Giải thích:** Nginx phân tán 5 request liên tiếp tới 3 container khác nhau (`instance-0527bf`, `instance-ba8142`, `instance-6af457`), nhưng toàn bộ 10 tin nhắn (5 user + 5 assistant) vẫn được giữ nguyên vẹn vì lịch sử hội thoại được lưu tập trung trong Redis theo `session_id`.

---

## Part 6: Kết quả `check_production_ready.py` (`06-lab-complete/`)

- **Chạy trên Windows + Docker (`python check_production_ready.py`):** **42/42 checks passed** (build Docker image **238 MB** trong 76s, `docker stop` tắt êm `exit code 0, 0.7s`, restart giữ state `429` trong Redis; riêng mục host SIGTERM trên Windows báo ⚠️ do Windows không hỗ trợ `os.kill` SIGTERM).
- **Kiểm tra SIGTERM trên Linux POSIX container (`python:3.11-slim`):** `✅ Khi chạy: SIGTERM lúc đang có request → request vẫn 200, process tự thoát — exit code 0`.

```text
  📋 Checklist Deliverable (Windows + Docker)
     ✅ Dockerfile (multi-stage, < 500 MB)         [238 MB]
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting                              [Redis stateless verified]
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging                         [12 dòng JSON]
     ⚠️  Graceful shutdown                         [Windows skip host SIGTERM; Docker stop 0.7s exit 0 ✅; Linux container SIGTERM exit 0 ✅]
     ✅ Public URL ready (Railway / Render config)
  Result: 42/42 checks passed (Docker 238 MB, stop 0.7s)
```

---

## AI Log

1. **Hỏi gì:** Thiết kế code Part 6 (`06-lab-complete/`) đáp ứng 12 tiêu chí trong `06-lab-complete/README.md` (auth, Redis sliding window rate limit, cost guard, JSON logger, multi-stage Dockerfile, compose, railway.toml, render.yaml).
   - **Nhận gì:** Cấu trúc module `app/` (`config.py`, `auth.py`, `redis_client.py`, `rate_limiter.py`, `cost_guard.py`, `main.py`) và các file cấu hình Docker/deploy.
   - **Tự sửa & tự kiểm tra:** Chạy trực tiếp `python check_production_ready.py` với Docker thật (đạt 42/42 checks, image 238 MB, `docker stop` 0.7s) và kiểm tra thêm `SIGTERM` trong container Linux (`exit code 0`).
2. **Hỏi gì:** Giải thích sự khác nhau giữa `railway.toml`, `render.yaml`, pipeline Cloud Run (`cloudbuild.yaml`) và hỗ trợ chạy benchmark/eval/load test Part 1–7.
   - **Nhận gì:** Gợi ý khung trả lời và script tự động chạy các bài test thật.
   - **Tự sửa & tự kiểm tra:** Đối chiếu lại từng dòng trong `cloudbuild.yaml`, `service.yaml`, `develop/app.py`, `production/app.py`, và chỉ ghi vào bài các con số đo trực tiếp từ `docker images`, `curl`, `test_stateless.py`, `load_test.py`, `run_eval.py`.

