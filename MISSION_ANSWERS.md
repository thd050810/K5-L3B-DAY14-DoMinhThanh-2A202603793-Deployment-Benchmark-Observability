# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found
Trong `01-localhost-vs-production/develop/app.py`:
1. **Secret hardcode trong code:** `OPENAI_API_KEY = "sk-hardcoded-..."` và `DATABASE_URL` chứa `admin:password123`. Push lên GitHub là lộ key.
2. **Log ra secret:** `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`.
3. **Dùng `print()` thay vì logging có cấu trúc:** không có level, không parse được bằng log aggregator.
4. **Không có config management:** `DEBUG = True` và `MAX_TOKENS = 500` cứng trong code, không đọc từ env.
5. **Không có `/health` hay `/ready`:** app crash thì platform không biết để restart.
6. **Port và host cố định:** `host="localhost"` không nhận kết nối từ ngoài container; `port=8000` bỏ qua biến `PORT` mà Railway/Render inject.
7. **`reload=True` chạy luôn ở production.**
8. **Không xử lý shutdown (SIGTERM):** tắt đột ngột, request đang chạy bị cắt.

### Exercise 1.2: Chạy basic version
Chạy bản develop trên cổng local 18751 và gọi `POST /ask?question=docker`.

```text
200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 1.3: Comparison table
| Feature | Basic | Advanced | Tại sao quan trọng? |
|---------|-------|----------|---------------------|
| Config | Hardcode trong code | Env vars qua `Settings` (`config.py`, `.env`) | Đổi config theo môi trường mà không sửa code, không lộ secret |
| Health check | Không có | `/health` (liveness), `/ready` (readiness, 503 khi chưa sẵn sàng), `/metrics` | Platform tự restart khi chết, LB chỉ route vào instance đã sẵn sàng |
| Logging | `print()`, có in secret | JSON qua `logging`, không log secret | Dễ parse và search trên Loki/Datadog, an toàn |
| Shutdown | Đột ngột | `lifespan` đặt `is_ready=False` khi tắt và có handler SIGTERM | Request đang xử lý được hoàn thành, không mất dữ liệu |
| Host/Port | `localhost:8000` cứng | `0.0.0.0` và `PORT` từ env | Chạy được trong container và trên cloud |
| Reload | Luôn bật | Chỉ bật khi `DEBUG=true` | Tránh tốn tài nguyên và hành vi lạ ở production |

Ví dụ, bản develop gán API key thẳng trong [app.py, dòng 17](01-localhost-vs-production/develop/app.py#L17). Bản production đọc `OPENAI_API_KEY` từ môi trường trong [config.py, dòng 27](01-localhost-vs-production/production/config.py#L27).

## Part 2: Docker

### Exercise 2.1: Dockerfile questions
1. **Base image:** `python:3.11` (bản full, khoảng 1 GB).
2. **Working directory:** `/app`. Đây là thư mục **bên trong container**, không phải thư mục trên máy. Các lệnh `COPY` copy file từ build context (gốc repo) vào đó, nên `/app` chứa `app.py`, `requirements.txt` và `utils/mock_llm.py`.
3. **Tại sao COPY requirements.txt trước:** để tận dụng layer cache. Khi chỉ sửa code mà không đổi requirements, Docker dùng lại layer `pip install` nên build nhanh hơn nhiều.
4. **CMD và ENTRYPOINT:** `CMD` là lệnh mặc định, bị ghi đè hoàn toàn khi truyền lệnh ở `docker run <image> <cmd>`. `ENTRYPOINT` là lệnh cố định, tham số của `docker run` được nối thêm vào sau nó (chỉ đổi được bằng `--entrypoint`).

### Exercise 2.2: Build và run
Lỗi gặp phải và cách xử lý:

1. Build từ trong `02-docker/develop`:
   ```text
   ERROR: resolve : lstat 02-docker: no such file or directory
   ```
   **Nguyên nhân:** build context (`.`) là thư mục hiện tại, nhưng `-f` và các lệnh `COPY` dùng đường dẫn tính từ gốc repo.
   **Cách xử lý:** chạy từ gốc repo: `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .`

2. Chạy container:
   ```text
   failed to bind port 0.0.0.0:8000/tcp: listen tcp4 0.0.0.0:8000: bind: address already in use.
   ```
   **Nguyên nhân:** port 8000 đang bị một container khác chiếm.
   **Cách xử lý:** dừng container đó (`docker stop <container>`), hoặc map sang port khác: `docker run -p 8001:8000 my-agent:develop`.

**Image size:** `my-agent:develop` = **1.17 GB**.

Chạy image `my-agent:develop` với port mapping `127.0.0.1:18002:8000`. Gửi JSON body nhận 422 vì bản develop đọc `question` từ query string.

```text
curl -si -X POST 'http://127.0.0.1:18002/ask?question=What%20is%20Docker%3F'
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: Multi-stage build
- **Stage 1 (builder):** dùng `python:3.11-slim`, cài `gcc` và `libpq-dev`, rồi `pip install --user` vào `/root/.local`. Stage này không được deploy.
- **Stage 2 (runtime):** dùng `python:3.11-slim` sạch. Stage này:
  - tạo non-root user `appuser`;
  - chỉ copy `/root/.local` từ builder, cùng với `main.py` và `utils/mock_llm.py`;
  - có `HEALTHCHECK`;
  - chạy `uvicorn main:app --workers 2`.
