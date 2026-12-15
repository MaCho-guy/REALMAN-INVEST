"""
관심 종목 선행 EPS · 빠진 종목 일봉 · 알림 테스트 (12/09).

    python tests/watch_alerts_test.py

성공 기준 (사용자 12/09 "말한대로 반영해주고 알림은 클로드앱 푸시로 진행해줘")
  ① 관심 종목(삼성전자 · SK하이닉스 등) 선행 EPS — 수집기가 같은 요청 맨 앞에서 받고, 내 종목 ·
     논거 점검에서 판정됨. 후보 · 관문 계산에는 안 들어감 (깔때기 줄은 그대로)
  ② 후보 성과 검증 — 대상 목록에서 빠진 종목도 일봉을 따로 받아 셈 (생존 편향)
  ③ 알림 — 공개 정보만 · 알릴 것만 (없으면 '알릴 것 없음' 한 줄) · 실행이 안 끝났으면 기다림
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import time

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
sys.path.insert(0, "tools")

import buffett  # noqa: E402
import config  # noqa: E402
import demo as demo_mod  # noqa: E402
import funnel  # noqa: E402
import integrate  # noqa: E402
import picks_eval as pe  # noqa: E402
import universe  # noqa: E402

import collect  # noqa: E402
import alerts  # noqa: E402

collect.EPS_RETRY_WAIT = 0.0
FAILURES: list[str] = []
KST = dt.timezone(dt.timedelta(hours=9))


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


RAW = {"e0": 10.0, "e1": 12.0, "m0": 9.9, "m1": 11.9, "p0": 9.5, "p1": 11.5,
       "fye": time.time() + 180 * 86400, "cur": "USD"}

print("=== ① 관심 종목 목록 ===")
kr_w, us_w = funnel.watch_symbols("kr"), funnel.watch_symbols("us")
check("한국 — 관심종목(SECTION_WATCHLIST)의 국내 종목만: 삼성전자 · SK하이닉스 · 삼성증권 · SK스퀘어",
      kr_w == [i.symbol for i in config.SECTION_WATCHLIST.instruments if i.symbol.isdigit()]
      and kr_w[:2] == ["005930", "000660"] and all(len(t) == 6 for t in kr_w), str(kr_w))
# 12/09 사용자 "왜 자꾸 관심종목에 현대차가 들어가 있는거야" — 11/14 · 11/17 에도 같은 지적.
# 국내 본주(SECTION_LOCAL)는 괴리율 기준 가격일 뿐 — 관심에 없으면 어디에도 '관심' 으로 넣지 않음
_ref_only = [i.symbol for i in config.SECTION_LOCAL.instruments
             if i.symbol not in {w.symbol for w in config.SECTION_WATCHLIST.instruments}]
check("국내 본주에만 있는 종목(삼성전자우)은 관심 종목 선행 EPS 에 없음",
      "005935" in _ref_only and not set(_ref_only) & set(kr_w + us_w), str(_ref_only))
check("현대차는 국내 본주 목록에 없음 (12/09 사용자 '국내 본주목록에 현대차 빼줘')",
      "005380" not in {i.symbol for i in config.SECTION_LOCAL.instruments}
      and "005380" not in {i.symbol for i in config.SECTION_WATCHLIST.instruments})
check("미국 — ETF(QQQ · SCHD) 뺌, MU · MSFT 있음",
      "MU" in us_w and "MSFT" in us_w and "QQQ" not in us_w and "SCHD" not in us_w, str(us_w))
check("보유(PORTFOLIO)는 수집기로 안 감 — 관심 목록 함수는 config 만 읽음",
      "PORTFOLIO" not in open("funnel.py", encoding="utf-8").read().split("def watch_symbols")[1].split("def watch_rows")[0]
      .split('"""')[2])

