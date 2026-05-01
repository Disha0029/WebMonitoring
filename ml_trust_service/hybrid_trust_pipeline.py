"""
Hybrid Trust Pipeline
=====================
Loads all three pre-trained MINOR_ML backbone models:
    • rf_backbone.joblib   — Random Forest classifier
    • iso_backbone.joblib  — Isolation Forest anomaly detector
    • lstm_backbone.joblib — LSTM temporal classifier (PyTorch)

Performs inference through ALL models, combines outputs via weighted ensemble,
applies EWMA temporal smoothing, and classifies using policy thresholds.

This module is the single entry point consumed by the dashboard and the
optional standalone API.
"""

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from .ewma_store import EWMAStore
from .feature_mapper import FeatureMapper

logger = logging.getLogger(__name__)

# ── Resolve paths to model files ──────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_ML_MINOR_DIR = os.path.join(os.path.dirname(_THIS_DIR), "ML_MINOR", "ML_MINOR")

_RF_PATH = os.path.join(_ML_MINOR_DIR, "rf_backbone.joblib")
_ISO_PATH = os.path.join(_ML_MINOR_DIR, "iso_backbone.joblib")
_LSTM_PATH = os.path.join(_ML_MINOR_DIR, "lstm_backbone.joblib")

# ── Ensemble weights (from the training scripts) ─────────────────────────────
W_RF = 0.50    # Random Forest weight
W_ISO = 0.20   # Isolation Forest weight
W_LSTM = 0.30  # LSTM weight

# ── EWMA smoothing alpha ─────────────────────────────────────────────────────
EWMA_ALPHA = 0.9

# ── Trust classification thresholds ───────────────────────────────────────────
THRESHOLDS = {
    "HEALTHY":    0.8,
    "SUSPICIOUS": 0.5,
    "FAULTY":     0.2,
}


@dataclass
class TrustResult:
    """Structured result from the hybrid trust pipeline."""
    trust_score: float
    status: str
    model_scores: Dict[str, float] = field(default_factory=dict)
    raw_score: float = 0.0           # Pre-EWMA score
    ewma_score: float = 0.0         # Post-EWMA score
    features_used: Dict[str, float] = field(default_factory=dict)
    timestamp: str = ""
    url: str = ""

    def to_dict(self) -> dict:
        return {
            "trust_score": round(self.trust_score, 6),
            "status": self.status,
            "model_scores": {k: round(v, 6) for k, v in self.model_scores.items()},
            "raw_score": round(self.raw_score, 6),
            "ewma_score": round(self.ewma_score, 6),
            "features_used": {k: round(v, 6) for k, v in self.features_used.items()},
            "timestamp": self.timestamp,
            "url": self.url,
        }


def _classify(score: float) -> str:
    """Apply trust classification policy."""
    if score > THRESHOLDS["HEALTHY"]:
        return "HEALTHY"
    if score > THRESHOLDS["SUSPICIOUS"]:
        return "SUSPICIOUS"
    if score > THRESHOLDS["FAULTY"]:
        return "FAULTY"
    return "MALICIOUS"


def _normalize_0_1(arr: np.ndarray) -> np.ndarray:
    """Min-max normalize array to [0, 1]."""
    arr = np.asarray(arr, dtype=float)
    mn = float(np.nanmin(arr))
    mx = float(np.nanmax(arr))
    return (arr - mn) / (mx - mn + 1e-12)


