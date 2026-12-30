# Agentic Customer Engagement Workflow

This prototype implements **Option A: New Customer Onboarding** using Python's
standard library. Its simulated CRM and email service make tool calls and
workflow side effects visible without external credentials or network access.

## Architecture

- `data/customers.json` is the CRM seed data, including customer profiles,
  engagement history, and received documents.
- `OnboardingAgent` retrieves customer context, plans the steps, personalizes a
  welcome email, compares received documents with the business-type checklist,
  creates follow-up tasks, and updates the CRM onboarding status.
- `SimulatedCRM` and `SimulatedEmailService` are explicit tool/API stand-ins.
  The workflow result includes their calls, sent messages, updated CRM record,
  and per-task state (`pending`, `in_progress`, `completed`, or `failed`).
- Expected email delivery errors are surfaced in task state and trigger manual
  contact follow-up rather than being silently ignored.

## Run

From this directory:

```powershell
python main.py demo
```

The demo runs both seeded customers:

- `CUST-1001` completes email delivery and creates a follow-up for the missing
  bank proof; the CRM status becomes `documents_pending`.
- `CUST-1002` deliberately has a malformed email. The email task is marked
  failed, a manual verification/resend follow-up is created, and the CRM status
  becomes `needs_attention`.

Run one customer workflow:

```powershell
python main.py run CUST-1001
```

Run the focused tests:

```powershell
python -m unittest discover -s tests -v
```

## Extension points

Replace `SimulatedCRM` and `SimulatedEmailService` with adapters for a real CRM
and email provider. The workflow orchestration and state shape can remain
unchanged; production adapters should add authentication, retries, and durable
workflow storage.
