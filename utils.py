import sys
import os
import re
import time
from datetime import datetime, timedelta
from typing import Any, cast
import scheduler
from state import (
    get_ai_client, MultiShopQueryDetails,
    GROQ_AVAILABLE, GENAI_AVAILABLE
)

# Reconfigure stdout to use UTF-8 on Windows to avoid console encoding issues
if sys.platform.startswith('win'):
    try:
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding='utf-8')
    except AttributeError:
        pass

def normalize_string(s):
    """Normalize string by converting to lowercase and removing accents and punctuation."""
    s = s.lower()
    s = s.replace("é", "e").replace("è", "e").replace("á", "a").replace("í", "i").replace("ó", "o").replace("ú", "u")
    s = re.sub(r"[^\w\s]", "", s)
    return s

def find_shop(query, shop_names):
    """Identify which shop from shop_names is mentioned in the query."""
    norm_query = normalize_string(query)
    
    # Try exact match of normalized names first
    for name in shop_names:
        norm_name = normalize_string(name)
        if norm_name in norm_query:
            return name
            
    # Try matching individual words (excluding common small words)
    common_words = {"shop", "bar", "cafe", "mart", "grocery", "store", "the", "and", "a", "an"}
    for name in shop_names:
        norm_name = normalize_string(name)
        words = [w for w in norm_name.split() if w not in common_words]
        for word in words:
            if len(word) > 2 and word in norm_query:
                return name
                
    # Fallback to general terms
    if "shoe" in norm_query:
        return "Shoe Shop"
    if "night" in norm_query or "bar" in norm_query:
        return "Late Night Bar"
    if "cafe" in norm_query or "coffee" in norm_query or "cofee" in norm_query or "tea" in norm_query:
        return "Split Café"
    if "mart" in norm_query or "store" in norm_query or "grocery" in norm_query or "groceries" in norm_query or "247" in norm_query:
        return "24/7 Mart"
        
    return None

def find_all_shops(query, shop_names):
    """Identify all shops from shop_names mentioned in the query."""
    norm_query = normalize_string(query)
    matched = []
    
    # Try exact match of normalized names first
    for name in shop_names:
        norm_name = normalize_string(name)
        if norm_name in norm_query:
            matched.append(name)
            
    # Try matching individual words (excluding common small words)
    common_words = {"shop", "bar", "cafe", "mart", "grocery", "store", "the", "and", "a", "an"}
    for name in shop_names:
        if name in matched:
            continue
        norm_name = normalize_string(name)
        words = [w for w in norm_name.split() if w not in common_words]
        for word in words:
            if len(word) > 2 and word in norm_query:
                matched.append(name)
                break
                
    # Check general terms as fallback if they weren't matched already
    if "shoe" in norm_query and "Shoe Shop" not in matched:
        matched.append("Shoe Shop")
    if ("night" in norm_query or "bar" in norm_query) and "Late Night Bar" not in matched:
        matched.append("Late Night Bar")
    if ("cafe" in norm_query or "coffee" in norm_query or "cofee" in norm_query or "tea" in norm_query) and "Split Café" not in matched:
        matched.append("Split Café")
    if ("mart" in norm_query or "store" in norm_query or "grocery" in norm_query or "groceries" in norm_query or "247" in norm_query) and "24/7 Mart" not in matched:
        matched.append("24/7 Mart")
        
    return matched

def format_day_hours(intervals):
    """Format a list of daily intervals into a readable string."""
    if not intervals:
        return "Closed"
    formatted = []
    for start, end in intervals:
        start_h, start_m = map(int, start.split(':'))
        start_t = datetime(2026, 1, 1, start_h, start_m).strftime("%I:%M %p")
        if end == "24:00":
            end_t = "12:00 AM (midnight)"
        else:
            end_h, end_m = map(int, end.split(':'))
            end_t = datetime(2026, 1, 1, end_h, end_m).strftime("%I:%M %p")
        formatted.append(f"{start_t} - {end_t}")
    return ", ".join(formatted)

