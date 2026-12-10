"""시장 전체 과매도 비율 검증 (techtest.breadth, 2026-12-09). 통신 없음.

    python tests/breadth_test.py
"""
from __future__ import annotations

import os
import pathlib
import random
import sys
import tempfile

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

import chart_signals as cs  # noqa: E402
import components as ui  # noqa: E402
import techtest  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


def walk(seed, n=240, vol=0.025):
    r = random.Random(seed)
    c = [100.0]
    for _ in range(n - 1):
        c.append(max(1.0, c[-1] * (1 + r.gauss(0, vol) - (0.05 if r.random() < 0.03 else 0))))
    return c


def bars_of(c, dates=None):
    return {"high": [x * 1.012 for x in c], "low": [x * 0.988 for x in c], "close": list(c),
            "volume": [1000] * len(c), "date": dates or [f"d{i:03d}" for i in range(len(c))]}


print("== 종목의 쪽 — 화면 판정과 같은가")
mis = tot = n_os = 0
for seed in range(6):
    c = walk(200 + seed)
    b = bars_of(c)
    ind = techtest.indicators(b)
    for i in range(cs.MIN_BARS - 1, len(c)):
        live = cs.build_row("X", "", b["high"][:i + 1], b["low"][:i + 1], c[:i + 1]).side
        tot += 1
        n_os += live == "os"
        mis += live != techtest.side_at(ind, i)
check("side_at = 화면 판정(build_row.side)과 날마다 같음", mis == 0 and n_os > 50,
      f"비교 {tot}일 · 과매도 쪽 {n_os} · 불일치 {mis}")
ind = techtest.indicators(bars_of(walk(7)))
before = [techtest.tag(ind, i) for i in range(techtest.WARMUP, ind["n"])]
sides = [techtest.side_at(ind, i) for i in range(techtest.WARMUP, ind["n"])]
check("기억해 둔 값을 다시 읽어도 타이밍 꼬리표는 그대로",
      before == [techtest.tag(ind, i) for i in range(techtest.WARMUP, ind["n"])]
      and all(s in ("os", "ob", "mixed", "") for s in sides))
check("꼬리표가 붙은 날은 과매도 쪽", all(s == "os" for s, t in zip(sides, before) if t))

print("\n== 손으로 만든 예 — 비율 · 구간 · 지수 수익률")


def fake_inds(n_days, os_by_day, n_syms=10):
    """날마다 과매도 쪽 종목 수를 정해 둔 가짜 지표 — side_at 가 기억한 값을 읽게."""
    out = {}
    dates = [f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}" for i in range(n_days)]
    for k in range(n_syms):
        out[f"S{k}"] = {"c": [100.0] * n_days, "date": dates, "n": n_days,
                        "_se": {i: ("os" if k < os_by_day[i] else "", False) for i in range(n_days)}}
    return out, dates


N = 150
W = techtest.WARMUP
# 판정 구간(30봉부터 120일): 앞 30일 과매도 8/10, 가운데 60일 5/10, 끝 30일 1/10
os_plan = [0] * W + [8] * 30 + [5] * 60 + [1] * 30
inds, dates = fake_inds(N, os_plan)
# 지수: 앞 30일 뒤에 크게 오르고 그 뒤로는 제자리 — 높은 날 뒤 수익률이 가장 큼
close = [100.0] * (W + 30) + [100.0 + 2 * (i + 1) for i in range(20)] + [140.0] * (N - W - 50)
mk = {"date": dates, "close": close}
br = techtest.breadth(inds, mk, "069500.KS")
check("기간 · 날 수 · 종목 수 · 지수 이름", br["from"] == dates[W] and br["to"] == dates[-1]
      and br["days"] == N - W and br["n_syms"] == 10 and br["mkt"] == "069500.KS")
check("구간 경계 — 낮은 날 ≤ 10% · 높은 날 ≥ 80%", br["cuts"] == [0.1, 0.8], str(br["cuts"]))
check("지금 — 1/10 · 낮은 날 구간 · 이보다 높았던 날 75%",
      br["now"] == {"d": dates[-1], "os": 1, "n": 10, "r": 0.1, "above": 0.75, "b": "lo"},
      str(br["now"]))
h20 = br["h"]["20"]
check("20일 — 날 수: 높은 날 30 · 보통 60 · 낮은 날 10(뒤 20일은 앞날이 없어 뺌) · 전체 100",
      (h20["hi"]["n"], h20["mid"]["n"], h20["lo"]["n"], h20["all"]["n"]) == (30, 60, 10, 100))
# 높은 날 i(0~29) 뒤 20일: 시작 100 → 끝 100 + 2 × (i + 1 − 10)(i ≥ 10) 또는 100
exp_hi = sum((100.0 + 2 * max(0, i - 9)) / 100.0 - 1.0 for i in range(30)) / 30
check("20일 — 높은 날 평균은 손 계산과 같음", abs(h20["hi"]["avg"] - round(exp_hi, 4)) < 1e-9,
      f"{h20['hi']['avg']} vs {exp_hi:.4f}")
