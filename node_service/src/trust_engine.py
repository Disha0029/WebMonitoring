"""
Node Reputation Engine Module
Implements Bayesian Odds Update and EWMA smoothing for node reputation scoring
"""

import asyncio
import logging
import time
import numpy as np
from typing import Dict, List, Optional, Tuple, Callable
from datetime import datetime, timedelta
import json
from collections import defaultdict, deque
import statistics
import signal

# Import ML components
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from ml.src.predict import get_predictor
from node_service.src.feature_engineering import get_node_vectorizer

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Import blockchain bridge
try:
    from .blockchain_bridge import get_blockchain_bridge
except ImportError:
    logger.warning("Blockchain bridge not available - blockchain signals will be disabled")
    get_blockchain_bridge = None


class NodeReputationEngine:
    """
    Engine for calculating and managing node reputation scores using Bayesian updates
    Handles 200 nodes with Triple-Layer ML inputs (Random Forest, Isolation Forest, LSTM)
    """
    
    # Reputation thresholds
    SLASH_THRESHOLD = 0.2
    QUARANTINE_THRESHOLD = 0.5
    
    def __init__(self, ewma_alpha: float = 0.9, min_reputation: float = 0.05, max_reputation: float = 0.95):
        """
        Initialize node reputation engine
        
        Args:
            ewma_alpha: EWMA smoothing factor (0-1, higher = more smoothing)
            min_reputation: Minimum reputation score
            max_reputation: Maximum reputation score
        """
        self.ewma_alpha = ewma_alpha
        self.min_reputation = min_reputation
        self.max_reputation = max_reputation
        
        # Store node reputation data for 200 nodes
        self.node_reputations = defaultdict(lambda: self.max_reputation)  # Start with high reputation
        self.node_ml_scores = defaultdict(list)  # History of ML scores for EWMA
        self.node_last_update = defaultdict(datetime)
        
        # ML components - Triple-Layer inputs
        self.ml_predictor = get_predictor()
        self.feature_vectorizer = get_node_vectorizer()
        
        # Bayesian update parameters
        self.prior_alpha = 2.0  # Prior strength
        self.prior_beta = 8.0   # Prior parameters (Beta distribution)
        
        # Blockchain signal callback
        self.blockchain_signal_callback: Optional[Callable] = None
        
        # Blockchain bridge instance
        self.blockchain_bridge = None
        
        # Expected features from backbone_dataset_10k_final.xlsx
        self.expected_features = [
            'avg_rt_error', 'report_consistency', 'peer_agreement_rate',
            'sudden_change_score', 'itt_jitter', 'blocks_mined',
            'orphan_blocks', 'invalid_blocks', 'latency', 'tx_submitted',
            'fraud_attempts', 'gas_price', 'value', 'ssl_accuracy',
            'blocks_per_epoch', 'success_rate', 'orphan_rate',
            'invalid_rate', 'txs_per_block', 'fraud_rate'
        ]
        
        # Initialize blockchain bridge if available
        self._initialize_blockchain_bridge()
        
        logger.info(f"Node reputation engine initialized: ewma_alpha={ewma_alpha}, min_rep={min_reputation}, max_rep={max_reputation}")
        logger.info(f"Expected features: {self.expected_features}")
    
    def _initialize_blockchain_bridge(self):
        """Initialize blockchain bridge if available"""
        if get_blockchain_bridge is not None:
            try:
                # Create async task to initialize blockchain bridge
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # If loop is running, create task
                    asyncio.create_task(self._async_init_blockchain_bridge())
                else:
                    # If no loop running, run in new loop
                    loop.run_until_complete(self._async_init_blockchain_bridge())
            except Exception as e:
                logger.error(f"Failed to initialize blockchain bridge: {e}")
                self.blockchain_bridge = None
        else:
            logger.info("Blockchain bridge not available - blockchain signals disabled")
            self.blockchain_bridge = None
    
    async def _async_init_blockchain_bridge(self):
        """Async initialization of blockchain bridge"""
        try:
            self.blockchain_bridge = await get_blockchain_bridge()
            logger.info("✅ Blockchain bridge initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize blockchain bridge: {e}")
            self.blockchain_bridge = None
    
    def set_blockchain_signal_callback(self, callback: Callable):
        """
        Set callback function for blockchain signals
        
        Args:
            callback: Function to call when reputation crosses thresholds
        """
        self.blockchain_signal_callback = callback
        logger.info("Blockchain signal callback set")
    
    def _emit_blockchain_signal(self, node_id: str, reputation: float, action: str):
        """
        Emit signal to blockchain client when reputation crosses thresholds
        
        Args:
            node_id: Node identifier
            reputation: Current reputation score
            action: Action type ('SLASH' or 'QUARANTINE')
        """
        if self.blockchain_signal_callback:
            try:
                signal_data = {
                    'node_id': node_id,
                    'reputation': reputation,
                    'action': action,
                    'timestamp': datetime.now().isoformat(),
                    'threshold': self.SLASH_THRESHOLD if action == 'SLASH' else self.QUARANTINE_THRESHOLD
                }
                
                # Use blockchain bridge if available, fallback to callback
                if self.blockchain_bridge:
                    # Bridge will handle blockchain updates asynchronously
                    logger.warning(f"Blockchain bridge signal emitted: {action} for node {node_id} (reputation: {reputation:.4f})")
                    # The bridge callback will be called through the set callback
                    asyncio.create_task(self._async_blockchain_bridge_signal(signal_data))
                else:
                    # Fallback to direct callback
                    asyncio.create_task(self._async_blockchain_signal(signal_data))
                    logger.warning(f"Blockchain signal emitted: {action} for node {node_id} (reputation: {reputation:.4f})")
                
            except Exception as e:
                logger.error(f"Failed to emit blockchain signal for {node_id}: {e}")
        else:
            logger.warning(f"No blockchain signal callback set - {action} for node {node_id} ignored")
    
    async def _async_blockchain_signal(self, signal_data: Dict):
        """Async blockchain signal emission"""
        try:
            if self.blockchain_signal_callback:
                await self.blockchain_signal_callback(signal_data)
        except Exception as e:
            logger.error(f"Async blockchain signal failed: {e}")
    
    def calculate_node_reputation(self, node_id: str, epoch: Optional[int] = None) -> Dict[str, float]:
        """
        Calculate node reputation using Bayesian Odds Update and EWMA smoothing
        
        Args:
            node_id: Node identifier
            epoch: Current epoch (if None, uses latest)
            
        Returns:
            Dictionary with reputation calculation results
        """
        try:
            # Step 1: Extract Node Behavior Vector with expected features
            node_features = self.feature_vectorizer.get_node_behavior_vector(node_id, epoch)
            
            # Validate feature alignment
            self._validate_feature_alignment(node_features)
            
            # Step 2: Get ML prediction from Triple-Layer ensemble
            ml_result = self.ml_predictor.predict_node_malicious(node_features)
            p_malicious = ml_result['ensemble_probability']
            ml_confidence = ml_result.get('confidence', 0.0)
            
            # Step 3: Bayesian Odds Update
            current_reputation = self.node_reputations[node_id]
            
            # Convert reputation to odds (reputation = 1 - p_malicious)
            prior_odds = (current_reputation + 1e-12) / (1.0 - current_reputation + 1e-12)
            
            # ML likelihood odds
            ml_odds = (p_malicious + 1e-12) / (1.0 - p_malicious + 1e-12)
            
            # Posterior odds (Bayesian update): New_Reputation = (Prior_Reputation * ML_Confidence)
            posterior_odds = prior_odds * (1.0 - ml_confidence)  # Use confidence as weight
            
            # Convert back to probability
            posterior_malicious = posterior_odds / (1.0 + posterior_odds)
            new_reputation_raw = 1.0 - posterior_malicious
            
            # Step 4: EWMA Smoothing to prevent instant drops
            if len(self.node_ml_scores[node_id]) > 0:
                # Apply EWMA: new_smoothed = alpha * old + (1-alpha) * new
                smoothed_reputation = (
                    self.ewma_alpha * current_reputation + 
                    (1.0 - self.ewma_alpha) * new_reputation_raw
                )
            else:
                # First update, no smoothing
                smoothed_reputation = new_reputation_raw
            
            # Step 5: Clamp to valid range
            final_reputation = np.clip(smoothed_reputation, self.min_reputation, self.max_reputation)
            
            # Step 6: Check blockchain thresholds
            self._check_threshold_crossing(node_id, current_reputation, final_reputation)
            
            # Step 7: Update stored values
            self.node_reputations[node_id] = final_reputation
            self.node_ml_scores[node_id].append(p_malicious)
            self.node_last_update[node_id] = datetime.now()
            
            # Keep only recent ML scores for EWMA
            if len(self.node_ml_scores[node_id]) > 50:
                self.node_ml_scores[node_id] = self.node_ml_scores[node_id][-50:]
            
            result = {
                'node_id': node_id,
                'previous_reputation': current_reputation,
                'new_reputation': final_reputation,
                'ml_malicious_probability': p_malicious,
                'ml_confidence': ml_confidence,
                'ml_model_scores': {
                    'random_forest': ml_result.get('random_forest', 0.5),
                    'lstm': ml_result.get('lstm', 0.5),
                    'isolation_forest': ml_result.get('isolation_forest', 0.5)
                },
                'epoch': epoch,
                'timestamp': datetime.now().isoformat(),
                'ewma_applied': len(self.node_ml_scores[node_id]) > 1,
                'features_used': list(node_features.keys()) if isinstance(node_features, dict) else 'vector'
            }
            
            logger.info(f"Updated reputation for {node_id}: {current_reputation:.4f} -> {final_reputation:.4f} (p_malicious: {p_malicious:.4f}, confidence: {ml_confidence:.4f})")
            
            return result
            
        except Exception as e:
            logger.error(f"Error calculating reputation for node {node_id}: {e}")
            return {
                'node_id': node_id,
                'error': str(e),
                'reputation': self.node_reputations[node_id]
            }
    
    def _validate_feature_alignment(self, node_features):
        """
        Validate that features align with expected backbone dataset features
        
        Args:
            node_features: Extracted node features
        """
        if isinstance(node_features, dict):
            missing_features = []
            for expected_feature in self.expected_features:
                if expected_feature not in node_features:
                    missing_features.append(expected_feature)
            
            if missing_features:
                logger.warning(f"Missing expected features for node: {missing_features}")
            else:
                logger.debug("All expected features present")
    
    def _check_threshold_crossing(self, node_id: str, old_reputation: float, new_reputation: float):
        """
        Check if reputation crossed blockchain thresholds and emit signals
        
        Args:
            node_id: Node identifier
            old_reputation: Previous reputation score
            new_reputation: New reputation score
        """
        # Check for SLASH threshold crossing (going below)
        if old_reputation >= self.SLASH_THRESHOLD and new_reputation < self.SLASH_THRESHOLD:
            self._emit_blockchain_signal(node_id, new_reputation, 'SLASH')
        
        # Check for QUARANTINE threshold crossing (going below)
        elif old_reputation >= self.QUARANTINE_THRESHOLD and new_reputation < self.QUARANTINE_THRESHOLD:
            self._emit_blockchain_signal(node_id, new_reputation, 'QUARANTINE')
    
    def batch_update_reputations(self, node_ids: List[str], epoch: Optional[int] = None) -> Dict[str, Dict[str, float]]:
        """
        Update reputations for multiple nodes in batch (for 200 nodes)
        
        Args:
            node_ids: List of node identifiers
            epoch: Current epoch
            
        Returns:
            Dictionary mapping node_id to update results
        """
        results = {}
        
        logger.info(f"Starting batch reputation update for {len(node_ids)} nodes")
        
        for node_id in node_ids:
            result = self.calculate_node_reputation(node_id, epoch)
            results[node_id] = result
        
        # Log batch summary
        successful_updates = sum(1 for r in results.values() if 'error' not in r)
        logger.info(f"Batch update completed: {successful_updates}/{len(node_ids)} successful")
        
        return results
    
    def get_node_reputation(self, node_id: str) -> float:
        """
        Get current reputation score for a node
        
        Args:
            node_id: Node identifier
            
        Returns:
            Current reputation score (0-1)
        """
        return self.node_reputations.get(node_id, self.max_reputation)
    
    def calculate_por_score(self, trust_score: float, ml_score: float) -> float:
        """
        Calculate Proof of Reputation (PoR) score using the same formula as blockchain contract
        
        Args:
            trust_score: Trust/reputation score (0-1)
            ml_score: ML confidence score (0-1)
            
        Returns:
            PoR score (0-1)
        """
        # Use the same formula as ProofOfReputation.sol: PoR = 0.4 * monitoring_trust + 0.6 * ML_score
        por_score = 0.4 * trust_score + 0.6 * ml_score
        return por_score
    
    def cleanup_old_data(self):
        """Cleanup old data to prevent memory leaks"""
        try:
            # Clean old ML scores (keep last 100 entries per node)
            cutoff_time = datetime.now() - timedelta(hours=24)
            
            for node_id in list(self.node_ml_scores.keys()):
                # Keep only recent scores
                if len(self.node_ml_scores[node_id]) > 100:
                    self.node_ml_scores[node_id] = self.node_ml_scores[node_id][-100:]
                
                # Clean very old entries
                self.node_last_update[node_id] = max(self.node_last_update[node_id], cutoff_time)
            
            logger.info("Node reputation engine cleanup completed")
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def get_node_trust_info(self, node_id: str) -> Dict:
        """
        Legacy method for backward compatibility - delegates to get_node_reputation_info
        """
        return self.get_node_reputation_info(node_id)
    
    def add_monitoring_report(self, node_id: str, report_data: Dict):
        """
        Add monitoring report and update node reputation
        """
        try:
            # Extract features from report data
            features = self._extract_features_from_report(report_data)
            
            # Calculate ML score
            ml_score = self.ml_predictor.predict_node_reputation(features)
            
            # Update node reputation
            self.calculate_node_reputation(node_id)
            
            logger.info(f"Added monitoring report for node {node_id}, ML score: {ml_score:.4f}")
        except Exception as e:
            logger.error(f"Error adding monitoring report for {node_id}: {e}")
    
    def _extract_features_from_report(self, report_data: Dict) -> Dict:
        """
        Extract node behavior features from monitoring report
        """
        # Map report data to expected features
        features = {}
        
        # Basic monitoring metrics
        features['avg_rt_error'] = report_data.get('avg_response_ms', 100) / 1000.0  # Convert to seconds
        features['report_consistency'] = 1.0 - report_data.get('false_report_rate', 0.0)
        features['peer_agreement_rate'] = report_data.get('content_match_rate', 1.0)
        features['sudden_change_score'] = 0.01  # Default low score
        features['itt_jitter'] = 0.01  # Default low jitter
        
        # Blockchain metrics (defaults for monitoring-only nodes)
        features['blocks_mined'] = 0
        features['orphan_blocks'] = 0
        features['invalid_blocks'] = 0
        features['latency'] = report_data.get('avg_response_ms', 100) / 1000.0
        features['tx_submitted'] = 1  # One monitoring transaction
        features['fraud_attempts'] = 0
        features['gas_price'] = 20  # Default gas price
        features['value'] = 0.001  # Default value
        features['ssl_accuracy'] = report_data.get('ssl_valid_rate', 1.0)
        features['blocks_per_epoch'] = 0
        features['success_rate'] = report_data.get('success_rate', 1.0)
        
        # Derived features
        features['orphan_rate'] = 0.0
        features['invalid_rate'] = 0.0
        features['txs_per_block'] = 1.0
        features['fraud_rate'] = 0.0
        
        return features
    
    def get_node_reputation_info(self, node_id: str) -> Dict:
        """
        Get detailed reputation information for a node
        
        Args:
            node_id: Node identifier
            
        Returns:
            Dictionary with reputation details
        """
        current_reputation = self.get_node_reputation(node_id)
        ml_scores_history = self.node_ml_scores.get(node_id, [])
        
        # Calculate statistics
        if ml_scores_history:
            avg_ml_score = np.mean(ml_scores_history)
            std_ml_score = np.std(ml_scores_history)
            trend = "stable"
            if len(ml_scores_history) >= 10:
                recent_avg = np.mean(ml_scores_history[-5:])
                older_avg = np.mean(ml_scores_history[-10:-5])
                if recent_avg > older_avg + 0.1:
                    trend = "improving"
                elif recent_avg < older_avg - 0.1:
                    trend = "declining"
        else:
            avg_ml_score = 0.5
            std_ml_score = 0.0
            trend = "unknown"
        
        # Determine reputation status
        if current_reputation > 0.8:
            status = "HEALTHY"
        elif current_reputation > 0.5:
            status = "SUSPICIOUS"
        elif current_reputation > 0.2:
            status = "FAULTY"
        else:
            status = "MALICIOUS"
        
        return {
            'node_id': node_id,
            'reputation_score': current_reputation,
            'status': status,
            'ml_score_average': avg_ml_score,
            'ml_score_std': std_ml_score,
            'ml_score_trend': trend,
            'ml_score_count': len(ml_scores_history),
            'last_update': self.node_last_update.get(node_id, datetime.now()).isoformat(),
            'ewma_alpha': self.ewma_alpha,
            'near_slash_threshold': current_reputation < self.SLASH_THRESHOLD + 0.1,
            'near_quarantine_threshold': current_reputation < self.QUARANTINE_THRESHOLD + 0.1
        }
    
    def get_all_node_reputations(self) -> Dict[str, float]:
        """
        Get reputations for all nodes
        
        Returns:
            Dictionary mapping node_id to reputation score
        """
        return dict(self.node_reputations)
    
    def get_shard_reputation_summary(self, node_ids: List[str]) -> Dict:
        """
        Get reputation summary for a shard (group of nodes)
        
        Args:
            node_ids: List of node IDs in the shard
            
        Returns:
            Dictionary with shard reputation statistics
        """
        reputations = [self.get_node_reputation(node_id) for node_id in node_ids]
        
        if not reputations:
            return {
                'avg_reputation': 0.0,
                'min_reputation': 0.0,
                'max_reputation': 0.0,
                'healthy_nodes': 0,
                'suspicious_nodes': 0,
                'faulty_nodes': 0,
                'malicious_nodes': 0,
                'total_nodes': 0,
                'nodes_at_risk': 0
            }
        
        avg_rep = np.mean(reputations)
        min_rep = np.min(reputations)
        max_rep = np.max(reputations)
        
        # Count nodes by status
        healthy = sum(1 for rep in reputations if rep > 0.8)
        suspicious = sum(1 for rep in reputations if 0.5 < rep <= 0.8)
        faulty = sum(1 for rep in reputations if 0.2 < rep <= 0.5)
        malicious = sum(1 for rep in reputations if rep <= 0.2)
        
        # Count nodes near thresholds
        nodes_at_risk = sum(1 for rep in reputations if rep < self.QUARANTINE_THRESHOLD + 0.1)
        
        return {
            'avg_reputation': float(avg_rep),
            'min_reputation': float(min_rep),
            'max_reputation': float(max_rep),
            'healthy_nodes': healthy,
            'suspicious_nodes': suspicious,
            'faulty_nodes': faulty,
            'malicious_nodes': malicious,
            'total_nodes': len(reputations),
            'nodes_at_risk': nodes_at_risk,
            'slash_threshold': self.SLASH_THRESHOLD,
            'quarantine_threshold': self.QUARANTINE_THRESHOLD
        }
    
    def apply_reputation_penalty(self, node_id: str, penalty: float):
        """
        Apply a reputation penalty (e.g., for slashing)
        
        Args:
            node_id: Node identifier
            penalty: Penalty amount (0-1)
        """
        current_rep = self.get_node_reputation(node_id)
        new_rep = max(self.min_reputation, current_rep - penalty)
        self.node_reputations[node_id] = new_rep
        
        logger.info(f"Applied penalty to {node_id}: {current_rep:.4f} -> {new_rep:.4f} (penalty: {penalty:.4f})")
    
    def reset_node_reputation(self, node_id: str):
        """Reset a node's reputation to initial high value"""
        self.node_reputations[node_id] = self.max_reputation
        self.node_ml_scores[node_id] = []
        self.node_last_update[node_id] = datetime.now()
        
        logger.info(f"Reset reputation for {node_id} to {self.max_reputation}")
    
    def get_reputation_distribution(self) -> Dict[str, int]:
        """
        Get distribution of nodes across reputation categories
        
        Returns:
            Dictionary with counts per status category
        """
        all_reputations = list(self.node_reputations.values())
        
        distribution = {
            'HEALTHY': sum(1 for rep in all_reputations if rep > 0.8),
            'SUSPICIOUS': sum(1 for rep in all_reputations if 0.5 < rep <= 0.8),
            'FAULTY': sum(1 for rep in all_reputations if 0.2 < rep <= 0.5),
            'MALICIOUS': sum(1 for rep in all_reputations if rep <= 0.2)
        }
        
        return distribution
    
    def get_nodes_near_thresholds(self) -> Dict[str, List[str]]:
        """
        Get nodes that are near reputation thresholds
        
        Returns:
            Dictionary with threshold categories and node lists
        """
        nodes_near_slash = []
        nodes_near_quarantine = []
        
        for node_id, reputation in self.node_reputations.items():
            if reputation < self.SLASH_THRESHOLD + 0.1:
                nodes_near_slash.append(node_id)
            elif reputation < self.QUARANTINE_THRESHOLD + 0.1:
                nodes_near_quarantine.append(node_id)
        
        return {
            'near_slash': nodes_near_slash,
            'near_quarantine': nodes_near_quarantine
        }


