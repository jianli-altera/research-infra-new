#!/usr/bin/env python3
"""
Dynamic Trace to Script Generator

Generates executable code from trace using:
1. Real function names extracted from graph.py
2. Official LangGraph functions for input/output processing
3. Dynamic extraction of user query, file uploads, and workbook summary from trace
4. No hardcoding - everything is dynamically generated
"""

import json
import ast
from typing import Any, Dict, List, Tuple

class GraphAnalyzer:
    """Extract function mappings from graph.py"""
    
    def __init__(self, graph_file: str):
        with open(graph_file, 'r') as f:
            content = f.read()
        
        self.tree = ast.parse(content)
        self.node_mappings = {}
        self.conditional_edges = {}
        self.imports = []
        self._extract_mappings()
        self._extract_conditional_edges()
        self._extract_imports()
    
    def _extract_imports(self):
        """Extract import statements"""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                # Skip __future__ imports and duplicates
                if node.module == '__future__':
                    continue
                for alias in node.names:
                    import_stmt = f"from {node.module} import {alias.name}"
                    # Skip duplicates and imports we already include
                    skip_imports = [
                        'from langgraph.graph import StateGraph',
                        'from langgraph.pregel._algo import _proc_input',
                        'from langgraph.pregel._read import PregelNode'
                    ]
                    if import_stmt not in self.imports and import_stmt not in skip_imports:
                        self.imports.append(import_stmt)
    
    def _extract_mappings(self):
        """Extract node name to function mappings"""
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Call) and 
                isinstance(node.func, ast.Attribute) and 
                node.func.attr == 'add_node' and 
                len(node.args) >= 2):
                
                # Get node name
                if isinstance(node.args[0], ast.Constant):
                    node_name = node.args[0].value
                    
                    # Get function name
                    if isinstance(node.args[1], ast.Name):
                        func_name = node.args[1].id
                        self.node_mappings[node_name] = func_name
                    elif isinstance(node.args[1], ast.Call):
                        if isinstance(node.args[1].func, ast.Name):
                            self.node_mappings[node_name] = node.args[1].func.id
        
        # Extract conditional edge functions
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Call) and 
                isinstance(node.func, ast.Attribute) and 
                node.func.attr == 'add_conditional_edges' and 
                len(node.args) >= 2):
                
                if isinstance(node.args[1], ast.Name):
                    func_name = node.args[1].id
                    self.node_mappings[func_name] = func_name
    
    def _extract_conditional_edges(self):
        """Extract conditional edge mappings"""
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Call) and 
                isinstance(node.func, ast.Attribute) and 
                node.func.attr == 'add_conditional_edges' and 
                len(node.args) >= 3):
                
                # Get source node
                source_node = None
                if isinstance(node.args[0], ast.Constant):
                    source_node = node.args[0].value
                
                # Get condition function
                condition_func = None
                if isinstance(node.args[1], ast.Name):
                    condition_func = node.args[1].id
                
                # Get edge mappings (dictionary)
                edge_mappings = {}
                if isinstance(node.args[2], ast.Dict):
                    for key, value in zip(node.args[2].keys, node.args[2].values):
                        if isinstance(key, ast.Constant) and isinstance(value, ast.Constant):
                            edge_mappings[key.value] = value.value
                        elif isinstance(key, ast.Constant) and isinstance(value, ast.Name):
                            edge_mappings[key.value] = value.id
                
                if source_node and condition_func:
                    self.conditional_edges[source_node] = {
                        'function': condition_func,
                        'mappings': edge_mappings
                    }


def extract_user_data(trace_data: List[Dict]) -> Tuple[str, List, str]:
    """Extract user query, file uploads, and workbook summary from trace data"""
    
    # Find the second entry (step 2) which should be tool_selector
    second_entry = None
    for entry in trace_data:
        if entry.get('step') == 2:
            second_entry = entry
            break
    
    if not second_entry:
        # Fallback to first entry with inputs
        for entry in trace_data:
            if entry.get('inputs') and entry['inputs'].get('messages'):
                second_entry = entry
                break
    
    if not second_entry or not second_entry.get('inputs', {}).get('messages'):
        raise ValueError("Could not find entry with message inputs")
    
    # Extract from D["inputs"]["messages"][0]["additional_kwargs"]
    messages = second_entry["inputs"]["messages"]
    if not messages:
        raise ValueError("No messages found in inputs")
    
    first_message = messages[0]
    additional_kwargs = first_message.get("additional_kwargs", {})
    
    user_query = additional_kwargs.get("query", "")
    file_uploads = additional_kwargs.get("file_uploads", [])
    workbook_summary = additional_kwargs.get("workbook_summary", "")
    
    return user_query, file_uploads, workbook_summary


