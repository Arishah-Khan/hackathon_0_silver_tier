"""LinkedIn Setup - First-time login to save Playwright session.

Run from your terminal:
    uv run python scripts/linkedin_setup.py

A browser window will open. Log in to LinkedIn manually.
Session saved to .linkedin_cookies.json -> future runs will be headless.
"""

import json
import sys
import logging
from pathlib import Path

VAULT = Path(__file__).parent.parent
COOKIES_FILE = VAULT / ".linkedin_cookies.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("LinkedInSetup")


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("ERROR: Run: uv run playwright install chromium")
        sys.exit(1)

    print("=" * 50)
    print("LinkedIn - First Time Setup")
    print("=" * 50)
    print()
    print("A browser window will open.")
    print("Log in to LinkedIn manually.")
    print("Session will be saved for headless future runs.")
    print()

    with sync_playwright() as p:
        # Try system Chrome first, fallback to Playwright Chromium
        launch_args = dict(
            headless=False,
            slow_mo=500,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-infobars",
            ],
        )
        try:
            browser = p.chromium.launch(channel="chrome", **launch_args)
            print("Using system Chrome browser.")
        except Exception:
            try:
                browser = p.chromium.launch(channel="msedge", **launch_args)
                print("Using system Edge browser.")
            except Exception:
                browser = p.chromium.launch(**launch_args)
                print("Using Playwright Chromium browser.")

        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )

        # Go to LinkedIn
        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=30000)

        # Check if already logged in
        if "feed" in page.url or "/in/" in page.url:
            print("Already logged in! Session is valid.")
            storage = context.storage_state()
            COOKIES_FILE.write_text(json.dumps(storage, indent=2), encoding="utf-8")
            browser.close()
            print(f"\nSESSION SAVED: {COOKIES_FILE}")
            print("LinkedIn MCP server is ready.")
            return

        print("Browser opened. Please:")
        print("  1. Enter your LinkedIn email and password")
        print("  2. Complete any 2FA if prompted")
        print("  3. Wait until your feed loads")
        print()
        print("Waiting for you to log in (5 minutes max)...")

        try:
            page.wait_for_url("**/feed/**", timeout=300000)
            print()
            print("SUCCESS! LinkedIn login detected.")
        except Exception:
            if "linkedin.com" in page.url and "login" not in page.url:
                print()
                print("SUCCESS! LinkedIn session active.")
            else:
                print()
                print("Timeout or error. Please run the script again.")
                browser.close()
                sys.exit(1)

        # Save cookies and storage state
        storage = context.storage_state()
        COOKIES_FILE.write_text(json.dumps(storage, indent=2), encoding="utf-8")
        browser.close()

    print()
    print(f"Session saved to: {COOKIES_FILE}")
    print()
    print("LinkedIn is ready!")
    print("  - MCP server can post content after approval")
    print()
    print("Next steps:")
    print("  1. Restart Claude Code (to reload MCP server)")
    print("  2. Then use /linkedin-post <topic>")


if __name__ == "__main__":
    main()
