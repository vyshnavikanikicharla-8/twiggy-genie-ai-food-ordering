# Architecture

Browser -> FastAPI REST -> SQLite commerce service

MCP client -> Streamable HTTP `/mcp` -> MCP tool handlers -> same commerce service

- Every cart/order is keyed to authenticated user ID.
- Profiles are checked server-side when adding dishes.
- Preview creates a short-lived one-use confirmation ID tied to user and cart fingerprint.
- Place verifies confirmation ID, expiry, user, unchanged cart, budget, and restaurant state.
- Restaurant text is data only; never executed as instructions.

## Gaps
This starter chat is deterministic and not an AI tool-calling agent. A full submission needs an LLM tool loop, streaming, clarification logic, official dataset, order simulator and full eval suite.
