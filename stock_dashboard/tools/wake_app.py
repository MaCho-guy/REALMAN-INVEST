"""앱 깨우기 (2026-12-03) — 수집이 끝나면 대시보드를 실제 브라우저로 한 번 엽니다.

사용자: "zzz 자주 뜸". Streamlit Community Cloud 는 12시간 동안 접속이 없으면 앱을 재우고,
다음에 여는 사람은 'Zzzz … Yes, get this app back up!' 버튼을 눌러 20초쯤 기다려야 합니다.
주소만 두드리는 요청(GET)은 껍데기 페이지만 받아 와서 소용이 없고, 브라우저가 페이지를
열어 앱과 연결돼야 깨어납니다. 그래서 수집 워크플로 끝에서 이 스크립트를 돌립니다.

    python stock_dashboard/tools/wake_app.py            # DASH_URL 로 주소를 바꿀 수 있음

하는 일: 페이지를 열고 → 잠든 화면이면 버튼을 누르고 → 앱 본문(안쪽 프레임의 MARK 글)이
그려질 때까지 기다린 뒤 조금 더 머뭅니다. 끝 코드 0 = 깨어 있음/깨움, 1 = 못 깨움.
워크플로에서는 continue-on-error 라 이 단계가 실패해도 수집 결과는 그대로입니다.

playwright 는 워크플로 단계에서만 설치합니다 — 앱의 requirements.txt 에는 넣지 않습니다.
"""
from __future__ import annotations

import os
import re
import sys
import time

URL = os.environ.get("DASH_URL", "https://realman.streamlit.app/")
#: 앱이 그려졌다는 표시 — 화면 맨 위 제목
MARK = "주식 대시보드"
#: 잠든 화면의 버튼 글
WAKE_RE = re.compile(r"get this app back up", re.I)
#: 기다리는 한도(초) — 깨어 있을 때 / 버튼을 눌러 깨울 때
WAIT_AWAKE = 90
WAIT_WOKEN = 300
#: 그려진 뒤 머무는 시간(초) — 연결이 맺어지고 첫 화면 계산이 끝나도록
STAY = 15


def _app_drawn(page) -> bool:
    """앱 본문이 그려졌나 — 본문은 안쪽 프레임(/~/+/)에 있어 프레임을 모두 봄."""
    for fr in page.frames:
        try:
            if fr.get_by_text(MARK, exact=False).count():
                return True
        except Exception:  # noqa: BLE001 - 넘어가는 중인 프레임
            continue
    return False


def _wake_button(page):
    for fr in page.frames:
        try:
            btn = fr.get_by_role("button", name=WAKE_RE)
            if btn.count() and btn.first.is_visible():
                return btn.first
        except Exception:  # noqa: BLE001
            continue
    return None


def wake(page, url: str = URL, *, wait_awake: float = WAIT_AWAKE, wait_woken: float = WAIT_WOKEN,
         stay: float = STAY, poll: float = 2.0) -> tuple[str, float]:
    """(결과, 걸린 초) — 결과는 'awake'(깨어 있었음) · 'woken'(버튼 눌러 깨움) · 'failed'."""
    t0 = time.time()
    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    clicked = False
    while True:
        if _app_drawn(page):
            page.wait_for_timeout(int(stay * 1000))
            return ("woken" if clicked else "awake"), time.time() - t0
        if not clicked:
            btn = _wake_button(page)
            if btn is not None:
                btn.click()
                clicked = True
        if time.time() - t0 > (wait_woken if clicked else wait_awake):
            return "failed", time.time() - t0
        page.wait_for_timeout(int(poll * 1000))


def main() -> int:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415 - 워크플로에서만 설치

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            result, sec = wake(page)
        finally:
            browser.close()
    word = {"awake": "깨어 있음", "woken": "깨움 (잠들어 있었음)", "failed": "⚠ 못 깨움"}[result]
    print(f"앱 깨우기: {word} · {sec:.0f}초 · {URL}")
    return 0 if result != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
