from state import AgentState, SHOP_DESCRIPTIONS
from utils import evaluate_single_query, find_shop
import scheduler

def run_shop_check(shop_name: str, state: AgentState) -> dict:
    current_dt = state.get("current_dt")
    messages = state.get("messages", [])
    user_msg = messages[-1]["content"] if messages else ""
    
    try:
        shop_hours = scheduler.load_shop_hours("shop_hours.json")
    except Exception:
        shop_hours = {}
        
    target_day = state.get("target_day")
    target_time = state.get("target_time")
    is_general_schedule_query = state.get("is_general_schedule_query", False)
    
    result = evaluate_single_query(
        shop_name, target_day, target_time, is_general_schedule_query,
        shop_hours, current_dt, user_msg
    )
    
    subagent_outputs = dict(state.get("subagent_outputs", {}))
    subagent_outputs[shop_name] = result
    
    pending = list(state.get("pending_shops", []))
    if pending:
        pending.pop(0)
        
    return {
        "pending_shops": pending,
        "subagent_outputs": subagent_outputs
    }

def route_next_shop(state: AgentState) -> str:
    pending = state.get("pending_shops", [])
    if pending:
        shop_names = list(SHOP_DESCRIPTIONS.keys())
        shop = find_shop(pending[0], shop_names)
        if shop == "Shoe Shop":
            return "shoe_shop"
        elif shop == "Late Night Bar":
            return "bar"
        elif shop == "Split Café":
            return "cafe"
        elif shop == "24/7 Mart":
            return "mart"
    return "synthesizer"
