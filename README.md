# Lyftr AI - Backend Assignment: Containerized Webhook API

A production-ready FastAPI service for ingesting and managing WhatsApp-like messages with HMAC signature verification, pagination, analytics, and observability features.

## Features

- ✅ HMAC-SHA256 signature verification for webhook security
- ✅ Idempotent message ingestion (exactly-once processing)
- ✅ Paginated message listing with multiple filters
- ✅ Message analytics and statistics
- ✅ Prometheus-compatible metrics endpoint
- ✅ Structured JSON logging
- ✅ Health check endpoints (liveness/readiness)
- ✅ SQLite persistence with Docker volume
- ✅ 12-factor app configuration via environment variables

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Make (optional, for convenience commands)

### Running the Application

1. **Set required environment variables:**

```bash
export WEBHOOK_SECRET="testsecret"
export DATABASE_URL="sqlite:////data/app.db"
export LOG_LEVEL="INFO"
```

2. **Start the service:**

```bash
make up
# or: docker compose up -d --build
```

3. **Wait for the service to be ready:**

```bash
sleep 10
```

4. **Verify health:**

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

### Available Make Commands

- `make up` - Build and start the service
- `make down` - Stop and remove containers with volumes
- `make logs` - Follow application logs
- `make test` - Run test suite
- `make clean` - Clean up containers and cache

## API Endpoints

### POST /webhook

Ingests WhatsApp-like messages with HMAC signature verification.

**Request:**
```bash
BODY='{"message_id":"m1","from":"+919876543210","to":"+14155550100","ts":"2025-01-15T10:00:00Z","text":"Hello"}'

# Compute HMAC-SHA256 signature
SIGNATURE=$(echo -n "$BODY" | openssl dgst -sha256 -hmac "testsecret" | cut -d' ' -f2)

curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Signature: $SIGNATURE" \
  -d "$BODY"
```

**Response:**
```json
{"status": "ok"}
```

**Error Responses:**
- `401` - Invalid or missing signature
- `422` - Validation error (invalid E.164 format, timestamp, etc.)

### GET /messages

List stored messages with pagination and filters.

**Query Parameters:**
- `limit` (int, 1-100, default: 50) - Number of results per page
- `offset` (int, default: 0) - Pagination offset
- `from` (string) - Filter by sender (exact E.164 match)
- `since` (ISO-8601 UTC) - Filter messages from this timestamp onwards
- `q` (string) - Search text content (case-insensitive substring)

**Examples:**

```bash
# Basic listing
curl http://localhost:8000/messages

# Pagination
curl "http://localhost:8000/messages?limit=10&offset=0"

# Filter by sender
curl "http://localhost:8000/messages?from=+919876543210"
or
URL encoding
curl "http://localhost:8000/messages?from=%2B919876543210"


# Filter by timestamp
curl "http://localhost:8000/messages?since=2025-01-15T10:00:00Z"

# Text search
curl "http://localhost:8000/messages?q=Hello"

# Combined filters
curl "http://localhost:8000/messages?from=+919876543210&since=2025-01-15T09:00:00Z&q=test&limit=20"
```

**Response:**
```json
{
  "data": [
    {
      "message_id": "m1",
      "from": "+919876543210",
      "to": "+14155550100",
      "ts": "2025-01-15T10:00:00Z",
      "text": "Hello"
    }
  ],
  "total": 42,
  "limit": 50,
  "offset": 0
}
```

### GET /stats

Provides message-level analytics.

```bash
curl http://localhost:8000/stats | jq
```

**Response:**
```json
{
  "total_messages": 123,
  "senders_count": 10,
  "messages_per_sender": [
    {"from": "+919876543210", "count": 50},
    {"from": "+911234567890", "count": 30}
  ],
  "first_message_ts": "2025-01-10T09:00:00Z",
  "last_message_ts": "2025-01-15T10:00:00Z"
}
```

### GET /health/live

Liveness probe - returns 200 if the application is running.

```bash
curl http://localhost:8000/health/live
```

### GET /health/ready

Readiness probe - returns 200 if database is accessible and WEBHOOK_SECRET is set, 503 otherwise.

```bash
curl http://localhost:8000/health/ready
```

### GET /metrics

Prometheus-compatible metrics endpoint.

```bash
curl http://localhost:8000/metrics
```

**Sample Output:**
```
# HELP http_requests_total Total count
# TYPE http_requests_total counter
http_requests_total{path="/webhook",status="200"} 15
http_requests_total{path="/webhook",status="401"} 2
# HELP webhook_requests_total Total count
# TYPE webhook_requests_total counter
webhook_requests_total{result="created"} 10
webhook_requests_total{result="duplicate"} 5
webhook_requests_total{result="invalid_signature"} 2
# HELP request_latency_ms Request latency in milliseconds
# TYPE request_latency_ms histogram
request_latency_ms_bucket{le="100"} 20
request_latency_ms_bucket{le="500"} 25
request_latency_ms_bucket{le="+Inf"} 25
request_latency_ms_count 25
request_latency_ms_sum 3542.5
```

## Design Decisions

### HMAC Signature Verification

