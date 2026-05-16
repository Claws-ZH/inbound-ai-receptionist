# 🤖 Inbound AI Receptionist

> Nightly cron automatically digests conversations → extracts customer profiles → updates ICP tags

## Architecture

```
Inbound Conversations (webhook/API)
        │
        ▼
┌───────────────────┐
│   FastAPI Server   │  POST /api/conversations
│   (Port 8000)      │  GET  /api/profiles
└───────┬───────────┘
        │
        ▼
┌───────────────────────────────────────────────┐
│          Nightly Cron Pipeline (2:00 AM)       │
│                                                │
│  Stage 1: DIGEST                               │
│  └─ Summarize each conversation (LLM)          │
│                                                │
│  Stage 2: PROFILE EXTRACT                      │
│  └─ Extract customer fields from summaries     │
│     (company, role, pain points, urgency...)    │
│                                                │
│  Stage 3: ICP TAG                              │
│  └─ Assign ICP tags with confidence scores     │
│     (high_intent, enterprise, price_sensitive)  │
└───────────────────────────────────────────────┘
        │
        ▼
┌───────────────────┐
│   SQLite Database  │  conversations, profiles, icp_tags
└───────────────────┘
```

## Quick Start

```bash
# 1. Clone
git clone https://github.com/Claws-ZH/inbound-ai-receptionist.git
cd inbound-ai-receptionist

# 2. Configure
cp .env.example .env
# Edit .env with your LLM API key

# 3. Run
pip install .
python main.py
# or with Docker:
docker compose up -d
```

## API

### Ingest a conversation

```bash
curl -X POST http://localhost:8000/api/conversations \
  -H "Content-Type: application/json" \
  -d '{
    "customer_name": "Alice",
    "customer_email": "alice@acme.com",
    "channel": "web_chat",
    "messages": [
      {"role": "customer", "content": "Hi, I need help with pricing for 50 users"},
      {"role": "agent", "content": "Our Team plan supports up to 100 users at $29/seat/mo"}
    ]
  }'
```

### List customer profiles (with ICP tags)

```bash
curl http://localhost:8000/api/profiles
```

### Manually trigger pipeline

```bash
curl -X POST http://localhost:8000/api/pipeline/run
# or for a specific date:
curl -X POST "http://localhost:8000/api/pipeline/run?date=2025-05-15"
```

## Nightly Pipeline

The pipeline runs at **2:00 AM** by default (configurable via `CRON_HOUR`/`CRON_MINUTE`).

| Stage | What it does | LLM calls |
|-------|-------------|-----------|
| **Digest** | Summarizes each unprocessed conversation | 1 per conversation |
| **Profile** | Extracts/updates customer profile fields | 1 per conversation |
| **ICP Tag** | Assigns ICP tags with confidence scores | 1 per profile |

### Available ICP Tags

`high_intent` `low_intent` `enterprise` `mid_market` `smb` `startup`
`product_led` `sales_led` `technical_buyer` `business_buyer`
`champion` `blocker` `price_sensitive` `feature_driven`
`integration_focused` `quick_win` `long_cycle`

## Tech Stack

- **FastAPI** — async web framework
- **SQLAlchemy 2.0** — async ORM with SQLite
- **APScheduler** — cron scheduling
- **httpx** — async HTTP for LLM API calls
- **OpenAI-compatible LLM** — any provider (road2all, OpenAI, etc.)

## Development

```bash
pip install ".[dev]"
pytest -v
```

## License

MIT
