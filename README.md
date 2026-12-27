# Twiggy Genie: Food Ordering over MCP

A runnable **starter implementation**, not a completed Round 2 submission. Built with FastAPI, SQLite and the official Python MCP SDK.

## Features implemented
- User registration/login and per-user bearer tokens
- `POST /api/eval/token` for fresh evaluation users
- Restaurant search, menu, cart, preview, confirmed placement, tracking and cancellation
- Diet and allergen checks enforced in backend code
- Remote MCP tools at `/mcp` (Streamable HTTP)
- Basic web chat with visible actions and cart (rule-based demo, **not an LLM agent**)

## Not yet implemented
- Official 120-restaurant/3000-dish dataset import (replace sample data)
- Full natural-language agent, robust multi-turn edits, streaming LLM tokens
- Realistic distance-based ETA, complete order lifecycle simulator
- 25 official-intent end-to-end evaluation results, cost tracking
- Production-grade auth, persistent deployment, live deployment URL

## Local setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```
Open http://localhost:8000 and http://localhost:8000/docs.

## Test token
```bash
curl -X POST http://localhost:8000/api/eval/token -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
```
Response: `{"token":"..."}`. Use `Authorization: Bearer TOKEN` for API and MCP requests.

## MCP
Connect an MCP Inspector or Streamable HTTP-capable client to `http://localhost:8000/mcp` with header `Authorization: Bearer TOKEN`. The MCP route uses the same commerce service as the REST endpoints.

## Data
The starter seeds only three illustrative dishes. Download the **official challenge dataset** and adapt `seed()` to its actual schema before submission. Do not claim these sample records are the supplied dataset.

## Evaluation
`python evals.py` runs a few local smoke scenarios. **These are not the official 25-intent evals.** Run `pytest -q` for unit checks. Add official intents and record honest task success, violations, tool calls, latency, and cost.

## Deployment checklist
- Replace sample seed data with official dataset.
- Use a persistent hosted DB, HTTPS, secure secrets and restricted CORS.
- Deploy and verify `/mcp` with an external MCP client.
- Implement and test full Genie LLM agent and official evals.
- Document a real live URL and a reproducible walkthrough.

> Never commit `.env` or production tokens. Repo must be public and created after the brief unlocks.
