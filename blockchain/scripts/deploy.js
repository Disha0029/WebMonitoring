const { ethers } = require("hardhat");
require("dotenv").config();

async function main() {
  console.log("Deploying ProofOfReputation contract...");
  
  // Get the contract factory
  const ProofOfReputation = await ethers.getContractFactory("ProofOfReputation");
  
  // Deploy the contract
  const proofOfReputation = await ProofOfReputation.deploy();
  
  // Wait for deployment to complete (ethers.js v6 syntax)
  await proofOfReputation.waitForDeployment();
  
  console.log("ProofOfReputation deployed to:", await proofOfReputation.getAddress());
  console.log("Transaction hash:", proofOfReputation.deploymentTransaction().hash);
  
  // Save contract address and ABI for frontend integration
  const fs = require("fs");
  const path = require("path");
  
  // Create deployment info
  const signer = await ethers.provider.getSigner();
  const deploymentInfo = {
    contractAddress: await proofOfReputation.getAddress(),
    network: network.name,
    deployer: await signer.getAddress(),
    timestamp: new Date().toISOString(),
    transactionHash: proofOfReputation.deploymentTransaction().hash
  };
  
  // Save deployment info
  const deploymentPath = path.join(__dirname, "..", "deployment.json");
  fs.writeFileSync(deploymentPath, JSON.stringify(deploymentInfo, null, 2));
  
  // Save ABI
  const artifact = await ethers.getContractFactory("ProofOfReputation");
  const abiPath = path.join(__dirname, "..", "ProofOfReputation.json");
  fs.writeFileSync(abiPath, JSON.stringify({
    abi: artifact.interface.format("json"),
    address: await proofOfReputation.getAddress()
  }, null, 2));
  
  console.log("Deployment info saved to:", deploymentPath);
  console.log("ABI saved to:", abiPath);
  
  // Test the contract with sample data
  console.log("\nTesting contract with sample data...");
  
  // Register a sample node
  const nodeId = "node_sample_1";
  await proofOfReputation.registerNode(nodeId);
  console.log(`Registered node: ${nodeId}`);
  
  // Update reputation
  const monitoringTrust = 800; // 0.8
  const mlScore = 900; // 0.9
  await proofOfReputation.updateReputation(nodeId, monitoringTrust, mlScore);
  console.log(`Updated reputation for ${nodeId}`);
  
  // Get reputation
  const reputation = await proofOfReputation.getNodeReputation(nodeId);
  console.log(`Node ${nodeId} reputation:`, {
    reputation: reputation.reputation.toString(),
    monitoringTrust: reputation.monitoringTrust.toString(),
    mlScore: reputation.mlScore.toString(),
    lastUpdated: new Date(Number(reputation.lastUpdated) * 1000).toISOString()
  });
  
  // Submit some reports
  await proofOfReputation.submitReport(nodeId, true);
  await proofOfReputation.submitReport(nodeId, true);
  await proofOfReputation.submitReport(nodeId, false);
  
  // Get stats
  const stats = await proofOfReputation.getNodeStats(nodeId);
  console.log(`Node ${nodeId} stats:`, {
    totalReports: stats.totalReports.toString(),
    successfulReports: stats.successfulReports.toString(),
    successRate: stats.successRate.toString()
  });
  
  console.log("\nContract deployment and testing completed successfully!");
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error("Deployment failed:", error);
    process.exit(1);
  });
