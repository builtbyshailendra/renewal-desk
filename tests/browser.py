"""Two people, two copies of the server, one contract: from the planner to a letter at the mail gateway.

    python tests/browser.py http://localhost:8000 [http://localhost:8001]

Needs a running service with the contracts loaded, and Playwright with Chrome. CI runs it against compose.
"""
import os
import sys
import time

from playwright.sync_api import Page, sync_playwright

first, second = sys.argv[1], sys.argv[-1]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--no-sandbox"])
        problems: list[str] = []

        def sign_in(url: str, name: str) -> Page:
            page = browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
            page.on("pageerror", lambda e: problems.append(str(e)))
            page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
            page.goto(url)
            page.fill("#name", name)
            page.fill("#password", "demo")
            page.click('button:has-text("Sign in")')
            page.wait_for_selector(".tick")
            return page

        ana = sign_in(first, "ana")
        ana.click(".list tbody tr:has-text('Check it'):not(:has-text('doubt')) a")
        ana.wait_for_selector(".paper mark")
        name = ana.inner_text("h1")
        ana.click('button:has-text("Confirm")')
        ana.click('button:has-text("Send notice")')
        ana.wait_for_selector("text=waiting for a second person")

        ben = sign_in(second, "ben")
        ben.click("nav >> text=Decisions")
        ben.click('article button:has-text("Approve")')
        ben.wait_for_selector("text=ben approved it")
        for _ in range(20):  # the worker looks every five seconds
            ben.click("nav >> text=Year ahead")
            ben.click("nav >> text=Decisions")
            ben.wait_for_selector("article")
            if "handed to the mail gateway" in ben.inner_text("article"):
                break
            time.sleep(1)
        else:
            raise SystemExit("the letter never reached the mail gateway")
        assert name in ben.inner_text("article")
        assert not problems, problems
        browser.close()
        print(f"{name}: confirmed by ana, approved by ben, letter delivered")


if __name__ == "__main__":
    main()
