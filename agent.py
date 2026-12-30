"""Agentic onboarding workflow backed by simulated CRM and email tools."""

from copy import deepcopy
import re
from typing import Any, Callable


REQUIRED_DOCUMENTS = {
    "smb": ["tax_registration", "bank_proof"],
    "enterprise": ["incorporation_certificate", "tax_registration", "bank_proof"],
}

DOCUMENT_LABELS = {
    "tax_registration": "tax registration certificate",
    "bank_proof": "bank account proof",
    "incorporation_certificate": "certificate of incorporation",
}


class CustomerNotFoundError(Exception):
    """Raised when the requested customer is not present in the CRM."""


class EmailDeliveryError(Exception):
    """Raised when the simulated email service cannot accept an address."""


class SimulatedCRM:
    """A small CRM API stand-in that records real workflow side effects."""

    def __init__(self, customers: list[dict[str, Any]]) -> None:
        self.customers = {customer["id"]: deepcopy(customer) for customer in customers}
        self.tool_calls: list[dict[str, Any]] = []

    def get_customer(self, customer_id: str) -> dict[str, Any]:
        self.tool_calls.append({"tool": "crm.get_customer", "customer_id": customer_id})
        try:
            return deepcopy(self.customers[customer_id])
        except KeyError as exc:
            raise CustomerNotFoundError(
                "Customer {!r} was not found in the CRM.".format(customer_id)
            ) from exc

    def create_follow_up(self, customer_id: str, reason: str) -> dict[str, str]:
        self.get_customer(customer_id)
        customer = self.customers[customer_id]
        follow_up = {"reason": reason, "status": "open"}
        customer.setdefault("follow_ups", []).append(follow_up)
        self.tool_calls.append(
            {
                "tool": "crm.create_follow_up",
                "customer_id": customer_id,
                "reason": reason,
            }
        )
        return follow_up

    def update_onboarding_status(self, customer_id: str, status: str) -> None:
        self.get_customer(customer_id)
        customer = self.customers[customer_id]
        customer["onboarding_status"] = status
        self.tool_calls.append(
            {
                "tool": "crm.update_onboarding_status",
                "customer_id": customer_id,
                "status": status,
            }
        )


class SimulatedEmailService:
    """Email API stand-in; rejects malformed addresses as an external service would."""

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, str]] = []

    def send(self, recipient: str, subject: str, body: str) -> dict[str, str]:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient):
            raise EmailDeliveryError(
                "Email service rejected invalid recipient address {!r}.".format(recipient)
            )
        message = {"to": recipient, "subject": subject, "body": body}
        self.sent_messages.append(message)
        return message


class OnboardingAgent:
    """Plans and executes onboarding steps while recording task state and tool calls."""

    def __init__(self, customers: list[dict[str, Any]]) -> None:
        self.crm = SimulatedCRM(customers)
        self.email_service = SimulatedEmailService()

    def run(self, customer_id: str) -> dict[str, Any]:
        first_tool_call = len(self.crm.tool_calls)
        first_email = len(self.email_service.sent_messages)
        state: dict[str, Any] = {
            "customer_id": customer_id,
            "status": "in_progress",
            "tasks": {},
            "plan": [],
            "events": [],
        }
        customer: dict[str, Any] = {}
        missing_documents: list[str] = []
        email_sent = False

        customer = self._step(
            state, "retrieve_customer_context", lambda: self.crm.get_customer(customer_id)
        )
        state["customer_context"] = {
            "name": customer["name"],
            "company": customer["company"],
            "industry": customer["industry"],
            "business_goal": customer["business_goal"],
            "engagement_history": customer["engagement_history"],
        }

        required = REQUIRED_DOCUMENTS.get(customer["business_type"])
        if required is None:
            raise ValueError(
                "Unsupported business type {!r} for customer {}.".format(
                    customer["business_type"], customer_id
                )
            )
        missing_documents = [
            document
            for document in required
            if document not in customer.get("documents_received", [])
        ]
        state["plan"] = [
            "Retrieve the CRM profile and engagement history.",
            "Generate and send a personalized introductory email.",
            "Check the required onboarding documents.",
            "Create follow-ups for missing documents or email exceptions.",
            "Update onboarding status in the CRM.",
        ]
        state["tasks"]["plan"] = {"status": "completed"}
        state["events"].append(
            "Planned onboarding for {} using the {} document checklist.".format(
                customer["company"], customer["business_type"]
            )
        )

        email_subject = "Getting started with {}".format(customer["company"])
        email_body = self._personalize_email(customer)

        def send_email() -> None:
            self.email_service.send(customer["email"], email_subject, email_body)

        try:
            self._step(state, "send_introductory_email", send_email)
            email_sent = True
            state["tasks"]["verify_email_and_resend"] = {
                "status": "completed",
                "result": "Not needed",
            }
        except EmailDeliveryError as exc:
            state["events"].append("Email exception handled: {}".format(exc))
            state["tasks"]["verify_email_and_resend"] = {
                "status": "pending",
                "detail": "Verify the contact email and resend the welcome email.",
            }
            self._step(
                state,
                "recover_email_delivery",
                lambda: self.crm.create_follow_up(
                    customer_id, "Verify the contact email and resend the welcome email."
                ),
            )

        self._step(
            state,
            "check_required_documents",
            lambda: {
                "required": required,
                "received": customer.get("documents_received", []),
                "missing": missing_documents,
            },
        )
        if missing_documents:
            labels = [DOCUMENT_LABELS.get(item, item.replace("_", " ")) for item in missing_documents]
            reason = "Collect missing onboarding documents: {}.".format(", ".join(labels))
            self._step(
                state,
                "create_document_follow_up",
                lambda: self.crm.create_follow_up(customer_id, reason),
            )
            state["tasks"]["await_missing_documents"] = {
                "status": "pending",
                "documents": missing_documents,
            }
        else:
            state["tasks"]["create_document_follow_up"] = {"status": "completed", "result": "Not needed"}
            state["tasks"]["await_missing_documents"] = {
                "status": "completed",
                "result": "Not needed",
            }

        if not email_sent:
            final_status = "needs_attention"
        elif missing_documents:
            final_status = "documents_pending"
        else:
            final_status = "onboarding_complete"
        self._step(
            state,
            "update_crm_status",
            lambda: self.crm.update_onboarding_status(customer_id, final_status),
        )
        state["status"] = final_status
        state["crm_customer"] = deepcopy(self.crm.customers[customer_id])
        state["sent_emails"] = self.email_service.sent_messages[first_email:]
        state["tool_calls"] = self.crm.tool_calls[first_tool_call:]
        return state

    @staticmethod
    def _personalize_email(customer: dict[str, Any]) -> str:
        history = " ".join(customer.get("engagement_history", []))
        return (
            "Hi {name},\n\n"
            "Welcome to our team. I understand that {goal} "
            "Based on your recent conversation, {history} "
            "We can help your {industry} team get started. "
            "Reply to this email and we will coordinate the next steps.\n\n"
            "Best,\nCustomer Success"
        ).format(
            name=customer["name"],
            goal=customer["business_goal"],
            history=history,
            industry=customer["industry"],
        )

    @staticmethod
    def _step(
        state: dict[str, Any], name: str, action: Callable[[], Any]
    ) -> Any:
        task = state["tasks"].setdefault(name, {})
        task["status"] = "in_progress"
        try:
            result = action()
        except EmailDeliveryError as exc:
            task["status"] = "failed"
            task["error"] = str(exc)
            raise
        task["status"] = "completed"
        if result is not None:
            task["result"] = result
        return result
