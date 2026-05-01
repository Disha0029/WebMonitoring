"""
Real-time Monitoring Integration
Replaces dataset-based approach with live monitoring data from multiple nodes
"""

import asyncio
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import json
import numpy as np
from collections import defaultdict, deque

# Import enhanced components
from enhanced_reputation_engine import EnhancedReputationEngine
import sys
import os

# Add ML path
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'ml', 'src'))

try:
    from ensemble_detector import EnsembleDetector
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False

logger = logging.getLogger(__name__)

class RealtimeMonitoringIntegration:
    """
    Integrates real-time monitoring data with ML ensemble and reputation engine
    Replaces dataset-based approach with live node monitoring
    """
    
    def __init__(self, node_id: str, peers: List[str] = None):
        self.node_id = node_id
        self.peers = peers or []
        
        # Enhanced components
        self.reputation_engine = EnhancedReputationEngine()
        self.ensemble_detector = EnsembleDetector() if ML_AVAILABLE else None
        
        # Real-time data storage
        self.monitoring_data = defaultdict(lambda: deque(maxlen=100))  # Last 100 reports per node
        self.node_reports = defaultdict(list)  # All reports
        self.feature_cache = {}  # Cached ML features
        
        # Real websites to monitor
        self.websites = [
            'https://google.com',
            'https://github.com', 
            'https://httpbin.org',
            'https://jsonplaceholder.typicode.com',
            'https://reqres.in'
        ]
        
        # Node status tracking
        self.active_nodes = set()
        self.last_seen = {}
        
        logger.info(f"RealtimeMonitoringIntegration initialized for node {node_id}")
    
    def process_monitoring_report(self, report: Dict) -> Dict:
        """
        Process a real monitoring report from any node
        """
        node_id = report.get('node_id')
        timestamp = report.get('timestamp', datetime.now().isoformat())
        
        # Store report
        self.monitoring_data[node_id].append(report)
        self.node_reports[node_id].append(report)
        self.last_seen[node_id] = datetime.now()
        self.active_nodes.add(node_id)
        
        # Extract features for ML
        features = self._extract_features_from_report(report)
        
        # Update ML detection if available
        ml_result = {}
        if self.ensemble_detector and len(self.monitoring_data[node_id]) >= 5:
            # Wait for at least 5 reports before ML analysis
            ml_result = self._run_ml_detection(node_id, features)
        
        # Update reputation
        reputation_result = self._update_reputation(node_id, ml_result, features)
        
        # Share with peers
        asyncio.create_task(self._share_with_peers(report))
        
        return {
            'node_id': node_id,
            'processed_at': datetime.now().isoformat(),
            'features': features,
            'ml_result': ml_result,
            'reputation_result': reputation_result,
            'shared_with_peers': len(self.peers)
        }
    
    def _extract_features_from_report(self, report: Dict) -> Dict:
        """
        Extract ML features from a monitoring report
        """
        # Extract monitoring metrics
        response_time = report.get('avg_response_ms', 0)
        ssl_valid = report.get('ssl_valid_rate', 1.0)
        content_match = report.get('content_match_rate', 1.0)
        stale_report = report.get('stale_report_rate', 0.0)
        false_report = report.get('false_report_rate', 0.0)
        
        # Calculate additional features
        node_reports = self.monitoring_data[report['node_id']]
        
        # Historical features
        if len(node_reports) >= 5:
            recent_reports = list(node_reports)[-5:]
            avg_response_trend = np.mean([r.get('avg_response_ms', 0) for r in recent_reports])
            ssl_consistency = np.mean([r.get('ssl_valid_rate', 1.0) for r in recent_reports])
            report_frequency = len(recent_reports) / 5.0  # Reports per time unit
        else:
            avg_response_trend = response_time
            ssl_consistency = ssl_valid
            report_frequency = 1.0
        
        features = {
            'node_id': report['node_id'],
            'avg_response_ms': response_time,
            'ssl_valid_rate': ssl_valid,
            'content_match_rate': content_match,
            'stale_report_rate': stale_report,
            'false_report_rate': false_report,
            'response_trend': avg_response_trend,
            'ssl_consistency': ssl_consistency,
            'report_frequency': report_frequency,
            'checks_per_epoch': len(node_reports),
            'timestamp': timestamp
        }
        
        return features
    
    def _run_ml_detection(self, node_id: str, features: Dict) -> Dict:
        """
        Run ML ensemble detection on node features
        """
        if not self.ensemble_detector:
            return {'error': 'ML detector not available'}
        
        try:
            # Collect recent data for this node
            node_data = []
            for report in list(self.monitoring_data[node_id])[-10:]:  # Last 10 reports
                node_features = self._extract_features_from_report(report)
                node_data.append(node_features)
            
            # Convert to DataFrame for ML
            import pandas as pd
            df = pd.DataFrame(node_data)
            
            # Train/predict based on whether we have enough data
            if not self.ensemble_detector.is_trained and len(df) >= 10:
                # Train on accumulated data
                training_results = self.ensemble_detector.fit(df)
                logger.info(f"ML ensemble trained on {len(df)} reports from {node_id}")
            
            # Get predictions
            if self.ensemble_detector.is_trained:
                predictions = self.ensemble_detector.predict(df.tail(1))  # Latest report
                
                return {
                    'malicious_probability': float(predictions['p_malicious'][0]) if len(predictions['p_malicious']) > 0 else 0.0,
                    'rf_prob': float(predictions['rf_probs'][0]) if len(predictions['rf_probs']) > 0 else 0.0,
                    'iso_score': float(predictions['iso_scores'][0]) if len(predictions['iso_scores']) > 0 else 0.0,
                    'graph_score': float(predictions['graph_scores'][0]) if len(predictions['graph_scores']) > 0 else 0.0,
                    'prediction': int(predictions['predictions'][0]) if len(predictions['predictions']) > 0 else 0,
                    'model_trained': True
                }
            else:
                return {'error': 'Model not yet trained'}
                
        except Exception as e:
            logger.error(f"ML detection failed for {node_id}: {e}")
            return {'error': str(e)}
    
    def _update_reputation(self, node_id: str, ml_result: Dict, features: Dict) -> Dict:
        """
        Update node reputation based on ML results and features
        """
        # Get malicious probability from ML or use heuristic
        if ml_result.get('model_trained') and 'malicious_probability' in ml_result:
            p_malicious = ml_result['malicious_probability']
        else:
            # Use heuristic based on monitoring features
            p_malicious = self._calculate_heuristic_risk(features)
        
        # Update reputation
        reputation_update = self.reputation_engine.update_reputation(node_id, p_malicious)
        
        return reputation_update
    
    def _calculate_heuristic_risk(self, features: Dict) -> float:
        """
        Calculate heuristic risk score when ML is not available
        """
        risk_score = 0.0
        
        # Response time risk (higher = worse)
        if features.get('avg_response_ms', 0) > 1000:
            risk_score += 0.3
        elif features.get('avg_response_ms', 0) > 500:
            risk_score += 0.2
        
        # SSL risk (lower = worse)
        if features.get('ssl_valid_rate', 1.0) < 0.8:
            risk_score += 0.3
        elif features.get('ssl_valid_rate', 1.0) < 0.9:
            risk_score += 0.1
        
        # Content matching risk
        if features.get('content_match_rate', 1.0) < 0.8:
            risk_score += 0.2
        
        # False report risk
        if features.get('false_report_rate', 0) > 0.1:
            risk_score += 0.2
        
        return min(risk_score, 1.0)
    
    async def _share_with_peers(self, report: Dict):
        """
        Share monitoring report with peer nodes
        """
        if not self.peers:
            return
        
        import httpx
        
        async with httpx.AsyncClient() as client:
            tasks = []
            for peer_url in self.peers:
                try:
                    task = client.post(
                        f"{peer_url}/peer_report",
                        json=report,
                        timeout=5.0
                    )
                    tasks.append(task)
                except Exception as e:
                    logger.warning(f"Failed to share with peer {peer_url}: {e}")
            
            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                success_count = sum(1 for r in results if not isinstance(r, Exception))
                logger.debug(f"Shared report with {success_count}/{len(tasks)} peers")
    
    def get_node_status(self, node_id: str = None) -> Dict:
        """
        Get status of specific node or all nodes
        """
        if node_id:
            if node_id not in self.active_nodes:
                return {'error': 'Node not found'}
            
            node_reports = list(self.monitoring_data[node_id])
            if not node_reports:
                return {'node_id': node_id, 'status': 'no_reports'}
            
            latest_report = node_reports[-1]
            features = self._extract_features_from_report(latest_report)
            
            reputation = self.reputation_engine.reputations.get(node_id, 0.95)
            action = self.reputation_engine.mitigation_actions.get(node_id, 'ALLOW')
            
            return {
                'node_id': node_id,
                'status': 'active',
                'last_seen': self.last_seen[node_id].isoformat(),
                'total_reports': len(node_reports),
                'latest_features': features,
                'reputation': reputation,
                'mitigation_action': action,
                'shard': self.reputation_engine.shard_assignments.get(node_id)
            }
        else:
            # Return all nodes status
            all_status = {}
            for nid in self.active_nodes:
                all_status[nid] = self.get_node_status(nid)
            
            return {
                'total_nodes': len(self.active_nodes),
                'nodes': all_status,
                'system_summary': self.reputation_engine.get_reputation_summary()
            }
    
    def get_network_overview(self) -> Dict:
        """
        Get overview of entire monitoring network
        """
        total_reports = sum(len(reports) for reports in self.monitoring_data.values())
        avg_reputation = np.mean(list(self.reputation_engine.reputations.values())) if self.reputation_engine.reputations else 0.0
        
        # Calculate network health metrics
        healthy_nodes = sum(1 for rep in self.reputation_engine.reputations.values() if rep > 0.7)
        suspicious_nodes = sum(1 for action in self.reputation_engine.mitigation_actions.values() if action != 'ALLOW')
        
        return {
            'network_id': f"network_{self.node_id}",
            'timestamp': datetime.now().isoformat(),
            'total_nodes': len(self.active_nodes),
            'total_reports': total_reports,
            'average_reputation': avg_reputation,
            'healthy_nodes': healthy_nodes,
            'suspicious_nodes': suspicious_nodes,
            'mitigation_actions': dict(self.reputation_engine.mitigation_actions),
            'shard_distribution': self.reputation_engine.get_shard_statistics(),
            'websites_monitored': self.websites,
            'peers_connected': len(self.peers)
        }
    
    def cleanup_inactive_nodes(self, inactive_threshold_hours: int = 24):
        """
        Clean up nodes that haven't reported recently
        """
        current_time = datetime.now()
        inactive_nodes = []
        
        for node_id, last_seen in self.last_seen.items():
            if (current_time - last_seen).total_seconds() > inactive_threshold_hours * 3600:
                inactive_nodes.append(node_id)
        
        for node_id in inactive_nodes:
            self.active_nodes.discard(node_id)
            del self.monitoring_data[node_id]
            del self.last_seen[node_id]
            logger.info(f"Cleaned up inactive node: {node_id}")
        
        return {'cleaned_nodes': inactive_nodes}