print("\n=== ① 관심 종목 줄 ===")
rows = [{"t": "MU", "f": {"n": 1.0, "c90": 0.10}, "p": {}, "c": {}}]
w, carry = funnel.watch_rows(["MU", "O"], rows, {"O": RAW},
                             [{"t": "O", "f": {"n": 1.0, "c90": -0.02}}], [{"t": "MU", "f": {"n": 1.0, "c90": 0.04}}],
                             time.time() - 3600)
check("깔때기 줄이 있으면 그 값(새로 안 물음) · 없으면 받은 추정",
      w[0]["f"]["c90"] == 0.10 and w[1]["t"] == "O" and w[1]["f"]["c90"] is not None and "p" not in w[1], str(w))
check("p90 = 지난 회차 값 (관심 줄 → 없으면 깔때기 줄)", w[0]["p90"] == 0.04 and w[1]["p90"] == -0.02, str(w))
w2, c2 = funnel.watch_rows(["O"], [], {}, [{"t": "O", "f": {"n": 1.0, "c90": -0.02}}], [], time.time() - 3600)
check("못 받으면 지난 관심 줄 값을 이어 씀 (72시간 규칙)", w2[0]["f"]["c90"] == -0.02 and w2[0]["f"].get("old")
      and c2["carried"] == 1, str(w2))
w3, _ = funnel.watch_rows(["O"], [], {}, None, None, None)
check("첫 회차 — 값도 지난 값도 없으면 f 없음 · p90 없음", w3 == [{"t": "O", "f": None}], str(w3))

print("\n=== ① 수집기 — 미국 깔때기에 관심 종목 줄 ===")
_mk = lambda t, v: buffett.Screen(ticker=t, name=t, checks=[(f"c{i}", x, "") for i, x in enumerate(v)])  # noqa: E731
with tempfile.TemporaryDirectory() as out:
    base = next(s for s in demo_mod.demo_screens()[0].values() if s.ok and s.passed_count >= 7)
    sc = copy.copy(base)
    sc.ticker, sc.name = "AAA", "AAA"
    d_in = funnel.dcf_inputs(sc)
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "errors": {},
        "screens": [buffett.to_summary(sc, s="Utilities", d=d_in)]}), encoding="utf-8")
    asked: list = []

    def _eps(sy):
        asked.append(list(sy))
        return {x: RAW for x in sy}

    fu = collect.build_funnel_us(None, out, caps_fn=lambda sy: {x: 2.0e9 for x in sy},
                                 ohlc_fn=lambda sy: demo_mod.demo_chart_ohlc([(x, x) for x in sy]), eps_fn=_eps)
    fdata = universe.parse(pathlib.Path(out, "funnel_us.json").read_text(encoding="utf-8"))
    yw = [t.replace(".", "-") for t in us_w]
    check("관심 종목을 같은 요청 맨 앞에서 묻고(야후 표기), 깔때기 종목은 그 뒤",
          asked and asked[0][:len(yw)] == yw and asked[0][-1] == "AAA" and len(asked) == 1, str(asked[:1]))
    check("깔때기 줄은 그대로 (관심 종목이 후보 계산에 안 들어감)",
          [r["t"] for r in fdata["rows"]] == ["AAA"] and fu["eps"] == 1, str([r["t"] for r in fdata["rows"]]))
    check("파일에 watch — 관심 종목마다 선행 EPS, 가격 칸 없음 · 로그 숫자",
          [x["t"] for x in fdata["watch"]] == us_w and all("p" not in x for x in fdata["watch"])
          and fu["watch"] == len(us_w) and fu["watch_eps"] == len(us_w), str(fu.get("watch")))
    collect.build_funnel_us(None, out, caps_fn=lambda sy: {}, ohlc_fn=lambda sy: ({}, {}),
                            eps_fn=lambda sy: {x: dict(RAW, e0=9.0, e1=10.8) if x == "MU" else RAW for x in sy})
    f2 = universe.parse(pathlib.Path(out, "funnel_us.json").read_text(encoding="utf-8"))
    mu = next(x for x in f2["watch"] if x["t"] == "MU")
    check("다음 회차 — p90 에 지난 회차 c90 (알림이 '이번에 −5% 선을 넘었나' 를 봄)",
          mu["p90"] == next(x for x in fdata["watch"] if x["t"] == "MU")["f"]["c90"], str(mu))

