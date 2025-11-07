"""Test Better Stack API connection."""

from monitoring.betterstack.config import BetterStackClient


def test_connection() -> bool:
    """
    Test Better Stack API connection.

    Returns:
        True if connection successful, False otherwise
    """
    try:
        client = BetterStackClient()
        print("Monitors:", client.list_monitors())
        print("Heartbeats:", client.list_heartbeats())
        print("✓ Better Stack API connection successful")
        return True
    except Exception as e:
        print(f"✗ Better Stack API connection failed: {e}")
        return False


if __name__ == "__main__":
    test_connection()
