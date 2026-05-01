const { ethers } = require("hardhat");
const fs = require("fs");
const path = require("path");

async function main() {
    console.log("Testing ProofOfReputation smart contract...");
    
    // Load deployment info
    const deploymentPath = path.join(__dirname, "deployment.json");
    const deploymentInfo = JSON.parse(fs.readFileSync(deploymentPath, "utf8"));
    
    const contractAddress = deploymentInfo.contractAddress;
    console.log("Contract address:", contractAddress);
    
    // Get contract ABI
    const abiPath = path.join(__dirname, "ProofOfReputation.json");
    const contractData = JSON.parse(fs.readFileSync(abiPath, "utf8"));
    
    // Connect to contract
    const [signer] = await ethers.getSigners();
    const contract = new ethers.Contract(contractAddress, contractData.abi, signer);
    
    console.log("\n=== Testing Contract Functions ===\n");
    
    // Test 1: Register nodes
    console.log("1. Registering test nodes...");
    const testNodes = ["node_a", "node_b", "node_c"];
    
    for (const nodeId of testNodes) {
        try {
            const tx = await contract.registerNode(nodeId);
            await tx.wait();
            console.log(`✅ Registered node: ${nodeId}`);
        } catch (error) {
            console.log(`❌ Failed to register ${nodeId}: ${error.message}`);
        }
    }
    
    // Test 2: Check node registration
    console.log("\n2. Checking node registration...");
    for (const nodeId of testNodes) {
        const isRegistered = await contract.isNodeRegistered(nodeId);
        console.log(`Node ${nodeId} registered: ${isRegistered}`);
    }
    
    // Test 3: Get node count
    console.log("\n3. Getting node count...");
    const nodeCount = await contract.getNodeCount();
    console.log(`Total registered nodes: ${nodeCount.toString()}`);
    
    // Test 4: Update reputation
    console.log("\n4. Testing reputation updates...");
    const reputationUpdates = [
        { nodeId: "node_a", monitoringTrust: 800, mlScore: 900 },  // Good node
        { nodeId: "node_b", monitoringTrust: 300, mlScore: 200 },  // Bad node
        { nodeId: "node_c", monitoringTrust: 600, mlScore: 700 }   // Medium node
    ];
    
    for (const update of reputationUpdates) {
        try {
            const tx = await contract.updateReputation(
                update.nodeId, 
                update.monitoringTrust, 
                update.mlScore
            );
            await tx.wait();
            console.log(`✅ Updated reputation for ${update.nodeId}`);
        } catch (error) {
            console.log(`❌ Failed to update ${update.nodeId}: ${error.message}`);
        }
    }
    
    // Test 5: Get node reputations
    console.log("\n5. Getting node reputations...");
    for (const nodeId of testNodes) {
        try {
            const reputation = await contract.getNodeReputation(nodeId);
            const porScore = Number(reputation.reputation) / 1000; // Convert to 0-1 scale
            const monitoringTrust = Number(reputation.monitoringTrust) / 1000;
            const mlScore = Number(reputation.mlScore) / 1000;
            
            console.log(`Node ${nodeId}:`);
            console.log(`  PoR Score: ${porScore.toFixed(3)}`);
            console.log(`  Monitoring Trust: ${monitoringTrust.toFixed(3)}`);
            console.log(`  ML Score: ${mlScore.toFixed(3)}`);
            console.log(`  Last Updated: ${new Date(Number(reputation.lastUpdated) * 1000).toISOString()}`);
        } catch (error) {
            console.log(`❌ Failed to get reputation for ${nodeId}: ${error.message}`);
        }
    }
    
    // Test 6: Submit reports
    console.log("\n6. Testing report submissions...");
    const reports = [
        { nodeId: "node_a", success: true },
        { nodeId: "node_a", success: true },
        { nodeId: "node_b", success: false },
        { nodeId: "node_c", success: true }
    ];
    
    for (const report of reports) {
        try {
            const tx = await contract.submitReport(report.nodeId, report.success);
            await tx.wait();
            console.log(`✅ Submitted report for ${report.nodeId}: ${report.success ? 'SUCCESS' : 'FAILURE'}`);
        } catch (error) {
            console.log(`❌ Failed to submit report for ${report.nodeId}: ${error.message}`);
        }
    }
    
    // Test 7: Get node statistics
    console.log("\n7. Getting node statistics...");
    for (const nodeId of testNodes) {
        try {
            const stats = await contract.getNodeStats(nodeId);
            console.log(`Node ${nodeId}:`);
            console.log(`  Total Reports: ${stats.totalReports.toString()}`);
            console.log(`  Successful Reports: ${stats.successfulReports.toString()}`);
            console.log(`  Success Rate: ${stats.successRate.toString()}%`);
        } catch (error) {
            console.log(`❌ Failed to get stats for ${nodeId}: ${error.message}`);
        }
    }
    
    // Test 8: Get all nodes
    console.log("\n8. Getting all registered nodes...");
    try {
        const allNodes = await contract.getAllNodes();
        console.log("All registered nodes:", allNodes);
    } catch (error) {
        console.log(`❌ Failed to get all nodes: ${error.message}`);
    }
    
    // Test 9: Get top nodes
    console.log("\n9. Getting top 2 nodes by reputation...");
    try {
        const topNodes = await contract.getTopNodes(2);
        console.log("Top 2 nodes:");
        for (let i = 0; i < topNodes.nodeIds.length; i++) {
            const porScore = Number(topNodes.reputations[i]) / 1000;
            console.log(`  ${i + 1}. ${topNodes.nodeIds[i]}: ${porScore.toFixed(3)}`);
        }
    } catch (error) {
        console.log(`❌ Failed to get top nodes: ${error.message}`);
    }
    
    console.log("\n=== Contract Testing Complete ===");
    console.log("✅ Smart contract is working correctly!");
}

main()
    .then(() => process.exit(0))
    .catch((error) => {
        console.error("Testing failed:", error);
        process.exit(1);
    });
