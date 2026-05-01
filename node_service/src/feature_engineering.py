"""
Node Behavior Vector Feature Engineering
Extracts node-specific behavioral features from backbone_dataset_10k_final.xlsx
for ML-based reputation scoring.
"""

import os
import sys
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import logging
from datetime import datetime
import joblib

# Add project root to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

logger = logging.getLogger(__name__)

class NodeBehaviorVectorizer:
    """
    Extracts Node Behavior Vectors from the backbone dataset for ML inference.
    """
    
    def __init__(self, dataset_path: str = None):
        """
        Initialize the vectorizer with the backbone dataset.
        
        Args:
            dataset_path: Path to backbone_dataset_10k_final.xlsx
        """
        if dataset_path is None:
            dataset_path = os.path.join(
                os.path.dirname(__file__), '..', '..', 
                'ML_MINOR', 'ML_MINOR', 'backbone_dataset_10k_final.xlsx'
            )
        
        self.dataset_path = dataset_path
        self.df = None
        self.node_features = {}
        self.feature_columns = [
            'avg_rt_error', 'report_consistency', 'peer_agreement_rate',
            'sudden_change_score', 'itt_jitter', 'blocks_mined',
            'orphan_blocks', 'invalid_blocks', 'latency', 'tx_submitted',
            'fraud_attempts', 'gas_price', 'value', 'ssl_accuracy',
            'blocks_per_epoch', 'success_rate', 'orphan_rate',
            'invalid_rate', 'txs_per_block', 'fraud_rate'
        ]
        
        self._load_dataset()
        self._preprocess_features()
        
    def _load_dataset(self):
        """Load and validate the backbone dataset."""
        try:
            self.df = pd.read_excel(self.dataset_path, sheet_name=0)
            logger.info(f"Loaded backbone dataset: {self.df.shape}")
            
            # Ensure required columns exist
            missing_cols = [col for col in self.feature_columns if col not in self.df.columns]
            if missing_cols:
                logger.warning(f"Missing columns: {missing_cols}")
                # Add missing columns with default values
                for col in missing_cols:
                    self.df[col] = 0.0
                    
        except Exception as e:
            logger.error(f"Failed to load dataset: {e}")
            # Create synthetic dataset as fallback
            self._create_synthetic_dataset()
            
    def _create_synthetic_dataset(self):
        """Create synthetic dataset when real data is not available."""
        logger.warning("Creating synthetic dataset as fallback")
        
        num_nodes = 200
        num_epochs = 50
        
        data = []
        for node_id in range(num_nodes):
            for epoch in range(num_epochs):
                # Generate realistic node behavior features
                avg_rt_error = np.random.exponential(0.1)  # Most nodes have low error
                report_consistency = np.random.beta(8, 2)    # Most nodes are consistent
                peer_agreement_rate = np.random.beta(9, 1)  # High agreement with peers
                sudden_change_score = np.random.exponential(0.05)
                itt_jitter = np.random.gamma(2, 0.01)
                blocks_mined = np.random.poisson(5)
                orphan_blocks = np.random.poisson(0.5)
                invalid_blocks = np.random.poisson(0.1)
                latency = np.random.exponential(50)  # ms
                tx_submitted = np.random.poisson(100)
                fraud_attempts = np.random.poisson(2)
                gas_price = np.random.exponential(20)  # Gwei
                value = np.random.exponential(1.0)  # ETH
                ssl_accuracy = np.random.beta(9, 1)  # High SSL accuracy
                blocks_per_epoch = np.random.poisson(1)
                success_rate = np.random.beta(9, 1)
                orphan_rate = orphan_blocks / max(1, blocks_mined + orphan_blocks)
                invalid_rate = invalid_blocks / max(1, blocks_mined + invalid_blocks)
                txs_per_block = tx_submitted / max(1, blocks_mined)
                fraud_rate = fraud_attempts / max(1, tx_submitted)
                
                # Introduce some malicious behavior patterns
                if node_id < 20:  # 20% malicious nodes
                    avg_rt_error *= 3.0
                    report_consistency *= 0.6
                    peer_agreement_rate *= 0.7
                    sudden_change_score *= 2.0
                    fraud_attempts = np.random.poisson(2.0)
                    invalid_blocks = np.random.poisson(0.5)
                    
                data.append({
                    'node_id': node_id,
                    'epoch': epoch,
                    'avg_rt_error': avg_rt_error,
                    'report_consistency': report_consistency,
                    'peer_agreement_rate': peer_agreement_rate,
                    'sudden_change_score': sudden_change_score,
                    'itt_jitter': itt_jitter,
                    'blocks_mined': blocks_mined,
                    'orphan_blocks': orphan_blocks,
                    'invalid_blocks': invalid_blocks,
                    'latency': latency,
                    'tx_submitted': tx_submitted,
                    'fraud_attempts': fraud_attempts,
                    'gas_price': gas_price,
                    'value': value,
                    'ssl_accuracy': ssl_accuracy,
                    'blocks_per_epoch': blocks_per_epoch,
                    'success_rate': success_rate,
                    'orphan_rate': orphan_rate,
                    'invalid_rate': invalid_rate,
                    'txs_per_block': txs_per_block,
                    'fraud_rate': fraud_rate
                })
        
        self.df = pd.DataFrame(data)
        logger.info(f"Created synthetic dataset: {self.df.shape}")
        
    def _preprocess_features(self):
        """Preprocess and clean the features."""
        if self.df is None:
            return
            
        # Fill missing values
        for col in self.feature_columns:
            if col in self.df.columns:
                self.df[col] = pd.to_numeric(self.df[col], errors='coerce').fillna(0.0)
            else:
                self.df[col] = 0.0
                
        # Create derived features
        if 'blocks_mined' in self.df.columns and 'orphan_blocks' in self.df.columns:
            self.df['orphan_rate'] = self.df['orphan_blocks'] / (self.df['blocks_mined'] + 1e-9)
            self.df['invalid_rate'] = self.df['invalid_blocks'] / (self.df['blocks_mined'] + 1e-9)
            
        if 'tx_submitted' in self.df.columns:
            self.df['txs_per_block'] = self.df['tx_submitted'] / (self.df['blocks_mined'] + 1e-9)
            self.df['fraud_rate'] = self.df['fraud_attempts'] / (self.df['tx_submitted'] + 1e-9)
            
        # Add derived features to the list
        derived_features = ['orphan_rate', 'invalid_rate', 'txs_per_block', 'fraud_rate']
        self.feature_columns.extend(derived_features)
        
    def get_node_behavior_vector(self, node_id: int, epoch: Optional[int] = None) -> np.ndarray:
        """
        Get the behavior vector for a specific node.
        
        Args:
            node_id: Node identifier
            epoch: Specific epoch (if None, uses latest)
            
        Returns:
            Node behavior vector
        """
        if self.df is None:
            logger.error("Dataset not loaded")
            return np.zeros(len(self.feature_columns))
            
        # Filter data for the node
        node_data = self.df[self.df['node_id'] == node_id]
        
        if node_data.empty:
            logger.warning(f"No data found for node {node_id}")
            return np.zeros(len(self.feature_columns))
            
        # If epoch specified, use that data
        if epoch is not None:
            epoch_data = node_data[node_data['epoch'] == epoch]
            if not epoch_data.empty:
                features = epoch_data[self.feature_columns].iloc[0].values
            else:
                # Use closest epoch
                closest_epoch = node_data.iloc[node_data['epoch'].sub(epoch).abs().argmin()]
                features = closest_epoch[self.feature_columns].values
        else:
            # Use latest epoch data
            latest_data = node_data.iloc[node_data['epoch'].argmax()]
            features = latest_data[self.feature_columns].values
            
        return features.astype(float)
        
    def get_node_behavior_history(self, node_id: int, window_size: int = 10) -> np.ndarray:
        """
        Get historical behavior vectors for a node.
        
        Args:
            node_id: Node identifier
            window_size: Number of recent epochs to include
            
        Returns:
            Array of behavior vectors (window_size x features)
        """
        if self.df is None:
            return np.zeros((window_size, len(self.feature_columns)))
            
        node_data = self.df[self.df['node_id'] == node_id].sort_values('epoch')
        
        if node_data.empty:
            return np.zeros((window_size, len(self.feature_columns)))
            
        # Get recent epochs
        recent_data = node_data.tail(window_size)
        
        # Pad with zeros if not enough data
        if len(recent_data) < window_size:
            padding = np.zeros((window_size - len(recent_data), len(self.feature_columns)))
            features_array = recent_data[self.feature_columns].values
            return np.vstack([padding, features_array])
        else:
            return recent_data[self.feature_columns].values
            
    def get_all_node_vectors(self, epoch: Optional[int] = None) -> Dict[int, np.ndarray]:
        """
        Get behavior vectors for all nodes.
        
        Args:
            epoch: Specific epoch (if None, uses latest for each node)
            
        Returns:
            Dictionary mapping node_id to behavior vector
        """
        if self.df is None:
            return {}
            
        node_vectors = {}
        unique_nodes = self.df['node_id'].unique()
        
        for node_id in unique_nodes:
            vector = self.get_node_behavior_vector(node_id, epoch)
            node_vectors[int(node_id)] = vector
            
        return node_vectors
        
    def get_feature_statistics(self) -> Dict[str, Dict[str, float]]:
        """
        Get statistics for each feature across all nodes.
        
        Returns:
            Dictionary of feature statistics
        """
        if self.df is None:
            return {}
            
        stats = {}
        for col in self.feature_columns:
            if col in self.df.columns:
                stats[col] = {
                    'mean': float(self.df[col].mean()),
                    'std': float(self.df[col].std()),
                    'min': float(self.df[col].min()),
                    'max': float(self.df[col].max()),
                    'median': float(self.df[col].median())
                }
                
        return stats
        
    def save_scaler(self, scaler_path: str):
        """Save the feature scaler for later use."""
        try:
            from sklearn.preprocessing import StandardScaler
            
            # Fit scaler on all features
            scaler = StandardScaler()
            scaler.fit(self.df[self.feature_columns])
            
            joblib.dump(scaler, scaler_path)
            logger.info(f"Saved scaler to {scaler_path}")
            
        except Exception as e:
            logger.error(f"Failed to save scaler: {e}")
            
    def load_scaler(self, scaler_path: str):
        """Load a pre-trained feature scaler."""
        try:
            scaler = joblib.load(scaler_path)
            logger.info(f"Loaded scaler from {scaler_path}")
            return scaler
        except Exception as e:
            logger.error(f"Failed to load scaler: {e}")
            return None

# Global instance
_vectorizer = None

def get_node_vectorizer() -> NodeBehaviorVectorizer:
    """Get the global node vectorizer instance."""
    global _vectorizer
    if _vectorizer is None:
        _vectorizer = NodeBehaviorVectorizer()
    return _vectorizer

def extract_node_features(node_id: int, epoch: Optional[int] = None) -> np.ndarray:
    """
    Convenience function to extract features for a node.
    
    Args:
        node_id: Node identifier
        epoch: Specific epoch (if None, uses latest)
        
    Returns:
        Node behavior vector
    """
    vectorizer = get_node_vectorizer()
    return vectorizer.get_node_behavior_vector(node_id, epoch)

def extract_all_node_features(epoch: Optional[int] = None) -> Dict[int, np.ndarray]:
    """
    Convenience function to extract features for all nodes.
    
    Args:
        epoch: Specific epoch (if None, uses latest for each node)
        
    Returns:
        Dictionary mapping node_id to behavior vector
    """
    vectorizer = get_node_vectorizer()
    return vectorizer.get_all_node_vectors(epoch)
