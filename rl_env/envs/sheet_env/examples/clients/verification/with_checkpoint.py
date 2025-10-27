"""
Verify checkpoint from agent using VerificationClient.

This example demonstrates how to verify in-memory checkpoint bytes without saving to disk.
"""
import asyncio
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.verification import VerificationClient

# Configuration - modify these to use different services
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
VERIFICATION_BASE_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
BEARER_TOKEN = "iloveshortcutai"
CHECKPOINT_ID = "tool-call-123"  # The tool_call_id from a previous agent execution
TASK_ID = "task-001"


async def main():
    # Get checkpoint from agent
    agent = AgentClient(
        base_url=AGENT_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    print(f"Fetching checkpoint: {CHECKPOINT_ID}")
    checkpoint_bytes = await agent.get_checkpoint(CHECKPOINT_ID)

    if not checkpoint_bytes:
        print("No checkpoint found")
        await agent.close()
        return

    print(f"Checkpoint size: {len(checkpoint_bytes)} bytes")

    # Verify without saving to disk
    verification = VerificationClient(
        base_url=VERIFICATION_BASE_URL,
        bearer_token=BEARER_TOKEN
    )

    print(f"Verifying checkpoint for task {TASK_ID}...")
    result = await verification.verify_with_bytes(
        task_id=TASK_ID,
        file_bytes=checkpoint_bytes
    )

    print(f"\nResults:")
    print(f"  Score: {result.score}")
    print(f"  Success: {result.success}")

    await agent.close()
    await verification.close()


if __name__ == "__main__":
    asyncio.run(main())
