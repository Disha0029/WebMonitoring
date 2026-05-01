"""
Feature Mapper
Converts real-time monitoring data (HTTP checks, SSL status, response time, etc.)
into the ML feature vector expected by the MINOR_ML backbone models.

The training features are:
  RF features:  peer_agreement_rate, ssl_accuracy, avg_rt_error, report_consistency,
                sudden_change_score, blocks_mined, orphan_blocks, gas_price,
                tx_submitted, itt_jitter, ewma_trust_score, bayesian_confidence
  ISO behavioral: itt_jitter, avg_rt_error, sudden_change_score
  LSTM temporal:  same as RF (minus gas_price in some configs)

Since we're performing *inference* on live monitoring data (not on the training dataset),
we map observable metrics to the closest semantic equivalents of these features.
"""

import time
import numpy as np
from typing import Dict, List, Optional
from collections import defaultdict


class FeatureMapper:
    """Maps live URL monitoring observations to ML-compatible feature dicts."""

    # Full ordered list of RF features the backbone was trained on
    RF_FEATURE_COLS = [
        "peer_agreement_rate",
        "ssl_accuracy",
        "avg_rt_error",
        "report_consistency",
        "sudden_change_score",
        "blocks_mined",
        "orphan_blocks",
        "gas_price",
        "tx_submitted",
        "itt_jitter",
        "ewma_trust_score",
        "bayesian_confidence",
    ]

    # Behavioral subset used by IsolationForest
    ISO_BEHAVIORAL_COLS = ["itt_jitter", "avg_rt_error", "sudden_change_score"]

    # LSTM feature cols (usually same as RF minus gas_price, but model was trained
    # with whatever columns were available — the artifact stores the list)
    LSTM_FEATURE_COLS = [
        "peer_agreement_rate",
        "ssl_accuracy",
        "avg_rt_error",
        "report_consistency",
        "sudden_change_score",
        "blocks_mined",
        "orphan_blocks",
        "tx_submitted",
        "itt_jitter",
        "ewma_trust_score",
        "bayesian_confidence",
    ]

    def __init__(self):
        # Per-URL history for computing jitter and change scores
        self._response_history: Dict[str, list] = defaultdict(list)
        self._content_hash_history: Dict[str, list] = defaultdict(list)
        self._check_timestamps: Dict[str, list] = defaultdict(list)
        self._max_history = 50

    def map_monitoring_to_features(
        self,
        url: str,
        monitoring_data: Dict,
        ewma_trust: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Convert a monitoring observation into a feature dict that covers ALL
        RF/ISO/LSTM columns.

        Args:
            url: The monitored URL.
            monitoring_data: Dict with keys like:
                - response_time (ms)
                - status_code (int)
                - ssl_valid (bool)
                - is_reachable (bool)
                - content_hash (str, optional)
                - content_length (int, optional)
            ewma_trust: Current EWMA trust score (if available from prior runs).

        Returns:
            Dict mapping each feature name to a float value.
        """
        response_time = float(monitoring_data.get("response_time", 0) or 0)
        status_code = int(monitoring_data.get("status_code", 0) or 0)
        ssl_valid = bool(monitoring_data.get("ssl_valid", False))
        is_reachable = monitoring_data.get("is_reachable",
                                           monitoring_data.get("status", "") in ("up", "success"))
        content_hash = monitoring_data.get("content_hash", "")
        now = time.time()

        # ── Record history ────────────────────────────────────────────────
        self._response_history[url].append(response_time)
        if len(self._response_history[url]) > self._max_history:
            self._response_history[url] = self._response_history[url][-self._max_history:]

        if content_hash:
            self._content_hash_history[url].append(content_hash)
            if len(self._content_hash_history[url]) > self._max_history:
                self._content_hash_history[url] = self._content_hash_history[url][-self._max_history:]

        self._check_timestamps[url].append(now)
        if len(self._check_timestamps[url]) > self._max_history:
            self._check_timestamps[url] = self._check_timestamps[url][-self._max_history:]

        # ── Derived features ──────────────────────────────────────────────

        # peer_agreement_rate: fraction of checks where site was reachable
        # (proxy: use reachability as 1.0 or 0.0 per observation; history-based)
        recent_reachability = self._response_history[url][-10:]
        peer_agreement_rate = 1.0 if is_reachable else 0.0
        if len(recent_reachability) > 1:
            # Approximate: if most recent checks succeeded, rate is high
            up_count = sum(1 for rt in recent_reachability if rt > 0 and rt < 10000)
            peer_agreement_rate = up_count / len(recent_reachability)

        # ssl_accuracy: 1.0 if SSL valid, 0.0 otherwise
        ssl_accuracy = 1.0 if ssl_valid else 0.0

        # avg_rt_error: normalized response time error
        # Map response time to [0, 1] where 0ms -> 0.0, 5000ms+ -> 1.0
        avg_rt_error = min(1.0, response_time / 5000.0) if response_time > 0 else (1.0 if not is_reachable else 0.0)

        # report_consistency: how consistent the content is across checks
        hashes = self._content_hash_history[url]
        if len(hashes) >= 2:
            # Fraction of consecutive checks with matching hash
            matches = sum(1 for i in range(1, len(hashes)) if hashes[i] == hashes[i - 1])
            report_consistency = matches / (len(hashes) - 1)
        else:
            report_consistency = 1.0 if is_reachable else 0.0

        # sudden_change_score: how much the latest response time deviates from recent mean
        rt_hist = self._response_history[url]
        if len(rt_hist) >= 3:
            recent_mean = np.mean(rt_hist[-5:])
            recent_std = np.std(rt_hist[-5:]) + 1e-6
            deviation = abs(response_time - recent_mean) / recent_std
            sudden_change_score = min(1.0, deviation / 3.0)  # 3 sigma -> 1.0
        else:
            sudden_change_score = 0.0

        # itt_jitter: inter-check-time jitter (variance of intervals between checks)
        timestamps = self._check_timestamps[url]
        if len(timestamps) >= 3:
            intervals = np.diff(timestamps)
            jitter_raw = float(np.std(intervals))
            # Normalize: 0 jitter = 0, 60s std = 1.0
            itt_jitter = min(1.0, jitter_raw / 60.0)
        else:
            itt_jitter = 0.05  # Small default

        # blocks_mined, orphan_blocks, gas_price, tx_submitted:
        # Blockchain features — use neutral defaults (these won't dominate scoring
        # since the RF learned that monitoring features are more important)
        blocks_mined = 0.5
        orphan_blocks = 0.0
        gas_price = 20.0
        tx_submitted = 1.0

        # ewma_trust_score: from the EWMA store (prior smoothed trust)
        ewma_trust_score = ewma_trust if ewma_trust is not None else 0.85

        # bayesian_confidence: confidence in the observation
        # Higher with more history
        n_checks = len(rt_hist)
        bayesian_confidence = min(1.0, n_checks / 20.0) * (0.9 if is_reachable else 0.3)

        return {
            "peer_agreement_rate": peer_agreement_rate,
            "ssl_accuracy": ssl_accuracy,
            "avg_rt_error": avg_rt_error,
            "report_consistency": report_consistency,
            "sudden_change_score": sudden_change_score,
            "blocks_mined": blocks_mined,
            "orphan_blocks": orphan_blocks,
            "gas_price": gas_price,
            "tx_submitted": tx_submitted,
            "itt_jitter": itt_jitter,
            "ewma_trust_score": ewma_trust_score,
            "bayesian_confidence": bayesian_confidence,
        }
