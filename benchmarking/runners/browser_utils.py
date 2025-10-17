import logging
from typing import Callable, List

from playwright.async_api import Page
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)


def page_retry(func: Callable) -> Callable:
    """Decorator for common authentication retry logic"""
    return retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=15),
        after=lambda retry_state: print(
            f"#{retry_state.attempt_number} retrying {retry_state.fn.__name__} "
            f"after {retry_state.seconds_since_start:.2f} seconds"
        ),
        retry=retry_if_exception_type(Exception),
    )(func)


@page_retry
async def wait_for_loading(page: Page):
    await page.wait_for_selector("text=Loading...", state="hidden", timeout=5000)


async def build_browser_context(video_dir: str | None = None):
    window_size = {"width": 1920, "height": 1080}
    context = {
        "viewport": window_size,
        "user_agent": "Shortcut Runner",
        "accept_downloads": True,
    }
    if video_dir:
        context["record_video_dir"] = video_dir
        context["record_video_size"] = window_size
    return context


def get_domain(url: str) -> str:
    return url.split("//")[1].split("/")[0]


@page_retry
async def upload_supplementary_files(page: Page, supplementary_file_paths: List[str]):
    try:
        async with page.expect_file_chooser() as fc_info:
            await page.locator("text=Attach Files").click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(supplementary_file_paths)
    except Exception as e:
        print(f"Error uploading supplementary files: {e}")
        raise e


@page_retry
async def file_upload(page: Page, input_file: str):
    try:
        async with page.expect_file_chooser() as fc_info:
            await page.locator("#inputFile").click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(input_file)
    except Exception as e:
        print(f"Error uploading input file: {e}")
        raise e


@page_retry
async def enter_user_query(page: Page, user_query: str):
    logging.info(f"Original query: {user_query}")
    await page.fill("#userQuery", user_query)
    # check that the user query is filled
    assert await page.locator("#userQuery").input_value() == user_query, (
        f"User query not filled: {await page.locator('#userQuery').input_value()}"
    )
