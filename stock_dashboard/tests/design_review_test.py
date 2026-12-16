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

print("\n=== 12/08 3차 — 값 · 이름표 · 경고색 · 줄바꿈 · 숫자 ===")
import re as _re  # noqa: E402
_rules = theme.build_rules() + theme.build_review_rules()
check("후보 카드 — 이름표 흐린 회색 500 · 값 검정",
      ".ic-l { font-weight: 400; color: var(--dash-ink-muted); }" in _rev
      and ".ic-note { color: var(--dash-ink); }" in _rev)
check("모의 매수 금액 줄 · 거래 장부 · 차트 위치 값 · 차트 상태 = 검정",
      ".dash-paper .pp-amt" in _rev and ".cp-v" in _rev and ".hd-chart { color: var(--dash-ink); }" in _rev)
check("본문 낱말 단위 줄바꿈 (break-word — 표 칸 폭 계산엔 영향 없음)",
      '[data-testid="stMain"] { word-break: keep-all; overflow-wrap: break-word; }' in _rev)
check("숫자 자릿수 맞춤", '[data-testid="stMain"] { font-variant-numeric: tabular-nums; }' in _rev)
_pal = theme.PALETTE["light"]
check("경고색 토큰", _pal.get("alert") == "#a9410a" and "--dash-alert: #a9410a" in _css)


def _hue(h):
    import colorsys
    h = h.lstrip("#")
    return colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))[0] * 360


check("경고색은 상승 적색과 색상 15° 이상 다름",
      abs(_hue(_pal["alert"]) - _hue(_pal["up_kr"])) >= 15,
      f"{_hue(_pal['alert']):.0f}° vs {_hue(_pal['up_kr']):.0f}°")
_ALERT_SEL = (".dash-sig-chip.now", ".dash-signal.now", ".dash-sig-sev.now", ".dash-macro.hit",
              ".dash-macro-meta .late", ".dash-verdict-band.attention", ".dash-srow.alert",
              ".dash-vix.inverted", ".dash-vix-struct.inverted", ".dash-brief-line.hot .dash-brief-topic",
              ".hd-sig.now", ".hd-cyc b.cyc-chip.p4", ".dash-phase .ph-status.rejudge",
              ".dash-phase .ph-track.p4", ".dash-phase .ph-old", ".dash-phase-cl tr.diff td",
              ".dash-phase-cl .cl-diff", ".dash-phase .ph-inv.hot", ".dash-phase-hist .hi-st.rejudge",
              ".dash-bt .bt-pk span.lag", ".tl-row.now", ".dash-phase .ph-alert", ".dash-check-warn",
              ".dash-demo-banner", ".dash-demo-tag")
_bad = []
for _sel in _ALERT_SEL:
    for _m in _re.finditer(_re.escape(_sel) + r"\s*\{([^}]*)\}", _rules):
        if "--dash-up" in _m.group(1):
            _bad.append(_sel)
check("가격 방향이 아닌 경고에 상승색(--dash-up) 0곳", not _bad, str(_bad))
check("'지금' 칩 경고색 채움",
      ".dash-sig-chip.now, .hd-sig.now, .dash-srow.alert .dash-srow-chip {" in _rev
      and "background: var(--dash-alert)" in _rev)
check("가격 색은 그대로 (상승 · 하락 칸)",
      ".dash-delta.up   {{ color: var(--dash-up); }}".replace("{{", "{").replace("}}", "}") in _rules
      or ".dash-delta.up" in _rules)
_tb = ('<div class="dash-table-wrap"><table class="dash-table"><thead><tr><th>종목</th><th>현재가</th><th>등락</th><th>차트 상태</th>'
       '</tr></thead><tbody><tr><td>삼성전자</td><td>71,500</td><td>-1.6%</td>'
       '<td>음운 · 이평 20일선 상향 돌파 · CCI 과매수 진입</td></tr></tbody></table></div>')
_st = ui.stack_tables(_tb)
check("카드형 표 — 긴 값 칸만 data-t (숫자 칸은 아님)",
      _st.count('data-t="1"') == 1 and 'data-l="차트 상태"' in _st
      and _re.search(r'data-t="1" data-l="차트 상태"', _st) is not None, _st[:400])
