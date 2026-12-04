import unittest

from ai_engine.diagnosis import diagnose_incident


class TestDiagnosis(unittest.TestCase):
    def test_diagnose_network_packet_loss(self) -> None:
        result = diagnose_incident(
            category="NETWORK",
            description="Employees are experiencing network connectivity issues",
            observations={"packet_loss": 12},
        )
        self.assertIn("diagnosis", result)
        self.assertTrue(result["evidence"])
        self.assertEqual(result["confidence"], "HIGH")


if __name__ == "__main__":
    unittest.main()
