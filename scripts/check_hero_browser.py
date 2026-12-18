"""Exercise the storefront intro against a running Django server using Chrome."""

import argparse
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright


def expect_storefront(page):
    expect(page.locator("#hero-title")).to_be_visible()
    expect(page.locator("#intro-controls")).to_be_hidden()
    expect(page.locator("#intro-video")).to_have_js_property("paused", True)
    expect(page.locator("html")).not_to_have_css("overflow-y", "hidden")
    expect(page.locator(".hero-actions a")).to_have_count(2)
    page.wait_for_function(
        "() => { const poster = document.querySelector('#hero-container img'); "
        "return poster.complete && poster.naturalWidth > 0; }"
    )


def check_playback(browser, url):
    page = browser.new_page(reduced_motion="no-preference")
    page.goto(url, wait_until="domcontentloaded")
    video = page.locator("#intro-video")
    page.wait_for_function("document.querySelector('#intro-video').currentTime > 0")
    expect(video).to_have_js_property("muted", True)
    expect(page.locator("html")).to_have_css("overflow-y", "hidden")
    expect(page.locator("#hero-title")).to_be_hidden()
    page.get_by_role("button", name="تشغيل الصوت").click()
    expect(video).to_have_js_property("muted", False)
    page.get_by_role("button", name="كتم الصوت").click()
    expect(video).to_have_js_property("muted", True)
    duration = video.evaluate("v => v.duration")
    expect(video).to_have_js_property("ended", True, timeout=int(duration * 1000) + 15000)
    expect_storefront(page)
    expect(video).to_have_css("opacity", "0")
    poster = page.request.head(video.evaluate("v => v.poster"), fail_on_status_code=True)
    assert poster.headers["content-type"].split(";")[0] == "image/webp"
    page.get_by_role("link", name="استكشف الكتالوج الكامل").click()
    expect(page).to_have_url(urljoin(url, "/products/"))
    page.close()


def check_early_skip(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="no-preference")
    pending = []
    page.route("**/hero_wood.mp4", lambda route: pending.append(route))
    with page.expect_request("**/hero_wood.mp4"):
        page.goto(url, wait_until="domcontentloaded")
    expect(page.locator("#intro-video")).to_have_js_property("readyState", 0)
    page.locator("#skip-intro-btn").focus()
    page.keyboard.press("Enter")
    for route in pending:
        route.abort()
    expect_storefront(page)
    expect(page.locator("#hero-title")).to_be_focused()
    page.get_by_role("link", name="طلب تفصيل وتصميم خاص", exact=True).click()
    expect(page.locator("#commission")).to_be_in_viewport()
    page.close()


def check_fallbacks(browser, url):
    for mode in ("denied", "missing-film", "reduced-motion", "direct-link", "no-script"):
        page = browser.new_page(
            java_script_enabled=mode != "no-script",
            reduced_motion="reduce" if mode == "reduced-motion" else "no-preference",
        )
        if mode == "denied":
            page.add_init_script(
                "HTMLMediaElement.prototype.play = () => Promise.reject(new DOMException('', 'NotAllowedError'));"
            )
        if mode == "missing-film":
            page.route("**/hero_wood.mp4", lambda route: route.fulfill(status=404, body=""))
        page.goto(url + ("#commission" if mode == "direct-link" else ""))
        expect_storefront(page)
        if mode in ("reduced-motion", "direct-link", "no-script"):
            expect(page.locator("#intro-video")).to_have_js_property("currentSrc", "")
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000/")
    url = parser.parse_args().url
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        try:
            check_playback(browser, url)
            check_early_skip(browser, url)
            check_fallbacks(browser, url)
        finally:
            browser.close()
    print("Passed: muted playback, sound, ending, early skip, poster, navigation and fallbacks.")
