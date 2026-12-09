"""깔때기 규칙 (2026-11-13) — 국내 허용 미달 규칙 · 오늘 볼 종목 품질 집합 · EPS 동점 정렬 ·
가격 격차 · 내역 줄. 통신 없음.

    python tests/funnel_rules_test.py
"""
from __future__ import annotations

import os
import pathlib
import sys

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

import buffett  # noqa: E402
import chart_signals  # noqa: E402
import components as ui  # noqa: E402
import config  # noqa: E402
import funnel  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


P, F, U = "pass", "fail", "unknown"


def summ(ticker, verdicts):
    return {"t": ticker, "n": ticker, "y": 10,
            "c": [[c.key, v, "", "", ""] for c, v in zip(buffett.CRITERIA, verdicts)]}


def mk(ticker, verdicts):
    return buffett.from_summary(summ(ticker, verdicts))


print("=== 국내 통과 — 확인된 미달 2개 이하 · 판정 7개 이상 ===")
k9_7 = mk("A", [P] * 7 + [F, F])            # 9개 다 판정 · 7 통과 — 미국 7/9 와 같은 선
k9_6 = mk("B", [P] * 6 + [F] * 3)           # 미달 3
k8_6 = mk("C", [P] * 6 + [F, F] + [U])      # 예전 규칙에선 탈락 (6/8 = 75%)
k7_5 = mk("D", [P] * 5 + [F, F] + [U, U])   # 국내 전형(판정 7) · 미달 2 — 예전엔 탈락
k7_4 = mk("E", [P] * 4 + [F] * 3 + [U, U])  # 미달 3
k6_6 = mk("G", [P] * 6 + [U] * 3)           # 판정 6 — 증거 부족 보류
k4_4 = mk("H", [P] * 4 + [U] * 5)           # 판정 4 — 보류도 아님 (floor 5)
check("9개 판정 · 7 통과는 통과 (미국과 같은 선)", buffett.passes_kr(k9_7))
check("미달 3개는 탈락", not buffett.passes_kr(k9_6) and not buffett.passes_kr(k7_4))
check("판정 8 · 미달 2 는 통과 (예전 비율 규칙은 탈락)",
      buffett.passes_kr(k8_6) and not buffett.passes(k8_6, 7, by_ratio=True))
check("판정 7 · 미달 2 는 통과 (예전 비율 규칙은 탈락)",
      buffett.passes_kr(k7_5) and not buffett.passes(k7_5, 7, by_ratio=True))
check("판정 6 은 통과가 아니고 보류", not buffett.passes_kr(k6_6) and buffett.held_back_kr(k6_6))
check("판정 4 는 보류도 아님", not buffett.held_back_kr(k4_4))
check("통과 종목은 보류에 겹치지 않음",
      not any(buffett.passes_kr(x) and buffett.held_back_kr(x) for x in (k9_7, k8_6, k7_5, k6_6)))
check("예전 함수는 그대로 남아 있음 (기존 기능 유지)",
      buffett.passes(k9_7, 7, by_ratio=True) and buffett.passes(k9_7, 7))
check("새 통과는 미리 계산 범위(판정 중 6/9 비율) 안 — 가격 · 차트 줄이 빠지지 않음",
      all(buffett.passes(x, config.FUNNEL_MIN_PASS, by_ratio=True)
          for x in (k9_7, k8_6, k7_5)))
check("미국 품질 통과는 통과 수 7 그대로",
      buffett.quality_pass(k9_7, "us") and not buffett.quality_pass(k8_6, "us"))

print("\n=== 오늘 볼 종목 — 깔때기 화면과 같은 품질 집합 ===")
screens = [summ("BRK.B", [P] * 7 + [F, F]), summ("XX", [P] * 6 + [F] * 3)]
qs = funnel.quality_tickers(screens, "us")
check("미국 — 6개 통과는 빠지고 티커는 야후 표기", qs == {"BRK-B"}, str(qs))
kscreens = [summ("000001", [P] * 5 + [F, F] + [U, U]), summ("000002", [P] * 6 + [U] * 3)]
check("한국 — 판정 6개 보류 종목은 오늘 볼 종목 후보가 아님",
      funnel.quality_tickers(kscreens, "kr") == {"000001"})
app_src = pathlib.Path("app.py").read_text(encoding="utf-8")
check("화면이 quality_tickers 로 줄인다", "funnel.quality_tickers(src, market)" in app_src)

print("\n=== 순위 — 동점이면 선행 EPS 90일 ===")
a = mk("A1", [P] * 8 + [F])
b = mk("B1", [P] * 8 + [F])
c = mk("C1", [P] * 8 + [F])
d = mk("D1", [P] * 9)
order = [x.ticker for x in buffett.rank_with_eps([a, b, c, d], {"A1": 0.01, "B1": None, "C1": 0.05})]
check("비율 먼저, 동점은 EPS 큰 순, 추정 없음은 맨 뒤", order == ["D1", "C1", "A1", "B1"], str(order))

print("\n=== 가격 격차 · 내역 ===")
heavy = {"g": 0.20, "h": 0.30, "hi": 0.22, "sp": 7}     # 과거 30% → 상한 15% 로 비교
light = {"g": 0.05, "h": 0.10, "hi": 0.07, "sp": 7}
check("격차는 상한을 적용한 과거 성장률과 견줌",
      abs(funnel.price_gap(heavy) - 0.05) < 1e-9 and funnel.price_state(heavy) == "heavy")
check("높음 칸에 '요구가 과거보다 +5.0%p'", "+5.0%p" in funnel.price_cells(heavy)[1])
check("판정 안 함이면 격차 없음", funnel.price_gap({"na": "금융업"}) is None
      and funnel.gap_text(None) == "")
rows = [{"p": heavy, "f": {"c90": -0.08}}, {"p": light, "f": {"c90": 0.02}}, {"p": None, "f": None}]
b_ = funnel.breakdown(rows)
check("내역 — 가격 · EPS 칸 수", (b_["heavy"], b_["light"], b_["na"], b_["eps_down"],
                             b_["eps_warn"], b_["eps_up"], b_["eps_none"]) == (1, 1, 1, 1, 1, 1, 1),
      str(b_))
check("내역 줄 글", "높음 1" in funnel.breakdown_text(b_, 3) and "−5% 이하 1" in funnel.breakdown_text(b_, 3))
check("EPS −5% 경계", funnel.eps_down({"c90": -0.05}) and not funnel.eps_down({"c90": -0.049})
      and not funnel.eps_down(None))

print("\n=== 카드 — 가격 높음 · EPS 하향은 눈에 띄게 ===")
html = ui.render_pick_cards([{"name": "가", "ticker": "1", "price_state": "heavy",
                              "price_word": "가격 부담 높음 +5.0%p", "eps_c90": -0.08,
                              "eps_warn": True}])
check("가격 높음 칩에 warn", 'pk-chip warn">가격 부담 높음 +5.0%p' in html, html[:200])
check("EPS 하향 칩에 warn", "pk-chip eps down warn" in html)
check("빈 데이터에도 깨지지 않음", ui.render_pick_cards([{"name": "나"}]) != "")
check("today_picks 는 품질 집합이 비면 빈 목록",
      chart_signals.today_picks([], set()) == [])

print("\n=== 밸류에이션 탭 — 깔때기와 같은 품질 · 가격 규칙 ===")
from types import SimpleNamespace as _NS  # noqa: E402
import verdict as vd  # noqa: E402


def _dcf(g, sev=False):
    hist = [(2015 + i, 100.0 * 1.08 ** i) for i in range(10)]   # 과거 연 8%
    return _NS(ok=True, implied_growth=g, band_label="", gap_span=9,
               historical_cagr={9: 0.08}, sensitivity={0.08: g - 0.01, 0.1: g, 0.12: g + 0.01},
               severe_distortion=sev, normalized=False, error="",
               inputs=_NS(fcf_history=hist, net_debt=0.0))


k_scr = mk("K", [P] * 5 + [F, F] + [U, U])      # 국내 새 규칙 통과 · 통과 수는 5
v_kr = vd.build(k_scr, _dcf(0.03), market="kr")
v_old = vd.build(k_scr, _dcf(0.03))
check("국내 — 사분면 사업 축이 깔때기 규칙(①)", v_kr.quadrant == 1 and v_old.quadrant == 3,
      f"{v_kr.quadrant} / 예전 기본 {v_old.quadrant}")
u_scr = mk("U", [P] * 6 + [F] * 3)
check("미국 — 6개 통과는 사업 축 미달(③), 깔때기와 같음",
      vd.build(u_scr, _dcf(0.03), market="us").quadrant == 3)
v_sev = vd.build(mk("S", [P] * 9), _dcf(0.03, sev=True), market="us")
check("사이클 왜곡은 판정 안 함 (깔때기와 같음)",
      v_sev.price_state == "na" and v_sev.quadrant == 0 and "왜곡" in v_sev.price_reason)
v_h = vd.build(mk("H2", [P] * 9), _dcf(0.12), market="us")
check("가격 높음 근거에 격차 %p", v_h.price_state == "heavy" and "+4.0%p" in v_h.price_reason,
      v_h.price_reason)
check("quality_threshold 를 주면 예전처럼 통과 수", vd.build(u_scr, _dcf(0.03),
                                                     quality_threshold=6).quadrant == 1)

print("\n=== 거래 스크리너 — 후보 안에서의 순위 기준 ===")
import kr_screen as ks  # noqa: E402


def _prof(i, hp, contr, off, above=True):
    price = 100.0
    return ks.VolProfile(ticker=f"{i:06d}", name=f"종목{i}", bars=250, price=price,
                         high_52w=price / (hp / 100.0), low_52w=price * 0.5,
                         vol_long=30.0, vol_short=30.0 * contr, turnover=1e10,
                         ret_3m=float(i % 37), ret_6m=float(i % 41),
                         low_20d=price / (1 + off / 100.0),
                         ma20=price * (0.97 if above else 1.03), ma60=price,
                         turnover_5d=1e10, turnover_60d=1e10)


profs = [_prof(i, 30 + (i * 7) % 70, 0.5 + (i * 3 % 50) / 50, (i * 11) % 40) for i in range(200)]
vals = [ks.ValueRow(ticker=f"{i:06d}", name=f"종목{i}", pbr=0.3 + (i * 13 % 30) / 10,
                    per=3 + (i * 7 % 40), div_yield=(i * 5 % 60) / 10) for i in range(200)]
th = ks.adaptive_thresholds(profs, vals)
hits = ks.adaptive_hits(profs, vals, th)
check("기준값이 분포에서 나온다 (모두 숫자)",
      all(th[k] is not None for k in ("high", "contraction", "deep", "off_low", "pbr", "per", "div")))
check("순위판 ③은 셋 다 만족", all(
    r.pbr <= th["pbr"] and r.per <= th["per"] and r.div_yield >= th["div"]
    for r in vals if r.ticker in {h.ticker for h in hits["value_trad"]}))
