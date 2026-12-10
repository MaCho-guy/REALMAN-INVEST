"""등락비율 ADR 20일 (techtest.adr, 2026-12-10). 통신 없음.

    python tests/adr_test.py
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import sys
import tempfile

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

import components as ui  # noqa: E402
import techtest  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


def fake_inds(ups: list[int], n_syms: int = 10, flat: int = 0):
    """날마다 오른 종목 수를 정해 둔 가짜 종목들 — k 번째 종목은 그날 k < ups[day] 면 오르고,
    맨 뒤 flat 종목은 보합, 나머지는 내림. 첫 봉은 비교할 앞 봉이 없어 세지 않음."""
    n_days = len(ups) + 1
    dates = [f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}" for i in range(n_days)]
    out = {}
    for k in range(n_syms):
        c = [100.0]
        for u in ups:
            if k >= n_syms - flat:
                c.append(c[-1])
            else:
                c.append(c[-1] * (1.01 if k < u else 0.99))
        out[f"S{k}"] = {"c": c, "date": dates, "n": n_days}
    return out, dates


print("== 손으로 만든 예 — ADR 값 · 구간 · 지수 수익률")
W = techtest.ADR_WIN
# 앞 40일은 3종목만 오름(3:7 → 43%), 가운데 60일은 5:5(100%), 끝 40일은 6:4(150%)
ups = [3] * 40 + [5] * 60 + [6] * 40
inds, dates = fake_inds(ups)
# 지수: 과매도 구간(앞쪽)이 끝난 뒤 20일 동안 크게 오르고 그 뒤 제자리
N = len(dates)
close = [100.0] * 41 + [100.0 + 2 * (i + 1) for i in range(20)] + [140.0] * (N - 61)
a = techtest.adr(inds, {"date": dates, "close": close}, "069500.KS")
check("ADR 을 낸 날 = 20일 창이 찬 날부터 (140일 중 121일) · 종목 수 · 지수 이름 · 창 · 선",
      a["days"] == len(ups) - W + 1 and a["from"] == dates[W] and a["to"] == dates[-1]
      and a["n_syms"] == 10 and a["mkt"] == "069500.KS" and a["win"] == 20 and a["cuts"] == [75.0, 120.0])
check("지금 — 6:4 가 20일 이어짐 = 150% · 과열 구간 · 오늘 오른 6 · 내린 4",
      a["now"]["adr"] == 150.0 and a["now"]["b"] == "hi" and a["now"]["up"] == 6 and a["now"]["dn"] == 4
      and a["now"]["n"] == 10, str(a["now"]))
check("범위 — 가장 낮음 3:7 = 42.9% · 가장 높음 150%", a["stat"]["min"] == 42.9 and a["stat"]["max"] == 150.0)
h20 = a["h"]["20"]
# 과매도(≤75%): 3:7 창(42.9%)부터, 5:5 가 섞여 (3·a + 5·b) / (7·a + 5·b) ≤ 0.75 인 날까지
lo_days = sum(1 for k in range(W - 1, len(ups))
              if 100 * sum(ups[k - W + 1:k + 1]) / sum(10 - u for u in ups[k - W + 1:k + 1]) <= 75)
check("구간별 날 수 — 과매도 날은 손으로 센 수와 같고, 과열은 뒤 20일이 없는 날을 뺀 수",
      h20["lo"]["n"] == lo_days and h20["all"]["n"] == a["days"] - 20
      and h20["lo"]["n"] + h20["mid"]["n"] + h20["hi"]["n"] == h20["all"]["n"], f"{h20['lo']['n']} vs {lo_days}")
check("과매도 뒤 20일이 가장 좋게 만든 예 — 과매도 − 아무 날 플러스 · 과열 뒤는 제자리(0%)",
      h20["dlo"] == round(h20["lo"]["avg"] - h20["all"]["avg"], 4) and h20["dlo"] > 0
      and h20["hi"]["avg"] == 0.0 and h20["dhi"] == round(-h20["all"]["avg"], 4))
check("겹치지 않는 창 — 붙어 있는 과매도 날은 20일마다 하나", h20["lo"]["apart"] == -(-lo_days // 20),
      f"{h20['lo']['apart']} · 날 {lo_days}")
check("60일 — 뒤 60일이 없는 날은 빠짐", a["h"]["60"]["all"]["n"] == a["days"] - 60)

print("\n== 세는 규칙 · 못 내는 경우")
fl, _d = fake_inds([4] * 100, flat=2)                      # 4 오름 · 4 내림 · 2 보합
af = techtest.adr(fl, None)
check("보합은 어느 쪽에도 안 셈 — 4:4 = 100% · 지수 없으면 동일 비중",
      af["now"]["adr"] == 100.0 and af["now"]["up"] == 4 and af["now"]["dn"] == 4 and af["mkt"] == "ew"
      and af["now"]["b"] == "mid")
check("ADR 을 낸 날이 60일 미만이면 빈 결과", techtest.adr(fake_inds([5] * (W + 50))[0], None) == {})
allup, _d = fake_inds([10] * 100)
check("내린 종목이 하나도 없는 창은 값을 안 냄 (0 으로 나누지 않음)", techtest.adr(allup, None) == {})
half, _d = fake_inds([5] * 120)
for k in range(6):                                         # 6종목은 끝 30일만 일봉이 있음
    v = half[f"S{k}"]
    v["date"] = [""] * (len(v["date"]) - 30) + v["date"][-30:]
ah = techtest.adr(half, None)
check("그날 센 종목이 절반 미만인 날은 빼고 셈 — 끝 30일만 남아 60일이 안 됨", ah == {})

print("\n== 묶음 실행 · 화면")
rnd = random.Random(3)


def walk(seed, n=200):
    r = random.Random(seed)
    c = [100.0]
    for _ in range(n - 1):
        c.append(max(1.0, c[-1] * (1 + r.gauss(0, 0.02))))
    return {"high": [x * 1.01 for x in c], "low": [x * 0.99 for x in c], "close": c,
            "volume": [1000] * n, "date": [f"d{i:03d}" for i in range(n)]}


real = {f"S{i}": walk(700 + i) for i in range(20)}
res = techtest.run(real, {}, set())
check("run 결과에 adr — 과매도 비율 · 타이밍 · 변형은 그대로",
      set(res["adr"]) >= {"now", "h", "cuts", "stat", "mkt"} and "breadth" in res
      and set(res["variants"]) == set(techtest.VARIANTS) and set(res["timing"]) == {"all", "qual"})
card = ui.render_adr_card(a)
check("카드 — 제목 · 지금 줄(구간 · 오른/내린 종목 · 범위) · 20 · 60일 줄 · 지수 이름 · 대상 안내",
      "R · 등락비율 ADR (20일)" in card and "ADR 150%" in card and "과열 구간(120% 이상)" in card
      and "오늘 오른 종목 6 · 내린 종목 4" in card and "20거래일 뒤 지수" in card and "60거래일 뒤 지수" in card
      and "KODEX 200" in card and "거래소 전체 종목으로 세는 ADR 과" in card and "범위 43~150%" in card)
check("카드 — 과매도 · 과열 각각 '− 아무 날' 과 겹치지 않는 창 · 창이 적으면 '우연일 수 있음'",
      "과매도 − 아무 날" in card and "과열 − 아무 날" in card and "겹치지 않는 창" in card
      and "우연일 수 있음" in card)
check("카드 — 결과가 없으면 '다음 수집부터' · 태그 짝이 맞음",
      all("다음 수집" in ui.render_adr_card(x) for x in (None, {}, {"h": {}}, "x", {"h": {"20": {}}, "now": {}}))
      and card.count("<div") == card.count("</div>")
      and ui.render_adr_card(None).count("<div") == ui.render_adr_card(None).count("</div>"))
check("카드 — 사례 없는 구간은 '사례 없음' (깨지지 않음)", "과매도 사례 없음" in ui.render_adr_card(af)
      and "과열 사례 없음" in ui.render_adr_card(af))
bh = ui.render_backtest(res, "kr")
check("전략 백테스트 화면에 R 카드 (M · T 카드 그대로 · 예전 파일은 '다음 수집부터')",
      "R · 등락비율 ADR (20일)" in bh and "M · 시장 전체 과매도 비율" in bh and "T · 타이밍 꼬리표 단독" in bh
      and ui.render_backtest({"variants": res["variants"]}, "us").count("다음 수집") >= 2)
line = ui.adr_now_text(a, "실험의 차트 전략 백테스트")
check("차트 위치 한 줄 — 지금 값 · 구간 · 범위 · 지금 구간 뒤 20일 수익률 · 위치 안내",
      "등락비율 ADR(20일) 150%" in line and "과열 구간(120% 이상)" in line and "범위 43~150%" in line
      and "지금 같은 구간이던 날 뒤 20거래일 수익률(KODEX 200)" in line and "R 카드" in line
      and "지수 종목 10개 기준" in line)
check("차트 위치 한 줄 — 보통 구간이면 '과매도도 과열도 아님'", "과매도도 과열도 아님" in ui.adr_now_text(af))
bl = ui.adr_now_text(a, brief=True)
check("짧게(차트 위치 화면) — 상태만: 값 · 구간 · 범위, 수익률 숫자 없음",
      "등락비율 ADR(20일) 150%" in bl and "과열 구간(120% 이상)" in bl and "수익률" not in bl)
check("차트 위치 한 줄 — 결과 없으면 빈 글", ui.adr_now_text(None) == "" and ui.adr_now_text({}) == ""
      and ui.adr_now_text({"now": {"adr": 90}}) == "")

print("\n== 수집기 연결")
app_src = pathlib.Path("app.py").read_text(encoding="utf-8")
check("화면 — 차트 위치가 과매도 비율 · ADR 두 문장을 한 상자에 (실패해도 화면은 그대로 · 안내는 한 번)",
      "ui.adr_now_text(_bt.get(\"adr\"), \"\", brief=True)" in app_src and "_mk = []" in app_src
      and "M · R 카드" in app_src)
sys.path.insert(0, "tools")
from tools import collect  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    days = [f"2026-{1 + j // 28:02d}-{1 + j % 28:02d}" for j in range(200)]
    kb = {f"{i:06d}": {**walk(900 + i), "date": days} for i in range(12)}
    bench = {"069500.KS": {"date": days, "close": [100.0 + j for j in range(200)]}}
    info = collect.build_backtest(tmp, {"kr": kb, "us": {}}, bench_raw=bench)
    saved = json.loads(pathlib.Path(tmp, "backtest_tech.json").read_text(encoding="utf-8"))
    check("수집기 파일 — kr.adr 가 실리고 지수 = KODEX 200 · 로그에 R (과매도 비율 M 도 그대로)",
          saved["kr"]["adr"]["mkt"] == "069500.KS" and info["kr"]["R"]["adr"] == saved["kr"]["adr"]["now"]["adr"]
          and "M" in info["kr"] and "breadth" in saved["kr"])

print("\n" + "=" * 54)
if FAILURES:
    print(f"실패 {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("전부 통과")
