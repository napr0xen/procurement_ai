"""Create a demonstration workspace through the public API, with synthetic data only.

    PV_DEMO_PASSWORD=... python -m scripts.seed_demo [http://127.0.0.1:8000]

Creates admin@demo.example and approver@demo.example. Safe to run once per database.
"""

import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

from ml import synth


def main(base: str) -> None:
    load_dotenv(Path(__file__).parent.parent / ".env")
    password = os.environ["PV_DEMO_PASSWORD"]
    with httpx.Client(base_url=f"{base}/api", timeout=120) as http:

        def call(method, path, **kw):
            r = http.request(method, path, **kw)
            if r.status_code >= 300:
                sys.exit(f"{method} {path}: {r.status_code} {r.text}")
            return r.json()

        session = call(
            "POST",
            "/auth/register",
            json={
                "organisation": "Demo: Alnoor Retail Group (synthetic data)",
                "name": "Demo Administrator",
                "email": "admin@demo.example",
                "password": password,
            },
        )
        http.headers["Authorization"] = f"Bearer {session['token']}"
        approver = next(r for r in call("GET", "/roles") if r["name"] == "Approver")
        call(
            "POST",
            "/users",
            json={
                "name": "Demo Approver",
                "email": "approver@demo.example",
                "password": password,
                "role_id": approver["id"],
            },
        )
        request = call(
            "POST",
            "/requests",
            json={
                "title": "50 business laptops with docks",
                "min_warranty_months": 36,
                "max_delivery_days": 30,
                "items": [{"description": d, "quantity": q} for d, q in synth.REQUEST_ITEMS],
            },
        )
        docs = synth.demo_documents()
        for name, data in docs.items():
            if name.startswith("quotation"):
                call(
                    "POST",
                    "/documents",
                    files={"file": (name, data)},
                    data={"request_id": str(request["id"])},
                )
        print(json.dumps({"request_id": request["id"], "email": "admin@demo.example"}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")