check("순위판 결과가 후보 전부가 되지 않음",
      all(len(v) < len(profs) // 2 for v in hits.values()), str({k: len(v) for k, v in hits.items()}))
check("기준 글에 이번 숫자가 들어감", f"{th['contraction']:.2f}" in ks.screen_rules(th)[0][2])
check("빈 후보에도 깨지지 않음", all(v == [] for v in ks.adaptive_hits([], []).values()))
check("고정 기준 함수는 남아 있음", callable(ks.contraction_hits) and ks.CONTRACTION_MAX == 0.80)

print("\n=== 통합 후보 — 네 모델 등 · 관문 · 순서 ===")
import integrate  # noqa: E402

scr = [summ("A", [P] * 7 + [U, U]),             # 통과
       summ("B", [P] * 7 + [U, U]),
       summ("C", [P] * 7 + [U, U]),
       summ("D", [P] * 7 + [U, U]),
       summ("E", [P] * 4 + [F] * 3 + [U, U])]   # 품질 미달 — 아예 안 나옴
light_p = {"g": 0.02, "h": 0.08, "hi": 0.04, "sp": 7}
heavy_p = {"g": 0.20, "h": 0.05, "hi": 0.22, "sp": 7}
fr = {"A": {"p": light_p, "f": {"c90": 0.03}}, "B": {"p": light_p, "f": {"c90": 0.10}},
      "C": {"p": heavy_p, "f": {"c90": 0.10}}, "D": {"p": light_p, "f": {"c90": -0.08}}}
hit = {"rs": [ks.Hit("A", "A")], "surge": [ks.Hit("B", "B")]}
cands = integrate.build(scr, fr, {}, hit)
picks, out = integrate.split(cands)
check("품질 미달은 후보 · 빠짐 어디에도 없음", "E" not in {c.ticker for c in cands})
check("가격 높음 · EPS −5% 이하는 빠짐(이유 포함)",
      {c.ticker: c.excluded[:6] for c in out} == {"C": "가격 부담 높음"[:6], "D": "선행 EPS"[:6]},
      str({c.ticker: c.excluded for c in out}))
check("등은 세 개(품질 · 가격 · 선행 EPS) — 차트 · 거래는 등이 아님",
      set(picks[0].lamps) == {"quality", "price", "eps"})
check("둘 다 3/3 이면 EPS 큰 쪽이 먼저 (B +10% > A +3%)",
      [c.ticker for c in picks] == ["B", "A"] and picks[0].greens == 3 == picks[1].greens,
      str([(c.ticker, c.greens) for c in picks]))
check("거래 스크리너 신호는 근거 글에만", "시장 대비 강함" in picks[1].notes["trade"])
check("일봉이 없으면 타이밍 꼬리표 없음", not picks[0].timing)
html = ui.render_candidate_cards(picks)
check("카드 — 근거 n/3 · 등 낱말 · 선행 EPS 등", "근거 3/3" in html and "충족" in html
      and "선행 EPS" in html)


class _Row:   # 차트 행 흉내 — 과매도 진입
    ok, side = True, "os"
    states = {"cci": "과매도 진입"}


fr2 = dict(fr, A={"p": light_p, "f": {"c90": 0.001}})        # A 는 보합(노랑)
tc = integrate.build(scr, fr2, {"A": _Row()}, {})
tp, _o = integrate.split(tc)
check("타이밍 꼬리표 — 과매도 진입이면 붙고, 같은 초록 수 안에서만 앞으로",
      tp[0].ticker == "B" and tp[1].ticker == "A" and tp[1].timing and tp[1].greens == 2
      and "타이밍" in ui.render_candidate_cards(tp), str([(c.ticker, c.greens, c.timing) for c in tp]))
check("요약용 compact 카드는 근거 줄 없음",
      "ic-note" not in ui.render_candidate_cards(picks, 3, compact=True))
check("빠진 종목 목록", "가격 부담 높음" in ui.render_candidate_excluded(out))
check("빈 입력에도 깨지지 않음", integrate.build([], {}, {}, {}) == []
      and ui.render_candidate_cards([]) == "")
# 11/19 메뉴 7칸 (사용자 승인) — 화면 key 는 그대로, 묶음만 바뀜
check("한국: 후보(후보 · 근거) / 차트 · 스크리너 · 실험(차트 조건 · 거래 스크리너 · 실험) — "
      "11/17 에 나눈 화면은 그대로 따로",
      dict(config.MARKET_TABS["kr"])["후보"] == ("picks", "basis")
      and dict(config.MARKET_TABS["kr"])["차트 · 스크리너 · 실험"] == ("timing", "screener", "paper")
      and [config.SPECIAL_TAB_LABELS[k] for k in ("picks", "basis", "timing", "screener", "paper")]
      == ["후보", "근거", "차트 조건", "거래 스크리너", "실험"])
check("메뉴는 시장마다 7칸 (11/19 — 전 한국 16 · 미국 11)",
      all(len(config.tab_groups(m)) == 7 for m in ("kr", "us")),
      str({m: len(config.tab_groups(m)) for m in ("kr", "us")}))
check("아침 브리핑은 두 시장 모두 '읽기' 에 (11/13 17:03 시장과 무관한 글 · 11/19 메뉴 7칸)",
      all("briefing" in dict(config.MARKET_TABS[m])["읽기"]
          and "briefing" not in dict(config.MARKET_TABS[m])["오늘"] for m in ("kr", "us")))
check("예전 탭은 옮긴 곳으로 (주소 · 세션)",
      config.KR_TAB_MOVED == {"discover": "basis", "valuation": "basis", "chart": "timing"}
      and config.TAB_MOVED["kr"] is config.KR_TAB_MOVED
      and config.TAB_MOVED["us"]["screener"] == "timing"
      and "screener" not in config.TABS_RETIRED)
check("옮긴 화면을 지우지 않고 스위치로 부름",
      '_discover_kr(use_demo, part="funnel")' in app_src.split("def render_basis_tab")[1][:12000]
      and "data, fx, use_demo, phone, market=market)" in app_src
      and "render_chart_tab(use_demo, market=market, today=False)" in app_src
      and 'render_screener_tab(opts["demo"], market=market)' in app_src)
check("미국도 같은 묶음 — 거래 스크리너만 없음 · 화면 이름은 두 시장이 같다 (11/19)",
      dict(config.MARKET_TABS["us"])["후보"] == ("picks", "basis")
      and dict(config.MARKET_TABS["us"])["차트 · 실험"] == ("timing", "paper")
      and config.market_labels("us")["timing"] == "차트 조건"
      and config.market_labels("kr")["timing"] == "차트 조건"
      and dict(config.tab_groups("us"))["차트 · 실험"][0] == ("timing", "차트 조건"))
check("미국 예전 주소도 옮긴 탭으로", config.TAB_MOVED["us"]["discover"] == "basis"
      and config.TAB_MOVED["us"]["chart"] == "timing"
      and "config.TAB_MOVED.get(market" in app_src)

print("\n=== 미국 후보 — 품질 9개 중 7개 · 같은 관문 ===")
us_scr = [summ("BRK.B", [P] * 7 + [F, F]),          # 통과
          summ("XX", [P] * 6 + [F] + [U, U])]      # 6개 — 미국은 미달(보류)
us_fr = {"BRK.B": {"p": light_p, "f": {"c90": 0.02}}, "XX": {"p": light_p, "f": {"c90": 0.02}}}
uc = integrate.build(us_scr, us_fr, {"BRK.B": _Row()}, {}, market="us")
check("미국 — 7개 통과만 후보, 차트 표기(BRK-B → BRK.B)를 맞추면 타이밍",
      [c.ticker for c in uc] == ["BRK.B"] and uc[0].timing and uc[0].greens == 3)
check("미국 보류 정의 (미달 1개 이하 · 판정 불가 포함하면 7)",
      integrate.held_back(mk("XX", [P] * 6 + [F] + [U, U]), "us")
      and not integrate.held_back(mk("YY", [P] * 6 + [F] * 3), "us"))
oc = integrate.build([summ("O", [P] * 7 + [F, F])], {"O": {"p": light_p, "f": {"c90": 6.97}}},
                     {}, {}, market="us")
check("EPS 90일 ±100% 넘으면 이상값 — 충족 아님 · 순서는 추정 없음처럼",
      oc[0].lamps["eps"] == "-" and oc[0].eps_c90 is None and "이상값" in oc[0].notes["eps"])
check("화면이 미국 차트 표기를 맞춘다", 'str(t).replace("-", ".")' in app_src)
check("화면이 거래 스크리너 품질 스위치를 기본 켬",
      '"품질 통과 · 보류 종목만", value=True' in app_src)

print("\n=== 성장형 (11/13) — 지표 · 판정 · 후보 · 안정형 불변 ===")
import growth  # noqa: E402


def _yr(y, rev, gp, op, ocf, capex, sbc=None, eq=100.0, ltd=10.0, cash=50.0, ie=1.0):
    return buffett.YearRow(year=y, end=f"{y}-12-31", revenue=rev, gross_profit=gp,
                           operating_income=op, operating_cash_flow=ocf, capex=capex, sbc=sbc,
                           equity=eq, long_term_debt=ltd, cash=cash, interest_expense=ie)


fast = buffett.Screen("GRW", "성장회사", years=[
    _yr(2018 + i, 100 * 1.3 ** i, 70 * 1.3 ** i, 20 * 1.4 ** i, 30 * 1.3 ** i, 5 * 1.3 ** i,
        sbc=5 * 1.3 ** i) for i in range(7)])
gm = growth.metrics(fast)
check("지표 — 매출 3년 30% · 영업이익 40% · Rule of 40 · 순현금",
      abs(gm["rev3"] - 0.30) < 1e-3 and abs(gm["op3"] - 0.40) < 1e-3 and gm["r40"] > 40
      and gm["nc"] == 1 and gm["td"] == 0, str(gm))
gcs = growth.checks(gm, "us")
check("성장 품질 7개 전부 통과", [c[2] for c in gcs] == ["pass"] * 7, str(gcs))
slow = buffett.Screen("DEC", "꺾이는회사", years=[
    _yr(2018 + i, 100 - 10 * i, 40 - 4 * i, 20 - 3 * i, 25, 5) for i in range(7)])
sm = growth.metrics(slow)
check("3년 연속 동반 감소 → td=1 · 성장 미달", sm["td"] == 1 and not growth.passes(sm, "us"))
check("연도가 모자라면 키가 없음(판정 불가)",
      "rev3" not in growth.metrics(buffett.Screen("N", years=fast.years[:2])))
check("이상한 숫자에도 수집이 멈추지 않음", growth.safe_metrics(object()) == {})
check("빈 화면에도 깨지지 않음", growth.metrics(buffett.Screen("E")) == {}
      and growth.checks(None)[0][2] == "unknown")
check("한국은 매출 10% · Rule of 30", growth.checks({"rev3": 0.12}, "kr")[0][2] == "pass"
      and growth.checks({"rev3": 0.12}, "us")[0][2] == "fail")
fpe, g1, pg = growth.peg({"n": 5.0, "g1": 0.20}, 100.0)
check("PEG = 선행 PER ÷ 내년 성장률(%) — 20 ÷ 20 = 1.0", fpe == 20.0 and abs(pg - 1.0) < 1e-9)
check("내년 성장률이 0 이하면 PEG 없음", growth.peg({"n": 5.0, "g1": -0.1}, 100.0)[2] is None)
ep = funnel.eps_part({"e0": 2.0, "e1": 2.5, "p0": 2.0, "p1": 2.4, "fye": None})
check("EPS 파트에 e0 · e1 · g1(+25%)", ep["e0"] == 2.0 and ep["e1"] == 2.5 and ep["g1"] == 0.25)


class _PRow:
    ok, side, price = True, "-", 100.0
    states = {}


gs = [dict(summ("G1", [P] * 5 + [F] * 4), gr=gm), dict(summ("G2", [P] * 5 + [F] * 4), gr=gm),
      dict(summ("G3", [P] * 5 + [F] * 4), gr=gm), dict(summ("SL", [P] * 9), gr=sm)]
gfr = {"G1": {"f": {"n": 5.0, "g1": 0.20, "c90": 0.05, "c30": 0.02}},     # PEG 1.0 · 상향 지속
       "G2": {"f": {"n": 2.0, "g1": 0.10, "c90": 0.05, "c30": 0.02}},     # PEG 5.0 → 빠짐
       "G3": {"f": {"n": 5.0, "g1": 0.20, "c90": -0.08, "c30": -0.02}}}   # EPS 하향 → 빠짐
grows = {t: _PRow() for t in gfr}
gc = integrate.build_growth(gs, gfr, grows, market="us", stable={"G1"})
gp_, go_ = integrate.split(gc)
check("성장형 — 버핏식 품질 미달이어도 성장 품질 통과면 후보", [c.ticker for c in gp_] == ["G1"]
      and gp_[0].greens == 3 and gp_[0].track == "growth" and gp_[0].also)
check("성장형 관문 — PEG 2.5 초과 · EPS 하향은 빠짐",
      {c.ticker: c.excluded[:6] for c in go_} == {"G2": "가격 부담 높음"[:6], "G3": "선행 EPS"[:6]},
      str({c.ticker: c.excluded for c in go_}))
check("성장 미달(SL)은 성장형에 없음", "SL" not in {c.ticker for c in gc})
gh = ui.render_candidate_cards(gp_)
check("성장형 카드 — 등 이름 · '안정형에도'", "성장 품질" in gh and "가격 PEG" in gh
      and "추정 흐름" in gh and "안정형에도" in gh)

# 안정형 불변 — gr(성장 지표)이 붙어도 td 가 아니면 목록 · 순서가 같다
base = integrate.build(scr, fr, {}, hit)
withgr = integrate.build([dict(x, gr=gm) for x in scr], fr, {}, hit)
check("안정형 불변 — 성장 지표가 붙어도 같은 목록 · 순서",
      [(c.ticker, c.excluded) for c in base] == [(c.ticker, c.excluded) for c in withgr])
tdc = integrate.build([dict(x, gr={"td": 1}) if x["t"] == "A" else x for x in scr], fr, {}, hit)
check("추세 악화 관문 — 3년 연속 동반 감소면 안정형에서 빠짐",
      next(c for c in tdc if c.ticker == "A").excluded.startswith("실적 추세 악화"))

ck = integrate.checklist(dict(summ("G1", [P] * 9), gr=gm), gfr["G1"], _PRow(), "us", 25.0)
check("체크리스트 — 6항목 · 선행 PER 20 ≤ 중앙값 25 통과",
      len(ck) == 6 and ck[1][0] == "pass" and ck[0][0] == "pass", str(ck))
check("체크리스트 화면", "✓" in ui.render_checklist(ck) and ui.render_checklist([]) == "")
_th = pathlib.Path("theme.py").read_text(encoding="utf-8")
check("체크리스트는 9개 기준 줄(.dash-check)과 다른 클래스 — 겹치면 둘 다 깨짐 (11/13 폰)",
      'class="dash-cklist"' in ui.render_checklist(ck) and "dash-check\"" not in ui.render_checklist(ck)
      and ".dash-check {{ background" not in _th and ".dash-cklist {{ background" in _th)
check("한국 체크리스트는 주식보상 항목 없음",
      len(integrate.checklist({}, {}, None, "kr", None)) == 5)
check("수집기가 성장 지표를 싣는다",
      'gr = growth.safe_metrics(screen)' in pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
      and buffett.SCREEN_REV >= 5)
import buffett_kr as _bk2  # noqa: E402
check("한국도 다시 심사(KR_REV)", _bk2.KR_REV >= 5)
check("화면 — 후보 탭에 안정형 | 성장형", '"stable": "안정형", "growth": "성장형"' in app_src)

print("\n=== 내 종목 기준 점검 · 후보 기록 (11/13) ===")
hv = integrate.assess(dict(summ("H", [P] * 3 + [F] * 6), gr={"td": 0}),
                      {"p": heavy_p, "f": {"c90": 0.02}}, None, "us", name="사이클주")
check("품질 미달 · 가격 높음은 등 색(주의)만 — 점검 필요 아님",
      hv.lamps["quality"] == "r" and hv.lamps["price"] == "r" and hv.notes["flags"] == "")
hw = integrate.assess(dict(summ("W", [P] * 9), gr={"td": 1}), {"p": light_p, "f": {"c90": -0.07}},
                      None, "us", name="꺾이는주")
check("점검 필요 = 나빠지는 신호 (EPS −5% 이하 · 실적 추세 악화)",
      "선행 EPS 90일 -7.0%" in hw.notes["flags"] and "실적 추세 악화" in hw.notes["flags"])
hn = integrate.assess(None, None, None, "kr", name="ETF", ticker="069500")
check("심사 대상 아니면 등 없음 · 점검 없음", hn.lamps["quality"] == "-" and hn.notes["flags"] == "")
hh = ui.render_holding_checks([hv, hw])
check("점검 화면 — 점검 필요 줄에만 테두리 · 문구", hh.count("hc-row warn") == 1
      and "점검 필요 — 선행 EPS" in hh)
check("내 종목 탭이 점검 칸을 부름", "_render_holding_checks(shown, use_demo, market)" in app_src)

import picks_log  # noqa: E402
snap = {"s": [["A", 3, 0, 10.0]], "g": []}
h1 = picks_log.append(None, "2026-11-12", 1.0, {"us": snap})
h2 = picks_log.append(h1, "2026-11-13", 2.0, {"us": snap, "kr": snap})
h3 = picks_log.append(h2, "2026-11-13", 3.0, {"kr": {"s": [], "g": []}})
check("후보 기록 — 날마다 한 줄 · 같은 날은 바꿈 · 빠진 시장은 같은 날 줄에서 이어받음",
      [d["d"] for d in h3["days"]] == ["2026-11-12", "2026-11-13"]
      and h3["days"][-1]["us"] == snap and h3["days"][-1]["kr"]["s"] == [])
check("오래된 날은 잘림", len(picks_log.append(
    {"days": [{"d": f"2025-01-{i:02d}"} for i in range(1, 29)]}, "2026-01-01", 0, {"us": snap},
    keep=10)["days"]) == 10)
check("요약 — (날 수, 첫 날)", picks_log.summary(h3, "us") == (2, "2026-11-12"))
ps = picks_log.snapshot(scr, fr, {}, "kr")
check("스냅숏 = 화면과 같은 안정형 후보 순서",
      [r[0] for r in ps["s"]] == [c.ticker for c in integrate.split(integrate.build(scr, fr, {}, {}))[0]])
print("\n=== 후보 기록 확장 — 빠진 종목 · 문턱 아래 · 미달 표본 · 등 · 규칙 (11/13 저녁) ===")
import growth as _g2  # noqa: E402

# 미국 규칙으로: A·B 후보, C 가격 높음 + EPS 하향(둘 다), D EPS 하향, F 실적 추세 악화,
# H 보류(통과 6 · 미달 1 · 불가 2), E 품질 미달
_grs = {"rev3": 0.30, "gm3": 0.5, "gm3p": 0.5, "op3": 0.4, "ocf3": 10, "fcfm": 0.2, "r40": 50,
        "sbcr": 0.05, "nc": 1}
_near = dict(_grs, sbcr=0.5)                                      # 7개 중 6 → 지금 문턱(6) 통과
_near5 = dict(_grs, sbcr=0.5, r40=10)                             # 5 → 문턱 −1
xs = [dict(summ("A", [P] * 9), gr=_grs), dict(summ("B", [P] * 8 + [U])),
      dict(summ("C", [P] * 9)), dict(summ("D", [P] * 9)), dict(summ("F", [P] * 9), gr={"td": 1}),
      dict(summ("H", [P] * 6 + [F] + [U, U]), gr=_near5), dict(summ("E", [P] * 3 + [F] * 6), gr=_near)]
xf = {"A": {"p": light_p, "f": {"c90": 0.03, "c30": 0.01, "n": 2.0, "g1": 0.3}},
      "B": {"p": light_p, "f": {"c90": 0.10}}, "C": {"p": heavy_p, "f": {"c90": -0.09}},
      "D": {"p": light_p, "f": {"c90": -0.08}}, "F": {"p": light_p, "f": {"c90": 0.02}},
      "E": {"p": light_p, "f": {"c90": -0.2, "n": 1.0, "g1": 0.1}}}
_xr = {"A": chart_signals.ChartRow("A", bars=200, price=20.0),
       "E": chart_signals.ChartRow("E", bars=200, price=5.0)}
xp = picks_log.snapshot(xs, xf, _xr, "us")
_ref = integrate.build(xs, xf, _xr, {}, market="us")
check("확장 스냅숏 — s · g 는 예전 형식 · 화면 순서 그대로",
      [r[0] for r in xp["s"]] == [c.ticker for c in integrate.split(_ref)[0]] == ["B", "A"]
      and all(len(r) == 4 for r in xp["s"]) and all(len(r) == 5 for r in xp["g"]), str(xp["s"]))
check("등 — s · g 와 같은 순서 · 길이, 가격 + EPS 두 글자",
      len(xp["sl"]) == len(xp["s"]) and len(xp["gl"]) == len(xp["g"])
      and all(len(x) == 2 for x in xp["sl"] + xp["gl"]), str(xp["sl"]))
check("빠진 이유 — 걸린 관문 전부 (C 가격+EPS · D EPS · F 실적 추세)",
      xp["x"] == {"pe": ["C"], "e": ["D"], "t": ["F"]}, str(xp["x"]))
check("빠진 종목 = 화면의 빠짐 전부 · 이유 모르는 칸(?) 없음",
      sorted(t for v in xp["x"].values() for t in v)
      == sorted(c.ticker for c in integrate.split(_ref)[1]) and "?" not in xp["x"])
check("성장형 — E 는 성장 품질 통과 · EPS 하향으로 빠짐(gx e), H 는 문턱 −1 (gn)",
      xp["gx"] == {"e": ["E"]} and xp["gn"] == ["H"], f'{xp["gx"]} {xp["gn"]}')
check("보류 · 개수", xp["qh"] == ["H"] and xp["n"] == {"u": 7, "q": 5, "h": 1, "gp": 2}, str(xp["n"]))
_qs = [t for t in (f"T{i}" for i in range(400)) if picks_log.in_sample(t)]
check("미달 표본 — 티커로만 정함 (늘 같은 종목, 약 1/12)",
      _qs == [t for t in (f"T{i}" for i in range(400)) if picks_log.in_sample(t)]
      and 15 <= len(_qs) <= 55, str(len(_qs)))
_qsx = [dict(summ(t, [P] * 3 + [F] * 6)) for t in (f"T{i}" for i in range(400))]
check("미달 표본은 품질 미달 · 보류 아닌 종목에서만", picks_log.snapshot(_qsx, {}, {}, "us")["qs"]
      == sorted(_qs))
_ru = picks_log.rules()
check("규칙 값 — 문턱 · 관문 · 심사 판", _ru["g"] == _g2.GROWTH_MIN_PASS and _ru["q_us"] == 7
      and _ru["q_kr"] == [2, 7] and _ru["eps"] == -0.05 and _ru["v"] == 2)
hs1 = picks_log.append(None, "2026-11-14", 1.0, {"us": xp}, rules_=_ru,
                       sec={"us": {"A": "IT", "B": ""}})
hs2 = picks_log.append(hs1, "2026-11-14", 2.0, {"kr": {"s": [], "g": []}}, sec={"kr": {"005930": "반도체"}})
check("업종 표 합침 · 빈 업종은 안 넣음 · 같은 날 다른 시장만 오면 규칙 이어받음",
      hs2["sec"] == {"us": {"A": "IT"}, "kr": {"005930": "반도체"}} and hs2["days"][-1]["r"] == _ru
      and hs2["days"][-1]["us"] == xp)
check("예전 기록(업종 없음)에 붙여도 그대로", "sec" not in picks_log.append(
    {"days": [{"d": "2026-11-13", "us": snap}]}, "2026-11-14", 1.0, {"us": snap}))
check("기록에 나온 티커 모음", picks_log.tickers(xp) >= {"A", "B", "C", "D", "F", "H", "E"})
_cf = pathlib.Path("tools/check_funnel.py").read_text(encoding="utf-8")
check("check_funnel — 문턱 민감도 표 (★ = 지금 규칙, 표에 지금 값이 없으면 틀림)",
      "check_sensitivity(d)" in _cf and '"GROWTH_MIN_PASS", (5, 6, 7)' in _cf)
check("수집기 — 규칙 · 업종을 넘김", "rules_=picks_log.rules(), sec=sec" in
      pathlib.Path("tools/collect.py").read_text(encoding="utf-8"))

print("\n=== 후보 순서 — 타이밍은 맨 뒤 (11/17) ===")
_C = integrate.Candidate
def _cand(t, greens, c90=None, gap=None, timing=False, gscore=0):
    c = _C(ticker=t, name=t, eps_c90=c90, price_gap=gap, timing=timing, gscore=gscore)
    c.lamps = {k: ("g" if i < greens else "y") for i, k in enumerate(("quality", "price", "eps"))}
    return c
_o = sorted([_cand("NOEPS_T", 1, None, -0.05, timing=True), _cand("DOWN", 1, -0.03, 0.02),
             _cand("UP", 1, 0.04, 0.05), _cand("TWO", 2, None, 0.1)], key=_C.sort_key)
check("충족 수가 먼저 · 같으면 EPS(상향 → 소폭 하향 → 추정 없음) · 타이밍이 있어도 추정 없음은 뒤 "
      "(11/17 한국 미원상사 사례)", [c.ticker for c in _o] == ["TWO", "UP", "DOWN", "NOEPS_T"],
      str([c.ticker for c in _o]))
_o2 = sorted([_cand("A", 1, 0.02, 0.01), _cand("B_T", 1, 0.02, 0.01, timing=True)], key=_C.sort_key)
check("EPS · 가격 여유까지 같을 때만 타이밍이 먼저", [c.ticker for c in _o2] == ["B_T", "A"])
_o3 = sorted([_cand("NONE", 1, None, -0.2), _cand("GAP", 1, None, 0.3, timing=True)], key=_C.sort_key)
check("둘 다 추정 없음이면 가격 여유 큰 순 (타이밍보다 먼저)", [c.ticker for c in _o3] == ["NONE", "GAP"])
_o4 = sorted([_cand("G7", 2, 0.01, 1.2, gscore=7), _cand("G6T", 2, 0.30, 0.5, timing=True, gscore=6)],
             key=_C.sort_key)
check("성장형 — 충족 수 다음은 성장 품질 통과 수 (그대로)", [c.ticker for c in _o4] == ["G7", "G6T"])

print("\n=== 이익률 최근 3년 vs 장기 평균 — 숫자만 (11/17) ===")
check("글 — 최근 3년 · 장기 평균(n년) · 차이 %p",
      integrate.margin_line(0.411, 0.316, 10) == "영업이익률 최근 3년 41.1% · 장기 평균(10년) 31.6% → +9.5%p"
      and integrate.margin_line(0.2235, 0.2538) == "영업이익률 최근 3년 22.4% · 장기 평균 25.4% → -3.0%p"
      and integrate.margin_line(None, 0.2) == "" and integrate.margin_line(0.1, None) == "")
import components as _cmp  # noqa: E402
_mc = _cand("M", 2, 0.02, 0.1); _mc.om3, _mc.om10, _mc.om_n = 0.30, 0.25, 10
_nc = _cand("N", 2, 0.02, 0.1)
_html = _cmp.render_candidate_cards([_mc, _nc])
check("후보 카드에 한 줄 (값이 없으면 줄 없음) · 요약 탭(compact)에는 없음",
      _html.count('class="ic-om"') == 1 and "→ +5.0%p" in _html
      and 'ic-om' not in _cmp.render_candidate_cards([_mc], compact=True))
_scr = [{**summ("A", [P] * 9),
         "gr": {"om3": 0.3, "om10": 0.2, "n": 9, "rev3": 0.3, "gm3": 0.5, "gm3p": 0.5, "op3": 0.4,
                "ocf3": 10, "fcfm": 0.2, "r40": 50, "sbcr": 0.01, "nc": 1}}]
_b = integrate.build(_scr, {}, {}, {}, market="us")
_g = integrate.build_growth(_scr, {}, {}, market="us")
check("안정형 · 성장형 후보 둘 다 이익률 값을 들고 있음 (판정 · 등에는 안 씀)",
      _b and _b[0].om3 == 0.3 and _b[0].om_n == 9 and _g and _g[0].om10 == 0.2
      and set(_b[0].lamps) == {"quality", "price", "eps"}, str([(c.ticker, c.om3) for c in _b + _g]))
_ck = integrate.checklist(_scr[0], None, None, "us", None)
check("근거 탭 '마진 추세' 도 같은 글 (판정 기준은 그대로)",
      any(l == "마진 추세" and "→ +10.0%p" in t and st == "pass" for st, l, t in _ck))
_app = pathlib.Path("app.py").read_text(encoding="utf-8")
check("성장형 규칙 한 문장 — 판정 불가 · 한국 주식보상비 · 순서 설명 (11/17 사용자 선택 b)",
      "판정할 수 없는 기준은 통과로 세지 않습니다" in _app and "한국은 주식보상비를 DART 재무에서 읽을 수 없어" in _app
      and "같으면 성장 품질을 더 많이 통과한 순 → 선행 EPS 90일 → PEG 낮은 순" in _app)

print("\n=== 선행 EPS 이어 쓰기 (funnel.carry_eps, 11/14) ===")
_T0 = 1_800_000_000
_prevr = [{"t": f"K{i}", "f": {"c90": 0.01 * i, "n": 1.0}} for i in range(20)]
_cur_full = [{"t": f"K{i}", "f": {"c90": 0.5, "n": 2.0}} for i in range(20)]
_i0 = funnel.carry_eps(_cur_full, _prevr, _T0 - 3600, now=_T0)
check("다 받았으면 안 건드림", not _i0["on"] and _i0["carried"] == 0
      and all(r["f"]["c90"] == 0.5 for r in _cur_full))
_cur_15 = [{"t": f"K{i}", "f": ({"c90": 0.5} if i < 15 else None)} for i in range(20)]
_i15 = funnel.carry_eps(_cur_15, _prevr, _T0 - 3600, now=_T0)
check("조금 줄어도(15/20 ≥ 70%) 빈 종목은 이어 씀 — 11/17 종목마다 (미국 154/203 사례)",
      _i15["on"] and _i15["carried"] == 5 and not _i15["drop"]
      and _cur_15[19]["f"]["old"] == _T0 - 3600 and _cur_15[0]["f"] == {"c90": 0.5}, str(_i15))
_cur_5 = [{"t": f"K{i}", "f": ({"c90": 0.5} if i < 5 else None)} for i in range(20)]
_i5 = funnel.carry_eps(_cur_5, _prevr, _T0 - 3600, now=_T0)
check("크게 줄면(5/20) 빈 종목만 지난 값 + 받은 시각 + 크게 줄어듦 표시",
      _i5 == {"cur": 5, "prev": 20, "carried": 15, "stale": 0, "on": True, "drop": True}
      and _cur_5[0]["f"] == {"c90": 0.5}                              # 이번 값은 그대로
      and _cur_5[19]["f"] == {"c90": 0.19, "n": 1.0, "old": _T0 - 3600}, str(_i5))
_prev_carried = [dict(r, f=dict(r["f"], old=_T0 - 50 * 3600)) for r in _prevr]
_cur_0 = [{"t": f"K{i}", "f": None} for i in range(20)]
funnel.carry_eps(_cur_0, _prev_carried, _T0 - 3600, now=_T0)
check("지난 값이 이미 이어 쓴 값이면 원래 시각을 이어받음(계속 늙음)",
      all(r["f"]["old"] == _T0 - 50 * 3600 for r in _cur_0))
_cur_x = [{"t": f"K{i}", "f": None} for i in range(20)]
_prev_old = [dict(r, f=dict(r["f"], old=_T0 - 80 * 3600)) for r in _prevr]
_ix = funnel.carry_eps(_cur_x, _prev_old, _T0 - 3600, now=_T0)
check("72시간 넘은 값은 안 이음 → 추정 없음", _ix["carried"] == 0 and _ix["stale"] == 20
      and all(r["f"] is None for r in _cur_x))
check("지난 파일이 없으면 안 건드림",
      not funnel.carry_eps([{"t": "A", "f": None}], None, None, now=_T0)["on"])
_small = [{"t": f"K{i}", "f": None} for i in range(5)]
_ism = funnel.carry_eps(_small, _prevr[:5], _T0, now=_T0)
check("표본이 작아도(<10) 종목마다 이어 씀 · 크게 줄어듦 경고는 안 냄",
      _ism["carried"] == 5 and not _ism["drop"], str(_ism))
_prev_mix = ([{"t": "A", "f": None}, {"t": "B", "f": {"c90": 0.1, "old": _T0 - 7200}},
              {"t": "C", "f": {"c90": 0.2}}, {"t": "D.E", "f": None}])
check("먼저 물을 종목 = 지난번에 비었거나 이어 쓴 종목 (11/17)",
      funnel.eps_stale_first(_prev_mix) == {"A", "B", "D.E"}
      and funnel.eps_stale_first(_prev_mix, lambda t: t.replace(".", "-")) == {"A", "B", "D-E"}
      and funnel.eps_stale_first(None) == set())
from tools import collect as _colm2  # noqa: E402
_asked = []
_colm2._eps_trends(["S1", "S2", "S3", "S4"], lambda ss: (_asked.append(list(ss)), {s_: {"e0": 1} for s_ in ss})[1],
                   first={"S3", "S4"})
check("수집기 — 먼저 물을 종목을 맨 앞에서 묻는다 (나머지 순서는 그대로)",
      _asked and _asked[0] == ["S3", "S4", "S1", "S2"], str(_asked))
check("지난 파일에만 있는 종목은 세지 않음(이번 줄 기준)",
      funnel.carry_eps([{"t": "K1", "f": None}] + [{"t": f"N{i}", "f": {"c90": 0}} for i in range(9)],
                       _prevr, _T0, now=_T0)["prev"] == 1)
_note = funnel.eps_old_note({"c90": 0.1, "old": 1794600000})
check("종목 글 — '(지난 수집 MM/DD HH:MM 값)' (한국 시각)", _note.startswith(" (지난 수집 ")
      and _note.endswith(" 값)") and funnel.eps_old_note({"c90": 0.1}) == "", _note)
check("등 설명에 지난 값 표시 · 색은 그대로",
      integrate._eps({"c90": 0.03, "old": 1794600000})[0] == integrate._eps({"c90": 0.03})[0]
      and "지난 수집" in integrate._eps({"c90": 0.03, "old": 1794600000})[1]
      and "지난 수집" in integrate._trend_lamp({"c90": 0.03, "c30": 0.02, "old": 1794600000})[1])
_col = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집기 — 한 · 미 깔때기 둘 다 이어 쓰기 · 로그",
      _col.count("funnel.carry_eps(rows,") == 2 and "_carry_txt(f)" in _col and "_carry_txt(k)" in _col)
# 12/09: 맨 앞은 관심 종목(삼성전자 등, funnel.watch_symbols) — 그다음 지난번에 빈 종목
check("수집기 — 한 · 미 깔때기 둘 다 관심 종목 · 지난번에 빈 종목부터 묻기",
      _col.count("first=set(w_need) | funnel.eps_stale_first(prev") == 2)
check("check_funnel — 이어 쓰기 검사", "check_eps_carry(d)" in pathlib.Path(
    "tools/check_funnel.py").read_text(encoding="utf-8"))
for _wfp in ("tools/collect_workflow.yml", "../.github/workflows/collect.yml"):
    check(f"지난 결과 꺼내기에 funnel_us.json ({_wfp})", "funnel_us.json funnel_kr.json" in
          pathlib.Path(_wfp).read_text(encoding="utf-8"))

wf = pathlib.Path("tools/collect_workflow.yml").read_text(encoding="utf-8")
real = pathlib.Path("../.github/workflows/collect.yml").read_text(encoding="utf-8")
check("워크플로가 지난 기록을 꺼내 이어 붙임", "picks_history.json" in wf and "picks_history.json" in real)
check("수집기가 기록 단계를 부르고 실패해도 수집은 계속",
      "h = build_picks_history(out_dir, markets)" in
      pathlib.Path("tools/collect.py").read_text(encoding="utf-8"))

print("\n=== 모의 매수 실험 (11/13) ===")
import paper  # noqa: E402

S = dict(summ("A", [P] * 7 + [U, U]))
good_fr = {"p": light_p, "f": {"c90": 0.03, "c30": 0.01}}
l0, b0 = paper.judge("stable", S, good_fr, None, "kr")
check("판정 — 근거 멀쩡하면 깨진 것 없음", b0 == [] and l0["quality"] == "g" and l0["price"] == "g")
pf0 = paper.start("2026-11-13 15:45", {("kr", "stable"): [("A", "가", l0)]},
                  {("kr", "A"): 100.0}, {"kr": 50000.0})
check("매수 — 종가 · 시장 지수 · 등 저장", pf0["pos"][0]["p0"] == 100.0 and pf0["pos"][0]["b0"] == 50000.0
      and pf0["events"][0][4] == "buy")
l1, b1 = paper.judge("stable", S, {"p": light_p, "f": {"c90": 0.001, "c30": 0.0}}, None, "kr")
pf1 = paper.step(pf0, "2026-11-14 15:45", {("kr", "stable", "A"): (l1, b1)},
                 {("kr", "A"): 103.0}, {"kr": 49000.0})
check("변경점 — 선행 EPS 충족→보통 은 기록만, 매도 아님",
      pf1["pos"][0]["state"] == "hold" and pf1["events"][-1][4] == "change"
      and "선행 EPS 충족→보통" in pf1["events"][-1][5])
l2, b2 = paper.judge("stable", S, {"p": heavy_p, "f": {"c90": -0.07}}, None, "kr")
pf2 = paper.step(pf1, "2026-11-15 15:45", {("kr", "stable", "A"): (l2, b2)},
                 {("kr", "A"): 95.0}, {"kr": 48000.0})
pz = pf2["pos"][0]
check("매도 — 근거 깨진 회차 종가 · 이유 · 수익률", pz["state"] == "sold" and pz["p1"] == 95.0
      and "가격 부담 높음" in pz["why"] and "선행 EPS 90일" in pz["why"] and abs(paper.ret(pz) + 0.05) < 1e-9)
check("시장 수익률은 매도 회차에서 멈춤", abs(paper.bench_ret(pz) - (48000 / 50000 - 1)) < 1e-9)
pf3 = paper.step(pf2, "2026-11-16 15:45", {}, {("kr", "A"): 80.0}, {"kr": 40000.0})
check("팔린 종목은 이후 가격 · 지수에 안 움직임", paper.ret(pf3["pos"][0]) == paper.ret(pz)
      and paper.bench_ret(pf3["pos"][0]) == paper.bench_ret(pz))
pfn = paper.start("d", {("kr", "stable"): [("B", "나", l0)]}, {("kr", "B"): 10.0}, {})
pfn = paper.step(pfn, "d2", {("kr", "stable", "B"): (None, [])}, {}, {})
check("데이터 없으면 팔지 않고 '판정 불가'", pfn["pos"][0]["state"] == "hold" and pfn["pos"][0].get("na")
      and pfn["events"][-1][4] == "na")
check("늦게 시작하는 묶음 (성장 지표가 다음 수집부터)",
      paper.add_sleeve(pfn, "d3", "kr", "growth", [("C", "다", {})], {("kr", "C"): 5.0}, {}) == 1
      and paper.has_sleeve(pfn, "kr", "growth"))
sm = paper.summary(pf2, "kr", "stable")
check("요약 — 보유 · 매도 · 평균 · 시장", sm["sold"] == 1 and abs(sm["avg"] + 0.05) < 1e-9
      and abs(sm["bench"] + 0.04) < 1e-9)
print("\n== 누적수익률 곡선 (paper.nav · update_curve, 11/16)")
_g = {"quality": "g"}
cv0 = paper.start("2026-11-13 16:44", {("kr", "stable"): [("A", "가", _g), ("B", "나", _g)]},
                  {("kr", "A"): 100.0, ("kr", "B"): 50.0}, {"kr": 1000.0})
check("산 직후 가치 = 100", abs(paper.nav(cv0, "kr", "stable") - 100) < 1e-9)
cv0 = paper.step(cv0, "2026-11-16 15:45", {}, {("kr", "A"): 110.0, ("kr", "B"): 45.0}, {"kr": 1010.0})
check("같이 산 종목만 → 가치 − 100 = 평균 (A +10% · B −10% → 0%)",
      abs(paper.nav(cv0, "kr", "stable") - 100 - paper.summary(cv0, "kr", "stable")["avg"] * 100) < 1e-9)
_lr, _br = paper.judge("stable", S, {"p": heavy_p, "f": {"c90": -0.07}}, None, "kr")
cv0 = paper.step(cv0, "2026-11-17 15:45", {("kr", "stable", "A"): (_lr, _br),
                                            ("kr", "stable", "B"): (l0, [])},
                 {("kr", "A"): 120.0, ("kr", "B"): 40.0}, {"kr": 1020.0})
cv1 = paper.step(cv0, "2026-11-18 15:45", {("kr", "stable", "B"): (l0, [])},
                 {("kr", "B"): 60.0}, {"kr": 1030.0})
check("판 종목은 현금(0%) — A 판 뒤 B 만 움직임: 50×1.2 + 50×1.2 = 120",
      abs(paper.nav(cv1, "kr", "stable") - 120.0) < 1e-9
      and abs(paper.nav(cv1, "kr", "stable") - 100 - paper.summary(cv1, "kr", "stable")["avg"] * 100) < 1e-9)
# 규칙 변경으로 다시 삼 — 앞 묶음 손익을 이어 감
cvg = paper.start("2026-11-13 16:44", {("us", "growth"): [("X", "엑", _g), ("Y", "와", _g)]},
                  {("us", "X"): 10.0, ("us", "Y"): 20.0}, {"us": 500.0})
cvg = paper.step(cvg, "2026-11-14 09:28", {}, {("us", "X"): 12.0, ("us", "Y"): 18.0}, {"us": 510.0})
_before = paper.nav(cvg, "us", "growth")                     # 50×1.2 + 50×0.9 = 105
paper.reset_track(cvg, "2026-11-14 09:28", "growth", "문턱 변경", {("us", "X"): 12.0, ("us", "Y"): 18.0})
paper.add_sleeve(cvg, "2026-11-14 09:28", "us", "growth", [("Z", "제", _g)], {("us", "Z"): 7.0},
                 {"us": 510.0})
_after = paper.nav(cvg, "us", "growth")
check("다시 산 순간 가치가 끊기지 않음 (105 → 105)", abs(_before - 105) < 1e-9 and abs(_after - 105) < 1e-9)
cvg = paper.step(cvg, "2026-11-16 06:51", {}, {("us", "Z"): 7.7}, {"us": 520.0})
check("다시 산 뒤 — 105 × 1.1 = 115.5 · 평균(새 묶음만 +10%) 과 다름",
      abs(paper.nav(cvg, "us", "growth") - 115.5) < 1e-9
      and abs(paper.summary(cvg, "us", "growth")["avg"] - 0.1) < 1e-9)
check("종가 날짜 — 한국 16:44 금 → 그날 · 06:43 월 → 금 / 미국 16:44 KST 금 → 목 · 06:51 KST 월 → 금",
      paper.close_date("2026-11-13 16:44", "kr") == "2026-11-13"
      and paper.close_date("2026-11-16 06:43", "kr") == "2026-11-13"
      and paper.close_date("2026-11-13 16:44", "us") == "2026-11-12"
      and paper.close_date("2026-11-16 06:51", "us") == "2026-11-13")
_p1 = paper.update_curve(cvg, "us", "growth", "2026-11-13", 520.0)
_p2 = paper.update_curve(cvg, "us", "growth", "2026-11-13", 521.0)
_c = cvg["curve"]["us"]["growth"]
check("곡선 — 시작 날짜 · 시장 가치(100 × 지금 ÷ 시작) · 같은 날짜는 바꿈",
      _c["start"] == "2026-11-12" and len(_c["pts"]) == 1 and _c["pts"][0] == ["2026-11-13", 115.5, 104.2]
      and _p1[2] == 104.0, str(_c))
paper.update_curve(cvg, "us", "growth", "2026-11-16", 530.0)
check("다른 날짜면 점 추가 · 그릴 때 시작 점(100) 앞에", [x[0] for x in paper.curve(cvg, "us", "growth")]
      == ["2026-11-12", "2026-11-13", "2026-11-16"] and paper.curve(cvg, "us", "growth")[0][1:] == [100.0, 100.0])
check("봉 날짜가 없거나 묶음이 없으면 점 안 넣음",
      paper.update_curve(cvg, "us", "growth", None, 1.0) is None
      and paper.update_curve(cvg, "kr", "stable", "2026-11-16", 1.0) is None)
_ch = ui.render_paper_curve(paper.curve(cvg, "us", "growth"), "SPY")
check("화면 — 선 두 개(묶음 · 시장) · 0% 기준선 · 누적 글", _ch.count("<polyline") == 2
      and "+15.5%" in _ch and "SPY" in _ch and "0%" in _ch)
check("화면 — 점이 하나뿐이면 안내 (깨지지 않음)", "시작 점만" in ui.render_paper_curve([["d", 100, 100]], "SPY")
      and "시작 점만" in ui.render_paper_curve(None, "SPY"))
_rp = ui.render_paper(cvg, "us")
check("모의 매수 화면 — 누적 줄 · 선 · 다시 산 묶음은 평균과 다르다는 설명",
      "실험 금액" in _rp and "누적" in _rp and "pp-curve" in _rp and "평균' 과 다름" in _rp)
check("예전 파일(곡선 없음)도 그림 — 누적 줄 + 시작 점 안내",
      "실험 금액" in ui.render_paper(pf2, "kr") and paper.curve(pf2, "kr", "stable") == [])
check("수집기 — 회차마다 곡선 점", "paper.update_curve(pf, m, track, bar, bench.get(m))" in
      pathlib.Path("tools/collect.py").read_text(encoding="utf-8"))
_cs = {"curve": {"kr": {"stable": {"start": "2026-11-13", "pts": [["2026-11-13", 99.7, 100.0]]}}}}
check("시작 날짜와 같은 날짜의 점도 그림 (11/13 매수가 ≠ 11/13 종가)",
      paper.curve(_cs, "kr", "stable") == [["2026-11-13", 100.0, 100.0], ["2026-11-13", 99.7, 100.0]])
# 시장 지수를 못 받은 회차에 산 종목 — 일봉으로 b0 채움 (11/16)
_fb = paper.start("2026-11-13 16:44", {("us", "growth"): [("X", "엑", _g)]}, {("us", "X"): 10.0}, {})
_fb["pos"].append({"m": "us", "track": "growth", "t": "Y", "n": "와", "d0": "2026-11-14 09:28",
                   "p0": 5.0, "p": 5.0, "state": "hold", "b0": None, "b": None, "l0": {}, "l": {}})
_nf = paper.fill_bench(_fb, "us", ["2026-11-11", "2026-11-12", "2026-11-13", "2026-11-14"],
                       [700.0, 757.12, 760.0, None])
check("b0 채움 — 11/13 16:44 KST 매수 = 11/12 미국 종가 · 11/14 09:28 = 11/13 종가 · 지금 b = 마지막 종가",
      _nf == 2 and _fb["pos"][0]["b0"] == 757.12 and _fb["pos"][1]["b0"] == 760.0
      and _fb["pos"][1]["b"] == 760.0, str([(p_["b0"], p_["b"]) for p_ in _fb["pos"]]))
check("일봉이 없으면 아무것도 안 바꿈", paper.fill_bench(_fb, "us", [], []) == 0)
_cc = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집기 — KODEX 200 은 네이버, SPY 는 야후 3번 · 로그에 지수 값(못 받으면 ⚠)",
      'naver.fetch_ohlc(s_.split(".")[0]' in _cc and "for wait in (0, 3, 8)" in _cc
      and "⚠ 못 받음" in _cc and "paper.fill_bench(pf, m, dts, cls)" in _cc)

