import json
from datetime import datetime, timedelta, time
import os

def time_to_minutes(time_str):
    """Convert 'HH:MM' string to minutes from midnight."""
    h, m = map(int, time_str.split(':'))
    return h * 60 + m

def minutes_to_time_str(minutes):
    """Convert minutes from midnight to 'HH:MM' string."""
    h = (minutes // 60) % 24
    m = minutes % 60
    return f"{h:02d}:{m:02d}"

def get_intervals_for_day(shop_data, day_name):
    """Get list of (start_min, end_min) intervals for a given day."""
    day_intervals = shop_data.get(day_name, [])
    intervals = []
    for interval in day_intervals:
        if len(interval) == 2:
            start_min = time_to_minutes(interval[0])
            end_min = time_to_minutes(interval[1])
            if end_min == 1439:  # Treat 23:59 as midnight (24:00) for continuity
                end_min = 1440
            intervals.append((start_min, end_min))
    # Sort intervals by start time
    intervals.sort(key=lambda x: x[0])
    return intervals

def is_open_at_dt(shop_data, dt):
    """Check if the shop is open at the given datetime."""
    day_name = dt.strftime("%A")
    query_min = dt.hour * 60 + dt.minute
    intervals = get_intervals_for_day(shop_data, day_name)
    for start, end in intervals:
        if start <= query_min < end:
            return True
    return False

def check_always_open(shop_data):
    """Verify if the shop is open 24/7 (i.e. open every minute of every day)."""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for day in days:
        intervals = get_intervals_for_day(shop_data, day)
        # To be always open, there must be intervals covering the entire day (0 to 1440)
        # We can check if the intervals merge to cover 0 to 1440
        covered = 0
        for start, end in intervals:
            if start <= covered:
                covered = max(covered, end)
        if covered < 1440:
            return False
    return True

def get_shop_status(shop_data, dt):
    """
    Determine if the shop is open or closed at the given datetime,
    and calculate when the status will change.
    
    Returns a dict with:
      - is_open (bool)
      - next_change_dt (datetime or None)
      - message (str)
    """
    if check_always_open(shop_data):
        return {
            "is_open": True,
            "next_change_dt": None,
            "message": "Open 24/7"
        }
        
    is_open = is_open_at_dt(shop_data, dt)
    
    if is_open:
        # Shop is open. Find when it closes.
        current_dt = dt
        # We find the closing time by tracking the end of the current interval
        # and checking if the shop remains open past that (continuous open).
        safety_limit = 7 * 24 * 60 # 7 days in minutes
        minutes_checked = 0
        
        while minutes_checked < safety_limit:
            day_name = current_dt.strftime("%A")
            query_min = current_dt.hour * 60 + current_dt.minute
            intervals = get_intervals_for_day(shop_data, day_name)
            
            # Find which interval contains query_min
            active_interval = None
            for start, end in intervals:
                if start <= query_min < end:
                    active_interval = (start, end)
                    break
            
            if not active_interval:
                # Should not happen as we know it's open, but safety fallback
                break
                
            start_min, end_min = active_interval
            # Calculate when this interval ends
            remaining_mins = end_min - query_min
            
            # Advance current_dt to the end of the interval
            next_dt = current_dt + timedelta(minutes=remaining_mins)
            
            # Check if it is open at next_dt
            if is_open_at_dt(shop_data, next_dt):
                # Continuous open! Keep checking from next_dt
                current_dt = next_dt
                minutes_checked += remaining_mins
                if minutes_checked >= safety_limit:
                    return {
                        "is_open": True,
                        "next_change_dt": None,
                        "message": "Open continuously"
                    }
            else:
                # Closes at next_dt
                return {
                    "is_open": True,
                    "next_change_dt": next_dt,
                    "message": f"Open (closes {next_dt.strftime('%A')} at {next_dt.strftime('%I:%M %p')})"
                }
                
        # Safety fallback
        return {
            "is_open": True,
            "next_change_dt": None,
            "message": "Open"
        }
        
    else:
        # Shop is closed. Find when it opens next.
        # Check remaining intervals today
        day_name = dt.strftime("%A")
        query_min = dt.hour * 60 + dt.minute
        intervals = get_intervals_for_day(shop_data, day_name)
        
        for start, end in intervals:
            if start > query_min:
                # Opens later today
                open_time_dt = dt.replace(hour=start // 60, minute=start % 60, second=0, microsecond=0)
                return {
                    "is_open": False,
                    "next_change_dt": open_time_dt,
                    "message": f"Closed (opens today at {open_time_dt.strftime('%I:%M %p')})"
                }
                
        # Check next 7 days
        for day_offset in range(1, 8):
            next_day_dt = dt + timedelta(days=day_offset)
            next_day_name = next_day_dt.strftime("%A")
            next_intervals = get_intervals_for_day(shop_data, next_day_name)
            if next_intervals:
                # Opens at the start of the first interval on this day
                first_start, _ = next_intervals[0]
                open_time_dt = next_day_dt.replace(
                    hour=first_start // 60, 
                    minute=first_start % 60, 
                    second=0, 
                    microsecond=0
                )
                
                # Check for day description (Tomorrow or weekday name)
                if day_offset == 1:
                    day_str = "tomorrow"
                else:
                    day_str = open_time_dt.strftime('%A')
                    
                return {
                    "is_open": False,
                    "next_change_dt": open_time_dt,
                    "message": f"Closed (opens {day_str} at {open_time_dt.strftime('%I:%M %p')})"
                }
                
        return {
            "is_open": False,
            "next_change_dt": None,
            "message": "Closed indefinitely"
        }

def load_shop_hours(file_path="shop_hours.json"):
    """Load shop hours from database file."""
    # Try resolving path relative to workspace
    if not os.path.isabs(file_path):
        workspace_path = os.path.dirname(os.path.abspath(__file__))
        file_path = os.path.join(workspace_path, file_path)
        
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Shop hours file not found at {file_path}")
        
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)
