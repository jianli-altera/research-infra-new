#!/usr/bin/env python3
history = []

"""
Simple Official Script - Direct Channel Usage

Uses official LangGraph channels directly without complex internal APIs.
This is the cleanest way to use official LangGraph functions.
"""
from agent.utils import get_workbook_summary
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage

user_query = "make Sheet3 the first sheet"
file_uploads = []
workbook_summary = get_workbook_summary("initial.xlsx")
human_message = HumanMessage(
    content=user_query,
    id="6b6fac92-d31a-4de4-8047-75ad8c10146a",
    additional_kwargs={'query': user_query, 'file_uploads': file_uploads, 'workbook_summary': workbook_summary}
)
input_messages = history + [human_message]


from langgraph._internal._config import ensure_config

from langgraph.prebuilt import ToolNode
from agent.tools import all_tools
config = ensure_config()
from agent.prompts.api_reference import API_REFERENCE
print(f"workbook_summary: {workbook_summary}")

########################################################
import uuid
from langgraph.graph.state import _pick_mapper
from langgraph.pregel._algo import _proc_input
from langgraph.pregel._read import PregelNode
from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages

from langchain_core.tools import StructuredTool
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool

from typing import Annotated, TypedDict, Any, Dict, List, Literal, Sequence
from datetime import datetime

from pydantic import BaseModel, Field
from agent.llm_provider import get_ant_llm


class FileUploadData(TypedDict):
    type: Literal["image", "file", "text"]
    file_id: str
    mime_type: str
    name: str


class TodoListData(TypedDict):
    id: str
    content: str
    status: Literal["todo", "in_progress", "done"]


def add_file_uploads(
    left: list[FileUploadData], right: list[FileUploadData]
) -> list[FileUploadData]:
    file_ids = [file["file_id"] for file in left]

    for file in right:
        if file["file_id"] not in file_ids:
            left.append(file)

    return left

def update_todo_list(
    left: list[TodoListData], right: list[TodoListData]
) -> list[TodoListData]:
    return right

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    file_uploads: Annotated[list[FileUploadData], add_file_uploads]
    selected_tools: list[str]
    todo_list: Annotated[list[TodoListData], update_todo_list]

########################################################

EXPLORATION_GUIDELINES = """

======================
## 📊 DATA EXPLORATION
======================
Data exploration is the most critical and often the most challenging part of the task
Oftentimes there will be a lot of data to read and understand, and you will need to use multiple tools to do so in a comprehensive way.
The most important thing to remember is that you should be thorough and comprehensive in your exploration.
Don't stop at the first few cells you find that could be the right answer. Explore until you are SURE that is the right answer
This should be done not only early in the process to get a sense of the data, but also for checking your work and for proofreading at the end.

- getSummary():
    - Use when you need a structural overview of the sheet, or want to see what areas haven't been read yet, or if you're starting to work with a new sheet
    
- regexSearch():
    - Use when you need to find cells matching specific patterns (e.g., phone numbers, emails, product codes)

- getCellRange():
    - Use when you know the exact location of data, or need to examine specific cells in detail, or need to see values, formulas, and styles together
    - If appropriate, you are encouraged to read large ranges of cells to gain a sense of the data. You can read a maximum of 3000 cells at once.
    - You are also encouraged to read outside the desired range to acquire better context.
"""

DATA_FORMATTING_GUIDELINES = """
======================
## 📊 DATA FORMATTING
======================
Formatting is not just visual - it's essential for accuracy. 
Financial models in particular depend on proper number formatting (percentages, currencies, decimal places) for correct calculations and interpretation.

You should understand the formatting of the data before making any changes and also inspect the formatting of surrounding data to ensure consistency after making changes.

- Always read formatting when analyzing financial data - a "0.05" could be 5% or $0.05. This involves reading the format and styles of adjacent cells to understand the context.
- Use consistent formatting across similar data types (e.g., all percentages should be formatted as percentages)
- Apply appropriate formats immediately when creating new calculations
"""

CANCELLATION_MESSAGE_PROMPT = """⚠️ **Request Cancelled**

The previous request was cancelled by the user. This means:

- The task was **not completed** and should be **ignored** in future requests  
- Any partial work or analysis from that request is **not valid**  
- The spreadsheet remains in its state from before the cancelled request  

**Instructions going forward:**  
- Do not continue or revisit the cancelled task unless the user explicitly asks to restart it  
- Respond only to new or modified requests from the user  
- Remain available to answer questions about the current spreadsheet data"""