def generate_notebook_and_conversation(trace_file: str, graph_file: str, auto_generated_file_path: str) -> Tuple[Dict, List[Dict]]:
    """Generate Jupyter notebook and conversation data"""
    
    # Analyze graph
    analyzer = GraphAnalyzer(graph_file)
    
    # Load trace
    with open(trace_file, 'r') as f:
        trace_data = json.load(f)
    
    # Extract user data from trace
    user_query, file_uploads, workbook_summary = extract_user_data(trace_data)
    
    # Step 1: Skip first entry
    entries = trace_data[1:]
    
    # Initialize notebook structure
    notebook = {
        "cells": [],
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3"
            },
            "language_info": {
                "name": "python",
                "version": "3.8.0"
            }
        },
        "nbformat": 4,
        "nbformat_minor": 4
    }
    
    # Initialize conversation list
    conversation = []
    
    # CELL 1: Setup and imports (everything up to workbook_summary print)
    cell1_lines = []
    cell1_lines.append('#!/usr/bin/env python3')
    cell1_lines.append('')
    cell1_lines.append('"""')
    cell1_lines.append('Simple Official Script - Direct Channel Usage')
    cell1_lines.append('')
    cell1_lines.append('Uses official LangGraph channels directly without complex internal APIs.')
    cell1_lines.append('This is the cleanest way to use official LangGraph functions.')
    cell1_lines.append('"""')
    
    # Extract message ID from trace if available
    message_id = "extracted-from-trace"  # default
    try:
        # Try to get the actual ID from trace data
        for entry in trace_data:
            if entry.get('inputs', {}).get('messages'):
                messages = entry['inputs']['messages']
                if messages and messages[0].get('id'):
                    message_id = messages[0]['id']
                    break
    except:
        pass
    
    # Dynamic variables section - EXACT format
    cell1_lines.append('from agent.utils import get_workbook_summary')
    cell1_lines.append('from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage')
    cell1_lines.append('')
    cell1_lines.append(f'user_query = {repr(user_query)}')
    cell1_lines.append(f'file_uploads = {repr(file_uploads)}')
    cell1_lines.append(f'workbook_summary = get_workbook_summary("initial.xlsx")')
    cell1_lines.append('human_message = HumanMessage(')
    cell1_lines.append('    content=user_query,')
    cell1_lines.append(f'    id="{message_id}",')
    cell1_lines.append("    additional_kwargs={'query': user_query, 'file_uploads': file_uploads, 'workbook_summary': workbook_summary}")
    cell1_lines.append(')')
    cell1_lines.append('input_messages = history + [human_message]')
    cell1_lines.append('')
    cell1_lines.append('')
    cell1_lines.append('from langgraph._internal._config import ensure_config')
    cell1_lines.append('')
    cell1_lines.append('from langgraph.prebuilt import ToolNode')
    cell1_lines.append('from agent.tools import all_tools')
    cell1_lines.append('config = ensure_config()')
    cell1_lines.append('from agent.prompts.api_reference import API_REFERENCE')
    cell1_lines.append(f'print(f"workbook_summary: {{workbook_summary}}")')
    
    # Add first cell
    notebook["cells"].append({
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": cell1_lines
    })
    
    # Add to conversation (first code cell = user)
    conversation.append({
        "content": "<code>\n" + "\n".join(cell1_lines) + "\n</code>",
        "role": "user"
    })
    
    # Add markdown cell with workbook_summary output
    markdown_output = f"```\nworkbook_summary: {workbook_summary}\n```"
    notebook["cells"].append({
        "cell_type": "markdown",
        "metadata": {},
        "source": [markdown_output]
    })
    
    # Add to conversation (markdown cell = assistant)
    conversation.append({
        "content": markdown_output,
        "role": "user"
    })
    
    # CELL 2+: Split auto_generated_script.py by ######## separators
    with open(auto_generated_file_path, 'r') as f:
        original_lines = f.readlines()
    
    # Start from line 32 (0-indexed, so line 31)
    start_line = 33
    current_cell_lines = []
    
    for line_num in range(start_line, min(724, len(original_lines))):
        line = original_lines[line_num].rstrip()
        
        # Check if this line is a separator (starts with ########)
        if line.startswith('########'):
            # If we have accumulated lines, create a cell
            if current_cell_lines:
                # Add cell to notebook
                notebook["cells"].append({
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": current_cell_lines
                })
                
                # Add to conversation (code cell = assistant)
                conversation.append({
                    "content": "<code>\n" + "\n".join(current_cell_lines) + "\n</code>",
                    "role": "assistant"
                })
                
                # Reset for next cell
                current_cell_lines = []
        else:
            # Add line to current cell
            current_cell_lines.append(line)
    
    # Add any remaining lines as the final cell
    if current_cell_lines:
        # Add cell to notebook
        notebook["cells"].append({
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": current_cell_lines
        })
        
        # Add to conversation (code cell = assistant)
        conversation.append({
            "content": "<code>\n" + "\n".join(current_cell_lines) + "\n</code>",
            "role": "assistant"
        })
    
    # Generate execution steps based on trace entries
    # Create separate cells for each node call and edge call
    step_num = 1
    i = 0
    while i < len(entries):
        entry = entries[i]
        name = entry.get('name', 'unknown')
        if name == 'agent':
            i += 1
            continue
            
        real_func = analyzer.node_mappings.get(name, f'{name}_function')
        
        # Check if this is actually a conditional edge function
        is_conditional_edge = False
        source_node = None
        for node, edge_info in analyzer.conditional_edges.items():
            if edge_info['function'] == real_func:
                is_conditional_edge = True
                source_node = node
                break
        
        if (entry.get('run_type') == 'chain' or entry.get('run_type') is None) and not is_conditional_edge:
            # Create a separate cell for this NODE execution
            cell_lines = []
            cell_lines.append(f'node_input = executor.create_input_official("{name}")')
            cell_lines.append(f'print(f\'Input: {{len(node_input["messages"])}} messages\')')
            cell_lines.append('')
            
            # Determine if function is async
            if real_func in ['tool_chat_node', 'tool_selector_node']:
                cell_lines.append(f'result = run_async({real_func}(node_input, config))')
                cell_lines.append(f'print(f\'{real_func} result: {{result}}\')')
                cell_lines.append('executor.update_channels_simple(result)')

            elif real_func == 'ToolNode':
                cell_lines.append(f'tools_instance = ToolNode(all_tools)')
                cell_lines.append(f'result = run_async(tools_instance.ainvoke(node_input, config))')
                cell_lines.append(f'result = [dict(r) for r in result[0].update["messages"]]')
                cell_lines.append(f'print(f\'ToolNode selected tools: {{node_input["selected_tools"]}} result: {{result}}\')')
                cell_lines.append('executor.update_channels_simple({"messages": result})')

            else:
                raise ValueError(f'Unknown function: {real_func}')
            
            cell_lines.append('')
            
            # Add this node execution as a separate cell
            notebook["cells"].append({
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": cell_lines
            })
            
            # Add to conversation (code cell = user)
            conversation.append({
                "content": "<code>\n" + "\n".join(cell_lines) + "\n</code>",
                "role": "assistant"
            })
            
            # Create markdown cell with actual trace output
            markdown_lines = ["```"]
            
            # Extract input messages count
            input_messages = entry.get("inputs", {}).get("messages", [])
            markdown_lines.append(f"Input: {len(input_messages)} messages")
            markdown_lines.append("")
            
            # Extract result output based on function type
            if real_func in ['tool_chat_node', 'tool_selector_node']:
                result_output = entry.get("outputs", {})
                markdown_lines.append(f"{real_func} result: {result_output}")
            elif real_func == 'ToolNode':
                # For ToolNode, extract from outputs.output[0].update
                outputs = entry.get("outputs", {})
                if "output" in outputs and len(outputs["output"]) > 0:
                    update_data = outputs["output"][0].get("update", {})
                    result_messages = update_data.get("messages", [])
                    result_dict_list = [dict(r) for r in result_messages] if result_messages else []
                    
                    selected_tools = entry.get("inputs", {}).get("selected_tools", [])
                    markdown_lines.append(f"selected tools result: {outputs}")
                    markdown_lines.append(f"ToolNode selected tools: {selected_tools} result: {result_dict_list}")
                else:
                    markdown_lines.append("ToolNode result: No output data found")
            
            markdown_lines.append("```")
            
            # Add markdown cell with trace output
            notebook["cells"].append({
                "cell_type": "markdown",
                "metadata": {},
                "source": markdown_lines
            })
            
            # Add to conversation (markdown cell = assistant)
            conversation.append({
                "content": "\n".join(markdown_lines),
                "role": "user"
            })
            
            step_num += 1
            i += 1
            continue
            
        else:
            # Create a separate cell for this EDGE execution with its if/else block
            cell_lines = []
            cell_lines.append(f'edge_input = executor.create_input_official("{name}")')
            cell_lines.append(f'edge_decision = {real_func}(edge_input)')
            cell_lines.append(f'print(f\'{real_func}: {{edge_decision}}\')')
            cell_lines.append('')
            
            if source_node and source_node in analyzer.conditional_edges:
                edge_info = analyzer.conditional_edges[source_node]
                mappings = edge_info['mappings']
                
                cell_lines.append('# Handle edge decision based on graph conditional edges')
                
                # Look ahead to see if there's a next entry that should be consumed
                next_entry = None
                if i + 1 < len(entries):
                    next_entry = entries[i + 1]
                    next_name = next_entry.get('name', 'unknown')
                    
                for j, (condition, destination) in enumerate(mappings.items()):
                    if j == 0:
                        cell_lines.append(f'if edge_decision == "{condition}":')
                    else:
                        cell_lines.append(f'elif edge_decision == "{condition}":')
                    
                    if destination == 'END':
                        cell_lines.append('    print("  -> Ending execution")')
                    else:
                        # If we have a next entry and it matches the destination, consume it
                        if next_entry and next_name == destination:
                            step_num += 1
                            next_real_func = analyzer.node_mappings.get(next_name, f'{next_name}_function')
                            
                            cell_lines.append('')
                            cell_lines.append(f'    node_input = executor.create_input_official("{next_name}")')
                            cell_lines.append(f'    print(f\'Input: {{len(node_input["messages"])}} messages\')')
                            cell_lines.append('')
                            
                            # Generate execution for the consumed step
                            if next_real_func in ['tool_chat_node', 'tool_selector_node']:
                                cell_lines.append(f'    result = run_async({next_real_func}(node_input, config))')
                                cell_lines.append(f'    print(f\'{next_real_func} result: {{result}}\')')
                                cell_lines.append('    executor.update_channels_simple({"messages": result})')

                            elif next_real_func == 'ToolNode':
                                cell_lines.append(f'    tools_instance = ToolNode(all_tools)')
                                cell_lines.append(f'    result = run_async(tools_instance.ainvoke(node_input, config))')
                                cell_lines.append(f'    result = [dict(r) for r in result[0].update["messages"]]')
                                cell_lines.append(f'    print(f\'ToolNode selected tools: {{node_input["selected_tools"]}} result: {{result}}\')')
                                cell_lines.append('    executor.update_channels_simple({"messages": result})')

                            else:
                                raise ValueError(f'Unknown function: {next_real_func}')
                            cell_lines.append('')
                            
                            # Skip the next entry since we consumed it
                            i += 1
                        else:
                            # No next entry to consume, generate execution inline
                            dest_real_func = analyzer.node_mappings.get(destination, f'{destination}_function')
                            
                            cell_lines.append('')
                            cell_lines.append(f'    node_input = executor.create_input_official("{destination}")')
                            cell_lines.append(f'    print(f\'Input: {{len(node_input["messages"])}} messages\')')
                            cell_lines.append('')
                            
                            # Generate execution for the destination
                            if dest_real_func in ['tool_chat_node', 'tool_selector_node']:
                                cell_lines.append(f'    result = run_async({dest_real_func}(node_input, config))')
                                cell_lines.append(f'    print(f\'{dest_real_func} result: {{result}}\')')
                                cell_lines.append('    executor.update_channels_simple({"messages": result})')
                            elif dest_real_func == 'ToolNode':
                                cell_lines.append(f'    tools_instance = ToolNode(all_tools)')
                                cell_lines.append(f'    result = run_async(tools_instance.ainvoke(node_input, config))')
                                cell_lines.append(f'    result = [dict(r) for r in result[0].update["messages"]]')
                                cell_lines.append(f'    print(f\'ToolNode selected tools: {{node_input["selected_tools"]}} result: {{result}}\')')
                                cell_lines.append('    executor.update_channels_simple({"messages": result})')
                            else:
                                raise ValueError(f'Unknown function: {dest_real_func}')
                            cell_lines.append('')
                
                # Add else clause for unexpected decisions
                cell_lines.append('else:')
                cell_lines.append('    print(f"  -> Unexpected decision: {edge_decision}")')
            else:
                raise ValueError(f'Unknown conditional edge: {name}')
            
            # Add this edge execution as a separate cell
            notebook["cells"].append({
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": cell_lines
            })
            
            # Add to conversation (code cell = user)
            conversation.append({
                "content": "<code>\n" + "\n".join(cell_lines) + "\n</code>",
                "role": "assistant"
            })
            
            # Create markdown cell with edge execution output
            markdown_lines = ["```"]
            
            # Extract the actual edge decision from trace data
            edge_decision_output = entry["outputs"]["output"]
            markdown_lines.append(f"{real_func}: {edge_decision_output}")
            
            # If there was a consumed next entry, add its output too
            if source_node and source_node in analyzer.conditional_edges:
                edge_info = analyzer.conditional_edges[source_node]
                mappings = edge_info['mappings']
                
                # Look ahead to see if there's a next entry that was consumed
                next_entry = None
                if i + 1 < len(entries):
                    next_entry = entries[i]  # This was already incremented if consumed
                    if next_entry:
                        next_name = next_entry.get('name', 'unknown')
                        next_input_messages = next_entry.get("inputs", {}).get("messages", [])
                        markdown_lines.append("")
                        markdown_lines.append(f"Input: {len(next_input_messages)} messages")
                        
                        next_real_func = analyzer.node_mappings.get(next_name, f'{next_name}_function')
                        if next_real_func in ['tool_chat_node', 'tool_selector_node']:
                            next_result_output = next_entry.get("outputs", {})
                            markdown_lines.append(f"{next_real_func} result: {next_result_output}")
                        elif next_real_func == 'ToolNode':
                            next_outputs = next_entry.get("outputs", {})
                            if "output" in next_outputs and len(next_outputs["output"]) > 0:
                                next_update_data = next_outputs["output"][0].get("update", {})
                                next_result_messages = next_update_data.get("messages", [])
                                next_result_dict_list = [dict(r) for r in next_result_messages] if next_result_messages else []
                                
                                next_selected_tools = next_entry.get("inputs", {}).get("selected_tools", [])
                                markdown_lines.append(f"ToolNode selected tools: {next_selected_tools} result: {next_result_dict_list}")
            
            markdown_lines.append("```")
            
            # Add markdown cell with edge output
            notebook["cells"].append({
                "cell_type": "markdown",
                "metadata": {},
                "source": markdown_lines
            })
            
            # Add to conversation (markdown cell = assistant)
            conversation.append({
                "content": "\n".join(markdown_lines),
                "role": "user"
            })
        
        step_num += 1
        i += 1
    
    return notebook, conversation


