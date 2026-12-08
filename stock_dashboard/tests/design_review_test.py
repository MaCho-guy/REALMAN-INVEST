"""12/03 디자인 점검에서 고친 것 (프로젝트 문서 '디자인-점검-1203').

    python tests/design_review_test.py
"""
from __future__ import annotations

import os
import sys
import types

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

from tools import fakest  # noqa: E402

st = fakest.install()

import app  # noqa: E402
import components as ui  # noqa: E402
import signals  # noqa: E402
import theme  # noqa: E402

FAILS: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILS.append(label)


print("=== 화면 위 안내 ===")
check("묵은 값만 있으면 화면 위에 적지 않음 (받은 시각 · 맨 아래 줄에 이미 있음)",
      app._stale_notice(7200.0, []) == "")
_n = app._stale_notice(7200.0, ["load_news"])
check("받는 중이면 적음 — 묵은 값 나이도 함께", "받는 중" in _n and "저장해 둔 값" in _n, _n)
check("받는 중인데 묵은 값은 없으면 받는 중만",
      "받는 중" in app._stale_notice(0.0, ["load_news"])
      and "저장해 둔 값" not in app._stale_notice(0.0, ["load_news"]))

print("\n=== 폰에서만 접는 설명 ===")
_long = "가" * 200
check("clamp(phone=True) 는 ph 표식", 'class="dash-clamp ph"' in ui.clamp(_long, phone=True))
check("짧은 글은 그대로", ui.clamp("짧은 글", phone=True) == "짧은 글")
check("기본 clamp 는 그대로", 'class="dash-clamp"' in ui.clamp(_long))
_setup = ui.render_portfolio_setup()
check("보유 수량 안내 — 글은 그대로, 한 줄로 접힘",
      "dash-clamp one" in _setup and "PORTFOLIO =" in _setup and "저장소에는 올라가지 않습니다" in _setup)
_app = open("app.py", encoding="utf-8").read()
check("후보 규칙 한 문장 — 종목 수 · 매수 권유 아님이 '규칙 한 문장' 보다 앞 (접혀도 보임)",
      _app.index("먼저 공시를 읽어볼 종목이지 매수 권유가 아닙니다.</b> ")
      < _app.index("<b>규칙 한 문장</b> — 품질 기준"))

print("\n=== 형식 ===")
_kr = types.SimpleNamespace(currency="KRW")
_us = types.SimpleNamespace(currency="USD")
check("원화는 소수점 없이", signals._px(2189000.0, _kr) == "2,189,000", signals._px(2189000.0, _kr))
check("달러는 둘째 자리까지", signals._px(410.5, _us) == "410.50")
_src = open("components.py", encoding="utf-8").read()
check("미국 공시 링크 글자는 EDGAR", '"EDGAR" if "sec.gov" in f.url else "DART"' in _src)

print("\n=== CSS ===")
_css = theme.build_css("kr")
_rev = theme.build_review_rules()
check("점검 규칙이 표 → 카드 · 글자 규칙보다 뒤", _rev.strip() in _css
      and _css.index(_rev.strip()) > _css.index(theme.build_menu_rules().strip()))
check("일정 — 다른 시장을 흐리게 하지 않음", ".cal-row.cal-other { opacity: 1; }" in _rev)
check("모의 매수 — 판 종목을 흐리게 하지 않음", ".pp-row.sold { opacity: 1;" in _rev)
check("요약 상태 칩 좌우 여백", ".dash-srow-chip { padding: 3px 7px;" in _rev)
check("시세 표 한 줄 카드 · 키-값 표 · 재고 분기 표 규칙",
      "table.dash-stk.dash-qt tr" in _rev and "table.dash-kv tr" in _rev and "table.dash-dioq" in _rev)
check("재고 분기 표는 카드로 세우지 않음", 'class="dash-table dash-nostack dash-dioq"' in _src)
_t = ('<table class="dash-table dash-nostack dash-dioq"><thead><tr><th>a</th><th>b</th></tr></thead>'
      "<tbody><tr><td>1</td><td>2</td></tr></tbody></table>")
check("stack_tables 가 그 표를 건드리지 않음", ui.stack_tables(_t) == _t)