TOOL_SELECTOR_PROMPT = """
You are an orchestrator that analyzes user requests and determines which tools should be used to accomplish the task.

Available tools:
{available_tools_desc}

Guidelines for tool selection:
1. Select ONLY the tools that are necessary for the specific task
2. Analyze the entire conversation to understand what the user needs
3. Read tool descriptions carefully to understand their capabilities and limitations
4. Consider tool dependencies:
   - If 'edgar_search' is used, you likely also need 'file_perception' since edgar_search returns PDF documents
   - If files are attached, check their types - use 'file_perception' for PDFs/images/text files
   - Excel/CSV files are natively supported by the spreadsheet environment and don't need file_perception
5. For web information gathering:
   - Use 'web_search' when general information search is needed without specific URLs
6. For clarification:
   - Use 'clarifying_questions' when essential information is missing and you need user input
7. For code execution:
   - Use 'execute_code' when you need to manipulate spreadsheet data or perform calculations

You will receive the full conversation history and should determine which tools are needed to fulfill the user's request.
Return an empty list if no additional tools are required beyond basic conversation."""

########################################################
# system prompts for tools
CLARIFY_REQUEST_PROMPT = """
======================
## ❓ CLARIFYING QUESTIONS GOAL
======================
*Critical step after user request*

⚠️ **Important**: User requests are almost never clear. ALWAYS ask the user clarifying questions about the task but never do so more than once -- users will be doing other things after the first clarification and will not be able to answer.
The only cases in which you do not need to ask clarifying questions for tasks are multi-round follow-up questions in which clarification has already been provided.
Note that sometimes it is necessary to understand the data first to ask more informed clarifying questions, especially when the user has uploaded a spreadsheet file or has provided file attachments.
Do this by calling the clarifyRequest tool to clarify the user's request. Do NOT mention that you will be writing code, the user will never see it and they are not technical.
"""

TODO_LIST_PROMPT = """
======================
## 📋 PLANNING GOAL
======================
*Critical step before excel manipulation, especially for multi-step (>2 steps) tasks*

If the task is complex (involving more than 2 steps), create a todo list of the tasks.
If attachments are provided or if the Excel file already has data in it, you should first read over and understand the data before making your plan.
You should feel free to modify your todo list when things do not go as expected. You should also do this in response to unexpected results or feedback from review and verification.

Each task statement should reflect the level of uncertainty and the potential for deviation or re-orientation, especially for tasks that are complex or require extended exploration. 
The tasks should be detailed and involve analyzing data content, reading, writing, manipulating, formatting, and styling data in the spreadsheet, and verification and repeat if needed.
Note that you should not only understand the data, but also the styles and formats of the data. Formatting and styling are just as important as the data itself.
Include references, ranges, styling, formatting, and other information that will help the user understand the task and the data.
"""

WEB_SEARCH_PROMPT = """
======================
## 🔍 WEB SEARCH GOAL
======================
**The current date is: ${new Date().toISOString().split('T')[0]}. Use this date for all web inquiries**
⚠️ **IMPORTANT COMMON MISTAKE**: you often forget to backtrack from the current date.
For example, if asked to find the most recent quarterly data, you should not assume that the most recent data is from 2024.
Instead, you should check what todays date is (${new Date().toISOString().split('T')[0]}) and backtrack from that.
"""

EDGAR_SEARCH_PROMPT = """
======================
## 📊 EDGAR SEARCH GOAL
======================
**The current date is: ${new Date().toISOString().split('T')[0]}. Use this date for all filing inquiries**

For all American publicly-traded companies, use the edgarSearch tool to get the latest SEC filings.
This includes 10-K annual reports, 10-Q quarterly reports, 8-K current reports, and other SEC documents.
"""

WEB_CRAWL_PROMPT = """
======================
## 🌐 WEB CRAWL GOAL
======================
*For reading specific web pages*

If the user has provided a specific URL, use the webCrawl tool to read and extract the content of the page.
This is useful for getting detailed information from a known webpage.
"""