print("\n== 곡선 거래일마다 채우기 (paper.backfill_curve, 11/16 오후)")
_bf = paper.start("2026-11-13 16:44", {("kr", "stable"): [("A", "가", _g), ("B", "나", _g)]},
                  {("kr", "A"): 100.0, ("kr", "B"): 50.0}, {"kr": 1000.0})
_hist = {"A": (["2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18"],
               [99.0, 100.0, 110.0, 120.0, 90.0]),
         "B": (["2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18"], [50.0, 45.0, 40.0, 60.0])}
_bh = (["2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18"],
       [990.0, 1000.0, 1010.0, 1020.0, 1030.0])
# 11/17 장 마감 뒤 A 를 120 에 팜 (수집 11/17 16:00 → 종가 날짜 11/17)
_bf["pos"][0].update(state="sold", d1="2026-11-17 16:00", p1=120.0)
_nb = paper.backfill_curve(_bf, "kr", "stable", _hist, _bh)
_pts = {x[0]: x[1:] for x in _bf["curve"]["kr"]["stable"]["pts"]}
check("시작 전 날짜(11/12)는 안 넣음 · 거래일마다 점 (11/13 · 16 · 17 · 18)",
      _nb == 4 and sorted(_pts) == ["2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18"], str(_pts))
check("그날 종가로 셈 — 11/16: 50×1.1 + 50×0.9 = 100 · 시장 101",
      _pts["2026-11-16"] == [100.0, 101.0])
