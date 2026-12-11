# ADR-006: Multi-Provider AI Assistant with Local Fallback & Secret Redaction

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** Engineers need AI assistance even in air-gapped on-premises OT environments where external LLM APIs may be disabled, and prompts must never leak secrets or trigger autonomous physical writes.
- **Decision:** Implement an AI engine supporting OpenAI, Anthropic, Ollama, and an offline deterministic engineering assistant (`local_deterministic`), paired with regex secret redaction, permission-scoped project RAG retrieval, token/usage auditing, and mandatory human approval for code mutations or hardware commands.
- **Consequences:** 100% functional AI assistant out of the box with zero mandatory external API key, seamlessly upgradeable to enterprise cloud or local Ollama models.
