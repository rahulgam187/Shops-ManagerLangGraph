import unittest
import unittest.mock
from datetime import datetime, timedelta
import os
import json

import scheduler
import agent

class TestShopHoursScheduler(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        # We can construct test data directly to avoid dependency on filesystem for core calculations
        cls.test_db = {
            "Shoe Shop": {
                "Monday": [["09:00", "17:00"]],
                "Tuesday": [["09:00", "17:00"]],
                "Wednesday": [["09:00", "17:00"]],
                "Thursday": [["09:00", "21:00"]],
                "Friday": [["09:00", "17:00"]],
                "Saturday": [["10:00", "16:00"]],
                "Sunday": []
            },
            "Late Night Bar": {
                "Monday": [],
                "Tuesday": [],
                "Wednesday": [],
                "Thursday": [],
                "Friday": [["20:00", "23:59"]],
                "Saturday": [["00:00", "03:00"], ["20:00", "23:59"]],
                "Sunday": [["00:00", "03:00"]]
            },
            "Split Caf\u00e9": {
                "Monday": [["07:00", "11:00"], ["17:00", "22:00"]],
                "Tuesday": [["07:00", "11:00"], ["17:00", "22:00"]],
                "Wednesday": [["07:00", "11:00"], ["17:00", "22:00"]],
                "Thursday": [["07:00", "11:00"], ["17:00", "22:00"]],
                "Friday": [["07:00", "11:00"], ["17:00", "22:00"]],
                "Saturday": [],
                "Sunday": []
            },
            "24/7 Mart": {
                "Monday": [["00:00", "24:00"]],
                "Tuesday": [["00:00", "24:00"]],
                "Wednesday": [["00:00", "24:00"]],
                "Thursday": [["00:00", "24:00"]],
                "Friday": [["00:00", "24:00"]],
                "Saturday": [["00:00", "24:00"]],
                "Sunday": [["00:00", "24:00"]]
            }
        }
        
    def test_time_conversions(self):
        self.assertEqual(scheduler.time_to_minutes("00:00"), 0)
        self.assertEqual(scheduler.time_to_minutes("09:30"), 9 * 60 + 30)
        self.assertEqual(scheduler.time_to_minutes("23:59"), 23 * 60 + 59)
        self.assertEqual(scheduler.time_to_minutes("24:00"), 24 * 60)
        
        self.assertEqual(scheduler.minutes_to_time_str(0), "00:00")
        self.assertEqual(scheduler.minutes_to_time_str(570), "09:30")
        self.assertEqual(scheduler.minutes_to_time_str(1439), "23:59")
        self.assertEqual(scheduler.minutes_to_time_str(1440), "00:00")

    def test_is_open_at_dt(self):
        # Monday is 2026-06-15
        mon_0859 = datetime(2026, 6, 15, 8, 59)
        mon_0900 = datetime(2026, 6, 15, 9, 0)
        mon_1200 = datetime(2026, 6, 15, 12, 0)
        mon_1700 = datetime(2026, 6, 15, 17, 0)
        
        # Shoe Shop Mon-Fri 09:00-17:00
        shoe_hours = self.test_db["Shoe Shop"]
        self.assertFalse(scheduler.is_open_at_dt(shoe_hours, mon_0859))
        self.assertTrue(scheduler.is_open_at_dt(shoe_hours, mon_0900))
        self.assertTrue(scheduler.is_open_at_dt(shoe_hours, mon_1200))
        self.assertFalse(scheduler.is_open_at_dt(shoe_hours, mon_1700))
        
        # Sunday is 2026-06-14 (Closed)
        sun_1200 = datetime(2026, 6, 14, 12, 0)
        self.assertFalse(scheduler.is_open_at_dt(shoe_hours, sun_1200))

    def test_split_cafe_shifts(self):
        # Mon-Fri 07:00-11:00, 17:00-22:00
        cafe_hours = self.test_db["Split Caf\u00e9"]
        mon_0600 = datetime(2026, 6, 15, 6, 0)
        mon_0800 = datetime(2026, 6, 15, 8, 0)
        mon_1200 = datetime(2026, 6, 15, 12, 0)
        mon_1800 = datetime(2026, 6, 15, 18, 0)
        mon_2300 = datetime(2026, 6, 15, 23, 0)
        
        self.assertFalse(scheduler.is_open_at_dt(cafe_hours, mon_0600))
        self.assertTrue(scheduler.is_open_at_dt(cafe_hours, mon_0800))
        self.assertFalse(scheduler.is_open_at_dt(cafe_hours, mon_1200))
        self.assertTrue(scheduler.is_open_at_dt(cafe_hours, mon_1800))
        self.assertFalse(scheduler.is_open_at_dt(cafe_hours, mon_2300))

    def test_always_open_24_7(self):
        mart_hours = self.test_db["24/7 Mart"]
        shoe_hours = self.test_db["Shoe Shop"]
        self.assertTrue(scheduler.check_always_open(mart_hours))
        self.assertFalse(scheduler.check_always_open(shoe_hours))
        
        # Test status response for 24/7
        any_dt = datetime(2026, 6, 15, 15, 0)
        status = scheduler.get_shop_status(mart_hours, any_dt)
        self.assertTrue(status["is_open"])
        self.assertIsNone(status["next_change_dt"])
        self.assertEqual(status["message"], "Open 24/7")

    def test_over_midnight_merge(self):
        # Late Night Bar: Friday 20:00 - 23:59, Saturday 00:00 - 03:00
        bar_hours = self.test_db["Late Night Bar"]
        
        # Friday 23:00 (June 19, 2026)
        fri_2300 = datetime(2026, 6, 19, 23, 0)
        self.assertTrue(scheduler.is_open_at_dt(bar_hours, fri_2300))
        
        # Check if status merges Friday into Saturday 3:00 AM closing
        status = scheduler.get_shop_status(bar_hours, fri_2300)
        self.assertTrue(status["is_open"])
        expected_close = datetime(2026, 6, 20, 3, 0) # Saturday 3:00 AM
        self.assertEqual(status["next_change_dt"], expected_close)
        
        # Saturday 01:00 (June 20, 2026)
        sat_0100 = datetime(2026, 6, 20, 1, 0)
        self.assertTrue(scheduler.is_open_at_dt(bar_hours, sat_0100))
        status2 = scheduler.get_shop_status(bar_hours, sat_0100)
        self.assertEqual(status2["next_change_dt"], expected_close)
        
        # Saturday 04:00 (Closed)
        sat_0400 = datetime(2026, 6, 20, 4, 0)
        self.assertFalse(scheduler.is_open_at_dt(bar_hours, sat_0400))

    def test_earliest_opening_calculation(self):
        shoe_hours = self.test_db["Shoe Shop"]
        
        # Sunday 12:00 PM (Closed, next opens Monday 9:00 AM)
        sun_1200 = datetime(2026, 6, 14, 12, 0)
        status_sun = scheduler.get_shop_status(shoe_hours, sun_1200)
        self.assertFalse(status_sun["is_open"])
        expected_open = datetime(2026, 6, 15, 9, 0) # Monday 9:00 AM
        self.assertEqual(status_sun["next_change_dt"], expected_open)
        
        # Monday 18:00 (Closed, next opens Tuesday 9:00 AM)
        mon_1800 = datetime(2026, 6, 15, 18, 0)
        status_mon = scheduler.get_shop_status(shoe_hours, mon_1800)
        self.assertFalse(status_mon["is_open"])
        expected_open_tue = datetime(2026, 6, 16, 9, 0)
        self.assertEqual(status_mon["next_change_dt"], expected_open_tue)
        
        # Monday 06:00 (Closed, opens later today at 9:00 AM)
        mon_0600 = datetime(2026, 6, 15, 6, 0)
        status_mon_early = scheduler.get_shop_status(shoe_hours, mon_0600)
        self.assertFalse(status_mon_early["is_open"])
        expected_open_today = datetime(2026, 6, 15, 9, 0)
        self.assertEqual(status_mon_early["next_change_dt"], expected_open_today)

    def test_scheduler_exact_boundaries(self):
        # Split Cafe Monday interval: 07:00 - 11:00, 17:00 - 22:00
        cafe_hours = self.test_db["Split Caf\u00e9"]
        
        # Monday 07:00 (Exactly at start time) -> Open
        mon_0700 = datetime(2026, 6, 15, 7, 0)
        self.assertTrue(scheduler.is_open_at_dt(cafe_hours, mon_0700))
        
        # Monday 11:00 (Exactly at end time) -> Closed
        mon_1100 = datetime(2026, 6, 15, 11, 0)
        self.assertFalse(scheduler.is_open_at_dt(cafe_hours, mon_1100))
        
        # Monday 10:59 -> Open
        mon_1059 = datetime(2026, 6, 15, 10, 59)
        self.assertTrue(scheduler.is_open_at_dt(cafe_hours, mon_1059))
        
        # Late Night Bar: Saturday 00:00 - 03:00
        bar_hours = self.test_db["Late Night Bar"]
        
        # Saturday 02:59 -> Open
        sat_0259 = datetime(2026, 6, 20, 2, 59)
        self.assertTrue(scheduler.is_open_at_dt(bar_hours, sat_0259))
        
        # Saturday 03:00 -> Closed
        sat_0300 = datetime(2026, 6, 20, 3, 0)
        self.assertFalse(scheduler.is_open_at_dt(bar_hours, sat_0300))

class TestShopAgent(unittest.TestCase):
    
    def test_find_shop(self):
        shop_names = ["Shoe Shop", "Late Night Bar", "Split Caf\u00e9", "24/7 Mart"]
        
        self.assertEqual(agent.find_shop("is shoe shop open?", shop_names), "Shoe Shop")
        self.assertEqual(agent.find_shop("when is the split cafe open?", shop_names), "Split Caf\u00e9")
        self.assertEqual(agent.find_shop("is late night bar open?", shop_names), "Late Night Bar")
        self.assertEqual(agent.find_shop("tell me about the bar", shop_names), "Late Night Bar")
        self.assertEqual(agent.find_shop("grocery store hours", shop_names), "24/7 Mart")
        self.assertIsNone(agent.find_shop("is the bakery open?", shop_names))

    def test_extract_day(self):
        # Simulated now: Friday June 19, 2026
        now = datetime(2026, 6, 19, 15, 0)
        
        # Saturday
        dt, ok = agent.extract_day("is it open on Saturday?", now)
        self.assertTrue(ok)
        self.assertEqual(dt.date(), datetime(2026, 6, 20).date()) # Tomorrow
        
        # Monday
        dt, ok = agent.extract_day("Monday hours please", now)
        self.assertTrue(ok)
        self.assertEqual(dt.date(), datetime(2026, 6, 22).date()) # Next Mon
        
        # Today
        dt, ok = agent.extract_day("is it open right now?", now)
        self.assertTrue(ok)
        self.assertEqual(dt.date(), now.date())
        
        # Tomorrow
        dt, ok = agent.extract_day("tomorrow at 5 PM", now)
        self.assertTrue(ok)
        self.assertEqual(dt.date(), datetime(2026, 6, 20).date())

    def test_extract_time(self):
        h, m, ok = agent.extract_time("at 5 PM")
        self.assertTrue(ok)
        self.assertEqual((h, m), (17, 0))
        
        h, m, ok = agent.extract_time("at 5:30pm")
        self.assertTrue(ok)
        self.assertEqual((h, m), (17, 30))
        
        h, m, ok = agent.extract_time("at 09:15 AM")
        self.assertTrue(ok)
        self.assertEqual((h, m), (9, 15))
        
        h, m, ok = agent.extract_time("open at 14:00")
        self.assertTrue(ok)
        self.assertEqual((h, m), (14, 0))
        
        h, m, ok = agent.extract_time("open at midnight?")
        self.assertTrue(ok)
        self.assertEqual((h, m), (0, 0))
        
        h, m, ok = agent.extract_time("open at noon")
        self.assertTrue(ok)
        self.assertEqual((h, m), (12, 0))
        
        # Negatives
        _, _, ok = agent.extract_time("is it open tomorrow?")
        self.assertFalse(ok)

    @unittest.mock.patch.dict(os.environ, {}, clear=True)
    def test_agent_integration(self):
        # Mock file path not needed, we pass custom db if we test process_query
        # but let's test process_query using our test shop_hours.json we wrote to workspace
        workspace_path = os.path.dirname(os.path.abspath(__file__))
        json_path = os.path.join(workspace_path, "shop_hours.json")
        
        # Friday June 19, 2026 (15:35:42) - Friday Afternoon
        now = datetime(2026, 6, 19, 15, 35, 42)
        
        # 1. Shoe Shop - currently open, closes Friday at 5:00 PM (17:00)
        res = agent.process_query("Is Shoe Shop open now?", db_path=json_path, current_dt=now)
        self.assertIn("Yes, Shoe Shop is open", res)
        self.assertIn("closes today at 05:00 PM", res)
        
        # 2. Shoe Shop - Friday at 18:00 (closed, opens Saturday 10:00 AM)
        fri_1800 = datetime(2026, 6, 19, 18, 0)
        res = agent.process_query("Is Shoe Shop open?", db_path=json_path, current_dt=fri_1800)
        self.assertIn("No, Shoe Shop is closed", res)
        self.assertIn("earliest it will be open is tomorrow at 10:00 AM", res)
        
        # 3. Split Cafe - Monday at 2 PM (closed, opens today at 5:00 PM)
        mon_1400 = datetime(2026, 6, 15, 14, 0)
        res = agent.process_query("Is Split Cafe open on Monday at 2 PM?", db_path=json_path, current_dt=mon_1400)
        self.assertIn("No, Split Caf\u00e9 is closed", res)
        self.assertIn("earliest it will be open is today at 05:00 PM", res)

        # 4. Multi-shop fallback check - Shoe Shop and Split Cafe on Monday at 2 PM
        res_multi = agent.process_query("Are the Shoe Shop and Split Cafe open on Monday at 2 PM?", db_path=json_path, current_dt=mon_1400)
        self.assertIn("Yes, Shoe Shop is open", res_multi)
        self.assertIn("No, Split Caf\u00e9 is closed", res_multi)

    @unittest.mock.patch('agent.genai.Client')
    @unittest.mock.patch('agent.GENAI_AVAILABLE', True)
    @unittest.mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}, clear=True)
    def test_ai_parsing_flow(self, mock_client_class):
        # Mock GenAI response details
        mock_client = mock_client_class.return_value
        mock_response = unittest.mock.Mock()
        mock_response.text = '{"queries": [{"shop_name": "Split Caf\\u00e9", "target_day": "Monday", "target_time": "2 PM", "is_general_schedule_query": false}]}'
        mock_client.models.generate_content.return_value = mock_response
        
        workspace_path = os.path.dirname(os.path.abspath(__file__))
        json_path = os.path.join(workspace_path, "shop_hours.json")
        mon_1400 = datetime(2026, 6, 15, 14, 0)
        
        # Trigger query with mock AI
        res = agent.process_query(
            "Is the cafe open on Monday afternoon at 2?", 
            db_path=json_path, 
            current_dt=mon_1400
        )
        self.assertIn("No, Split Caf\u00e9 is closed", res)
        self.assertIn("earliest it will be open is today at 05:00 PM", res)
        
        # Verify client generate_content was called
        mock_client.models.generate_content.assert_called_once()

    @unittest.mock.patch('agent.genai.Client')
    @unittest.mock.patch('agent.GENAI_AVAILABLE', True)
    @unittest.mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}, clear=True)
    def test_ai_parsing_tricky_queries(self, mock_client_class):
        mock_client = mock_client_class.return_value
        mock_response = unittest.mock.Mock()
        # Tricky query: midnight Friday morning (which is Friday 00:00)
        mock_response.text = '{"queries": [{"shop_name": "Late Night Bar", "target_day": "Friday", "target_time": "midnight", "is_general_schedule_query": false}]}'
        mock_client.models.generate_content.return_value = mock_response
        
        workspace_path = os.path.dirname(os.path.abspath(__file__))
        json_path = os.path.join(workspace_path, "shop_hours.json")
        fri_noon = datetime(2026, 6, 19, 12, 0)
        
        # Test Friday at midnight (00:00)
        res = agent.process_query(
            "is the bar open at midnight Friday morning?",
            db_path=json_path,
            current_dt=fri_noon
        )
        self.assertIn("No, Late Night Bar is closed", res)
        self.assertIn("earliest it will be open is today at 08:00 PM", res)

    @unittest.mock.patch.dict(os.environ, {}, clear=True)
    def test_langgraph_routing(self):
        # 1. Test schedule query triggers scheduler node and matches 24/7 Mart
        state: agent.AgentState = {
            "messages": [{"role": "user", "content": "hey I want to get groceries can you help me with a shop that I can goto right away?"}],
            "current_dt": datetime(2026, 6, 19, 15, 35, 42),
            "next_node": "",
            "pending_shops": [],
            "subagent_outputs": {},
            "target_day": None,
            "target_time": None,
            "is_general_schedule_query": False,
            "response": ""
        }
        res_state = agent.app.invoke(state)
        self.assertIn("Yes, 24/7 Mart is open", res_state["response"])

        # 2. Test non-schedule query triggers general greeting and routes to end
        state_greeting: agent.AgentState = {
            "messages": [{"role": "user", "content": "hello there how are you"}],
            "current_dt": datetime(2026, 6, 19, 15, 35, 42),
            "next_node": "",
            "pending_shops": [],
            "subagent_outputs": {},
            "target_day": None,
            "target_time": None,
            "is_general_schedule_query": False,
            "response": ""
        }
        res_state_greeting = agent.app.invoke(state_greeting)
        self.assertIn("Admin Agent: Hello! I am here to coordinate your requests.", res_state_greeting["response"])

        # 3. Test schedule query for tea triggers scheduler node and matches Split Café
        state_tea: agent.AgentState = {
            "messages": [{"role": "user", "content": "hey I want to get a cup of tea, where can I go to get one right away?"}],
            "current_dt": datetime(2026, 6, 19, 15, 35, 42),
            "next_node": "",
            "pending_shops": [],
            "subagent_outputs": {},
            "target_day": None,
            "target_time": None,
            "is_general_schedule_query": False,
            "response": ""
        }
        res_state_tea = agent.app.invoke(state_tea)
        self.assertIn("No, Split Caf\u00e9 is closed", res_state_tea["response"])
        self.assertIn("earliest it will be open is today at 05:00 PM", res_state_tea["response"])

if __name__ == "__main__":
    unittest.main()
