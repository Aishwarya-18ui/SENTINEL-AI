import unittest

from ai_engine.planner import create_action_plan


class TestPlanner(unittest.TestCase):
    def test_create_action_plan_escalates_unknown(self) -> None:
        analysis = {
            "category": "UNKNOWN",
            "diagnosis": "Root cause could not be determined",
            "needs_human_review": True,
        }
        plan = create_action_plan(analysis)
        self.assertEqual(plan["category"], "UNKNOWN")
        self.assertTrue(plan["requires_human_review"])
        self.assertTrue(plan["steps"])
        self.assertTrue(any(step["action"] == "escalate_to_human" for step in plan["steps"]))


if __name__ == "__main__":
    unittest.main()