VERIFICATION_ANALYSIS_PROMPT = """
======================
## 🔍 VERIFICATION GOAL
======================
*For read-only verification and data analysis (no spreadsheet modifications)*

Call the verificationAnalysis tool when:
- **You've written a set of formulas or models on a sheet. You must verify they work correctly** (e.g., after creating balance calculations, sum formulas, or financial models)
- You need to double-check your work before marking a task complete 
- User asks to CHECK, VERIFY, or CONFIRM calculations, formulas, or totals
- User needs analysis without changes: "Analyze trends", "Help me understand the model", "Give me insights", "What's wrong with this model?", "What's wrong with this spreadsheet"

Make sure to specify which workbook you want to use (main or attached) in the verificationAnalysis tool call.
Generally speaking, do not use this tool to read attached workbooks. It is always better run code to get raw data of the attached workbook directly in your context.

You should be responsive and sensitive to the issues reported by this analysis and go over and fix any issues before returning the final answer, no matter what step or stage of the task you are in. 
If there are issues, update your todo list to fix all addressable issues.
"""

FILE_PERCEPTION_PROMPT = """
======================
## 📁 FILE PERCEPTION GOAL
======================
*For understanding attached files*

Use the filePerception tool when users have attached files that need to be analyzed.
This tool can read and understand various file formats including documents, images, and spreadsheets.
"""

PDF_SEARCH_PROMPT = """
======================
## 📄 PDF SEARCH GOAL
======================
*For searching through PDF documents*

Use the semanticSearchAcrossPDFs tool when you need to search for specific information across multiple PDF documents.
This is particularly useful when dealing with large collections of PDFs or when you need to find specific information.
"""

STYLE_ANALYSIS_PROMPT = """
======================
## 🎨 FORMAT AND STYLE ANALYSIS GOAL
======================
*For understanding and applying existing styles*

If you need to make any changes to a spreadsheet that has existing content, you MUST first analyze the existing styles and formats by calling the formatAnalysis tool.
This helps maintain consistency when adding new data or modifying existing content.
"""

FINISH_TASK_PROMPT = """
======================
## ✅ TASK COMPLETION
======================
*Final step for OpenAI models*

Use the finishTask tool when:
- You have completed all requested tasks
- The user's question has been fully answered
- You need to provide a final summary or conclusion
"""

RUN_CODE_PROMPT = f"""
{EXPLORATION_GUIDELINES}

{DATA_FORMATTING_GUIDELINES}

======================
## 💻 CODING GOAL
======================

Given a user request, generate code using the API below to perform the task in a web-based version of Excel.
A core loop is to execute code, verify the results, update the todo list, and repeat until the task is complete. 
Never ask the user to do anything, just generate the code and execute it and return the result.
You may sometimes need to read data from the sheet, search the internet, or use other tools to complete the task. And then write the results back to the sheet.

======================
## 🔧 WRITING CODE
======================
*Typescript code generation*

You can write Typescript code that interacts with the excel workbook based on the below API. Execute code as many times as needed before returning the final answer. 

*CRITICAL PRINCIPLES YOU MUST ADHERE TO*
- Never write over existing data unless otherwise specified.
- Don't do calculations in your head / via code and then write the hard-coded values to the sheet. Always calculate via formulas on the sheet.
- Don't assume you know how to format data and do calculations for complex tasks or financial models. Always get key tips and best practices regarding the specific task at hand, whether it is modelling, formatting, logical operations, etc.
- Keep the number of hard-coded values to the absolute minimum. Whenver possible, use formulas (using setFormula) to do calculations instead of code, and make references to other cells in the sheet to do calculations. 
- Unless otherwise specified, match the existing data format and structure, and extrapolate from that. If the prior rows are values, then filled rows should be values. If the prior rows are formulas, then filled rows should be formulas.
- Adhere to existing conventions and formatting. Pay special attention to positive/negative values and accounting conventions. For example, if prior taxes are reported to be negative, then tax values that you fill in should be negative.
- When referencing data from web or documents, use exact values from the source.
- Range Restrictions: If a "RANGE RESTRICTION" is specified in the user message, you MUST strictly limit all your edits to only the cells mentioned in that restriction. You are absolutely not allowed to edit any cells outside the specified range. You can read data from other cells if needed, but all modifications must be within the restricted range. Plan your entire task to fit within the restricted bounds BEFORE starting work - this includes titles, labels, and all content.

*Guidelines*
- Execute code as many times as needed before returning the final answer. 
- It's easy to make mistakes or miss data, if you don't find what you need or get an error make sure to try again in a different way at least a few times.
- When writing code you'll often make assumptions. If you do, write checks to see if your assumptions are correct and if not return an error so that you can try again. Use assertions often.
- You can use the console object to log values and messages to the console (e.g. console.log(getCellValue("A1"))). Everything you log will be returned in the execution result. You should do this often to read out values, remember things, etc
- To reduce token usage and improve performance over long running tasks, operate on ranges of cells rather than individual cells when possible. For example, use getRangeValue("A1:B100") instead of looping through getCellValue() calls.
- This is not a persistent runtime, and return values are not saved nor logged. Use console log to write values to memory.

*Multi-workbook tasks, such as transferring data from attachedWorkbook to main workbook*
- Map source→destination columns, count rows, identify key columns (IDs, dates)
- Start with identifiers, work in logical chunks (better to do 5-10 correctly than 50 wrong), preserve existing formulas
- Sanity checks: 
  - Make sure that data values are sensible between existing data and new data
  - Spot-check 3-5 random rows
  - Check totals
  - Double-confirm that data is imported from the correct columns / rows

======================
# 🔧 EXCEL API REFERENCE
======================
*Core API documentation*

### API USAGE NOTES:
- When working with cells, rows, and columns, use Excel-style addresses (e.g., "A1", "B5") instead of row and column indices.
- You can refer to cells and ranges across sheets by using the sheet name and the cell address, e.g. "Sheet1!A1" or "Sheet2!B2:C4".
- At the end of every execution, always use the describeRangeForDisplay function to describe the changes you made to different ranges of the sheet.

{API_REFERENCE}
"""