check("판 날부터 A 는 현금 — 11/17: 60 + 50×0.8 = 100 · 11/18: 60 + 50×1.2 = 120 (A 가 90 으로 떨어져도 무관)",
      _pts["2026-11-17"][0] == 100.0 and _pts["2026-11-18"][0] == 120.0)
check("마지막 점 = 지금 가치(nav) 와 같음 (B 지금가 60 으로 두면)",
      abs(paper.nav(dict(_bf, pos=[_bf["pos"][0], dict(_bf["pos"][1], p=60.0)]), "kr", "stable") - 120.0) < 1e-9)
_bf2 = paper.start("2026-11-13 16:44", {("kr", "stable"): [("A", "가", _g)]}, {("kr", "A"): 100.0}, {"kr": 1000.0})
check("upto — 그날 이후는 안 넣음 · 일봉 없는 종목은 매수가로",
      paper.backfill_curve(_bf2, "kr", "stable", {}, _bh, upto="2026-11-16") == 2
      and _bf2["curve"]["kr"]["stable"]["pts"][-1] == ["2026-11-16", 100.0, 101.0])
check("나중에 산 묶음 — 산 날 전 거래일에는 그 종목이 없음",
      paper.nav_on(_bf, "kr", "stable", "2026-11-12", _hist) is None)
