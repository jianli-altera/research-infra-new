#!/usr/bin/env python3
"""
Research Agent Loop - Multi-agent system for conducting research tasks.

This module implements a research-focused multi-agent workflow using LangGraph
with proper handoffs between agents: InitialPlanAgent → ActorAgent → CodingAgent → UpdatePlanAgent
"""

from __future__ import annotations

import logging
from typing import Dict, List, Any, Optional, TypedDict, Annotated
from pathlib import Path

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import add_messages
from langchain_anthropic import ChatAnthropic

from fundamental_ocean.analyze.constants import (
    RECOMMENDED_PROMPT_PREFIX,
    dynamic_actor_agent_system_prompt,
    dynamic_update_plan_system_prompt
)
from fundamental_ocean.analyze.agent_tools import TOOLS

logger = logging.getLogger(__name__)


class ResearchContext(TypedDict):
    """Context for the research agent loop."""
    instruction: str
    benchmark_run_id: str
    task_id: str
    old_plan: Optional[str]
    research_files: List[str]
    current_findings: List[str]
    research_plan: Optional[str]
    findings: List[str]


class ResearchAgentState(TypedDict):
    """State for the research agent loop."""
    messages: Annotated[List[BaseMessage], add_messages]
    context: ResearchContext
    current_agent: str
    research_plan: Optional[str]
    findings: List[str]


