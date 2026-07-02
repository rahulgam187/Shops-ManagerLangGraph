import os
import sys
from typing import Any, cast
from opentelemetry import trace
from state import AgentState, AdminRouteDecision, SHOP_DESCRIPTIONS, get_ai_client
from utils import find_all_shops, extract_time, extract_day

tracer = trace.get_tracer(__name__)

# Import types for GenAI/Groq if available
types: Any = None
try:
    from google.genai import types
except ImportError:
    pass

@tracer.start_as_current_span("admin_node")
def admin_node(state: AgentState) -> dict:
    messages = state.get("messages", [])
    current_dt = state.get("current_dt")
    
    # If timeout triggered, route directly to feedback
    if state.get("next_node") == "feedback":
        return {"next_node": "feedback"}
        
    # Get latest user message
    user_msg = messages[-1]["content"] if messages else ""
    user_msg_lower = user_msg.lower()
    
    # Strict short-circuiting for invalid time/date
    hour, minute, explicit_time = extract_time(user_msg)
    if explicit_time and (hour == -1 or minute == -1):
        response = "Admin Agent: invalid time"
        new_messages = list(messages)
        new_messages.append({"role": "assistant", "content": response})
        return {"messages": new_messages, "next_node": "end", "response": response}
        
    target_date, explicit_day = extract_day(user_msg, current_dt)
    if explicit_day and target_date.year == 1:
        response = "Admin Agent: invalid date"
        new_messages = list(messages)
        new_messages.append({"role": "assistant", "content": response})
        return {"messages": new_messages, "next_node": "end", "response": response}

    # Short-circuit for completely unrecognized shops
    matched_shops = find_all_shops(user_msg, list(SHOP_DESCRIPTIONS.keys()))
    generic_keywords = ["what are the hours", "when is everyone open", "when are you open", "shop hours", "schedule"]
    is_generic = any(kw in user_msg_lower for kw in generic_keywords)
    
    if not matched_shops and not is_generic and ("shop" in user_msg_lower or "store" in user_msg_lower or "cafe" in user_msg_lower or "grill" in user_msg_lower):
        response = "Admin Agent: not found"
        new_messages = list(messages)
        new_messages.append({"role": "assistant", "content": response})
        return {"messages": new_messages, "next_node": "end", "response": response}
    
    provider, client, model = get_ai_client()
    use_ai = client is not None
    
    route_decision = None
    
    if use_ai:
        try:
            formatted_shops = "\n".join([f"- {name}: {desc}" for name, desc in SHOP_DESCRIPTIONS.items()])
            prompt = f"""
            Analyze the user's query: "{user_msg}"
            Current Simulated Time: {current_dt.strftime('%A, %B %d, %Y at %I:%M %p')}
            
            Determine if the query is a timing, schedule, hours, availability, or product-specific question about the shops.
            Identify the relevant shops based on their descriptions:
            {formatted_shops}
            
            Guidelines:
            - If the query is just asking for the current time (e.g. "what is the time now", "what time is it") or is a general greeting, it is NOT a schedule query about the shops. You MUST set is_schedule_query=False and relevant_shops=[].
            - Only extract a shop if the items or services requested are directly offered by that shop. Ensure you extract ALL shops that match the requested items.
            - Example: "can I get school shoes and coffee" -> You MUST extract BOTH "Shoe Shop" and "Split Café".
            - Do NOT extract "24/7 Mart" for café beverages like cups of tea, coffee, espresso, as it does not serve them.
            - Do NOT extract "Split Café" for grocery items, as it only serves café items.
            - Under no circumstances extract a shop as an alternative or backup option just because a shop is closed.
            """
            
            if provider == "gemini" and client is not None and types is not None:
                response = cast(Any, client).models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AdminRouteDecision,
                        temperature=0.0
                    ),
                )
                route_decision = AdminRouteDecision.model_validate_json(response.text)
            elif provider == "groq" and client is not None:
                system_prompt = f"You must output valid JSON that conforms to the following schema:\n{AdminRouteDecision.model_json_schema()}"
                completion = cast(Any, client).chat.completions.create(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    model=model,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                route_decision = AdminRouteDecision.model_validate_json(completion.choices[0].message.content)
        except Exception:
            pass
            
    # Check fallback/heuristics if AI failed or is not available
    if not route_decision:
        shop_words = {
            "shoe", "shoes", "cafe", "coffee", "café", "espresso", "tea", "bar", "pub", "beer", "drink", "drinks",
            "mart", "store", "grocery", "groceries", "market", "food", "hours", "schedule", "schedules",
            "open", "opening", "close", "closing", "time", "times", "timing", "timings", "when",
            "shop", "shops"
        }
        is_schedule_query = any(w in user_msg_lower for w in shop_words)
        
        if is_schedule_query:
            shop_names = list(SHOP_DESCRIPTIONS.keys())
            relevant_shops = find_all_shops(user_msg, shop_names)
            if not relevant_shops:
                relevant_shops = shop_names
            route_decision = AdminRouteDecision(
                is_schedule_query=True,
                relevant_shops=relevant_shops,
                target_day=None,
                target_time=None,
                is_general_schedule_query=False
            )
        else:
            route_decision = AdminRouteDecision(
                is_schedule_query=False,
                relevant_shops=[],
                target_day=None,
                target_time=None,
                is_general_schedule_query=False
            )
            
    if route_decision.is_schedule_query or route_decision.relevant_shops:
        shops_to_query = route_decision.relevant_shops
        if not shops_to_query:
            generic_keywords = ["what are the hours", "when is everyone open", "when are you open", "shop hours", "schedule"]
            is_generic = any(kw in user_msg_lower for kw in generic_keywords)
            if not is_generic and ("shop" in user_msg_lower or "store" in user_msg_lower or "cafe" in user_msg_lower):
                # They probably asked about a specific unknown shop
                response = "Admin Agent: not found"
                new_messages = list(messages)
                new_messages.append({"role": "assistant", "content": response})
                return {"messages": new_messages, "next_node": "end", "response": response}
            shops_to_query = list(SHOP_DESCRIPTIONS.keys())
        return {
            "next_node": "route_shops",
            "pending_shops": shops_to_query,
            "subagent_outputs": {},
            "target_day": route_decision.target_day,
            "target_time": route_decision.target_time,
            "is_general_schedule_query": route_decision.is_general_schedule_query
        }
    else:
        response = (
            "Admin Agent: Hello! I am here to coordinate your requests. "
            "For shop timings or open/closed status, please ask me about "
            "Shoe Shop, Split Café, Late Night Bar, or 24/7 Mart."
        )
        new_messages = list(messages)
        new_messages.append({"role": "assistant", "content": response})
        return {"messages": new_messages, "next_node": "end", "response": response}
