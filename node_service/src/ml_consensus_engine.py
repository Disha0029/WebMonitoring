#!/usr/bin/env python3
"""
ml_consensus_engine.py

REAL-TIME ML CONSENSUS ENGINE FOR DECENTRALIZED MONITORING
Integrates your sophisticated ML pipeline with live node data

Features:
- Real-time feature extraction from monitoring reports
- ML ensemble (RF + IsolationForest + Graph) 
- Bayesian reputation with EWMA smoothing
- Distributed voting across nodes
- Dynamic shard reconfiguration
- Mitigation policies (WARN/QUARANTINE/SLASH)
"""

import os
import json
import math
import warnings
from collections import defaultdict
from typing import Dict, List, Tuple, Optional
import numpy as np
import pandas as pd
import networkx as nx
from sklearn.ensemble import RandomForestClassifier, IsolationForest, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import precision_recall_fscore_support, accuracy_score, roc_auc_score
import logging

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)

logger = logging.getLogger(__name__)

class MLConsensusEngine:
    """
    Real-time ML consensus engine for decentralized monitoring
    """
    
    def __init__(self, node_id: str, alpha: float = 0.9, iso_contamination: float = 0.15):
        self.node_id = node_id
        self.alpha = alpha  # EWMA smoothing
        self.iso_contamination = iso_contamination
        
        # ML Models (Ensemble)
        self.rf_model = None
        self.iso_model = None
        self.meta_model = None
        self.scaler = StandardScaler()
        self.models_loaded = False
        self.is_trained = False
        
        # Feature columns from trained ensemble (13 features from dataset)
        self.feature_cols = []
        
        # Try to load trained models
        self.load_ensemble_models()
        
        # Reputation tracking
        self.reputation = {}  # node_id -> reputation_score
        self.rep_history = defaultdict(list)  # node_id -> [rep_history]
        
        # Graph for network analysis
        self.graph = nx.DiGraph()
        
        # Mitigation thresholds
        self.WARN_T = 0.6
        self.QUARANTINE_T = 0.85
        self.SLASH_T = 0.95
        
        # Consensus tracking
        self.consensus_votes = defaultdict(list)  # epoch_id -> [votes]
        self.consensus_decisions = {}  # epoch_id -> consensus_decision
        
        logger.info(f"MLConsensusEngine initialized for node {node_id}")
    
    def load_ensemble_models(self):
        """Load the trained ensemble models from ML pipeline"""
        try:
            import joblib
            
            # Path to trained models
            model_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'ml', 'models')
            
            # Load individual models from ML pipeline
            self.rf_model = joblib.load(os.path.join(model_path, 'rf_model.pkl'))
            self.iso_model = joblib.load(os.path.join(model_path, 'iso_model.pkl'))
            self.meta_model = joblib.load(os.path.join(model_path, 'gb_meta_model.pkl'))
            self.scaler = joblib.load(os.path.join(model_path, 'scaler.pkl'))
            
            # Load feature columns
            with open(os.path.join(model_path, 'feature_cols.json'), 'r') as f:
                self.feature_cols = json.load(f)
            
            self.models_loaded = True
            self.is_trained = True
            
            logger.info(f"✅ Loaded trained ensemble models from {model_path}")
            logger.info(f"Models: Random Forest, Isolation Forest, Gradient Boosting Meta-Learner")
            logger.info(f"Features: {len(self.feature_cols)} features loaded")
            
        except Exception as e:
            logger.warning(f"⚠️ Could not load trained ensemble models: {e}")
            logger.info("Will fall back to majority voting consensus")
            self.models_loaded = False
            self.is_trained = False
    
    def extract_features_from_reports(self, reports: List[Dict]) -> pd.DataFrame:
        """
        Extract ML features from monitoring reports (13 features from dataset)
        
        Args:
            reports: List of monitoring reports from peers
            
        Returns:
            DataFrame with features for ML processing
        """
        if not reports:
            return pd.DataFrame()
        
        # Group reports by node_address
        node_data = defaultdict(list)
        for report in reports:
            node_id = report.get("node_address", "unknown")
            node_data[node_id].append(report)
        
        # Calculate peer statistics for peer agreement
        all_response_times = [r.get("avg_response_ms", 0) for r in reports if r.get("avg_response_ms")]
        all_ssl_valid = [r.get("is_reachable", True) for r in reports]
        all_statuses = [r.get("status", "up") for r in reports]
        median_response = np.median(all_response_times) if all_response_times else 0
        majority_status = max(set(all_statuses), key=all_statuses.count) if all_statuses else "up"
        
        # Extract features per node
        features = []
        for node_id, node_reports in node_data.items():
            if not node_reports:
                continue
                
            # Basic metrics
            response_times = [r.get("avg_response_ms", 0) for r in node_reports if r.get("avg_response_ms")]
            ssl_valid = [r.get("is_reachable", True) for r in node_reports]
            statuses = [r.get("status", "up") for r in node_reports]
            
            # Calculate 13 features from dataset
            accuracy = sum(1 for s in statuses if s == majority_status) / len(statuses) if statuses else 1.0
            false_positive_rate = sum(1 for s in statuses if s == "down" and majority_status == "up") / len(statuses) if statuses else 0.0
            false_negative_rate = sum(1 for s in statuses if s == "up" and majority_status == "down") / len(statuses) if statuses else 0.0
            
            # Response time features
            if response_times:
                avg_rt_error = np.mean([abs(rt - median_response) for rt in response_times])
                max_rt_error = max([abs(rt - median_response) for rt in response_times])
            else:
                avg_rt_error = 0.0
                max_rt_error = 0.0
            
            # Peer agreement rate
            peer_agreement_rate = accuracy  # Same as accuracy in this context
            
            # Historical accuracy (use recent reports)
            if len(node_reports) >= 5:
                recent_reports = node_reports[-5:]
                historical_accuracy = sum(1 for r in recent_reports if r.get("status", "up") == majority_status) / len(recent_reports)
            else:
                historical_accuracy = accuracy
            
            # Accuracy standard deviation (simulated from status consistency)
            accuracy_std_dev = np.std([1 if s == majority_status else 0 for s in statuses]) if len(statuses) > 1 else 0.0
            
            # Report consistency (how consistent are response times)
            if len(response_times) > 1:
                rt_consistency = 1.0 - (np.std(response_times) / (np.mean(response_times) + 1e-9))
                rt_consistency = max(0, min(1, rt_consistency))
            else:
                rt_consistency = 1.0
            
            # Sudden change score (compare recent to historical)
            if len(response_times) >= 3:
                recent_avg = np.mean(response_times[-3:])
                historical_avg = np.mean(response_times[:-3]) if len(response_times) > 3 else recent_avg
                sudden_change_score = abs(recent_avg - historical_avg) / (historical_avg + 1e-9)
                sudden_change_score = min(1.0, sudden_change_score)
            else:
                sudden_change_score = 0.0
            
            # SSL accuracy
            ssl_accuracy = sum(ssl_valid) / len(ssl_valid) if ssl_valid else 1.0
            
            # Uptime deviation (how much does this node report different status)
            uptime_deviation = 1.0 - accuracy  # Deviation from majority
            
            # Response time consistency
            rt_consistency = rt_consistency
            
            feature_row = {
                "node_id": node_id,
                "accuracy": accuracy,
                "false_positive_rate": false_positive_rate,
                "false_negative_rate": false_negative_rate,
                "avg_rt_error": avg_rt_error,
                "max_rt_error": max_rt_error,
                "peer_agreement_rate": peer_agreement_rate,
                "historical_accuracy": historical_accuracy,
                "accuracy_std_dev": accuracy_std_dev,
                "report_consistency": rt_consistency,
                "sudden_change_score": sudden_change_score,
                "ssl_accuracy": ssl_accuracy,
                "uptime_deviation": uptime_deviation,
                "rt_consistency": rt_consistency
            }
            features.append(feature_row)
        
        return pd.DataFrame(features)
    
    def build_trust_graph(self, reports: List[Dict]):
        """
        Build trust graph from peer interactions
        
        Args:
            reports: Monitoring reports with peer interaction data
        """
        # Clear existing graph
        self.graph.clear()
        
        # Add nodes
        for report in reports:
            node_id = report.get("node_id", "unknown")
            if node_id != "unknown":
                self.graph.add_node(node_id)
        
        # Add edges based on report verification and reputation
        for report in reports:
            reporter = report.get("node_id", "unknown")
            if reporter == "unknown":
                continue
                
            # Add edges to nodes mentioned in reports
            mentioned_nodes = report.get("mentioned_nodes", [])
            for mentioned in mentioned_nodes:
                if mentioned in self.graph.nodes():
                    # Edge weight based on verification success
                    weight = 1.0 if report.get("verified", False) else 0.1
                    self.graph.add_edge(reporter, mentioned, weight=weight)
        
        # Calculate graph features
        if self.graph.number_of_nodes() > 0:
            in_deg = dict(self.graph.in_degree(weight="weight"))
            out_deg = dict(self.graph.out_degree(weight="weight"))
            pagerank = nx.pagerank(self.graph, weight="weight")
            undG = self.graph.to_undirected()
            clust = nx.clustering(undG, weight="weight")
            
            # Store graph features
            self.graph_features = {
                "in_deg": in_deg,
                "out_deg": out_deg,
                "pagerank": pagerank,
                "clustering": clust
            }
    
    def train_models(self, training_data: pd.DataFrame):
        """
        Train ML models on historical data
        
        Args:
            training_data: DataFrame with features and labels
        """
        if training_data.empty:
            logger.warning("No training data available")
            return
        
        # Prepare features
        X = training_data[self.feature_cols].fillna(0).values
        y = training_data.get("label", pd.Series([0] * len(training_data))).values
        
        # Scale features
        X_scaled = self.scaler.fit_transform(X)
        
        # Train supervised model if labels available
        if len(np.unique(y)) > 1:
            self.rf_model = RandomForestClassifier(n_estimators=200, random_state=42)
            self.rf_model.fit(X_scaled, y)
            logger.info("RandomForest trained successfully")
        else:
            logger.info("No labels available, using unsupervised only")
        
        # Train unsupervised model
        self.iso_model = IsolationForest(
            contamination=self.iso_contamination, 
            random_state=42
        )
        self.iso_model.fit(X_scaled)
        logger.info("IsolationForest trained successfully")
        
        # Mark as trained
        self.is_trained = True
        
        logger.info(f"Models trained on {len(X_scaled)} samples")
        
        # Train meta-learner if supervised data available
        if self.rf_model is not None and len(np.unique(y)) > 1:
            # Generate base model predictions
            rf_probs = self.rf_model.predict_proba(X_scaled)[:, 1]
            iso_scores = -self.iso_model.decision_function(X_scaled)
            iso_norm = (iso_scores - iso_scores.min()) / (iso_scores.max() - iso_scores.min() + 1e-9)
            
            # Graph features
            graph_scores = []
            for node_id in training_data.get("node_id", []):
                if hasattr(self, 'graph_features'):
                    pagerank = self.graph_features["pagerank"].get(node_id, 0)
                    deg = (self.graph_features["in_deg"].get(node_id, 0) + 
                          self.graph_features["out_deg"].get(node_id, 0))
                    graph_score = (pagerank + deg / 100) / 2
                else:
                    graph_score = 0.5
                graph_scores.append(graph_score)
            
            # Stack features for meta-learner
            stack_X = np.vstack([rf_probs, iso_norm, graph_scores]).T
            
            self.meta_model = GradientBoostingClassifier(random_state=42)
            self.meta_model.fit(stack_X, y)
            logger.info("Meta-learner trained successfully")
    
    def predict_malicious_probability(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """
        Predict malicious probability for nodes using trained ensemble
        
        Args:
            features_df: DataFrame with monitoring features
            
        Returns:
            DataFrame with malicious probabilities
        """
        if features_df.empty:
            return features_df
        
        # Prepare features - ensure only numeric feature columns are used
        if not self.feature_cols:
            logger.warning("No feature columns loaded, cannot predict")
            return features_df
        
        # Check if feature_cols exist in DataFrame
        missing_cols = [col for col in self.feature_cols if col not in features_df.columns]
        if missing_cols:
            logger.warning(f"Missing feature columns: {missing_cols}")
            return features_df
        
        X = features_df[self.feature_cols].fillna(0).values
        
        # Use trained ensemble if available
        if self.models_loaded and self.is_trained:
            try:
                # Scale features
                X_scaled = self.scaler.transform(X)
                
                # Model 1: Random Forest
                rf_probs = self.rf_model.predict_proba(X_scaled)[:, 1]
                rf_preds = self.rf_model.predict(X_scaled)
                
                # Model 2: Isolation Forest
                iso_scores = self.iso_model.score_samples(X_scaled)
                iso_preds = (self.iso_model.predict(X_scaled) == -1).astype(int)
                iso_probs = 1 - (iso_scores - iso_scores.min()) / (iso_scores.max() - iso_scores.min() + 1e-9)
                
                # Model 3: Graph Anomaly (use 0.5 as fallback at runtime)
                graph_preds = np.zeros(len(X_scaled))
                graph_probs = np.full(len(X_scaled), 0.5)
                
                # Create meta features (6 features: 3 predictions + 3 probabilities)
                meta_features = np.column_stack([
                    rf_preds, rf_probs,
                    iso_preds, iso_probs,
                    graph_preds, graph_probs
                ])
                meta_features = np.nan_to_num(meta_features, nan=0.0)
                
                # Meta learner prediction (Gradient Boosting)
                ensemble_probs = self.meta_model.predict_proba(meta_features)[:, 1]
                
                features_df['malicious_probability'] = ensemble_probs
                features_df['prediction_method'] = 'ensemble'
                
                logger.info(f"✅ Used trained ensemble for {len(features_df)} nodes")
                return features_df
                
            except Exception as e:
                logger.warning(f"Ensemble prediction failed: {e}")
                logger.info("Falling back to majority voting")
        
        # Fallback: Majority voting consensus
        logger.info("Using majority voting consensus (fallback)")
        malicious_probs = []
        
        for _, row in features_df.iterrows():
            # Simple heuristic based on accuracy and error rates
            accuracy = row.get('accuracy', 0.5)
            fp_rate = row.get('false_positive_rate', 0)
            fn_rate = row.get('false_negative_rate', 0)
            
            # Higher probability of being malicious if accuracy is low or error rates are high
            mal_prob = 1.0 - accuracy + (fp_rate + fn_rate) / 2
            mal_prob = max(0.0, min(1.0, mal_prob))  # Clamp to [0,1]
            
            malicious_probs.append(mal_prob)
        
        features_df['malicious_probability'] = malicious_probs
        features_df['prediction_method'] = 'majority_voting'
        
        return features_df
    
    def update_reputation(self, node_id: str, p_malicious: float):
        """
        Update node reputation using Bayesian odds + EWMA
        
        Args:
            node_id: Node identifier
            p_malicious: Probability of malicious behavior
        """
        # Initialize reputation if not exists
        if node_id not in self.reputation:
            self.reputation[node_id] = 0.95  # Start with high trust
        
        # Bayesian odds update
        prior_mal = 1.0 - self.reputation[node_id]
        odds_prior = (prior_mal + 1e-12) / (1.0 - prior_mal + 1e-12)
        odds_like = p_malicious / (1.0 - p_malicious + 1e-9)
        odds_post = odds_prior * odds_like
        posterior_mal = odds_post / (1.0 + odds_post)
        new_rep = 1.0 - posterior_mal
        
        # EWMA smoothing
        self.reputation[node_id] = float(np.clip(
            self.alpha * self.reputation[node_id] + (1 - self.alpha) * new_rep,
            0.0, 1.0
        ))
        
        # Store history
        self.rep_history[node_id].append(self.reputation[node_id])
        
        # Apply mitigation policies
        if p_malicious >= self.SLASH_T:
            self.reputation[node_id] = max(0.0, self.reputation[node_id] - 0.5)
            logger.warning(f"SLASH applied to {node_id}, new reputation: {self.reputation[node_id]:.3f}")
        elif p_malicious >= self.QUARANTINE_T:
            self.reputation[node_id] = max(0.1, self.reputation[node_id] - 0.2)
            logger.warning(f"QUARANTINE applied to {node_id}, new reputation: {self.reputation[node_id]:.3f}")
        elif p_malicious >= self.WARN_T:
            self.reputation[node_id] = max(0.3, self.reputation[node_id] - 0.1)
            logger.info(f"WARN applied to {node_id}, new reputation: {self.reputation[node_id]:.3f}")
    
    def get_mitigation_action(self, node_id: str) -> str:
        """
        Get mitigation action for node based on reputation and behavior patterns
        
        Args:
            node_id: Node identifier
            
        Returns:
            Mitigation action: ALLOW/WARN/QUARANTINE/SLASH
        """
        rep = self.reputation.get(node_id, 0.95)
        
        # Check for consistent malicious behavior (slash immediately)
        if node_id in self.rep_history and len(self.rep_history[node_id]) >= 5:
            recent_reps = self.rep_history[node_id][-5:]
            # If reputation has been consistently low (<0.3) for last 5 epochs
            if all(r < 0.3 for r in recent_reps):
                return "SLASH"
        
        # Dynamic thresholds based on network health
        avg_reputation = np.mean(list(self.reputation.values())) if self.reputation else 0.95
        
        # Adjust thresholds based on network health
        if avg_reputation < 0.7:  # Network under attack - stricter
            if rep < 0.15:
                return "SLASH"
            elif rep < 0.35:
                return "QUARANTINE"
            elif rep < 0.65:
                return "WARN"
            else:
                return "ALLOW"
        else:  # Normal network health - standard thresholds
            if rep < 0.05:
                return "SLASH"
            elif rep < 0.2:
                return "QUARANTINE"
            elif rep < 0.6:
                return "WARN"
            else:
                return "ALLOW"
    
    def process_epoch_consensus(self, epoch_id: int, reports: List[Dict]) -> Dict:
        """
        Process consensus for an epoch
        """
        if not reports:
            logger.warning("No reports for consensus")
            return {}

        # STEP 1: Extract features
        features_df = self.extract_features_from_reports(reports)
        if features_df.empty:
            logger.warning("No features extracted")
            return {}

        # STEP 2: Build trust graph
        self.build_trust_graph(reports)

        # STEP 3: Predict malicious probability
        predictions_df = self.predict_malicious_probability(features_df)

        # STEP 4: Update reputations
        for _, row in predictions_df.iterrows():
            node_id = row["node_id"]
            # Check for both possible column names
            if "malicious_probability" in row:
                p_malicious = row["malicious_probability"]
            elif "p_malicious" in row:
                p_malicious = row["p_malicious"]
            else:
                p_malicious = 0.5  # Default if neither column exists
            self.update_reputation(node_id, p_malicious)

        # STEP 5: Weighted Voting based on Reputation
        votes = []
        weighted_malicious_score = 0.0
        total_weight = 0.0
        
        for _, row in predictions_df.iterrows():
            node_id = row["node_id"]
            # Check for both possible column names
            if "malicious_probability" in row:
                p_malicious = row["malicious_probability"]
            elif "p_malicious" in row:
                p_malicious = row["p_malicious"]
            else:
                p_malicious = 0.5  # Default if neither column exists
            reputation = self.reputation.get(node_id, 0.95)
            
            # Weight vote by reputation (higher reputation = more weight)
            vote_weight = reputation  # Reputation as weight
            vote = 1 if p_malicious >= 0.5 else 0
            
            # Weighted contribution
            weighted_malicious_score += vote * vote_weight
            total_weight += vote_weight
            
            votes.append({
                "node_id": node_id,
                "vote": vote,
                "confidence": float(p_malicious),
                "weight": vote_weight,
                "reputation": reputation
            })

        # STEP 6: Enhanced Consensus with Weighted Voting
        if total_weight > 0:
            weighted_malicious_ratio = weighted_malicious_score / total_weight
            consensus_malicious = weighted_malicious_ratio > 0.5
        else:
            weighted_malicious_ratio = 0.0
            consensus_malicious = False
        
        # STEP 7: Select Best Report based on reputation and report quality
        best_report = self.select_best_report(predictions_df, reports)

        # STEP 8: Store results
        self.consensus_votes[epoch_id] = votes
        self.consensus_decisions[epoch_id] = {
            "malicious": consensus_malicious,
            "weighted_malicious_ratio": weighted_malicious_ratio,
            "total_weight": total_weight,
            "confidence": weighted_malicious_ratio,
            "best_report": best_report
        }

        return {
            "epoch_id": epoch_id,
            "consensus": self.consensus_decisions[epoch_id],
            "predictions": predictions_df.to_dict("records"),
            "reputations": self.reputation.copy(),
            "mitigation_actions": {
                node_id: self.get_mitigation_action(node_id) 
                for node_id in predictions_df["node_id"]
            },
            "best_report": best_report
        }
    
    def select_best_report(self, predictions_df: pd.DataFrame, reports: List[Dict]) -> Dict:
        """
        Select the best report based on reputation and report quality
        
        Args:
            predictions_df: DataFrame with ML predictions
            reports: Original reports
            
        Returns:
            Dictionary with best report information
        """
        if predictions_df.empty or not reports:
            return {}
        
        # Calculate quality score for each report
        best_score = -1.0
        best_report_info = None
        
        for idx, row in predictions_df.iterrows():
            node_id = row["node_id"]
            reputation = self.reputation.get(node_id, 0.95)
            # Check for both possible column names
            if "malicious_probability" in row:
                p_malicious = row["malicious_probability"]
            elif "p_malicious" in row:
                p_malicious = row["p_malicious"]
            else:
                p_malicious = 0.5  # Default if neither column exists

            
            # Quality score combines reputation and low malicious probability
            # Higher reputation + lower malicious probability = better quality
            quality_score = reputation * (1.0 - p_malicious)
            
            # Additional factors: response time, SSL validity, reachability
            if idx < len(reports):
                report = reports[idx]
                response_ms = report.get("response_ms", 0)
                ssl_valid = report.get("ssl_valid", True)
                is_reachable = report.get("is_reachable", True)
                
                # Penalize slow responses and unreachable/invalid SSL
                if response_ms > 0:
                    quality_score *= (1.0 / (1.0 + response_ms / 1000.0))  # Normalize response time
                if not ssl_valid:
                    quality_score *= 0.5  # Penalize invalid SSL
                if not is_reachable:
                    quality_score *= 0.1  # Heavy penalty for unreachable
            
            if quality_score > best_score:
                best_score = quality_score
                best_report_info = {
                    "node_id": node_id,
                    "reputation": reputation,
                    "p_malicious": float(p_malicious),
                    "quality_score": quality_score,
                    "report": reports[idx] if idx < len(reports) else None
                }
        
        return best_report_info or {}
    
    def get_shard_assignment(self, num_shards: int = 4) -> Dict[str, int]:
        """
        Get shard assignment based on reputation
        
        Args:
            num_shards: Number of shards
            
        Returns:
            Dictionary mapping node_id -> shard_id
        """
        if not self.reputation:
            return {}
        
        # Sort nodes by reputation (high to low)
        sorted_nodes = sorted(self.reputation.items(), key=lambda x: x[1], reverse=True)
        
        # Distribute to shards (round-robin on sorted list)
        shard_assignment = {}
        for i, (node_id, _) in enumerate(sorted_nodes):
            shard_id = i % num_shards
            shard_assignment[node_id] = shard_id
        
        return shard_assignment
    
    def export_state(self) -> Dict:
        """
        Export consensus engine state
        
        Returns:
            Complete state dictionary
        """
        return {
            "node_id": self.node_id,
            "reputations": self.reputation,
            "consensus_decisions": self.consensus_decisions,
            "graph_nodes": list(self.graph.nodes()),
            "graph_edges": list(self.graph.edges(data=True)),
            "mitigation_actions": {
                node_id: self.get_mitigation_action(node_id) 
                for node_id in self.reputation.keys()
            }
        }
