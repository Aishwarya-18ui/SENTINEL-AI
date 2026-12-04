import unittest

from ai_engine.classifier import classify_incident, detect_priority


class TestClassifier(unittest.TestCase):
    def test_classify_and_detect_priority(self) -> None:
        cases = [
            ("Production down, all users affected", "SERVER", "CRITICAL"),
            ("Database service unavailable", "DATABASE", "HIGH"),
            ("Application is running slowly", "APPLICATION", "MEDIUM"),
            ("Minor login issue", "AUTH", "LOW"),
        ]
        for incident, expected_cat, expected_prio in cases:
            category = classify_incident(incident)
            priority = detect_priority(incident)
            self.assertIn(expected_cat, category["category"])
            self.assertEqual(priority, expected_prio)


if __name__ == "__main__":
    unittest.main()
