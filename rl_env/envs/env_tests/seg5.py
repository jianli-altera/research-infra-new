import traceback

edge_input = executor.create_input_official("should_continue")
edge_decision = should_continue(edge_input)
print(f"should_continue: {edge_decision}")

# Handle edge decision based on graph conditional edges
print(f"length of all tools: {len(all_tools)}")
try:
    if edge_decision == "tools":
        node_input = executor.create_input_official("tools")
        # print(f"Input: {len(node_input['messages'])} messages")
        print(f"config: {config}")
        # print(f"Input: {node_input}")

        tools_instance = ToolNode(all_tools)
        result = asyncio.run(tools_instance.ainvoke(node_input, config))

        print(f"ToolNode result: {result}")

        executor.update_channels_simple(result)
    elif edge_decision == "end":
        print("  -> Ending execution")
    else:
        print(f"  -> Unexpected decision: {edge_decision}")
except Exception as e:
    print(f"Error in tools: {e}, {traceback.format_exc()}")
