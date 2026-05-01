"""
Blockchain Bridge Module
Connects Node Reputation Engine to blockchain client for automatic reputation updates
"""

import asyncio
import logging
from typing import Dict, Optional
from datetime import datetime

from .trust_engine import get_reputation_engine
from .blockchain_client import get_blockchain_client

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class BlockchainBridge:
    """
    Bridge between Node Reputation Engine and blockchain client
    Handles automatic blockchain updates when reputation crosses thresholds
    """
    
    def __init__(self, blockchain_config: Optional[Dict] = None):
        """
        Initialize blockchain bridge
        
        Args:
            blockchain_config: Configuration for blockchain client
        """
        self.reputation_engine = get_reputation_engine()
        self.blockchain_client = None
        self.blockchain_config = blockchain_config
        
        # Statistics
        self.total_updates = 0
        self.successful_updates = 0
        self.failed_updates = 0
        
        logger.info("Blockchain bridge initialized")
    
    async def initialize(self):
        """Initialize blockchain connection and set up callbacks"""
        try:
            # Initialize blockchain client
            self.blockchain_client = get_blockchain_client(self.blockchain_config)
            
            # Check blockchain health
            health = self.blockchain_client.health_check()
            if health['status'] != 'healthy':
                logger.error(f"Blockchain not healthy: {health}")
                return False
            
            # Set callback for reputation engine
            self.reputation_engine.set_blockchain_signal_callback(self._handle_reputation_signal)
            
            logger.info("✅ Blockchain bridge initialized successfully")
            logger.info(f"Blockchain contract address: {self.blockchain_client.contract_address}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize blockchain bridge: {e}")
            return False
    
    async def _handle_reputation_signal(self, signal_data: Dict):
        """
        Handle reputation signal from trust engine
        
        Args:
            signal_data: Dictionary with node reputation signal data
        """
        try:
            node_id = signal_data['node_id']
            reputation = signal_data['reputation']
            action = signal_data['action']
            timestamp = signal_data['timestamp']
            
            logger.info(f"Received reputation signal: {action} for node {node_id} (reputation: {reputation:.4f})")
            
            # Get current node data from reputation engine
            node_info = self.reputation_engine.get_node_reputation_info(node_id)
            
            # Calculate monitoring trust (use reputation as proxy for monitoring trust)
            monitoring_trust = reputation
            
            # Get ML confidence from recent scores
            ml_scores_history = self.reputation_engine.node_ml_scores.get(node_id, [])
            ml_confidence = 0.5  # Default confidence
            if ml_scores_history:
                # Use average of recent ML scores as confidence indicator
                recent_scores = ml_scores_history[-5:] if len(ml_scores_history) >= 5 else ml_scores_history
                ml_confidence = 1.0 - sum(recent_scores) / len(recent_scores)  # Invert malicious probability
            
            # Update blockchain based on action
            if action == 'SLASH':
                result = await self._handle_slash_action(node_id, reputation, monitoring_trust, ml_confidence)
            elif action == 'QUARANTINE':
                result = await self._handle_quarantine_action(node_id, reputation, monitoring_trust, ml_confidence)
            else:
                logger.warning(f"Unknown action: {action}")
                return
            
            # Update statistics
            self.total_updates += 1
            if result.get('success', False):
                self.successful_updates += 1
            else:
                self.failed_updates += 1
            
            logger.info(f"Blockchain update completed for {node_id}: {result}")
            
        except Exception as e:
            logger.error(f"Error handling reputation signal: {e}")
            self.failed_updates += 1
    
    async def _handle_slash_action(self, node_id: str, reputation: float, monitoring_trust: float, ml_confidence: float) -> Dict:
        """
        Handle slash action for node
        
        Args:
            node_id: Node identifier
            reputation: Current reputation score
            monitoring_trust: Monitoring trust score
            ml_confidence: ML confidence score
            
        Returns:
            Result dictionary
        """
        try:
            logger.warning(f"Executing SLASH action for node {node_id}")
            
            # Check if node is registered on blockchain
            if not self.blockchain_client.is_node_registered(node_id):
                # Register node first
                register_result = self.blockchain_client.register_node(node_id)
                if not register_result['success']:
                    return {
                        'success': False,
                        'error': f"Failed to register node: {register_result.get('error', 'Unknown error')}"
                    }
                logger.info(f"Registered new node {node_id} for slash action")
            
            # Update reputation on blockchain
            update_result = self.blockchain_client.update_reputation(
                node_id=node_id,
                monitoring_trust=monitoring_trust,
                ml_score=ml_confidence
            )
            
            if update_result['success']:
                logger.info(f"✅ SLASH action completed for node {node_id}")
                return {
                    'success': True,
                    'action': 'SLASH',
                    'node_id': node_id,
                    'reputation': reputation,
                    'tx_hash': update_result.get('tx_hash'),
                    'block_number': update_result.get('block_number')
                }
            else:
                logger.error(f"SLASH action failed for node {node_id}: {update_result.get('error')}")
                return {
                    'success': False,
                    'error': update_result.get('error', 'Unknown blockchain error')
                }
                
        except Exception as e:
            logger.error(f"Error in slash action for {node_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _handle_quarantine_action(self, node_id: str, reputation: float, monitoring_trust: float, ml_confidence: float) -> Dict:
        """
        Handle quarantine action for node
        
        Args:
            node_id: Node identifier
            reputation: Current reputation score
            monitoring_trust: Monitoring trust score
            ml_confidence: ML confidence score
            
        Returns:
            Result dictionary
        """
        try:
            logger.warning(f"Executing QUARANTINE action for node {node_id}")
            
            # Check if node is registered on blockchain
            if not self.blockchain_client.is_node_registered(node_id):
                # Register node first
                register_result = self.blockchain_client.register_node(node_id)
                if not register_result['success']:
                    return {
                        'success': False,
                        'error': f"Failed to register node: {register_result.get('error', 'Unknown error')}"
                    }
                logger.info(f"Registered new node {node_id} for quarantine action")
            
            # Update reputation on blockchain
            update_result = self.blockchain_client.update_reputation(
                node_id=node_id,
                monitoring_trust=monitoring_trust,
                ml_score=ml_confidence
            )
            
            if update_result['success']:
                logger.info(f"✅ QUARANTINE action completed for node {node_id}")
                return {
                    'success': True,
                    'action': 'QUARANTINE',
                    'node_id': node_id,
                    'reputation': reputation,
                    'tx_hash': update_result.get('tx_hash'),
                    'block_number': update_result.get('block_number')
                }
            else:
                logger.error(f"QUARANTINE action failed for node {node_id}: {update_result.get('error')}")
                return {
                    'success': False,
                    'error': update_result.get('error', 'Unknown blockchain error')
                }
                
        except Exception as e:
            logger.error(f"Error in quarantine action for {node_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def update_node_reputation_on_blockchain(self, node_id: str) -> Dict:
        """
        Manually update node reputation on blockchain
        
        Args:
            node_id: Node identifier
            
        Returns:
            Result dictionary
        """
        try:
            # Get current reputation data
            node_info = self.reputation_engine.get_node_reputation_info(node_id)
            reputation = node_info['reputation_score']
            
            # Calculate monitoring trust and ML confidence
            monitoring_trust = reputation
            ml_scores_history = self.reputation_engine.node_ml_scores.get(node_id, [])
            ml_confidence = 0.5  # Default confidence
            if ml_scores_history:
                recent_scores = ml_scores_history[-5:] if len(ml_scores_history) >= 5 else ml_scores_history
                ml_confidence = 1.0 - sum(recent_scores) / len(recent_scores)
            
            # Update blockchain
            result = self.blockchain_client.update_reputation(
                node_id=node_id,
                monitoring_trust=monitoring_trust,
                ml_score=ml_confidence
            )
            
            if result['success']:
                logger.info(f"Manual blockchain update completed for {node_id}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error in manual blockchain update for {node_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_statistics(self) -> Dict:
        """
        Get bridge statistics
        
        Returns:
            Statistics dictionary
        """
        return {
            'total_updates': self.total_updates,
            'successful_updates': self.successful_updates,
            'failed_updates': self.failed_updates,
            'success_rate': (self.successful_updates / self.total_updates * 100) if self.total_updates > 0 else 0,
            'blockchain_connected': self.blockchain_client is not None and self.blockchain_client.is_blockchain_available() if self.blockchain_client else False
        }
    
    async def sync_all_nodes_to_blockchain(self, node_ids: list) -> Dict:
        """
        Sync all node reputations to blockchain
        
        Args:
            node_ids: List of node IDs to sync
            
        Returns:
            Sync results
        """
        try:
            logger.info(f"Starting blockchain sync for {len(node_ids)} nodes")
            
            results = {
                'total_nodes': len(node_ids),
                'successful_syncs': 0,
                'failed_syncs': 0,
                'sync_results': {}
            }
            
            for node_id in node_ids:
                try:
                    # Get current reputation
                    reputation = self.reputation_engine.get_node_reputation(node_id)
                    
                    # Check if registered
                    if not self.blockchain_client.is_node_registered(node_id):
                        register_result = self.blockchain_client.register_node(node_id)
                        if not register_result['success']:
                            results['sync_results'][node_id] = {
                                'success': False,
                                'error': f"Registration failed: {register_result.get('error')}"
                            }
                            results['failed_syncs'] += 1
                            continue
                    
                    # Update reputation
                    update_result = await self.update_node_reputation_on_blockchain(node_id)
                    results['sync_results'][node_id] = update_result
                    
                    if update_result.get('success', False):
                        results['successful_syncs'] += 1
                    else:
                        results['failed_syncs'] += 1
                
                except Exception as e:
                    logger.error(f"Error syncing node {node_id}: {e}")
                    results['sync_results'][node_id] = {
                        'success': False,
                        'error': str(e)
                    }
                    results['failed_syncs'] += 1
            
            logger.info(f"Blockchain sync completed: {results['successful_syncs']}/{results['total_nodes']} successful")
            return results
            
        except Exception as e:
            logger.error(f"Error in blockchain sync: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# Global bridge instance
_blockchain_bridge = None

async def get_blockchain_bridge(blockchain_config: Optional[Dict] = None) -> BlockchainBridge:
    """
    Get or create blockchain bridge instance
    
    Args:
        blockchain_config: Configuration for blockchain client
        
    Returns:
        Blockchain bridge instance
    """
    global _blockchain_bridge
    
    if _blockchain_bridge is None:
        _blockchain_bridge = BlockchainBridge(blockchain_config)
        await _blockchain_bridge.initialize()
    
    return _blockchain_bridge


if __name__ == "__main__":
    # Test blockchain bridge
    import asyncio
    
    async def test_bridge():
        try:
            bridge = await get_blockchain_bridge()
            
            # Test statistics
            stats = bridge.get_statistics()
            print("Bridge Statistics:")
            print(f"  Total updates: {stats['total_updates']}")
            print(f"  Successful: {stats['successful_updates']}")
            print(f"  Failed: {stats['failed_updates']}")
            print(f"  Success rate: {stats['success_rate']:.1f}%")
            print(f"  Blockchain connected: {stats['blockchain_connected']}")
            
            # Test manual update
            test_node_id = "test_node_001"
            result = await bridge.update_node_reputation_on_blockchain(test_node_id)
            print(f"\nManual update result for {test_node_id}: {result}")
            
        except Exception as e:
            print(f"Test failed: {e}")
    
    asyncio.run(test_bridge())