print("\n== 수집 순서 · 선행 EPS 다시 묻기 (11/16 오후)")
from tools import collect as _colm  # noqa: E402
_calls = []


def _fake_eps(syms):
    _calls.append(list(syms))
    return {s_: {"e0": 1.0} for s_ in syms if s_ != "Z" and (len(_calls) > 1 or s_ != "B")}


_got, _t = _colm._eps_trends(["A", "B", "Z"], _fake_eps)
check("처음 못 받은 것만 다시 물음 · 되살린 수 기록 · 주입 함수면 안 쉼",
      _calls == [["A", "B", "Z"], ["B", "Z"]] and set(_got) == {"A", "B"}
      and _colm.LAST_EPS_RETRY == {"asked": 3, "first": 1, "missing": 2, "back": 1} and _t < 5,
      str(_colm.LAST_EPS_RETRY))
_calls.clear()
_colm._eps_trends(["A"], lambda s_: {"A": {"e0": 1}})
check("다 받으면 다시 안 물음", _colm.LAST_EPS_RETRY["missing"] == 0)
check("로그 글 — '처음 a/b → 다시 물어 +c'", _colm._retry_of({"eps_retry": {"asked": 87, "first": 24,
      "missing": 63, "back": 50}}) == " · 처음 24/87 → 다시 물어 +50" and _colm._retry_of({}) == "")
_src = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집 순서 — 시장 지수 일봉 → 한국 → 미국 → 기록 · 모의 매수(맨 앞 지수 · 일봉 넘김)",
      _src.index("bench_raw = _bench_history(") < _src.index("kr_bars: dict = {}")
      < _src.index("us_bars: dict = {}") < _src.index("h = build_picks_history(out_dir, markets)")
      and 'bars={"kr": kr_bars, "us": us_bars}' in _src and "paper.backfill_curve(pf, m, track" in _src)

ph = ui.render_paper(pf2, "kr")
import theme as _th_  # noqa: E402
_css_all = _th_.build_css("kr")
check("화면 — 카드 · 매도 이유 · 변경점", "pp-row sold" in ph and "근거 깨짐" in ph and "논거 변경점" in ph)
check("빈 실험은 그리지 않음", ui.render_paper({"pos": []}, "kr") == "")
_rb = ui.render_rule_box("규칙", ["<b>매수</b> — 가", "나"])
check("규칙 상자 — 접지 않음(잘림 없음) · 줄마다 구분", "dash-clamp" not in _rb and _rb.count('class="ck"') == 2
      and ui.render_rule_box("규칙", []) == "" and 'ui.render_rule_box("규칙"' in app_src)
check("폰 본문 13px · 내비 버튼 13px 고정 (17:20)", "--fs-3: 0.82rem;   /* 13px — 본문 */" in _css_all
      and "font-size: var(--fs-nav) !important; }   /* 13px 고정" in _css_all
      and "--fs-nav: 0.82rem;" in _css_all)
col = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집기가 실험 단계를 부르고 워크플로가 이어받음",
      "pp = build_paper(out_dir, markets" in col and "paper_portfolio.json" in wf
      and "paper_portfolio.json" in real)
check("실험 화면이 모의 매수 + 차트 전략 백테스트를 그림 (11/13 17:04 후보 탭에서 뺌 · "
      "11/19 '검증' 둘을 한 화면에)",
      'render_lab_tab(opts["demo"], market=market)' in app_src
      and "_render_paper(market, use_demo)" in app_src.split("def render_lab_tab(")[1][:1500]
      and "_render_backtest(market, use_demo)" in app_src.split("def render_lab_tab(")[1][:1500]
      and "_render_paper(market, use_demo)" not in app_src.split("def render_picks_tab(")[1][:6000])

print("\n== 성장형 문턱 6 · 더 나은 기업 순서 · 모의 매수 규칙 변경 (11/13 17:02)")
import growth as _g  # noqa: E402
import integrate as _ig  # noqa: E402
import paper as _pp  # noqa: E402

check("성장 품질 6개 이상 (사용자 승인)", _g.GROWTH_MIN_PASS == 6)
_a = _ig.Candidate(ticker="A", name="a", track="growth"); _a.lamps = {"x": "g"}; _a.gscore = 6
_b = _ig.Candidate(ticker="B", name="b", track="growth"); _b.lamps = {"x": "g"}; _b.gscore = 7
check("등 수가 같으면 성장 품질 더 많이 통과한 회사 먼저", sorted([_a, _b], key=_ig.Candidate.sort_key)[0].ticker == "B")
_pf = {"pos": [{"m": "kr", "track": "growth", "t": "A", "n": "가", "d0": "d", "p0": 10.0, "l0": {}, "p": 11.0,
                "l": {}, "state": "hold", "b0": 1, "b": 1},
               {"m": "kr", "track": "stable", "t": "B", "n": "나", "d0": "d", "p0": 10.0, "l0": {}, "p": 10.0,
                "l": {}, "state": "hold", "b0": 1, "b": 1}], "events": []}
check("규칙 변경 — 성장형만 실험에서 뺌(지우지 않음) · 새 묶음 시작 가능 · 요약에서 제외",
      _pp.reset_track(_pf, "d2", "growth", "규칙", {("kr", "A"): 12.0}) == 1 and len(_pf["pos"]) == 2
      and _pf["pos"][0]["state"] == "void" and not _pp.has_sleeve(_pf, "kr", "growth")
      and _pp.has_sleeve(_pf, "kr", "stable") and _pp.summary(_pf, "kr", "growth")["n"] == 0
      and _pf["events"][-1][4] == "reset")
check("수집기가 문턱 변경을 알아채고 성장형을 다시 시작", "paper.reset_track(pf, day, \"growth\"" in col
      and '"rules": {"growth_min": growth.GROWTH_MIN_PASS}' in col)

print("\n== 탭 옮길 때 시세를 기다리지 않음 (11/13 17:56)")
import swr as _swr  # noqa: E402
import threading as _thr  # noqa: E402
import time as _time  # noqa: E402

_ev = _thr.Event()
_calls = []


@_swr.cached(60, stale=1800, disk=False, wait_fresh=3.0)
def _slowq(x):
    _calls.append(x)
    if len(_calls) > 1:
        _ev.wait(5)            # 두 번째(새로 받기)는 느림
    return f"v{len(_calls)}"


_slowq("t")
_e = _swr._entry(_slowq.key(("t",), {}))
_e.at -= 120                   # 2분 묵음
_t0 = _time.time()
_got = _slowq.quick("t")
_dt = _time.time() - _t0
_ev.set()
check("quick — 묵은 값을 바로 줌(기다리지 않음) · 뒤에서 새로 받기 시작", _got == "v1" and _dt < 0.5,
      f"{_dt:.2f}s")
check("화면: 세션 첫 화면만 기다리고 탭을 옮길 땐 quick", "def _quotes_fn()" in app_src
      and 'st.session_state["_quotes_once"] = True' in app_src
      and "_refresh_watch(bool(pending)" in app_src)

print("\n== 폰 카드 더 작게 · 근거 고르기 (11/13 18:25)")
_tb = ui.stack_tables('<div class="dash-table-wrap"><table class="dash-table"><thead><tr><th>분기</th><th>매출</th>'
                      '<th>재고</th><th>설명</th></tr></thead><tbody><tr><td>3분기</td><td>$8.6B</td><td>$6.4B</td>'
                      '<td>재고가 매출보다 빨리 늘어 다음 분기 주의가 필요함</td></tr></tbody></table></div>')