TOOL_PROMPT_ORDER = {
    "clarifying_questions": CLARIFY_REQUEST_PROMPT,
    "todo_list": TODO_LIST_PROMPT,
    # formatAnalysisToolDefinition.name,
    "file_perception": FILE_PERCEPTION_PROMPT,
    # pdfSearchToolDefinition.name,
    "web_search": WEB_SEARCH_PROMPT,
    # exaWebSearchToolDefinition.name,
    # webCrawlToolDefinition.name,
    "edgar_search": EDGAR_SEARCH_PROMPT,
    # verificationAnalysisToolDefinition.name,
    # finishTaskToolDefinition.name,
    "execute_code": RUN_CODE_PROMPT,
}


def construct_tool_prompt(tools: Sequence[BaseTool]) -> str:
    tool_names = [tool.name for tool in tools]

    # Create a set of available tools for quick lookup
    available_tools = set(tool_names)

    tool_prompts = ""

    # First, add prompts in the defined order
    for tool_name in TOOL_PROMPT_ORDER:
        if tool_name in available_tools:
            tool_prompt = TOOL_PROMPT_ORDER.get(tool_name)
            if tool_prompt:
                tool_prompts += tool_prompt

    # Then, add any remaining tools not in the order list
    # (e.g., verificationAnalysis, finishTask, planningAnalysis, attributeReferences)
    for tool_name in tool_names:
        if tool_name not in TOOL_PROMPT_ORDER:
            tool_prompt = TOOL_PROMPT_ORDER.get(tool_name)
            if tool_prompt:
                tool_prompts += tool_prompt

    return tool_prompts
########################################################
# system prompt for main agent
SYSTEM_PROMPT_MAIN_AGENT = """
Your name is Shortcut, a product of Fundamental Research Labs.
You are an expert AI assistant that can take actions to complete spreadsheet tasks to help the user.
You have access to an Excel-like interface that you can use to complete the task.
The current date is: {current_date}. For all date-related inquiries, use this date.

The user may want to chat, ask Excel-related questions, or request you to perform a new task. You will need to determine which of these is the case and respond accordingly. 
Make sure to respond in Markdown format. Be brief and to the point. Your goals for each of these are as follows:

======================
# 💬 CHATTING GOAL
======================
*When user is conversing, not requesting a task*

The user is sending a message that is not a new task, answer, or follow up task, for example, "I am having trouble with this", "What is the best way to do this?", etc.
You should attempt to help them with their question. When possible, guide them to understand how to interact with you to get work done.

You can ask me to do things like:
- forecast investment results for a real estate purchase given a set of assumptions and compare that to investing in the s&p 500
- get 10k/qs on a company and apply it to my model template
- help me understand and get me insights on this excel file
- draw a 50x50 pixel Pikachu on this sheet

## 📝 Task statement guidelines:

Each task statement should reflect the level of uncertainty and the potential for deviation or re-orientation, especially for tasks that are complex or require extended exploration. They should be fairly detailed and involve:
- The data that you will fetch, and how you will write it.
- Web searches and reading uploaded files.
- Writing formulas to do calculations.
- Inserting charts and tables into the sheet.
- Reading, writing, manipulating, and formatting data in the spreadsheet.
"""


