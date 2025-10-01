edge_input = executor.create_input_official("should_continue")
edge_decision = should_continue(edge_input)
print(f"should_continue: {edge_decision}")

# Handle edge decision based on graph conditional edges
if edge_decision == "tools":
    node_input = executor.create_input_official("tools")
    print(f"Input: {len(node_input['messages'])} messages")

    tools_instance = ToolNode(all_tools)
    result = asyncio.run(tools_instance.ainvoke(node_input))
    print(f"ToolNode result: {result}")

    executor.update_channels_simple(result)
elif edge_decision == "end":
    print("  -> Ending execution")
else:
    print(f"  -> Unexpected decision: {edge_decision}")
