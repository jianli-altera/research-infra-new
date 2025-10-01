node_input = executor.create_input_official("chat")
print(f"Input: {len(node_input['messages'])} messages")

result = run_async(tool_chat_node(node_input, config))
print(f"tool_chat_node result: {result}")

executor.update_channels_simple(result)