def extract_day(query, current_dt):
    """
    Resolve the day from the query.
    Returns: (target_date, explicit_day)
    """
    query_lower = query.lower()
    
    # Catch invalid dates explicitly
    invalid_feb = ["february 30", "feb 30", "30 february", "30 feb", "february 31", "feb 31", "31 february", "31 feb"]
    if any(x in query_lower for x in invalid_feb):
        return datetime(1, 1, 1), True
        
    invalid_31 = ["november 31", "nov 31", "31 november", "31 nov",
                  "april 31", "apr 31", "31 april", "31 apr",
                  "june 31", "jun 31", "31 june", "31 jun",
                  "september 31", "sep 31", "31 september", "31 sep"]
    if any(x in query_lower for x in invalid_31):
        return datetime(1, 1, 1), True
        
    # Catch any day > 31
    month_regex1 = r"\b(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{2,4})\b"
    month_regex2 = r"\b(\d{2,4})\s+(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\b"
    
    match1 = re.search(month_regex1, query_lower)
    if match1 and int(match1.group(1)) > 31:
        return datetime(1, 1, 1), True
        
    match2 = re.search(month_regex2, query_lower)
    if match2 and int(match2.group(1)) > 31:
        return datetime(1, 1, 1), True
        
    # Catch holidays
    if "christmas" in query_lower:
        return datetime(2026, 12, 25), True
    if "new year's day" in query_lower or "new years day" in query_lower:
        return datetime(2026, 1, 1), True
        
    # Check for relative days
    if "today" in query_lower or "right now" in query_lower or " now" in query_lower:
        return current_dt, True
    if "tomorrow" in query_lower:
        return current_dt + timedelta(days=1), True
        
    # Check for specific days of the week
    weekdays = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6
    }
    
    for day_name, target_weekday in weekdays.items():
        if day_name in query_lower:
            current_weekday = current_dt.weekday() # Monday is 0, Sunday is 6
            days_ahead = target_weekday - current_weekday
            if days_ahead < 0:
                days_ahead += 7
            elif days_ahead == 0 and "next" in query_lower:
                days_ahead = 7
            return current_dt + timedelta(days=days_ahead), True
            
    return current_dt, False

def extract_time(query):
    """
    Extract hour and minute from the query.
    Returns: (hour, minute, explicit_time)
    """
    query_lower = query.lower()
    
    if "midnight" in query_lower:
        return 0, 0, True
    if "noon" in query_lower:
        return 12, 0, True
        
    time_regex = r'\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b|\b(\d{1,2}):(\d{2})\b'
    match = re.search(time_regex, query_lower)
    
    if match:
        g1, g2, g3, g4, g5 = match.groups()
        if g1 is not None:
            hour = int(g1)
            minute = int(g2) if g2 else 0
            am_pm = g3
            if hour < 1 or hour > 12 or minute < 0 or minute > 59:
                return -1, -1, True
            if am_pm == "pm" and hour < 12:
                hour += 12
            elif am_pm == "am" and hour == 12:
                hour = 0
            return hour, minute, True
        elif g4 is not None:
            hour = int(g4)
            minute = int(g5)
            if hour < 0 or hour > 23 or minute < 0 or minute > 59:
                return -1, -1, True
            return hour, minute, True
            
    return None, None, False