print("\n=== 모의 매수 큰 숫자 ===")
_pf = {"pos": [{"m": "kr", "track": "stable", "t": "000001", "n": "가나", "d0": "2026-11-13 16:44",
                "p0": 100.0, "p": 110.0, "state": "hold", "b0": 100.0, "b": 105.0, "l0": "ggg",
                "l": "ggg"}],
       "events": [], "bench": {"kr": {"sym": "069500.KS", "p0": 100.0, "p": 105.0}},
       "curve": {"kr": {"stable": {"start": "2026-11-13",
                                   "pts": [["2026-11-14", 104.0, 102.0], ["2026-12-03", 110.0, 105.0]]}}},
       "start": "2026-11-13 16:44", "last": "2026-12-03 15:52", "rules": {}}
_h = ui.render_paper(_pf, "kr")
check("묶음 누적 · 시장 · 차이 세 숫자", 'class="pp-hero"' in _h and "+10.0%" in _h
      and "+5.0%" in _h and "+5.0%p" in _h, _h[:300])
check("종목별 평균 줄은 보조로 남음", "종목별 평균" in _h)
_pf2 = dict(_pf, curve={})
_h2 = ui.render_paper(_pf2, "kr")
check("곡선이 없으면 예전 요약 줄 그대로 (큰 숫자 없음)", "pp-hero" not in _h2 and "안정형" in _h2)

print("\n=== 12/08 중복 줄이기 · 폰 머리 ===")
import brief  # noqa: E402
_T = types.SimpleNamespace
_tr = [_T(title="CPI (전년대비) +0.4%p", detail="임계값 ±0.3%p", severity=2,
          reading=_T(spec=_T(name="CPI (전년대비)"))),
       _T(title="코어 PCE +3.3%", detail="기준 2.5 상회", severity=3,
          reading=_T(spec=_T(name="코어 PCE (전년대비)")))]
_full = brief.compose(triggers=_tr)
_fold = brief.compose(triggers=_tr, fold_triggers=True)
check("기본 compose 는 임계값 한 줄씩 (예전 그대로)", len([x for x in _full if x.topic == "매크로"]) == 2)
_m = [x for x in _fold if x.topic == "매크로"]
check("fold — 한 줄 · 건수 · 이름 · 아래 섹션 안내", len(_m) == 1 and "2건" in _m[0].text
      and "코어 PCE (전년대비)" in _m[0].text and "임계값 도달" in _m[0].text, _m[0].text if _m else "")
check("fold — 무게는 가장 무거운 것 (머리 줄 '지금 볼 것' 그대로)",
      _m and _m[0].severity == brief.HOT and brief.headline(_fold).startswith("지금 볼 것"))
check("fold — 임계값 없으면 줄 없음", brief.compose(triggers=[], fold_triggers=True) == [])
check("매크로 탭 브리핑은 fold", "fold_triggers=True" in _app)
check("변화 감지 — 관련 헤드라인은 종목의 첫 카드에만",
      "news_shown" in _app and "heads.get(sym) if i == 0 else None" in _app)
_sm = types.SimpleNamespace(attention_titles=["내 종목", "섹터 온도"], attention_count=2,
                            verdict="내 종목 — 지금 확인 2건")
check("판정 띠 — 이름 목록에 vb-names (폰에서 숨김)", 'class="vb-sub vb-names"' in ui.render_summary_band(_sm))
_sm0 = types.SimpleNamespace(attention_titles=[], attention_count=0, verdict="조용")
check("판정 띠 — 조용할 때 문장은 그대로", 'class="vb-sub"' in ui.render_summary_band(_sm0)
      and "다 봤고" in ui.render_summary_band(_sm0))
check("폰 머리 — 머리띠 누름 통과 · ⋮ 만 눌림 · 위 여백 12px · 설정 줄 오른쪽 비움",
      'header[data-testid="stHeader"] * { pointer-events: none !important; }' in _rev
      and '[data-testid="stMainMenu"] * { pointer-events: auto !important; }' in _rev
      and "padding-top: 12px !important" in _rev and "padding-right: 42px !important" in _rev)
check("폰 — 섹터 강세 칩 숨김 (막대만) · 넓은 화면 규칙은 그대로",
      ".heat-sum { display: none !important; }" in _rev and ".heat-sum { display: grid" in _css)

print()
if FAILS:
    print(f"실패 {len(FAILS)}개: {FAILS}")
    sys.exit(1)
print("모두 통과")
