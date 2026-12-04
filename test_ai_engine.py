import unittest

from ai_engine.ai_engine import analyse_incident


class TestAIEngine(unittest.TestCase):
    def test_analyse_incident_returns_structured_report(self) -> None:
        result = analyse_incident(
            description="Production down, all users affected",
            observations={"connection_pool_usage": 95},
        )
        self.assertEqual(result["incident"], "Production down, all users affected")
        self.assertIn("category", result)
        self.assertEqual(result["priority"], "CRITICAL")
        self.assertIn("diagnosis", result)
        self.assertIsInstance(result["action_plan"], list)
        self.assertTrue(result["action_plan"])


if __name__ == "__main__":
    unittest.main()
