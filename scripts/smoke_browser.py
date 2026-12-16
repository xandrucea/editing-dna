"""Optional developer smoke test; requires Playwright + Chromium (not app dependencies)."""
import argparse
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from editing_dna.server import LocalServer, FIXTURES
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", default=None, help="Path to installed Chromium; omit for Playwright-managed browser")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    server = LocalServer(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium, headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(server.origin)
            page.get_by_role("button", name="Kamera · IMG_0001.MOV", exact=False).first.click()
            page.locator("#filename").filter(has_text="IMG_0001.MOV").wait_for()
            assert "480 × 270" in page.locator("#metrics").inner_text()
            assert "Audio" in page.locator("#tracks").inner_text() or "audio" in page.locator("#tracks").inner_text()
            if args.screenshot:
                page.screenshot(path=str(args.screenshot), full_page=True)
            page.get_by_role("button", name="DJI · durchgehende Tonspur", exact=False).click()
            page.locator("#filename").filter(has_text="DJI_0001.WAV").wait_for()
            assert "48000 Hz" in page.locator("#tracks").inner_text()
            assert "16:00:00" in page.locator("#times").inner_text()
            page.get_by_role("button", name="Defekte Datei", exact=False).click()
            page.locator("#message.error").wait_for()
            page.locator("#path").fill(str(FIXTURES/"errors/no_audio.mov"))
            page.get_by_role("button",name="Untersuchen").click()
            page.locator("#filename").filter(has_text="no_audio.mov").wait_for()
            assert "VIDEO OHNE AUDIO" in page.locator("#kind").inner_text()
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
            browser.close()
        print("Browser smoke: sample selection, video metadata, DJI metadata, invalid media, manual path, mobile overflow, JS errors – PASS")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
