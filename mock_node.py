"""
Mock Node Service for Testing ML Integration
Provides minimal endpoints to allow dashboard to connect
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from datetime import datetime
import json

app = FastAPI(title="Mock Web Monitoring Node")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health():
    """Health check endpoint"""
    return {
        "node_id": "mock_node_a",
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "components": {
            "monitoring": "active",
            "trust_engine": "active",
            "ml_classifier": "active",
            "peer_client": {"connected_peers": 0},
            "blockchain": {"status": "healthy"}
        }
    }

@app.get("/trust")
async def trust():
    """Trust information endpoint"""
    return {
        "trust_score": 0.85,
        "report_count": 10,
        "peer_feedback_count": 5,
        "last_update": datetime.now().isoformat(),
        "components": {
            "monitoring": 0.9,
            "ml_classifier": 0.8,
            "peer_feedback": 0.85
        }
    }

@app.get("/features")
async def features():
    """ML features endpoint"""
    return {
        "features": {
            "avg_response_ms": 250.0,
            "ssl_valid_rate": 1.0,
            "content_match_rate": 0.95,
            "stale_report_rate": 0.0,
            "false_report_rate": 0.05
        },
        "prediction": {
            "prediction": 0,
            "prediction_label": "Safe",
            "confidence": 0.92,
            "honest_probability": 0.92,
            "malicious_probability": 0.08,
            "timestamp": datetime.now().isoformat()
        }
    }

@app.get("/reports/latest")
async def reports_latest():
    """Latest reports endpoint"""
    return {
        "reports": [
            {
                "url": "https://google.com",
                "epoch_id": 1,
                "timestamp": datetime.now().isoformat(),
                "is_reachable": True,
                "status_code": 200,
                "response_ms": 150.5,
                "ssl_valid": True,
                "node_id": "mock_node_a"
            },
            {
                "url": "https://github.com", 
                "epoch_id": 1,
                "timestamp": datetime.now().isoformat(),
                "is_reachable": True,
                "status_code": 200,
                "response_ms": 280.3,
                "ssl_valid": True,
                "node_id": "mock_node_a"
            }
        ]
    }

@app.get("/monitoring/results")
async def monitoring_results():
    """Monitoring results endpoint"""
    return {
        "results": [
            {
                "url": "https://google.com",
                "status": "success",
                "is_reachable": True,
                "status_code": 200,
                "response_time_ms": 150.5,
                "ssl_valid": True,
                "content_hash": "abc123def456",
                "timestamp": datetime.now().isoformat()
            },
            {
                "url": "https://github.com",
                "status": "success", 
                "is_reachable": True,
                "status_code": 200,
                "response_time_ms": 280.3,
                "ssl_valid": True,
                "content_hash": "xyz789uvw012",
                "timestamp": datetime.now().isoformat()
            }
        ]
    }

@app.post("/monitor")
async def trigger_monitoring(payload: dict):
    """Trigger monitoring endpoint"""
    urls = payload.get("urls", [])
    return {
        "status": "success",
        "message": f"Monitoring triggered for {len(urls)} URLs",
        "urls": urls,
        "timestamp": datetime.now().isoformat()
    }

# Add other minimal endpoints the dashboard might need
@app.get("/peers")
async def peers():
    return {"total_peers": 0, "active_peers": 0, "inactive_peers": 0}

@app.get("/peers/registered")
async def registered_peers():
    return {"peers": {}}

@app.get("/verdict")
async def verdict():
    return {"verdicts": {}, "node_reputations": {}}

@app.get("/consensus/reputations")
async def consensus_reputations():
    return {"reputations": {}, "mitigation_actions": {}}

@app.get("/statistics")
async def statistics():
    return {
        "node_id": "mock_node_a",
        "timestamp": datetime.now().isoformat(),
        "trust": {
            "total_nodes": 1,
            "average_trust": 0.85,
            "total_reports": 10
        },
        "monitoring": {
            "websites_count": 2,
            "latest_results_count": 2,
            "monitoring_interval": 60
        },
        "blockchain": {
            "node_registered": True,
            "reputation": {
                "reputation": 0.85,
                "ml_score": 0.8
            }
        }
    }

if __name__ == "__main__":
    print("Starting mock node service on port 8005...")
    print("This provides minimal endpoints for dashboard testing")
    uvicorn.run(app, host="0.0.0.0", port=8005)
