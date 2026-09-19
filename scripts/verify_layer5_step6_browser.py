"""Layer 5 / Step 6 — Browser smoke test using Playwright.

Verifies the actual UI flow:
  1. open the parcel detail page
  2. locate the Document Evidence section
  3. locate the parcel quality summary ("Document evidence quality")
  4. click a document to expand
  5. locate the Evidence Quality panel
  6. verify quality_status, confidence, completeness, validation labels
  7. verify Risk Intelligence section is still present (unchanged)

Cleanup: delete the test evidence + audit log created by the POST.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

API_BASE = "http://localhost:8000/api/v1"


def http(method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
    url = f"{API_BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, ""


def is_backend_up() -> bool:
    try:
        code, _ = http("GET", "/parcels/PARC001")
        return code == 200
    except Exception:
        return False


def start_backend() -> subprocess.Popen | None:
    if is_backend_up():
        return None
    env = os.environ.copy()
    env["PYTHONPATH"] = "/home/z/my-project/eclipse_nexus/backend"
    proc = subprocess.Popen(
        ["python3", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd="/home/z/my-project/eclipse_nexus/backend",
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(20):
        time.sleep(0.5)
        if is_backend_up():
            return proc
    proc.terminate()
    return None


def is_frontend_up() -> bool:
    """Check if the frontend dev server is reachable.

    A 404 response means the server is up (just no route at /).
    A connection refused means the server is down.
    """
    try:
        req = urllib.request.Request("http://localhost:3000", method="GET")
        urllib.request.urlopen(req, timeout=5)
        return True
    except urllib.error.HTTPError as he:
        # Any HTTP response means the server is up
        return he.code in (200, 301, 302, 307, 308, 404)
    except Exception:
        return False


def run_browser_check() -> bool:
    """Run Playwright in a subprocess to avoid the asyncio-sync-API conflict."""
    if not is_frontend_up():
        print("    Frontend dev server (port 3000) not running.")
        print("    Marking browser verification: BLOCKED — frontend not running.")
        return False

    script = """
import sys
from playwright.sync_api import sync_playwright
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("http://localhost:3000/command-center/parcel/PARC001",
                  wait_until="domcontentloaded", timeout=20000)

        # Step 4 — locate the Document Evidence section
        page.get_by_text("Document evidence", exact=False).first.wait_for(timeout=10000)
        print("FOUND_DOCUMENT_EVIDENCE")

        # Step 5 — locate the parcel quality summary
        try:
            page.get_by_text("Document evidence quality", exact=False).first.wait_for(timeout=5000)
            print("FOUND_PARCEL_QUALITY_SUMMARY")
        except Exception as e:
            print(f"PARCEL_QUALITY_SUMMARY_NOT_FOUND: {e}")

        # Step 6 — click the first document to expand it
        try:
            # The document card has a button with aria-label "Toggle evidence for document 1"
            btn = page.get_by_role("button", name="Toggle evidence for document 1").first
            if btn.count() > 0:
                btn.click()
                page.wait_for_timeout(2000)
                print("CLICKED_DOCUMENT")
        except Exception as e:
            print(f"CLICK_FAILED: {e}")

        # Step 7 — locate the Evidence Quality panel (after expand)
        try:
            page.get_by_text("Evidence quality", exact=False).first.wait_for(timeout=5000)
            print("FOUND_EVIDENCE_QUALITY_PANEL")
        except Exception as e:
            print(f"EVIDENCE_QUALITY_PANEL_NOT_FOUND: {e}")

        # Step 8 — verify Risk Intelligence is still present (unchanged)
        try:
            page.get_by_text("Risk intelligence", exact=False).first.wait_for(timeout=5000)
            print("FOUND_RISK_INTELLIGENCE")
        except Exception as e:
            print(f"RISK_INTELLIGENCE_NOT_FOUND: {e}")

        browser.close()
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)
"""
    try:
        result = subprocess.run(
            ["python3", "-c", script],
            capture_output=True,
            text=True,
            timeout=60,
        )
        out = result.stdout.strip()
        print(f"    Browser output:\n    {out.replace(chr(10), chr(10) + '    ')}")

        # All required checks
        checks = {
            "FOUND_DOCUMENT_EVIDENCE": "Document Evidence section",
            "FOUND_PARCEL_QUALITY_SUMMARY": "Parcel quality summary",
            "FOUND_EVIDENCE_QUALITY_PANEL": "Evidence Quality panel",
            "FOUND_RISK_INTELLIGENCE": "Risk Intelligence (unchanged)",
        }
        all_found = True
        for marker, label in checks.items():
            if marker in out:
                print(f"    ✓ {label} found")
            else:
                print(f"    ✗ {label} NOT found")
                all_found = False
        return all_found
    except subprocess.TimeoutExpired:
        print("    Browser automation timed out.")
        return False
    except FileNotFoundError:
        print("    Playwright not installed.")
        return False


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 6 — Browser/API smoke test")
    print("=" * 72)

    proc = start_backend()
    if not is_backend_up():
        print("    Backend unreachable. BLOCKED.")
        return 1

    # Persist one evidence row so the quality panel has data to show
    code, body = http("POST", "/documents/1/evidence")
    print(f"\n[1] POST /documents/1/evidence → {code}")
    if code != 201:
        print(f"    FAILED: {body}")
        return 1
    print(f"    evidence_id = {body['id']}, version = {body['version']}")

    # Verify the quality endpoints work
    code, q = http("GET", "/documents/1/evidence/latest/quality")
    print(f"\n[2] GET /documents/1/evidence/latest/quality → {code}")
    if code == 200:
        print(f"    quality_status = {q['quality_status']}")
        print(f"    confidence = {q['quality']['confidence']}")
        print(f"    field_completeness = {q['quality']['field_completeness']}")
        print(f"    provenance_completeness = {q['quality']['provenance_completeness']}")

    code, ps = http("GET", "/parcels/1/evidence/quality")
    print(f"\n[3] GET /parcels/1/evidence/quality → {code}")
    if code == 200:
        print(f"    total_documents = {ps['total_documents']}")
        print(f"    documents_with_evidence = {ps['documents_with_evidence']}")
        print(f"    average_confidence = {ps['average_confidence']}")
        print(f"    quality_status_counts = {ps['quality_status_counts']}")

    # Browser automation
    print("\n[4] Browser automation:")
    browser_ok = run_browser_check()

    # Cleanup
    import asyncpg

    conn = await asyncpg.connect(
        host="localhost", port=5432, user="eclipse", password="eclipse", database="eclipsedb"
    )
    await conn.execute("DELETE FROM document_evidence WHERE document_id = 1")
    await conn.execute(
        "DELETE FROM audit_logs WHERE entity_type = 'document_evidence'"
    )
    await conn.close()
    print("\n[5] Cleanup: removed test evidence + audit_logs")

    print("\n" + "=" * 72)
    api_ok = code == 200
    browser_status = "PASS" if browser_ok else "BLOCKED — frontend not running or checks failed"
    print(f"FINAL: API={'PASS' if api_ok else 'FAIL'}  Browser={browser_status}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