print("\n=== ① 수집기 — 한국 깔때기에 관심 종목 줄 ===")
with tempfile.TemporaryDirectory() as out:
    mem = [{"code": f"{i:06d}", "name": f"회사{i}", "index": True, "cap": 20.0} for i in range(1, 4)]
    pathlib.Path(out, "universe_kr.json").write_text(universe.dump({
        "rules": {}, "members": mem, "profiles": [], "values": [], "errors": {}}), encoding="utf-8")
    ok = next(s for s in demo_mod.demo_screens()[0].values() if s.ok and s.passed_count >= 7)

    def _ks(cands):
        got = {}
        for code, nm in cands:
            s_ = copy.copy(ok)
            s_.ticker, s_.name = code, nm
            got[code] = s_
        return got, {}

    asked_kr: list = []
    kr = collect.build_funnel_kr(None, out, screens_fn=_ks, caps_fn=lambda sy: {x: 3e9 for x in sy},
                                 ohlc_fn=lambda cs: demo_mod.demo_chart_ohlc([(c, c) for c in cs]),
                                 eps_fn=lambda sy: (asked_kr.append(list(sy)) or {x: RAW for x in sy}))
    kd = universe.parse(pathlib.Path(out, "funnel_kr.json").read_text(encoding="utf-8"))
    check("삼성전자 · SK하이닉스를 맨 앞에서 묻고 watch 에 싣는다 — 깔때기 줄은 심사 종목만",
          asked_kr and asked_kr[0][:2] == ["005930", "000660"]
          and [x["t"] for x in kd["watch"]] == kr_w and {r["t"] for r in kd["rows"]} == {"000001", "000002", "000003"}
          and kr["watch_eps"] == len(kr_w), str(asked_kr[:1]))

print("\n=== ① 화면 — 내 종목 기준 점검 · 논거 점검 ===")
summ = buffett.to_summary(ok)
cand = integrate.assess(summ, {"t": "005930", "f": {"n": 1.0, "c90": -0.062}}, None, "kr", ticker="005930")
check("관심 종목 줄(가격 칸 없음) — 가격은 '계산 대상 아님', 선행 EPS 는 판정 · 점검 필요",
      cand.notes["price"].startswith("가격 계산 대상 아님") and "−" not in cand.notes["price"]
      and "-6.2%" in cand.notes["eps"] and "선행 EPS 90일 -6.2%" in cand.notes["flags"], str(cand.notes))
cand2 = integrate.assess(summ, None, None, "kr", ticker="005930")
check("줄이 없으면 예전 그대로 ('추정 없음 (계산 대상 아님)')", cand2.notes["eps"].startswith("추정 없음"))
app_src = open("app.py", encoding="utf-8").read()
check("화면 — 후보 계산(integrate.build)에는 깔때기 줄만, 관심 줄은 meta['wrows']",
      "integrate.build(screens, frows, rows, hits, semis, new, market=market)" in app_src
      and '"wrows": wrows' in app_src and "frows.get(t) or wrows.get(t)" in app_src)

print("\n=== ② 후보 성과 검증 — 빠진 종목 일봉 ===")


def ts(stamp: str) -> float:
    return dt.datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()


dates = [(dt.date(2026, 11, 2) + dt.timedelta(days=i)) for i in range(60)]
dates = [x.isoformat() for x in dates if x.weekday() < 5][:30]
bench = {"date": dates, "close": [100.0] * len(dates)}
up = {"date": dates, "close": [100.0 + i for i in range(len(dates))]}
down = {"date": dates, "close": [100.0 - i for i in range(len(dates))]}
hist = {"days": [{"d": dates[0], "t": ts(f"{dates[0]} 16:00"),
                  "kr": {"s": [["A", 3, 0, 1.0], ["GONE", 3, 0, 1.0]], "g": [["G", 3, 0, 1.0, 1.0]], "qs": ["Q"]}}]}
