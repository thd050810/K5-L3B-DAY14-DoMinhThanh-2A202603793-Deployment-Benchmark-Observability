# Deployment Information — Day 14

## Public URL

[Agent Part 6 trên Railway](https://k5-l3b-day14-dominhthanh-2a202603793-deployment-production.up.railway.app)

## Nền tảng và cấu hình

Railway môi trường `production` có một service Docker cho agent và một service Redis. Agent build từ nhánh `main` của repo, với root directory `/06-lab-complete`, config `/06-lab-complete/railway.toml` và health check `/health`. Chỉ agent có domain public.

| Biến | Thiết lập trên Railway |
|---|---|
| `ENVIRONMENT` | `production` |
| `PORT` | `8000` |
| `REDIS_URL` | Biến tham chiếu đến Redis nội bộ cùng project |
| `AGENT_API_KEY` | Secret riêng của service agent |

## Test Commands

Chạy với `AGENT_API_KEY` đã nạp từ Railway vào môi trường local. Lệnh chỉ in mã HTTP.

```bash
BASE='https://k5-l3b-day14-dominhthanh-2a202603793-deployment-production.up.railway.app'

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ask" \
  -H 'Content-Type: application/json' -H "X-API-Key: ${AGENT_API_KEY:?}" \
  -d '{"question":"Hello"}'
```

| Kiểm tra ngày 26/11/2026 (GMT+7) | HTTP | Kết quả |
|---|---:|---|
| `GET /health` | 200 | `{"status":"ok","environment":"production"}` |
| `GET /ready` | 200 | `{"status":"ready","redis":true}` |
| `POST /ask` thiếu API key | 401 | `{"detail":"Missing or invalid API key"}` |
| `POST /ask` với API key đúng | 200 | Agent trả câu trả lời của mock LLM |

## Screenshots

- [Railway dashboard với agent và Redis](screenshots/dashboard.png)
- [Deployment của agent đang Active](screenshots/running.png)
- [Bốn kết quả kiểm tra CP6](screenshots/test.png)
