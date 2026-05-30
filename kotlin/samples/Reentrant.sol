// SPDX-License-Identifier: MIT
// Deliberately vulnerable DAO-style reentrancy sample.
pragma solidity ^0.7.0;

contract ReentrantDAO {
    mapping(address => uint256) public balances;

    function deposit() public payable {
        balances[msg.sender] += msg.value;
    }

    // VULN: external call before state update.
    function withdraw(uint256 amount) public {
        require(balances[msg.sender] >= amount, "insufficient");
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");
        balances[msg.sender] -= amount;
    }

    function balanceOf(address who) public view returns (uint256) {
        return balances[who];
    }
}