check("wanted — 후보 · 성장형 먼저, 중복 없음", pe.wanted(hist, "kr") == ["A", "GONE", "G", "Q"], str(pe.wanted(hist, "kr")))
with tempfile.TemporaryDirectory() as d:
    pathlib.Path(d, "picks_history.json").write_text(json.dumps({"version": 1, **hist}), encoding="utf-8")
    called = []
    log = collect.build_picks_eval(d, ("kr",), bench_raw={"069500.KS": bench},
                                   bars={"kr": {"A": up, "G": up, "Q": up}},
                                   gone_fn=lambda m, ts_: (called.append((m, list(ts_))) or {"GONE": down}))
    res = json.loads(pathlib.Path(d, "picks_eval.json").read_text(encoding="utf-8"))
    g5 = res["kr"]["h"]["5"]["g"]["s"]
    check("이번 일봉에 없는 종목만 따로 받음 · 후보 묶음에 들어가 miss 0 · 평균이 내려감(내린 종목 포함)",
          called == [("kr", ["GONE"])] and g5["miss"] == 0 and g5["obs"] == 2 and g5["ret"] < 0.05
          and log.get("extra_bars") == {"kr": "1/1"}, f"{called} {g5} {log}")
    log2 = collect.build_picks_eval(d, ("kr",), bench_raw={"069500.KS": bench}, bars={"kr": {"A": up, "G": up, "Q": up}},
                                    gone_fn=lambda m, ts_: {})
    res2 = json.loads(pathlib.Path(d, "picks_eval.json").read_text(encoding="utf-8"))
    check("못 받으면 예전처럼 miss 로 셈 (검증은 그대로)", res2["kr"]["h"]["5"]["g"]["s"]["miss"] == 1
          and log2.get("extra_bars") == {"kr": "0/1"}, str(log2))

print("\n=== ③ 알림 — 깨우기 시각 ===")
pw, cw = alerts.wake_window(dt.datetime(2026, 12, 10, 6, 55, tzinfo=KST))
check("아침 회차 — 지난 깨우기 = 어제 15:43", (pw.day, pw.hour, cw.day, cw.hour) == (9, 15, 10, 6), f"{pw} {cw}")
pw, cw = alerts.wake_window(dt.datetime(2026, 12, 10, 16, 2, tzinfo=KST))
check("오후 회차 — 지난 깨우기 = 오늘 06:43", (pw.day, pw.hour, cw.day, cw.hour) == (10, 6, 10, 15))

print("\n=== ③ 알림 — 수집 ===")
ok_run = {"status": "completed", "conclusion": "success", "createdAt": "2026-12-09T21:43:35Z"}
check("성공 · 깨끗한 로그 → 알림 없음",
      alerts.run_lines(ok_run, "collect\tRun\t2026-12-09T21:50:00.1Z 스냅샷 33개 항목 · 354 KB · 227초 · 실패 0/114") == [])
check("실패 → '수집 실패 (06:43 시작)'",
      alerts.run_lines(dict(ok_run, conclusion="failure")) == ["수집 실패 (06:43 시작) — 화면은 지난 회차 데이터"])
_w = alerts.run_lines(ok_run, "collect\tRun\t2026-12-09T21:50:00.1Z   ⚠ 크게 줄어듦 · 이번 받음 3\n"
                              "collect\tRun\t2026-12-09T21:51:00.1Z 스냅샷 33개 항목 · 실패 20/114")
check("⚠ 줄 · 스냅샷 10% 넘게 실패 → 경고 한 줄(첫 줄 보임)",
      _w == ["수집 경고 2줄 — 크게 줄어듦 · 이번 받음 3"], str(_w))

