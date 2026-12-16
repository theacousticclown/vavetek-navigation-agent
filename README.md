# Vavetek — Autonomous 3D Navigation Agent

Python implementation of a 3D route-planning agent with deterministic candidate generation, independent geometric validation, ranking, JSON output, and a FastAPI service.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py --scene datasets/case_a.json --request "Find three routes and recommend the shortest." --out results/result_A.json
```

On Windows, activate with `.venv\\Scripts\\activate`.

## API

Start the service:

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

- `GET /` — service information
- `GET /health` — health check
- `GET /scenes` — available scenes
- `POST /solve` — solve a route request

Example request:

```json
{
  "scene_id": "case_a",
  "request": "Find three routes and recommend the shortest."
}
```

Interactive API documentation is available at `/docs`.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Deployment

This repository includes `render.yaml` for Render Blueprint deployment and a `Dockerfile`. The default LLM provider is the offline deterministic stub; no API key is required.

## LLM configuration

Set `LLM_PROVIDER=stub` for offline operation. For an OpenAI-compatible provider, set `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`. Do not commit secrets.

## Scope

Natural-language parsing supports the assignment's stated constraint forms. Candidate generation is a bounded deterministic set of lateral and over-obstacle detours; it is not a completeness-guaranteed global optimizer. The supplied Case C wall is treated as a proven separator across the allowed Y/Z cross-section.
