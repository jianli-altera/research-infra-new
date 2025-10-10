#!/usr/bin/env python3
# ruff: noqa: F401

"""
Simple Official Script - Direct Channel Usage

Uses official LangGraph channels directly without complex internal APIs.
This is the cleanest way to use official LangGraph functions.
"""

import asyncio
import os
import uuid

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph._internal._config import ensure_config
from langgraph.prebuilt import ToolNode

from agent.prompts.api_reference import API_REFERENCE
from agent.state import AgentState
from rl_env.agent_tool_patch.execute_code import execute_code_tool
from rl_env.envs.spreadsheet_env import SpreadsheetEnv

# from rl_env.tools.execute_code import execute_code_tool

RUN_ID = os.environ.get("RUN_ID") or str(uuid.uuid4())
TASK_ID = os.environ.get("TASK_ID") or "Task_3"
print(f"RUN_ID: {RUN_ID}, TASK_ID: {TASK_ID}")
# TODO: we probably should move this out of the first cell
spreadsheet_env = SpreadsheetEnv(task_id=TASK_ID, session_id=RUN_ID)
print(f"spreadsheet_env: {spreadsheet_env.base_url}")
# NOTE: ok, this becomes weird
success = await spreadsheet_env.setup(timeout_seconds=120)
if not success:
    raise Exception("Failed to setup spreadsheet environment")

all_tools = [execute_code_tool]
config = ensure_config()

task_definition = await spreadsheet_env.get_task_definition()
print(f"task_definition: {task_definition}")
history = []
user_query = task_definition.get("user_query", "MOCK QUERY:make Sheet3 the first sheet")
file_uploads = task_definition.get("supplementary_files", [])
workbook_summary = await spreadsheet_env.get_workbook_summary()
init_message_id = str(uuid.uuid4())
additional_kwargs = {
    "query": user_query,
    "file_uploads": file_uploads,
    "workbook_summary": workbook_summary,
}
print(f"additional_kwargs: {additional_kwargs}")
human_message = HumanMessage(
    content=user_query,
    id=init_message_id,
    additional_kwargs=additional_kwargs,
)
print(f"human_message: {human_message}")

config = {"configurable": {"spreadsheet_env": spreadsheet_env}}

get_workbook_summary = spreadsheet_env.get_workbook_summary


input_messages = history + [human_message]

# NOTE: this is very ugly below
first_cell_code = f"""<code>
#!/usr/bin/env python3

\"\"\"
Simple Official Script - Direct Channel Usage

Uses official LangGraph channels directly without complex internal APIs.
This is the cleanest way to use official LangGraph functions.
"\"\"
from agent.utils import get_workbook_summary
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage

user_query = \'{user_query}\'
file_uploads = {file_uploads}
workbook_summary = get_workbook_summary(\"initial.xlsx\")
human_message = HumanMessage(
    content=user_query,
    id="{init_message_id}",
    additional_kwargs={{'query': user_query, 'file_uploads': file_uploads, 'workbook_summary': workbook_summary}}
)
input_messages = history + [human_message]


from langgraph._internal._config import ensure_config

from langgraph.prebuilt import ToolNode
from agent.tools import all_tools
config = ensure_config()
from agent.prompts.api_reference import API_REFERENCE
print(f"workbook_summary: {{workbook_summary}}")
</code>"""

first_cell_output = f"""```
workbook_summary: {workbook_summary}
```"""

print("<first_cell_code>")
print(first_cell_code)
print("</first_cell_code>")

print("<first_cell_output>")
print(first_cell_output)
print("</first_cell_output>")
