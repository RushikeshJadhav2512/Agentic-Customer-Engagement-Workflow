import json
from pathlib import Path
import unittest

from agent import OnboardingAgent


CUSTOMERS_PATH = Path(__file__).parents[1] / "data" / "customers.json"


class OnboardingAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with CUSTOMERS_PATH.open(encoding="utf-8") as customers_file:
            cls.customers = json.load(customers_file)

    def test_onboarding_sends_email_and_tracks_missing_documents(self):
        result = OnboardingAgent(self.customers).run("CUST-1001")

        self.assertEqual(result["status"], "documents_pending")
        self.assertEqual(result["tasks"]["send_introductory_email"]["status"], "completed")
        self.assertEqual(result["tasks"]["create_document_follow_up"]["status"], "completed")
        self.assertEqual(result["tasks"]["await_missing_documents"]["status"], "pending")
        self.assertEqual(result["tasks"]["verify_email_and_resend"]["status"], "completed")
        self.assertEqual(len(result["sent_emails"]), 1)
        self.assertIn("ERP", result["sent_emails"][0]["body"])
        self.assertEqual(
            result["crm_customer"]["follow_ups"][0]["status"],
            "open",
        )
        self.assertEqual(
            result["tasks"]["check_required_documents"]["result"]["missing"],
            ["bank_proof"],
        )

    def test_invalid_email_is_recorded_and_recovered_with_manual_follow_up(self):
        result = OnboardingAgent(self.customers).run("CUST-1002")

        self.assertEqual(result["status"], "needs_attention")
        self.assertEqual(result["tasks"]["send_introductory_email"]["status"], "failed")
        self.assertIn("invalid recipient", result["tasks"]["send_introductory_email"]["error"])
        self.assertEqual(result["tasks"]["recover_email_delivery"]["status"], "completed")
        self.assertEqual(result["tasks"]["verify_email_and_resend"]["status"], "pending")
        self.assertEqual(result["sent_emails"], [])
        self.assertTrue(
            any("Verify the contact email" in follow_up["reason"]
                for follow_up in result["crm_customer"]["follow_ups"])
        )

    def test_demo_runs_keep_customer_results_isolated(self):
        agent = OnboardingAgent(self.customers)

        first = agent.run("CUST-1001")
        second = agent.run("CUST-1002")

        self.assertEqual(len(first["sent_emails"]), 1)
        self.assertEqual(second["sent_emails"], [])
        self.assertTrue(
            all(call["customer_id"] == "CUST-1001" for call in first["tool_calls"])
        )
        self.assertTrue(
            all(call["customer_id"] == "CUST-1002" for call in second["tool_calls"])
        )
        self.assertEqual(
            first["tasks"]["retrieve_customer_context"]["result"]["onboarding_status"],
            "new",
        )


if __name__ == "__main__":
    unittest.main()
