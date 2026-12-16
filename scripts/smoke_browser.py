"""Optional developer smoke test; requires Playwright + Chromium."""
import argparse
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from editing_dna.server import LocalServer, FIXTURES
from playwright.sync_api import sync_playwright


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--chromium",default=None)
    parser.add_argument("--screenshot",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        source=root/"source";source.mkdir()
        shutil.copyfile(FIXTURES/"camera/IMG_0001.MOV",source/"Example.MOV")
        shutil.copyfile(FIXTURES/"audio/DJI_0001.WAV",source/"Example.WAV")
        server=LocalServer(0,database=root/"db/catalog.sqlite3")
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,headless=True)
                page=browser.new_page(viewport={"width":1440,"height":900})
                errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto(server.origin)
                page.locator("#version").filter(has_text="0.0.2.2").wait_for()
                page.locator("#archive-path").fill(str(source))
                assert page.get_by_role("radio",name="Smart scan",exact=False).is_checked()
                page.get_by_role("radio",name="Selected folder",exact=False).check()
                assert "selected folder" in page.locator("#scan-path-button").inner_text()
                page.get_by_role("radio",name="Deep scan",exact=False).check()
                assert page.locator("#scan-options").get_attribute("open") is not None
                page.get_by_role("radio",name="Smart scan",exact=False).check()
                page.locator("#archive-form button[type=submit]").click()
                page.locator("#scan-title").filter(has_text="Scan complete").wait_for()
                page.locator(".notification.success").filter(has_text="Scan complete").wait_for()
                page.get_by_role("button",name="Drives",exact=True).click()
                page.locator(".source-mode").filter(has_text="Smart scan").wait_for()
                page.locator("#refresh-drives").click()
                page.locator(".notification.success").filter(has_text="Drive availability refreshed").wait_for()
                page.get_by_role("button",name="Archive",exact=True).click()
                page.get_by_role("button",name="Example.MOV",exact=False).click()
                page.locator("#filename").filter(has_text="Example.MOV").wait_for()
                assert "480 × 270" in page.locator("#metrics").inner_text()
                page.locator("#grid-view").click()
                assert "grid" in page.locator("#archive-items").get_attribute("class")
                page.locator("#theme").click()
                assert page.locator("html").get_attribute("data-theme")=="dark"
                page.locator("#theme").click()
                page.reload()
                page.get_by_role("button",name="Example.WAV",exact=False).wait_for()
                page.get_by_role("button",name="Media inspector").click()
                page.locator("#path").fill(str(FIXTURES/"errors/no_audio.mov"))
                page.get_by_role("button",name="Inspect",exact=True).click()
                page.locator("#filename").filter(has_text="no_audio.mov").wait_for()
                assert "VIDEO WITHOUT AUDIO" in page.locator("#kind").inner_text()
                page.get_by_role("button",name="Archive",exact=True).click()
                if args.screenshot:page.screenshot(path=str(args.screenshot),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert not errors,errors
                browser.close()
            print("Browser smoke: scan, archive, metadata, grid, dark/light, restart, inspector, mobile overflow – PASS")
        finally:
            server.shutdown();server.server_close();thread.join(timeout=3)


if __name__=="__main__":
    main()