class HybridTrustPipeline:
    """
    Full MINOR_ML hybrid trust evaluation pipeline.

    Usage:
        pipeline = HybridTrustPipeline()
        result = pipeline.evaluate(url, monitoring_data)
    """

    def __init__(
        self,
        rf_path: str = _RF_PATH,
        iso_path: str = _ISO_PATH,
        lstm_path: str = _LSTM_PATH,
        ewma_alpha: float = EWMA_ALPHA,
    ):
        self._ewma_store = EWMAStore(alpha=ewma_alpha)
        self._feature_mapper = FeatureMapper()
        self._models_loaded = False

        # Model artifacts
        self._rf_model = None
        self._rf_feature_cols: List[str] = []
        self._rf_scaler_type: str = "standard"
        self._rf_scaler = None  # Pre-fitted scaler for RF features

        self._iso_model = None
        self._iso_behavioral_cols: List[str] = []
        self._iso_scaler = None

        self._lstm_model = None
        self._lstm_feature_cols: List[str] = []
        self._lstm_scaler = None
        self._lstm_num_features: int = 0
        self._lstm_epochs_per_node: int = 50

        # Per-URL temporal sequences for LSTM
        self._temporal_buffer: Dict[str, List[List[float]]] = {}

        # Try to load models
        self._load_models(rf_path, iso_path, lstm_path)

    # ── Model loading ─────────────────────────────────────────────────────
    def _load_models(self, rf_path: str, iso_path: str, lstm_path: str) -> None:
        """Load all three pre-trained model artifacts."""
        models_found = 0

        # ── Random Forest ─────────────────────────────────────────────────
        if os.path.exists(rf_path):
            try:
                rf_art = joblib.load(rf_path)
                self._rf_model = rf_art["model"]
                self._rf_feature_cols = list(rf_art["feature_cols"])
                self._rf_scaler_type = rf_art.get("scaler_type", "standard")
                models_found += 1
                logger.info(f"✅ RF model loaded: {len(self._rf_feature_cols)} features")

                # Fit a scaler from the backbone dataset so RF inference uses
                # the same feature distribution the model was trained on.
                dataset_path = os.path.join(_ML_MINOR_DIR, "backbone_dataset_10k_final.xlsx")
                if os.path.exists(dataset_path):
                    try:
                        df_ref = pd.read_excel(dataset_path, sheet_name=0)
                        used = [c for c in self._rf_feature_cols if c in df_ref.columns]
                        if used:
                            ref_df = df_ref[used].copy()
                            for c in used:
                                ref_df[c] = pd.to_numeric(ref_df[c], errors="coerce")
                                med = ref_df[c].median()
                                ref_df[c] = ref_df[c].fillna(0.0 if pd.isna(med) else med)
                            self._rf_scaler = StandardScaler()
                            self._rf_scaler.fit(ref_df.values.astype(float))
                            logger.info(f"  RF scaler fitted on {len(ref_df)} training samples")
                    except Exception as e:
                        logger.warning(f"  Could not fit RF scaler from dataset: {e}")

            except Exception as e:
                logger.error(f"Failed to load RF model from {rf_path}: {e}")
        else:
            logger.warning(f"RF model not found at {rf_path}")

        # ── Isolation Forest ──────────────────────────────────────────────
        if os.path.exists(iso_path):
            try:
                iso_art = joblib.load(iso_path)
                self._iso_model = iso_art["model"]
                self._iso_behavioral_cols = list(iso_art["behavioral_cols"])
                self._iso_scaler = iso_art["scaler"]
                models_found += 1
                logger.info(f"✅ ISO model loaded: {self._iso_behavioral_cols}")
            except Exception as e:
                logger.error(f"Failed to load ISO model from {iso_path}: {e}")
        else:
            logger.warning(f"ISO model not found at {iso_path}")

        # ── LSTM ──────────────────────────────────────────────────────────
        if os.path.exists(lstm_path):
            try:
                lstm_art = joblib.load(lstm_path)
                self._lstm_feature_cols = list(lstm_art["feature_cols"])
                self._lstm_scaler = lstm_art["scaler"]
                self._lstm_num_features = int(lstm_art["num_features"])
                self._lstm_epochs_per_node = int(lstm_art.get("epochs_per_node", 50))

                # Reconstruct LSTM model from state dict
                import torch
                import torch.nn as nn

                class LSTMTemporalClassifier(nn.Module):
                    def __init__(self, num_features: int):
                        super().__init__()
                        self.lstm = nn.LSTM(input_size=num_features, hidden_size=64, batch_first=True)
                        self.dropout = nn.Dropout(p=0.2)
                        self.fc = nn.Linear(64, 1)

                    def forward(self, x):
                        out, (h_n, _) = self.lstm(x)
                        h_last = h_n[-1]
                        h_last = self.dropout(h_last)
                        logits = self.fc(h_last).squeeze(-1)
                        return logits

                self._lstm_model = LSTMTemporalClassifier(self._lstm_num_features)
                self._lstm_model.load_state_dict(lstm_art["model_state_dict"])
                self._lstm_model.eval()
                models_found += 1
                logger.info(f"✅ LSTM model loaded: {self._lstm_num_features} features, "
                           f"{self._lstm_epochs_per_node} epochs")
            except ImportError:
                logger.warning("PyTorch not available — LSTM model will be skipped")
            except Exception as e:
                logger.error(f"Failed to load LSTM model from {lstm_path}: {e}")
        else:
            logger.warning(f"LSTM model not found at {lstm_path}")

        self._models_loaded = models_found > 0
        logger.info(f"Hybrid pipeline ready: {models_found}/3 models loaded")

    # ── Public API ────────────────────────────────────────────────────────
    @property
    def is_available(self) -> bool:
        return self._models_loaded

    def evaluate(self, url: str, monitoring_data: Dict) -> TrustResult:
        """
        Run the full hybrid trust evaluation pipeline for a URL.

        Args:
            url: The URL being evaluated.
            monitoring_data: Dict from the monitoring step containing:
                response_time, status_code, ssl_valid, is_reachable, etc.

        Returns:
            TrustResult with trust_score, status, and detailed model scores.
        """
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%S")

        if not self._models_loaded:
            logger.warning("No models loaded — returning neutral score")
            return TrustResult(
                trust_score=0.5,
                status="SUSPICIOUS",
                timestamp=timestamp,
                url=url,
            )

        # Step 1: Map monitoring data → ML features
        current_ewma = self._ewma_store.get(url)
        features = self._feature_mapper.map_monitoring_to_features(
            url, monitoring_data, ewma_trust=current_ewma
        )

        # Step 2: Run each model
        model_scores: Dict[str, float] = {}
        active_weights: Dict[str, float] = {}

        # ── RF inference ──────────────────────────────────────────────────
        rf_prob = self._infer_rf(features)
        if rf_prob is not None:
            model_scores["random_forest"] = rf_prob
            active_weights["random_forest"] = W_RF

        # ── ISO inference ─────────────────────────────────────────────────
        iso_norm = self._infer_iso(features)
        if iso_norm is not None:
            model_scores["isolation_forest"] = iso_norm
            active_weights["isolation_forest"] = W_ISO

        # ── LSTM inference ────────────────────────────────────────────────
        lstm_prob = self._infer_lstm(url, features)
        if lstm_prob is not None:
            model_scores["lstm"] = lstm_prob
            active_weights["lstm"] = W_LSTM

        # Step 3: Ensemble aggregation
        if not model_scores:
            raw_trust = 0.5
        else:
            # Re-normalize weights to sum to 1.0 in case some models are missing
            total_w = sum(active_weights.values())
            risk = sum(
                (active_weights[name] / total_w) * model_scores[name]
                for name in model_scores
            )
            raw_trust = 1.0 - float(np.clip(risk, 0.0, 1.0))

        # Step 4: EWMA temporal smoothing
        ewma_trust = self._ewma_store.update(url, raw_trust)

        # Step 5: Policy classification
        status = _classify(ewma_trust)

        return TrustResult(
            trust_score=ewma_trust,
            status=status,
            model_scores=model_scores,
            raw_score=raw_trust,
            ewma_score=ewma_trust,
            features_used=features,
            timestamp=timestamp,
            url=url,
        )

    # ── Private inference methods ─────────────────────────────────────────

    def _infer_rf(self, features: Dict[str, float]) -> Optional[float]:
        """Run Random Forest inference. Returns P(malicious) in [0, 1]."""
        if self._rf_model is None:
            return None

        try:
            # Build feature vector in training column order
            used_cols = [c for c in self._rf_feature_cols if c in features]
            if not used_cols:
                return None

            values = np.array([[features.get(c, 0.0) for c in used_cols]], dtype=float)

            # Use the pre-fitted scaler (from backbone dataset) if available;
            # otherwise fall back to identity (no scaling).
            if self._rf_scaler is not None:
                values_scaled = self._rf_scaler.transform(values)
            else:
                values_scaled = values

            prob = float(self._rf_model.predict_proba(values_scaled)[0, 1])
            return prob

        except Exception as e:
            logger.error(f"RF inference failed: {e}")
            return None

    def _infer_iso(self, features: Dict[str, float]) -> Optional[float]:
        """Run Isolation Forest inference. Returns anomaly score normalized to [0, 1]."""
        if self._iso_model is None or self._iso_scaler is None:
            return None

        try:
            beh_vals = np.array(
                [[features.get(c, 0.0) for c in self._iso_behavioral_cols]],
                dtype=float,
            )

            # Use the saved scaler from training
            beh_scaled = self._iso_scaler.transform(beh_vals)

            # Raw anomaly score: higher = more anomalous
            raw_score = float(-self._iso_model.decision_function(beh_scaled)[0])

            # Normalize using a sigmoid-like mapping to [0, 1]
            # (since we don't have the full training set distribution here)
            norm_score = float(1.0 / (1.0 + np.exp(-raw_score)))

            return norm_score

        except Exception as e:
            logger.error(f"ISO inference failed: {e}")
            return None

    def _infer_lstm(self, url: str, features: Dict[str, float]) -> Optional[float]:
        """Run LSTM temporal inference. Returns P(malicious) in [0, 1]."""
        if self._lstm_model is None or self._lstm_scaler is None:
            return None

        try:
            import torch

            # Build feature vector using LSTM column order
            feat_vec = [features.get(c, 0.0) for c in self._lstm_feature_cols]

            # Append to temporal buffer
            if url not in self._temporal_buffer:
                self._temporal_buffer[url] = []
            self._temporal_buffer[url].append(feat_vec)

            # Keep buffer at max epochs
            max_len = self._lstm_epochs_per_node
            if len(self._temporal_buffer[url]) > max_len:
                self._temporal_buffer[url] = self._temporal_buffer[url][-max_len:]

            # Build sequence array (pad with zeros if fewer than max_len)
            seq = np.array(self._temporal_buffer[url], dtype=float)
            if seq.shape[0] < max_len:
                pad = np.zeros((max_len - seq.shape[0], seq.shape[1]), dtype=float)
                seq = np.vstack([seq, pad])

            # Scale using the saved LSTM scaler
            seq_flat = seq.reshape(-1, seq.shape[-1])
            seq_scaled = self._lstm_scaler.transform(seq_flat)
            seq_scaled = seq_scaled.reshape(1, max_len, -1)  # (1, T, F)

            # Forward pass
            with torch.no_grad():
                x_tensor = torch.tensor(seq_scaled, dtype=torch.float32)
                logits = self._lstm_model(x_tensor)
                prob = float(torch.sigmoid(logits).cpu().numpy()[0])

            return prob

        except ImportError:
            return None
        except Exception as e:
            logger.error(f"LSTM inference failed: {e}")
            return None

    # ── Utility ───────────────────────────────────────────────────────────

    def get_ewma_history(self, url: str) -> list:
        """Return the raw score history for a URL."""
        return self._ewma_store.get_history(url)

    def get_all_scores(self) -> Dict[str, float]:
        """Return all current EWMA trust scores."""
        return self._ewma_store.get_all()

    def reset(self, url: Optional[str] = None) -> None:
        """Reset EWMA and temporal data for a URL (or all)."""
        if url:
            self._ewma_store.reset(url)
            self._temporal_buffer.pop(url, None)
        else:
            self._ewma_store.reset_all()
            self._temporal_buffer.clear()


# ── Module-level singleton ────────────────────────────────────────────────────
_pipeline_instance: Optional[HybridTrustPipeline] = None


def get_pipeline() -> HybridTrustPipeline:
    """Get or create the global HybridTrustPipeline singleton."""
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = HybridTrustPipeline()
    return _pipeline_instance
