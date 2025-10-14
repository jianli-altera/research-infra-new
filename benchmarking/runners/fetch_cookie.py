import asyncio
import os

from playwright.async_api import Page, async_playwright
from benchmarking.runners.browser_utils import (
    build_browser_context,
    page_retry,
    wait_for_loading,
)


@page_retry
async def click_sign_in(page: Page):
    await page.keyboard.press("Escape")
    await asyncio.sleep(1)
    await page.keyboard.press("Escape")

    await page.click("button:has-text('Sign in')", timeout=1000)
    await asyncio.sleep(1)
    await page.click("text=Sign in with email", timeout=1000)


@page_retry
async def fill_email_and_password(page: Page, auth_email: str, auth_password: str):
    if not auth_email or not auth_password:
        raise Exception(
            "BETTER_AUTH_EMAIL and BETTER_AUTH_PASSWORD must be set in environment"
        )
    await page.fill("input[type='email']", auth_email)
    await page.fill("input[type='password']", auth_password)
    await page.click("button[data-testid='email-auth-submit-button']", timeout=1000)


async def get_better_auth_cookie(
    login_url: str,
    vercel_bypass_header: str | None = os.getenv("VERCEL_BYPASS_HEADER"),
    auth_email: str | None = os.getenv("BETTER_AUTH_EMAIL"),
    auth_password: str | None = os.getenv("BETTER_AUTH_PASSWORD"),
    *,
    video_dir: str | None = None,
):
    # spin up browserbase session
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context_config = await build_browser_context(video_dir=video_dir)
        context = await browser.new_context(**context_config)
        print(f"Getting better auth cookie for {login_url}")
        await context.set_extra_http_headers(
            {
                "x-vercel-protection-bypass": vercel_bypass_header,
                "x-vercel-set-bypass-cookie": "true",
            }
        )

        page = await context.new_page()
        await page.goto(login_url)

        await wait_for_loading(page)
        await asyncio.sleep(5)

        await click_sign_in(page)
        await asyncio.sleep(1)

        await fill_email_and_password(page, auth_email, auth_password)
        await asyncio.sleep(5)

        # get cookies
        cookies = await page.context.cookies()
        for cookie in cookies:
            if cookie["name"] == "better-auth.session_token":
                print(f"Found better auth cookie: {cookie['value']}")
                return cookie["value"]

    return None
