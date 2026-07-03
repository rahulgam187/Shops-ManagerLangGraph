import sys
import os
from datetime import datetime

import logging
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

# Suppress annoying trace exporter connection errors when promptfoo collector isn't running
logging.getLogger("opentelemetry.exporter.otlp.proto.http").setLevel(logging.CRITICAL)
logging.getLogger("urllib3.connectionpool").setLevel(logging.CRITICAL)

provider = TracerProvider()
processor = SimpleSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4318/v1/traces"))
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

# Import everything from state and utils for backward compatibility with test_agent.py
from state import (
    GENAI_AVAILABLE, GROQ_AVAILABLE, SingleShopQuery, MultiShopQueryDetails,
    AdminRouteDecision, SHOP_DESCRIPTIONS, AgentState, get_ai_client
)
try:
    from google import genai
except ImportError:
    genai = None  # type: ignore[assignment]

from utils import (
    normalize_string, find_shop, find_all_shops, format_day_hours,
    extract_day, extract_time, format_shop_schedule, generate_ai_response,
    evaluate_single_query, process_query, input_with_timeout
)

# Import subagent nodes
from nodes import (
    admin_node, shoe_shop_node, bar_node, cafe_node, mart_node,
    route_next_shop, synthesizer_node, feedback_node
)

from langgraph.graph import StateGraph, END

# Compile Graph
workflow = StateGraph(AgentState)
workflow.add_node("admin", admin_node)
workflow.add_node("shoe_shop", shoe_shop_node)
workflow.add_node("bar", bar_node)
workflow.add_node("cafe", cafe_node)
workflow.add_node("mart", mart_node)
workflow.add_node("synthesizer", synthesizer_node)
workflow.add_node("feedback", feedback_node)

workflow.set_entry_point("admin")
workflow.add_conditional_edges(
    "admin",
    lambda state: state["next_node"] if state["next_node"] != "route_shops" else route_next_shop(state),
    {
        "shoe_shop": "shoe_shop",
        "bar": "bar",
        "cafe": "cafe",
        "mart": "mart",
        "synthesizer": "synthesizer",
        "feedback": "feedback",
        "end": END
    }
)
workflow.add_conditional_edges("shoe_shop", route_next_shop, {"shoe_shop": "shoe_shop", "bar": "bar", "cafe": "cafe", "mart": "mart", "synthesizer": "synthesizer"})
workflow.add_conditional_edges("bar", route_next_shop, {"shoe_shop": "shoe_shop", "bar": "bar", "cafe": "cafe", "mart": "mart", "synthesizer": "synthesizer"})
workflow.add_conditional_edges("cafe", route_next_shop, {"shoe_shop": "shoe_shop", "bar": "bar", "cafe": "cafe", "mart": "mart", "synthesizer": "synthesizer"})
workflow.add_conditional_edges("mart", route_next_shop, {"shoe_shop": "shoe_shop", "bar": "bar", "cafe": "cafe", "mart": "mart", "synthesizer": "synthesizer"})
workflow.add_edge("synthesizer", END)
workflow.add_edge("feedback", END)

app = workflow.compile()

# Load .env file manually if it exists in the workspace
try:
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if os.path.exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    os.environ[k.strip()] = v.strip().strip('"').strip("'")
except Exception:
    pass

def main():
    # Set default time matching user environment local time if testing (2026-06-19 15:35:42)
    # This is a Friday afternoon
    default_now = datetime(2026, 6, 19, 15, 35, 42)
    
    # Check if arguments provided
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        initial_state: AgentState = {
            "messages": [{"role": "user", "content": query}],
            "current_dt": default_now,
            "next_node": "",
            "pending_shops": [],
            "subagent_outputs": {},
            "target_day": None,
            "target_time": None,
            "is_general_schedule_query": False,
            "response": ""
        }
        final_state = app.invoke(initial_state)
        print(final_state["response"])
    else:
        # Determine active engine mode
        provider, client, model = get_ai_client()
        mode = "Heuristic (Regex Fallback)"
        if provider == "groq":
            mode = "AI (Groq - llama-3.1-8b-instant)"
        elif provider == "gemini":
            mode = "AI (Gemini - gemini-2.5-flash)"
            
        print("=== Multi-Agent Shop Hours Status System (LangGraph) ===")
        print(f"Current Simulated Time: {default_now.strftime('%A, %B %d, %Y at %I:%M %p')}")
        print(f"Active Engine: {mode}\n")
        
        print("Admin Agent: Hello! Welcome to our Shop Assistant service. How can I help you today?")
        
        messages_history = []
        
        while True:
            try:
                # Wait for user input with 60-second timeout
                user_input = input_with_timeout("User: ", timeout=60)
                
                if user_input is None:
                    # Timeout occurred! Route directly to feedback node
                    initial_state: AgentState = {
                        "messages": messages_history,
                        "current_dt": default_now,
                        "next_node": "feedback",
                        "pending_shops": [],
                        "subagent_outputs": {},
                        "target_day": None,
                        "target_time": None,
                        "is_general_schedule_query": False,
                        "response": ""
                    }
                    final_state = app.invoke(initial_state)
                    print(final_state["response"])
                    messages_history = final_state["messages"]
                    
                    # Wait for user feedback
                    feedback_response = input_with_timeout("User (Feedback): ", timeout=60)
                    if feedback_response is None or feedback_response.strip().lower() in ("exit", "quit"):
                        print("Feedback Agent: Thank you. Goodbye!")
                        break
                    print("Feedback Agent: Thank you for your feedback! Goodbye!\n")
                    break
                    
                if user_input.strip().lower() in ("exit", "quit"):
                    print("Admin Agent: Goodbye!")
                    break
                if not user_input.strip():
                    continue
                
                messages_history.append({"role": "user", "content": user_input})
                initial_state: AgentState = {
                    "messages": messages_history,
                    "current_dt": default_now,
                    "next_node": "",
                    "pending_shops": [],
                    "subagent_outputs": {},
                    "target_day": None,
                    "target_time": None,
                    "is_general_schedule_query": False,
                    "response": ""
                }
                final_state = app.invoke(initial_state)
                print(f"{final_state['response']}\n")
                messages_history = final_state["messages"]
            except (KeyboardInterrupt, EOFError):
                print("\nAdmin Agent: Goodbye!")
                break

if __name__ == "__main__":
    main()