- **Implementation**: Uses Python's `hmac` module with SHA-256
- **Security**: Constant-time comparison via `hmac.compare_digest()` to prevent timing attacks
- **Flow**:
  1. Extract raw request body bytes
  2. Compute HMAC-SHA256 using `WEBHOOK_SECRET`
  3. Compare hex digest with `X-Signature` header
  4. Reject request with 401 if invalid, before any database operations

### Idempotency

- **Database Layer**: SQLite `PRIMARY KEY` constraint on `message_id`
- **Application Layer**: 
  - Check for existing message before insert
  - Return 200 for both new inserts and duplicates
  - No error thrown on duplicate attempts
- **Guarantees**: Exactly-once processing regardless of retry attempts

### Pagination Contract

- **Ordering**: Deterministic `ORDER BY ts ASC, message_id ASC`
- **Parameters**:
  - `limit`: Controls page size (1-100, default 50)
  - `offset`: Controls starting position (default 0)
- **Response**: Always includes `total` count for the filtered dataset (ignoring limit/offset)
- **Performance**: Separate count query for accurate totals; indexed queries for efficiency

### Stats Endpoint

- **Metrics Computed**:
  - `total_messages`: Simple count of all messages
  - `senders_count`: Count of distinct senders via `COUNT(DISTINCT from_msisdn)`
  - `messages_per_sender`: Top 10 senders by message count (sorted descending)
  - `first_message_ts` / `last_message_ts`: MIN/MAX timestamp values
- **Implementation**: SQL aggregations for performance
- **Null Handling**: Returns `null` for timestamp fields when no messages exist

### Metrics

- **Format**: Prometheus text-based exposition format
- **Counters**:
  - `http_requests_total`: Labeled by path and status code
  - `webhook_requests_total`: Labeled by result (created, duplicate, invalid_signature, validation_error)
- **Histograms**:
  - `request_latency_ms`: Request duration with buckets at 100ms, 500ms, 1s, 5s, +Inf
- **Thread Safety**: Metrics use threading locks for concurrent access

### Logging

- **Format**: Structured JSON (one object per line)
- **Standard Fields**: `ts`, `level`, `request_id`, `method`, `path`, `status`, `latency_ms`
- **Webhook Fields**: `message_id`, `dup`, `result`
- **Request IDs**: UUID v4 generated per request for traceability
- **Middleware**: Centralized logging via FastAPI middleware

## Project Structure

```
.
├── app/
│   ├── main.py              # FastAPI app, routes, middleware
│   ├── storage.py           # Database operations
│   ├── config.py            # Environment variable configuration
│   ├── logging_utils.py     # JSON logging setup
│   └── metrics.py           # Prometheus metrics registry
├── tests/
│   ├── test_webhook.py      # Webhook endpoint tests
│   ├── test_messages.py     # Message listing tests
│   └── test_stats.py        # Statistics tests
├── Dockerfile               # Multi-stage container build
├── docker-compose.yml       # Service orchestration
├── requirements.txt         # Python dependencies
├── Makefile                # Convenience commands
└── README.md               # This file
```

## Configuration

All configuration is via environment variables (12-factor app):

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `WEBHOOK_SECRET` | Yes | - | HMAC secret for signature verification |
| `DATABASE_URL` | No | `sqlite:////data/app.db` | SQLite database path |
| `LOG_LEVEL` | No | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

## Database Schema

```sql
CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    from_msisdn TEXT NOT NULL,
    to_msisdn TEXT NOT NULL,
    ts TEXT NOT NULL,              -- ISO-8601 UTC with Z suffix
    text TEXT,                     -- Optional, max 4096 chars
    created_at TEXT NOT NULL       -- Server timestamp ISO-8601
);
```

## Testing

Run the test suite:

```bash
# Install test dependencies
pip install pytest

# Run tests
make test
# or: python -m pytest tests/ -v
#Now run the complete test suite:
# Install requests if you haven't
pip install requests

# Run the test suite
python test_api.py
```

## Logs

View structured JSON logs:

```bash
make logs

# Filter with jq
docker compose logs api | jq 'select(.path == "/webhook")'
```

## Setup Used

- **IDE**: Claude (Anthropic AI Assistant)
- **Development**: FastAPI + Python 3.11
- **Testing**: Manual verification + pytest
- **Tools**: Docker, Docker Compose, curl

## Production Considerations

This implementation includes production-ready features:

- ✅ Security: HMAC signature verification
- ✅ Observability: Structured logs, metrics, health checks
- ✅ Reliability: Idempotent operations, error handling
- ✅ Performance: Indexed queries, connection pooling
- ✅ Operations: Docker containerization, environment-based config
- ✅ Monitoring: Prometheus metrics for alerting/dashboards

## Troubleshooting

**Service won't start:**
- Ensure `WEBHOOK_SECRET` is set
- Check logs: `make logs`

**401 errors on webhook:**
- Verify HMAC signature computation
- Ensure `X-Signature` header is present
- Check `WEBHOOK_SECRET` matches

**Database errors:**
- Verify `/data` volume is mounted
- Check file permissions on SQLite database

**Health check fails:**
- Wait 10 seconds after startup
- Verify `WEBHOOK_SECRET` is set
- Check database connectivity

## License

This project is submitted as part of the Lyftr AI Backend Assignment.
