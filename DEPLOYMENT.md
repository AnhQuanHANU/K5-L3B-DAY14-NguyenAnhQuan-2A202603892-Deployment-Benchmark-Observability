# Deployment Information

## Public URL
https://<your-agent-domain>.up.railway.app  <!-- Thay bằng URL sau khi deploy Railway / Render -->

## Platform
Railway (hoặc Render)

## Test Commands

### Health Check
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "https://<your-agent-domain>/health"
# Expected: 200
```

### Readiness Check
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "https://<your-agent-domain>/ready"
# Expected: 200
```

### API Test (Missing Key -> 401)
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "https://<your-agent-domain>/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 401
```

### API Test (With Authentication -> 200)
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "https://<your-agent-domain>/ask" \
  -H "X-API-Key: $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
# Expected: 200
```

## Environment Variables Set
- `PORT` (`8000`, hoặc do nền tảng cấp)
- `ENVIRONMENT` (`production`)
- `REDIS_URL` (trỏ tới Redis add-on trên nền tảng)
- `AGENT_API_KEY` (secret đặt trên dashboard, không lưu trong code)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`10.0`)
- `MONTHLY_BUDGET_USD` (`10.0`)
- `LOG_LEVEL` (`INFO`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)

