"""
Enhanced Reputation Engine with Bayesian Odds Update + EWMA Smoothing
Implements dynamic reputation management for malicious node detection
"""

import numpy as np
import pandas as pd
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import logging
from collections import defaultdict, deque
import asyncio

logger = logging.getLogger(__name__)

class EnhancedReputationEngine:
    """
    Advanced reputation engine with:
    - Bayesian odds update for reputation calculation
    - EWMA smoothing for stability
    - Dynamic threshold adaptation
    - Reputation-based shard assignment
    - Mitigation policy enforcement
    """
    
    def __init__(self, 
                 ewma_alpha: float = 0.9,
                 initial_reputation: float = 0.95,
                 min_reputation: float = 0.0,
                 max_reputation: float = 1.0,
                 decay_rate: float = 0.95):
        
        self.ewma_alpha = ewma_alpha
        self.initial_reputation = initial_reputation
        self.min_reputation = min_reputation
        self.max_reputation = max_reputation
        self.decay_rate = decay_rate
        
        # Reputation storage
        self.reputations: Dict[str, float] = {}
        self.reputation_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self.last_update: Dict[str, datetime] = {}
        
        # Mitigation thresholds
        self.warn_threshold = 0.6
        self.quarantine_threshold = 0.85
        self.slash_threshold = 0.95
        
        # Mitigation actions
        self.mitigation_actions: Dict[str, str] = {}
        self.mitigation_history: List[Dict] = []
        
        # Shard assignments
        self.shard_assignments: Dict[str, int] = {}
        self.num_shards = 4
        
        logger.info("EnhancedReputationEngine initialized")
    
    def initialize_node(self, node_id: str, reputation: Optional[float] = None):
        """Initialize a new node with reputation"""
        if node_id not in self.reputations:
            self.reputations[node_id] = reputation or self.initial_reputation
            self.reputation_history[node_id].append(self.reputations[node_id])
            self.last_update[node_id] = datetime.now()
            logger.info(f"Node {node_id} initialized with reputation {self.reputations[node_id]:.3f}")
    
    def bayesian_odds_update(self, node_id: str, p_malicious: float) -> float:
        """
        Update reputation using Bayesian odds update
        
        Formula:
        odds_posterior = odds_prior * likelihood_ratio
        where:
        - odds_prior = (1 - reputation) / reputation
        - likelihood_ratio = p_malicious / (1 - p_malicious)
        - reputation_new = 1 / (1 + odds_posterior)
        """
        if node_id not in self.reputations:
            self.initialize_node(node_id)
        
        current_reputation = self.reputations[node_id]
        
        # Calculate prior odds (malicious vs honest)
        odds_prior = (1.0 - current_reputation) / (current_reputation + 1e-12)
        
        # Calculate likelihood ratio from ML prediction
        likelihood_ratio = p_malicious / (1.0 - p_malicious + 1e-12)
        
        # Update odds
        odds_posterior = odds_prior * likelihood_ratio
        
        # Convert back to reputation
        posterior_malicious = odds_posterior / (1.0 + odds_posterior)
        new_reputation = 1.0 - posterior_malicious
        
        # Clamp to valid range
        new_reputation = np.clip(new_reputation, self.min_reputation, self.max_reputation)
        
        return new_reputation
    
    def ewma_smoothing(self, node_id: str, new_reputation: float) -> float:
        """
        Apply EWMA smoothing to reputation updates
        
        Formula:
        reputation_smoothed = alpha * old_reputation + (1 - alpha) * new_reputation
        """
        if node_id not in self.reputations:
            return new_reputation
        
        old_reputation = self.reputations[node_id]
        smoothed_reputation = (self.ewma_alpha * old_reputation + 
                              (1 - self.ewma_alpha) * new_reputation)
        
        return np.clip(smoothed_reputation, self.min_reputation, self.max_reputation)
    
    def update_reputation(self, node_id: str, p_malicious: float, 
                        apply_mitigation: bool = True) -> Dict:
        """
        Update node reputation with Bayesian update + EWMA smoothing
        
        Args:
            node_id: Node identifier
            p_malicious: Probability of being malicious (from ML ensemble)
            apply_mitigation: Whether to apply mitigation policies
        
        Returns:
            Dict with update results
        """
        logger.debug(f"Updating reputation for {node_id} with p_malicious={p_malicious:.3f}")
        
        # Initialize node if needed
        if node_id not in self.reputations:
            self.initialize_node(node_id)
        
        # Bayesian odds update
        bayesian_reputation = self.bayesian_odds_update(node_id, p_malicious)
        
        # EWMA smoothing
        final_reputation = self.ewma_smoothing(node_id, bayesian_reputation)
        
        # Update storage
        old_reputation = self.reputations[node_id]
        self.reputations[node_id] = final_reputation
        self.reputation_history[node_id].append(final_reputation)
        self.last_update[node_id] = datetime.now()
        
        # Apply mitigation policies
        action = "ALLOW"
        if apply_mitigation:
            action = self.apply_mitigation_policy(node_id, p_malicious, final_reputation)
        
        result = {
            'node_id': node_id,
            'old_reputation': old_reputation,
            'bayesian_reputation': bayesian_reputation,
            'final_reputation': final_reputation,
            'p_malicious': p_malicious,
            'mitigation_action': action,
            'timestamp': datetime.now().isoformat()
        }
        
        logger.info(f"Reputation updated for {node_id}: {old_reputation:.3f} -> {final_reputation:.3f} ({action})")
        
        return result
    
    def apply_mitigation_policy(self, node_id: str, p_malicious: float, reputation: float) -> str:
        """
        Apply mitigation policies based on ML probability and reputation
        
        Policies:
        - SLASH: p_malicious >= 0.95 OR reputation < 0.05
        - QUARANTINE: p_malicious >= 0.85 OR reputation < 0.2
        - WARN: p_malicious >= 0.6 OR reputation < 0.4
        - ALLOW: otherwise
        """
        old_action = self.mitigation_actions.get(node_id, "ALLOW")
        
        if p_malicious >= self.slash_threshold or reputation < 0.05:
            action = "SLASH"
            # Apply penalty
            self.reputations[node_id] = max(0.0, reputation - 0.5)
        elif p_malicious >= self.quarantine_threshold or reputation < 0.2:
            action = "QUARANTINE"
            # Apply penalty
            self.reputations[node_id] = max(0.1, reputation - 0.2)
        elif p_malicious >= self.warn_threshold or reputation < 0.4:
            action = "WARN"
            # Apply minor penalty
            self.reputations[node_id] = max(0.3, reputation - 0.1)
        else:
            action = "ALLOW"
        
        # Record action change
        if old_action != action:
            self.mitigation_actions[node_id] = action
            self.mitigation_history.append({
                'node_id': node_id,
                'old_action': old_action,
                'new_action': action,
                'p_malicious': p_malicious,
                'reputation': reputation,
                'timestamp': datetime.now().isoformat()
            })
            logger.info(f"Mitigation action for {node_id}: {old_action} -> {action}")
        
        return action
    
    def assign_shards(self, num_shards: int = None) -> Dict[str, int]:
        """
        Assign nodes to shards based on reputation (reputation-driven assignment)
        
        Strategy: Sort nodes by reputation and distribute round-robin
        High reputation nodes get early positions in shards (leadership advantage)
        """
        if num_shards:
            self.num_shards = num_shards
        
        # Sort nodes by reputation (descending)
        sorted_nodes = sorted(self.reputations.items(), key=lambda x: x[1], reverse=True)
        
        # Assign round-robin to shards
        new_assignments = {}
        for i, (node_id, reputation) in enumerate(sorted_nodes):
            shard_id = i % self.num_shards
            new_assignments[node_id] = shard_id
        
        # Update assignments
        old_assignments = self.shard_assignments.copy()
        self.shard_assignments = new_assignments
        
        # Log changes
        changes = []
        for node_id, new_shard in new_assignments.items():
            if node_id in old_assignments and old_assignments[node_id] != new_shard:
                changes.append(f"{node_id}: {old_assignments[node_id]} -> {new_shard}")
        
        if changes:
            logger.info(f"Shard reconfiguration: {len(changes)} nodes moved")
            for change in changes[:5]:  # Log first 5 changes
                logger.debug(f"  {change}")
        
        return new_assignments
    
    def get_shard_statistics(self) -> Dict:
        """Calculate statistics for each shard"""
        shard_stats = {}
        
        for shard_id in range(self.num_shards):
            shard_nodes = [node for node, shard in self.shard_assignments.items() 
                          if shard == shard_id]
            
            if shard_nodes:
                shard_reputations = [self.reputations[node] for node in shard_nodes]
                shard_stats[shard_id] = {
                    'node_count': len(shard_nodes),
                    'avg_reputation': np.mean(shard_reputations),
                    'min_reputation': np.min(shard_reputations),
                    'max_reputation': np.max(shard_reputations),
                    'nodes': shard_nodes,
                    'leader': max(shard_nodes, key=lambda n: self.reputations[n])
                }
            else:
                shard_stats[shard_id] = {
                    'node_count': 0,
                    'avg_reputation': 0.0,
                    'min_reputation': 0.0,
                    'max_reputation': 0.0,
                    'nodes': [],
                    'leader': None
                }
        
        return shard_stats
    
    def batch_update_reputations(self, predictions: Dict[str, float]) -> List[Dict]:
        """Update reputations for multiple nodes"""
        results = []
        
        for node_id, p_malicious in predictions.items():
            result = self.update_reputation(node_id, p_malicious)
            results.append(result)
        
        # Reassign shards after batch update
        self.assign_shards()
        
        logger.info(f"Batch update completed: {len(results)} nodes updated")
        return results
    
    def get_reputation_summary(self) -> Dict:
        """Get comprehensive reputation summary"""
        if not self.reputations:
            return {'total_nodes': 0}
        
        reputations = list(self.reputations.values())
        
        # Mitigation statistics
        action_counts = defaultdict(int)
        for action in self.mitigation_actions.values():
            action_counts[action] += 1
        
        summary = {
            'total_nodes': len(self.reputations),
            'avg_reputation': np.mean(reputations),
            'min_reputation': np.min(reputations),
            'max_reputation': np.max(reputations),
            'std_reputation': np.std(reputations),
            'mitigation_actions': dict(action_counts),
            'shard_count': self.num_shards,
            'shard_statistics': self.get_shard_statistics(),
            'last_update': datetime.now().isoformat()
        }
        
        return summary
    
    def get_node_history(self, node_id: str, limit: int = 50) -> Dict:
        """Get reputation history for a specific node"""
        if node_id not in self.reputations:
            return {'error': 'Node not found'}
        
        history = list(self.reputation_history[node_id])
        if limit:
            history = history[-limit:]
        
        return {
            'node_id': node_id,
            'current_reputation': self.reputations[node_id],
            'mitigation_action': self.mitigation_actions.get(node_id, 'ALLOW'),
            'shard_assignment': self.shard_assignments.get(node_id),
            'history': history,
            'last_update': self.last_update[node_id].isoformat()
        }
    
    def get_top_nodes(self, n: int = 10) -> List[Dict]:
        """Get top n nodes by reputation"""
        sorted_nodes = sorted(self.reputations.items(), key=lambda x: x[1], reverse=True)
        
        return [
            {
                'node_id': node_id,
                'reputation': reputation,
                'shard': self.shard_assignments.get(node_id),
                'action': self.mitigation_actions.get(node_id, 'ALLOW')
            }
            for node_id, reputation in sorted_nodes[:n]
        ]
