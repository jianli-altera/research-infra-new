import asyncio
import os

if __name__ == "__main__":
    VERCEL_BYPASS_HEADER = os.getenv("VERCEL_BYPASS_HEADER")
    print(f"VERCEL_BYPASS_HEADER: {VERCEL_BYPASS_HEADER}")

    from benchmarking.runners.fetch_cookie import get_better_auth_cookie
    from benchmarking.runners.playwright_runner import ShortcutRunner

    url = "https://www.tryshortcut.ai"  # you have to keep www.
    url = "https://staging.tryshortcut.ai"

    async def main():
        session_cookie = await get_better_auth_cookie(
            url,
            vercel_bypass_header=VERCEL_BYPASS_HEADER,
            auth_email=os.getenv("BETTER_AUTH_EMAIL"),
            auth_password=os.getenv("BETTER_AUTH_PASSWORD"),
        )
        print(f"session_cookie: {session_cookie}")
        runner = ShortcutRunner(
            # session_cookie="GgEVG2IpJEWTmzzifYB93ZAFVptzgthO.23CsugXVTj7%2BHeig6A%2F4bVE0Y21%2F9EvSEGhFIyh8ndg%3D",
            session_cookie=session_cookie,
            vercel_bypass_header=VERCEL_BYPASS_HEADER,
            test_url=url,
            headless=False,  # Set to True for headless mode
            record_video=True,  # Enable video recording
            video_dir="session_videos",  # Custom video directory
        )

        result = await runner.run(
            user_query="#create 10 fibonacci numbers\n\n##OK",
            input_file="/Users/feitongyang/Altera/shortcut/bg_agent/cli/shortcut_runner/empty_file.xlsx",
            supplementary_file_paths=[],
            task_name="test_run",
        )

        print(f"Result: {result}")
        if "video_file" in result:
            print(f"Video saved to: {result['video_file']}")

    asyncio.run(main())
