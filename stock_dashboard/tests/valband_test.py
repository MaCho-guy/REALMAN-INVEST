"""자기 과거 범위 대비 밸류에이션 위치 (valband.py · collect.build_valband, 2026-12-09). 통신 없음.

    python tests/valband_test.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import types

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

import buffett  # noqa: E402
import buffett_kr  # noqa: E402
import components as ui  # noqa: E402
import integrate  # noqa: E402
import universe  # noqa: E402
import valband  # noqa: E402

FAILURES: list[str] = []


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


def months_between(first: str, last: str):
    a, b = valband._ym_index(first), valband._ym_index(last)
    return [valband._ym_of(i) for i in range(a, b + 1)]


TODAY = dt.date(2026, 12, 9)

print("== 심사 때 연도별 재무 추리기")
Y = buffett.YearRow
scr = types.SimpleNamespace(years=[
    Y(2024, "2024-12-31", net_income=2_000_000_000, equity=10_000_000_000),
    Y(2023, "2023-12-31", net_income=-500_000_000, equity=9_000_000_000),
    Y(2022, "2022-12-31", net_income=None, equity=None),
    Y(2025, "", net_income=1.0, equity=1.0),
    Y(2021, "2021-12-31", net_income=None, equity=8_000_000_000)])
vin = valband.inputs(scr)
check("연도순 · 백만 단위 · 둘 다 없는 해와 날짜 없는 해는 뺌",
      vin == {"u": 1_000_000, "r": [["2021-12-31", None, 8000], ["2023-12-31", -500, 9000],
                                    ["2024-12-31", 2000, 10000]]}, str(vin))
check("연도가 없으면 None", valband.inputs(types.SimpleNamespace(years=[])) is None
      and valband.inputs(object()) is None)
many = types.SimpleNamespace(years=[Y(2000 + i, f"{2000 + i}-12-31", net_income=1e9, equity=1e10)
                                    for i in range(20)])
check("최근 12해까지만", len(valband.inputs(many)["r"]) == valband.MAX_YEARS
      and valband.inputs(many)["r"][-1][0] == "2019-12-31")
sm = buffett.to_summary(buffett.Screen("T", "티", years=[]), v=vin)
check("심사 묶음에 v 로 실리고, 읽는 쪽(from_summary)은 모르는 키를 무시",
      sm.get("v") == vin and buffett.from_summary({**sm, "c": []}) is not None
      and "v" not in buffett.to_summary(buffett.Screen("T", "티", years=[]), v=None))

print("\n== 월봉 묶기")
ms = valband.monthly([["2026-01-05", 10], ["2026-01-30", 12], ["2026-02", 13], ["2026-03-31", 0],
                      ["bad", 5], ["2026-04-01", "x"], ["2026-04-15", 15.5]])
check("달마다 마지막 값 · 0 이하와 깨진 줄은 버림",
      ms == [("2026-01", 12.0), ("2026-02", 13.0), ("2026-04", 15.5)], str(ms))
check("야후 꼴 — 같은 달에 붙어 온 뒤 줄이 앞 줄을 덮음",
      valband.monthly([["2026-12-01", 354.0], ["2026-12-08", 355.5]]) == [("2026-12", 355.5)])
pk = valband.pack(ms, 1000.9, "month")
check("이어 둘 모양 — 첫 달 + 빈 달은 None", pk == {"at": 1000, "m0": "2026-01",
                                           "c": [12.0, 13.0, None, 15.5], "src": "month"}, str(pk))
check("다시 풀면 같은 줄", valband.unpack(pk) == ms and valband.unpack(None) == []
      and valband.unpack({"m0": "x", "c": [1]}) == [] and valband.pack([], 1) is None)
check("월말 날짜", valband.month_end("2024-02") == dt.date(2024, 2, 29)
      and valband.month_end("2026-12") == dt.date(2026, 12, 31) and valband.month_end("x") is None)

print("\n== 위치 계산 — 손으로 만든 예")
# 자본 100억 고정 · 순이익 10억, 2022 회계연도만 적자. 지금 시총 200억 · 주가 200 → 주식 수 1억
V = {"u": 1_000_000, "r": [["2020-12-31", 1000, 10000], ["2021-12-31", 1000, 10000],
                           ["2022-12-31", -300, 10000], ["2023-12-31", 1000, 10000],
                           ["2024-12-31", 1000, 10000], ["2025-12-31", 1000, 10000]]}
yms = months_between("2021-01", "2026-12")
# 종가: 2021-03 ~ 2026-11 이 100, 101, … 로 한 칸씩 오름. 그 앞 두 달은 재무가 아직 없음
# (2020 회계연도 말 + 90일 = 2021-03-31 → 3월 말부터 씀)
px = [(ym, 90.0) for ym in yms[:2]] + [(ym, 100.0 + k) for k, ym in enumerate(yms[2:-1])] + [(yms[-1], 200.0)]
pos = valband.position(V, px, 20_000_000_000, 200.0, TODAY)
n_all = len(yms) - 2 - 1                         # 재무가 생긴 달부터 지난달까지 = 69달
check("PBR — 달 수 69 · 지금 2.00배 · 범위 1.00~1.68 · 지금이 가장 높음(아래에서 100%)",
      n_all == 69 and pos["pbr"] == {"x": 2.0, "q": 1.0, "lo": 1.0, "hi": 1.68, "med": 1.34, "n": n_all},
      str(pos.get("pbr")))
check("PER — 적자 회계연도를 쓰는 12달(2023-03 ~ 2024-02)은 빼고 셈",
      pos["per"]["n"] == n_all - 12 and pos["per"]["loss"] == 12 and pos["per"]["x"] == 20.0
      and pos["per"]["lo"] == 10.0, str(pos.get("per")))
check("지금 배수에 쓴 회계연도 = 2025-12-31 (90일 지남) · 배수를 낸 첫 달 = 2021-03",
      pos["fy"] == "2025-12-31" and pos["m0"] == "2021-03" and "cut" not in pos, str(pos))
early = valband.position(V, px, 20_000_000_000, 200.0, dt.date(2026, 3, 1))
check("회계연도 말에서 90일이 안 지났으면 그 전 해 재무 (3/1 → 2024 회계연도)",
      early["fy"] == "2024-12-31")
# 시총 133억 · 주가 133 이어도 주식 수(1억)는 같음 → 과거 배수는 그대로, 지금만 1.33배
low = valband.position(V, [(ym, c) for ym, c in px[:-1]] + [(yms[-1], 133.0)], 13_300_000_000, 133.0, TODAY)
check("지금 1.33배 — 지금보다 낮았던 달 33개 / 69 · 과거 범위는 그대로", low["pbr"]["x"] == 1.33
      and low["pbr"]["q"] == round(33 / 69, 3) and low["pbr"]["hi"] == 1.68, str(low["pbr"]))
check("이번 달 줄은 분포에 안 넣음 (지금 값이 대신)", pos["pbr"]["n"] == n_all
      and valband.position(V, px[:-1], 16_700_000_000, 167.0, TODAY)["pbr"]["n"] == n_all)

print("\n== 위치 계산 — 못 내는 경우 · 안전장치")
check("재무 · 월봉 · 시총 · 주가 중 하나라도 없으면 None",
      valband.position(None, px, 1e10, 200.0, TODAY) is None
      and valband.position(V, [], 1e10, 200.0, TODAY) is None
      and valband.position(V, px, None, 200.0, TODAY) is None
      and valband.position(V, px, 1e10, 0, TODAY) is None)
check("달 수가 36 보다 적으면 내지 않음",
      valband.position(V, px[-30:], 20_000_000_000, 200.0, TODAY) is None)
check("이어 둔 마지막 달 종가와 지금 주가가 2배 넘게 다르면(분할 직후) 내지 않음",
      valband.position(V, px, 20_000_000_000, 20.0, TODAY) is None
      and valband.position(V, px, 20_000_000_000, 500.0, TODAY) is None)
split = [(ym, c * 50) for ym, c in px[:20]] + px[20:]          # 앞 20달은 분할 전 가격(50배)
sp = valband.position(V, split, 20_000_000_000, 200.0, TODAY)
check("달 사이 3배 넘게 튀면 그 앞 달은 버림 · cut 표시", sp["cut"] == 1 and sp["pbr"]["n"] == len(px) - 20 - 1
      and sp["pbr"]["hi"] == 1.68 and sp["m0"] == px[20][0], str(sp))
neg = {"u": 1_000_000, "r": V["r"][:-1] + [["2025-12-31", -100, 10000]]}
ng = valband.position(neg, px, 20_000_000_000, 200.0, TODAY)
check("지금 적자면 PER 은 안 내고 표시만 · PBR 은 냄", "per" not in ng and ng["per_loss"] == 1
      and ng["pbr"]["x"] == 2.0)
noeq = {"u": 1_000_000, "r": [[e, ni, -5] for e, ni, _q in V["r"]]}
half = [(ym, c * 2) for ym, c in px[:20]] + px[20:]             # 2배 차이(무상증자 꼴)는 못 걸러냄
check("2배 안쪽으로 튄 것은 버리지 않음 (알려진 한계)", "cut" not in valband.position(V, half, 2e10, 200.0, TODAY))
check("자본이 0 이하면 PBR 은 안 냄 (PER 만)", "pbr" not in valband.position(noeq, px, 2e10, 200.0, TODAY)
      and "per" in valband.position(noeq, px, 2e10, 200.0, TODAY))
long_px = [(ym, 100.0) for ym in months_between("2010-01", "2026-12")]
long_v = {"u": 1_000_000, "r": [[f"{y}-12-31", 1000, 10000] for y in range(2008, 2026)]}
check("가장 길게 120달", valband.position(long_v, long_px, 1e10, 100.0, TODAY)["pbr"]["n"] == 120)

print("\n== 화면 글")
txt = valband.line(pos)
check("한 줄 — 기간 · PBR · PER · 범위 · 적자 달",
      txt == "과거 대비(5.8년) — PBR 2.00배 · 아래에서 100% (1.00~1.68) · PER 20.0배 · 아래에서 100% "
             "(10.0~16.8) · 적자 달 12개 제외", txt)
check("지금 적자 — 'PER 은 지금 적자라 내지 않음'", "PER 은 지금 적자라 내지 않음" in valband.line(ng))
check("낼 것이 없으면 빈 글 (깨진 값도)", valband.line(None) == "" and valband.line({}) == ""
      and valband.line({"pbr": {"x": 1}}) == "" and valband.line("x") == "")
check("96달이면 '8년'", valband.line({"pbr": {"x": 1.5, "q": 0.34, "lo": 0.9, "hi": 3.2, "n": 96}})
      == "과거 대비(8년) — PBR 1.50배 · 아래에서 34% (0.90~3.20)")

print("\n== 월봉을 언제 다시 받나")
NOW = 1_800_000_000.0
fresh = valband.pack(px, NOW - 86_400)
old = valband.pack(px, NOW - 8 * 86_400)
check("없음 · 오래됨(6.5일) · 지금 주가와 2배 넘게 다름 → 다시 받음 / 새것은 안 받음",
      valband.needs_fetch(None, NOW) and valband.needs_fetch(old, NOW)
      and valband.needs_fetch(fresh, NOW, 50.0) and not valband.needs_fetch(fresh, NOW)
      and not valband.needs_fetch(fresh, NOW, 190.0))
order = valband.fetch_order(["A", "B", "C", "D", "W"], {"A": fresh, "B": old, "D": valband.pack(px, NOW - 9 * 86_400)},
                            NOW, first={"W"})
check("순서 — 관심 종목 → 없는 것 → 오래된 순 (새것은 뺌)", order == ["W", "C", "D", "B"], str(order))
check("한 회차 상한", valband.fetch_order([f"T{i}" for i in range(300)], {}, NOW, limit=7)
      == [f"T{i}" for i in range(7)] and len(valband.fetch_order([f"T{i}" for i in range(300)], {}, NOW))
      == valband.PX_MAX_FETCH)

print("\n== 월봉 받기 — 야후 · 네이버 (가짜 응답)")
from sources import naver, yahoo  # noqa: E402


class _Idx:
    def __init__(self, d):
        self._d = d

    def date(self):
        return self._d


class _Hist:
    def __init__(self, rows):
        self.index = [_Idx(d) for d, _c in rows]
        self._c = [c for _d, c in rows]
        self.empty = not rows

    def __contains__(self, k):
        return k == "Close"

    def __getitem__(self, k):
        return types.SimpleNamespace(tolist=lambda: list(self._c))


asked = []


class _Ticker:
    def __init__(self, sym):
        self.sym = sym

    def history(self, **kw):
        asked.append((self.sym, kw))
        if self.sym == "BAD":
            raise RuntimeError("막힘")
        if self.sym == "EMPTY":
            return _Hist([])
        return _Hist([("2026-10-01", 100.0), ("2026-11-01", float("nan")), ("2026-12-01", 120.0),
                      ("2026-12-08", 121.0)])


_real = yahoo._import_yfinance
yahoo._import_yfinance = lambda: types.SimpleNamespace(Ticker=_Ticker)
try:
    got, errs = yahoo.fetch_monthly(["AAPL", "BAD", "EMPTY", "AAPL", ""])
finally:
    yahoo._import_yfinance = _real
check("야후 — 월봉(interval 1mo · 10년 · 수정주가 아님) · NaN 은 버림 · 같은 심볼은 한 번",
      got == {"AAPL": [["2026-10-01", 100.0], ["2026-12-01", 120.0], ["2026-12-08", 121.0]]}
      and asked[0] == ("AAPL", {"period": "10y", "interval": "1mo", "auto_adjust": False})
      and [a for a, _k in asked].count("AAPL") == 1)
check("야후 — 실패 · 빈 응답은 오류로 (나머지는 감)", set(errs) == {"BAD", "EMPTY"} and "막힘" in errs["BAD"])
check("야후 월봉을 valband.monthly 로 — 12월은 뒤 줄(121)",
      valband.monthly(got["AAPL"]) == [("2026-10", 100.0), ("2026-12", 121.0)])


def _xml(rows):
    return "<chartdata>" + "".join(f'<item data="{d}|1|2|1|{c}|10" />' for d, c in rows) + "</chartdata>"


calls = []


class _Resp:
    encoding = "euc-kr"

    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


def _fake_get(by_tf):
    def get(url, **kw):
        tf = "month" if "timeframe=month" in url else "day"
        calls.append((tf, url))
        val = by_tf[tf]
        if isinstance(val, Exception):
            raise val
        return _Resp(val)
    return get


_rget = naver.requests.get
month_rows = [(f"{2020 + i // 12}{i % 12 + 1:02d}28", 100 + i) for i in range(40)]
day_rows = [(f"2026{m:02d}{d:02d}", 50 + m) for m in range(1, 4) for d in (5, 20)]
try:
    naver.requests.get = _fake_get({"month": _xml(month_rows), "day": _xml(day_rows)})
    rows, tf, err = naver.fetch_monthly("005930")
    check("네이버 — 월봉 응답이 24달 이상이면 그대로 (일봉은 안 물음)",
          tf == "month" and err == "" and len(rows) == 40 and rows[0] == ["2020-01-28", 100.0]
          and [c[0] for c in calls] == ["month"] and "count=124" in calls[0][1])
    calls.clear()
    naver.requests.get = _fake_get({"month": _xml(month_rows[:5]), "day": _xml(day_rows)})
    rows, tf, err = naver.fetch_monthly("005930")
    check("네이버 — 월봉이 모자라면 일봉을 길게 받아 대신 (받은 방식 day)",
          tf == "day" and err == "" and len(rows) == 6 and [c[0] for c in calls] == ["month", "day"]
          and f"count={124 * 21}" in calls[1][1]
          and valband.monthly(rows) == [("2026-01", 51.0), ("2026-02", 52.0), ("2026-03", 53.0)])
    naver.requests.get = _fake_get({"month": naver.requests.ConnectionError("x"), "day": _xml(day_rows)})
    check("네이버 — 월봉 요청이 실패해도 일봉으로", naver.fetch_monthly("005930")[1] == "day")
    naver.requests.get = _fake_get({"month": _xml([]), "day": naver.requests.ConnectionError("x")})
    rows, tf, err = naver.fetch_monthly("005930")
    check("네이버 — 둘 다 실패하면 빈 줄 + 오류 글", rows == [] and tf == "" and "실패" in err)
    naver.requests.get = _fake_get({"month": _xml(month_rows), "day": _xml(day_rows)})
    many, how, errs2 = naver.fetch_monthly_many(["005930", "000660", "005930", ""])
    check("네이버 — 여러 종목 (같은 코드는 한 번)", set(many) == {"005930", "000660"}
          and how == {"005930": "month", "000660": "month"} and errs2 == {})
finally:
    naver.requests.get = _rget

print("\n== 수집기 — build_valband")
from tools import collect  # noqa: E402

P9 = ["pass"] * 9


def summ(t, name, v=None, d=True):
    row = {"t": t, "n": name, "y": 10, "c": [[c.key, "pass", "", "", ""] for c in buffett.CRITERIA]}
    if d:
        row["d"] = {"f": [[2024, 1]], "nd": 0, "end": "2025-12-31"}
    if v:
        row["v"] = v
    return row


def write(tmp, name, payload, made=None):
    text = universe.dump(payload)
    if made is not None:
        data = json.loads(text)
        data["made"] = made
        text = json.dumps(data, ensure_ascii=False)
    pathlib.Path(tmp, name).write_text(text, encoding="utf-8")


def read(tmp, name):
    return json.loads(pathlib.Path(tmp, name).read_text(encoding="utf-8"))


NOW_TS = dt.datetime(2026, 12, 9, 16, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp()
raw_px = [[f"{ym}-28", c] for ym, c in px]                       # 가짜 월봉 (위 손 계산 예와 같은 값)
fetched: list = []


def monthly_fn(market, tickers):
    fetched.append((market, list(tickers)))
    got = {t: raw_px for t in tickers if t != "NOPX"}
    return got, {t: ("month" if market == "kr" else "yahoo") for t in got}, {
        t: "못 받음" for t in tickers if t == "NOPX"}


with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "funnel_kr.json", {
        "screens": [summ("111111", "후보", V), summ("222222", "재무없음"), summ("005930", "삼성전자", V, d=False),
                    summ("333333", "월봉없음", V)],
        "rows": [{"t": "111111", "f": None, "p": {"cap": 20_000_000_000}, "c": {}},
                 {"t": "222222", "f": None, "p": {"cap": 1e10}, "c": {}},
                 {"t": "333333", "f": None, "p": {"cap": 1e10}, "c": {}, "v": {"pbr": {"x": 9}}}],
        "watch": [{"t": "005930", "f": {"c90": 0.1}}, {"t": "111111", "f": None}],
        "q_made": 1, "screen_rev": 6}, made=1_700_000_000)
    write(tmp, "chart_kr.json", {"rows": [{"ticker": "111111", "price": 200.0}, {"ticker": "005930", "price": 200.0},
                                          {"ticker": "333333", "price": 200.0}]})
    write(tmp, "universe_kr.json", {"members": [{"code": "005930", "cap": 200.0}, {"code": "999999", "cap": 5.0}]})
    write(tmp, "valpx.json", {"kr": {"OLD": valband.pack(px, NOW_TS)}})
    _orig = collect._valband_monthly
    collect._valband_monthly = lambda m, ts: monthly_fn(m, [t if t != "333333" else "NOPX" for t in ts])
    try:
        log = collect.build_valband(tmp, ("kr",), now=NOW_TS)
    finally:
        collect._valband_monthly = _orig
    fk = read(tmp, "funnel_kr.json")
    rows = {r["t"]: r for r in fk["rows"]}
    wrows = {w["t"]: w for w in fk["watch"]}
    check("깔때기 줄 — 재무 · 월봉 · 시총 · 주가가 다 있는 종목에 v (손 계산과 같은 PBR)",
          rows["111111"]["v"]["pbr"] == pos["pbr"] and rows["111111"]["v"]["fy"] == "2025-12-31"
          and rows["111111"]["v"]["at"] == int(NOW_TS))
    check("재무(v)가 없는 종목은 월봉도 안 받고 v 없음", "v" not in rows["222222"]
          and "222222" not in fetched[0][1])
    check("월봉을 못 받은 종목 — 지난 v 는 지움(묵은 값이 남지 않게)", "v" not in rows["333333"])
    check("관심 종목 줄 — 깔때기 밖(삼성전자)도 v: 시총은 후보 목록의 억 원 × 1e8",
          wrows["005930"]["v"]["pbr"]["x"] == 2.0 and wrows["111111"]["v"] == rows["111111"]["v"]
          and wrows["005930"]["f"] == {"c90": 0.1})
    check("관심 종목(111111 · 005930)을 먼저 물음 — 관심이 아닌 종목은 뒤",
          fetched[0] == ("kr", ["111111", "005930", "NOPX"]), str(fetched[0]))
    check("깔때기 파일의 만든 시각 · 다른 키는 그대로", fk["made"] == 1_700_000_000 and fk["q_made"] == 1
          and fk["screen_rev"] == 6 and len(fk["screens"]) == 4)
    vp = read(tmp, "valpx.json")
    check("valpx.json — 받은 종목만 · 대상에서 빠진 종목은 지움 · 받은 방식",
          set(vp["kr"]) == {"111111", "005930"} and vp["kr"]["111111"]["src"] == "month"
          and vp["kr"]["111111"]["m0"] == "2021-01" and vp["version"] == universe.VERSION)
    check("로그 — 대상 4 · 재무 3 · 물음 3 · 받음 2 · 오류 1 · 위치 2 · 관심 2/2",
          log["kr"]["targets"] == 4 and log["kr"]["fin"] == 3 and log["kr"]["asked"] == 3
          and log["kr"]["got"] == 2 and log["kr"]["err"] == 1 and log["kr"]["pos"] == 2
          and log["kr"]["watch"] == "2/2" and log["kr"]["how"] == {"month": 2} and log["kr"]["left"] == 1,
          str(log["kr"]))
    fetched.clear()
    log2 = collect.build_valband(tmp, ("kr",), monthly_fn=monthly_fn, now=NOW_TS + 3600)
    check("한 시간 뒤 — 이어 둔 월봉은 다시 안 묻고(못 받았던 종목만) 위치는 다시 계산",
          fetched == [("kr", ["333333"])] and log2["kr"]["pos"] == 3
          and read(tmp, "valpx.json")["kr"]["111111"]["at"] == int(NOW_TS))
    fetched.clear()
    collect.build_valband(tmp, ("kr",), monthly_fn=monthly_fn, now=NOW_TS + 8 * 86_400)
    check("8일 뒤 — 전부 다시 받음", fetched and set(fetched[0][1]) == {"111111", "005930", "333333"})
    fetched.clear()
    boom = collect.build_valband(tmp, ("kr",), monthly_fn=lambda m, ts: ({}, {}, {t: "막힘" for t in ts}),
                                 now=NOW_TS + 20 * 86_400)
    check("월봉이 전부 막혀도 지난 월봉으로 위치는 계산 (지금 값만 새로)",
          boom["kr"]["got"] == 0 and boom["kr"]["pos"] == 3 and boom["kr"]["left"] == 3)

with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "universe_us.json", {"screens": [summ("BRK.B", "Berkshire", V), summ("O", "Realty", V, d=False)]})
    write(tmp, "funnel_us.json", {"rows": [{"t": "BRK.B", "f": None, "p": {"cap": 20_000_000_000}, "c": {}}],
                                  "watch": [{"t": "O", "f": None}]})
    write(tmp, "chart_us.json", {"rows": [{"ticker": "BRK-B", "price": 200.0}, {"ticker": "O", "price": 200.0}]})
    asked_y: list = []
    _rm, _rc = yahoo.fetch_monthly, yahoo.fetch_market_cap
    yahoo.fetch_monthly = lambda syms, **kw: (asked_y.append(list(syms)) or ({s: raw_px for s in syms}, {}))
    yahoo.fetch_market_cap = lambda sym: 20_000_000_000.0 if sym == "O" else None
    try:
        lu = collect.build_valband(tmp, ("us",), now=NOW_TS)
    finally:
        yahoo.fetch_monthly, yahoo.fetch_market_cap = _rm, _rc
    fu = read(tmp, "funnel_us.json")
    check("미국 — 야후에는 BRK-B 로 묻고 결과는 심사 표기(BRK.B)로 · 차트 파일 주가도 표기 맞춤",
          asked_y == [["O", "BRK-B"]] and fu["rows"][0]["v"]["pbr"]["x"] == 2.0
          and set(read(tmp, "valpx.json")["us"]) == {"BRK.B", "O"}, str(asked_y))
    check("미국 — 깔때기 밖 관심 종목은 시가총액을 따로 받아 계산", fu["watch"][0]["v"]["pbr"]["x"] == 2.0
          and lu["us"]["watch"] == "1/1" and lu["us"]["how"] == {"yahoo": 2})

with tempfile.TemporaryDirectory() as tmp:
    check("깔때기 파일이 없으면 건너뜀 (오류 없음) · valpx.json 은 빈 묶음",
          collect.build_valband(tmp, ("kr", "us"), monthly_fn=monthly_fn, now=NOW_TS)["kr"] == "깔때기 파일 없음"
          and read(tmp, "valpx.json")["version"] == universe.VERSION)

col = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
check("수집기 — 심사 때 v 를 깔때기 줄 대상 + 관심 종목에만 · 맨 끝 단계 · 실패해도 수집은 그대로",
      "v = (valband.inputs(screen)" in col and "v = (valband.inputs(sc) if sc.ok" in col
      and col.index("bt = build_backtest(out_dir") < col.index("vb = build_valband(out_dir, markets)")
      and 'vb = {"skipped": f"{type(exc).__name__}' in col)
check("다시 심사 — 미국 SCREEN_REV 6 · 한국 KR_REV 6", buffett.SCREEN_REV == 6 and buffett_kr.KR_REV == 6)
y1 = pathlib.Path("../.github/workflows/collect.yml").read_text(encoding="utf-8")
y2 = pathlib.Path("tools/collect_workflow.yml").read_text(encoding="utf-8")
check("워크플로 — 지난 결과 꺼내기에 valpx.json (두 파일 같음)",
      y1 == y2 and "paper_portfolio.json valpx.json; do" in y1)
al = pathlib.Path("tools/alerts.py")
check("보유 정보는 안 씀 — 수집기 valband 단계에 PORTFOLIO · THESIS 없음",
      "PORTFOLIO" not in col[col.index("def build_valband"):] and "THESIS" not in col[col.index("def build_valband"):])

print("\n== 화면")
fr = {"f": {"c90": 0.02}, "p": {"cap": 2e10, "g": 0.05, "h": 0.1}, "c": {}, "v": pos}
cands = integrate.build([summ("111111", "후보")], {"111111": fr}, {}, {}, market="kr")
check("후보(안정형)에 val", len(cands) == 1 and cands[0].val == pos)
html = ui.render_candidate_cards(cands, 10)
check("후보 카드 — '과거 대비' 한 줄 (요약용 compact 에는 없음)",
      'class="ic-om ic-vb"' in html and "과거 대비(5.8년) — PBR 2.00배" in html
      and "과거 대비" not in ui.render_candidate_cards(cands, 10, compact=True))
check("v 가 없으면 줄 없음 (예전 파일)", "ic-vb" not in ui.render_candidate_cards(
    integrate.build([summ("111111", "후보")], {"111111": {k: x for k, x in fr.items() if k != "v"}}, {}, {},
                    market="kr"), 10))
g_s = {**summ("111111", "성장"), "gr": {"n": 10, "rev3": 0.3, "gm3": 0.6, "gm3p": 0.6, "op3": 0.4, "ocf3": 1e9,
                                         "fcfm": 0.2, "r40": 50.0, "sbcr": 0.01, "sbcf": 0.1, "de": 0.1, "nc": 1,
                                         "icov": 20.0}}
gc = integrate.build_growth([g_s], {"111111": fr}, {}, market="us")
check("성장형 후보에도 val", bool(gc) and gc[0].val == pos, str(len(gc)))
a = integrate.assess(summ("005930", "삼성전자", d=False), {"t": "005930", "f": {"c90": 0.1}, "v": pos}, None, "kr",
                     name="삼성전자", ticker="005930")
hc = ui.render_holding_checks([a])
check("내 종목 기준 점검 — 관심 종목 줄(가격 칸 없음)에도 한 줄", a.val == pos and 'class="hc-v"' in hc
      and "과거 대비(5.8년) — PBR 2.00배" in hc)
check("내 종목 — v 가 없으면 줄 없음", "hc-v" not in ui.render_holding_checks(
    [integrate.assess(summ("005930", "삼성전자", d=False), {"t": "005930", "f": None}, None, "kr")]))
check("깨진 v 는 무시", integrate._val({"v": {"x": 1}}) is None and integrate._val({"v": "x"}) is None
      and integrate._val(None) is None)
import theme  # noqa: E402

css = theme.build_css("kr")
check("CSS — 이익률 줄 바로 아래면 선을 겹쳐 긋지 않음 · 내 종목 줄", ".ic-om + .ic-vb" in css and ".hc-v {" in css)
app_src = pathlib.Path("app.py").read_text(encoding="utf-8")
check("설명 — 후보(안정형 · 성장형) · 내 종목 아래에 출처 · 기준 시각 · 한계",
      app_src.count("_valband_note(market,") == 3 and "그 달 종가</b>로 어림" in app_src
      and "주 1회 다시 받음" in app_src and "선행 아님" in app_src and "시가총액 · 주가 {_when_kst(" in app_src)

print("\n" + "=" * 54)
if FAILURES:
    print(f"실패 {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("전부 통과")