check("표 → 카드: 짧은 칸만 두 칸 표시(data-s) · 첫 칸 · 긴 칸은 한 줄 전체", "dash-stk2" in _tb
      and _tb.count('data-s="1"') == 2 and '<td data-l="분기">3분기' in _tb)
check("근거 — 묶음(후보 · 빠짐 · 보류 · 품질 미달) 고르기 → 종목 → 접는 카드",
      "def _pick_one(" in app_src and 'grp = _pick_one("묶음"' in app_src
      and 'st.expander(f"추가 확인 — 좋음' in app_src and 'st.expander(f"품질 9개 기준' in app_src)
check("요약에 아침 브리핑 한 줄 없음", "render_briefing_line(briefings[0])" not in app_src)
check("안쪽 스크롤 칸은 30줄 넘는 목록만 (18:34)", ui.STACK_LONG == 30)

print("\n== 아침 브리핑 SOX 확인 불가 → 대시보드 시세 (11/13 19:46)")
_sec = {"title": "지수", "rows": [{"kind": "kv", "label": "SOX반도체", "cells": ["확인 불가"]},
                                 {"kind": "kv", "label": "S&P500", "cells": ["7,592.40", "▼0.35%"]}]}
_h1 = ui._bf_section(_sec, {"sox": "필라델피아 반도체(^SOX) 10,507.00 ▼0.50% · 11-12 종가 · 야후"})
check("확인 불가인 SOX 줄에만 출처 붙은 대시보드 시세 · 글은 그대로",
      _h1.count("bf-fill") == 1 and "확인 불가" in _h1 and "^SOX" in _h1 and "야후" in _h1)
check("값이 있거나 채울 값이 없으면 안 붙음", "bf-fill" not in ui._bf_section(_sec, {})
      and "bf-fill" not in ui._bf_section({"rows": [{"kind": "kv", "label": "SOX", "cells": ["10,000"]}]},
                                          {"sox": "x"}))
check("화면이 브리핑 날짜 전날까지의 마지막 거래일로 채움", "def _briefing_fills(bf, use_demo" in app_src
      and "fills=_briefing_fills(bf, use_demo)" in app_src)

print("\n== 폰 접는 메뉴 (11/13 19:43)")
import theme  # noqa: E402
_cssm = theme.build_css("kr")
check("폰: 접는 메뉴 줄이 있을 때만 세로 메뉴 숨김 · PC 에서는 줄 숨김",
      'body:has(.st-key-mnav_bar button) div[data-testid="stColumn"]:has(.dash-navmark)' in _cssm
      and ".st-key-mnav_bar {{ display: none; }}".replace("{{", "{").replace("}}", "}") in _cssm
      and "def _mobile_nav(market" in app_src and "_section_nav(market, labels, mobile=True)" in app_src)
check("접는 메뉴 버튼은 key 를 따로(_m) · 색 규칙도 popover 범위", "navbtn_kr_picks_m" in
      theme.nav_group_css("kr", config.tab_groups("kr"), mobile=True))
check("내비 색 규칙은 메뉴마다 하나 — 그 메뉴의 첫 화면 key (11/19)",
      "navbtn_kr_basis" not in theme.nav_group_css("kr", config.tab_groups("kr"))
      and "navbtn_kr_timing" in theme.nav_group_css("kr", config.tab_groups("kr")))

print("\n== 리포트 요약 평일 오전 실행 (11/16)")
_wf = pathlib.Path("../.github/workflows/summarize.yml")
_wft = _wf.read_text(encoding="utf-8") if _wf.exists() else ""
check("요약만 모드 · 새 요약 없으면 파일 그대로", "--summaries-only" in col
      and "if not summ[\"new\"] and before is not None" in col)
check("평일 오전 워크플로 — 수집과 같은 줄(group: collect) · summaries.json 하나만 올림 · 강제 push 아님",
      "--summaries-only" in _wft and "group: collect" in _wft and "git add summaries.json" in _wft
      and "push -q -f" not in _wft and 'cron: "7 1 * * 1-5"' in _wft)
check("앱의 요약 저장 10분", "@swr.cached(600, stale=7 * 86_400)" in app_src)

print("\n== 차트 전략 백테스트 (techtest, 11/13)")
import techtest  # noqa: E402

check("OBV — 오르면 더하고 내리면 빼고 같으면 그대로",
      techtest._obv([1, 2, 1, 1], [5, 10, 3, 7]) == [0.0, 10.0, 7.0, 7.0])
ind0 = {"obv": [float(i) for i in range(20)]}
check("OBV 조건 — 10일 평균 위 · 5일 전보다 높음", techtest._obv_up(ind0, 15)
      and not techtest._obv_up({"obv": [float(-i) for i in range(20)]}, 15))
check("−DI 30 하향 — 최근 3봉 안에서만", techtest._mdi_cross30([None, 35, 31, 29, 28], 4)
      and not techtest._mdi_cross30([35, 29, 28, 27, 26, 25], 5))
check("CCI 탈출 시도(−100 아래 · 반등) · 탈출(−100 위로 · 0 아래) · 계속 하락은 아님",
      techtest._cci_escape([None, -150, -120], 2) and techtest._cci_escape([-150, -120, -80], 2)
      and not techtest._cci_escape([-100, -120, -150], 2))
n0 = 60


def fake(cci, mdi, close):
    pad = n0 - len(close)
    return {"c": [100.0] * pad + close, "cci": [0.0] * pad + cci, "mdi": [20.0] * pad + mdi,
            "n": n0, "date": [f"d{i:02d}" for i in range(n0)]}


orig_entry = techtest.entry
try:
    techtest.entry = lambda ind, i, v: i == n0 - 10           # 50번째 봉에서 한 번만 매수
    # 매수 50 → 54 대기(CCI 120 · −DI 8) → 56 CCI 90 · −DI 상승 → 매도
    ind = fake([0, 0, 0, 0, 120, 110, 90, 0, 0, 0], [20, 20, 20, 20, 8, 7, 9, 9, 9, 9],
               [100, 101, 102, 103, 110, 111, 112, 112, 112, 112])
    tr = techtest.trades(ind, "A")
    check("매도 신호 — 대기 뒤 CCI +100 아래 · −DI 상승", len(tr) == 1 and tr[0]["why"] == "매도 신호"
          and tr[0]["p0"] == 100 and tr[0]["p1"] == 112 and tr[0]["i1"] == n0 - 4, str(tr))
    ind = fake([0] * 10, [20] * 10, [100, 100, 100, 100, 95, 91, 90, 90, 90, 90])
    tr = techtest.trades(ind, "A")
    check("손절 −8% (종가)", tr and tr[0]["why"] == "손절 −8%" and tr[0]["p1"] == 91, str(tr))
    techtest.entry = lambda ind, i, v: i == n0 - 30           # 30번째 봉 매수 · 내내 CCI 120 · −DI 13
    ind = fake([120.0] * 30, [13.0] * 30, [100.0] * 30)
    check("대기 −DI 15 변형은 13 에서 대기, 기본(10)은 20봉 뒤 정리",
          techtest.trades(ind, "A")[0]["why"] == "대기 못 감 (20봉)"
          and techtest.trades(ind, "A15")[0]["why"] == "보유 중")
finally:
    techtest.entry = orig_entry

import random  # noqa: E402

rnd = random.Random(3)


def bars(n=200):
    c = [100.0]
    for _ in range(n - 1):
        c.append(c[-1] * (1 + rnd.gauss(0, 0.02)))
    return {"high": [x * 1.01 for x in c], "low": [x * 0.99 for x in c], "close": c,
            "volume": [rnd.randint(1000, 5000) for _ in c], "date": [f"d{i:03d}" for i in range(n)]}


res = techtest.run({f"S{i}": bars() for i in range(20)}, {}, {"S1"})
check("A5 — 5봉 창 안에서 따로 맞아도 대기, 같은 날 규칙은 아님",
      techtest._armed([120, 50, 50], [20, 20, 8], 2, 10.0, 5)
      and not techtest._armed([120, 50, 50], [20, 20, 8], 2, 10.0, 1))
check("묶음 — 변형 9개(스토캐스틱 S · S_vol · SX 포함) · 오늘 신호 A/S/C · 기간",
      set(res["variants"]) == set(techtest.VARIANTS) and len(techtest.VARIANTS) == 9
      and set(res["signals"]) == {"A", "C", "S"} and res["window"]["to"] == "d199")
_si = {"sk": [50, 40, 25, 20, 22, 30, 35], "sd": [50, 45, 35, 25, 21, 24, 28]}
check("슬로우 스토캐스틱 확인 — 30 이하 뒤 %K 가 %D 위로", techtest._stoch_up(_si, 6)
      and not techtest._stoch_up({"sk": [50] * 7, "sd": [40] * 7}, 6))
check("C 는 허용 종목만", all(x["s"] == "S1" for x in res["variants"]["C"]["recent"]))
check("짧은 · 빈 일봉은 건너뜀", techtest.run({"X": {"close": [1, 2]}, "Y": {}})["n_syms"] == 0)
bh = ui.render_backtest(res, "kr")
check("화면 — 변형 카드 · 오늘 신호 · 최근 거래", "A · OBV (기본)" in bh and "오늘 매수 신호" in bh
      and ("최근 거래" in bh or res["variants"]["A"]["trades"] == 0))
check("빈 결과는 그리지 않음", ui.render_backtest({}, "kr") == "")

print("\n== 타이밍 꼬리표 단독 (techtest.timing, 11/13 저녁)")
_mis = _tot = _tr = 0
for _seed in range(6):
    _r = random.Random(100 + _seed)
    _c = [100.0]
    for _ in range(239):
        _c.append(max(1.0, _c[-1] * (1 + _r.gauss(0, 0.025) - (0.05 if _r.random() < 0.03 else 0))))
    _h = [x * 1.012 for x in _c]
    _l = [x * 0.988 for x in _c]
    _ind = techtest.indicators({"high": _h, "low": _l, "close": _c, "volume": [1] * 240})
    for _i in range(chart_signals.MIN_BARS - 1, 240):
        _live = chart_signals.is_os_entry(chart_signals.build_row("X", "", _h[:_i + 1], _l[:_i + 1],
                                                                  _c[:_i + 1]))
        _tot += 1
        _tr += _live
        _mis += _live != techtest.tag(_ind, _i)
check("꼬리표 = 화면 판정(build_row · is_os_entry)과 날마다 같음", _mis == 0 and _tr > 20,
      f"비교 {_tot}일 · 꼬리표 {_tr} · 불일치 {_mis}")
_tm = res["timing"]
check("결과 — 전체 · 품질 묶음 × 20 · 60봉, 칸 이름",
      set(_tm) == {"all", "qual"} and set(_tm["all"]) == {"20", "60"}
      and set(_tm["all"]["20"]) == {"n", "days", "win", "avg", "med", "base", "diff"})
check("품질 묶음은 허용 종목만 (S1 하나 → 사례 ≤ 전체)",
      _tm["qual"]["20"]["n"] <= _tm["all"]["20"]["n"])
check("허용 목록이 없으면 품질 묶음은 비움",
      techtest.timing({"Z": techtest.indicators(bars())}, None)["qual"]["20"]["n"] == 0)
_up = {"high": [100.0 + i for i in range(120)], "low": [99.0 + i for i in range(120)],
       "close": [99.5 + i for i in range(120)], "volume": [1] * 120}
check("계속 오르기만 하면 사례 없음 · 차이 없음",
      techtest.timing({"U": techtest.indicators(_up)})["all"]["20"]["n"] == 0)
_tc = ui.render_timing_card(_tm)
check("화면 — T 카드: 20 · 60봉 줄 · 아무 날 대비 · 품질 묶음 참고 줄",
      "T · 타이밍 꼬리표 단독" in _tc and "20봉 뒤" in _tc and "60봉 뒤" in _tc
      and "아무 날이나 샀을 때" in _tc and "품질 통과 · 보류 종목만" in _tc)
check("화면 — 결과 없으면 카드는 '다음 수집부터' (깨지지 않음)",
      "다음 수집" in ui.render_timing_card(None) and "다음 수집" in ui.render_timing_card({})
      and "사례 없음" in ui.render_timing_card({"all": {"20": {"n": 0}}, "qual": {}}))
check("전략 실험 화면에 T 카드가 들어감 (예전 파일도)", "T · 타이밍 꼬리표 단독" in bh
      and "다음 수집" in ui.render_backtest({"variants": res["variants"]}, "us"))
check("수집기 · 화면 연결", "build_backtest(out_dir" in col and "_render_backtest(market, use_demo)"
      in app_src and "backtest_tech" in config.UNIVERSE_URLS)

print("\n== 폰 글자 크기 · 글꼴 (11/13)")
import theme  # noqa: E402

_css = theme.build_css("kr")
check("글꼴 하나로 — 스트림릿 글 상자 · 캡션도 system-ui",
      '.stApp [data-testid="stMarkdownContainer"],\n  .stApp [data-testid="stCaptionContainer"] p,' in _css
      and '[data-testid="stHeadingWithActionElements"] * { font-family: system-ui' in _css)
check("글자 규칙이 표→카드 규칙보다 뒤 (덮어씀)", _css.index("⓪") > _css.index("table.dash-stk thead"))
check("폰 — 본문 15 · 설명 14 · 리포트 카드 제목 = 리포트 제목",
      ".dash-section-sub, .dash-section-count { font-size: var(--fs-2); }" in _css
      and "td.rt-title {\n      order: -1;" in _css)
ckh = ui.render_checklist([("pass", "가", "근거1"), ("unknown", "나", "근거2")], "추가 확인", "설명")
check("추가 확인 카드 — 항목 / 근거 두 줄 · 상태 글자 · 설명 줄",
      ckh.count('class="ck-top"') == 2 and "좋음" in ckh and "자료 부족" in ckh and 'class="ck-s"' in ckh)

