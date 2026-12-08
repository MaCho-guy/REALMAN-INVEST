"""
후보 성과 검증 테스트 (12/08, picks_eval.py).

    python tests/picks_eval_test.py

  1. 그날 기록 → 묶음 (후보 · 3/3 · 관문에서 빠짐 이유별 · 보류 · 미달 표본 · 성장형) · 예전 줄
  2. 출발일 — 기록 시각의 종가 날짜, 주말 · 장 전 기록은 같은 종가 날짜로 묶어 마지막 것만
  3. 수익률 · 시장 대비 — 손으로 계산한 값과 같음 · 출발일을 똑같은 비중으로 평균
  4. 아직 안 끝난 기간은 '남은 거래일' · 일봉 없는 종목은 빼고 셈 · 미국 BRK.B ↔ BRK-B
  5. 수집기 단계 · 화면 카드 · 실험 화면 보기
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
sys.path.insert(0, "tools")

import components as ui  # noqa: E402
import picks_eval as pe  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


def ts(stamp: str) -> float:
    import datetime as dt
    return dt.datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(
        tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp()


print("=== 1. 그날 기록 → 묶음 ===")
SNAP = {"s": [["A", 3, 0, 1.0], ["B", 2, 1, 1.0], ["C", 3, 0, 1.0]],
        "g": [["G1", 3, 0, 1.0, 0.8]],
        "x": {"p": ["P1"], "pe": ["PE"], "e": ["E1"], "et": ["ET"]},
        "gx": {"e": ["GX"]}, "qh": ["H1"], "qs": ["Q1", "Q2"], "gn": ["N1"]}
mem = pe._members(SNAP)
check("후보 · 3/3 · 성장형", mem["s"] == ["A", "B", "C"] and mem["s3"] == ["A", "C"] and mem["g"] == ["G1"])
check("관문에서 빠짐 — 전부 · 이유별(한 종목이 여러 이유에)",
      mem["x"] == ["E1", "ET", "P1", "PE"] and mem["x_p"] == ["P1", "PE"]
      and mem["x_e"] == ["E1", "ET", "PE"] and mem["x_t"] == ["ET"], str(mem))
check("보류 · 미달 표본 · 성장 문턱 −1 · 성장형 빠짐",
      mem["qh"] == ["H1"] and mem["qs"] == ["Q1", "Q2"] and mem["gn"] == ["N1"] and mem["gx"] == ["GX"])
old = pe._members({"s": [["A", 3, 0, 1.0]], "g": []})
check("예전 줄(11/13 — 비교군 없음)도 읽힘", old["s"] == ["A"] and old["x"] == [] and old["qs"] == [])

print("\n=== 2. 출발일 ===")
HIST = {"days": [
    {"d": "2026-11-13", "t": ts("2026-11-13 16:44"), "kr": SNAP, "us": SNAP},     # 한국 금 종가 · 미국 목 종가
    {"d": "2026-11-15", "t": ts("2026-11-15 10:35"), "kr": {**SNAP, "s": [["A", 3, 0, 1.0]]}},  # 일 — 한국 금 종가
    {"d": "2026-11-16", "t": ts("2026-11-16 06:51"), "kr": {**SNAP, "s": [["C", 3, 0, 1.0]]},   # 월 장 전 — 금 종가
     "us": SNAP},                                                                    # 미국 금 종가
    {"d": "2026-11-17", "t": ts("2026-11-17 15:52"), "kr": SNAP},                  # 화 장 뒤 — 화 종가
]}
sk = pe.starts(HIST, "kr")
check("한국 — 금 · 일 · 월 아침 기록은 같은 종가 날짜(11/13) → 마지막(월 06:51) 하나 · 화 15:52 는 그날",
      [d for d, _ in sk] == ["2026-11-13", "2026-11-17"] and [r[0] for r in sk[0][1]["s"]] == ["C"],
      str([(d, [r[0] for r in s["s"]]) for d, s in sk]))
su = pe.starts(HIST, "us")
check("미국 — 06:00 KST 기준 (금 16:44 → 목 · 월 06:51 → 금)", [d for d, _ in su] == ["2026-11-12", "2026-11-13"])

print("\n=== 3. 수익률 · 시장 대비 (손 계산) ===")
DATES = ["2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]
BENCH = {"date": DATES, "close": [100, 100, 101, 102, 103, 104, 110]}
# 한국 출발일 11/13(인덱스 1) · 11/17(인덱스 3). H=2 → 11/13→11/17 · 11/17→11/19
BARS = {"A": {"date": DATES, "close": [10, 10, 11, 12, 12, 12, 12]},          # 11/13→17 +20% · 17→19 0%
        "C": {"date": DATES, "close": [20, 20, 20, 20, 21, 22, 22]},          # 11/13→17 0% · 17→19 +10%
        "B": {"date": DATES, "close": [5, 5, 5, 5, 5, 5, 5]},
        "P1": {"date": DATES, "close": [1, 1, 1, 1, 1, 1, 1]}}
H2 = {"days": [HIST["days"][2], {"d": "2026-11-17", "t": ts("2026-11-17 15:52"), "kr": SNAP}]}
r = pe.evaluate(H2, "kr", BARS, BENCH, horizons=(2, 5))
g2 = r["h"]["2"]["g"]
# 출발 11/13: 후보 = [C] → +0% , 시장 100→102 +2% → 대비 −2%
# 출발 11/17: 후보 = [A, B, C] → (0 + 0 + 10)/3 = +3.333% , 시장 102→104 +1.961% → 대비 +1.373%
exp_ret = (0.0 + 10 / 3 / 100) / 2
exp_exc = ((0.0 - 0.02) + (10 / 3 / 100 - (104 / 102 - 1))) / 2
check("후보 평균 수익률 · 시장 대비 = 출발일마다 종목 평균 → 출발일 평균",
      abs(g2["s"]["ret"] - round(exp_ret, 5)) < 1e-6 and abs(g2["s"]["exc"] - round(exp_exc, 5)) < 1e-6,
      f"{g2['s']} 기대 ret {exp_ret:.5f} exc {exp_exc:.5f}")
check("표본 — 출발일 2 · 관찰 4 · 종목 3 · 이긴 비율 = 시장보다 나은 관찰 / 관찰(C 11/17 만 → 1/4)",
      g2["s"]["days"] == 2 and g2["s"]["obs"] == 4 and g2["s"]["tickers"] == 3 and g2["s"]["hit"] == 0.25,
      str(g2["s"]))
check("시장 평균 = 출발일 평균 (+2% · +1.96%)", abs(r["h"]["2"]["mkt"] - round((0.02 + 104 / 102 - 1) / 2, 5)) < 1e-6)
check("일봉 없는 종목은 빼고 셈 (E1 · ET · PE 등)", g2["x"]["miss"] > 0 and g2["x"]["tickers"] == 1
      and g2["x"]["obs"] == 2, str(g2["x"]))

print("\n=== 4. 끝나지 않은 기간 · 미국 표기 ===")
v5 = r["h"]["5"]
# 첫 출발 11/13 = 인덱스 1, 마지막 봉 인덱스 6 → 5거래일 뒤는 인덱스 6 (있음) / 둘째 출발 인덱스 3 은 아직
check("5거래일 — 첫 출발일만 끝남", v5["mature"] == 1 and v5["need"] == 0)
r9 = pe.evaluate(H2, "kr", BARS, BENCH, horizons=(9,))
check("9거래일 — 끝난 출발일 없음 → 첫 결과까지 남은 거래일(1 + 9 − 6 = 4) · 묶음 없음",
      r9["h"]["9"]["mature"] == 0 and r9["h"]["9"]["need"] == 4 and r9["h"]["9"]["g"] == {}, str(r9["h"]["9"]))
US = {"days": [{"d": "2026-11-14", "t": ts("2026-11-14 09:28"), "us": {"s": [["BRK.B", 3, 0, 1.0]], "g": []}}]}
ru = pe.evaluate(US, "us", {"BRK-B": {"date": DATES, "close": [1, 2, 2, 3, 3, 3, 3]}}, BENCH, horizons=(2,))
check("미국 BRK.B(기록) ↔ BRK-B(일봉) · 출발 11/13 → 11/17 +50%",
      ru["h"]["2"]["g"]["s"]["ret"] == 0.5 and ru["h"]["2"]["g"]["s"]["miss"] == 0, str(ru["h"]["2"]))
check("지수 일봉이 없으면 건너뜀(깨지지 않음)", pe.evaluate(US, "us", {}, None)["skipped"] == "지수 일봉 없음")
gap = {"date": ["2026-11-01", "2026-11-20"], "close": [1, 2]}
check("목표 날짜에서 7일 넘게 떨어진 봉은 없음으로 (거래 정지)", pe._at_or_before(gap, "2026-11-13") is None
      and pe._at_or_before(gap, "2026-11-21") == (1, 2.0))
check("파일 전체 — 시장마다 지수 이름 · 기간 목록", pe.build({"days": []}, {}, {}, now=1)["kr"]["bench"] == "069500.KS"
      and pe.build({"days": []}, {}, {}, now=1)["horizons"] == [5, 10, 20])

print("\n=== 5. 수집기 · 화면 ===")
import collect  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    check("후보 기록이 없으면 건너뜀", collect.build_picks_eval(d, bench_raw={}, bars={})["skipped"] == "후보 기록 없음")
    with open(os.path.join(d, "picks_history.json"), "w", encoding="utf-8") as fh:
        json.dump({"version": 1, **H2}, fh)
    log = collect.build_picks_eval(d, ("kr",), bench_raw={"069500.KS": BENCH}, bars={"kr": BARS})
    with open(os.path.join(d, "picks_eval.json"), encoding="utf-8") as fh:
        saved = json.load(fh)
    check("수집기 — picks_eval.json 을 쓰고 로그에 시장 · 기간별 결과",
          saved["kr"]["h"]["5"]["mature"] == 1 and "kr" in log and "후보 시장 대비" in str(log["kr"]["h"]["5"]),
          str(log))
col = open("tools/collect.py", encoding="utf-8").read()
check("수집기 — 후보 기록 · 모의 매수 뒤에 돌고 실패해도 수집은 그대로",
      col.index("build_picks_history(out_dir, markets)") < col.index("pe = build_picks_eval(")
      and "out[\"picks_eval\"] = pe" in col)

res10 = pe.evaluate(H2, "kr", BARS, BENCH, horizons=(2, 9))
html = ui.render_picks_eval(res10, "kr", "2")
check("카드 — 안정형 · 성장형 묶음, 후보 줄에 시장 대비 · 수익률 · 이긴 비율 · 표본",
      'class="dash-pe"' in html and "후보 · 안정형" in html and "시장보다 나은 비율 25%" in html
      and "2일 · 3종목" in html and "KODEX 200" in html and "일봉 없어 뺀 " in html and "건" in html.split("일봉 없어 뺀 ")[1][:6])
check("카드 — 결과 없는 기간은 빈 글", ui.render_picks_eval(res10, "kr", "9") == "")
check("카드 — 지수 일봉이 모자라 뺀 출발일을 적음",
      "앞 출발일 3일은 뺌" in ui.render_picks_eval({**res10, "no_bench": 3}, "kr", "2")
      and "뺌" not in ui.render_picks_eval(res10, "kr", "2").split("pe-mkt")[-1])
hd = ui.picks_eval_headline(res10, "2")
check("맨 위 한 줄 — 후보 시장 대비 · 후보 − 관문에서 빠짐", "후보 · 안정형은 시장보다" in hd and "후보 − 관문에서 빠짐" in hd, hd)
check("맨 위 한 줄 — 결과가 없으면 남은 거래일", "4거래일 더 필요" in ui.picks_eval_headline(res10, "9"))
check("가장 긴 결과 기간을 먼저 (없으면 가장 짧은 것)", pe.best_horizon(res10) == "2"
      and pe.best_horizon({"h": {"5": {"mature": 0}, "20": {"mature": 0}}}) == "5")
app_src = open("app.py", encoding="utf-8").read()
check("실험 화면에 '후보 성과 검증' 보기 · 기본은 모의 매수 그대로",
      '"eval": "후보 성과 검증"' in app_src and 'f"lab_view_{market}", "paper")' in app_src
      and "_render_picks_eval(market, use_demo)" in app_src)
import theme  # noqa: E402
check("CSS", ".dash-pe .pe-row" in theme.build_css("kr"))
import config  # noqa: E402
check("data 주소", config.UNIVERSE_URLS["picks_eval"].endswith("/picks_eval.json"))

print("\n" + ("전부 통과" if not FAILURES else f"실패 {len(FAILURES)}건: {FAILURES}"))
sys.exit(1 if FAILURES else 0)