# Global instance
_reputation_engine = None

def get_reputation_engine() -> NodeReputationEngine:
    """Get the global reputation engine instance."""
    global _reputation_engine
    if _reputation_engine is None:
        _reputation_engine = NodeReputationEngine()
    return _reputation_engine

def get_trust_engine() -> NodeReputationEngine:
    """Get the trust engine (compatibility function)."""
    return get_reputation_engine()


# Compatibility alias for existing code
TrustEngine = NodeReputationEngine


if __name__ == "__main__":
    # Test the node reputation engine
    engine = NodeReputationEngine()
    
    # Test with sample node
    test_node_id = "test_node_001"
    result = engine.calculate_node_reputation(test_node_id)
    
    print("Node Reputation Engine Test Results:")
    print(json.dumps(result, indent=2))
    
    # Test batch update
    node_ids = [f"node_{i:03d}" for i in range(1, 11)]
    batch_results = engine.batch_update_reputations(node_ids)
    
    print(f"\nBatch update completed for {len(node_ids)} nodes")
    print(f"Successful updates: {sum(1 for r in batch_results.values() if 'error' not in r)}")
    
    # Test threshold signals
    print(f"\nSlash threshold: {engine.SLASH_THRESHOLD}")
    print(f"Quarantine threshold: {engine.QUARANTINE_THRESHOLD}")
    print(f"Expected features: {engine.expected_features}")