print("\n== 11/17 저녁 — 깔때기 카드 · 차트 위치 · 전략 실험 요약 · 모의 매수 금액 · 줄바꿈")
import buffett as _bf17  # noqa: E402
_S = lambda t, v: _bf17.from_summary({"t": t, "n": t, "y": 10,  # noqa: E731
                                     "c": [[c.key, x, "", "", ""] for c, x in zip(_bf17.CRITERIA, v)]})
_q1 = _S("000001", ["pass"] * 7 + ["unknown", "fail"])
_q2 = _S("000002", ["pass"] * 9)
_light = {"g": 0.02, "h": 0.10, "hi": 0.03, "sp": 7}
_heavy = {"g": 0.30, "h": 0.05, "hi": 0.35, "sp": 7}
_fc = ui.render_funnel_cards([_q1, _q2], _bf17.CRITERIA,
                             rows={"000001": {"p": _light, "f": {"n": 1.0, "c90": 0.03, "c30": 0.01}},
                                   "000002": {"p": _heavy, "f": {"n": 1.0, "c90": -0.08}}},
                             gr={"000001": {}, "000002": {"td": 1}}, held={"000002"})
check("깔때기 카드 — 카드 2장 · 순위 · 관문 결과(후보 / 빠짐 · 이유 전부)",
      _fc.count('fn-card"') == 2 and '<span class="pk-n">2</span>' in _fc
      and ">후보<" in _fc and "빠짐 · 가격 높음 · EPS 하향 · 실적 추세 악화" in _fc)
check("깔때기 카드 — 등 3개(품질 n/9 · 가격 낮음/높음 · EPS 상향/하향) · 기준 칩 ✗ · ? 표시",
      ">7/9<" in _fc and ">낮음<" in _fc and ">높음<" in _fc and ">상향<" in _fc and ">하향<" in _fc
      and _fc.count('class="f"') == 1 and _fc.count('class="u"') == 1 and "★ 관심" in _fc
      and "요구 연 2.0%" in _fc and "30일 +1.0%" in _fc)
check("깔때기 카드 — 파일이 없으면 관문 결과를 적지 않음 · 빈 입력은 빈 글",
      "fn-st" not in ui.render_funnel_cards([_q1], _bf17.CRITERIA)
      and ui.render_funnel_cards([], _bf17.CRITERIA) == "")
check("깔때기 관문 결과 = integrate 관문 함수와 같음",
      ui.funnel_gate_status({"p": _light, "f": {"c90": 0.0}}, {})[1] == "ok"
      and ui.funnel_gate_status(None, None)[1] == "ok"
      and ui.funnel_gate_status({"p": _heavy}, {})[1] == "out")
check("앱 — 한 · 미 깔때기 목록이 카드로 (표는 보류 · 미달 접는 칸에만)",
      app_src.count("ui.render_funnel_cards(") == 4
      and "ui.render_screen_table(\n                held_back[:60]" in app_src)
import chart_signals as _cs17  # noqa: E402
_r1 = _cs17.ChartRow(ticker="A1", name="가", bars=200, price=95.0, ma20=100.0, ma60=90.0,
                     ma120=110.0, states={"cci": "과매도 진입"}, sides={"cci": "os"})
_cp = ui.render_chart_position([("후보 · 안정형", [(_r1, "가", "A1", ["타이밍"])]),
                                ("내 종목", [(None, "나", "B1", ["보유"])]), ("빈 묶음", [])])
check("차트 위치 — 쪽 · 20일선 대비 · 60/120일선 · 상태 · 진입 · 계산 없음 · 빈 묶음은 안 그림",
      "과매도" in _cp and "20일선 대비 -5.0%" in _cp and "60일선 위" in _cp and "120일선 아래" in _cp
      and "CCI 과매도 진입" in _cp and "과매도 진입</span>" in _cp and "차트 계산 없음" in _cp
      and "빈 묶음" not in _cp and "과매도 쪽 1 · 과매수 쪽 0 · 과매도 진입 1" in _cp)
check("차트 조건 화면 — 보기 둘(위치 기본 · 전체 목록). 전략 백테스트는 실험 화면으로 (11/19)",
      '"pos": "후보 · 내 종목 위치"' in app_src
      and '_view_pick(views, f"chart_view2_{market}", "pos")' in app_src
      and "_render_chart_position(market, use_demo)" in app_src
      and "_render_backtest" not in app_src.split("def render_timing_tab(")[1].split("\ndef ")[0])
_bt = {"variants": {"A": {"trades": 400, "excess": -0.02, "avg": -0.02},
                    "S_vol": {"trades": 103, "excess": 0.01, "avg": 0.042},
                    "S": {"trades": 280, "excess": -0.014, "avg": -0.019}}}
check("전략 실험 요약 — 나은 변형 수 · 가장 나은 것 · 순서",
      ui.backtest_rank(_bt) == ["S_vol", "S", "A"]
      and "단순 보유보다 나은 변형 1 / 3" in ui.render_backtest_summary(_bt)
      and "거래 수가 적어 우연일 수 있음" in ui.render_backtest_summary(_bt)
      and ui.render_backtest_summary({}) == "")
check("전략 실험 — 위 2개 카드 + 나머지 접는 칸",
      "keys=ranked[:2]" in app_src and "나머지 변형" in app_src and "extras=False" in app_src)
_pf17 = {"pos": [
    {"m": "kr", "track": "stable", "t": "A", "n": "가", "d0": "2026-11-13 16:44", "p0": 10000.0,
     "p": 11000.0, "state": "hold"},
    {"m": "kr", "track": "stable", "t": "B", "n": "나", "d0": "2026-11-13 16:44", "p0": 20000.0,
     "p": 20000.0, "p1": 18000.0, "d1": "2026-11-16 06:51", "state": "sold", "why": "x"}]}
_sh = paper.shares(_pf17, "kr", "stable")
check("모의 매수 주수 — 1,000만원을 둘로 나눠 소수 주 · 계좌 가치와 같은 계산",
      abs(_sh[0] - 500.0) < 1e-9 and abs(_sh[1] - 250.0) < 1e-9
      and abs(paper.nav(_pf17, "kr", "stable") - (50 * 1.1 + 50 * 0.9)) < 1e-9
      and abs(paper.ledger(_pf17, "kr", "stable")[0] - 45.0) < 1e-9)
_rp17 = ui.render_paper(_pf17, "kr")
check("모의 매수 화면 — 몇 주 × 가격 = 금액 → 매도/지금 금액 · 손익 · 실험 금액 줄",
      "500.00주</b> × 10,000원 = 5,000,000원" in _rp17 and "지금 11,000원 = <b>5,500,000원</b>" in _rp17
      and "매도 18,000원 = <b>4,500,000원</b>" in _rp17 and "손익 +500,000원" in _rp17
      and "손익 −500,000원" in _rp17 and "실험 금액 <b>10,000,000원</b>" in _rp17
      and "그중 판 돈 현금 4,500,000원" in _rp17)
# 빈자리 채우기 (11/17 저녁 사용자 승인)
import copy as _cp17  # noqa: E402
_pf18 = _cp17.deepcopy(_pf17)
_nav_b = paper.nav(_pf18, "kr", "stable")
_bp = {("kr", "A"): 11000.0, ("kr", "B"): 18000.0, ("kr", "C"): 5000.0, ("kr", "D"): 7000.0}
_got = paper.refill(_pf18, "2026-11-18 06:51", "kr", "stable",
                    [("A", "가", {}), ("C", "다", {"quality": "g"}), ("D", "라", {})], 2, _bp, {"kr": 80.0})
check("빈자리 채움 — 지금 든 종목(A)은 건너뛰고 빈자리 수(1)만큼 위에서부터(C) · 판 돈 전부",
      _got == ["C"] and _pf18["pos"][-1]["r"] == 1 and _pf18["pos"][-1]["p0"] == 5000.0
      and paper.ledger(_pf18, "kr", "stable")[0] < 1e-9
      and abs(paper.shares(_pf18, "kr", "stable")[2] - 900.0) < 1e-6
      and abs(paper.nav(_pf18, "kr", "stable") - _nav_b) < 1e-9
      and "빈자리 채움" in _pf18["events"][-1][5], str(_got))
check("빈자리 채움 — 다 차 있으면 · 판 돈이 없으면 · 묶음이 없으면 안 삼",
      paper.refill(_pf18, "d", "kr", "stable", [("D", "라", {})], 2, _bp, {}) == []
      and paper.refill({"pos": [{"m": "kr", "track": "stable", "t": "A", "n": "가", "d0": "d",
                                 "p0": 1.0, "p": 1.0, "state": "hold"}], "events": []},
                       "d2", "kr", "stable", [("D", "라", {})], 2, _bp, {}) == []
      and paper.refill(_pf18, "d", "us", "stable", [("D", "라", {})], 2, _bp, {}) == [])
_pf19 = _cp17.deepcopy(_pf17)
check("빈자리 채움 — 예전에 판 종목(B)도 다시 후보면 살 수 있음",
      paper.refill(_pf19, "2026-11-18 06:51", "kr", "stable", [("B", "나", {})], 2, _bp, {}) == ["B"])
_rp18 = ui.render_paper(_pf18, "kr")
check("빈자리 채움 — 화면 '빈자리 채움 (MM-DD)' · 수집기가 판정 뒤 refill · 규칙 상자",
      "빈자리 채움 (11-18)" in _rp18
      and "paper.refill(pf, day, m, track, _ranked(), n, prices, bench)" in
      pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
      and "<b>빈자리</b>" in app_src)
# 11/17 저녁 — 판 종목의 멈춘 지수(b == b0) 다시 채우기 · 빈자리 매수 기록
_pf20 = {"pos": [
    {"m": "kr", "track": "stable", "t": "S1", "n": "판1", "d0": "2026-11-13 16:44", "p0": 1.0,
     "p1": 1.0, "d1": "2026-11-17 06:51", "state": "sold", "b0": 100.0, "b": 100.0},
    {"m": "kr", "track": "stable", "t": "S2", "n": "판2", "d0": "2026-11-13 16:44", "p0": 1.0,
     "p1": 1.0, "d1": "2026-11-17 15:43", "state": "sold", "b0": 100.0, "b": 95.0},
    {"m": "kr", "track": "stable", "t": "H1", "n": "보유", "d0": "2026-11-13 16:44", "p0": 1.0,
     "p": 1.0, "state": "hold", "b0": 100.0, "b": 93.0}], "events": []}
paper.fill_bench(_pf20, "kr", ["2026-11-13", "2026-11-16", "2026-11-17"], [100.0, 97.0, 94.0])
_pf20b = {"pos": [{"m": "kr", "track": "stable", "t": "S0", "d0": "2026-11-13 16:44", "p0": 1.0,
                   "p1": 1.0, "d1": "2026-11-16 06:51", "state": "sold", "b0": 100.0, "b": 100.0}]}
paper.fill_bench(_pf20b, "kr", ["2026-11-13", "2026-11-16"], [100.0, 97.0])
check("판 종목의 멈춘 지수(b == b0)를 판 날 종가 지수로 — 이미 맞는 값 · 보유 종목 · 같은 종가 날짜에 사고판 종목(월 06:51 = 금 종가)은 안 건드림",
      _pf20["pos"][0]["b"] == 97.0 and _pf20["pos"][1]["b"] == 95.0 and _pf20["pos"][2]["b"] == 93.0
      and abs(paper.bench_ret(_pf20["pos"][0]) + 0.03) < 1e-9
      and _pf20b["pos"][0]["b"] == 100.0, str([p["b"] for p in _pf20["pos"]]))
_pf21 = _cp17.deepcopy(_pf18)
_pf21["events"].insert(0, ["2026-11-13 16:44", "kr", "stable", "A", "buy", "매수 10,000.00 — 등 품질 충족"])
# 12/04 — 기록을 거래 장부(매수 · 매도 전부) / 논거 변경점(등 변화)으로 나눔. 전에는 한 목록의 최근 10줄
# ("빈자리 채움 매수는 보이고 첫 매수는 안 보임") — 이제 매수는 전부 거래 장부에, 변경점에는 매수 · 매도 없음
_h21 = ui.render_paper(_pf21, "kr")
_lg21 = _h21.split('class="pp-lg"')[-1]
_tr21 = ui.paper_trades(_pf21, "kr")
check("거래 장부 — 첫 매수 · 빈자리 채움 매수 · 매도가 전부 있고 최신이 위, 주수 · 금액은 계좌 장부와 같음",
      "<b>거래 장부</b>" in _lg21 and [r["kind"] for r in _tr21].count("buy") == len(
          [p for p in _pf21["pos"] if p["m"] == "kr"])
      and any(r["kind"] == "sell" for r in _tr21)
      and [r["when"] for r in _tr21] == sorted((r["when"] for r in _tr21), reverse=True)
      and any(r["t"] == "C" and r["kind"] == "buy" and r["tag"] == "빈자리 채움"
              and abs(r["q"] - 900.0) < 1e-6 for r in _tr21)
      and "900.00주" in _lg21 and "빈자리 채움" in _lg21 and "수집기 계산" in _lg21,
      str([(r["when"][5:], r["kind"], r["t"]) for r in _tr21]))
check("등이 바뀐 기록이 없으면(매수 기록뿐) 논거 변경점 칸은 안 그림 — 매수는 거래 장부에",
      'class="pp-ev"' not in _h21 and 'class="pp-lg-k buy">매수' in _lg21)
