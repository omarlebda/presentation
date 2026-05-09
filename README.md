# AI Presentation Generator

Style-aware presentation generator powered by the Claude Agent SDK. Ingests your past `.pptx` files into a reusable style profile and produces new decks that match.

See [`prd.md`](./prd.md), [`plan.md`](./plan.md), and [`progress.md`](./progress.md).

## Quick start

```bash
# Python deps
uv sync --extra dev

# JS deps
cd web && npm install && cd ..

# Run API (port 8000) and web (port 3000) in separate terminals
make api
make web
```

Drop your old presentations into `knowledge-base/`, then trigger ingestion from the UI or run `make ingest`.
