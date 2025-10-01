import json

from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, StructuredTool
from langgraph.types import Command
from pydantic import BaseModel, Field
from typing_extensions import Annotated

DESCRIPTION = """
The code to execute written as an async javascript function. This code will have access to all the objects and methods mentioned earlier. 
Use the workbook global object to access the spreadsheet. Structure this as an individual function that can be executed that returns a value that you want to return. 
You can print to the console to debug and log values. Start the code with "async function execute() {" and end with "}"
It should have the following signature:
async function execute(): Promise<void>
"""


class ExecuteCodeInput(BaseModel):
    description: str = Field(
        description="A short one-sentence description of what the code does, starting with a gerund (e.g., 'Adding...', 'Fetching...', 'Updating...', 'Calculating...').",
        examples=["Adding Sheet2 to workbook"],
        min_length=1,
    )
    code: str = Field(
        description="The JavaScript code to execute. Must be a non-empty async function.",
        min_length=1,
    )
    tool_call_id: Annotated[str, InjectedToolCallId]


async def execute_code(
    description: str,
    code: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
    config: RunnableConfig,
) -> Command:
    """Execute the given code and return the result."""
    try:
        cfg = config.get("configurable", {})
    except AttributeError:
        cfg = getattr(config, "configurable", {}) or {}

    excel_env = cfg.get("spreadsheet_env")
    if not excel_env:
        raise ValueError(
            f"Excel session not found in config, I found this instead: {config}\ncontext: {cfg}\nexcel_env: {excel_env}"
        )
    # so if the execute_command can match redis
    code_result = await excel_env.execute_command(code)

    result = code_result

    tool_message = ToolMessage(
        content=json.dumps(result.content),
        tool_call_id=tool_call_id,
        name="execute_code",
        additional_kwargs=result.artifact or {},
    )
    return Command(update={"messages": [tool_message]})


execute_code_tool = StructuredTool.from_function(
    name="execute_code",
    description=DESCRIPTION,
    coroutine=execute_code,
    args_schema=ExecuteCodeInput,
)