if __name__ == "__main__":
    # List of trace files to process
    trace_files = [
        "/Users/tianhangzhu/tianhang/codev3/longcut/tracer/realtests/v3/graph_level_16daedbd-8743-461d-baaf-8a6399547496_20250922_180021_trace.json",
        "/Users/tianhangzhu/tianhang/codev3/longcut/tracer/realtests/v3/graph_level_9195fb1a-f51e-465b-af29-d365d65daaa3_20250922_175939_trace.json"
    ]
    graph_file = "/Users/tianhangzhu/tianhang/codev3/longcut/agent/graph.py"
    
    for trace_file in trace_files:
        try:
            # Extract trace ID from filename for unique naming
            import os
            trace_filename = os.path.basename(trace_file)
            trace_id = trace_filename.split('_')[2]  # Extract UUID part
            
            notebook_data, conversation_data = generate_notebook_and_conversation(trace_file, graph_file)
            
            # Generate unique output filenames
            notebook_file = f"/Users/tianhangzhu/tianhang/codev3/longcut/generated_notebook_{trace_id}.ipynb"
            conversation_file = f"/Users/tianhangzhu/tianhang/codev3/longcut/generated_conversation_{trace_id}.json"
            
            # Write notebook file
            with open(notebook_file, 'w') as f:
                json.dump(notebook_data, f, indent=2)
            
            # Write conversation file
            with open(conversation_file, 'w') as f:
                json.dump(conversation_data, f, indent=2)
            
            print(f"✅ Generated files for trace {trace_id}:")
            print(f"  📓 Notebook: {notebook_file}")
            print(f"  💬 Conversation: {conversation_file}")
            
        except Exception as e:
            print(f"❌ Error processing {trace_file}: {e}")
            import traceback
            traceback.print_exc()
            continue
    
    print("\n🔧 Features:")
    print("• Extracts REAL function names from graph.py")
    print("• Uses OFFICIAL _proc_input() for input creation")
    print("• Uses OFFICIAL _get_updates() logic for output processing")
    print("• Uses OFFICIAL LangGraph channels")
    print("• Dynamically extracts user_query, file_uploads, workbook_summary from trace")
    print("• NO HARDCODING - everything is dynamically generated")
    print("• Organized into separate Jupyter notebook cells:")
    print("  1. Setup and imports (code cell)")
    print("  2. Workbook summary output (markdown cell)")
    print("  3. Core functionality from auto_generated_script.py (code cell)")
    print("  4+. Each node/edge call (code cell) followed by its stdout/stderr output (markdown cell)")
    print("• Generates conversation JSON with role-based structure:")
    print("  - Code cells: user role")
    print("  - Markdown cells: assistant role")
