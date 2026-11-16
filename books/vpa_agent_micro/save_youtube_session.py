"""
YouTube Session Cookie Exporter for VPS Anti-Bot Bypass.

Run this script ONCE on your Windows VPS (or copy youtube_cookies.json from local PC):
python VPA_Agent/save_youtube_session.py

It launches Chrome in headed mode, navigates to YouTube, waits for you to clear any CAPTCHA/sign-in,
and exports youtube_cookies.json to VPA_Agent/ for automatic ingestion by BloombergStreamProcessor.
"""

import os
import json
import time
from playwright.sync_api import sync_playwright

def export_cookies():
    cookie_path = os.path.join(os.path.dirname(__file__), "youtube_cookies.json")
    print("🚀 Launching Browser to establish YouTube session...")
    print("👉 If YouTube asks for sign-in or bot verification on your VPS screen, complete it in the opened browser window.")
    
    with sync_playwright() as p:
        # Launch headed browser so user can see/complete verification on VPS GUI
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720}
        )
        page = context.new_page()
        page.goto("https://www.youtube.com/watch?v=QB5BNdBFujE", wait_until="domcontentloaded")
        
        print("\n⌛ Waiting 30 seconds for page to settle / user verification...")
        print("Press ENTER in this terminal once the Bloomberg video is playing cleanly to save cookies!")
        
        try:
            input("\n[PRESS ENTER TO SAVE COOKIES AND EXIT] ")
        except Exception:
            time.sleep(20)

        cookies = context.cookies()
        with open(cookie_path, "w") as f:
            json.dump(cookies, f, indent=2)
            
        print(f"\n✅ YouTube cookies saved successfully to: {cookie_path}")
        browser.close()

if __name__ == "__main__":
    export_cookies()
