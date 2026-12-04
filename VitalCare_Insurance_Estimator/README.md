# VitalCare — Insurance Cost Estimator + RAG Assistant

Flask app: a regression model estimates annual insurance cost, and a RAG assistant
(TF-IDF retrieval over `knowledge/insurance_knowledge.json`) answers questions with cited sources.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py        # http://127.0.0.1:5000
```

## Retrain the model (important)
The bundled `insurance.csv` is a 4-row sample, so the shipped model is unreliable
(e.g. it under-weights smoking). Put the full 1,338-row insurance dataset
(`age,sex,bmi,children,smoker,region,charges`) in `insurance.csv`, then:
```bash
pip install -r requirements-train.txt
python train.py
```

## RAG assistant
- Retrieval: TF-IDF cosine similarity over 15 curated passages; low-relevance questions are refused.
- Default answer: extractive and cited — no API key, no cost.
- Optional LLM generation: set `ANTHROPIC_API_KEY` (and optionally `ANTHROPIC_MODEL`) and answers are
  generated from the retrieved passages only. Falls back to extractive if the call fails.
- Add knowledge by editing `knowledge/insurance_knowledge.json`.

## Deploy publicly (Render, free tier)
1. Push this repo to GitHub (the `render.yaml` in the parent folder sets everything up), or create a Web Service manually.
2. Build: `pip install -r requirements.txt` · Start: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60`
3. Environment: `PYTHON_VERSION=3.11.11` (+ optional `ANTHROPIC_API_KEY`).
4. Open the generated URL and check `/health`.

## Endpoints
`GET /` · `POST /api/predict` · `POST /api/ask` · `GET /health`

Educational demo only — not an insurance quote, medical or financial advice.