check("data-t 칸 폰에서 왼쪽 정렬", "table.dash-stk2 td[data-t]:not(.mk):not(.hd-sigs) { text-align: left !important; }" in _rev)
check("변화 감지 이모지 숨김 (HTML 은 그대로)", ".dash-sig-icon { display: none; }" in _rev
      and "dash-sig-icon" in open("components.py", encoding="utf-8").read())

print("\n=== 12/08 넓은 화면 아침 브리핑 ===")
import briefing_store as _bfs  # noqa: E402


def _kv(lb):
    return {"kind": "kv", "label": lb, "cells": ["1", "+1%"], "note": ""}


_parsed = {"sections": [
    {"lead": "한 줄 요약", "rows": []},
    {"title": "지수", "rows": [_kv("S&P"), _kv("나스닥")]},
    {"title": "반도체", "rows": [_kv("NVDA"), _kv("MU")]},
    {"title": "매크로", "rows": [_kv("10년물"), _kv("WTI")]},
    {"title": "내 지표체계 연결", "rows": [{"kind": "text", "text": "가 글"}, {"kind": "text", "text": "나 글"}]},
    {"title": "오늘 볼 것", "rows": [_kv("22:30 CPI"), _kv("23:00 연설")]},
]}
_bf = _bfs.Briefing(date="2026-12-04", title="브리핑", body="", sources=[])
_bh = ui.render_briefing_view(_bf, _parsed, "# 리스크 요인\n- 하나\n# 확인하면 좋은 질문\n- 둘")
_g = _bh[_bh.index('<div class="bf-grid">'):_bh.index('<div class="bf-flow">')]
_f = _bh[_bh.index('<div class="bf-flow">'):]
check("숫자 구역 줄 = 맨 앞에 이어진 셋만", _g.count('class="bf-sec bf-num"') == 3 and "지수" in _g
      and "매크로" in _g and "오늘 볼 것" not in _g)
check("그 뒤(글 구역 · 뒤에 남은 숫자 구역 · 덧붙인 글)는 bf-flow 에 순서대로",
      _f.index("내 지표체계 연결") < _f.index("오늘 볼 것") < _f.index("리스크 요인")
      < _f.index("확인하면 좋은 질문"))
check("문서 순서 그대로 (폰 화면 같음)",
      _bh.index("지수") < _bh.index("매크로") < _bh.index("내 지표체계 연결") < _bh.index("리스크 요인"))
_bh0 = ui.render_briefing_view(_bf, {"sections": [{"title": "글만", "rows": [{"kind": "text", "text": "가"}]}]}, "")
check("숫자 구역이 없으면 격자 없이 bf-flow 만", 'class="bf-grid"' not in _bh0 and 'class="bf-flow"' in _bh0)
check("넓은 화면 — 980px 상한 없음 · 3칸 다단 · 카드 안 끊김 · 폰 1단",
      ".dash-brf { max-width: none; }" in _rev and "columns: 3 300px" in _rev
      and "break-inside: avoid" in _rev and "column-count: 1" in _rev)

print("\n=== 12/10 넓은 화면 실험 화면 ===")
_gh = _h[_h.index('<div class="pp-ghead">'):_h.index('<div class="pp-list pp-pos">')]
check("모의 매수 — 큰 숫자 · 종목별 평균 · 실험 금액은 왼쪽, 누적 선은 오른쪽 칸",
      _gh.index('class="pp-gl"') < _gh.index("pp-hero") < _gh.index("종목별 평균") < _gh.index("실험 금액")
      < _gh.index('class="pp-gr"') < _gh.index("pp-curve-box"))
check("모의 매수 — 순서는 예전과 같음 (큰 숫자 → 평균 → 금액 → 선 → 종목 카드 → 장부)",
      _h.index("pp-hero") < _h.index("종목별 평균") < _h.index("실험 금액") < _h.index("pp-curve-box")
      < _h.index('class="pp-list pp-pos"') < _h.index("가나") and _h.count("<div") == _h.count("</div>"))
check("곡선이 없어도 묶음 머리 칸은 깨지지 않음", 'class="pp-ghead"' in _h2
      and _h2.count("<div") == _h2.count("</div>"))