_k = alerts.run_lines(ok_run,
    "collect\tRun\t2026-12-14T21:49:00.1Z   요약할 새 리포트 3건 (이미 있는 요약 71건)\n"
    "collect\tRun\t2026-12-14T21:49:01.1Z   ✗ 2026-12-14 하나증권 — ClaudeError: API 오류: authentication_error — invalid x-api-key\n"
    "collect\tRun\t2026-12-14T21:49:01.2Z   → 키 또는 잔액 문제입니다. 남은 리포트는 보내지 않습니다.\n")
check("12/15: 요약이 키 오류로 멈추면 수집이 성공이어도 알림 한 줄 (원인 이름만)",
      _k == ["리포트 AI 요약 중단 — API 키 또는 잔액 확인 (authentication_error) · 새 리포트는 요약 없이 보임"]
      and all("x-api-key" not in x for x in _k), str(_k))
_k3 = alerts.run_lines(ok_run, "".join(
    f"collect\tRun\t2026-12-14T21:49:0{i}.1Z   ✗ 2026-12-14 A — ClaudeError: 빈 응답\n" for i in range(3))
    + "collect\tRun\t2026-12-14T21:49:09.1Z   → 연달아 3건 실패했습니다. 남은 리포트는 보내지 않습니다.\n")
check("연속 3건 실패로 멈춰도 알림 (원인 이름을 모르면 괄호 없음)",
      _k3 == ["리포트 AI 요약 중단 — 연달아 3건 실패 · 새 리포트는 요약 없이 보임"], str(_k3))
check("요약 한 건만 실패하고 계속 가면 알림 없음",
      alerts.run_lines(ok_run, "collect\tRun\t2026-12-14T21:49:01.1Z   ✗ 2026-12-14 A — ClaudeError: 빈 응답\n"
                               "collect\tRun\t2026-12-14T21:49:05.1Z   새 요약 2건 · 저장된 요약 73건 · 실패 1건") == [])

print("\n=== ③ 알림 — 모의 매수 ===")
PF = {"last": "2026-12-10 06:51",
      "pos": [{"m": "kr", "t": "000990", "n": "DB하이텍"}, {"m": "kr", "t": "102710", "n": "이엔에프"}],
      "events": [["2026-12-10 06:51", "kr", "stable", "000990", "sell", "매도 76,000.00 (+5.6%) — 근거 깨짐: 가격 부담 높음"],
                 ["2026-12-10 06:51", "kr", "stable", "102710", "buy", "빈자리 채움 매수 46,250.00 — 판 돈으로 · 등 …"],
                 ["2026-12-10 06:51", "kr", "stable", "102710", "change", "타이밍 꺼짐"],
                 ["2026-12-09 15:52", "us", "growth", "MSFT", "sell", "매도 400.00 (-1.0%) — 근거 깨짐: x"]]}
_p = alerts.paper_lines(PF, since=dt.datetime(2026, 12, 10, 6, 43, tzinfo=KST))
check("이번 회차(시각 == last)의 매수 · 매도만, 이름 · 수익률 · 이유",
      _p == ["모의 매수 · 한국 안정형: DB하이텍 매도 +5.6% (가격 부담 높음) · 이엔에프 매수(빈자리)"], str(_p))
check("이번 실행이 모의 매수를 못 돌렸으면(last 가 실행 전) 지난 거래를 다시 알리지 않음",
      alerts.paper_lines(PF, since=dt.datetime(2026, 12, 10, 15, 43, tzinfo=KST)) == [])

print("\n=== ③ 알림 — 관심 종목 선행 EPS ===")
WATCH = [{"t": "005930", "f": {"c90": -0.062}, "p90": -0.041},     # 이번에 넘음 → 알림
         {"t": "000660", "f": {"c90": -0.08}, "p90": -0.07},      # 이미 아래 → 조용
         {"t": "MU", "f": {"c90": -0.06}},                         # 지난 값 없음(첫 회차) → 조용
         {"t": "O", "f": {"c90": -1.5}, "p90": 0.01},              # 이상값 → 조용
         {"t": "AAPL", "f": None, "p90": 0.01}]
