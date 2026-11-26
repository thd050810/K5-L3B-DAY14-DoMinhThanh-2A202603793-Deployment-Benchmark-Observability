# Deployment Information

> ⏳ CHƯA CHẠY Part 3 / Part 6 deploy — sẽ điền sau.

## Public URL
⏳ (chưa deploy)

## Platform
⏳ Railway / Render / Cloud Run

## Test Commands

### Health Check
```bash
curl https://<your-url>/health
# Expected: {"status": "ok"}
```
Output: ⏳

### API Test (with authentication)
```bash
curl -X POST https://<your-url>/ask \
  -H "X-API-Key: <YOUR_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```
Output: ⏳

## Environment Variables Set
⏳ PORT, REDIS_URL, AGENT_API_KEY, LOG_LEVEL (không ghi giá trị secret)

## Screenshots
⏳ `screenshots/`
