"""Command-line entry point for the onboarding workflow demonstration."""

import argparse
import json
from pathlib import Path
from typing import Any

from agent import OnboardingAgent


CUSTOMERS_PATH = Path(__file__).parent / "data" / "customers.json"


def load_customers() -> list[dict[str, Any]]:
    with CUSTOMERS_PATH.open(encoding="utf-8") as customers_file:
        return json.load(customers_file)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the agentic customer onboarding demo.")
    parser.add_argument(
        "command",
        nargs="?",
        choices=("demo", "run"),
        default="demo",
        help="Run both demonstration scenarios or one customer workflow.",
    )
    parser.add_argument("customer_id", nargs="?", help="CRM customer ID when using 'run'.")
    args = parser.parse_args()

    customers = load_customers()
    agent = OnboardingAgent(customers)
    if args.command == "run":
        if not args.customer_id:
            parser.error("the 'run' command requires a customer_id")
        results = [agent.run(args.customer_id)]
    else:
        if args.customer_id:
            parser.error("customer_id can only be provided with the 'run' command")
        results = [agent.run(customer["id"]) for customer in customers]

    print(json.dumps(results[0] if args.command == "run" else results, indent=2))


if __name__ == "__main__":
    main()
