"""WhatsApp Setup - Browser window opens, scan QR directly from browser.

Run from your terminal:
    uv run python scripts/whatsapp_setup.py

A Chrome browser window will open showing WhatsApp Web.
Scan the QR code with your phone -> Session saved automatically.
"""

import sys
import shutil
import logging
from pathlib import Path

VAULT = Path(__file__).parent.parent
SESSION_PATH = VAULT / ".whatsapp_session"

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("WhatsAppSetup")


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("ERROR: Run: uv run playwright install chromium")
        sys.exit(1)

    # Fresh session - delete old/corrupted folder
    if SESSION_PATH.exists():
        shutil.rmtree(SESSION_PATH)
        print("Old session cleared.")

    SESSION_PATH.mkdir(exist_ok=True)

    print("=" * 50)
    print("WhatsApp Web - Setup")
    print("=" * 50)
    print()
    print("A Chrome browser window will open.")
    print("Scan the QR code directly from the browser!")
    print()

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            str(SESSION_PATH),
            channel="chrome",
            headless=False,
            slow_mo=200,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        )

        page = browser.pages[0] if browser.pages else browser.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )

        print("Opening WhatsApp Web...")
        page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)

        print()
        print("=" * 50)
        print("  QR code is visible in the browser window.")
        print("  Open WhatsApp on your phone:")
        print("  Settings > Linked Devices > Link a Device")
        print("  Scan the QR code shown in the browser.")
        print("=" * 50)
        print()
        print("Waiting for you to scan (5 minutes)...")

        # Wait for chat list to appear (means QR was scanned and logged in)
        try:
            page.wait_for_selector(
                '[data-testid="chat-list"], [aria-label="Chat list"]',
                timeout=300000,
            )
            print()
            print("SUCCESS! WhatsApp linked.")
        except Exception:
            print()
            print("Timeout. Please run the script again.")
            browser.close()
            sys.exit(1)

        # Give it a moment to fully sync
        page.wait_for_timeout(3000)
        browser.close()

    print()
    print(f"Session saved to: {SESSION_PATH}")
    print()
    print("WhatsApp is ready!")
    print("  - Watcher will monitor messages headlessly")
    print()
    print("Next step: Start orchestrator:")
    print("  uv run python orchestrator.py")


if __name__ == "__main__":
    main()