_pf25 = {"pos": [
    {"m": "kr", "track": "stable", "t": "A", "n": "가", "d0": "2026-11-13 16:44", "p0": 10000.0, "p": 11000.0,
     "state": "hold", "l": {}, "b0": 100.0, "b": 100.0},
    {"m": "kr", "track": "stable", "t": "B", "n": "나", "d0": "2026-11-13 16:44", "p0": 20000.0, "p": 18000.0,
     "p1": 18000.0, "d1": "2026-12-04 06:43", "state": "sold", "why": "선행 EPS 90일 하향", "b0": 100.0, "b": 99.0},
    {"m": "kr", "track": "stable", "t": "C", "n": "다", "d0": "2026-12-04 06:43", "p0": 5000.0, "p": 5000.0,
     "state": "hold", "l": {}, "r": 1, "b0": 99.0, "b": 99.0},
    {"m": "kr", "track": "growth", "t": "V", "n": "뺀것", "d0": "2026-11-13 16:44", "p0": 100.0, "p": 110.0,
     "p1": 110.0, "d1": "2026-11-14 09:28", "state": "void", "why": "성장형 문턱 변경", "b0": 100.0, "b": 100.0},
    {"m": "kr", "track": "growth", "t": "G", "n": "성장", "d0": "2026-11-14 09:28", "p0": 50.0, "p": 55.0,
     "state": "hold", "l": {}, "b0": 100.0, "b": 100.0},
    {"m": "us", "track": "stable", "t": "U", "n": "미국", "d0": "2026-11-13 16:44", "p0": 1.0, "p": 1.0,
     "state": "hold", "l": {}}],
    "events": [["2026-11-20 06:43", "kr", "stable", "A", "change", "타이밍 켜짐"],
               ["2026-11-21 06:43", "kr", "stable", "A", "change", "타이밍 꺼짐"],
               ["2026-11-22 06:43", "kr", "stable", "A", "change", "가격 충족→보통 · 타이밍 켜짐"],
               ["2026-11-23 06:43", "kr", "stable", "B", "change", "선행 EPS 충족→보통"],
               ["2026-11-24 06:43", "us", "stable", "U", "change", "타이밍 켜짐"],
               ["2026-12-04 06:43", "kr", "stable", "B", "sell", "매도 18,000.00 (-10.0%) — 근거 깨짐"],
               ["2026-12-04 06:43", "kr", "stable", "C", "buy", "빈자리 채움 매수 5,000.00 — 판 돈으로"]]}
_tr25 = ui.paper_trades(_pf25, "kr")
check("거래 장부 — 같은 회차는 매수가 매도 위(판 돈으로 삼) · 규칙 변경으로 뺀 종목은 '뺌' · 다른 시장 제외",
      [(r["kind"], r["t"]) for r in _tr25][:2] == [("buy", "C"), ("sell", "B")]
      and ("void", "V") in [(r["kind"], r["t"]) for r in _tr25] and all(r["t"] != "U" for r in _tr25)
      and len(_tr25) == 7, str([(r["kind"], r["t"]) for r in _tr25]))
_h25 = ui.render_paper(_pf25, "kr")
_lg25, _ev25 = _h25.split('class="pp-lg"')[-1].split('class="pp-ev"')[0], _h25.split('class="pp-ev"')[-1]
check("논거 변경점 — 매수 · 매도 줄은 없음(거래 장부로) · 제목에 안내",
      "<b>논거 변경점</b>" in _ev25 and "빈자리 채움 매수" not in _ev25 and "매도 18,000.00" not in _ev25
      and "매수 · 매도는 위 거래 장부" in _ev25)
check("거래 장부 — 매도 줄에 수익률 · 손익 · 이유('근거 깨짐: …' · 뺀 것은 이유 그대로), 머리에 매수 5 · 매도 1 · 뺌 1",
      "매수 5 · 매도 1 · 규칙 변경으로 뺌 1" in _lg25 and "-10.0%" in _lg25
      and "근거 깨짐: 선행 EPS 90일 하향" in _lg25 and "· 성장형 문턱 변경" in _lg25
      and "근거 깨짐: 성장형" not in _lg25
      and "(손익 −" in _lg25 and 'pp-lg-k void">뺌' in _lg25 and "이전 거래" not in _lg25)
check("논거 변경점 — 타이밍만 바뀐 줄(2건)은 접는 칸, 다른 등이 섞인 줄 · EPS 줄은 그대로 보임",
      ui.paper_timing_only(_pf25["events"][0]) and not ui.paper_timing_only(_pf25["events"][2])
      and not ui.paper_timing_only(_pf25["events"][5])
      and "타이밍 켜짐 · 꺼짐 2건" in _ev25 and "(최근 2 / 2)" in _ev25
      and _ev25.index("가격 충족→보통 · 타이밍 켜짐") < _ev25.index("<details")
      and _ev25.index("<details") < _ev25.index("타이밍 꺼짐</li>"))
_pf26 = _cp17.deepcopy(_pf25)
_pf26["pos"] += [{"m": "kr", "track": "stable", "t": f"S{i}", "n": f"판{i}", "d0": "2026-11-13 16:44",
                  "p0": 100.0, "p": 100.0, "p1": 100.0, "d1": f"2026-11-{15 + i} 06:43", "state": "sold",
                  "why": "x", "b0": 100.0, "b": 100.0} for i in range(4)]
_pf26["events"] = []
_h26 = ui.render_paper(_pf26, "kr")
check("거래 장부 — 8줄 넘으면 나머지는 '이전 거래 n건' 접는 칸(지우지 않음) · 변경 기록이 없으면 그 칸은 안 그림",
      f"이전 거래 {len(ui.paper_trades(_pf26, 'kr')) - ui.PAPER_LEDGER_OPEN}건" in _h26
      and _h26.count('class="pp-lg-row"') == len(ui.paper_trades(_pf26, "kr")) and 'class="pp-ev"' not in _h26)
check("거래 장부 CSS · 빈 실험은 그대로 안 그림",
      ".pp-lg-row" in _css_all and ".pp-lg-k" in _css_all and ui.render_paper({"pos": []}, "kr") == ""
      and ui.render_paper(_pf25, "us").count('class="pp-lg-row"') == 1)
# 11/17 저녁 — 사고팔 가격 = 그 회차 종가 날짜의 일봉 종가
_tp = {("kr", "A"): 20800.0, ("kr", "B"): 100.0, ("kr", "C"): 50.0, ("us", "BRK.B"): 400.0}
_tb = {"A": {"date": ["2026-11-12", "2026-11-13"], "close": [20500.0, 20750.0]},
       "B": {"date": ["2026-11-12"], "close": [99.0]}}
_n_tp = paper.trade_prices(_tp, _tb, "kr", "2026-11-13 16:44")
_tpu = {("us", "BRK.B"): 400.0}
paper.trade_prices(_tpu, {"BRK-B": {"date": ["2026-11-12 00:00:00"], "close": [410.0]}}, "us", "2026-11-13 16:44")
check("사고팔 가격 — 종가 날짜 일봉이 정확히 있으면 그 종가 · 없으면(늦은 일봉 · 일봉 없음) 예전 가격 · 미국 표기",
      _n_tp == 1 and _tp[("kr", "A")] == 20750.0 and _tp[("kr", "B")] == 100.0
      and _tp[("kr", "C")] == 50.0 and _tp[("us", "BRK.B")] == 400.0 and _tpu[("us", "BRK.B")] == 410.0,
      str(_tp))
check("수집기 — 판정 · 매수 전에 가격을 일봉 종가로 · 로그 px_bars",
      "paper.trade_prices(prices, (bars or {}).get(m), m, day)" in
      pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
      and pathlib.Path("tools/collect.py").read_text(encoding="utf-8").index("paper.trade_prices(")
      < pathlib.Path("tools/collect.py").read_text(encoding="utf-8").index("paper.step(pf, day, judged, prices, bench)"))
check("모의 매수 규칙 상자 — 무엇을(후보 상위 그대로) · 얼마나(금액)",
      "<b>무엇을</b>" in app_src and "<b>얼마나</b>" in app_src and "paper.CAPITAL" in app_src)
check("설명 문구 — 한글을 낱말 중간에서 자르지 않고 넓은 화면에서 64em 까지",
      "word-break: keep-all; overflow-wrap: anywhere;" in _css.split(".dash-footnote {")[1].split("}")[0]
      and "max-width: 64em;" in _css.split(".dash-footnote {")[1].split("}")[0])

# 12/03 — 대상 목록(유니버스)에서 빠진 보유 종목은 그 회차 종가로 팜 (사용자 "종가로 팔고 살 종목 없으면 매수 안 함")
_mem = [f"M{i:03d}" for i in range(150)] + ["A", "BRK-B"]
_pf22 = {"pos": [
    {"m": "kr", "track": "stable", "t": "A", "n": "가", "d0": "2026-11-13 16:44", "p0": 10000.0,
     "p": 11000.0, "state": "hold", "l": {}, "b0": 100.0, "b": 100.0},
    {"m": "kr", "track": "stable", "t": "G", "n": "빠짐", "d0": "2026-11-20 07:14", "p0": 10890.0,
     "p": 10800.0, "state": "hold", "l": {}, "na": 1, "r": 1, "b0": 100.0, "b": 101.0},
    {"m": "kr", "track": "stable", "t": "S", "n": "판것", "d0": "2026-11-13 16:44", "p0": 1.0,
     "p1": 1.0, "d1": "2026-11-16 06:51", "state": "sold"},
    {"m": "us", "track": "stable", "t": "BRK.B", "n": "버크셔", "d0": "d", "p0": 1.0, "p": 1.0,
     "state": "hold", "l": {}}], "events": []}
check("이탈 — 목록에 없는 보유 종목만(판 종목 · 다른 시장 제외) · 미국 표기 BRK.B = BRK-B",
      paper.gone(_pf22, "kr", _mem) == ["G"] and paper.gone(_pf22, "us", _mem) == [])
_pf22x = {"pos": [{"m": "kr", "track": "stable", "t": f"X{i}", "state": "hold"} for i in range(5)]}
check("이탈 — 목록이 너무 작거나(못 받은 회차) 보유의 절반 넘게 한꺼번에 빠지면 판정 안 함",
      paper.gone(_pf22, "kr", ["A"]) == [] and paper.gone(_pf22, "kr", []) == []
      and paper.gone(_pf22x, "kr", _mem) == []
      and paper.gone(_pf22x, "kr", _mem + ["X0", "X1", "X2"]) == ["X3", "X4"])
_gh = {"date": ["2026-12-01", "2026-12-02", "2026-12-03"], "close": [10700.0, 10800.0, 10650.0]}
check("이탈 — 팔 가격 = 그 회차 종가 날짜 이하 마지막 일봉 종가(장 전 회차는 전날 · 일봉 없으면 None)",
      paper.gone_close(_gh, "2026-12-04 06:43", "kr") == (10650.0, "2026-12-03")
      and paper.gone_close(_gh, "2026-12-03 15:52", "kr") == (10650.0, "2026-12-03")
      and paper.gone_close(_gh, "2026-12-03 09:00", "kr") == (10800.0, "2026-12-02")
      and paper.gone_close(_gh, "2026-11-30 16:00", "kr") is None
      and paper.gone_close(None, "2026-12-04 06:43", "kr") is None
      and paper.gone_close({"date": [], "close": []}, "2026-12-04 06:43", "kr") is None)
_pf23 = _cp17.deepcopy(_pf22)
_sg = paper.sell_gone(_pf23, "2026-12-04 06:43", "kr", {"G": (10650.0, "2026-12-03")}, {"kr": 105.0})
_g = _pf23["pos"][1]
check("이탈 — 그 종가로 팔고(판정 불가 풀림 · 지수 갱신 · 기록 '매도 … 대상 목록에서 빠짐 · 12-03 종가') 다른 종목은 그대로",
      _sg == ["G"] and _g["state"] == "sold" and _g["p1"] == 10650.0 and _g["d1"] == "2026-12-04 06:43"
      and "na" not in _g and _g["b"] == 105.0 and _g["why"] == paper.GONE_WHY
      and _pf23["events"][-1][4] == "sell" and "12-03 종가" in _pf23["events"][-1][5]
      and "(-2.2%)" in _pf23["events"][-1][5]
      and _pf23["pos"][0]["state"] == "hold" and _pf23["pos"][2]["d1"] == "2026-11-16 06:51",
      str(_pf23["events"][-1]))
_pf24 = _cp17.deepcopy(_pf22)
check("이탈 — 일봉을 못 받아 가격이 없으면 팔지 않음(다음 회차에 다시)",
      paper.sell_gone(_pf24, "2026-12-04 06:43", "kr", {}, {}) == [] and _pf24["pos"][1]["state"] == "hold"
      and _pf24["pos"][1].get("na") == 1 and not _pf24["events"])
_bp23 = {("kr", "A"): 11000.0, ("kr", "N"): 5000.0}
_cash23 = paper.ledger(_pf23, "kr", "stable")[0]
_nav23 = paper.nav(_pf23, "kr", "stable")
check("이탈 뒤 빈자리 — 살 후보가 없으면(전부 보유 중 · 후보 없음) 사지 않고 현금 그대로",
      _cash23 > 0 and paper.refill(_pf23, "2026-12-04 06:43", "kr", "stable", [("A", "가", {})], 5, _bp23, {}) == []
      and paper.refill(_pf23, "2026-12-04 06:43", "kr", "stable", [], 5, _bp23, {}) == []
      and abs(paper.ledger(_pf23, "kr", "stable")[0] - _cash23) < 1e-9)
check("이탈 뒤 빈자리 — 후보가 있으면 판 돈으로 그 회차에 채움 · 계좌 가치 그대로",
      paper.refill(_pf23, "2026-12-04 06:43", "kr", "stable", [("A", "가", {}), ("N", "새", {})], 3, _bp23, {}) == ["N"]
      and abs(paper.nav(_pf23, "kr", "stable") - _nav23) < 1e-9)
_col = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집기 — 이탈 매도는 판정(step) · 빈자리 채우기 앞 · 규칙 상자 · 화면 '매도 MM-DD — 대상 목록…'",
      _col.index("paper.sell_gone(pf, day, m, px, bench)") < _col.index("paper.step(pf, day, judged, prices, bench)")
      < _col.index("paper.refill(pf, day, m, track, _ranked(), n, prices, bench)")
      and "<b>매도(대상 목록 이탈)</b>" in app_src
      and "매도 12-04 — 대상 목록(유니버스)에서 빠짐" in ui.render_paper(_pf23, "kr"))

print("\n" + "=" * 54)
if FAILURES:
    print(f"실패 {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("전부 통과")