check("20일 — 낮은 날은 제자리(0%) · 오른 비율 0", h20["lo"]["avg"] == 0.0 and h20["lo"]["win"] == 0.0)
check("20일 — 높은 날 − 아무 날 = diff · 플러스",
      h20["diff"] == round(h20["hi"]["avg"] - h20["all"]["avg"], 4) and h20["diff"] > 0)
check("겹치지 않는 창 — 붙어 있는 30일은 20일 창으로 2개 · 전체 100일은 5개",
      h20["hi"]["apart"] == 2 and h20["all"]["apart"] == 5, f"{h20['hi']['apart']} · {h20['all']['apart']}")
h60 = br["h"]["60"]
check("60일 — 뒤 60일은 앞날이 없어 전체 60 · 높은 날 30(창 1개) · 낮은 날 사례 없음",
      h60["all"]["n"] == 60 and h60["hi"]["n"] == 30 and h60["hi"]["apart"] == 1
      and h60["lo"]["n"] == 0 and h60["lo"]["avg"] is None)

print("\n== 지수가 없거나 모자랄 때 · 표본이 적을 때")
check("지수 없음 → 후보 전체 동일 비중", techtest.breadth(inds, None)["mkt"] == "ew"
      and techtest.breadth(inds, {})["mkt"] == "ew")
short = {"date": dates[-60:], "close": close[-60:]}
check("지수가 기간의 90% 를 못 덮으면 동일 비중으로", techtest.breadth(inds, short, "SPY")["mkt"] == "ew")
check("비율을 잰 날이 60일 미만이면 빈 결과",
      techtest.breadth(fake_inds(W + 40, [0] * W + [3] * 40)[0], None) == {})
half, _d = fake_inds(N, os_plan, n_syms=10)
for k in range(6):                                     # 6종목은 끝 70일만 일봉이 있음(상장 초기)
    v = half[f"S{k}"]
    v["date"] = [""] * (N - 70) + v["date"][N - 70:]
got = techtest.breadth(half, None)
check("그날 판정된 종목이 절반 미만인 날은 비율로 안 침 (4/10 인 앞 50일은 빠짐)",
      bool(got) and got["days"] == 70 and got["from"] == dates[N - 70], str(got.get("days")))
flat, _d = fake_inds(N, [0] * W + [5] * (N - W))
fb = techtest.breadth(flat, None)
check("비율이 내내 같으면 전부 보통 구간 (높은 날 · 낮은 날 사례 없음)",
      fb["now"]["b"] == "mid" and fb["h"]["20"]["hi"]["n"] == 0 and fb["h"]["20"]["diff"] is None)

print("\n== 묶음 실행 · 화면")
rnd = random.Random(11)
real = {f"S{i}": bars_of(walk(300 + i, n=200)) for i in range(20)}
res = techtest.run(real, {}, set())
check("run 결과에 breadth — 타이밍 · 변형은 그대로", set(res["breadth"]) >= {"now", "h", "cuts", "mkt"}
      and set(res["variants"]) == set(techtest.VARIANTS) and set(res["timing"]) == {"all", "qual"})
check("시장 지수를 넘기면 그 이름으로",
      techtest.run(real, {}, set(), market={"date": [f"d{i:03d}" for i in range(200)],
                                             "close": [100.0 + i for i in range(200)]},
                   market_name="SPY")["breadth"]["mkt"] == "SPY")
card = ui.render_breadth_card(br)
check("카드 — 제목 · 지금 줄 · 20 · 60일 줄 · 겹치지 않는 창 · 지수 이름",
      "M · 시장 전체 과매도 비율" in card and "1 / 10 = 10%" in card and "20거래일 뒤 지수" in card
      and "60거래일 뒤 지수" in card and "겹치지 않는 창 2개" in card and "KODEX 200" in card
      and "낮은 날 구간(10% 이하)" in card)
check("카드 — 창이 5개 미만이면 '우연일 수 있음'", "우연일 수 있음" in card)
check("카드 — 사례 없는 구간은 '사례 없음' (깨지지 않음)", "낮은 날 사례 없음" in card)
check("카드 — 결과가 없으면 '다음 수집부터'",
      all("다음 수집" in ui.render_breadth_card(x) for x in (None, {}, {"h": {}}, "x")))
check("카드 — 태그 짝이 맞음", card.count("<div") == card.count("</div>")
      and ui.render_breadth_card(None).count("<div") == ui.render_breadth_card(None).count("</div>"))
