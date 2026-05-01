"""
Enhanced ML Wrapper for URL-based prediction using MINOR_ML Hybrid Trust Service
=================================================================================
Provides integration with the MINOR_ML hybrid trust evaluation system
(Random Forest + Isolation Forest + LSTM + EWMA + policy classification)
while maintaining backward compatibility with the existing dashboard.
"""

import sys
import os
import requests
import time
import hashlib
import logging
from typing import Dict, Optional
from urllib.parse import urlparse
from datetime import datetime

# Add project root to path so we can import ml_trust_service
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

logger = logging.getLogger(__name__)

# ── Import the MINOR_ML Hybrid Trust Pipeline ────────────────────────────────
MINOR_ML_AVAILABLE = False
_pipeline = None

try:
    from ml_trust_service.hybrid_trust_pipeline import get_pipeline
    _pipeline = get_pipeline()
    MINOR_ML_AVAILABLE = _pipeline.is_available
    if MINOR_ML_AVAILABLE:
        logger.info("✅ MINOR_ML Hybrid Trust Pipeline loaded successfully")
    else:
        logger.warning("⚠️ MINOR_ML pipeline initialized but no models loaded")
except ImportError as e:
    logger.warning(f"MINOR_ML pipeline not available: {e}")
except Exception as e:
    logger.error(f"Error initializing MINOR_ML pipeline: {e}")


# ── Feature extraction (for monitoring data generation) ──────────────────────