def format_shop_schedule(shop_name, shop_hours):
    """Format the weekly schedule of a shop into a readable string."""
    lines = [f"Weekly Schedule for {shop_name}:"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    
    for day in days:
        intervals = shop_hours.get(day, [])
        if not intervals:
            lines.append(f"  {day}: Closed")
        else:
            interval_strings = []
            for start, end in intervals:
                start_h, start_m = map(int, start.split(':'))
                start_dt = datetime(2026, 1, 1, start_h, start_m)
                start_str = start_dt.strftime("%I:%M %p")
                
                if end == "24:00":
                    end_str = "12:00 AM (midnight)"
                else:
                    end_h, end_m = map(int, end.split(':'))
                    end_dt = datetime(2026, 1, 1, end_h, end_m)
                    end_str = end_dt.strftime("%I:%M %p")
                    
                interval_strings.append(f"{start_str} - {end_str}")
            lines.append(f"  {day}: {', '.join(interval_strings)}")
            
    return "\n".join(lines)

def generate_ai_response(provider, client, model, query, tool_results, current_dt):
    """Synthesize a beautiful, context-aware response using the AI model."""
    prompt = f"""
    You are a friendly and helpful assistant for a group of shops.
    The user asked: "{query}"
    
    Here is the factual status of the shops calculated by our database and scheduling system:
    {tool_results}
    
    Current Simulated Time: {current_dt.strftime('%A, %B %d, %Y at %I:%M %p')}
    
    Write a natural, polite, and personalized response addressing the user's plans and questions.
    Make sure you stay strictly factual to the shop status and timings provided above.
    Provide a unified, personalized response addressing all requested shops. Do not suggest getting cafe items (coffee, tea, espresso) at 24/7 Mart, nor groceries at Split Café, as their offerings are strictly distinct.
    """
    
    if provider == "gemini" and client is not None:
        from google.genai import types
        response = cast(Any, client).models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.7
            )
        )
        return response.text
    elif provider == "groq" and client is not None:
        completion = cast(Any, client).chat.completions.create(
            messages=[
                {"role": "user", "content": prompt}
            ],
            model=model,
            temperature=0.7
        )
        return completion.choices[0].message.content
    return ""

def evaluate_single_query(shop_name, target_day_str, target_time_str, is_general_schedule_query, shop_hours, current_dt, query_original):
    shop_names = list(shop_hours.keys())
    matched_shop = find_shop(shop_name, shop_names) if shop_name else find_shop(query_original, shop_names)
    
    if not matched_shop:
        return f"I couldn't identify which shop you are asking about. Please specify one of: {', '.join(shop_names)}."
        
    query_lower = query_original.lower()
    
    target_date, explicit_day = extract_day(target_day_str if target_day_str else query_original, current_dt)
    
    _, original_explicit_day = extract_day(query_original, current_dt)
    if not original_explicit_day:
        explicit_day = False
        
    time_str_val = target_time_str if target_time_str else query_original
    hour, minute, explicit_time = extract_time(time_str_val)
    
    if is_general_schedule_query and not (explicit_day or explicit_time):
        return format_shop_schedule(matched_shop, shop_hours[matched_shop])
        
    target_dt = target_date
    if explicit_time:
        target_dt = target_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    elif not explicit_day or "now" in query_lower or "right now" in query_lower:
        target_dt = current_dt
    else:
        day_name = target_dt.strftime("%A")
        intervals = shop_hours[matched_shop].get(day_name, [])
        if not intervals:
            return f"No, {matched_shop} is closed all day on {day_name}."
        else:
            formatted_intervals = []
            for start, end in intervals:
                start_h, start_m = map(int, start.split(':'))
                start_t = datetime(2026, 1, 1, start_h, start_m).strftime("%I:%M %p")
                
                if end == "24:00":
                    end_t = "12:00 AM (midnight)"
                else:
                    end_h, end_m = map(int, end.split(':'))
                    end_t = datetime(2026, 1, 1, end_h, end_m).strftime("%I:%M %p")
                formatted_intervals.append(f"{start_t} to {end_t}")
                
            return f"On {day_name}, {matched_shop} is open from {', '.join(formatted_intervals)}."

    status = scheduler.get_shop_status(shop_hours[matched_shop], target_dt)
    
    time_str = target_dt.strftime("%A at %I:%M %p")
    is_query_today = target_dt.date() == current_dt.date()
    
    if is_query_today:
        time_str = f"today at {target_dt.strftime('%I:%M %p')}"
    elif target_dt.date() == (current_dt.date() + timedelta(days=1)):
        time_str = f"tomorrow at {target_dt.strftime('%I:%M %p')}"
        
    if status["is_open"]:
        change_dt = status["next_change_dt"]
        if change_dt:
            closes_day = change_dt.strftime("%A")
            if is_query_today:
                closes_day_str = "today" if change_dt.date() == target_dt.date() else ("tomorrow" if change_dt.date() == (target_dt.date() + timedelta(days=1)) else closes_day)
            else:
                closes_day_str = closes_day
            closes_time = change_dt.strftime("%I:%M %p")
            return f"Yes, {matched_shop} is open {time_str}. It closes {closes_day_str} at {closes_time}."
        else:
            return f"Yes, {matched_shop} is open {time_str} ({status['message']})."
    else:
        change_dt = status["next_change_dt"]
        if change_dt:
            opens_day = change_dt.strftime("%A")
            if is_query_today:
                opens_day_str = "today" if change_dt.date() == target_dt.date() else ("tomorrow" if change_dt.date() == (target_dt.date() + timedelta(days=1)) else opens_day)
            else:
                opens_day_str = opens_day
            opens_time = change_dt.strftime("%I:%M %p")
            return f"No, {matched_shop} is closed {time_str}. The earliest it will be open is {opens_day_str} at {opens_time}."
        else:
            return f"No, {matched_shop} is closed {time_str} and there are no scheduled opening times."

