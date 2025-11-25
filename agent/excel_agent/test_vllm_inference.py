"""Simple test script for vLLM inference endpoint."""

import asyncio
from openai import AsyncOpenAI


async def test_inference():
    """Test the vLLM inference endpoint with a simple request."""

    # Initialize client
    client = AsyncOpenAI(
        api_key="dummy-key",  # Not needed for custom endpoints
        base_url="https://fairies-training2--vllm-inference-serve.modal.run/v1",
    )

    # Simple test message
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {
            "role": "user",
            "content": "Write a Python function to calculate fibonacci numbers.",
        },
    ]

    print("Sending request to vLLM endpoint...")
    print(f"Messages: {messages}\n")

    try:
        response = await client.chat.completions.create(
            model="llm",
            messages=messages,
            temperature=0.7,
            max_tokens=500,
        )

        print("✅ Success! Response received:")
        print("-" * 80)
        print(response.choices[0].message.content)
        print("-" * 80)
        print(f"\nModel used: {response.model}")
        print(
            f"Tokens used: {response.usage.total_tokens if response.usage else 'N/A'}"
        )

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(test_inference())
