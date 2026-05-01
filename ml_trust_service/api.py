"""
Standalone FastAPI microservice for the Hybrid Trust Pipeline.
Can be run independently or imported by other services.

Usage:
    python -m ml_trust_service.api          # starts on port 8090
    python -m ml_trust_service.api --port 9000
"""

import argparse
import logging
import time
from typing import Dict, List, Optional

import requests
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .hybrid_trust_pipeline import HybridTrustPipeline, get_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# ── FastAPI app ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="ML Trust Service — MINOR_ML Hybrid Pipeline",
    description=(
        "Evaluates URLs/nodes through a hybrid ensemble of "
        "Random Forest + Isolation Forest + LSTM models, "
        "with EWMA temporal smoothing and policy-based trust classification."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response schemas ────────────────────────────────────────────────

class EvaluateRequest(BaseModel):
    url: str
    monitoring_data: Optional[Dict] = None


class BatchEvaluateRequest(BaseModel):
    urls: List[str]


class TrustResponse(BaseModel):
    trust_score: float
    status: str
    model_scores: Dict[str, float] = {}
    raw_score: float = 0.0
    ewma_score: float = 0.0
    url: str = ""
    timestamp: str = ""


# ── Helper: perform a quick HTTP check if no monitoring_data supplied ─────────

def _quick_monitor(url: str) -> Dict:
    """Lightweight HTTP probe to generate monitoring_data on-the-fly."""
    result: Dict = {
        "response_time": 0.0,
        "status_code": 0,
        "ssl_valid": url.startswith("https://"),
        "is_reachable": False,
        "content_hash": "",
        "content_length": 0,
    }
    try:
        start = time.time()
        resp = requests.get(url, timeout=10, allow_redirects=True)
        elapsed_ms = (time.time() - start) * 1000.0

        result["response_time"] = elapsed_ms
        result["status_code"] = resp.status_code
        result["is_reachable"] = resp.status_code < 400
        result["content_length"] = len(resp.content) if resp.content else 0

        # Simple content hash for consistency tracking
        import hashlib
        if resp.content:
            result["content_hash"] = hashlib.sha256(resp.content[:4096]).hexdigest()[:16]

    except requests.exceptions.Timeout:
        result["response_time"] = 10000.0
    except requests.exceptions.ConnectionError:
        result["response_time"] = 10000.0
    except Exception as e:
        logger.warning(f"Quick monitor failed for {url}: {e}")
        result["response_time"] = 5000.0

    return result


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Health check — reports whether models are loaded."""
    pipeline = get_pipeline()
    return {
        "status": "healthy" if pipeline.is_available else "degraded",
        "models_loaded": pipeline.is_available,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


@app.post("/evaluate", response_model=TrustResponse)
async def evaluate(req: EvaluateRequest):
    """
    Evaluate a single URL through the hybrid trust pipeline.

    If `monitoring_data` is omitted, the service performs a quick HTTP probe.
    """
    pipeline = get_pipeline()

    if not pipeline.is_available:
        raise HTTPException(
            status_code=503,
            detail="ML models not loaded — check model file paths",
        )

    # Get or generate monitoring data
    monitoring_data = req.monitoring_data
    if not monitoring_data:
        monitoring_data = _quick_monitor(req.url)

    result = pipeline.evaluate(req.url, monitoring_data)
    return TrustResponse(**result.to_dict())


@app.post("/evaluate/batch")
async def evaluate_batch(req: BatchEvaluateRequest):
    """Evaluate multiple URLs in sequence."""
    pipeline = get_pipeline()

    if not pipeline.is_available:
        raise HTTPException(
            status_code=503,
            detail="ML models not loaded — check model file paths",
        )

    results = []
    for url in req.urls:
        monitoring_data = _quick_monitor(url)
        result = pipeline.evaluate(url, monitoring_data)
        results.append(result.to_dict())

    return {"results": results, "count": len(results)}


@app.get("/scores")
async def all_scores():
    """Return current EWMA trust scores for all evaluated URLs."""
    pipeline = get_pipeline()
    return {"scores": pipeline.get_all_scores()}


@app.get("/history/{url:path}")
async def score_history(url: str):
    """Return the raw score history for a URL."""
    pipeline = get_pipeline()
    history = pipeline.get_ewma_history(url)
    return {
        "url": url,
        "history": [{"timestamp": ts, "score": sc} for ts, sc in history],
        "current_ewma": pipeline._ewma_store.get(url),
    }


# ── CLI entry point ──────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="ML Trust Service API")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host")
    parser.add_argument("--port", type=int, default=8090, help="Bind port")
    args = parser.parse_args()

    logger.info(f"Starting ML Trust Service on {args.host}:{args.port}")
    uvicorn.run(
        "ml_trust_service.api:app",
        host=args.host,
        port=args.port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
