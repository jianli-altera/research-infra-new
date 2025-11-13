"""Configuration classes for Shortcut SDK."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field, field_validator

if TYPE_CHECKING:
    from shortcut_sdk.client import WorkbookClient


class WorkbookClientConfig(BaseModel):
    """Configuration for WorkbookClient creation.

    This configuration object can be passed to load test functions and operations
    to avoid parameter drilling through multiple layers.

    Example:
        >>> # Create config
        >>> config = WorkbookClientConfig(
        ...     base_url="http://localhost:3000/api",
        ...     spreadsheet_type="spreadjs",
        ...     api_url="https://staging.tryshortcut.ai",
        ...     agent_url="https://staging-agent.fundamentalresearch.ai"
        ... )
        >>>
        >>> # Use with operations
        >>> run_load_test(client_config=config, ...)
        >>>
        >>> # Or create client directly
        >>> with config.create_client() as client:
        ...     client.execute("...")
    """

    base_url: str = Field(
        ...,
        description="Base URL of the headless server",
        examples=["http://localhost:3000/api", "https://staging.tryshortcut.ai/api"],
    )

    spreadsheet_type: Literal["spreadjs", "headless-spreadjs"] = Field(
        default="spreadjs",
        description="Type of spreadsheet engine to use",
    )

    api_url: str | None = Field(
        default=None,
        description="API URL for the session (required for spreadjs type)",
        examples=["https://staging.tryshortcut.ai"],
    )

    agent_url: str | None = Field(
        default=None,
        description="Agent URL for processing queries",
        examples=["https://staging-agent.fundamentalresearch.ai"],
    )

    @field_validator("base_url", "api_url", "agent_url")
    @classmethod
    def strip_trailing_slash(cls, v: str | None) -> str | None:
        """Strip trailing slashes from URLs for consistency."""
        if v is not None:
            return v.rstrip("/")
        return v

    def create_client(self, session_id: str | None = None) -> "WorkbookClient":
        """Create a new WorkbookClient with this configuration.

        Args:
            session_id: Optional session ID to reuse existing session

        Returns:
            Configured WorkbookClient instance

        Example:
            >>> config = WorkbookClientConfig(base_url="http://localhost:3000/api")
            >>> with config.create_client() as client:
            ...     result = client.execute("...")
        """
        from shortcut_sdk.client import WorkbookClient

        return WorkbookClient(
            base_url=self.base_url,
            session_id=session_id,
            spreadsheet_type=self.spreadsheet_type,
            api_url=self.api_url,
            agent_url=self.agent_url,
        )

    model_config = {
        "frozen": True,  # Make immutable
    }