_e = alerts.eps_lines(WATCH, {"005930": "삼성전자"}, warn=-0.05)
check("−5% 선을 이번에 넘은 종목만 (이미 아래 · 첫 회차 · 이상값 · 값 없음은 조용)",
      _e == ["선행 EPS 하향: 삼성전자 90일 -6.2% (지난 회차 -4.1%, 야후)"], str(_e))
check("관심 종목 이름은 공개 목록(config)에서", alerts.watch_names().get("000660") == "SK하이닉스")

print("\n=== ③ 알림 — 사이클 기록 ===")
CYC = {"as_of": "2026-12-18", "history": [
    {"as_of": "2026-12-08", "phases": {"dram": "②후반", "nand": "③후반"}, "lit": 4, "status": "전환 감시"},
    {"as_of": "2026-12-18", "phases": {"dram": "②후반", "nand": "④초반"}, "lit": 5, "status": "전환 감시",
     "note": "마이크론 FQ1-27 반영"}]}
now = dt.datetime(2026, 12, 18, 15, 55, tzinfo=KST)
pw, cw = alerts.wake_window(now)
_c = alerts.cycle_lines(CYC, now, dt.datetime(2026, 12, 18, 9, 30, tzinfo=KST), pw, cw)
check("지난 깨우기 뒤 고쳐짐 → 바뀐 국면 · 점등",
      _c == ["사이클 기록 고침(12/18): 낸드 ③후반→④초반 · 점등 4→5/10 — 마이크론 FQ1-27 반영"], str(_c))
check("고친 시각이 지난 깨우기 전이면 조용",
      alerts.cycle_lines(CYC, now, dt.datetime(2026, 12, 18, 6, 0, tzinfo=KST), pw, cw) == [])
_pr = alerts.cycle_lines(dict(CYC, as_of="2026-12-19"), now, dt.datetime(2026, 12, 18, 10, 0, tzinfo=KST), pw, cw)
check("이력 줄 없이 고침 → '가격 · 근거만'", _pr == ["사이클 기록 고침(12/19): 가격 · 근거만 (판정 이력 줄 없음)"], str(_pr))
OLD = {"as_of": "2026-12-08", "history": []}
for day, hour, want in ((23, 7, True), (24, 7, False), (30, 7, True), (23, 16, False), (22, 7, False)):
    n_ = dt.datetime(2026, 12, day, hour, 0, tzinfo=KST)
    p_, c_ = alerts.wake_window(n_)
    got = alerts.cycle_lines(OLD, n_, None, p_, c_)
    check(f"판정 기록 {day - 8}일 · {'아침' if hour < 12 else '오후'} → {'알림' if want else '조용'} (14일 넘은 첫날 · 7일마다 · 아침만)",
          bool(got) == want and (not got or got[0].startswith(f"사이클 판정 기록 {day - 8}일 지남")), str(got))

print("\n=== ③ 알림 — 아침 브리핑 ===")
tue_pm = dt.datetime(2026, 12, 15, 15, 55, tzinfo=KST)
check("오후 · 화~토 · 파일 없음 → 한 줄", len(alerts.briefing_lines(tue_pm, alerts.wake_window(tue_pm)[1], False)) == 1)
check("파일 있음 · 모름 · 아침 회차 · 일요일 → 조용",
      alerts.briefing_lines(tue_pm, alerts.wake_window(tue_pm)[1], True) == []
      and alerts.briefing_lines(tue_pm, alerts.wake_window(tue_pm)[1], None) == []
      and alerts.briefing_lines(tue_pm.replace(hour=7), alerts.wake_window(tue_pm.replace(hour=7))[1], False) == []
      and alerts.briefing_lines(tue_pm.replace(day=13), alerts.wake_window(tue_pm.replace(day=13))[1], False) == [])

print("\n=== ③ 알림 — 묶기 · 실행 (가짜 git · gh) ===")
check("없으면 한 줄", alerts.compose([], "12/10 06:43 수집") == "알릴 것 없음 (12/10 06:43 수집 확인)")
check("있으면 첫 줄에 건수", alerts.compose(["a", "b"], "x").splitlines() == ["대시보드 알림 2건 (x)", "· a", "· b"])


