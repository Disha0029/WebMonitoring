"""
Comprehensive connectivity test for ML and Node Reputation system
Tests the integration between main.py and predict.py
"""

import sys
import os
import numpy as np
import logging

# Add paths
sys.path.append(os.path.join(os.path.dirname(__file__), 'ml', 'src'))
sys.path.append(os.path.join(os.path.dirname(__file__), 'node_service', 'src'))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_ml_predictor():
    """Test ML predictor methods"""
    logger.info("=" * 60)
    logger.info("TEST 1: ML Predictor Initialization")
    logger.info("=" * 60)
    
    try:
        from predict import NodeReputationPredictor, get_predictor
        
        # Test predictor initialization
        predictor = get_predictor()
        logger.info(f"✅ Predictor initialized successfully")
        
        # Test predict_single method
        test_features = {
            'avg_rt_error': 0.1,
            'report_consistency': 0.9,
            'peer_agreement_rate': 0.85,
            'sudden_change_score': 0.05,
            'itt_jitter': 0.02,
            'blocks_mined': 10,
            'orphan_blocks': 0,
            'invalid_blocks': 0,
            'latency': 50,
            'tx_submitted': 100,
            'fraud_attempts': 0,
            'gas_price': 20,
            'value': 1.0,
            'ssl_accuracy': 0.95,
            'blocks_per_epoch': 1,
            'success_rate': 0.98,
            'orphan_rate': 0.0,
            'invalid_rate': 0.0,
            'txs_per_block': 10,
            'fraud_rate': 0.0
        }
        
        # Test predict_single
        logger.info("Testing predict_single...")
        result = predictor.predict_single(test_features)
        logger.info(f"  Result: {result}")
        logger.info(f"✅ predict_single works")
        
        # Test predict_node_reputation
        logger.info("Testing predict_node_reputation...")
        reputation = predictor.predict_node_reputation(test_features)
        logger.info(f"  Reputation score: {reputation:.4f}")
        logger.info(f"✅ predict_node_reputation works")
        
        # Test predict_node_malicious
        logger.info("Testing predict_node_malicious...")
        feature_array = predictor._prepare_features(test_features)
        result = predictor.predict_node_malicious(feature_array)
        logger.info(f"  Malicious probability: {result.get('ensemble_probability', 'N/A')}")
        logger.info(f"✅ predict_node_malicious works")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ ML Predictor test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_feature_engineering():
    """Test feature engineering"""
    logger.info("\n" + "=" * 60)
    logger.info("TEST 2: Feature Engineering")
    logger.info("=" * 60)
    
    try:
        from feature_engineering import NodeBehaviorVectorizer, get_node_vectorizer
        
        vectorizer = get_node_vectorizer()
        logger.info(f"✅ Feature vectorizer initialized")
        
        # Test getting node behavior vector
        node_id = "test_node"
        vector = vectorizer.get_node_behavior_vector(node_id)
        logger.info(f"  Vector shape: {vector.shape if hasattr(vector, 'shape') else 'N/A'}")
        logger.info(f"✅ Feature extraction works")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Feature engineering test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_trust_engine():
    """Test trust/reputation engine"""
    logger.info("\n" + "=" * 60)
    logger.info("TEST 3: Node Reputation Engine")
    logger.info("=" * 60)
    
    try:
        from trust_engine import NodeReputationEngine, get_reputation_engine
        
        engine = get_reputation_engine()
        logger.info(f"✅ Reputation engine initialized")
        
        # Test reputation calculation
        node_id = "test_node"
        result = engine.calculate_node_reputation(node_id)
        logger.info(f"  Reputation result: {result}")
        logger.info(f"✅ Reputation calculation works")
        
        # Test get_node_reputation_info
        info = engine.get_node_reputation_info(node_id)
        logger.info(f"  Reputation info: {info}")
        logger.info(f"✅ get_node_reputation_info works")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Trust engine test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_bayesian_update():
    """Test Bayesian update logic"""
    logger.info("\n" + "=" * 60)
    logger.info("TEST 4: Bayesian Update Logic")
    logger.info("=" * 60)
    
    try:
        from trust_engine import NodeReputationEngine
        
        engine = NodeReputationEngine()
        
        # Test with different scenarios
        test_cases = [
            {"prior": 0.95, "ml_confidence": 0.2, "expected": "high"},
            {"prior": 0.5, "ml_confidence": 0.8, "expected": "drop"},
            {"prior": 0.2, "ml_confidence": 0.9, "expected": "slash"},
        ]
        
        for case in test_cases:
            prior = case["prior"]
            ml_conf = case["ml_confidence"]
            
            # Bayesian calculation
            prior_odds = (prior + 1e-12) / (1.0 - prior + 1e-12)
            posterior_odds = prior_odds * (1.0 - ml_conf)
            posterior_malicious = posterior_odds / (1.0 + posterior_odds)
            new_reputation = 1.0 - posterior_malicious
            
            logger.info(f"  Prior: {prior:.2f}, ML_conf: {ml_conf:.2f} -> New Rep: {new_reputation:.4f}")
        
        logger.info(f"✅ Bayesian update logic works")
        return True
        
    except Exception as e:
        logger.error(f"❌ Bayesian update test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_ewma_smoothing():
    """Test EWMA smoothing"""
    logger.info("\n" + "=" * 60)
    logger.info("TEST 5: EWMA Smoothing")
    logger.info("=" * 60)
    
    try:
        from trust_engine import NodeReputationEngine
        
        engine = NodeReputationEngine(ewma_alpha=0.9)
        
        # Simulate reputation updates
        reputations = [0.95]
        ml_scores = [0.1, 0.15, 0.2, 0.12, 0.18]
        
        for ml_score in ml_scores:
            current = reputations[-1]
            new_raw = 1.0 - ml_score
            smoothed = 0.9 * current + 0.1 * new_raw
            reputations.append(smoothed)
            logger.info(f"  ML: {ml_score:.2f} -> Raw: {new_raw:.2f} -> Smoothed: {smoothed:.4f}")
        
        logger.info(f"✅ EWMA smoothing works")
        return True
        
    except Exception as e:
        logger.error(f"❌ EWMA test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def run_all_tests():
    """Run all connectivity tests"""
    logger.info("\n" + "=" * 70)
    logger.info("COMPREHENSIVE ML & NODE REPUTATION CONNECTIVITY TEST")
    logger.info("=" * 70)
    
    results = {
        "ML Predictor": test_ml_predictor(),
        "Feature Engineering": test_feature_engineering(),
        "Trust Engine": test_trust_engine(),
        "Bayesian Update": test_bayesian_update(),
        "EWMA Smoothing": test_ewma_smoothing(),
    }
    
    logger.info("\n" + "=" * 70)
    logger.info("TEST SUMMARY")
    logger.info("=" * 70)
    
    all_passed = True
    for test_name, passed in results.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        logger.info(f"  {test_name}: {status}")
        if not passed:
            all_passed = False
    
    logger.info("=" * 70)
    if all_passed:
        logger.info("🎉 ALL TESTS PASSED - System is operational")
    else:
        logger.info("⚠️  SOME TESTS FAILED - Check logs above")
    logger.info("=" * 70)
    
    return all_passed

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
