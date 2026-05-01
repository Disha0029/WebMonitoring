// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * @title ProofOfReputation
 * @dev Smart contract for managing node reputation in decentralized monitoring system
 * Stores node reputations calculated as: PoR = 0.4 * monitoring_trust + 0.6 * ML_score
 */
contract ProofOfReputation {
    
    // Struct to store node information
    struct Node {
        string nodeId;                    // Unique identifier for the node
        uint256 reputation;               // Current PoR score (0-1000, where 1000 = 1.0)
        uint256 monitoringTrust;          // Monitoring trust score (0-1000)
        uint256 mlScore;                  // ML confidence score (0-1000)
        bool isRegistered;                // Registration status
        uint256 lastUpdated;              // Timestamp of last update
        uint256 totalReports;             // Total number of reports submitted
        uint256 successfulReports;       // Number of successful/reliable reports
    }
    
    // Mapping from node ID to Node struct
    mapping(string => Node) public nodes;
    
    // Array to store all registered node IDs
    string[] public registeredNodes;
    
    // Contract owner
    address public owner;
    
    // Events
    event NodeRegistered(string indexed nodeId, address indexed registrar);
    event ReputationUpdated(string indexed nodeId, uint256 newReputation, uint256 monitoringTrust, uint256 mlScore);
    event ReportSubmitted(string indexed nodeId, bool success);
    
    // Modifiers
    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner can call this function");
        _;
    }
    
    modifier nodeRegistered(string memory nodeId) {
        require(nodes[nodeId].isRegistered, "Node must be registered");
        _;
    }
    
    modifier validNodeId(string memory nodeId) {
        require(bytes(nodeId).length > 0, "Node ID cannot be empty");
        _;
    }
    
    constructor() {
        owner = msg.sender;
    }
    
    /**
     * @dev Register a new node in the system
     * @param nodeId Unique identifier for the node
     */
    function registerNode(string memory nodeId) 
        external 
        validNodeId(nodeId) 
    {
        require(!nodes[nodeId].isRegistered, "Node already registered");
        
        // Create new node with default values
        nodes[nodeId] = Node({
            nodeId: nodeId,
            reputation: 500,              // Start with neutral reputation (0.5)
            monitoringTrust: 500,         // Start with neutral trust
            mlScore: 500,                 // Start with neutral ML score
            isRegistered: true,
            lastUpdated: block.timestamp,
            totalReports: 0,
            successfulReports: 0
        });
        
        registeredNodes.push(nodeId);
        
        emit NodeRegistered(nodeId, msg.sender);
    }
    
    /**
     * @dev Update node reputation based on monitoring trust and ML score
     * @param nodeId Node identifier
     * @param monitoringTrust Monitoring trust score (0-1000)
     * @param mlScore ML confidence score (0-1000)
     */
    function updateReputation(
        string memory nodeId, 
        uint256 monitoringTrust, 
        uint256 mlScore
    ) 
        external 
        nodeRegistered(nodeId)
        validNodeId(nodeId)
    {
        require(monitoringTrust <= 1000, "Monitoring trust must be <= 1000");
        require(mlScore <= 1000, "ML score must be <= 1000");
        
        // Calculate PoR: PoR = 0.4 * monitoring_trust + 0.6 * ML_score
        uint256 newReputation = (monitoringTrust * 40 + mlScore * 60) / 100;
        
        // Update node data
        nodes[nodeId].monitoringTrust = monitoringTrust;
        nodes[nodeId].mlScore = mlScore;
        nodes[nodeId].reputation = newReputation;
        nodes[nodeId].lastUpdated = block.timestamp;
        
        emit ReputationUpdated(nodeId, newReputation, monitoringTrust, mlScore);
    }
    
    /**
     * @dev Submit a report from a node and update its statistics
     * @param nodeId Node identifier
     * @param success Whether the report was successful/accurate
     */
    function submitReport(string memory nodeId, bool success) 
        external 
        nodeRegistered(nodeId)
    {
        nodes[nodeId].totalReports++;
        
        if (success) {
            nodes[nodeId].successfulReports++;
        }
        
        emit ReportSubmitted(nodeId, success);
    }
    
    /**
     * @dev Get node reputation information
     * @param nodeId Node identifier
     * @return reputation Current PoR score (0-1000)
     * @return monitoringTrust Monitoring trust score (0-1000)
     * @return mlScore ML confidence score (0-1000)
     * @return lastUpdated Timestamp of last update
     */
    function getNodeReputation(string memory nodeId) 
        external 
        view 
        nodeRegistered(nodeId)
        returns (
            uint256 reputation,
            uint256 monitoringTrust,
            uint256 mlScore,
            uint256 lastUpdated
        )
    {
        Node storage node = nodes[nodeId];
        return (
            node.reputation,
            node.monitoringTrust,
            node.mlScore,
            node.lastUpdated
        );
    }
    
    /**
     * @dev Get node statistics
     * @param nodeId Node identifier
     * @return totalReports Total number of reports
     * @return successfulReports Number of successful reports
     * @return successRate Success rate as percentage (0-100)
     */
    function getNodeStats(string memory nodeId) 
        external 
        view 
        nodeRegistered(nodeId)
        returns (
            uint256 totalReports,
            uint256 successfulReports,
            uint256 successRate
        )
    {
        Node storage node = nodes[nodeId];
        uint256 rate = node.totalReports > 0 ? 
            (node.successfulReports * 100) / node.totalReports : 0;
        
        return (
            node.totalReports,
            node.successfulReports,
            rate
        );
    }
    
    /**
     * @dev Check if a node is registered
     * @param nodeId Node identifier
     * @return isRegistered True if node is registered
     */
    function isNodeRegistered(string memory nodeId) external view returns (bool isRegistered) {
        return nodes[nodeId].isRegistered;
    }
    
    /**
     * @dev Get all registered node IDs
     * @return Array of node IDs
     */
    function getAllNodes() external view returns (string[] memory) {
        return registeredNodes;
    }
    
    /**
     * @dev Get total number of registered nodes
     * @return Number of registered nodes
     */
    function getNodeCount() external view returns (uint256) {
        return registeredNodes.length;
    }
    
    /**
     * @dev Get top N nodes by reputation
     * @param n Number of top nodes to return
     * @return nodeIds Array of node IDs
     * @return reputations Array of reputation scores
     */
    function getTopNodes(uint256 n) external view returns (string[] memory nodeIds, uint256[] memory reputations) {
        require(n <= registeredNodes.length, "N cannot exceed total nodes");
        
        // Create temporary arrays for sorting
        string[] memory tempNodeIds = new string[](registeredNodes.length);
        uint256[] memory tempReputations = new uint256[](registeredNodes.length);
        
        // Copy data
        for (uint256 i = 0; i < registeredNodes.length; i++) {
            tempNodeIds[i] = registeredNodes[i];
            tempReputations[i] = nodes[registeredNodes[i]].reputation;
        }
        
        // Simple bubble sort (for demonstration - in production, use more efficient sorting)
        for (uint256 i = 0; i < tempReputations.length; i++) {
            for (uint256 j = i + 1; j < tempReputations.length; j++) {
                if (tempReputations[i] < tempReputations[j]) {
                    // Swap
                    string memory tempId = tempNodeIds[i];
                    tempNodeIds[i] = tempNodeIds[j];
                    tempNodeIds[j] = tempId;
                    
                    uint256 tempRep = tempReputations[i];
                    tempReputations[i] = tempReputations[j];
                    tempReputations[j] = tempRep;
                }
            }
        }
        
        // Return top N
        nodeIds = new string[](n);
        reputations = new uint256[](n);
        
        for (uint256 i = 0; i < n; i++) {
            nodeIds[i] = tempNodeIds[i];
            reputations[i] = tempReputations[i];
        }
    }
    
    /**
     * @dev Transfer ownership of the contract
     * @param newOwner Address of the new owner
     */
    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "New owner cannot be zero address");
        owner = newOwner;
    }
    
    /**
     * @dev Emergency function to remove a node (owner only)
     * @param nodeId Node identifier to remove
     */
    function removeNode(string memory nodeId) external onlyOwner nodeRegistered(nodeId) {
        // Find and remove from registeredNodes array
        for (uint256 i = 0; i < registeredNodes.length; i++) {
            if (keccak256(bytes(registeredNodes[i])) == keccak256(bytes(nodeId))) {
                // Move last element to current position
                registeredNodes[i] = registeredNodes[registeredNodes.length - 1];
                // Remove last element
                registeredNodes.pop();
                break;
            }
        }
        
        // Delete node mapping
        delete nodes[nodeId];
    }
}
