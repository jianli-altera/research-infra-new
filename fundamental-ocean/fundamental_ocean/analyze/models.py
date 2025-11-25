from pydantic import BaseModel
from typing import Optional


class KrakenAnalysisRequest(BaseModel):
    """Request model for Kraken Agent analysis."""

    command: str
    trace_id: Optional[str] = None
    model_name: str = "claude-sonnet-4-5-20250929"


class KrakenAnalysisResponse(BaseModel):
    """Response model for Kraken Agent analysis."""

    success: bool
    result: str
    error: Optional[str] = None
