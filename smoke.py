"""Run with the seeded local store on localhost:8000."""

import os
import secrets
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROME"),
        args=[
            "--no-sandbox",
            "--single-process",
            "--no-zygote",
            "--disable-gpu",
            "--disable-software-rasterizer",
            "--use-gl=disabled",
            "--disable-dev-shm-usage",
        ],
    )
    page = browser.new_page()
    page.set_default_timeout(4000)
    page.on("pageerror", lambda e: print(e))
    for width, height in [(1440, 940), (390, 844)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.goto("http://localhost:8000")
        page.wait_for_selector("article")
        assert page.locator("article").count() == 140
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=f"preview-{width}.png")
        page.get_by_role("searchbox").fill("studio")
        page.locator(".detail").first.click()

        def click(name):
            page.locator("dialog").get_by_role("button", name=name, exact=True).click()

        click("Add Studio Headphones")
        click("View bag")
        click("Sign in to checkout")
        click("Create account")
        page.get_by_placeholder("Username").fill("qa" + secrets.token_hex(6))
        page.get_by_placeholder("Password").fill(secrets.token_urlsafe())
        click("Create account")
        page.locator("textarea").fill("Example test lane 12")
        click("Checkout · ₹1,499")
        page.get_by_text("simulated", exact=False).first.wait_for()
        click("Sign out")
        page.locator("dialog").wait_for(state="hidden")
        print(width, "passed")
    browser.close()
