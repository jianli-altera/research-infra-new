from pydantic import BaseModel


# NOTE: this should mirror server.services.models.ClientToolResult from longcug
class ClientToolResult(BaseModel):
    content: dict  # Tool results to return to the agent
    artifact: dict | None = None  # Additional artifacts not shown the agent
