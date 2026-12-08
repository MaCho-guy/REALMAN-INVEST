"""
앱 깨우기 테스트 (12/03, 사용자 "zzz 자주 뜸").

  1. 수집 워크플로 끝에 '앱 깨우기' 단계 — 건너뛴 회차 · 실패한 회차에도 돌고, 실패해도 수집은 그대로
  2. playwright 는 워크플로 단계에서만 설치 (앱 requirements.txt 에 없음 · 스크립트 맨 위에서 안 부름)
  3. 스크립트 동작 — 깨어 있는 화면 / 잠든 화면(버튼 → 앱) / 끝내 안 뜨는 화면
     (브라우저가 있는 곳에서만. 없으면 3 은 건너뜀 — GitHub 테스트 워크플로에는 없음)
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
from tools import wake_app  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


print("=== 워크플로 ===")
wf = pathlib.Path("../.github/workflows/collect.yml").read_text(encoding="utf-8")
tail = wf.split("- name: 앱 깨우기")[-1]
check("수집 워크플로에 '앱 깨우기' 단계가 맨 끝(data 올린 뒤)",
      wf.count("- name: 앱 깨우기") == 1 and wf.index("- name: 앱 깨우기") > wf.index("data 브랜치에 올리기"))
check("건너뛴 · 실패한 회차에도 돌고(!cancelled) 실패해도 수집은 그대로(continue-on-error) · 시간 한도",
      "if: ${{ !cancelled() }}" in tail and "continue-on-error: true" in tail
      and "timeout-minutes:" in tail and "stock_dashboard/tools/wake_app.py" in tail)
import re as _re  # noqa: E402
_age = _re.search(r'"\$age" -lt (\d+)', wf)
# 12/08: 깨우기는 06:43 · 15:43 KST — 간격이 최대 15시간. 건너뛰기 기준이 그보다 짧으면
# 늦게 온 예비 실행이 밤에 전체 수집을 돌림(12/08 05:44 실제로 있었음 — 미국 장중 가격)
check("예비 실행 건너뛰기 기준(16시간) ≥ 깨우기 간격 최대 15시간 · 안내 글도 같은 숫자",
      _age is not None and int(_age.group(1)) >= 15 * 3600 + 30 * 60 and int(_age.group(1)) == 16 * 3600
      and "16시간 안에 수집한 결과가 있어" in wf and "8시간 안에" not in wf,
      _age.group(0) if _age else "조건 없음")
check("워크플로 사본과 같음",
      wf == pathlib.Path("tools/collect_workflow.yml").read_text(encoding="utf-8"))
src = pathlib.Path("tools/wake_app.py").read_text(encoding="utf-8")
check("playwright 는 워크플로에서만 — requirements.txt 에 없고 스크립트 맨 위에서 부르지 않음",
      "playwright" not in pathlib.Path("requirements.txt").read_text(encoding="utf-8").lower()
      and "\nfrom playwright" not in src and "\nimport playwright" not in src
      and "pip install -q playwright" in tail)
check("주소는 배포 앱 · 환경변수로 바꿀 수 있음",
      wake_app.URL.startswith("https://realman.streamlit.app") and 'os.environ.get("DASH_URL"' in src)

print("=== 스크립트 동작 (브라우저) ===")
try:
    from playwright.sync_api import sync_playwright
    _pw = sync_playwright().start()
    _br = _pw.chromium.launch()
except Exception as exc:  # noqa: BLE001 - 브라우저가 없는 환경
    _pw = _br = None
    print(f"  건너뜀 — 브라우저 없음 ({type(exc).__name__})")

if _br is not None:
    APP = "<iframe srcdoc='<h1>주식 대시보드</h1><p>한국 시장</p>'></iframe>"
    pages = {
        "awake.html": f"<html><body>{APP}</body></html>",
        # 잠든 화면: 버튼을 누르면 1.5초 뒤 앱 프레임이 생김
        "asleep.html": """<html><body><h1>Zzzz</h1>
<p>This app has gone to sleep due to inactivity. Would you like to wake it back up?</p>
<button onclick="window.clicks=(window.clicks||0)+1;setTimeout(()=>{document.body.innerHTML=
  '<iframe srcdoc=\\'<h1>주식 대시보드</h1>\\'></iframe>'},1500)">Yes, get this app back up!</button>
</body></html>""",
        "dead.html": "<html><body><p>Oh no. Error running app.</p></body></html>",
    }
    with tempfile.TemporaryDirectory() as d:
        for name, html in pages.items():
            pathlib.Path(d, name).write_text(html, encoding="utf-8")
        u = lambda n: pathlib.Path(d, n).as_uri()  # noqa: E731
        pg = _br.new_page()
        r1 = wake_app.wake(pg, u("awake.html"), stay=0.1, poll=0.2)
        check("깨어 있는 화면 → 'awake' (버튼 안 누름)", r1[0] == "awake", str(r1))
        r2 = wake_app.wake(pg, u("asleep.html"), stay=0.1, poll=0.2)
        check("잠든 화면 → 버튼 한 번 누르고 앱이 뜨면 'woken'", r2[0] == "woken" and r2[1] >= 1.0, str(r2))
        pg.goto(u("asleep.html"))
        wake_app._wake_button(pg).click()
        pg.wait_for_timeout(300)
        check("버튼은 한 번만 — 누른 뒤에는 다시 누르지 않음 (스크립트는 clicked 로 막음)",
              pg.evaluate("window.clicks") == 1 and "if not clicked:" in src)
        r3 = wake_app.wake(pg, u("dead.html"), wait_awake=1.0, wait_woken=1.0, stay=0.1, poll=0.2)
        check("끝내 안 뜨면 'failed' (한도 뒤 멈춤)", r3[0] == "failed" and r3[1] < 10, str(r3))
        pg.close()
    _br.close()
    _pw.stop()

print(f"\n{'통과' if not FAILURES else '실패: ' + ', '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
