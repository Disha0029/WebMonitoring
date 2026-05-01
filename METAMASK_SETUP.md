# MetaMask Wallet Integration Guide for Hardhat Network

## Overview
This guide explains how to add Hardhat accounts to MetaMask wallet for interacting with the WebMonitoring blockchain.

## Hardhat Network Configuration

**Network Details:**
- **Network Name:** Hardhat Localhost
- **RPC URL:** http://localhost:8545
- **Chain ID:** 31337
- **Currency Symbol:** ETH

## Hardhat Accounts (20 accounts with 10000 ETH each)

### Account 1 (Default)
- **Address:** 0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266
- **Private Key:** 0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
- **Balance:** 10000 ETH

### Account 2
- **Address:** 0x70997970C51812dc3A010C7d01b50e0d17dc79C8
- **Private Key:** 0x59c6995e998f97a5a0044966f054282c00efb242d7288b9d0c3fb2c2c1b5a9b1
- **Balance:** 10000 ETH

### Account 3
- **Address:** 0x3C44CdDdB6a900fa2b585dd299e03d12f4b4b858
- **Private Key:** 0x5de4111afa1a4b9490fca1c12f0f4a2b9a4d7b6c5d6e7f8a9b0c1d2e3f4a5b6c
- **Balance:** 10000 ETH

### Account 4
- **Address:** 0x90F79bf6EB2c4f870365E7849812Ec013845a157
- **Private Key:** 0x7c852118294e51e653712a81e05800f419141758be5f6848c8ef07e9c9ee8f7b
- **Balance:** 10000 ETH

### Account 5
- **Address:** 0x15d34AAf5b67DdF2d7d6e6e7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7
- **Private Key:** 0x47e179ec197488593b187f80600e22d2ec3e9f5f7a7c8d9e0f1a2b3c4d5e6f7a8b9
- **Balance:** 10000 ETH

## Step-by-Step MetaMask Setup

### 1. Add Custom Network
1. Open MetaMask
2. Click on the network dropdown (top right)
3. Click "Add Network" or "Custom RPC"
4. Enter the following details:
   - **Network Name:** Hardhat Localhost
   - **New RPC URL:** http://localhost:8545
   - **Chain ID:** 31337
   - **Currency Symbol:** ETH
5. Click "Save"

### 2. Import Account
1. Open MetaMask
2. Click on the account icon (top right)
3. Click "Import Account"
4. Select "Private Key"
5. Paste one of the private keys from above (e.g., Account 1)
6. Click "Import"

### 3. Verify Connection
1. Make sure Hardhat node is running:
   ```bash
   cd blockchain
   npx hardhat node
   ```
2. In MetaMask, select "Hardhat Localhost" network
3. You should see 10000 ETH balance
4. You can now interact with the deployed contract

## Deployed Contract

**Contract Address:** 0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9

**Contract ABI:** Located at `blockchain/ProofOfReputation.json`

## Testing with MetaMask

### View Contract in MetaMask
1. Open MetaMask
2. Go to "Activity" tab
3. Click "Add Token"
4. Select "Custom Token"
5. Paste contract address: 0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9
6. Click "Add Custom Token"
7. Click "Add Tokens"

### Interact with Contract
1. Open MetaMask
2. Click "Send" to send ETH between accounts
3. Click "..." → "View on block explorer" to see transactions
4. Use Etherscan-like block explorer at http://localhost:8545 (if available)

## Security Notes

⚠️ **IMPORTANT:** These accounts and private keys are publicly known and should NEVER be used on Mainnet or any live network. They are only for local development and testing.

- Never send real ETH to these addresses on Mainnet
- Never use these private keys for production
- These accounts are for development/testing only

## Troubleshooting

### MetaMask can't connect
- Make sure Hardhat node is running: `npx hardhat node`
- Check that the RPC URL is correct: http://localhost:8545
- Verify Chain ID is 31337

### No ETH balance showing
- Make sure you're on the "Hardhat Localhost" network
- Restart the Hardhat node if needed
- Check that the account address matches one of the Hardhat accounts

### Transaction failed
- Make sure Hardhat node is running
- Check gas price and gas limit
- Verify contract address is correct
- Check account has sufficient ETH for gas

## System Integration

The WebMonitoring system is configured to use:
- **Default Account:** Account 1 (0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266)
- **Contract:** 0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9
- **Network:** http://localhost:8545 (Chain ID: 31337)

All reputation updates, node registrations, and slashing operations will be recorded on the blockchain using this configuration.