_bt = {"variants": {"A": {"trades": 3, "open": 1, "avg": 0.02, "win": 0.5, "med": 0.01, "best": 0.1,
                          "worst": -0.05, "excess": 0.01, "hold": 10, "why": {"손절 -8%": 1},
                          "recent": [{"d0": "2026-12-01", "d1": "2026-12-05", "n": "가나", "p0": 100,
                                      "p1": 110, "r": 0.1, "why": "보유 중"}]}},
       "signals": {"A": [{"n": "가나", "s": "000001"}], "S": [], "C": []}}
_bth = ui.render_backtest(_bt, "kr")
_sg = _bth[_bth.index('<div class="pp-sigs">'):]
check("백테스트 — 변형 카드 목록 pp-var · 오늘 매수 신호 세 줄은 한 칸(pp-sigs)에 A · S · C 순서",
      'class="pp-list pp-var"' in _bth and _sg.index("A 기본") < _sg.index("S 스토캐스틱") < _sg.index("C 펀더멘털")
      and _bth.index('class="pp-sigs"') < _bth.index("최근 거래") and _bth.count("<div") == _bth.count("</div>"))
check("백테스트 — 신호가 하나도 없으면 빈 칸을 만들지 않음",
      "pp-sigs" not in ui.render_backtest({"variants": _bt["variants"]}, "kr"))
check("CSS — 칸 폭 기준(컨테이너 쿼리) · 카드 2칸은 min(560px, 100%) · 짧은 줄 다단 360px · 묶음 머리 900px",
      ".dash-paper { container-type: inline-size; }" in _rev
      and "minmax(min(560px, 100%), 1fr)" in _rev and "@container (min-width: 740px)" in _rev
      and "columns: 3 360px" in _rev and "@container (min-width: 900px)" in _rev
      and ".dash-paper .pp-ghead { display: grid;" in _rev)
check("CSS — 넓은 화면 규칙은 모두 컨테이너 쿼리 안 (폰 · 좁은 칸에서는 걸리지 않음)",
      _rev.index("@container (min-width: 740px)") < _rev.index(".dash-paper .pp-lg-list { columns")
      and _rev.index("@container (min-width: 900px)") < _rev.index(".dash-paper .pp-ghead { display: grid;")
      and _rev.index("@container (min-width: 900px)") < _rev.index(".dash-paper .pp-sigs { display: grid;"))

print("\n=== 12/15 굵기 3단계 · 누르는 자리 2차 ===")
import re as _re  # noqa: E402

_allcss = theme.build_css("kr") + theme.build_css("us", stack=False)
_wts = sorted(set(_re.findall(r"font-weight:\s*(\d{3})", _allcss)))
check("CSS 굵기 숫자는 400 · 600 · 700 셋만", _wts == ["400", "600", "700"], str(_wts))
_src = open("components.py", encoding="utf-8").read()
_svgw = sorted(set(_re.findall(r'font-weight="(\d{3})"', _src)))
check("그림(SVG) 글자 굵기도 셋 안 · 섹터 지도 이름 700/400",
      set(_svgw) <= {"400", "600", "700"} and "{700 if is_spot else 400}" in _src
      and "650" not in "".join(_re.findall(r'font-weight[=:]\s*"?\{?[^;"]*', _src)), str(_svgw))
check("본문 b · strong 은 700 (굵은 글 안 b 가 'bolder' 로 900 이 되지 않게) · 0 순위(:where)",
      '[data-testid="stMain"] :where(b, strong) { font-weight: 700; }' in _rev)
_tap = _rev[_rev.index("12/15 누르는 자리 2차"):_rev.index("⑥ 모의 매수 — 묶음마다")]
_tap_m = _tap[_tap.index("@media (max-width: 640px)"):]
check("누르는 자리 2차 — 8종류 모두 폰 규칙 안",
      all(s in _tap_m for s in (".dash-stocktoc a::after", ".dash-rp .rp-pdf::after",
                                "details.dash-times > summary", ".fn-errs summary",
                                "summary.dash-sig-detail", "table.dash-fil td.fl-link a",
                                "details.dash-newsrule > summary::before",
                                ".dash-sector a.dash-sector-t")))
check("누르는 자리 2차 — 테두리 알약 · 칩은 ::after/::before 로(모양 그대로) · 두 줄 자르기는 투명 테두리",
      "inset: -7px -3px" in _tap_m and "inset: -11px -8px" in _tap_m and "inset: -8px -2px" in _tap_m
      and "border-top: 10px solid transparent" in _tap_m and "row-gap: 14px" in _tap_m)
