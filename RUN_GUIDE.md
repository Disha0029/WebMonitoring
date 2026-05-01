# Web Monitoring System - Complete Run Guide

## Prerequisites

### 1. Environment Setup
```bash
# Create virtual environment
python -m venv .venv

# Activate virtual environment
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Blockchain Setup
```bash
# Navigate to blockchain directory
cd blockchain

# Install Hardhat dependencies
npm install

# Start Hardhat local network (keep running)
npx hardhat node
```

### 3. Environment Configuration
```bash
# Copy environment template
cp .env.example .env

# Edit .env with your configuration
# (Optional - system uses defaults if not provided)
```

---

## Quick Start - 4 Node Demo

### Step 1: Start All 4 Nodes

Open **4 separate terminals** and run each command:

**Terminal 1 - Node A:**
```bash
cd node_service
python main.py --port 8005 --node-id node_a --websites https://httpbin.org/get
```

**Terminal 2 - Node B:**
```bash
cd node_service
python main.py --port 8006 --node-id node_b --websites https://httpbin.org/get --peers http://localhost:8005
```

**Terminal 3 - Node C:**
```bash
cd node_service
python main.py --port 8007 --node-id node_c --websites https://httpbin.org/get --peers http://localhost:8005
```

**Terminal 4 - Node D:**
```bash
cd node_service
python main.py --port 8008 --node-id node_d --websites https://httpbin.org/get --peers http://localhost:8005
```

### Step 2: Setup Network & Inject Malicious Reports

Open **5th terminal** and run:
```bash
python setup_network.py
```

This will:
- Register all nodes in full mesh network
- Inject malicious DOWN reports from node_d
- Verify consensus and slashing

### Step 3: Start Dashboard

Open **6th terminal** and run:
```bash
cd dashboard/src
streamlit run app.py --server.port 8501
```

### Step 4: Access Dashboard

Open browser and navigate to:
```
http://localhost:8501
```

**Dashboard Configuration:**
- **API Base URL:** `http://localhost:8005`
- **Extra Node URLs:**
  ```
  http://localhost:8006
  http://localhost:8007
  http://localhost:8008
  ```

---

## Dashboard Features

### 1. Overview Tab
- System health status
- Component activity (monitoring, ML, blockchain)
- Trust score visualization

### 2. Website Status Tab
- Live monitoring results
- Response times and SSL status
- Historical data

### 3. Multi-Node Tab
- 4-node comparison
- Peer network status
- Reputation scores
- Consensus results

### 4. Trust Analysis Tab
- Trust score breakdown
- Component analysis
- ML feature inspection

### 5. ML Features Tab
- Feature extraction results
- Model predictions
- Training status

### 6. Peers Tab
- Peer registration status
- Network topology
- Connection health

### 7. Statistics Tab
- System metrics
- Report counts
- Performance analytics

---

## System Verification

### Expected Behavior

1. **Node Health:** All 4 nodes show "🟢 ACTIVE"
2. **Peer Network:** Each node shows 3+ connected peers
3. **Monitoring:** Regular reports every 60 seconds
4. **Consensus:** Epoch-based consensus runs
5. **Malicious Detection:** node_d should be detected
6. **Dashboard:** Real-time updates across all tabs

### Manual Testing

**Add Peers:**
1. In sidebar "Add Peer" expander
2. Enter node details
3. Click "Add Peer"
4. Verify success message

**Trigger Monitoring:**
1. In sidebar "Manual Monitoring" expander
2. Enter test URLs
3. Click "Trigger Monitoring"
4. Verify success message

**Auto-Refresh:**
1. Enable "Auto Refresh" checkbox
2. Set refresh interval
3. Watch data update automatically

---

## Troubleshooting

### Common Issues

**Nodes won't start:**
- Check if ports 8005-8008 are available
- Verify Hardhat node is running
- Ensure virtual environment is activated

**Dashboard shows no data:**
- Verify all nodes are running
- Check API Base URL in dashboard
- Ensure nodes are connected to peers

**Consensus not working:**
- Wait 60+ seconds for epoch to complete
- Verify minimum 2 peers are connected
- Check logs for consensus errors

**Blockchain connection issues:**
- Ensure Hardhat node is running
- Verify contract address in node_service/src/blockchain_client.py
- Check .env configuration

### Port Usage

| Service | Port | Purpose |
|----------|-------|---------|
| Node A   | 8005  | API + Monitoring |
| Node B   | 8006  | API + Monitoring |
| Node C   | 8007  | API + Monitoring |
| Node D   | 8008  | API + Monitoring |
| P2P A    | 9005  | Peer communication |
| P2P B    | 9006  | Peer communication |
| P2P C    | 9007  | Peer communication |
| P2P D    | 9008  | Peer communication |
| Dashboard | 8501  | Web interface |
| Hardhat  | 8545  | Blockchain RPC |

---

## Development Mode

### Single Node Testing
```bash
cd node_service
python main.py --port 8005 --node-id test_node --websites https://httpbin.org/get
```

### Custom Configuration
```bash
python main.py \
  --port 8005 \
  --node-id my_node \
  --websites "https://example.com,https://test.com" \
  --peers "http://localhost:8006,http://localhost:8007"
```

### Blockchain Contract Address
- **Contract:** `0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9`
- **Network:** Local Hardhat
- **Chain ID:** 31337 (localhost)

---

## System Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Node A       │    │   Node B       │    │   Node C       │
│  (Port 8005)   │    │  (Port 8006)   │    │  (Port 8007)   │
└─────────┬───────┘    └─────────┬───────┘    └─────────┬───────┘
          │                      │                      │
          └──────────────────────┼──────────────────────┘
                                 │
                    ┌─────────────────┐
                    │   Node D        │
                    │  (Port 8008)   │
                    └─────────────────┘
```

**Data Flow:**
1. **Monitoring:** Nodes monitor websites every 60 seconds
2. **Signing:** Reports signed with Ed25519 keys
3. **Broadcasting:** Reports sent to all peers
4. **Consensus:** Epoch-based voting with ML analysis
5. **Slashing:** Malicious nodes penalized
6. **Blockchain:** Reputation updates stored on-chain
7. **Dashboard:** Real-time visualization

---

## Security Features

- **Cryptographic Signing:** Ed25519 prevents spoofing
- **Consensus Voting:** 2/3 majority prevents collusion
- **ML Detection:** Intelligent malicious behavior detection
- **Reputation System:** Historical behavior tracking
- **Blockchain Storage:** Immutable reputation records

---

## Performance Notes

- **Monitoring Interval:** 60 seconds
- **Epoch Duration:** 60 seconds
- **Consensus Quorum:** Minimum 2 peer reports
- **Majority Threshold:** 2/3 agreement required
- **Dashboard Refresh:** Manual or auto (10/30/60 seconds)

---

## Support

For issues:
1. Check node logs for error messages
2. Verify all prerequisites are met
3. Ensure proper port availability
4. Check blockchain connection status
5. Review dashboard configuration

**System is production-ready for decentralized web monitoring with blockchain-based consensus.**
