"""
Hits the running API with the two required test inputs:
  1. A standard, well-specified business request.
  2. A complex/ambiguous request with missing and conflicting information,
     forcing the agent to make its own assumptions.

Run the server first:
    uvicorn app.main:app --reload
Then in another terminal:
    python test_client.py
"""
import json

import requests

BASE_URL = "http://127.0.0.1:8000"

STANDARD_REQUEST = {
    "request": (
        "Create a project proposal for building a customer feedback mobile app "
        "for a mid-size retail company. Include a timeline and a budget."
    )
}

COMPLEX_REQUEST = {
    "request": (
        "We had a meeting about the Q3 launch but I don't remember exactly who "
        "attended or what we finally decided, just write something up. My manager "
        "also wants it to double as a project plan for the next quarter, and also "
        "keep it under one page if possible even though that's basically two "
        "different documents."
    )
}


def run(label: str, payload: dict) -> None:
    print(f"\n{'=' * 70}\n{label}\n{'=' * 70}")
    print(f"Request: {payload['request']}\n")

    resp = requests.post(f"{BASE_URL}/agent", json=payload, timeout=180)
    print("HTTP status:", resp.status_code)

    if resp.status_code != 200:
        print("Error body:", resp.text)
        return

    data = resp.json()
    print("Detected document type:", data["document_type"])
    print("Title:", data["title"])
    print("Plan source (llm vs fallback):", data["plan"]["source"])

    print("\nAgent-generated task list:")
    for t in data["plan"]["tasks"]:
        print(f"  [{t['id']}] {t['section_heading']} -- {t['description']}")

    if data["assumptions"]:
        print("\nAssumptions the agent made:")
        for a in data["assumptions"]:
            print(f"  - {a}")

    print("\nExecution log:")
    for step in data["execution_log"]:
        print(f"  task={step['task_id']:<2} status={step['status']:<15} provider={step['provider']:<22} {step['duration_seconds']}s")

    print("\nMessage:", data["message"])
    print("Download:", BASE_URL + data["download_url"])


if __name__ == "__main__":
    run("TEST 1: Standard business request", STANDARD_REQUEST)
    run("TEST 2: Complex / ambiguous request", COMPLEX_REQUEST)