check("누르는 자리 2차 — 여백 넓힌 만큼 음수 바깥 여백 (화면 높이 그대로)",
      "padding-top: 11px; padding-bottom: 11px; margin-top: -11px; margin-bottom: -11px;" in _tap_m
      and "padding-top: 10px; padding-bottom: 10px; margin-top: -7px; margin-bottom: -10px;" in _tap_m
      and "padding: 11px 6px; margin: -11px -6px;" in _tap_m)

print("\n=== 12/16 폰 긴 화면 접기 · 칸 안 스크롤 풀기 ===")
_pf = ui.ph_fold("표 보기", "<p>x</p>")
check("ph_fold — 내용 없는 스위치(details) 바로 뒤에 내용 칸 · 내용이 details 안에 있지 않음",
      _pf == '<details class="dash-phtog"><summary>표 보기</summary></details><div class="dash-phfold"><p>x</p></div>')
check("ph_fold — 내용이 없으면 아무것도 안 그림", ui.ph_fold("표 보기", "") == "")
_inv = _src[_src.index("def render_inventory_panel"):_src.index("# 사이클 국면 (2026-11-16)")]
check("재고 카드 — 숫자 칸 · 작은 선은 접기 밖, 분기 표 · 체크리스트만 접기 안, 경고 · 계산 방식 · 빠진 분기는 밖(순서 그대로)",
      _inv.index('<div class="kpi">') < _inv.index("render_dio_chart(trend)") < _inv.index("+ ph_fold(")
      < _inv.index("dash-dioq") < _inv.index("전환 체크리스트 (재고") < _inv.index("+ warn_html")
      < _inv.index("+ convention_html") < _inv.index("+ missing_html"))
_app = open("app.py", encoding="utf-8").read()
check("매크로 — 전체 지표 표를 ph_fold 로 감쌈 (폰만 접힘)",
      'ui.ph_fold(f"경제지표 전체 표 보기 · {len(readings)}개",\n'
      "                   ui.render_macro_table(" in _app)


def _long_tbl(n, cls="dash-table dash-fl"):
    rows = "".join(f"<tr><td>종목{i}</td><td>제목 {i}</td><td>12/1{i % 9}</td></tr>" for i in range(n))
    return (f'<div class="dash-table-wrap"><table class="{cls}"><thead><tr><th>종목</th><th>제목</th>'
            f"<th>날짜</th></tr></thead><tbody>{rows}</tbody></table></div>")


_l35 = ui.stack_tables(_long_tbl(35))
check("긴 표(35줄) — 표 바로 뒤 · 감싼 칸 안에 '나머지 20개 더 보기 / 접기' 스위치",
      '</table><details class="dash-stk-more"><summary><span class="sm-c">나머지 20개 더 보기</span>'
      '<span class="sm-o">접기</span></summary></details></div>' in _l35
      and _l35.count("<tr>") + _l35.count("<tr ") == 36 and ui.STACK_SHOW == 15)
check("짧은 표(30줄 이하) · 품질 깔때기 표 — 스위치 없음",
      "dash-stk-more" not in ui.stack_tables(_long_tbl(30))
      and "dash-stk-more" not in ui.stack_tables(_long_tbl(40, "dash-table dash-sctable")))
_ph = _rev[_rev.index("12/16 폰 긴 화면"):_rev.index("12/15 누르는 자리 2차 (사용자")]
_ph_m = _ph[_ph.index("@media (max-width: 640px)"):]
check("CSS — 스위치는 PC 에서 숨김(미디어 밖) · 폰에서만 보이고 접음",
      "details.dash-phtog, details.dash-stk-more { display: none; }" in _ph[:_ph.index("@media")]
      and "details.dash-phtog:not([open]) + .dash-phfold { display: none; }" in _ph_m
      and f"tr:nth-child(n+{ui.STACK_SHOW + 1})" in _ph_m
      and ":has(> details.dash-stk-more) {\n      max-height: none !important; overflow: visible !important;" in _ph_m)

print()
if FAILS:
    print(f"실패 {len(FAILS)}개: {FAILS}")
    sys.exit(1)
print("모두 통과")
