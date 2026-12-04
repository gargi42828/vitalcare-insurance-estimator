"""VitalCare — health-insurance cost estimation demo with a RAG assistant."""
import os
import time
from collections import defaultdict, deque
from pathlib import Path

import json

import numpy as np
from flask import Flask, jsonify, render_template, request

import rag

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "insurance_model.json"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.json.sort_keys = False

class LinearModel:
    """Portable linear regression: prediction = intercept + coef . x (no pickle, no version issues)."""
    def __init__(self, spec):
        self.coef_ = np.array(spec["coef"], dtype=float)
        self.intercept_ = float(spec["intercept"])

    def predict(self, x):
        return np.asarray(x, dtype=float) @ self.coef_ + self.intercept_


try:
    model = LinearModel(json.loads(MODEL_PATH.read_text()))
    MODEL_LOAD_ERROR = None
except Exception as exc:  # pragma: no cover
    model, MODEL_LOAD_ERROR = None, str(exc)

REGIONS = {"northwest", "southeast", "southwest", "northeast"}
FEATURES = ["age", "bmi", "children", "sex_male", "smoker_yes",
            "region_northwest", "region_southeast", "region_southwest"]
DISCLAIMER = "An educational estimate, not a quote or medical advice."

# ---- tiny in-memory rate limiter (per IP) so a public demo can't be hammered
_hits = defaultdict(deque)


def rate_limited(limit=30, window=60):
    ip = (request.headers.get("X-Forwarded-For", request.remote_addr) or "?").split(",")[0].strip()
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


@app.after_request
def secure(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
        "font-src https://fonts.gstatic.com; script-src 'self'; img-src 'self' data:; connect-src 'self'")
    if request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


def parse(data):
    try:
        age = int(float(data.get("age", "")))
        bmi = float(data.get("bmi", ""))
        children = int(float(data.get("children", "")))
    except (TypeError, ValueError):
        raise ValueError("Please enter valid numbers for age, BMI and children.")
    sex = str(data.get("sex", "female")).lower()
    smoker = str(data.get("smoker", "no")).lower()
    region = str(data.get("region", "northeast")).lower()
    if not 18 <= age <= 100:
        raise ValueError("Please enter an age between 18 and 100.")
    if not 10 <= bmi <= 80:
        raise ValueError("Please enter a BMI between 10 and 80.")
    if not 0 <= children <= 10:
        raise ValueError("Please enter a number of children between 0 and 10.")
    if sex not in {"female", "male"}:
        raise ValueError("Please choose a valid sex option.")
    if smoker not in {"yes", "no"}:
        raise ValueError("Please choose a valid smoking status.")
    if region not in REGIONS:
        raise ValueError("Please choose a valid region.")
    return age, bmi, children, sex, smoker, region


def estimate(data):
    if model is None:
        raise RuntimeError("The prediction model could not be loaded.")
    age, bmi, children, sex, smoker, region = parse(data)
    x = np.array([[age, bmi, children, int(sex == "male"), int(smoker == "yes"),
                   int(region == "northwest"), int(region == "southeast"),
                   int(region == "southwest")]], dtype=float)
    total = max(0.0, float(model.predict(x)[0]))
    # Linear model => the effect of changing one input is exactly coef * change.
    k = dict(zip(FEATURES, (float(v) for v in model.coef_)))
    smoke = k["smoker_yes"] if smoker == "no" else -k["smoker_yes"]
    impacts = [
        {"label": "10 more years of age", "value": round(k["age"] * 10, 2)},
        {"label": "5 more BMI points", "value": round(k["bmi"] * 5, 2)},
        {"label": "Smoker" if smoker == "no" else "Non-smoker", "value": round(smoke, 2),
         "note": "if status changed"},
        {"label": "One more dependent", "value": round(k["children"], 2)},
    ]
    return total, impacts


def payload(total, impacts):
    return {"estimated_annual_cost": round(total, 2), "estimated_monthly_cost": round(total / 12, 2),
            "currency": "USD", "impacts": impacts, "disclaimer": DISCLAIMER}


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/predict")  # no-JS fallback
def predict():
    try:
        total, impacts = estimate(request.form)
        return render_template("index.html", prediction=total, impacts=impacts, submitted=request.form)
    except (ValueError, TypeError) as exc:
        return render_template("index.html", error=str(exc), submitted=request.form), 400
    except RuntimeError as exc:
        return render_template("index.html", error=str(exc), submitted=request.form), 503


@app.post("/api/predict")
def api_predict():
    if rate_limited():
        return jsonify({"error": "Too many requests. Please wait a moment."}), 429
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(payload(*estimate(data)))
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503


@app.post("/api/ask")
def api_ask():
    if rate_limited(limit=15):
        return jsonify({"error": "Too many questions. Please wait a moment."}), 429
    data = request.get_json(silent=True) or {}
    try:
        est = data.get("estimate")
        est = float(est) if isinstance(est, (int, float)) else None
        return jsonify(rag.answer(str(data.get("question", "")), est))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.get("/health")
def health():
    ok = model is not None
    return jsonify({"status": "ok" if ok else "degraded", "model_loaded": ok,
                    "rag_documents": len(rag.DOCS)}), (200 if ok else 503)


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), debug=False)
