node_input = executor.create_input_official("tool_selector")
print(f"Input: {len(node_input['messages'])} messages")

result = run_async(tool_selector_node(node_input, config))
print(f"tool_selector_node result: {result}")

executor.update_channels_simple(result)