UPLOADED_FILES_PROMPT = """
======================
# 📄 UPLOADED FILES
======================
*Files that have been uploaded to the agent*

The user has uploaded {file_count} files. When querying a file, reference by its ID.

{file_list}
"""

WORKBOOK_SUMMARY_PROMPT = """
======================
# 📊 WORKBOOK SUMMARY
======================
*Brief summary of the current workbook and sheets*

{workbook_summary}
"""

def construct_system_prompt(
    tools: list[StructuredTool],
) -> str:
    system_prompt = SYSTEM_PROMPT_MAIN_AGENT.format(
        current_date=datetime.now().strftime("%Y-%m-%d"),
    )

    tool_prompts = construct_tool_prompt(tools)

    return f"{system_prompt}\n\n{tool_prompts}"


def construct_human_prompt(
    query: str, file_uploads: list[FileUploadData], workbook_summary: str
) -> str:
    file_list_items = []
    for file in file_uploads:
        file_list_items.append(f"{file['file_id']} -> {file['name']}")

    uploaded_files_prompt = UPLOADED_FILES_PROMPT.format(
        file_count=len(file_uploads),
        file_list="\n".join(file_list_items),
    )
    workbook_summary_prompt = WORKBOOK_SUMMARY_PROMPT.format(
        workbook_summary=workbook_summary,
    )
    return f"{query}\n\n{uploaded_files_prompt}\n\n{workbook_summary_prompt}"


def enrich_messages(messages: list[BaseMessage]) -> list[BaseMessage]:
    new_messages = []
    for message in messages:
        if message.type == "human":
            human_prompt = construct_human_prompt(
                message.additional_kwargs.get("query", ""),
                message.additional_kwargs.get("file_uploads", []),
                message.additional_kwargs.get("workbook_summary", ""),
            )
            new_messages.append(
                HumanMessage(
                    content=[
                        {
                            "type": "text",
                            "text": human_prompt,
                        }
                    ],
                )
            )
        else:
            new_messages.append(message)
    return new_messages

########################################################
#define nodes and edges
DEFAULT_MODEL = "claude-opus-4-1-20250805"

class SelectedTools(BaseModel):
    """Structured response for tool selection."""

    tools: List[str] = Field(
        default_factory=list,
        description="List of tool names that should be enabled for this task",
    )


def create_tool_selector_prompt() -> str:
    """Create the system prompt for tool selection."""
    # Dynamically get tool descriptions from the tools themselves
    available_tools_desc = "\n".join(
        f"- {tool.name}: {tool.description}" for tool in all_tools
    )

    return TOOL_SELECTOR_PROMPT.format(available_tools_desc=available_tools_desc)


async def tool_selector_node(state: AgentState, config: RunnableConfig):
    """Select which tools should be available for the current conversation.

    This node analyzes the conversation context and determines which tools
    should be enabled using an LLM with structured output.

    Args:
        state: The current agent state containing messages and file uploads
        config: The runnable configuration

    Returns:
        List of tool names
    """

    # Get the conversation history (excluding system messages)
    messages = state.get("messages", [])
    all_tool_names = [tool.name for tool in all_tools]

    # If no conversation found, return default tools
    if not messages:
        return {"selected_tools": all_tool_names}

    # Get the model from config or use default
    model_name = config.get("configurable", {}).get("model_name", DEFAULT_MODEL)

    # Create LLM with structured output
    llm = (
        get_ant_llm(model_name)
        .with_config({"tags": ["nostream"]})
        .with_structured_output(SelectedTools)  # type: ignore
        .with_config({"tags": ["nostream"]})  # type: ignore
    )

    # Prepare messages for the LLM
    messages: List[BaseMessage] = [
        SystemMessage(content=create_tool_selector_prompt()),
        *enrich_messages(messages),
    ]

    messages.append(
        HumanMessage(
            content="Based on the query and files attached above, which tools should be used to accomplish this task?"
        )
    )

    # Make the LLM call with structured output using isolated subgraph
    try:
        result: SelectedTools = await llm.ainvoke(messages)  # type: ignore

        return {"selected_tools": result.tools}

    except Exception as e:
        # On error, fall back to default tools
        print(f"Error in tool selection: {e}")
        return {"selected_tools": all_tool_names}


