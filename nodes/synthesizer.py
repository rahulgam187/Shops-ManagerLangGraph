import os
import sys
from typing import Any, cast
# pyrefly: ignore [missing-import]
from opentelemetry import trace
from state import AgentState, get_ai_client

tracer = trace.get_tracer(__name__)

# Import types for GenAI if available
types: Any = None
try:
    from google.genai import types
except ImportError:
    pass

@tracer.start_as_current_span("synthesizer_node")
def synthesizer_node(state: AgentState) -> dict:
    messages = state.get("messages", [])
    current_dt = state.get("current_dt")
    user_msg = messages[-1]["content"] if messages else ""
    subagent_outputs = state.get("subagent_outputs", {})
    
    provider, client, model = get_ai_client()
    use_ai = client is not None
    
    response = ""
    
    if use_ai:
        try:
            tool_results = ""
            for shop_name, facts in subagent_outputs.items():
                tool_results += f"- {shop_name}: {facts}\n"
                
            prompt = f"""
            You are a friendly and helpful assistant for a group of shops.
            The user asked: "{user_msg}"
            
            Here is the factual status of the shops calculated by our database and scheduling system:
            {tool_results}
            
            Current Simulated Time: {current_dt.strftime('%A, %B %d, %Y at %I:%M %p')}
            
            Write a natural, polite, and personalized response addressing the user's plans and questions.
            Make sure you stay strictly factual to the shop status and timings provided above.
            Provide a unified, personalized response addressing all requested shops. Do not suggest getting cafe items (coffee, tea, espresso) at 24/7 Mart, nor groceries at Split Café, as their offerings are strictly distinct.
            
            CRITICAL RULE: If the user's query asks about any shops or entities that are NOT listed in the factual status provided above, you must explicitly inform them that the shop is an unrecognized shop or not in our database. Do not hallucinate hours for it.
            """
            
            if provider == "gemini" and client is not None and types is not None:
                res = cast(Any, client).models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.7
                    )
                )
                response = res.text
            elif provider == "groq" and client is not None:
                completion = cast(Any, client).chat.completions.create(
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    model=model,
                    temperature=0.7
                )
                response = completion.choices[0].message.content
        except Exception:
            pass
            
    if not response:
        results = list(subagent_outputs.values())
        if len(results) == 1:
            response = results[0]
        else:
            response = "\n".join(results)
            
    if not response.startswith("Admin Agent:"):
        response = f"Admin Agent: {response}"
        
    new_messages = list(messages)
    new_messages.append({"role": "assistant", "content": response})
    return {"messages": new_messages, "next_node": "end", "response": response}