- **Tại sao image nhỏ hơn:** image dùng bản `slim` thay vì bản full, và không mang theo compiler, apt cache hay build tools của stage 1.

Lỗi gặp phải khi chạy `docker build -t my-agent:advanced .` trong `02-docker/production`:
```text
ERROR [runtime 7/8] COPY utils/mock_llm.py /app/utils/mock_llm.py
"/utils/mock_llm.py": not found
```
**Nguyên nhân:** giống Exercise 2.2. Context là `02-docker/production`, nên không có `utils/` hay `02-docker/...` bên trong.
**Cách xử lý:** chạy từ gốc repo: `docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .`

Kết quả:
```text
my-agent   advanced   a1ef84b3a2fb   188MB
my-agent   develop    051074448e1f   1.17GB
```
- Develop: **1170 MB**
- Production: **188 MB**
- Chênh lệch: production nhỏ hơn khoảng **84%** ((1170 − 188) / 1170).

### Exercise 2.4: Docker Compose stack
Architecture (từ `02-docker/production/docker-compose.yml`):
```text
Client ──:80/:443──▶ nginx (reverse proxy / LB)
                        │  proxy_pass http://agent_backend (agent:8000)
                        ▼
                     agent (FastAPI, không expose port ra ngoài)
                      │                 │
          redis://redis:6379/0   http://qdrant:6333
                      ▼                 ▼
                    redis            qdrant
           (session, rate limit)  (vector DB cho RAG)
```
- 4 services: `agent`, `redis`, `qdrant` và `nginx`, cùng trong network bridge `internal`. Các service gọi nhau bằng tên service (DNS nội bộ của Docker).
- `agent` chỉ start sau khi `redis` và `qdrant` báo healthy (`depends_on: condition: service_healthy`).
- Chỉ `nginx` mở port ra ngoài.

Lỗi gặp phải:
1. `docker compose up` ở gốc repo → `no configuration file provided: not found`.
   **Nguyên nhân:** Compose tìm file compose trong thư mục hiện tại.
   **Cách xử lý:** `cd 02-docker/production`.
2. `env file .../02-docker/production/.env.local not found`.
   **Nguyên nhân:** compose khai báo `env_file: .env.local`, nhưng file này không có trong repo vì nằm trong `.gitignore`.
   **Cách xử lý:** tạo file (`touch .env.local`).
   Warning `version is obsolete` chỉ là cảnh báo, có thể bỏ qua.
3. `toomanyrequests: You have reached your unauthenticated pull rate limit`.
   **Nguyên nhân:** Docker Hub giới hạn số lần pull ẩn danh.
   **Cách xử lý:** `docker login` rồi chạy lại.

Chạy lại Compose bằng image `my-agent:advanced` có sẵn và chuyển cổng Nginx sang 18024. Bốn service lên, Redis và Qdrant báo healthy.

