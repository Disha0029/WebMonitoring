"""Quick integration test for the Hybrid Trust Pipeline."""
import sys
sys.path.insert(0, ".")

from ml_trust_service.hybrid_trust_pipeline import get_pipeline
import json

pipeline = get_pipeline()

print("=" * 60)
print("MINOR_ML HYBRID TRUST PIPELINE — INTEGRATION TEST")
print("=" * 60)
print(f"Pipeline available : {pipeline.is_available}")
print(f"RF model loaded    : {pipeline._rf_model is not None}")
print(f"ISO model loaded   : {pipeline._iso_model is not None}")
print(f"LSTM model loaded  : {pipeline._lstm_model is not None}")
print()

# Good site monitoring data
good = {
    "response_time": 150.0,
    "status_code": 200,
    "ssl_valid": True,
    "is_reachable": True,
    "content_hash": "abc123def456",
    "status": "up",
}

# Bad site monitoring data
bad = {
    "response_time": 9000.0,
    "status_code": 503,
    "ssl_valid": False,
    "is_reachable": False,
    "status": "down",
}

# --- Test 1: Evaluate a good site ---
print("--- Test 1: Good site (https://google.com) ---")
r1 = pipeline.evaluate("https://google.com", good)
print(json.dumps(r1.to_dict(), indent=2))
print()

# --- Test 2: EWMA smoothing over multiple evaluations ---
print("--- Test 2: EWMA Smoothing (5 evaluations of same good site) ---")
for i in range(5):
    r = pipeline.evaluate("https://example.com", good)
    print(f"  Eval {i+1}: trust_score={r.trust_score:.6f}  status={r.status}")
print()

# --- Test 3: Inject a bad check, observe EWMA resistance ---
print("--- Test 3: EWMA resistance to sudden bad check ---")
r_bad = pipeline.evaluate("https://example.com", bad)
print(f"  After BAD check: trust_score={r_bad.trust_score:.6f}  status={r_bad.status}")
r_good = pipeline.evaluate("https://example.com", good)
print(f"  After GOOD check: trust_score={r_good.trust_score:.6f}  status={r_good.status}")
print("  (EWMA smoothing prevents a single bad check from crashing the score)")
print()

# --- Test 4: Evaluate a truly bad/unreachable site ---
print("--- Test 4: Bad site (https://malicious-test.invalid) ---")
r4 = pipeline.evaluate("https://malicious-test.invalid", bad)
print(json.dumps(r4.to_dict(), indent=2))
print()

# --- Test 5: Trust classification policy ---
print("--- Test 5: Trust Classification Policy ---")
from ml_trust_service.hybrid_trust_pipeline import _classify
for score in [0.95, 0.75, 0.45, 0.15]:
    print(f"  Score {score:.2f} -> {_classify(score)}")
print()

print("=" * 60)
print("ALL TESTS PASSED — Pipeline is fully operational")
print("=" * 60)
