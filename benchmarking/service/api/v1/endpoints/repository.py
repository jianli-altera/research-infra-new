"""Repository endpoints for fetching PR information from GitHub."""

import logging
import os
from typing import Optional

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from benchmarking.service.auth import AuthenticationError, require_auth

router = APIRouter()


@router.get("/pull-requests")
async def get_pull_requests(authorization: Optional[str] = Header(None)):
    """
    Fetch open pull requests from the lyfegame/shortcut repository.

    Returns:
        List of PR objects with number, title, head branch, and other metadata
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        # Get GitHub token from environment (will be provided by Modal secret)
        github_token = os.environ.get("GITHUB_TOKEN")
        if not github_token:
            return JSONResponse(
                status_code=500, content={"error": "GitHub token not configured"}
            )

        # Fetch pull requests from GitHub API
        import httpx

        headers = {
            "Authorization": f"Bearer {github_token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        # GitHub API endpoints
        repo_owner = "lyfegame"
        repo_name = "shortcut"
        repo_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}"
        pulls_url = f"{repo_url}/pulls"

        async with httpx.AsyncClient() as client:
            # First, fetch the repository info to get the default branch
            repo_response = await client.get(repo_url, headers=headers)

            if repo_response.status_code == 404:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": f"Repository {repo_owner}/{repo_name} not found or not accessible"
                    },
                )
            elif repo_response.status_code == 401:
                return JSONResponse(
                    status_code=500,
                    content={"error": "GitHub authentication failed. Invalid token."},
                )
            elif repo_response.status_code != 200:
                return JSONResponse(
                    status_code=500,
                    content={
                        "error": f"GitHub API error: {repo_response.status_code}",
                        "details": repo_response.text,
                    },
                )

            repo_data = repo_response.json()
            default_branch = repo_data.get("default_branch", "main")

            # Then fetch open PRs, sorted by most recently updated
            prs_response = await client.get(
                pulls_url,
                headers=headers,
                params={
                    "state": "open",
                    "sort": "updated",
                    "direction": "desc",
                    "per_page": 50,  # Limit to 50 most recent PRs
                },
            )

            if prs_response.status_code != 200:
                return JSONResponse(
                    status_code=500,
                    content={
                        "error": f"GitHub API error fetching PRs: {prs_response.status_code}",
                        "details": prs_response.text,
                    },
                )

            prs_data = prs_response.json()

            # Start with the default branch as the first option
            branches_and_prs = [
                {
                    "number": None,  # No PR number for default branch
                    "title": f"{default_branch} (default branch)",
                    "branch": default_branch,
                    "author": None,
                    "updated_at": None,
                    "draft": False,
                    "url": f"https://github.com/{repo_owner}/{repo_name}/tree/{default_branch}",
                    "is_default_branch": True,
                }
            ]

            # Add all PRs
            branches_and_prs.extend(
                [
                    {
                        "number": pr["number"],
                        "title": pr["title"],
                        "branch": pr["head"]["ref"],
                        "author": pr["user"]["login"],
                        "updated_at": pr["updated_at"],
                        "draft": pr.get("draft", False),
                        "url": pr["html_url"],
                        "is_default_branch": False,
                    }
                    for pr in prs_data
                ]
            )

            logging.info(
                f"Fetched default branch '{default_branch}' and {len(prs_data)} open PRs from {repo_owner}/{repo_name}"
            )

            return JSONResponse(
                status_code=200,
                content={
                    "repository": f"{repo_owner}/{repo_name}",
                    "default_branch": default_branch,
                    "pull_requests": branches_and_prs,
                    "count": len(branches_and_prs),
                },
            )

    except Exception as e:
        logging.error(f"Error fetching pull requests: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to fetch pull requests: {str(e)}"},
        )
