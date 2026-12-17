"""Optional developer smoke test; requires Playwright + Chromium."""
import argparse
import shutil
import subprocess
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
        # WebM/VP8 works even with Chromium builds without proprietary H.264.
        subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(FIXTURES/"camera/IMG_0001.MOV"),
                        "-an","-c:v","libvpx","-threads","1",str(source/"Browser video.webm")],check=True)
        for i in range(45):
            (source/(f"Project {i:02} — "+"long folder name "*4+".fcpxml")).write_text("<fcpxml/>")
        server=LocalServer(0,database=root/"db/catalog.sqlite3")
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,headless=True)
                page=browser.new_page(viewport={"width":1440,"height":900})
                errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto(server.origin)
                page.locator("#version").filter(has_text="0.0.3").wait_for()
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
                page.locator("#preview-panel video").wait_for()
                page.get_by_role("button",name="Browser video.webm",exact=False).click()
                page.wait_for_function("document.querySelector('#preview-media video')?.readyState >= 2")
                page.locator("#preview-media video").evaluate("v=>v.play()")
                page.wait_for_function("document.querySelector('#preview-media video')?.currentTime > 0.1")
                page.get_by_role("button",name="Example.WAV",exact=False).click()
                page.wait_for_function("document.querySelector('#preview-media audio')?.readyState >= 2")
                page.locator("#preview-media audio").evaluate("a=>a.play()")
                page.wait_for_function("document.querySelector('#preview-media audio')?.currentTime > 0.1")
                page.get_by_role("button",name="Project 01",exact=False).click()
                page.locator("#preview-panel").wait_for(state="hidden")
                assert page.locator("#file-panel").get_attribute("open") is None
                page.locator("#file-panel summary").click()
                assert page.locator("#filepath").is_visible()
                page.evaluate("window.scrollTo(0,document.documentElement.scrollHeight)")
                bounds=page.locator("#inspector-panel").bounding_box()
                assert bounds and 0<=bounds["y"]<100
                # Clicking a currently visible row should not reset page scroll.
                page.get_by_role("button",name="Project 44",exact=False).click()
                assert page.evaluate("window.scrollY")>0
                page.locator("#scan-history summary").first.click()
                page.locator(".history-run").first.wait_for()
                page.locator(".history-run summary").first.click()
                assert "Known/reused" in page.locator(".history-run").first.inner_text()
                page.evaluate("window.scrollTo(0,0)")
                page.locator("#grid-view").click()
                assert "grid" in page.locator("#archive-items").get_attribute("class")
                page.locator("#theme").click()
                assert page.locator("html").get_attribute("data-theme")=="dark"
                page.locator("#theme").click()
                page.reload()
                page.get_by_role("button",name="Example.WAV",exact=False).wait_for()
                page.locator("#scan-history summary").first.click()
                page.locator(".history-run").first.wait_for()
                page.get_by_role("button",name="Media inspector").click()
                page.locator("#path").fill(str(FIXTURES/"errors/no_audio.mov"))
                page.get_by_role("button",name="Inspect",exact=True).click()
                page.locator("#filename").filter(has_text="no_audio.mov").wait_for()
                assert "VIDEO WITHOUT AUDIO" in page.locator("#kind").inner_text()
                page.get_by_role("button",name="Archive",exact=True).click()
                page.locator("#work-controls").click()
                assert not page.locator("#archive-form").is_visible()
                page.locator("#toggle-filters").click()
                assert page.locator("#filter-kind").is_visible()
                page.get_by_role("button",name="Projects",exact=True).click()
                page.locator("#xml-path").fill(str(FIXTURES/"xml/old_project.fcpxml"))
                page.locator("#xml-submit").click()
                page.locator(".xml-timeline summary").first.click()
                page.locator(".xml-clip").filter(has_text="IMG_0001.MOV").wait_for()
                page.locator(".xml-asset > summary").first.click()
                page.locator(".xml-asset input").fill("Example.MOV")
                page.get_by_role("button",name="Search archive").click()
                page.get_by_role("button",name="Confirm link").click()
                page.locator(".link-confirmed").wait_for()
                page.reload()
                page.locator(".recent-import").first.click()
                page.locator(".link-confirmed").wait_for()
                page.get_by_role("button",name="Archive",exact=True).click()
                if args.screenshot:page.screenshot(path=str(args.screenshot),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert not errors,errors
                browser.close()
            print("Browser smoke: scans, direct audio/video playback, XML, history, sticky inspector, metadata, restart and mobile overflow – PASS")
        finally:
            server.shutdown();server.server_close();thread.join(timeout=3)


if __name__=="__main__":
    main()