bh = ui.render_backtest(res, "kr")
check("전략 백테스트 화면에 M 카드 (예전 파일은 '다음 수집부터')",
      "M · 시장 전체 과매도 비율" in bh and "T · 타이밍 꼬리표 단독" in bh
      and "다음 수집" in ui.render_backtest({"variants": res["variants"]}, "us"))
line = ui.breadth_now_text(br, "실험의 차트 전략 백테스트")
check("차트 위치 한 줄 — 지금 비율 · 높았던 날 비율 · 20일 지수 · 위치 안내",
      "과매도 쪽 비율 10%" in line and "이보다 높았던 날 <b>75%</b>" in line
      and "겹치지 않는 창 2개" in line and "우연일 수 있음" in line and "M 카드" in line
      and "(KODEX 200)" in line)
check("분포 — 천분율 오름차순 · 날 수만큼", br["dist"] == sorted(br["dist"])
      and len(br["dist"]) == br["days"] and br["dist"][0] == 100 and br["dist"][-1] == 800)
line2 = ui.breadth_now_text(br, "", ratio=0.5)
check("화면이 센 비율(50%)을 주면 그 값의 위치 — 높았던 날 25% · 보통 구간",
      "지금보다 높았던 날 <b>25%</b>" in line2 and "보통 구간(10~80%)" in line2
      and "과매도 쪽 비율 10%" not in line2)
check("화면이 센 비율이 높은 날 경계(80%)면 높은 날 구간 · 이보다 높았던 날 0%",
      "높은 날 구간(80% 이상)" in ui.breadth_now_text(br, "", ratio=0.8)
      and "<b>0%</b>" in ui.breadth_now_text(br, "", ratio=0.8))
bb_ = ui.breadth_now_text(br, "", ratio=0.5, brief=True)
check("짧게(차트 위치 화면) — 상태만: 높았던 날 비율 · 구간, 수익률 숫자 없음",
      "지금보다 높았던 날 <b>25%</b>" in bb_ and "보통 구간(10~80%)" in bb_ and "수익률" not in bb_)
_old = {k: v for k, v in br.items() if k != "dist"}
check("분포가 없는 파일이면 수집기의 지금 값으로",
      "과매도 쪽 비율 10%" in ui.breadth_now_text(_old, "", ratio=0.5))
check("차트 위치 한 줄 — 결과 없으면 빈 글",
      ui.breadth_now_text(None) == "" and ui.breadth_now_text({}) == ""
      and ui.breadth_now_text({"now": {"r": 0.1}}) == "")

print("\n== 수집기 연결")
col = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
app_src = pathlib.Path("app.py").read_text(encoding="utf-8")
check("수집기 — 백테스트에 시장 지수를 넘김 · 지수 길이 = 종목 일봉 길이",
      "build_backtest(out_dir, {\"kr\": kr_bars, \"us\": us_bars}, bench_raw=bench_raw)" in col
      and "BENCH_BARS_KR = 300" in col and 'BENCH_PERIOD_US = "1y"' in col
      and "count=BENCH_BARS_KR" in col and "period=BENCH_PERIOD_US" in col)
check("화면 — 차트 위치가 breadth 한 줄을 읽음 (화면이 센 비율을 넘김 · 실패해도 화면은 그대로)",
      "ui.breadth_now_text(" in app_src and "ratio=(n_os / len(ok_all)) if ok_all else None" in app_src
      and "_mk = []" in app_src)

sys.path.insert(0, "tools")
from tools import collect  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    kb = {f"{i:06d}": bars_of(walk(500 + i, n=200), [f"2026-{1 + j // 28:02d}-{1 + j % 28:02d}"
                                                     for j in range(200)]) for i in range(12)}
    bench = {"069500.KS": {"date": kb["000000"]["date"], "close": [100.0 + j for j in range(200)]}}
    info = collect.build_backtest(tmp, {"kr": kb, "us": {}}, bench_raw=bench)
    import json
    saved = json.loads(pathlib.Path(tmp, "backtest_tech.json").read_text(encoding="utf-8"))
    check("수집기 파일 — kr.breadth 가 실리고 지수 = KODEX 200 · 로그에 M",
          saved["kr"]["breadth"]["mkt"] == "069500.KS" and "M" in info["kr"]
          and info["kr"]["M"]["days"] == saved["kr"]["breadth"]["days"])
    info2 = collect.build_backtest(tmp, {"kr": kb, "us": {}})
    saved2 = json.loads(pathlib.Path(tmp, "backtest_tech.json").read_text(encoding="utf-8"))
    check("수집기 — 지수를 못 받았어도 동일 비중으로 계산 (예전 호출 그대로 됨)",
          saved2["kr"]["breadth"]["mkt"] == "ew" and set(saved2["kr"]["variants"]) == set(techtest.VARIANTS))

print("\n" + "=" * 54)
if FAILURES:
    print(f"실패 {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("전부 통과")