def fake_io(statuses, files, brief=True, cycle_at=None, log=""):
    seq = list(statuses)
    calls = {"fetch": [], "sleep": 0}

    def run(repo, rid):
        st_ = seq.pop(0) if len(seq) > 1 else seq[0]
        return {"databaseId": 7, "status": st_, "conclusion": "success" if st_ == "completed" else None,
                "createdAt": "2026-12-09T21:43:35Z"}
    return calls, {"run": run, "log": lambda repo, rid: log,
                   "fetch": lambda b: calls["fetch"].append(b),
                   "json": lambda ref, path: files.get(path, {}), "cycle_at": lambda repo: cycle_at,
                   "has_brief": lambda name: brief, "cycle": lambda: {"as_of": "2026-12-08", "history": []},
                   "sleep": lambda s: calls.__setitem__("sleep", calls["sleep"] + 1)}


import contextlib  # noqa: E402
import io as _io  # noqa: E402

made = dt.datetime(2026, 12, 10, 6, 51, tzinfo=KST).timestamp()
FILES = {"paper_portfolio.json": PF,
         "funnel_kr.json": {"made": made, "watch": WATCH[:2]}, "funnel_us.json": {"made": made, "watch": []}}
calls, io_ = fake_io(["in_progress", "completed"], FILES)
buf = _io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = alerts.main(["--run", "7"], runner=io_, now=dt.datetime(2026, 12, 10, 6, 58, tzinfo=KST))
out_ = buf.getvalue().strip()
check("끝날 때까지 기다린 뒤 알림 — 모의 매수 · 선행 EPS (첫 줄 건수)",
      rc == 0 and calls["sleep"] == 1 and out_.splitlines()[0] == "대시보드 알림 2건 (12/10 06:43 수집)"
      and "DB하이텍 매도" in out_ and "삼성전자 90일 -6.2%" in out_ and calls["fetch"] == ["data", "briefings"], out_)
stale = {"made": dt.datetime(2026, 12, 9, 15, 50, tzinfo=KST).timestamp(), "watch": WATCH[:1]}
calls, io_ = fake_io(["completed"], dict(FILES, **{"funnel_kr.json": stale, "paper_portfolio.json": {}}))
buf = _io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = alerts.main(["--run", "7"], runner=io_, now=dt.datetime(2026, 12, 10, 6, 58, tzinfo=KST))
check("이번 실행이 못 새로 쓴 파일(made < 시작)은 지난 값을 다시 알리지 않음 → '알릴 것 없음'",
      rc == 0 and buf.getvalue().strip() == "알릴 것 없음 (12/10 06:43 수집 확인)", buf.getvalue())
calls, io_ = fake_io(["in_progress"], FILES)
buf = _io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = alerts.main(["--run", "7", "--wait", "0"], runner=io_, now=dt.datetime(2026, 12, 10, 6, 58, tzinfo=KST))
check("기다려도 안 끝나면 '아직 수집 중' · 끝 코드 3 (깨우기 작업이 다시 부름)",
      rc == 3 and buf.getvalue().startswith("아직 수집 중"), buf.getvalue())

print("\n=== ③ 알림 — 공개 정보만 ===")
src = open("tools/alerts.py", encoding="utf-8").read()
code = src.split('"""', 2)[2]                     # 맨 위 설명 글 뒤 — 실제 코드
check("보유 · 팔 조건 · Secrets · 환경변수를 읽지 않음",
      "PORTFOLIO" not in code and "THESIS" not in code and "secrets" not in code and "environ" not in code)
check("저장소에 쓰지 않음 (push · commit · 파일 쓰기 없음)",
      "push" not in code.replace("푸시", "") and "commit\"" not in code and "write_text" not in code and "open(" not in code)

print("\n" + ("전부 통과" if not FAILURES else f"실패 {len(FAILURES)}건: {FAILURES}"))
sys.exit(1 if FAILURES else 0)
