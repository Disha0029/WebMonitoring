"""
EWMA (Exponentially Weighted Moving Average) Store
Maintains per-URL/node temporal score history for smoothing trust scores over time.
"""

import threading
import time
from collections import defaultdict
from typing import Dict, Optional, Tuple


class EWMAStore:
    """
    Thread-safe store that maintains EWMA-smoothed trust scores per key (URL or node_id).

    EWMA formula:
        ewma[0] = score[0]
        ewma[i] = alpha * ewma[i-1] + (1 - alpha) * score[i]

    With alpha = 0.9, the smoothed score is heavily influenced by prior history,
    making it resistant to short-term fluctuations.
    """

    def __init__(self, alpha: float = 0.9, max_history: int = 200):
        """
        Args:
            alpha: EWMA smoothing factor. Higher = more weight on history.
                   0.9 means 90% prior + 10% new observation.
            max_history: Maximum number of raw scores to retain per key.
        """
        self._alpha = alpha
        self._max_history = max_history
        self._lock = threading.Lock()

        # key -> list of (timestamp, raw_score) tuples
        self._history: Dict[str, list] = defaultdict(list)

        # key -> current EWMA value
        self._ewma: Dict[str, float] = {}

    @property
    def alpha(self) -> float:
        return self._alpha

    def update(self, key: str, raw_score: float) -> float:
        """
        Record a new raw trust score for *key* and return the updated EWMA value.

        Args:
            key: Identifier (URL or node_id).
            raw_score: The un-smoothed trust score in [0, 1].

        Returns:
            The EWMA-smoothed trust score after incorporating the new observation.
        """
        with self._lock:
            self._history[key].append((time.time(), raw_score))

            # Trim history if needed
            if len(self._history[key]) > self._max_history:
                self._history[key] = self._history[key][-self._max_history:]

            if key not in self._ewma:
                # First observation — no smoothing needed
                self._ewma[key] = raw_score
            else:
                self._ewma[key] = (
                    self._alpha * self._ewma[key]
                    + (1.0 - self._alpha) * raw_score
                )

            return self._ewma[key]

    def get(self, key: str) -> Optional[float]:
        """Return the current EWMA score for *key*, or None if no data exists."""
        with self._lock:
            return self._ewma.get(key)

    def get_history(self, key: str) -> list:
        """Return the raw score history for *key* as a list of (timestamp, score)."""
        with self._lock:
            return list(self._history.get(key, []))

    def get_all(self) -> Dict[str, float]:
        """Return a snapshot of all current EWMA scores."""
        with self._lock:
            return dict(self._ewma)

    def reset(self, key: str) -> None:
        """Clear all data for a specific key."""
        with self._lock:
            self._history.pop(key, None)
            self._ewma.pop(key, None)

    def reset_all(self) -> None:
        """Clear all stored data."""
        with self._lock:
            self._history.clear()
            self._ewma.clear()
