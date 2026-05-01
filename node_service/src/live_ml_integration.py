"""
Live ML Integration
Connects real-time monitoring to enhanced ML ensemble for intelligent detection
"""

import asyncio
import logging
import sys
import os
from typing import Dict, List, Optional
from datetime import datetime
import json
import numpy as np
import pandas as pd

# Add ML path
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'ml', 'src'))

try:
    from ensemble_detector import EnsembleDetector
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False

logger = logging.getLogger(__name__)

class LiveMLIntegration:
    """
    Integrates live monitoring data with ML ensemble
    Converts real monitoring reports to ML predictions
    """
    
    def __init__(self, node_id: str):
        self.node_id = node_id
        self.ensemble_detector = EnsembleDetector() if ML_AVAILABLE else None
        self.monitoring_history = []
        self.ml_predictions = []
        self.feature_buffer = []
        
        # ML model status
        self.model_trained = False
        self.min_samples_for_training = 10
        
        logger.info(f"LiveMLIntegration initialized for node {node_id}")
    
    def process_monitoring_result(self, monitoring_result: Dict) -> Dict:
        """
        Process a single monitoring result through ML pipeline
        
        Args:
            monitoring_result: Raw monitoring result from website check
            
        Returns:
            Enhanced result with ML prediction and score
        """
        try:
            # Extract features from monitoring result
            features = self._extract_ml_features(monitoring_result)
            
            # Add to buffer
            self.feature_buffer.append(features)
            self.monitoring_history.append(monitoring_result)
            
            # Keep buffer size manageable
            if len(self.feature_buffer) > 100:
                self.feature_buffer = self.feature_buffer[-50:]
            
            # Get ML prediction
            ml_result = self._get_ml_prediction(features)
            
            # Create enhanced result
            enhanced_result = {
                **monitoring_result,
                'ml_processed': True,
                'ml_features': features,
                'ml_prediction': ml_result.get('prediction', 'unknown'),
                'ml_score': ml_result.get('malicious_probability', 0.0),
                'ml_confidence': ml_result.get('confidence', 0.0),
                'model_trained': self.model_trained,
                'processed_at': datetime.now().isoformat()
            }
            
            # Store prediction
            self.ml_predictions.append(ml_result)
            
            logger.debug(f"ML processed result for {monitoring_result.get('url', 'unknown')}: "
                        f"pred={ml_result.get('prediction', 'unknown')}, "
                        f"score={ml_result.get('malicious_probability', 0.0):.3f}")
            
            return enhanced_result
            
        except Exception as e:
            logger.error(f"Error processing monitoring result: {e}")
            # Return original result with ML error
            return {
                **monitoring_result,
                'ml_processed': False,
                'ml_error': str(e),
                'processed_at': datetime.now().isoformat()
            }
    
    def _extract_ml_features(self, monitoring_result: Dict) -> Dict:
        """
        Extract ML-compatible features from monitoring result
        """
        # Basic monitoring metrics
        response_time = monitoring_result.get('response_time_ms', 0)
        status_code = monitoring_result.get('status_code', 200)
        ssl_valid = monitoring_result.get('ssl_valid', True)
        content_match = monitoring_result.get('content_match', True)
        
        # Derived features
        ssl_valid_rate = 1.0 if ssl_valid else 0.0
        content_match_rate = 1.0 if content_match else 0.0
        
        # Status-based features
        is_error = status_code >= 400
        is_server_error = status_code >= 500
        
        # Response time categories
        response_category = 'fast' if response_time < 200 else 'medium' if response_time < 1000 else 'slow'
        
        # Historical features (if available)
        if len(self.monitoring_history) >= 5:
            recent_times = [r.get('response_time_ms', 0) for r in self.monitoring_history[-5:]]
            avg_response_trend = np.mean(recent_times)
            response_variance = np.var(recent_times) if len(recent_times) > 1 else 0
        else:
            avg_response_trend = response_time
            response_variance = 0
        
        features = {
            'node_id': self.node_id,
            'avg_response_ms': response_time,
            'ssl_valid_rate': ssl_valid_rate,
            'content_match_rate': content_match_rate,
            'stale_report_rate': 0.0,  # Will be calculated at batch level
            'false_report_rate': 0.0,  # Will be calculated at batch level
            'response_category': response_category,
            'is_error': is_error,
            'is_server_error': is_server_error,
            'response_trend': avg_response_trend,
            'response_variance': response_variance,
            'checks_per_epoch': len(self.monitoring_history),
            'timestamp': datetime.now().isoformat()
        }
        
        return features
    
    def _get_ml_prediction(self, features: Dict) -> Dict:
        """
        Get ML prediction from ensemble detector
        """
        if not self.ensemble_detector:
            return {
                'prediction': 'honest',
                'malicious_probability': 0.1,
                'confidence': 0.5,
                'error': 'ML detector not available'
            }
        
        try:
            # Convert features to DataFrame
            df = pd.DataFrame([features]).reset_index(drop=True)

            # Train model if not trained and we have enough data
            if not self.model_trained and len(self.feature_buffer) >= self.min_samples_for_training:
                # Create training DataFrame from buffer
                train_df = pd.DataFrame(self.feature_buffer).reset_index(drop=True)
                
                # Add synthetic labels for unsupervised training
                if 'label' not in train_df.columns:
                    # Use heuristic for initial labels
                    train_df['label'] = train_df.apply(self._heuristic_label, axis=1)
                
                logger.info(f"Training ML ensemble on {len(train_df)} samples...")
                training_results = self.ensemble_detector.fit(train_df)
                self.model_trained = True
                
                logger.info(f"ML ensemble trained successfully")
                logger.info(f"Feature importance: {training_results.get('feature_importance', {})}")
            
            # Get prediction
            if self.model_trained:
                predictions = self.ensemble_detector.predict(df)
                
                if len(predictions['node_ids']) > 0:
                    return {
                        'prediction': 'malicious' if predictions['predictions'][0] == 1 else 'honest',
                        'malicious_probability': float(predictions['p_malicious'][0]) if len(predictions['p_malicious']) > 0 else 0.1,
                        'confidence': max(float(predictions['rf_probs'][0]) if len(predictions['rf_probs']) > 0 else 0.5,
                                      float(predictions['iso_scores'][0]) if len(predictions['iso_scores']) > 0 else 0.5),
                        'rf_prob': float(predictions['rf_probs'][0]) if len(predictions['rf_probs']) > 0 else 0.0,
                        'iso_score': float(predictions['iso_scores'][0]) if len(predictions['iso_scores']) > 0 else 0.0,
                        'graph_score': float(predictions['graph_scores'][0]) if len(predictions['graph_scores']) > 0 else 0.0
                    }
            
            # Fallback to heuristic if model not trained
            return self._heuristic_prediction(features)
            
        except Exception as e:
            logger.error(f"Error getting ML prediction: {e}")
            return {
                'prediction': 'unknown',
                'malicious_probability': 0.5,
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _heuristic_label(self, row: pd.Series) -> int:
        """
        Generate heuristic labels for initial training
        """
        risk_score = 0
        
        # Response time risk
        if row.get('avg_response_ms', 0) > 1000:
            risk_score += 0.3
        elif row.get('avg_response_ms', 0) > 500:
            risk_score += 0.2
        
        # SSL risk
        if row.get('ssl_valid_rate', 1.0) < 0.8:
            risk_score += 0.3
        elif row.get('ssl_valid_rate', 1.0) < 0.9:
            risk_score += 0.1
        
        # Content matching risk
        if row.get('content_match_rate', 1.0) < 0.8:
            risk_score += 0.2
        
        # Error status risk
        if row.get('is_error', False):
            risk_score += 0.4
        
        return 1 if risk_score > 0.5 else 0
    
    def _heuristic_prediction(self, features: Dict) -> Dict:
        """
        Fallback heuristic prediction when ML is not available
        """
        risk_score = 0
        
        # Response time assessment
        response_time = features.get('avg_response_ms', 0)
        if response_time > 2000:
            risk_score += 0.4
        elif response_time > 1000:
            risk_score += 0.2
        elif response_time > 500:
            risk_score += 0.1
        
        # SSL assessment
        ssl_rate = features.get('ssl_valid_rate', 1.0)
        if ssl_rate < 0.5:
            risk_score += 0.4
        elif ssl_rate < 0.8:
            risk_score += 0.2
        
        # Content matching assessment
        content_rate = features.get('content_match_rate', 1.0)
        if content_rate < 0.5:
            risk_score += 0.3
        elif content_rate < 0.8:
            risk_score += 0.1
        
        # Error status assessment
        if features.get('is_error', False):
            risk_score += 0.3
        
        # Normalize to probability
        malicious_probability = min(risk_score, 1.0)
        prediction = 'malicious' if malicious_probability > 0.5 else 'honest'
        confidence = 0.7  # Medium confidence for heuristic
        
        return {
            'prediction': prediction,
            'malicious_probability': malicious_probability,
            'confidence': confidence,
            'method': 'heuristic'
        }
    
    def get_ml_statistics(self) -> Dict:
        """
        Get statistics about ML performance
        """
        if not self.ml_predictions:
            return {'error': 'No predictions yet'}
        
        # Calculate statistics
        total_predictions = len(self.ml_predictions)
        malicious_predictions = sum(1 for p in self.ml_predictions if p.get('prediction') == 'malicious')
        avg_malicious_prob = np.mean([p.get('malicious_probability', 0) for p in self.ml_predictions])
        
        # Recent predictions (last 10)
        recent_predictions = self.ml_predictions[-10:]
        recent_malicious = sum(1 for p in recent_predictions if p.get('prediction') == 'malicious')
        
        return {
            'node_id': self.node_id,
            'total_predictions': total_predictions,
            'malicious_predictions': malicious_predictions,
            'malicious_rate': malicious_predictions / total_predictions if total_predictions > 0 else 0,
            'avg_malicious_probability': float(avg_malicious_prob),
            'recent_malicious_rate': recent_malicious / len(recent_predictions) if recent_predictions else 0,
            'model_trained': self.model_trained,
            'buffer_size': len(self.feature_buffer),
            'monitoring_history_size': len(self.monitoring_history),
            'last_prediction': self.ml_predictions[-1] if self.ml_predictions else None,
            'timestamp': datetime.now().isoformat()
        }
    
    def train_model_manually(self, labeled_data: List[Dict]) -> Dict:
        """
        Manually train the ML model with labeled data
        """
        if not self.ensemble_detector:
            return {'error': 'ML detector not available'}
        
        try:
            df = pd.DataFrame(labeled_data)
            training_results = self.ensemble_detector.fit(df)
            self.model_trained = True
            
            logger.info(f"Manual training completed on {len(df)} samples")
            return training_results
            
        except Exception as e:
            logger.error(f"Manual training failed: {e}")
            return {'error': str(e)}
    
    def reset_model(self):
        """
        Reset the ML model for retraining
        """
        self.model_trained = False
        self.feature_buffer = []
        self.ml_predictions = []
        
        if self.ensemble_detector:
            self.ensemble_detector = EnsembleDetector()
        
        logger.info("ML model reset for retraining")
