# #!/usr/bin/env python3
# # ruff: noqa: F401

# """
# Simple Official Script - Direct Channel Usage

# Uses official LangGraph channels directly without complex internal APIs.
# This is the cleanest way to use official LangGraph functions.
# """

# import asyncio

# from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
# from langgraph._internal._config import ensure_config
# from langgraph.prebuilt import ToolNode

# from agent.prompts.api_reference import API_REFERENCE
# from agent.state import AgentState

# # from agent.tools import all_tools
# from agent.tools.execute_code import execute_code_tool
# from rl_env.envs.spreadsheet_env import SpreadsheetEnv

# user_query = "make Sheet3 the first sheet"
# file_uploads = []
# workbook_summary = 'Workbook: Workbook: Book1\n\nSheets: Sheet1, Sheet2, Sheet3\n\n\n\nText Values in Worksheet: Sheet1\nUsed Range: A1:A1\n\nNo text values found in the worksheet.\nCharts: No charts found\nTables: No tables found\n\n\n\nText Values in Worksheet: Sheet2\nUsed Range: A1:A1\n\nSample of text values: \nA1: "S"\nCharts: No charts found\nTables: No tables found\n\n\n\nText Values in Worksheet: Sheet3\nUsed Range: A1:A1\n\nNo text values found in the worksheet.\nCharts: No charts found\nTables: No tables found\n\n'
# human_message = HumanMessage(
#     content=user_query,
#     id="6b6fac92-d31a-4de4-8047-75ad8c10146a",
#     additional_kwargs={
#         "query": user_query,
#         "file_uploads": file_uploads,
#         "workbook_summary": workbook_summary,
#     },
# )

# history = []
# all_tools = [execute_code_tool]
# config = ensure_config()
# spreadsheet_env = SpreadsheetEnv(None)
# config = {"configurable": {"spreadsheet_env": spreadsheet_env}}

# get_workbook_summary = spreadsheet_env.get_workbook_summary


# input_messages = history + [human_message]

# print(f"workbook_summary: {workbook_summary}")
