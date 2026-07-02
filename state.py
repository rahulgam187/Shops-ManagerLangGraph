import os
import sys
from datetime import datetime
from typing import TypedDict, Optional, Any
from pydantic import BaseModel, Field

# Try importing GenAI SDK for AI parsing
genai: Any = None
types: Any = None
GENAI_AVAILABLE = False
try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    pass

# Try importing Groq SDK
Groq: Any = None
GROQ_AVAILABLE = False
try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    pass

class SingleShopQuery(BaseModel):
    shop_name: Optional[str] = Field(default=None, description="Name of the shop the user is asking about. Must be one of: 'Shoe Shop' (for shoes), 'Late Night Bar' (for night drinks/bar), 'Split Café' (for served coffee/tea/espresso), '24/7 Mart' (for groceries/daily needs). Note: served café beverages like a cup of tea or coffee belong strictly to 'Split Café' and must NOT map to '24/7 Mart'.")
    target_day: Optional[str] = Field(default=None, description="Day or date mentioned, e.g. 'Saturday', 'Monday', 'tomorrow', 'today', 'now'.")
    target_time: Optional[str] = Field(default=None, description="Specific time mentioned, e.g. '5 PM', '5:30 PM', '17:00', 'midnight', 'noon'.")
    is_general_schedule_query: bool = Field(default=False, description="True if asking for the weekly schedule/hours rather than a specific day/time check.")

class MultiShopQueryDetails(BaseModel):
    queries: list[SingleShopQuery] = Field(default_factory=list, description="List of shop queries extracted from the user's input.")

class AdminRouteDecision(BaseModel):
    is_schedule_query: bool = Field(description="True if the user query is about the timing, schedule, hours, availability, or products/services of the shops.")
    relevant_shops: list[str] = Field(default_factory=list, description="List of shop names relevant to the query. Must be chosen from: 'Shoe Shop', 'Late Night Bar', 'Split Café', '24/7 Mart'. Only extract a shop if the user's intent is directly related to that shop's specific items or if they ask about it. Under no circumstances extract a shop as a backup or alternative.")
    target_day: Optional[str] = Field(default=None, description="Day or date mentioned, e.g. 'Saturday', 'Monday', 'tomorrow', 'today', 'now'.")
    target_time: Optional[str] = Field(default=None, description="Specific time mentioned, e.g. '5 PM', '5:30 PM', '17:00', 'midnight', 'noon'.")
    is_general_schedule_query: bool = Field(default=False, description="True if asking for the weekly schedule/hours rather than a specific day/time check.")

SHOP_DESCRIPTIONS = {
    "Shoe Shop": "Sells shoes, school shoes, and footwear.",
    "Late Night Bar": "Serves night drinks, bar items, pub drinks, beer, wine, and cocktails.",
    "Split Café": "Serves prepared café beverages (like a cup of coffee, tea, espresso, latte) and snacks. Strictly a café.",
    "24/7 Mart": "Sells groceries, daily needs, household items, and toiletries. It is strictly a grocery store and does NOT serve prepared beverages like cups of coffee, tea, or espresso."
}

class AgentState(TypedDict):
    messages: list[dict]        # Simple message history: {"role": "user"|"assistant", "content": str}
    current_dt: datetime        # Simulated datetime
    next_node: str              # Next step routing target
    pending_shops: list[str]    # Queue of shops to check
    subagent_outputs: dict[str, str] # Fact outputs from subagents
    target_day: Optional[str]   # Extracted target day
    target_time: Optional[str]  # Extracted target time
    is_general_schedule_query: bool # General schedule flag
    response: str               # The final agent response

def get_ai_client():
    if GROQ_AVAILABLE and "GROQ_API_KEY" in os.environ and Groq is not None:
        try:
            return "groq", Groq(), "llama-3.1-8b-instant"
        except Exception:
            pass
    if GENAI_AVAILABLE and "GEMINI_API_KEY" in os.environ and genai is not None:
        try:
            return "gemini", genai.Client(), "gemini-2.5-flash"
        except Exception:
            pass
    return None, None, None
