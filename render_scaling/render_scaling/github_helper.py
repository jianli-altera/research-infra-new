"""GitHub helper for parsing PR URLs and fetching PR details."""

import os
import re

import httpx
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class GitHubError(Exception):
    """Exception raised for GitHub API errors."""

    pass


def parse_pr_url(pr_url: str) -> tuple[str, str, int]:
    """
    Parse a GitHub PR URL to extract owner, repo, and PR number.

    Args:
        pr_url: GitHub PR URL (e.g., https://github.com/lyfegame/longcut/pull/773)

    Returns:
        Tuple of (owner, repo, pr_number)

    Raises:
        ValueError: If URL format is invalid
    """
    # Match: https://github.com/{owner}/{repo}/pull/{number}
    pattern = r"https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)"
    match = re.match(pattern, pr_url)

    if not match:
        raise ValueError(
            f"Invalid GitHub PR URL format. Expected: https://github.com/owner/repo/pull/123, got: {pr_url}"
        )

    owner, repo, pr_number_str = match.groups()
    return owner, repo, int(pr_number_str)


async def fetch_pr_details(owner: str, repo: str, pr_number: int) -> dict:
    """
    Fetch PR details from GitHub API.

    Args:
        owner: Repository owner
        repo: Repository name
        pr_number: Pull request number

    Returns:
        Dict with PR details including 'branch' (head ref)

    Raises:
        GitHubError: If API request fails
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"

    # Build headers
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "render-scaling-api",
    }

    # Add GitHub token if available (required for private repos)
    github_token = os.environ.get("GITHUB_TOKEN")
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    async with httpx.AsyncClient() as client:
        response = await client.get(
            url,
            headers=headers,
            timeout=10.0,
        )

        if response.status_code == 404:
            raise GitHubError(
                "GitHub API error: 404 - PR not found. If this is a private repo, make sure GITHUB_TOKEN is set."
            )
        elif response.status_code != 200:
            raise GitHubError(
                f"GitHub API error: {response.status_code} - {response.text}"
            )

        data = response.json()

        return {
            "branch": data["head"]["ref"],
            "repo_url": data["head"]["repo"]["clone_url"],
            "title": data["title"],
            "state": data["state"],
        }


async def get_pr_info_from_url(pr_url: str) -> tuple[int, str, str]:
    """
    Get PR number, branch, and repo URL from a GitHub PR URL.

    Args:
        pr_url: GitHub PR URL

    Returns:
        Tuple of (pr_number, branch, repo_url)

    Raises:
        ValueError: If URL format is invalid
        GitHubError: If API request fails
    """
    owner, repo, pr_number = parse_pr_url(pr_url)
    pr_details = await fetch_pr_details(owner, repo, pr_number)

    return pr_number, pr_details["branch"], pr_details["repo_url"]