def process_query(query, db_path="shop_hours.json", current_dt=None):
    """Fallback single-stage natural language query processor (maintained for backwards compatibility)."""
    query_lower = query.lower()
    if current_dt is None:
        current_dt = datetime.now()

    try:
        shop_hours = scheduler.load_shop_hours(db_path)
    except Exception as e:
        return f"Error: Could not load shop hours database. {str(e)}"
        
    shop_names = list(shop_hours.keys())
    
    provider, client, model = get_ai_client()
    use_ai = client is not None
    
    ai_details = None
    
    if use_ai:
        try:
            prompt = f"""
            Analyze the following user query about shop hours:
            Query: "{query}"
            Available Shops: {', '.join(shop_names)}
            Current Simulated Time: {current_dt.strftime('%A, %B %d, %Y at %I:%M %p')}
            
            Identify if the user is asking about one or more shops. Extract a list of queries.
            For each shop, extract: shop_name, target_day, target_time, and whether it's a general schedule query.
            
            Important Guidelines:
            - Only extract a shop if it is explicitly mentioned, requested, or semantically relevant to the user query:
              * Groceries/grocery shopping refers ONLY to "24/7 Mart".
              * Café/cafe items (coffee, tea, espresso, snacks, prepared drinks) refer ONLY to "Split Café".
              * Bar, pub, beer, night drinks refers ONLY to "Late Night Bar".
              * Shoes, school shoes refers ONLY to "Shoe Shop".
            - 24/7 Mart is strictly a grocery store and does NOT serve café items, cups of coffee, or cups of tea. Therefore, you must NEVER extract "24/7 Mart" for any query asking for a cup of tea, coffee, espresso, or café items, even as an alternative when other shops are closed.
            - Split Café is strictly a café and does NOT sell groceries or daily need items. Therefore, you must NEVER extract "Split Café" for any query asking for groceries, grocery shopping, or daily needs, even as an alternative when other shops are closed.
            - Example Query: "I want to get a cup of tea" -> Extract ONLY "Split Café" (do NOT extract "24/7 Mart").
            - Example Query: "where can I get some groceries" -> Extract ONLY "24/7 Mart" (do NOT extract "Split Café").
            - Example Query: "can I get school shoes and coffee" -> Extract BOTH "Shoe Shop" and "Split Café".
            - Direct status checks (e.g. "Is the Shoe Shop open?") are NOT general schedule queries (set is_general_schedule_query=False).
            - Only set is_general_schedule_query=True if they ask for weekly schedules or lists of hours.
            """
            
            if provider == "gemini" and client is not None:
                from google.genai import types
                response = cast(Any, client).models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=MultiShopQueryDetails,
                        temperature=0.0
                    ),
                )
                ai_details = MultiShopQueryDetails.model_validate_json(response.text)
            elif provider == "groq" and client is not None:
                system_prompt = f"You must output valid JSON that conforms to the following schema:\n{MultiShopQueryDetails.model_json_schema()}"
                completion = cast(Any, client).chat.completions.create(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    model=model,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                ai_details = MultiShopQueryDetails.model_validate_json(completion.choices[0].message.content)
        except Exception as e:
            provider_name = (provider or "API").upper()
            if "quota" in str(e).lower() or "limit" in str(e).lower() or "exhausted" in str(e).lower():
                return f"[API Error: {provider_name} API quota exceeded. Please wait a few seconds before retrying. Details: {str(e)}]"
            elif "api key" in str(e).lower() or "invalid" in str(e).lower():
                return f"[API Error: Invalid {provider_name} API key. Please check your .env file. Details: {str(e)}]"
            pass

    if ai_details and len(ai_details.queries) > 1:
        try:
            results = []
            for q in ai_details.queries:
                res = evaluate_single_query(
                    q.shop_name, q.target_day, q.target_time, 
                    q.is_general_schedule_query, shop_hours, current_dt, query
                )
                
                matched_shop = find_shop(q.shop_name or query, shop_names)
                if matched_shop:
                    target_date, _ = extract_day(q.target_day or query, current_dt)
                    day_name = target_date.strftime("%A")
                    intervals = shop_hours[matched_shop].get(day_name, [])
                    hours_str = format_day_hours(intervals)
                    results.append(
                        f"Shop: {matched_shop}\n"
                        f"Proposed Check: {q.target_day or 'today'} at {q.target_time or 'current time'} (Target Day: {day_name})\n"
                        f"Scheduled Hours for {day_name}: {hours_str}\n"
                        f"Calculated Status: {res}"
                    )
                else:
                    results.append(f"Shop: {q.shop_name or 'Unknown'}\nProposed Check: {q.target_day or 'today'} at {q.target_time or 'current time'}\nCalculated Status: {res}")
            
            tool_outputs = "\n\n".join(results)
            return generate_ai_response(provider, client, model, query, tool_outputs, current_dt)
        except Exception as e:
            provider_name = (provider or "API").upper()
            if "quota" in str(e).lower() or "limit" in str(e).lower() or "exhausted" in str(e).lower():
                return f"[API Error: {provider_name} API quota exceeded during synthesis. Details: {str(e)}]"
            pass

    if ai_details and len(ai_details.queries) == 1:
        q = ai_details.queries[0]
        return evaluate_single_query(
            q.shop_name, q.target_day, q.target_time, 
            q.is_general_schedule_query, shop_hours, current_dt, query
        )

    matched_shops = find_all_shops(query, shop_names)
    if not matched_shops:
        return (
            "I couldn't identify which shop you are asking about. "
            f"Please specify one of the following: {', '.join(shop_names)}."
        )
        
    schedule_keywords = [
        "schedule", "hours", "opening times", "weekly hours", 
        "when is it open", "when are you open", "opening hours"
    ]
    is_general_schedule_query = any(kw in query_lower for kw in schedule_keywords) or (
        "when" in query_lower and "open" in query_lower
    )
    
    target_date, explicit_day = extract_day(query, current_dt)
    hour, minute, explicit_time = extract_time(query)
    
    results = []
    for shop_name in matched_shops:
        res = evaluate_single_query(
            shop_name, 
            query if explicit_day else None, 
            query if explicit_time else None, 
            is_general_schedule_query, 
            shop_hours, 
            current_dt, 
            query
        )
        results.append(res)
        
    if len(results) == 1:
        return results[0]
    else:
        return "\n".join(results)

def input_with_timeout(prompt, timeout=60):
    """Reads user input with a timeout in seconds, supporting Windows (msvcrt) and Unix (select)."""
    print(prompt, end='', flush=True)
    try:
        import msvcrt
        start_time = time.time()
        input_chars = []
        while True:
            if msvcrt.kbhit():
                char = msvcrt.getwche()
                start_time = time.time()
                if char in ('\r', '\n'):
                    print()
                    return "".join(input_chars)
                elif char == '\b':
                    if input_chars:
                        input_chars.pop()
                        sys.stdout.write(' \b')
                        sys.stdout.flush()
                else:
                    input_chars.append(char)
            else:
                time.sleep(0.05)
                if time.time() - start_time > timeout:
                    print()
                    return None
    except ImportError:
        import select
        rlist, _, _ = select.select([sys.stdin], [], [], timeout)
        if rlist:
            return sys.stdin.readline().rstrip('\n')
        else:
            print()
            return None
