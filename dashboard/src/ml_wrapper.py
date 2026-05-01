"""
ML Wrapper for URL-based prediction in Streamlit Dashboard
Provides simple interface to predict website/URL safety using ML models
"""

import sys
import os
import requests
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse
import logging
import numpy as np
from sklearn.preprocessing import StandardScaler
import joblib

# Add ML module to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'ml', 'src'))

from predict import predict_node_malicious, get_classifier

logger = logging.getLogger(__name__)

class URLFeatureExtractor:
    """Extract features from a URL for ML prediction"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.timeout = 10
    
    def extract_features(self, url: str) -> Dict:
        """
        Extract ML features from a URL by performing basic checks
        
        Args:
            url: URL to analyze
            
        Returns:
            Dictionary of features for ML prediction
        """
        features = {
            'avg_response_ms': 0.0,
            'ssl_valid_rate': 0.0,
            'content_match_rate': 0.0,
            'stale_report_rate': 0.0,
            'false_report_rate': 0.0
        }
        
        try:
            # Parse URL
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                raise ValueError("Invalid URL format")
            
            # Measure response time
            start_time = time.time()
            response = self.session.get(url, allow_redirects=True, timeout=10)
            response_time_ms = (time.time() - start_time) * 1000
            features['avg_response_ms'] = response_time_ms
            
            # SSL validation
            if url.startswith('https://'):
                try:
                    # Basic SSL check - if request succeeded, SSL is likely valid
                    features['ssl_valid_rate'] = 1.0 if response.ok else 0.0
                except:
                    features['ssl_valid_rate'] = 0.0
            else:
                features['ssl_valid_rate'] = 0.5  # Neutral for HTTP
            
            # Content match rate (simplified - check if content is accessible)
            if response.ok and len(response.text) > 100:
                features['content_match_rate'] = 0.9  # High if content is accessible
            else:
                features['content_match_rate'] = 0.1
            
            # Stale report rate (simulated - based on response time)
            if response_time_ms > 5000:  # Very slow
                features['stale_report_rate'] = 0.3
            elif response_time_ms > 2000:  # Slow
                features['stale_report_rate'] = 0.1
            else:
                features['stale_report_rate'] = 0.0
            
            # False report rate (simulated - based on status code)
            if response.status_code >= 400:
                features['false_report_rate'] = 0.2
            else:
                features['false_report_rate'] = 0.05
                
        except requests.exceptions.Timeout:
            features['avg_response_ms'] = 10000.0  # Timeout
            features['ssl_valid_rate'] = 0.0
            features['content_match_rate'] = 0.0
            features['stale_report_rate'] = 0.5
            features['false_report_rate'] = 0.3
            
        except requests.exceptions.ConnectionError:
            features['avg_response_ms'] = 10000.0  # Connection error
            features['ssl_valid_rate'] = 0.0
            features['content_match_rate'] = 0.0
            features['stale_report_rate'] = 0.5
            features['false_report_rate'] = 0.3
            
        except Exception as e:
            logger.error(f"Error extracting features for {url}: {e}")
            # Return default/neutral values
            features.update({
                'avg_response_ms': 5000.0,
                'ssl_valid_rate': 0.5,
                'content_match_rate': 0.5,
                'stale_report_rate': 0.1,
                'false_report_rate': 0.1
            })
        
        return features

# Global instances for caching
_feature_extractor = None
_classifier = None
_simple_scaler = None

def get_feature_extractor() -> URLFeatureExtractor:
    """Get or create feature extractor instance"""
    global _feature_extractor
    if _feature_extractor is None:
        _feature_extractor = URLFeatureExtractor()
    return _feature_extractor

def get_simple_scaler():
    """Get or create a simple scaler for our 5 features"""
    global _simple_scaler
    if _simple_scaler is None:
        try:
            # Create a simple scaler with some reasonable default parameters
            # based on typical feature ranges for website monitoring
            _simple_scaler = StandardScaler()
            
            # Fit with sample data representing typical ranges
            sample_data = np.array([
                [200.0, 1.0, 0.9, 0.0, 0.05],    # Good website
                [5000.0, 0.0, 0.1, 0.5, 0.3],   # Bad website  
                [1000.0, 0.5, 0.5, 0.1, 0.1],   # Medium website
                [300.0, 1.0, 0.8, 0.0, 0.02],   # Another good one
                [2000.0, 0.3, 0.3, 0.2, 0.2],   # Another bad one
            ])
            _simple_scaler.fit(sample_data)
            logger.info("Simple scaler created and fitted")
            
        except Exception as e:
            logger.error(f"Failed to create simple scaler: {e}")
            _simple_scaler = None
    return _simple_scaler

def get_ml_classifier():
    """Get or create ML classifier instance"""
    global _classifier
    if _classifier is None:
        try:
            model_path = os.path.join(os.path.dirname(__file__), '..', '..', 'ml', 'models')
            
            # Load the model directly to avoid scaler issues
            model_file = os.path.join(model_path, 'model.pkl')
            features_file = os.path.join(model_path, 'features.pkl')
            
            if os.path.exists(model_file) and os.path.exists(features_file):
                model = joblib.load(model_file)
                feature_columns = joblib.load(features_file)
                
                # Create a simple classifier wrapper
                class SimpleClassifier:
                    def __init__(self, model, feature_columns, scaler):
                        self.model = model
                        self.feature_columns = feature_columns
                        self.scaler = scaler
                    
                    def predict_single(self, features):
                        try:
                            # Prepare features in correct order
                            feature_array = np.array([[features[col] for col in self.feature_columns]])
                            
                            # Scale features
                            scaled_features = self.scaler.transform(feature_array)
                            
                            # Make prediction
                            prediction = self.model.predict(scaled_features)[0]
                            prediction_proba = self.model.predict_proba(scaled_features)[0]
                            
                            result = {
                                'prediction': int(prediction),
                                'prediction_label': 'Malicious' if prediction == 1 else 'Safe',
                                'confidence': float(max(prediction_proba)),
                                'honest_probability': float(prediction_proba[0]),
                                'malicious_probability': float(prediction_proba[1]),
                                'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S')
                            }
                            return result
                            
                        except Exception as e:
                            logger.error(f"Error in simple prediction: {e}")
                            raise
                
                scaler = get_simple_scaler()
                if scaler:
                    _classifier = SimpleClassifier(model, feature_columns, scaler)
                    logger.info(f"Simple ML classifier created with features: {feature_columns}")
                else:
                    _classifier = None
                    
            else:
                logger.warning("Model files not found")
                _classifier = None
                
        except Exception as e:
            logger.error(f"Failed to load ML classifier: {e}")
            _classifier = None
    return _classifier

def predict_url_safety(url: str) -> Dict:
    """
    Predict if a URL is safe/malicious using ML models
    
    Args:
        url: URL to analyze
        
    Returns:
        Prediction result with confidence and features
    """
    try:
        # Extract features from URL
        extractor = get_feature_extractor()
        features = extractor.extract_features(url)
        
        # Get ML classifier
        classifier = get_ml_classifier()
        if classifier is None:
            # Fallback to rule-based prediction if ML model not available
            return rule_based_prediction(features, url)
        
        # Make ML prediction
        prediction_result = classifier.predict_single(features)
        
        # Add URL and original features to result
        prediction_result['url'] = url
        prediction_result['features'] = features  # Keep original features for display
        prediction_result['method'] = 'ml'
        
        return prediction_result
        
    except Exception as e:
        logger.error(f"Error in ML prediction for {url}: {e}")
        # Fallback to rule-based prediction
        return rule_based_prediction(features if 'features' in locals() else {}, url, error=str(e))

def rule_based_prediction(features: Dict, url: str, error: str = None) -> Dict:
    """
    Rule-based prediction as fallback when ML is not available
    
    Args:
        features: Extracted features (may be empty)
        url: URL being analyzed
        error: Any error that occurred
        
    Returns:
        Rule-based prediction result
    """
    # Simple rule-based logic
    risk_score = 0.0
    
    if features:
        # Response time factor
        if features.get('avg_response_ms', 0) > 5000:
            risk_score += 0.3
        elif features.get('avg_response_ms', 0) > 2000:
            risk_score += 0.1
        
        # SSL factor
        if features.get('ssl_valid_rate', 0) < 0.5:
            risk_score += 0.3
        
        # Content factor
        if features.get('content_match_rate', 0) < 0.5:
            risk_score += 0.2
        
        # Error rates
        risk_score += features.get('stale_report_rate', 0) * 0.1
        risk_score += features.get('false_report_rate', 0) * 0.1
    else:
        # Default risk if no features available
        risk_score = 0.3
    
    # Determine prediction
    is_malicious = risk_score > 0.5
    confidence = max(0.5, min(0.95, abs(risk_score - 0.5) * 2))
    
    return {
        'prediction': 1 if is_malicious else 0,
        'prediction_label': 'Malicious' if is_malicious else 'Safe',
        'confidence': confidence,
        'honest_probability': 1 - risk_score if not is_malicious else 0.5,
        'malicious_probability': risk_score if is_malicious else 0.5,
        'url': url,
        'features': features,
        'method': 'rule_based',
        'error': error,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S')
    }

def batch_predict_urls(urls: list) -> list:
    """
    Predict multiple URLs in batch
    
    Args:
        urls: List of URLs to analyze
        
    Returns:
        List of prediction results
    """
    results = []
    for url in urls:
        result = predict_url_safety(url.strip())
        results.append(result)
    return results