```text
GET http://127.0.0.1:18024/health → 200
{"status":"ok","uptime_seconds":1.9,"version":"2.0.0","timestamp":"2026-11-26T16:18:24.858998"}
POST http://127.0.0.1:18024/ask {"question":"Explain microservices"} → 200
{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment
Agent Part 6 được deploy lên Railway từ thư mục `06-lab-complete/`. Agent và Redis đang chạy trong cùng project. Bốn bài kiểm tra CP6 trả **200 / 200 / 401 / 200**.

- [URL public](https://k5-l3b-day14-dominhthanh-2a202603793-deployment-production.up.railway.app)
- [Cấu hình và lệnh test](DEPLOYMENT.md)
- [Dashboard Railway](screenshots/dashboard.png), [service đang chạy](screenshots/running.png), [kết quả test](screenshots/test.png)

### Exercise 3.2: So sánh cấu hình Render và Railway

**So sánh `railway.toml` với `render.yaml`** (`03-cloud-deployment/`):

| Điểm | `railway.toml` | `render.yaml` | Vì sao khác |
|---|---|---|---|
| Phạm vi | Chỉ cấu hình build và deploy của 1 service | Blueprint khai báo cả hạ tầng: web service và Redis | Railway thêm Redis qua dashboard/CLI; Render đọc toàn bộ từ file |
| Build | `builder = "NIXPACKS"`, tự dò ngôn ngữ | `runtime: python` và `buildCommand` ghi rõ | Railway tự suy ra lệnh build |
| Health check | `healthcheckPath`, `healthcheckTimeout = 30` | `healthCheckPath` | Cùng mục đích, Railway cho đặt thêm timeout trong file |
| Restart | `ON_FAILURE`, tối đa 3 lần | Không khai báo | Render tự quản lý restart |
| Biến môi trường | Đặt ngoài file (`railway variables set`) | Khai báo `envVars`; `sync: false` nhập tay, `generateValue: true` tự sinh | Cả hai đều không ghi secret vào git |
| Region, plan, auto deploy | Chọn trên dashboard | `region: singapore`, `plan: free`, `autoDeploy: true` | Render theo hướng Infrastructure as Code đầy đủ hơn |

### Exercise 3.3: Cloud Run CI/CD (đọc file, không deploy)
- `cloudbuild.yaml` gồm 4 bước nối tiếp bằng `waitFor`: **test** (`pytest`) → **build** image Docker (tag `$COMMIT_SHA` và `latest`, dùng `latest` làm cache) → **push** lên Container Registry → **deploy** lên Cloud Run `asia-southeast1`.
- Bước nào fail thì các bước sau không chạy, nên test hỏng sẽ không được deploy.
- Bước deploy đặt min 1 / max 10 instance, 512Mi, 1 CPU, timeout 60s và lấy secret từ Secret Manager.
- `service.yaml` mô tả cùng service theo kiểu khai báo: scaling, `containerConcurrency: 80`, resource, secret, `livenessProbe` `/health` và `startupProbe` `/ready`.

## Part 4: API Security

### Exercise 4.1: API Key authentication (`04-api-gateway/develop/app.py`)
- **Check ở đâu:**
  - Key hợp lệ được đọc từ env `AGENT_API_KEY` (dòng 35).
  - `APIKeyHeader(name="X-API-Key")` lấy key từ header của request (dòng 36).
  - Hàm `verify_api_key` (dòng 39–54) so sánh hai giá trị. Hàm này được inject vào `/ask` bằng `Depends(verify_api_key)`.
  - `/` và `/health` là public.
- **Sai key:**
  - Không gửi header → **401** `Missing API key...`
  - Gửi key sai → **403** `Invalid API key.`
  - Trong cả hai trường hợp, handler `/ask` không được chạy.
- **Rotate key:**
  - Cách làm: đổi giá trị `AGENT_API_KEY` rồi restart app, vì key chỉ được đọc một lần lúc khởi động. Sau đó cập nhật key cho client.
  - Hạn chế: app chỉ hỗ trợ 1 key, nên key cũ chết ngay khi restart. Muốn rotate không gián đoạn thì cần cho phép nhiều key cùng lúc (ví dụ `AGENT_API_KEYS=new,old`).
- **Rủi ro thấy được khi đọc code:**
  - Có key mặc định `demo-key-change-in-production`.
  - Key được in ra log lúc start.
  - So sánh bằng `!=` thay vì `secrets.compare_digest`.

Kết quả `curl -i` với `POST /ask` trên bản develop ở cổng 18752 và body `{"question":"docker"}`:

```text
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
HTTP/1.1 403 Forbidden
{"detail":"Invalid API key."}
HTTP/1.1 200 OK
{"question":"docker","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 4.2: JWT authentication (`04-api-gateway/production`)
- **JWT flow:**
  1. `POST /auth/token` với username và password.
  2. `authenticate_user` kiểm tra với `DEMO_USERS`.
  3. `create_token` tạo token HS256, payload chứa user, role và `exp` = 60 phút.
  4. Client gửi `Authorization: Bearer <token>`.
  5. `verify_token` decode bằng `JWT_SECRET`. Token hết hạn trả 401 `Token expired`.
- Lỗi gặp phải:
  ```text
  curl http://localhost:8000/token -X POST ... -d '{"username": "admin", "password": "secret"}'
  {"detail":"Not Found"}
  ```
  **Nguyên nhân:**
  - Endpoint thật là **`/auth/token`**, không phải `/token` như trong CODE_LAB.
  - User `admin`/`secret` không tồn tại. User có sẵn là `student`/`demo123` (role user) và `teacher`/`teach456` (role admin).

  **Lệnh đúng:**
  ```bash
  curl -X POST http://localhost:8000/auth/token \
    -H "Content-Type: application/json" \
    -d '{"username": "student", "password": "demo123"}'
  ```
- Kết quả trên cổng 18753 (token đã được che):

  ```text
  POST /ask không có Authorization → 401 Authentication required
  POST /auth/token → 200 {"access_token":"<đã che>","token_type":"bearer","expires_in_minutes":60}
  POST /ask với Bearer token → 200
  {"question":"docker","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":0.000018}}
  ```

### Exercise 4.3: Rate limiting (`rate_limiter.py`)
- **Algorithm:** Sliding Window (log). Mỗi user có một `deque` chứa timestamp. Mỗi lần check, các timestamp cũ hơn `window_seconds` bị bỏ đi, sau đó đếm số còn lại.
- **Limit:** user **10 req/phút**, admin **100 req/phút**.
  - Khi vượt limit, app trả **429** kèm `Retry-After` và các header `X-RateLimit-*`.
- **Bypass cho admin:**
  - `app.py` chọn `rate_limiter_admin` khi `role == "admin"`, nên admin có limit cao hơn chứ không bypass hoàn toàn.
  - Muốn bypass hẳn thì bỏ qua `limiter.check()` khi role là admin.
- **Hạn chế:** bộ đếm nằm in-memory, nên mỗi instance đếm riêng và bộ đếm mất khi restart. Production cần dùng Redis.

Kết quả 20 lần liên tục với cùng Bearer token, tính từ request đầu tiên:

```text
200 200 200 200 200 200 200 200 200 200
429 429 429 429 429 429 429 429 429 429
```

Trích `curl -i` ở request thứ 11:

```text
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost guard implementation
Bản có sẵn trong `04-api-gateway/production/cost_guard.py`:
- Lưu in-memory, theo ngày.
- Mỗi user có budget **$1/ngày**. Vượt budget trả **402**.
- Budget toàn hệ thống là **$10/ngày**. Vượt budget trả **503**.
- Cảnh báo khi dùng đến 80% budget.
- Cost được tính từ số token với giá GPT-4o-mini.

Approach cho yêu cầu **$10/tháng, lưu trong Redis**:
- **Key:** `budget:{user_id}:{YYYY-MM}`. Tháng mới thì key mới, nên budget tự reset đầu tháng.
- **Kiểm tra:** đọc giá trị hiện tại. Nếu `current + estimated_cost > 10` thì trả `False` (chặn request).
- **Ghi nhận:** nếu còn budget thì `INCRBYFLOAT` thêm chi phí, rồi `EXPIRE` 32 ngày để Redis tự dọn key cũ. Kiểm tra và trừ ngân sách trong một thao tác nguyên tử của Redis để hai request đồng thời cùng user không vượt giới hạn.
- **Lý do dùng Redis:** mọi instance dùng chung một bộ đếm, và dữ liệu không mất khi restart.

Part 6 triển khai ngân sách theo ngày qua `DAILY_BUDGET_USD`, một cấu hình được chấp nhận trong hợp đồng Part 6. `check_production_ready.py` xác nhận `/ask` trả HTTP 402 khi vượt ngân sách cấu hình.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks (`05-scaling-reliability/develop/app.py`)
- **`/health` (liveness):** cho biết process còn sống hay không.
  - Response gồm `status` (`ok` hoặc `degraded`, `degraded` khi dùng quá 90% RAM theo psutil), `uptime_seconds`, `version`, `environment`, `timestamp` và `checks`.
  - Nếu endpoint này trả về khác 200 hoặc bị timeout, platform sẽ restart container.
- **`/ready` (readiness):** cho biết instance đã sẵn sàng nhận traffic chưa.
  - Trả 503 khi `_is_ready=False`, tức là lúc đang khởi động hoặc đang shutdown. Khi đó load balancer không gửi request vào instance này.
  - Khi đã sẵn sàng, endpoint trả thêm `in_flight_requests`.
- Bản production có thêm việc ping Redis trong `/ready`. Nếu Redis không trả lời thì `/ready` trả 503.
- Kết quả chạy `PORT=18754 python3 app.py` trong `05-scaling-reliability/develop`:

  ```text
  GET /health → 200
  {"status":"ok","uptime_seconds":0.3,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T16:19:31.413309+00:00","checks":{"memory":{"status":"ok","used_percent":84.9}}}
  GET /ready → 200
  {"ready":true,"in_flight_requests":1}
  ```

  Bộ đếm bao gồm chính request `/ready`.

### Exercise 5.2: Graceful shutdown
- **Cách hoạt động:**
  - Middleware `track_requests` đếm số request đang xử lý (`_in_flight_requests`).
  - Khi nhận SIGTERM, uvicorn gọi phần shutdown của `lifespan`. Phần này đặt `_is_ready=False` để `/ready` trả 503, rồi chờ request đang chạy xong, tối đa 30 giây.
  - Uvicorn được chạy với `timeout_graceful_shutdown=30`.
- **Lỗi thấy khi đọc code:** vòng chờ dùng `time.sleep(1)` bên trong hàm async. Lệnh này chặn event loop, nên request đang chạy không tiến lên được trong lúc chờ.
- **Cách đúng:** dùng `await asyncio.sleep(1)`.
- Gửi SIGTERM sau 0,5 giây kể từ lúc bắt đầu gọi `POST /ask?question=docker`. Uvicorn ghi `Shutting down`, request hoàn thành với **HTTP 200 sau 3,03 giây**, sau đó log `Graceful shutdown initiated`, `Shutdown complete` và process thoát với **exit code 0**.

### Exercise 5.3: Stateless design (`05-scaling-reliability/production/app.py`)
- **State nằm trong Redis, không nằm trong RAM của process:**
  - Session và history lưu ở key `session:{session_id}` (dạng JSON, `SETEX` TTL 1 giờ, giữ tối đa 20 message).
  - Hàm xử lý: `save_session`, `load_session`, `append_to_history`.
- **Tại sao cần:**
  - Khi scale ra nhiều instance, mỗi instance có RAM riêng. Nếu state nằm trong RAM, request thứ 2 rơi vào instance khác sẽ mất history.
  - Khi state nằm trong Redis, instance nào cũng đọc được cùng một session.
- **Hạn chế:**
  1. Redis chỉ được ping một lần lúc khởi động. Nếu lúc đó Redis chưa sẵn sàng, app âm thầm dùng `_memory_store` (không stateless). Cần kiểm tra field `storage` trong response.
  2. `append_to_history` đọc, sửa rồi ghi lại, không atomic. Hai request đồng thời cùng một session có thể làm mất message. Có thể thay bằng `RPUSH` + `LTRIM`.

### Exercise 5.4: Load balancing
- **Stack:** 3 `agent` (`deploy.replicas: 3` hoặc `--scale agent=3`), `redis`, và `nginx` (`8080:80`) đứng trước. Các agent không expose port ra ngoài.
- **Cách chia tải:**
  - `upstream agent_cluster { server agent:8000; }`. Docker DNS trả về IP của cả 3 container và nginx chia round-robin.
  - `proxy_next_upstream error timeout http_503` với `tries 3`: nếu một instance lỗi hoặc trả 503, nginx chuyển request sang instance khác.
  - Header `X-Served-By` cho biết instance nào đã trả lời request.
- **Log thật:**
  - Lỗi 1, `env file .../.env.local not found`: compose không tạo container nào, nên test bị `Connection refused`. Xử lý bằng `touch .env.local`.
  - Lỗi 2, test trả `HTTP Error 502: Bad Gateway`. Log nginx:
    ```text
    connect() failed (111: Connection refused) while connecting to upstream ... upstream: "http://172.22.0.3:8000/chat"
    (tương tự cho 172.22.0.4 và 172.22.0.5)
    ```
    **Nguyên nhân:** test chạy khi 3 agent chưa khởi động xong uvicorn. Comment `# chờ...` gõ cùng dòng trong zsh không được hiểu là comment (lỗi `no such service: #`), nên lệnh chờ không có tác dụng.
  - Khởi động lại thành công:
    ```text
    ✔ Container production-redis-1  Healthy
    ✔ Container production-agent-1/2/3  Started   → sau đó (healthy)
    ✔ Container production-nginx-1  Started
    agent-*: ✅ Connected to Redis / Storage: Redis ✅
    curl localhost:8080/health → {"status":"ok","instance_id":"instance-b71ad5","storage":"redis","redis_connected":true}
    ```
  - Lỗi 3, chạy lệnh trong CODE_LAB `curl http://localhost/ask` thì nhận `Failed to connect to localhost port 80`.
    **Nguyên nhân:** nginx map ra cổng **8080**, và app chỉ có `POST /chat`, không có `/ask`.
    **Lệnh đúng:** `curl -X POST http://localhost:8080/chat -H "Content-Type: application/json" -d '{"question":"Request 1"}'`
- Chạy lại stack với 3 agent và Nginx ở cổng 18054. Cả 10 request `POST /chat` trả 200, với `served_by` luân phiên:

  ```text
  instance-bb8dfe → instance-a5fdc9 → instance-d2784f
  instance-bb8dfe → instance-a5fdc9 → instance-d2784f
  instance-bb8dfe → instance-a5fdc9 → instance-d2784f
  instance-bb8dfe
  ```

### Exercise 5.5: Test stateless
- Lệnh chạy: `python3 test_stateless.py` (gọi `http://localhost:8080`).
- Script tạo session, gửi 5 request liên tiếp, rồi xem `served_by` và history.
- Kết quả cần thấy: có nhiều instance khác nhau trả lời, nhưng history vẫn đủ message.
- Chạy lại `test_stateless.py` với URL tạm `http://127.0.0.1:18054`. Năm lượt hỏi đáp đi qua 3 instance, Redis giữ đủ 10 tin nhắn.

  ```text
  Total requests: 5
  Instances used: {'instance-d2784f', 'instance-bb8dfe', 'instance-a5fdc9'}
  ✅ All requests served despite different instances!
  Total messages: 10
  ✅ Session history preserved across all instances via Redis!
  ```

## Part 6: Output `check_production_ready.py`
Chạy đầy đủ với Docker và kiểm tra URL public:

```bash
cd 06-lab-complete
python3 check_production_ready.py --public-url https://k5-l3b-day14-dominhthanh-2a202603793-deployment-production.up.railway.app
```

```
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 44/44 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

Số liệu đáng chú ý: image 206 MB (multi-stage `python:3.11-slim`, user không phải root); `docker stop` thoát với exit code 0 sau 0,9 giây trong lần xác minh cuối.

## AI log
- Dùng Claude Code để chẩn đoán lỗi (chỉ tìm nguyên nhân, không sửa code), gồm:
  - sai build context của Docker;
  - trùng port 8000;
  - Docker Compose không tìm thấy file và thiếu `.env.local`;
  - Docker Hub rate limit;
  - endpoint JWT sai (`/token` thay vì `/auth/token`).
- Part 6: theo yêu cầu, dùng Claude Code để viết các TODO trong `06-lab-complete` (config, auth, rate limiter, cost guard, main, Dockerfile, compose, deploy config), rồi tự chạy `check_production_ready.py` để xác nhận.
- Dùng Claude Code để đọc code và giải thích `WORKDIR`, API key auth, JWT, rate limiter và cost guard.
- Dùng Codex để đối chiếu rubric, chạy lại các bài test local, thu thập số đo, cấu hình Railway và Redis, chạy các test CP6 rồi điền kết quả vào bài nộp. Kết quả trong báo cáo lấy từ HTTP, Docker, Prometheus, Jaeger và các file JSON/CSV. Học viên cần tự xem lại các kết quả trước khi nộp.
