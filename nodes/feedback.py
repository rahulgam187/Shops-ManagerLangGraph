from state import AgentState

def feedback_node(state: AgentState) -> dict:
    messages = state.get("messages", [])
    response = (
        "Feedback Agent: Hi! I noticed you've been inactive for a minute. "
        "Was the information provided helpful? Please let me know how I can improve!"
    )
    new_messages = list(messages)
    new_messages.append({"role": "assistant", "content": response})
    return {"messages": new_messages, "next_node": "end", "response": response}