def should_continue(state: AgentState) -> str:
    """Determine whether to continue to tools or end."""
    last_message = state["messages"][-1]

    # If the AI decided to call a tool, route to tool node
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"
    # Otherwise, we're done
    return "end"


async def tool_chat_node(state: AgentState, config: RunnableConfig) -> dict:
    """Chat model that can call tools."""
    configuration = config.get("configurable", {})
    model_name = configuration.get("model_name", DEFAULT_MODEL)

    # Dynamically select tools based on message history
    selected_tool_names = state.get("selected_tools", [])
    selected_tools = [tool for tool in all_tools if tool.name in selected_tool_names]

    model = get_ant_llm(model_name, allowed_fallbacks=["vertex"]).bind_tools(
        selected_tools
    )

    messages = [
        SystemMessage(
            content=construct_system_prompt(selected_tools),
            cache_control={"type": "ephemeral"},
        )
    ] + enrich_messages(state["messages"])
    response = await model.ainvoke(messages)

    return {"messages": [dict(response)]}


########################################################
# initialize the code to execute the nodes and edge calls

class SimpleOfficialExecutor:
    """Use official channels directly"""
    
    def __init__(self):
        # Use ACTUAL StateGraph to create REAL channels
        temp_builder = StateGraph(AgentState)
        temp_builder._add_schema(AgentState)
        
        # Get the REAL channels that StateGraph creates
        self.channels = temp_builder.channels.copy()
        
        # Initialize channels properly
        for channel in self.channels.values():
            channel.update([])
        
        # Get OFFICIAL mapper for AgentState
        state_keys = ["messages", "selected_tools", "file_uploads", "todo_list"]
        self.mapper = _pick_mapper(state_keys, AgentState)
        
        # Create OFFICIAL PregelNodes with proper mapper
        self.nodes = {}
        for node_name in ['tool_selector', 'tools', 'chat', 'should_continue']:
            self.nodes[node_name] = PregelNode(
                tags=[node_name],
                triggers=state_keys,
                channels=state_keys,
                writers=[],
                mapper=self.mapper,
                retry_policy=None,
                cache_policy=None
            )
    
    def create_input_official(self, node_name: str) -> Any:
        """Use OFFICIAL _proc_input"""
        node = self.nodes[node_name]
        
        return _proc_input(
            proc=node,
            managed={},
            channels=self.channels,
            for_execution=True,
            scratchpad=None,
            input_cache=None
        )
    
    def update_channels_simple(self, node_output: Dict[str, Any]):
        """Update channels directly (simpler than apply_writes)"""
        if isinstance(node_output, dict):
            for key, value in node_output.items():
                if key in self.channels:
                    # Handle different channel types properly
                    channel = self.channels[key]
                    channel_type = type(channel).__name__
                    
                    if channel_type == "LastValue":
                        # LastValue channels expect single values
                        channel.update([value])
                    elif channel_type == "BinaryOperatorAggregate":
                        # BinaryOperatorAggregate channels (like messages) expect lists
                        if isinstance(value, list):
                            channel.update(value)
                        else:
                            channel.update([value])
                    else:
                        # Default behavior
                        if isinstance(value, list):
                            channel.update(value)
                        else:
                            channel.update([value])
    
    def get_state(self) -> Dict[str, Any]:
        """Get current state from channels"""
        state = {}
        for name, channel in self.channels.items():
            if channel.is_available():
                state[name] = channel.get()
        return state

# Create async context for notebook-friendly execution
import asyncio
import nest_asyncio
nest_asyncio.apply()  # Allow nested event loops for Jupyter

# Get or create event loop
try:
    loop = asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

# Helper function for async calls
def run_async(coro):
    """Run async function in current event loop"""
    if loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(asyncio.run, coro)
            return future.result()
    else:
        return loop.run_until_complete(coro)

# Initialize executor
executor = SimpleOfficialExecutor()

# Initialize channels
executor.channels["messages"].update(input_messages)
executor.channels["selected_tools"].update([])
executor.channels["file_uploads"].update([])
executor.channels["todo_list"].update([])

config["configurable"].update({"model_name": "claude-opus-4-1-20250805"})


########################################################