class ResearchAgentLoop:
    """Multi-agent research system using proper LangGraph multi-agent pattern."""
    
    def __init__(self, model_name: str = "claude-sonnet-4-5-20250929"):
        self.model_name = model_name
        self.llm = ChatAnthropic(
            model=model_name,
            temperature=0,
            max_tokens=4000
        )
        # Create the research workflow graph
        self.graph = self._build_graph()

    
    def _build_graph(self) -> StateGraph:
        """Build the research agent workflow graph using proper multi-agent pattern."""
        workflow = StateGraph(ResearchAgentState)
        
        # Add agent nodes (these will be simple functions, not create_react_agent)
        workflow.add_node("initial_plan_agent", self._initial_plan_agent)
        workflow.add_node("actor_agent", self._actor_agent)
        workflow.add_node("coding_agent", self._coding_agent)
        workflow.add_node("update_plan_agent", self._update_plan_agent)
        
        # Define the workflow with handoffs
        workflow.set_entry_point("initial_plan_agent")
        
        # Initial plan agent can handoff to actor agent
        workflow.add_edge("initial_plan_agent", "actor_agent")
        
        # Actor agent can handoff to coding agent or update plan agent
        workflow.add_conditional_edges(
            "actor_agent",
            self._should_handoff_to_coding,
            {
                "coding": "coding_agent",
                "update_plan": "update_plan_agent",
                "end": END
            }
        )
        
        # Coding agent hands off back to actor agent
        workflow.add_edge("coding_agent", "actor_agent")
        
        # Update plan agent hands off back to actor agent
        workflow.add_edge("update_plan_agent", "actor_agent")
        
        # Compile the workflow
        return workflow.compile(checkpointer=MemorySaver())
    
    def _get_initial_plan_prompt(self) -> str:
        """Get the system prompt for the initial plan agent."""
        return f"""{RECOMMENDED_PROMPT_PREFIX}

You are a world expert at analyzing a situation to derive facts, and plan accordingly towards solving a task.

Your task is to create a comprehensive research plan for the given instruction.

Create a detailed plan that includes:
1. Key research questions to answer
2. Information sources to investigate
3. Analysis steps to follow
4. Expected deliverables

Format your plan clearly and provide actionable steps."""

    def _get_actor_agent_prompt(self) -> str:
        """Get the system prompt for the actor agent."""
        prompt = dynamic_actor_agent_system_prompt("", "")
        return prompt

    def _get_coding_agent_prompt(self) -> str:
        """Get the system prompt for the coding agent."""
        prompt = f"""{RECOMMENDED_PROMPT_PREFIX}

You are a coding specialist who can execute code and analyze results.

Your capabilities:
- Execute Python code using the run_code tool
- Use the reason_tool for complex reasoning problems
- Analyze code outputs and provide insights
- Debug and fix code issues

When you receive a coding task:
1. Analyze the requirements
2. Write appropriate code
3. Execute the code using run_code
4. Analyze the results
5. Provide insights and recommendations

Always use the available tools to execute code and reason through problems."""
        return prompt

    def _get_update_plan_prompt(self) -> str:
        """Get the system prompt for the update plan agent."""
        prompt = dynamic_update_plan_system_prompt("", "", list(TOOLS.keys()))
        return prompt
    
    def _run_summary_analysis(self, state: ResearchAgentState) -> None:
        """Run SQL templates deterministically and save results."""
        try:
            from fundamental_ocean.analyze.constants import SQL_TEMPLATES
            
            instruction = state["context"]["instruction"]
            benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
            all_results = []
            
            import_result = TOOLS["run_code"].invoke({
                "code": "from fundamental_ocean.core.ocean import Ocean",
                "language": "python"
            })
                
            # Create Ocean instance
            ocean_result = TOOLS["run_code"].invoke({
                "code": "ocean = Ocean()",
                "language": "python"
            })

            for template_name, template_query in SQL_TEMPLATES.items():
                # Format the query with benchmark_run_id
                formatted_query = template_query.format(benchmark_run_id=benchmark_run_id)
                
                # Execute the SQL query
                sql_result = TOOLS["run_code"].invoke({
                    "code": f"ocean.db.execute({formatted_query.replace(chr(10), ' ')!r})",
                    "language": "python"
                })
                
                # Store result for this template
                template_result = {
                    "template_name": template_name,
                    "query": formatted_query,
                    "result": sql_result
                }
                all_results.append(template_result)
                
            # Create comprehensive content with all results
            content = f"""

            **Benchmark Run ID:** `{benchmark_run_id}`
            **Analysis Timestamp:** {__import__('datetime').datetime.now().isoformat()}
            **Total Templates Executed:** {len(SQL_TEMPLATES)}

            """
            
            for i, result in enumerate(all_results, 1):
                content += f"""## {i}. {result['template_name'].replace('_', ' ').title()}

            **Results:**
            ```
            {result['result']}
            ```

            ---

            """
            
            save_result = TOOLS["write_file"].invoke({
                "content": content,
                "filename": "database_analysis_results.md",
                "benchmark_run_id": benchmark_run_id
            })
            
            state["findings"].append(f"Database analysis completed with {len(SQL_TEMPLATES)} templates: {save_result}")
            
        except Exception as e:
            state["findings"].append(f"Error running SQL templates: {str(e)}")
    
    def _run_per_task_analysis(self, state: ResearchAgentState) -> None:
        """Run task-specific analysis templates for detailed task analysis."""
        try:
            instruction = state["context"]["instruction"]
            benchmark_run_id = state["context"].get("benchmark_run_id", "unknown_benchmark")
            task_id = state["context"].get("task_id", "unknown_task")
            
            logger.info(f"Running task analysis for task_id: {task_id}, benchmark_run_id: {benchmark_run_id}")
            
            import_result = TOOLS["run_code"].invoke({
                "code": "from fundamental_ocean.core.ocean import Ocean",
                "language": "python"
            })
                
            # Create Ocean instance
            ocean_result = TOOLS["run_code"].invoke({
                "code": "ocean = Ocean()",
                "language": "python"
            })

            # Query executions for the specific task
            executions = TOOLS["run_code"].invoke({
                "code": f"ocean.executions.query(benchmark_run_id='{benchmark_run_id}', task_id='{task_id}')",
                "language": "python"
            })

            logger.info(f"Executions: {executions}")
            
            save_result = TOOLS["write_file"].invoke({
                "content": executions,
                "filename": f"task_analysis_{task_id}.md",
                "benchmark_run_id": benchmark_run_id
            })

            state["findings"].append(f"Task analysis completed for task {task_id}")
            state["findings"].append(f"Executions: {executions}")
            state["findings"].append(f"Verification results: {executions}")
            
        except Exception as e:
            state["findings"].append(f"Error running task analysis templates: {str(e)}")
    
    def _initial_plan_agent(self, state: ResearchAgentState) -> ResearchAgentState:
        """Initial plan agent - runs SQL templates and creates a research plan."""
        
        instruction = state["context"]["instruction"]
        
        # Detect instruction type and run appropriate SQL templates
        if instruction.startswith("Analyze the benchmark run"):
            # Summary analysis - run deterministic SQL templates
            logger.info("Detected summary analysis - running SQL_TEMPLATES")
            self._run_summary_analysis(state)
        elif instruction.startswith("Analyze the task") and "for benchmark run" in instruction:
            # Task-specific analysis - run task analysis templates
            logger.info("Detected task analysis - running task-specific analysis")
            self._run_per_task_analysis(state)
        else:
            # Default behavior - run SQL templates
            logger.info("Default analysis - running SQL_TEMPLATES")
            self._run_summary_analysis(state)
        
        # Then create the research plan
        prompt = self._get_initial_plan_prompt()
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"Create a research plan for: {instruction}")
        ]
        
        response = self.llm.invoke(messages)
        state["research_plan"] = response.content
        state["messages"].append(response)
        
        return state
    
    def _actor_agent(self, state: ResearchAgentState) -> ResearchAgentState:
        """Actor agent - gathers information using tools."""
        
        instruction = state["context"]["instruction"]
        prompt = dynamic_actor_agent_system_prompt(instruction, "")
        
        # Use tools to gather information
        try:
            # The actor agent can now focus on other information gathering tasks
            # since SQL templates are already run in the initial planning phase
            
            # Add any additional tool usage here as needed
            state["findings"].append("Actor agent completed information gathering phase")
            
        except Exception as e:
            state["findings"].append(f"Error in tool usage: {str(e)}")
        
        return state
    
    def _coding_agent(self, state: ResearchAgentState) -> ResearchAgentState:
        """Coding agent - executes code and analyzes results."""
        
        prompt = self._get_coding_agent_prompt()
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content="Execute code to analyze the research data")
        ]
        
        response = self.llm.invoke(messages)
        state["findings"].append(f"Code analysis: {response.content}")
        state["messages"].append(response)
        
        return state
    
    def _update_plan_agent(self, state: ResearchAgentState) -> ResearchAgentState:
        """Update plan agent - updates the research plan based on findings."""
        
        instruction = state["context"]["instruction"]
        old_plan = state["research_plan"] or ""
        tools = list(TOOLS.keys())
        
        prompt = dynamic_update_plan_system_prompt(instruction, old_plan, tools)
        
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content="Update the research plan based on current findings")
        ]
        
        response = self.llm.invoke(messages)
        state["research_plan"] = response.content
        state["messages"].append(response)
        
        return state

    def _should_handoff_to_coding(self, state: ResearchAgentState) -> str:
        """Determine if actor agent should handoff to coding agent or update plan agent."""
        # Simple logic: alternate between coding and update plan
        findings = state.get("findings", [])
        
        if len(findings) < 2:
            return "coding"
        elif len(findings) < 4:
            return "update_plan"
        else:
            return "end"
    
    def process(self, instruction: str, research_files: List[str] = None, benchmark_run_id: str = "unknown_benchmark", task_id: str = "unknown_task") -> Dict[str, Any]:
        """
        Process a research instruction through the research agent loop.
        
        Args:
            instruction: The research instruction or query
            research_files: List of files to analyze (optional)
            benchmark_run_id: The benchmark run ID for organizing files
        
        Returns:
            Dictionary containing research findings and metadata
        """
        try:
            # Create initial state
            initial_state = {
                "messages": [HumanMessage(content=instruction)],
                "context": {
                    "instruction": instruction,
                    "benchmark_run_id": benchmark_run_id,
                    "task_id": task_id,
                    "old_plan": None,
                    "research_files": research_files or [],
                    "current_findings": [],
                    "research_plan": None,
                    "findings": []
                },
                "current_agent": "initial_plan_agent",
                "research_plan": None,
                "findings": []
            }
            
            # Create config with thread_id for the checkpointer
            config = {"configurable": {"thread_id": "research_session"}}
            
            # Execute the research workflow
            result = self.graph.invoke(initial_state, config=config)
            
            # Extract findings from the conversation
            findings = result.get("findings", [])
            
            return {
                "instruction": instruction,
                "findings": findings,
                "research_files": research_files or [],
                "status": "completed"
            }
            
        except Exception as e:
            logger.error(f"Error in research agent loop: {e}")
            return {
                "instruction": instruction,
                "findings": [f"Research failed: {str(e)}"],
                "research_files": research_files or [],
                "status": "error"
            }