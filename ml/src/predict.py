"""
ML Prediction System for Node Reputation
Loads ensemble models (RF, Isolation Forest, LSTM) and processes Node Behavior Vectors
to output malicious probability scores.
"""

import os
import sys
import joblib
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
import logging
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier, IsolationForest

# Add project root to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

logger = logging.getLogger(__name__)

class NodeReputationPredictor:
    """
    Ensemble ML predictor for node reputation scoring.
    """
    
    def __init__(self, models_dir: str = None):
        """
        Initialize the predictor with ensemble models.
        
        Args:
            models_dir: Directory containing the trained models
        """
        if models_dir is None:
            models_dir = os.path.join(
                os.path.dirname(__file__), '..', '..', 
                'ML_MINOR', 'ML_MINOR'
            )
            
        self.models_dir = models_dir
        self.models = {}
        self.scaler = None
        self.feature_columns = [
            'avg_rt_error', 'report_consistency', 'peer_agreement_rate',
            'sudden_change_score', 'itt_jitter', 'blocks_mined',
            'orphan_blocks', 'invalid_blocks', 'latency', 'tx_submitted',
            'fraud_attempts', 'gas_price', 'value', 'ssl_accuracy',
            'blocks_per_epoch', 'success_rate', 'orphan_rate',
            'invalid_rate', 'txs_per_block', 'fraud_rate'
        ]
        
        self._load_models()
        self._load_scaler()
        
    def _load_models(self):
        """Load the ensemble models."""
        model_files = {
            'random_forest': 'rf_backbone.joblib',
            'isolation_forest': 'iso_backbone.joblib',
            'lstm': 'lstm_backbone.joblib'
        }
        
        for model_name, filename in model_files.items():
            model_path = os.path.join(self.models_dir, filename)
            
            if os.path.exists(model_path):
                try:
                    self.models[model_name] = joblib.load(model_path)
                    logger.info(f"Loaded {model_name} from {model_path}")
                except Exception as e:
                    logger.error(f"Failed to load {model_name}: {e}")
                    self.models[model_name] = None
            else:
                logger.warning(f"Model file not found: {model_path}")
                self.models[model_name] = None
                
        # Create dummy models if none loaded
        if not any(self.models.values()):
            self._create_dummy_models()
            
    def _create_dummy_models(self):
        """Create dummy models for demonstration when real models are not available."""
        logger.warning("Creating dummy models for demonstration")
        
        # Random Forest
        self.models['random_forest'] = RandomForestClassifier(
            n_estimators=100, random_state=42
        )
        
        # Create dummy training data
        dummy_X = np.random.rand(1000, len(self.feature_columns))
        dummy_y = np.random.choice([0, 1], 1000, p=[0.8, 0.2])
        self.models['random_forest'].fit(dummy_X, dummy_y)
        
        # Isolation Forest
        self.models['isolation_forest'] = IsolationForest(
            contamination=0.15, random_state=42
        )
        self.models['isolation_forest'].fit(dummy_X)
        
        # LSTM (simplified as a function for demo)
        self.models['lstm'] = self._dummy_lstm_predict
        
    def _dummy_lstm_predict(self, X):
        """Dummy LSTM prediction for demonstration."""
        if isinstance(X, np.ndarray):
            if len(X.shape) == 1:
                X = X.reshape(1, -1)
            # Generate realistic LSTM-like predictions
            base_score = np.mean(X, axis=1) * 0.3  # Weighted by feature values
            noise = np.random.normal(0, 0.1, len(X))
            lstm_prob = 1 / (1 + np.exp(-(base_score + noise)))  # Sigmoid
            return np.clip(lstm_prob, 0.0, 1.0)
        return np.array([0.5])
        
    def _load_scaler(self):
        """Load or create the feature scaler."""
        scaler_path = os.path.join(self.models_dir, 'feature_scaler.joblib')
        
        if os.path.exists(scaler_path):
            try:
                self.scaler = joblib.load(scaler_path)
                logger.info("Loaded feature scaler")
            except Exception as e:
                logger.error(f"Failed to load scaler: {e}")
                self.scaler = StandardScaler()
                self._fit_scaler_on_dummy_data()
        else:
            self.scaler = StandardScaler()
            self._fit_scaler_on_dummy_data()
            
    def _fit_scaler_on_dummy_data(self):
        """Fit scaler on dummy data."""
        dummy_X = np.random.rand(1000, len(self.feature_columns))
        self.scaler.fit(dummy_X)
        logger.info("Created and fitted dummy scaler")
        
    def _validate_features(self, features: np.ndarray) -> np.ndarray:
        """Validate and align features with expected columns."""
        if len(features) != len(self.feature_columns):
            logger.warning(f"Feature mismatch: expected {len(self.feature_columns)}, got {len(features)}")
            
            # Pad or truncate features
            if len(features) < len(self.feature_columns):
                padding = np.zeros(len(self.feature_columns) - len(features))
                features = np.concatenate([features, padding])
            else:
                features = features[:len(self.feature_columns)]
                
        return features
        
    def predict_node_malicious(self, node_features: np.ndarray) -> Dict[str, float]:
        """
        Predict malicious probability for a node using ensemble models.
        
        Args:
            node_features: Node behavior vector
            
        Returns:
            Dictionary with model scores and ensemble probability
        """
        try:
            # Validate features
            features = self._validate_features(node_features)
            
            # Scale features
            if self.scaler is not None:
                features_scaled = self.scaler.transform(features.reshape(1, -1))[0]
            else:
                features_scaled = features
                
            # Get predictions from each model
            model_scores = {}
            
            # Random Forest
            if self.models['random_forest'] is not None:
                if hasattr(self.models['random_forest'], 'predict_proba'):
                    rf_prob = self.models['random_forest'].predict_proba([features_scaled])[0][1]
                    model_scores['random_forest'] = float(rf_prob)
                else:
                    model_scores['random_forest'] = 0.5
            else:
                model_scores['random_forest'] = 0.5
                
            # Isolation Forest
            if self.models['isolation_forest'] is not None:
                if hasattr(self.models['isolation_forest'], 'decision_function'):
                    iso_score = self.models['isolation_forest'].decision_function([features_scaled])[0]
                    # Convert anomaly score to malicious probability
                    iso_prob = 1.0 / (1.0 + np.exp(-iso_score))  # Sigmoid transform
                    model_scores['isolation_forest'] = float(np.clip(iso_prob, 0.0, 1.0))
                else:
                    model_scores['isolation_forest'] = 0.5
            else:
                model_scores['isolation_forest'] = 0.5
                
            # LSTM
            if self.models['lstm'] is not None:
                if callable(self.models['lstm']):
                    lstm_prob = self.models['lstm'](features_scaled)
                    model_scores['lstm'] = float(np.clip(lstm_prob[0], 0.0, 1.0))
                else:
                    model_scores['lstm'] = 0.5
            else:
                model_scores['lstm'] = 0.5
                
            # Ensemble prediction using weighted average
            # RF and LSTM get higher weight as they're supervised/semi-supervised
            weights = {
                'random_forest': 0.4,
                'lstm': 0.4,
                'isolation_forest': 0.2
            }
            
            ensemble_prob = sum(
                model_scores[model] * weight 
                for model, weight in weights.items()
            )
            
            # Ensure probability is in valid range
            ensemble_prob = float(np.clip(ensemble_prob, 0.0, 1.0))
            
            return {
                'ensemble_probability': ensemble_prob,
                'random_forest': model_scores['random_forest'],
                'lstm': model_scores['lstm'],
                'isolation_forest': model_scores['isolation_forest'],
                'confidence': self._calculate_confidence(model_scores)
            }
            
        except Exception as e:
            logger.error(f"Error in prediction: {e}")
            return {
                'ensemble_probability': 0.5,
                'random_forest': 0.5,
                'lstm': 0.5,
                'isolation_forest': 0.5,
                'confidence': 0.0
            }
            
    def _calculate_confidence(self, model_scores: Dict[str, float]) -> float:
        """Calculate prediction confidence based on model agreement."""
        scores = list(model_scores.values())
        if len(scores) < 2:
            return 0.0
            
        # Use inverse of standard deviation as confidence
        std_dev = np.std(scores)
        confidence = 1.0 / (1.0 + std_dev)
        return float(confidence)
        
    def predict_batch(self, node_features_dict: Dict[int, np.ndarray]) -> Dict[int, Dict[str, float]]:
        """
        Predict malicious probability for multiple nodes.
        
        Args:
            node_features_dict: Dictionary mapping node_id to features
            
        Returns:
            Dictionary mapping node_id to prediction results
        """
        results = {}
        
        for node_id, features in node_features_dict.items():
            prediction = self.predict_node_malicious(features)
            results[node_id] = prediction
            
        return results
        
    def get_feature_importance(self) -> Optional[Dict[str, float]]:
        """Get feature importance from Random Forest model."""
        if self.models['random_forest'] is not None:
            if hasattr(self.models['random_forest'], 'feature_importances_'):
                importance_dict = dict(zip(
                    self.feature_columns, 
                    self.models['random_forest'].feature_importances_
                ))
                return importance_dict
        return None
        
    def save_scaler(self, scaler_path: str):
        """Save the current feature scaler."""
        if self.scaler is not None:
            joblib.dump(self.scaler, scaler_path)
            logger.info(f"Saved scaler to {scaler_path}")
    
    def _prepare_features(self, features: Dict[str, float]) -> np.ndarray:
        """
        Convert feature dictionary to numpy array.
        
        Args:
            features: Dictionary of node behavior features
            
        Returns:
            Numpy array of features
        """
        try:
            # Extract features in the correct order
            feature_list = []
            for col in self.feature_columns:
                value = features.get(col, 0.0)
                # Handle NaN or infinite values
                if np.isnan(value) or np.isinf(value):
                    value = 0.0
                feature_list.append(value)
            
            return np.array(feature_list)
        except Exception as e:
            logger.error(f"Error preparing features: {e}")
            # Return zeros as fallback
            return np.zeros(len(self.feature_columns))
    
    def predict_single(self, features: Dict[str, float]) -> Dict[str, float]:
        """
        Predict malicious probability for a single node using feature dictionary.
        
        Args:
            features: Dictionary of node behavior features
            
        Returns:
            Dictionary with prediction results
        """
        try:
            # Convert dict to array
            feature_array = self._prepare_features(features)
            
            # Get prediction
            result = self.predict_node_malicious(feature_array)
            
            return result
        except Exception as e:
            logger.error(f"Error in predict_single: {e}")
            return {
                'malicious_probability': 0.5,
                'prediction': 'unknown',
                'confidence': 0.0
            }
    
    def predict_node_reputation(self, features: Dict[str, float]) -> float:
        """
        Predict node reputation score from features.
        Returns a reputation score between 0 and 1.
        
        Args:
            features: Dictionary of node behavior features
            
        Returns:
            Reputation score (0-1, higher is better)
        """
        try:
            result = self.predict_single(features)
            malicious_prob = result.get('malicious_probability', 0.5)
            
            # Convert malicious probability to reputation score
            # 0 malicious probability = 1.0 reputation (good)
            # 1 malicious probability = 0.0 reputation (bad)
            reputation_score = 1.0 - malicious_prob
            
            return reputation_score
        except Exception as e:
            logger.error(f"Error in predict_node_reputation: {e}")
            return 0.5  # Default neutral score

# Global predictor instance
_predictor = None

def get_predictor() -> NodeReputationPredictor:
    """Get the global predictor instance."""
    global _predictor
    if _predictor is None:
        _predictor = NodeReputationPredictor()
    return _predictor

def predict_node_malicious(node_features: np.ndarray) -> Dict[str, float]:
    """
    Convenience function to predict node malicious probability.
    
    Args:
        node_features: Node behavior vector
        
    Returns:
        Dictionary with prediction results
    """
    predictor = get_predictor()
    return predictor.predict_node_malicious(node_features)

def predict_batch_nodes(node_features_dict: Dict[int, np.ndarray]) -> Dict[int, Dict[str, float]]:
    """
    Convenience function to predict multiple nodes.
    
    Args:
        node_features_dict: Dictionary mapping node_id to features
        
    Returns:
        Dictionary mapping node_id to prediction results
    """
    predictor = get_predictor()
    return predictor.predict_batch(node_features_dict)

def get_classifier():
    """Get the classifier for compatibility with existing code."""
    return get_predictor()