class EnhancedURLFeatureExtractor:
    """Performs live HTTP checks and produces monitoring_data dicts."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "WebMonitoring-Dashboard/1.0"
        })

    def extract_monitoring_data(self, url: str) -> Dict:
        """
        Probe *url* and return a monitoring_data dict suitable for the
        HybridTrustPipeline.evaluate() method.
        """
        result: Dict = {
            "response_time": 0.0,
            "status_code": 0,
            "ssl_valid": url.lower().startswith("https://"),
            "is_reachable": False,
            "content_hash": "",
            "content_length": 0,
            "status": "error",
        }

        try:
            start = time.time()
            resp = self.session.get(url, timeout=10, allow_redirects=True)
            elapsed_ms = (time.time() - start) * 1000.0

            result["response_time"] = elapsed_ms
            result["status_code"] = resp.status_code
            result["is_reachable"] = resp.status_code < 400
            result["status"] = "up" if resp.status_code < 400 else "down"
            result["content_length"] = len(resp.content) if resp.content else 0

            if resp.content:
                result["content_hash"] = hashlib.sha256(
                    resp.content[:4096]
                ).hexdigest()[:16]

        except requests.exceptions.Timeout:
            result["response_time"] = 10000.0
            result["status"] = "timeout"
        except requests.exceptions.ConnectionError:
            result["response_time"] = 10000.0
            result["status"] = "connection_error"
        except Exception as e:
            logger.error(f"Error probing {url}: {e}")
            result["response_time"] = 5000.0

        return result

    def extract_features(self, url: str) -> Dict:
        """
        Legacy compatibility: extract the 5 basic features used by the old
        ml_wrapper.  Also stores extended monitoring data for MINOR_ML.
        """
        monitoring = self.extract_monitoring_data(url)

        # Map to the old 5-feature schema for backward compat display
        return {
            "avg_response_ms": monitoring["response_time"],
            "ssl_valid_rate": 1.0 if monitoring["ssl_valid"] else 0.0,
            "content_match_rate": 1.0 if monitoring["is_reachable"] else 0.0,
            "stale_report_rate": 0.3 if monitoring["response_time"] > 5000 else 0.0,
            "false_report_rate": 0.2 if monitoring.get("status_code", 0) >= 400 else 0.05,
            # Extras for MINOR_ML
            "response_time": monitoring["response_time"],
            "status_code": monitoring.get("status_code", 0),
            "is_reachable": monitoring["is_reachable"],
            "content_hash": monitoring.get("content_hash", ""),
            "content_length": monitoring.get("content_length", 0),
        }


# ── Global instances ──────────────────────────────────────────────────────────
feature_extractor = EnhancedURLFeatureExtractor()


# ── Main prediction function ─────────────────────────────────────────────────

def predict_url_safety_enhanced(url: str) -> Dict:
    """
    Evaluate a URL through the MINOR_ML hybrid trust pipeline.

    The full pipeline is:
        1. HTTP probe → monitoring data
        2. Feature mapping (12 ML features)
        3. RF inference
        4. Isolation Forest inference
        5. LSTM temporal inference
        6. Weighted ensemble aggregation
        7. EWMA temporal smoothing
        8. Policy-based trust classification

    Returns:
        Dict with keys: trust_score, status, prediction_label, confidence,
        model_scores, features, source, timestamp, aggregated_score
    """
    if not MINOR_ML_AVAILABLE or _pipeline is None:
        logger.warning("MINOR_ML not available, using fallback prediction")
        return _fallback_prediction(url)

    try:
        # Step 1: Probe the URL
        monitoring_data = feature_extractor.extract_monitoring_data(url)

        # Step 2–8: Run through the full hybrid pipeline
        trust_result = _pipeline.evaluate(url, monitoring_data)

        # Convert to the dashboard's expected format
        return {
            "prediction_label": trust_result.status,
            "confidence": trust_result.trust_score,
            "trust_score": trust_result.trust_score,
            "status": trust_result.status,
            "features": {
                "avg_response_ms": monitoring_data["response_time"],
                "ssl_valid_rate": 1.0 if monitoring_data["ssl_valid"] else 0.0,
                "content_match_rate": 1.0 if monitoring_data["is_reachable"] else 0.0,
                "response_time_ms": monitoring_data["response_time"],
                "status_code": monitoring_data.get("status_code", 0),
            },
            "model_scores": trust_result.model_scores,
            "source": "MINOR_ML_Hybrid",
            "timestamp": trust_result.timestamp,
            "aggregated_score": trust_result.raw_score,
            "ewma_score": trust_result.ewma_score,
            "features_used": trust_result.features_used,
            "url": url,
        }

    except Exception as e:
        logger.error(f"Error in MINOR_ML prediction for {url}: {e}")
        return _fallback_prediction(url)


def _fallback_prediction(url: str) -> Dict:
    """Rule-based fallback when MINOR_ML models are unavailable."""
    try:
        monitoring = feature_extractor.extract_monitoring_data(url)

        rt = monitoring["response_time"]
        ssl = monitoring["ssl_valid"]
        reachable = monitoring["is_reachable"]

        # Simple heuristic trust score
        score = 0.5
        if reachable and ssl and rt < 1000:
            score = 0.85
        elif reachable and rt < 3000:
            score = 0.65
        elif reachable:
            score = 0.45
        else:
            score = 0.15

        # Classify
        if score > 0.8:
            status = "HEALTHY"
        elif score > 0.5:
            status = "SUSPICIOUS"
        elif score > 0.2:
            status = "FAULTY"
        else:
            status = "MALICIOUS"

        return {
            "prediction_label": status,
            "confidence": score,
            "trust_score": score,
            "status": status,
            "features": {
                "avg_response_ms": rt,
                "ssl_valid_rate": 1.0 if ssl else 0.0,
                "content_match_rate": 1.0 if reachable else 0.0,
                "response_time_ms": rt,
                "status_code": monitoring.get("status_code", 0),
            },
            "model_scores": {
                "random_forest": score,
                "isolation_forest": score,
                "lstm": score,
            },
            "source": "Fallback_Rule_Based",
            "timestamp": datetime.now().isoformat(),
            "aggregated_score": score,
            "ewma_score": score,
            "url": url,
        }

    except Exception as e:
        logger.error(f"Fallback prediction failed for {url}: {e}")
        return {
            "prediction_label": "SUSPICIOUS",
            "confidence": 0.5,
            "trust_score": 0.5,
            "status": "SUSPICIOUS",
            "features": {},
            "model_scores": {"random_forest": 0.5, "isolation_forest": 0.5, "lstm": 0.5},
            "source": "Error_Fallback",
            "timestamp": datetime.now().isoformat(),
            "aggregated_score": 0.5,
            "ewma_score": 0.5,
            "url": url,
        }


# ── Backward-compatible public API ───────────────────────────────────────────

def predict_url_safety(url: str) -> Dict:
    """Main entry point — backward compatible with old ml_wrapper."""
    return predict_url_safety_enhanced(url)


def get_enhanced_features(url: str) -> Dict:
    """Get enhanced features for a URL."""
    return feature_extractor.extract_features(url)


def is_minor_ml_available() -> bool:
    """Check whether the MINOR_ML hybrid pipeline is operational."""
    return MINOR_ML_AVAILABLE


def get_service_status() -> Dict:
    """Get detailed status of the ML services."""
    pipeline_scores = {}
    if _pipeline is not None:
        pipeline_scores = _pipeline.get_all_scores()

    return {
        "minor_ml_available": MINOR_ML_AVAILABLE,
        "minor_ml_service_available": MINOR_ML_AVAILABLE,
        "feature_extractor_available": True,
        "fallback_available": True,
        "models": {
            "random_forest": _pipeline._rf_model is not None if _pipeline else False,
            "isolation_forest": _pipeline._iso_model is not None if _pipeline else False,
            "lstm": _pipeline._lstm_model is not None if _pipeline else False,
        },
        "active_urls": len(pipeline_scores),
    }


def batch_predict_urls(urls: list) -> list:
    """Batch-predict multiple URLs (backward compatible)."""
    return [predict_url_safety_enhanced(url.strip()) for url in urls]
