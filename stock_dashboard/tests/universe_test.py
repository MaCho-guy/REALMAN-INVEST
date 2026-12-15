"""종목 발굴 후보를 규칙으로 — 목록 해석 · 전수 심사 파일 · 수집기 단계 · 화면.

    python tests/universe_test.py

통신은 하지 않습니다. 표·응답 모양은 2026-11-12 실제 응답(설정 → 진단 →
'발굴 후보 출처 확인')에서 가져왔습니다.
"""
from __future__ import annotations

import ast
import copy
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")
sys.path.insert(0, "tools")

import buffett  # noqa: E402
import components as ui  # noqa: E402
import config  # noqa: E402
import demo as demo_mod  # noqa: E402
import kr_screen  # noqa: E402
import chart_signals  # noqa: E402
import funnel  # noqa: E402
import universe  # noqa: E402
from sources import universe_src  # noqa: E402

FAILURES: list[str] = []
app_src = pathlib.Path("app.py").read_text(encoding="utf-8")


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


print("\n=== S&P 500 · 나스닥100 표 (위키백과) ===")
# 실제 응답의 줄 모양 그대로 (속성이 많이 붙어 옵니다)
SP = ('<table class="wikitable sortable" id="constituents"><tbody><tr>'
      '<th id="mwJA"><a rel="mw:WikiLink" href="x" title="Ticker symbol">Symbol</a></th> '
      '<th id="mwJg">Security</th><th id="mwJw"><a href="x">GICS</a> Sector</th>'
      '<th>GICS Sub-Industry</th><th>Headquarters Location</th><th>Date added</th>'
      '<th><a href="x">CIK</a></th><th>Founded</th></tr>'
      '<tr><td id="mwMA"><a rel="mw:ExtLink nofollow" href="https://www.nyse.com/quote/XNYS:MMM" '
      'data-mw=\'{"parts":[{"template":{"target":{"wt":"NyseSymbol"},"params":{"1":{"wt":"MMM"}}}}]}\'>'
      'MMM</a></td> <td><a href="x" title="3M">3M</a></td> <td>Industrials</td> '
      '<td>Industrial Conglomerates</td> <td><a href="x">Saint Paul, Minnesota</a></td> '
      '<td>1957-03-04</td> <td>0000066740</td> <td>1902</td></tr>'
      '<tr><td><a href="x">BRK.B</a></td><td><a>Berkshire Hathaway</a></td><td>Financials</td>'
      '<td>Multi-Sector Holdings</td><td>Omaha, Nebraska</td><td>2010-02-16</td>'
      '<td>0001067983</td><td>1839</td></tr>'
      '<tr><td><a href="x">MMM</a></td><td>중복</td><td>x</td><td>x</td><td>x</td><td>x</td>'
      '<td>1</td><td>x</td></tr>'
      '</tbody></table><table id="changes"><tr><td>ZZZ</td></tr></table>')
rows = universe.parse_index_table(SP)
check("티커 · 이름 · 업종 · CIK · 세부 업종", rows[0] == {
    "ticker": "MMM", "name": "3M", "sector": "Industrials", "cik": 66740,
    "sub": "Industrial Conglomerates"}, str(rows[:1]))
check("점이 든 티커 · 같은 티커는 한 번 · 다른 표는 안 읽음",
      [r["ticker"] for r in rows] == ["MMM", "BRK.B"] and rows[1]["cik"] == 1067983)
NDX = ('<table class="wikitable sortable" id="constituents"><tr><th>Ticker</th><th>Company</th>'
       '<th>ICB Industry</th><th>ICB Subsector</th></tr>'
       '<tr><td>ADBE</td><td><a>Adobe Inc.</a></td><td>Technology</td><td>Software</td></tr>'
       '<tr><td>ASML</td><td><a>ASML Holding</a></td><td>Technology</td><td>Semis</td></tr></table>')
nd = universe.parse_index_table(NDX)
check("칸 순서가 달라도 머리글로 찾는다 (CIK 칸이 없으면 None)",
      [r["ticker"] for r in nd] == ["ADBE", "ASML"] and nd[0]["cik"] is None
      and nd[0]["name"] == "Adobe Inc." and nd[0]["sector"] == "Technology")
NOID = ('<table class="wikitable"><tr><th>Year</th><th>Change</th></tr><tr><td>2025</td><td>x</td></tr></table>'
        '<table class="wikitable sortable"><tr><th>Company</th><th>Ticker</th><th>GICS Sector</th></tr>'
        + "".join(f"<tr><td><a>회사{i}</a></td><td>N{i}</td><td>Tech</td></tr>" for i in range(60))
        + '</table><table><tr><th>Ticker</th></tr><tr><td>ZZ</td></tr></table>')
no = universe.parse_index_table(NOID)
check("id 가 없어도 티커 칸이 있는 가장 큰 표를 읽는다 (칸 순서도 달라도)",
      len(no) == 60 and no[0] == {"ticker": "N0", "name": "회사0", "sector": "Tech", "cik": None},
      str(no[:1]))
check("표가 없으면 빈 목록", universe.parse_index_table("<html>없음</html>") == []
      and universe.parse_index_table("") == [])
check("업종 우리말 이름", universe.sector_label("Consumer Staples") == "필수소비재"
      and universe.sector_label("") == "분류 없음" and universe.sector_label("X") == "X")


class Resp:
    def __init__(self, text="", payload=None, status=200):
        self.text, self._p, self.status_code = text, payload, status
        self.content = (text or json.dumps(payload or "")).encode()

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._p


def big_table(n, prefix="T"):
    body = "".join(f"<tr><td>{prefix}{i}</td><td>회사{i}</td><td>Industrials</td><td>x</td>"
                   f"<td>x</td><td>x</td><td>{1000 + i}</td><td>x</td></tr>" for i in range(n))
    return ('<table id="constituents"><tr><th>Symbol</th><th>Security</th><th>GICS Sector</th>'
            "<th>GICS Sub-Industry</th><th>HQ</th><th>Date added</th><th>CIK</th><th>Founded</th></tr>"
            + body + "</table>")


def us_get(ndx_ok=True, sp_n=500):
    def get(url, headers=None, timeout=None):
        if "S%26P_500" in url:
            return Resp(big_table(sp_n))
        if not ndx_ok:
            return Resp("", status=500)
        if url.endswith("/Nasdaq-100"):
            # 지수 문서에는 구성 종목 표가 없다 (2026-11-12 실제) — 연도별 표뿐
            return Resp('<table class="wikitable"><tr><th>Year</th><th>Closing level</th></tr>'
                        "<tr><td>2025</td><td>1</td></tr></table>")
        # 목록 문서 — 실제 칸 순서: Ticker · Company · ISIN · ICB Industry · ICB Subsector
        return Resp('<table class="wikitable sortable"><tr><th>Ticker</th><th>Company</th>'
                    "<th>ISIN</th><th>ICB Industry</th><th>ICB Subsector</th></tr>"
                    + "".join(f"<tr><td>{t}</td><td>n</td><td>US0</td><td>Technology</td><td>x</td></tr>"
                              for t in [f"T{i}" for i in range(90)] + ["NQ1", "NQ2"]) + "</table>")
    return get


members, rules = universe_src.fetch_us_members(us_get())
check("S&P 500 + 나스닥100 에만 있는 종목", len(members) == 502
      and rules["S&P 500 구성 종목"]["n"] == 500
      and rules["나스닥100 에만 있는 종목"]["n"] == 2 and all(m["index"] for m in members))
check("나스닥100 은 목록 문서에서 읽고, 업종 이름을 S&P 500 쪽에 맞춘다",
      [m["sector"] for m in members if m["ticker"] in ("NQ1", "NQ2")] == ["Information Technology"] * 2
      and universe_src.NDX_URLS[0].endswith("List_of_NASDAQ-100_companies"))
members, rules = universe_src.fetch_us_members(us_get(ndx_ok=False))
check("나스닥100 을 못 받으면 빼고 가되 그렇게 적는다", len(members) == 500
      and any("못 받아 제외" in k for k in rules))
try:
    universe_src.fetch_us_members(us_get(sp_n=40))
    check("S&P 500 이 너무 적게 오면 실패", False)
except universe_src.UniverseError:
    check("S&P 500 이 너무 적게 오면 실패 (조용히 40종목으로 가지 않음)", True)

print("\n=== 네이버 종목 목록 (지수 구성 종목 · 시가총액 순위) ===")


def item(code, name, kind="stock", cap="1,234"):
    return {"stockType": "domestic", "stockEndType": kind, "itemCode": code,
            "stockName": name, "marketValue": cap, "closePrice": "1,000"}


got = universe.parse_naver_stocks({"stocks": [item("005930", "삼성전자", cap="12,131,028"),
                                              item("069500", "KODEX 200", "etf")],
                                   "totalCount": "2496"})
check("시가총액 순위 — ETF 제외 · 억 원", got == [{"code": "005930", "name": "삼성전자",
                                           "cap": 12131028.0}], str(got))
check("지수 구성 종목은 목록으로 온다", universe.parse_naver_stocks([item("000660", "SK하이닉스")])[0]["code"] == "000660")
check("빈 응답 · 이상한 모양", universe.parse_naver_stocks([]) == [] and universe.parse_naver_stocks(None) == []
      and universe.parse_naver_stocks("x") == [])
check("보통주만 — 우선주 · 스팩 제외",
      universe.is_common_stock("005930", "삼성전자") and not universe.is_common_stock("005935", "삼성전자우")
      and not universe.is_common_stock("123450", "어느제1호스팩") and not universe.is_common_stock("00593K", "x"))


def kr_get(kospi_index=True, kosdaq_index=False):
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        page = int(url.split("page=")[1].split("&")[0])
        if "/index/KPI200/" in url:
            if not kospi_index:
                return Resp("")
            base = (page - 1) * 100
            return Resp(payload=[item(f"{base + i:05d}0", f"코스피{base + i}") for i in range(100)]
                        if page <= 2 else [])
        if "/index/" in url:
            return Resp("") if not kosdaq_index else Resp(
                payload=[item(f"9{(page - 1) * 100 + i:04d}0", f"코닥{i}") for i in range(100)]
                if page <= 2 else [])
        market = "KOSPI" if "/KOSPI?" in url else "KOSDAQ"
        base = (page - 1) * 100
        rows = []
        for i in range(100):
            n = base + i
            kind = "etf" if i % 4 == 3 else "stock"
            code = f"{'1' if market == 'KOSPI' else '2'}{n:04d}{'5' if i % 10 == 1 else '0'}"
            rows.append(item(code, f"{market}{n}", kind))
        return Resp(payload={"stocks": rows, "totalCount": "2496"})
    get.calls = calls
    return get


g = kr_get()
members, rules = universe_src.fetch_kr_members(g)
check("코스피는 구성 종목 200 · 코스닥은 시가총액 상위 150 (구성 종목이 안 올 때)",
      rules.get("코스피200 구성 종목", {}).get("n") == 200
      and rules.get("코스닥 시가총액 상위 150", {}).get("n") == 150 and len(members) == 350,
      str(rules))
check("규칙에 어떤 방식인지 적는다", rules["코스피200 구성 종목"]["how"] == "index"
      and rules["코스닥 시가총액 상위 150"]["how"] == "cap")
kq = [m for m in members if m["market"] == "KOSDAQ"]
check("시가총액 순위에서는 ETF · 우선주를 건너뛰고 채운다",
      len(kq) == 150 and all(m["code"].endswith("0") for m in kq))
members, rules = universe_src.fetch_kr_members(kr_get(kospi_index=False))
check("코스피 구성 종목도 못 받으면 시가총액 상위 200", "코스피 시가총액 상위 200" in rules
      and len([m for m in members if m["market"] == "KOSPI"]) == 200)
members, rules = universe_src.fetch_kr_members(kr_get(kosdaq_index=True))
check("코스닥 구성 종목이 오면 그것을 쓴다", "코스닥150 구성 종목" in rules)

print("\n=== 합치기 · 규칙 문장 · 저장 ===")
merged = universe.merge_members(
    [{"ticker": "AAA", "name": "에이", "sector": "Energy", "cik": 1}, {"ticker": "MSFT", "name": "Microsoft", "cik": 2}],
    extra=[{"ticker": "MSFT", "name": ""}, {"ticker": "CRCL", "name": ""}])
by = {m["ticker"]: m for m in merged}
check("관심종목이 지수에도 있으면 지수 종목으로 (이름 · CIK 를 채움)",
      by["MSFT"]["index"] is True and by["MSFT"]["name"] == "Microsoft" and by["MSFT"]["cik"] == 2)
check("지수에 없는 관심종목은 index=False", by["CRCL"]["index"] is False and len(merged) == 3)
check("파일에 '관심종목' 표시를 따로 싣지 않는다", all("held" not in m for m in merged))
pay = {"rules": {"S&P 500 구성 종목": {"n": 2}, "나스닥100 에만 있는 종목": {"n": 0}},
       "members": merged}
check("규칙 문장 — 더하면 전체", universe.rule_text("us", pay)
      == "S&P 500 구성 종목 2 + 나스닥100 에만 있는 종목 0 + 관심종목 1 = 3종목", universe.rule_text("us", pay))
text = universe.dump({"rules": {}, "members": [], "screens": []})
back = universe.parse(text)
check("저장했다 읽으면 버전 · 만든 시각", back["version"] == universe.VERSION
      and abs(back["made"] - time.time()) < 5)
check("깨진 파일 · 다른 버전은 빈 묶음", universe.parse("{x") == {} and universe.parse('{"version":99}') == {}
      and universe.parse("[]") == {})
check("나이(시간)", abs(universe.age_hours({"made": time.time() - 7200}) - 2.0) < 0.01
      and universe.age_hours({}) is None)

print("\n=== 심사 결과를 파일로 — 판정만 남기고 되살린다 ===")
demo_screens, _e = demo_mod.demo_screens()
src0 = next(s for s in demo_screens.values() if s.ok)
row = json.loads(json.dumps(buffett.to_summary(src0, s="Industrials"), ensure_ascii=False))
back = buffett.from_summary(row)
check("통과 수 · 연도 수 · 업종", back.ok and back.passed_count == src0.passed_count
      and back.year_count == src0.year_count and back.sector == "Industrials")
check("화면에 그리면 원본과 같다", ui.render_screen(back) == ui.render_screen(src0))
check("연도별 숫자는 싣지 않는다 (파일 크기)", len(json.dumps(row, ensure_ascii=False)) < 1500
      and "years" not in row)
bad = next((s for s in demo_screens.values() if not s.ok), None)
if bad is not None:
    b2 = buffett.from_summary(buffett.to_summary(bad))
    check("실패한 심사는 실패로 되살아난다", not b2.ok and b2.error == bad.error)
check("이상한 줄은 건너뛴다", buffett.from_summary({}) is None and buffett.from_summary("x") is None
      and buffett.from_summary({"t": "X", "c": [["없는기준", "pass"], ["roe", "이상"]]}).checks == [])
prof = kr_screen.VolProfile("005930", "삼성전자", bars=250, price=207500.0, vol_long=41.23456789,
                            ret_3m=-12.5)
d = universe.profile_to_dict(prof)
check("프로파일 — 빈 칸은 빼고 소수는 줄임", "high_52w" not in d and d["vol_long"] == 41.2346)
back_p = universe.restore(kr_screen.VolProfile, [d, {"ticker": "X", "모르는칸": 1}, "x", {}])
check("되살리기 — 모르는 칸은 버리고 이상한 줄은 건너뜀",
      len(back_p) == 2 and back_p[0].price == 207500.0 and back_p[0].ret_3m == -12.5
      and back_p[1].ticker == "X")

print("\n=== 수집기 — 미국 전수 심사 ===")
import collect  # noqa: E402
# 11/17 — 선행 EPS 다시 묻기의 20초 쉬기(collect.EPS_RETRY_WAIT)를 테스트에서만 0 으로.
# eps_fn 을 안 넣은 깔때기 검사가 야후(셸에서 막힘)를 물은 뒤 회차마다 20초씩 기다려
# 이 파일 하나가 약 2분 걸렸습니다. 수집기 동작은 그대로입니다.
collect.EPS_RETRY_WAIT = 0.0

real_screen_company = buffett.screen_company


def fake_screen_company(ticker, facts, *, years=10, th=None):
    s = copy.copy(src0)
    s.ticker, s.name = ticker, f"이름 {ticker}"
    return s


def members_fn():
    ms = [{"ticker": f"T{i}", "name": f"회사{i}", "sector": "Energy", "cik": 100 + i, "index": True}
          for i in range(95)]
    ms += [{"ticker": "GOOGL", "name": "Alphabet A", "sector": "Communication Services",
            "cik": 7, "index": True},
           {"ticker": "GOOG", "name": "Alphabet C", "sector": "Communication Services",
            "cik": 7, "index": True},
           {"ticker": "ASML", "name": "ASML", "sector": "Technology", "cik": None, "index": True}]
    return ms, {"S&P 500 구성 종목": {"n": 97}, "나스닥100 에만 있는 종목": {"n": 1}}


batches = []


def facts_fn(ciks):
    batches.append(len(ciks))
    out = {t: object() for t in ciks if t != "T3"}
    return out, ({"T3": "HTTP 404"} if "T3" in ciks else {})


buffett.screen_company = fake_screen_company
try:
    with tempfile.TemporaryDirectory() as out:
        r = collect.build_universe_us(None, out, members_fn=members_fn,
                                      ticker_map_fn=lambda ua: {"MSFT": 789019, "CRCL": 5},
                                      facts_fn=facts_fn)
        data = universe.parse(pathlib.Path(out, "universe_us.json").read_text(encoding="utf-8"))
        tick = [s["t"] for s in data["screens"]]
        watch = set(config.watchlist_us_tickers())
        check("지수 종목 + 관심종목을 심사", r["n"] == len(tick) and "T0" in tick and "MSFT" in tick, str(r))
        check("묶음으로 나눠 받는다 (원본을 다 들고 있지 않게)",
              len(batches) >= 3 and max(batches) <= config.UNIVERSE_US_BATCH, str(batches))
        check("같은 회사의 다른 주식은 한 번만 (GOOG / GOOGL)",
              ("GOOG" in tick) + ("GOOGL" in tick) == 1
              and sum(1 for m in data["members"] if m["ticker"] in ("GOOG", "GOOGL")) == 1)
        check("CIK 가 없는 종목 · 못 받은 종목은 이유와 함께", "ASML" in data["errors"]
              and data["errors"]["T3"] == "HTTP 404" and "T3" not in tick)
        check("업종과 이름이 따라온다", next(s for s in data["screens"] if s["t"] == "T0")["s"] == "Energy"
              and next(s for s in data["screens"] if s["t"] == "T0")["n"] == "회사0")
        check("파일에 '관심종목' 표시가 없다 — index 만",
              all(set(m) <= {"ticker", "name", "sector", "index"} for m in data["members"])
              and any(not m["index"] for m in data["members"]) == bool(
                  watch - {"GOOGL"} - {f"T{i}" for i in range(95)}))
        before = len(batches)
        r2 = collect.build_universe_us(None, out, members_fn=members_fn, facts_fn=facts_fn,
                                       ticker_map_fn=lambda ua: {}, min_keep=10)
        r2b = collect.build_universe_us(None, out, members_fn=members_fn, facts_fn=facts_fn,
                                        ticker_map_fn=lambda ua: {})
        check("지난 파일이 너무 작으면(반쪽짜리) 새것이어도 다시 한다", not r2b.get("kept"))
        before = len(batches)
        check("방금 만든 파일이 있으면 다시 묻지 않는다 (하루 한 번)",
              r2.get("kept") and r2.get("n", 0) > 50, str(r2))
        r3 = collect.build_universe_us(None, out, members_fn=members_fn, facts_fn=facts_fn,
                                       ticker_map_fn=lambda ua: {}, force=True)
        check("강제로는 다시 한다", not r3.get("kept") and len(batches) > before)
        bad = json.loads(pathlib.Path(out, "universe_us.json").read_text(encoding="utf-8"))
        bad["rules"]["나스닥100 (목록을 못 받아 제외)"] = {"n": 0, "how": "실패: UniverseError"}
        pathlib.Path(out, "universe_us.json").write_text(json.dumps(bad), encoding="utf-8")
        before = len(batches)
        r3b = collect.build_universe_us(None, out, members_fn=members_fn, facts_fn=facts_fn,
                                        ticker_map_fn=lambda ua: {}, min_keep=10)
        check("지난번에 목록 하나를 못 받았으면 새 파일이어도 다시 한다",
              not r3b.get("kept") and len(batches) > before)
        oldrev = json.loads(pathlib.Path(out, "universe_us.json").read_text(encoding="utf-8"))
        check("파일에 재무 읽는 방식의 판(screen_rev)을 적는다",
              oldrev.get("screen_rev") == buffett.SCREEN_REV)
        oldrev["screen_rev"] = buffett.SCREEN_REV - 1
        pathlib.Path(out, "universe_us.json").write_text(json.dumps(oldrev), encoding="utf-8")
        before = len(batches)
        r3c = collect.build_universe_us(None, out, members_fn=members_fn, facts_fn=facts_fn,
                                        ticker_map_fn=lambda ua: {}, min_keep=10)
        check("읽는 방식이 바뀌었으면 새 파일이어도 다시 심사한다",
              not r3c.get("kept") and len(batches) > before)

        def boom():
            raise universe_src.UniverseError("표에서 40종목만")

        old = json.loads(pathlib.Path(out, "universe_us.json").read_text(encoding="utf-8"))
        old["made"] = int(time.time() - 40 * 3600)
        pathlib.Path(out, "universe_us.json").write_text(json.dumps(old), encoding="utf-8")
        r4 = collect.build_universe_us(None, out, members_fn=boom, facts_fn=facts_fn)
        kept = universe.parse(pathlib.Path(out, "universe_us.json").read_text(encoding="utf-8"))
        check("목록을 못 받으면 지난 파일을 그대로 둔다 (손으로 고른 목록으로 바꾸지 않음)",
              r4.get("skipped") and r4.get("kept") and len(kept["screens"]) == len(old["screens"]))
    with tempfile.TemporaryDirectory() as out:
        r5 = collect.build_universe_us(None, out, members_fn=boom, facts_fn=facts_fn)
        check("지난 파일도 없으면 파일을 만들지 않는다",
              r5.get("skipped") and not os.path.exists(os.path.join(out, "universe_us.json")))
finally:
    buffett.screen_company = real_screen_company

print("\n=== 수집기 — 한국 전수 심사 ===")
kr_members = ([{"code": f"{i:05d}0", "name": f"코스피{i}", "cap": 1000.0 - i, "market": "KOSPI",
                "index": True} for i in range(20)]
              + [{"code": "005930", "name": "삼성전자", "cap": 12131028.0, "market": "KOSPI",
                  "index": True}])


class KrApp:
    def __init__(self, drop=0):
        self.drop, self.seen = drop, {}

    def kr_vol_profiles_for(self, cands):
        self.seen["vol"] = list(cands)
        use = cands[self.drop:]
        profs, _errs = demo_mod.demo_kr_vol_profiles(use)
        return profs, {c: "네이버 실패" for c, _n in cands[:self.drop]}

    def kr_value_rows_for(self, cands, *, yahoo_fallback=True):
        self.seen["fallback"] = yahoo_fallback
        return demo_mod.demo_kr_value_rows(cands)


with tempfile.TemporaryDirectory() as out:
    kapp = KrApp()
    r = collect.build_universe_kr(kapp, out, members_fn=lambda: (
        kr_members, {"코스피200 구성 종목": {"n": 21, "how": "index"}}))
    data = universe.parse(pathlib.Path(out, "universe_kr.json").read_text(encoding="utf-8"))
    codes = [m["code"] for m in data["members"]]
    watch_kr = [c for c, _n in config.watchlist_kr()]
    check("지수 종목 + 관심종목", set(watch_kr) <= set(codes) and "000000" in codes
          and len(codes) == len(set(codes)), str(r))
    check("일봉 프로파일 · 투자지표가 종목 수만큼", len(data["profiles"]) == len(codes)
          and len(data["values"]) == len(codes))
    check("전수 심사에서는 야후로 다시 묻지 않는다 (종목당 1~2초)", kapp.seen["fallback"] is False)
    profs = universe.restore(kr_screen.VolProfile, data["profiles"])
    vals = universe.restore(kr_screen.ValueRow, data["values"])
    same, _se = demo_mod.demo_kr_vol_profiles([(m["code"], m["name"]) for m in data["members"]])
    check("되살린 프로파일로 스크리너를 돌리면 원본과 같은 종목",
          [h.ticker for h in kr_screen.relative_strength_hits(profs)]
          == [h.ticker for h in kr_screen.relative_strength_hits(same)]
          and [h.ticker for h in kr_screen.value_hits(vals)]
          == [h.ticker for h in kr_screen.value_hits(
              demo_mod.demo_kr_value_rows([(m["code"], m["name"]) for m in data["members"]]))])
    check("규칙 문장", "코스피200 구성 종목 21" in universe.rule_text("kr", data)
          and universe.rule_text("kr", data).endswith(f"= {len(codes)}종목"),
          universe.rule_text("kr", data))
    kapp2 = KrApp(drop=len(codes))
    r2 = collect.build_universe_kr(kapp2, out, members_fn=lambda: (kr_members, {"x": {"n": 21}}))
    kept = universe.parse(pathlib.Path(out, "universe_kr.json").read_text(encoding="utf-8"))
    check("일봉을 절반도 못 받으면 지난 파일을 둔다", r2.get("skipped") and r2.get("kept")
          and len(kept["profiles"]) == len(codes))

src = pathlib.Path("tools/collect.py").read_text(encoding="utf-8")
wf = pathlib.Path("tools/collect_workflow.yml").read_text(encoding="utf-8")
check("수집기가 전수 심사를 돈다 (실패해도 스냅샷은 올라감)",
      "build_universe(app, args.out" in src and "전수 심사 단계 실패" in src)
check("워크플로 — 지난 전수 심사 파일을 꺼내 둔다",
      "universe_us.json universe_kr.json" in wf and 'git show "FETCH_HEAD:$f"' in wf
      and wf.index('git show "FETCH_HEAD:$f"') < wf.index("tools/collect.py --out"))
check("워크플로 — 시간 한도를 늘림 (주 1회 한국 심사 33분)", "timeout-minutes: 70" in wf)

print("\n=== 화면 — 전수 심사 결과로 그린다 ===")
_names = ("_discover_us", "_discover_kr", "_universe_or_none", "_universe_line",
          "_fallback_note", "_criteria_block", "_kr_quality_block", "_stage_now",
          "_kr_trade_hits", "_when_kst")   # 2026-11-13 거래 스크리너 순위 기준 · 품질 연결
_fns = [n for n in ast.parse(app_src).body
        if isinstance(n, ast.FunctionDef) and n.name in _names]
# 11/17 깔때기 카드 설명 상수 — app 을 import 하지 않고 소스에서 값을 꺼냄
_FUNNEL_LEGEND_SRC = next(
    ast.literal_eval(n.value) for n in ast.parse(app_src).body
    if isinstance(n, (ast.Assign, ast.AnnAssign))
    and getattr((n.targets[0] if isinstance(n, ast.Assign) else n.target), "id", "") == "_FUNNEL_CARD_LEGEND")


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSt:
    def __init__(self, sector="", q=None, choice=None, pick=None, url_stage=None):
        self.md, self.exp, self._sector, self._q, self.choice = [], [], sector, q, choice
        self.sector_opts = None
        self.pick_opts, self._pick, self.session_state = None, pick, {}
        self.query_params = {"stage": url_stage} if url_stage else {}
        self.seg = {}

    def markdown(self, html, **k):
        self.md.append(html)

    def columns(self, spec):
        return [_Ctx() for _ in spec]

    def slider(self, label, lo, hi, value, key=None):
        return self._q or value

    def selectbox(self, label, opts, key=None, format_func=None, index=0):
        if key and key.endswith("_pick"):          # 자세히 볼 종목 — 기본은 1위
            self.pick_opts = [format_func(o) for o in opts]
            return self._pick or opts[0]
        self.sector_opts = [format_func(o) for o in opts]
        return self._sector

    def toggle(self, label, value=False, key=None, **_kw):
        return value

    def expander(self, label, expanded=False):
        self.exp.append(label)
        return _Ctx()

    def segmented_control(self, label, keys, default=None, key=None, format_func=None,
                          label_visibility=None):
        self.seg[key] = (label, [format_func(k) for k in keys], label_visibility)
        return self.choice or default


def _mk(ticker, verdicts):
    return buffett.from_summary({"t": ticker, "n": ticker, "y": 10,
                                 "c": [[c.key, v, "", "", ""] for c, v in zip(buffett.CRITERIA, verdicts)]})


_mk0 = _mk("MIX", ["pass"] * 7 + ["fail", "unknown"])
_all0 = _mk("ALL", ["pass"] * 9)


def us_payload(n=120):
    screens = []
    base = [s for s in demo_screens.values() if s.ok]
    sect = ["Consumer Staples", "Utilities", "Information Technology"]
    for i in range(n):
        s = copy.copy(base[i % len(base)])
        s.ticker, s.name = (f"U{i}" if i else "MSFT"), f"Company {i}"
        screens.append(buffett.to_summary(s, s=sect[i % 3]))
    members = ([{"ticker": s["t"], "name": s["n"], "sector": s["s"], "index": True} for s in screens]
               + [{"ticker": "ASML", "name": "ASML", "index": True},
                  {"ticker": "CRCL", "name": "", "index": False}])
    return json.loads(universe.dump({
        "rules": {"S&P 500 구성 종목": {"n": n}, "나스닥100 에만 있는 종목": {"n": 1}},
        "members": members, "screens": screens,
        "errors": {"ASML": "CIK 를 찾지 못했습니다", "CRCL": "HTTP 404"}}))


def run(market, payload, funnel_payload=None, kr_funnel=None, **kw):
    st = FakeSt(**kw)
    calls = {"fallback": 0}

    def load_universe(m, use_demo):
        if m == "funnel_us":
            return funnel_payload or {}
        if m == "funnel_kr":
            return kr_funnel or {}
        if isinstance(payload, Exception):
            raise payload
        return payload

    def soft_main(loader, use_demo, *rest, what="", secs=""):
        calls["fallback"] += 1
        return demo_mod.demo_screens()

    def kr_vol(use_demo):
        calls["fallback"] += 1
        c = list(config.screen_kr_candidates())
        return demo_mod.demo_kr_vol_profiles(c)

    import html as _h
    import buffett_kr as _bkr
    ns = {"st": st, "ui": ui, "config": config, "buffett": buffett, "kr_screen": kr_screen,
          "buffett_kr": _bkr, "funnel": funnel, "chart_signals": chart_signals,
          "integrate": __import__("integrate"),
          "_FUNNEL_CARD_LEGEND": _FUNNEL_LEGEND_SRC,
          "universe": universe, "dt": dt, "KST": ZoneInfo("Asia/Seoul"),
          "_esc_plain": lambda t: _h.escape(str(t), quote=True),
          "load_universe": load_universe, "_soft_main": soft_main, "load_screens": None,
          "load_kr_vol_profiles": kr_vol,
          "load_kr_value_rows": lambda use_demo: demo_mod.demo_kr_value_rows(
              list(config.screen_kr_candidates())),
          "load_kr_companies": lambda *a: {}, "load_news": lambda *a: {},
          "dart": type("D", (), {"key_fingerprint": staticmethod(lambda: "")}),
          "runner": type("R", (), {"cli_info": staticmethod(lambda: None)}),
          "_render_skill_buttons": lambda *a: None}
    exec(compile(ast.Module(body=_fns, type_ignores=[]), "app.py", "exec"), ns)
    if market == "us":
        ns["_discover_us"](False)
    else:   # 2026-11-13 두 탭으로 나뉨 — 둘 다 그려 봅니다
        ns["_discover_kr"](False, part="funnel")
        ns["_discover_kr"](False, part="screener")
    return st, "".join(st.md), calls


st_, html, calls = run("us", us_payload())
check("파일이 있으면 그 결과로 — 직접 받지 않는다", calls["fallback"] == 0 and "fn-cards" in html)
check("후보를 어떻게 정했는지 화면에 (꺼도 보이는 줄)",
      'class="dash-legend"' in html and "S&amp;P 500 구성 종목 120 + 나스닥100 에만 있는 종목 1 + 관심종목 1 = 122종목" in html
      and "&amp;amp;" not in html
      and "심사 " in html and "위키백과" in html, "")
check("단계별로 남은 종목 — 후보 → 재무 받음 → 통과", "단계별로 남은 종목" in html
      and ">122<" in html and ">120<" in html and "빠진 종목 2개" in html)
check("업종별 통과 수", "dash-sectpass" in html and "필수소비재" in html and "유틸리티" in html)
check("업종을 고를 수 있다 (종목 수와 함께)", st_.sector_opts[0] == "전체 (120)"
      and any(o.startswith("필수소비재 (40)") for o in st_.sector_opts), str(st_.sector_opts))
# 11/17 표 → 카드: '표' = 카드 묶음(fn-cards) 하나, 줄 = 카드 한 장
tables = [t for t in html.split('fn-cards">')[1:]]
QMIN = config.DISCOVER_QUALITY_MIN
n_pass = sum(1 for x in us_payload()["screens"]
             if sum(1 for c in x["c"] if c[1] == "pass") >= QMIN)
check("통과 기본선은 9개 중 7개 (2026-11-12 사용자 지정)", QMIN == 7
      and f"{QMIN}개 이상 통과" in html)
check("첫 표는 20줄까지 · 나머지는 접어 둠",
      tables and tables[0].count('fn-card"') == min(n_pass, config.DISCOVER_US_ROWS)
      and (n_pass <= config.DISCOVER_US_ROWS
           or any(e.startswith("나머지 통과 종목") for e in st_.exp)),
      f"통과 {n_pass} · 카드 {[t.count('fn-card\"') for t in tables]}")
check("순위 + 순위의 근거('판정 n 중 m')가 카드에 있다",
      '<span class="pk-n">1</span>' in tables[0] and 'ic-note">미달 ' in tables[0]
      and "판정된 기준 중 통과 비율" in html)
_one = ui.render_screen_table([_mk0], buffett.CRITERIA, rank_from=1)
import re as _re
_miss = _re.search(r'<td class="sc-miss"[^>]*>(.*?)</td>', _one)
check("좁은 화면용 '걸린 기준' 한 줄 — 통과가 아닌 것만",
      _miss and _miss.group(1).count(" · ") == 1 and _miss.group(1).startswith("✗ ")
      and "? " in _miss.group(1) and 'data-l="걸린 기준"' in _one
      and "전부 통과" in ui.render_screen_table([_all0], buffett.CRITERIA, rank_from=1),
      _miss.group(1) if _miss else _one[:200])
import theme as _theme
_css = _theme.build_stack_rules()
_src_css = open(_theme.__file__, encoding="utf-8").read()
check("좁은 화면에서는 기준 9칸을 숨기고 한 줄만 보인다",
      "table.dash-stk.dash-sctable td.mk { display: none !important; }" in _css
      and "table.dash-stk.dash-sctable td.sc-miss { display: flow-root !important; }" in _css
      and "table.dash-sctable .sc-miss {{ display: none; }}" in _src_css)
check("자세히 보기는 한 칸 — 종목마다 접는 칸을 늘어놓지 않는다",
      st_.pick_opts and st_.pick_opts[0].startswith("1위 · ")
      and len(st_.pick_opts) == n_pass
      and not any(" 통과" in e and "/" in e and "·" in e and "나머지" not in e
                  and "보류" not in e and "미달" not in e for e in st_.exp), str(st_.exp))
check("내 관심종목에 ★", "★ 관심" in html)
st2, html2, _c = run("us", us_payload(), sector="Utilities")
check("업종으로 좁히면 그 업종만", "유틸리티" in html2 and "dash-sectpass" not in html2
      and all("필수소비재" not in t for t in html2.split('fn-cards">')[1:]))
st3, html3, _c = run("us", us_payload(), q=9)
n9 = sum(1 for s in us_payload()["screens"]
         if sum(1 for c in s["c"] if c[1] == "pass") >= 9)
check("통과 수 기준을 올리면 줄어든다", f">{n9}<" in html3 or "통과한 종목이 없습니다" in html3)
st4, html4, calls4 = run("us", {})
check("파일이 없으면 예전 후보로 — 그렇다고 화면에 적는다",
      calls4["fallback"] == 1 and "전수 심사 결과를 아직 받지 못했습니다" in html4
      and "손으로 고른 후보" in html4 and "fn-cards" in html4)
st5, html5, calls5 = run("us", RuntimeError("timeout"))
check("파일을 받다 실패해도 화면이 죽지 않는다", calls5["fallback"] == 1 and "fn-cards" in html5)

cands = [(f"{i:05d}0", f"종목{i}") for i in range(160)]
kr_pay = json.loads(universe.dump({
    "rules": {"코스피200 구성 종목": {"n": 100, "how": "index"},
              "코스닥 시가총액 상위 150": {"n": 60, "how": "cap"}},
    "members": [{"code": c, "name": n, "market": "KOSPI", "index": True} for c, n in cands],
    "profiles": [universe.profile_to_dict(p) for p in demo_mod.demo_kr_vol_profiles(cands)[0]],
    "values": [universe.profile_to_dict(v) for v in demo_mod.demo_kr_value_rows(cands)],
    "errors": {}}))
st6, html6, calls6 = run("kr", kr_pay, choice="rs")
check("한국도 파일로 — 직접 받지 않는다", calls6["fallback"] == 0
      and "코스피200 구성 종목 100 + 코스닥 시가총액 상위 150 60 = 160종목" in html6)
check("후보 수가 단계표에 반영된다", ">160<" in html6)
n_rs = len(kr_screen.relative_strength_hits(universe.restore(kr_screen.VolProfile, kr_pay["profiles"])))
check("통과가 많으면 표는 위 40종목만 싣고 그렇게 적는다",
      n_rs <= config.DISCOVER_TABLE_ROWS or f"통과 {n_rs}종목 중 위 {config.DISCOVER_TABLE_ROWS}종목" in html6,
      str(n_rs))
st7, html7, calls7 = run("kr", {})
check("한국도 파일이 없으면 예전 후보로 · 화면에 적는다",
      calls7["fallback"] == 1 and "전수 심사 결과를 아직 받지 못했습니다" in html7)

check("데모의 국내 프로파일을 한 번 더 싸지 않는다 (화면이 죽던 것)",
      "return demo_mod.demo_kr_vol_profiles(cands)\n" in app_src
      and "demo_mod.demo_kr_vol_profiles(cands), {}" not in app_src)
check("앱은 전수 심사를 직접 하지 않는다 (파일만 읽음)",
      "universe_src" not in app_src and "def load_universe(" in app_src
      and '"load_universe": "전수 심사"' in app_src)
check("파일 주소는 data 브랜치", config.UNIVERSE_URLS["us"].endswith("/data/universe_us.json")
      and config.UNIVERSE_URLS["kr"].endswith("/data/universe_kr.json"))
tbl = ui.render_screen_table([buffett.from_summary(us_payload()["screens"][0])], buffett.CRITERIA,
                             held={"MSFT"}, sectors={"MSFT": "필수소비재"})
check("한눈표 — 종목 이름 · 업종 · ★", "sc-name" in tbl and "필수소비재" in tbl and "ct-star" in tbl
      and "<th>업종</th>" in tbl)
check("업종 칩 — 통과/전체", "1/2" in ui.render_sector_pass(
    [buffett.from_summary(s) for s in us_payload(2)["screens"]],
    [buffett.from_summary(us_payload(2)["screens"][0])],
    {"MSFT": "A", "U1": "A"}))

print("\n=== 순위 — 판정된 기준 중 통과 비율 ===")

P, F, U = "pass", "fail", "unknown"
_all9 = _mk("ALL9", [P] * 9)
_p8u1 = _mk("P8U1", [P] * 8 + [U])
_p7u2 = _mk("P7U2", [P] * 7 + [U, U])
_p8f1 = _mk("P8F1", [P] * 8 + [F])
_p7f1u1 = _mk("P7FU", [P] * 7 + [F, U])
_p7f2 = _mk("P7F2", [P] * 7 + [F, F])
_ranked = [x.ticker for x in buffett.rank_by_ratio([_p7f2, _p8f1, _p7u2, _p7f1u1, _all9, _p8u1])]
check("미달이 없는 쪽이 먼저 — 9/9 · 8/8 · 7/7 · 8/9 · 7/8 · 7/9",
      _ranked == ["ALL9", "P8U1", "P7U2", "P8F1", "P7FU", "P7F2"], str(_ranked))
check("순위의 근거 글 · 미달 수", _p8u1.judged_label == "판정 8 중 8" and _p7f1u1.failed_count == 1
      and _mk("NONE", [U] * 9).judged_ratio is None)
_hold = _mk("HOLD", [P] * 5 + [U] * 4)       # 미달 0 · 판정 불가 4 → 7개에 못 미침
_far = _mk("FAR", [P] * 2 + [F] * 3 + [U] * 4)
_pay = us_payload(3)
_pay["screens"] = [buffett.to_summary(x, s="Utilities") for x in (_all9, _hold, _far)]
st7, html7, _c = run("us", _pay)
check("보류 칸 — 미달 1개 이하인데 판정 불가로 못 미친 종목만",
      any(e.startswith("판정이 모자라 보류 1개") for e in st7.exp)
      and "숫자를 못 읽은 것" in html7, str(st7.exp))
st8, html8, _c = run("us", _pay, q=9, sector="Information Technology")
check("통과가 없어도 화면이 끝까지 그려진다", "통과한 종목이 없습니다" in html8)

print("\n=== 깔때기 — 품질 → 가격(역DCF) → 차트 ===")
_fcf = [[2016 + i, round(100e6 * 1.08 ** i)] for i in range(10)]      # 과거 연 8% 성장
_d = {"f": _fcf, "nd": 0, "end": "2025-12-31"}
cheap = funnel.price_part("A", _d, 2.0e9)       # 시가총액이 작다 → 요구 성장률이 낮다
dear = funnel.price_part("A", _d, 2.0e10)       # 열 배 비싸다 → 요구 성장률이 높다
check("역DCF — 요구 성장률과 과거 성장률을 같이 낸다",
      cheap["g"] is not None and abs(cheap["h"] - 0.08) < 0.005 and cheap["sp"] == 7
      and cheap["hk"] == "avg3", str(cheap))
check("싼 쪽은 '부담 낮음', 비싼 쪽은 아니다 (요구 ≤ 과거)",
      funnel.is_light(cheap) and not funnel.is_light(dear) and dear["g"] > cheap["g"],
      f"{cheap['g']:.3f} vs {dear['g']:.3f}")
nocap = funnel.price_part("A", _d, None)
loss = funnel.price_part("A", {"f": [[2016 + i, -1e6] for i in range(10)], "nd": 0}, 1e9)
check("시가총액을 못 받았거나 FCF 가 적자면 판정하지 않는다 (낮음으로 세지 않음)",
      not funnel.is_light(nocap) and nocap.get("e") and not funnel.price_known(loss) and loss.get("e"))
check("왜곡이 큰 종목은 숫자가 있어도 낮음으로 세지 않는다",
      not funnel.is_light({"g": 0.0, "h": 0.1, "sev": True}) and funnel.is_light({"g": 0.0, "h": 0.1}))
_hot = {"g": 0.167, "h": 0.353, "sp": 9}
check("과거 성장률은 상한(연 15%)까지만 인정 — 과거 35% · 요구 16.7% 는 낮음이 아니다",
      config.FUNNEL_HIST_GROWTH_CAP == 0.15 and not funnel.is_light(_hot)
      and funnel.is_light(_hot, cap=1.0) and funnel.is_light({"g": 0.149, "h": 0.353})
      and "상한 연 15.0% 적용" in funnel.price_cells(_hot)[1], funnel.price_cells(_hot)[1])
v, note = funnel.price_cells(cheap)
check("표의 글 — 요구 성장률과 과거", v.startswith("연 ") and "낮음 · 과거 연 8.0% · 7년" in note, f"{v} / {note}")
# ── 2026-11-12 가격 규칙 보강 ──
_spike = [[2016 + i, 100e6] for i in range(9)] + [[2025, 400e6]]        # 마지막 해만 4배
t_g, t_sp = funnel.trend_growth(_spike)
check("과거 성장률 — 앞 3년 평균 → 뒤 3년 평균 (마지막 해 일회성에 덜 흔들린다)",
      t_sp == 7 and 0.09 < t_g < 0.11 and funnel.trend_growth(_spike[:5]) == (None, None)
      and funnel.trend_growth([[y, -1.0] for y in range(2016, 2026)])[0] is None, f"{t_g:.3f}")
_edge = {"g": 0.05, "h": 0.08, "hi": 0.10, "sp": 7}
check("할인율 8~12% 전 구간에서 성립해야 낮음 — 10% 에서만 성립하면 경계",
      funnel.price_state(_edge) == "edge" and not funnel.is_light(_edge)
      and funnel.price_state(dict(_edge, hi=0.07)) == "light"
      and funnel.price_state(dict(_edge, g=0.09)) == "heavy"
      and "경계 — 할인율 12% 면 연 10.0%" in funnel.price_cells(_edge)[1], funnel.price_cells(_edge)[1])
fin = funnel.price_part("B", _d, 2.0e9, financial=True)
check("금융업은 판정하지 않는다 (해당 없음)",
      funnel.price_state(fin) == "na" and not funnel.price_known(fin)
      and funnel.price_cells(fin) == ("해당 없음", "금융업"))
_sbc = buffett.Screen(ticker="Z", years=[buffett.YearRow(
    year=2025, end="2025-12-31", operating_cash_flow=10.0, capex=4.0, sbc=2.0)])
check("FCF 에서 주식보상비용을 뺀다 (뺀 연도 수를 적어 둠)",
      funnel.dcf_inputs(_sbc)["f"] == [[2025, 4]] and funnel.dcf_inputs(_sbc)["sbc"] == 1
      and "ShareBasedCompensation" in buffett.KEEP_TAGS)
check("차트 칸 — 쪽과 근거", funnel.chart_cell(
    {"side": "os", "st": {"cci": "과매도 진입", "cloud": "양운", "macd": "아래"}},
    {"cci": "CCI"}) == "과매도 쪽 · CCI 과매도 진입 · 양운"
    and funnel.chart_cell(None) == "—" and funnel.chart_cell({"e": "x"}) == "—")
_full = buffett.Screen(ticker="Z", years=[buffett.YearRow(year=2025, end="2025-12-31",
                                                          operating_cash_flow=10.0, capex=4.0,
                                                          long_term_debt=5.0, cash=2.0)])
check("심사할 때 역DCF 입력만 추린다", funnel.dcf_inputs(_full) == {
    "f": [[2025, 6]], "nd": 3, "end": "2025-12-31"}
    and funnel.dcf_inputs(buffett.Screen(ticker="Z")) is None, str(funnel.dcf_inputs(_full)))

with tempfile.TemporaryDirectory() as out:
    _scr = [dict(buffett.to_summary(_all9, s="Utilities", d=_d), t=t) for t in ("AAA", "BRK.B")]
    _scr.append(buffett.to_summary(_far, s="Utilities"))                # 품질 미달 — 입력 없음
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "screens": _scr, "errors": {}}), encoding="utf-8")
    asked = {}

    def _caps(symbols):
        asked["caps"] = list(symbols)
        return {"AAA": 2.0e9}

    def _ohlc(symbols):
        asked["ohlc"] = list(symbols)
        got, errs = demo_mod.demo_chart_ohlc([(x, x) for x in symbols])
        return got, errs

    fr = collect.build_funnel_us(None, out, caps_fn=_caps, ohlc_fn=_ohlc)
    fdata = universe.parse(pathlib.Path(out, "funnel_us.json").read_text(encoding="utf-8"))
    check("깔때기는 품질 통과 종목(입력이 있는 줄)에만 건다",
          fr["n"] == 2 and asked["caps"] == ["AAA", "BRK-B"] and asked["ohlc"] == ["AAA", "BRK-B"],
          str(asked))
    _scr[1]["s"] = "Financials"
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "screens": _scr, "errors": {}}), encoding="utf-8")
    collect.build_funnel_us(None, out, caps_fn=lambda sy: {x: 2.0e9 for x in sy}, ohlc_fn=_ohlc)
    _fin = universe.parse(pathlib.Path(out, "funnel_us.json").read_text(encoding="utf-8"))
    check("수집기가 금융업을 가격 단계에서 뺀다", _fin["rows"][1]["p"].get("na")
          and not _fin["rows"][0]["p"].get("na"))
    _scr[1]["s"] = "Utilities"
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "screens": _scr, "errors": {}}), encoding="utf-8")
    fr = collect.build_funnel_us(None, out, caps_fn=_caps, ohlc_fn=_ohlc)
    check("결과 파일 — 종목별 가격 · 차트", [r["t"] for r in fdata["rows"]] == ["AAA", "BRK.B"]
          and fdata["rows"][0]["p"]["g"] is not None and "e" in fdata["rows"][1]["p"]
          and ("side" in fdata["rows"][0]["c"] or "e" in fdata["rows"][0]["c"]), str(fdata["rows"])[:300])
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "screens": [buffett.to_summary(_far)], "errors": {}}), encoding="utf-8")
    check("입력이 하나도 없으면 건너뛴다 (파일을 만들지 않음)",
          collect.build_funnel_us(None, out, caps_fn=_caps, ohlc_fn=_ohlc).get("skipped"))

_pay2 = us_payload(3)
_pay2["screens"] = [dict(buffett.to_summary(_all9, s="Utilities"), t=t) for t in ("L1", "L2", "D1")]
_fpay = {"made": 1_794_470_000, "rows": [
    {"t": "L1", "p": cheap, "c": {"side": "os", "st": {"cci": "과매도 진입"}}},
    {"t": "L2", "p": cheap, "c": {"side": "ob", "st": {"cci": "과매수 진입"}}},
    {"t": "D1", "p": dear, "c": {"side": "os", "st": {"stoch": "과매도 구간"}}}]}
stq, hq, _c = run("us", _pay2, funnel_payload=_fpay)
check("가격 단계는 숫자와 함께 고르는 칸에 있다 · 차트 단계 · 칸은 없다 (11/17 사용자)",
      stq.seg["disc_stage"][1] == ["품질 통과 (3)", "+ 가격 부담 높음 아님 (2)",
                                   "+ 선행 EPS · 실적 추세 = 후보 (2)"]
      and "요구 연" in hq and "<th>차트</th>" not in hq and "과매도" not in hq
      and "까지만 인정" in hq and "전 구간에서" in hq and "주식보상비용" in hq)
check("기본은 품질 통과 전부", hq.count('class="pk-n"') == 3)
stp, hp, _c = run("us", _pay2, funnel_payload=_fpay, choice="p")
check("가격까지 좁히면 부담 낮은 종목만", hp.count('class="pk-n"') == 2 and "D1" not in hp.split("fn-cards")[1])
stc, hc, _c = run("us", _pay2, funnel_payload=_fpay, choice="c")
check("예전 '차트' 값이 와도 깨지지 않고 품질 통과 전부", hc.count('class="pk-n"') == 3)
stu3, hu3, _c = run("us", _pay2, funnel_payload=_fpay, url_stage="c")
check("주소의 예전 stage=c 는 '가격 부담 높음 아님' 으로 연다", hu3.count('class="pk-n"') == 2
      and "품질 통과 + 가격 부담 높음 아님" in hu3)
ste, he, _c = run("us", _pay2, funnel_payload={"made": 1, "rows": [
    {"t": t, "p": dear, "c": {}} for t in ("L1", "L2", "D1")]}, choice="p")
check("남은 종목이 없으면 그렇게 적는다 (화면은 끝까지)", "이 단계까지 남은 종목이 없습니다" in he)
# 11/17 저녁: 깔때기 셋째 단계 = 후보 관문 — 끝 숫자가 찾기 › 후보 수와 같아야 함
_ok_f = {"n": 2.0, "c90": 0.02}; _dn_f = {"n": 2.0, "c90": -0.08}
_pay3 = us_payload(3)
_pay3["screens"] = [dict(buffett.to_summary(_all9, s="Utilities"), t=t) for t in ("G1", "E1", "T1", "H1")]
_pay3["screens"][2]["gr"] = {"td": 1}                       # T1 실적 추세 악화
_fp4 = {"made": 1, "rows": [{"t": "G1", "p": cheap, "f": _ok_f}, {"t": "E1", "p": cheap, "f": _dn_f},
                            {"t": "T1", "p": cheap, "f": _ok_f}, {"t": "H1", "p": dear, "f": _ok_f}]}
ste4, he4, _c = run("us", _pay3, funnel_payload=_fp4, choice="e")
import integrate as _ig4  # noqa: E402
_picks4 = _ig4.split(_ig4.build(_pay3["screens"], {r["t"]: r for r in _fp4["rows"]}, {}, {}, market="us"))[0]
check("셋째 단계 = 후보 — 가격 높음(H1) · EPS −5% 이하(E1) · 실적 추세 악화(T1) 빠지고 G1 만, 후보 수와 같다",
      ste4.seg["disc_stage"][1] == ["품질 통과 (4)", "+ 가격 부담 높음 아님 (3)",
                                    "+ 선행 EPS · 실적 추세 = 후보 (1)"]
      and he4.count('class="pk-n"') == 1 and "G1" in he4.split("fn-cards")[1]
      and [c.ticker for c in _picks4] == ["G1"], str(ste4.seg.get("disc_stage")))
stn, hn, _c = run("us", _pay2)
check("깔때기 파일이 없으면 품질 단계만 — 칸도 단계도 없다",
      "가격 부담 낮음" not in hn and "요구 연" not in hn and hn.count('class="pk-n"') == 3)

print("\n=== 한국 깔때기 — DART 품질 → 가격 → 차트 ===")
with tempfile.TemporaryDirectory() as out:
    mem = [{"code": f"{i:06d}", "name": f"회사{i}", "index": True, **({"cap": 20.0} if i < 2 else {})}
           for i in range(6)]
    pathlib.Path(out, "universe_kr.json").write_text(universe.dump({
        "rules": {}, "members": mem, "profiles": [], "values": [], "errors": {}}), encoding="utf-8")
    kcalls = {"q": 0}

    def _kscreens(cands):
        kcalls["q"] += 1
        got = {}
        for i, (code, nm) in enumerate(cands[:5]):
            sc = copy.copy(base_ok if i < 3 else base_bad)
            sc.ticker, sc.name = code, nm
            got[code] = sc
        return got, {cands[5][0]: "고유번호를 찾지 못했습니다."}

    base_ok = next(s for s in demo_screens.values() if s.ok and s.passed_count >= 7)
    base_bad = min((s for s in demo_screens.values() if s.ok), key=lambda s: s.passed_count)
    kneed = {}

    def _kcaps(symbols):
        kneed["caps"] = list(symbols)
        return {x: 3.0e9 for x in symbols}

    def _kohlc(codes):
        kneed["ohlc"] = list(codes)
        return demo_mod.demo_chart_ohlc([(c, c) for c in codes])

    kr1 = collect.build_funnel_kr(None, out, screens_fn=_kscreens, caps_fn=_kcaps, ohlc_fn=_kohlc)
    kdata = universe.parse(pathlib.Path(out, "funnel_kr.json").read_text(encoding="utf-8"))
    n_in = sum(1 for r in kdata["screens"] if r.get("d"))
    check("350종목 전부가 아니라 품질 통과 종목에만 가격 · 차트를 건다",
          kr1["n"] == 5 and kr1["errors"] == 1 and len(kdata["rows"]) == n_in == len(kneed["ohlc"])
          and n_in < 5, f"{kr1} / {kneed}")
    check("시가총액은 후보 목록(억 원)에 있으면 그것을, 없으면 따로 받는다",
          "000000" not in kneed["caps"] and kdata["rows"][0]["p"]["cap"] == 20.0e8, str(kneed))
    kr2 = collect.build_funnel_kr(None, out, screens_fn=_kscreens, caps_fn=_kcaps, ohlc_fn=_kohlc)
    check("품질 심사는 하루 한 번 — 새 파일이 있으면 DART 에 다시 묻지 않는다 (가격 · 차트는 다시)",
          kr2["reused"] and kcalls["q"] == 1 and kr2["todo"] == kr1["todo"])
    # 12/15 (사용자 선택 a): 지난 심사를 다시 쓸 때 오늘 대상 목록에서 빠진 종목은 뺀다
    _up = pathlib.Path(out, "universe_kr.json")
    _u0 = _up.read_text(encoding="utf-8")
    _u = universe.parse(_u0)
    _gone = next(r["t"] for r in kdata["screens"] if r.get("d"))
    _u["members"] = [m for m in _u["members"] if m["code"] != _gone]
    _up.write_text(universe.dump(_u), encoding="utf-8")
    kr2b = collect.build_funnel_kr(None, out, screens_fn=_kscreens, caps_fn=_kcaps, ohlc_fn=_kohlc)
    _k2b = universe.parse(pathlib.Path(out, "funnel_kr.json").read_text(encoding="utf-8"))
    check("심사를 다시 쓸 때 오늘 대상 목록 밖 종목은 심사 묶음 · 깔때기 줄에서 빠진다 (DART 다시 안 물음)",
          kr2b["reused"] and kcalls["q"] == 1 and kr2b["gone_q"] == [_gone]
          and all(r["t"] != _gone for r in _k2b["screens"]) and all(r["t"] != _gone for r in _k2b["rows"])
          and len(_k2b["screens"]) == len(kdata["screens"]) - 1
          and kr2b["todo"] == kr1["todo"] - 1, f"{kr2b.get('gone_q')} / {_gone}")
    _up.write_text(_u0, encoding="utf-8")
    kr2c = collect.build_funnel_kr(None, out, screens_fn=_kscreens, caps_fn=_kcaps, ohlc_fn=_kohlc)
    check("목록이 그대로면 아무것도 빼지 않는다 (다시 들어온 종목은 다음 재심사까지 심사 없음)",
          kr2c["reused"] and kr2c["gone_q"] == [] and kr2c["todo"] == kr1["todo"] - 1,
          f"{kr2c.get('gone_q')} / {kr2c['todo']}")
    kr3 =collect.build_funnel_kr(None, out, screens_fn=_kscreens, caps_fn=_kcaps, ohlc_fn=_kohlc,
                                  force=True)
    check("강제로는 다시 심사한다", not kr3["reused"] and kcalls["q"] == 2)
    _old_key = os.environ.pop("DART_API_KEY", None)
    pathlib.Path(out, "funnel_kr.json").unlink()
    check("DART 키가 없으면 건너뛴다 (실패가 아님)",
          "DART_API_KEY" in collect.build_funnel_kr(None, out).get("skipped", ""))
    if _old_key:
        os.environ["DART_API_KEY"] = _old_key
check("워크플로 — 지난 한국 깔때기 파일을 꺼내 둔다",
      "funnel_kr.json" in pathlib.Path("tools", "collect_workflow.yml").read_text(encoding="utf-8"))
stk, hk, _c = run("kr", kr_pay, kr_funnel=kdata)
check("한국 발굴 — 품질 깔때기가 여섯 스크리너 위에 나온다",
      "품질 깔때기 · 한국" in hk and hk.index("품질 깔때기 · 한국") < hk.index("거래 스크리너 · 한국")
      and "가격 부담 높음 아님" in hk and "판정 불가" in hk and "DART 사업보고서" in hk
      and any(e.startswith("버핏식 품질 기준 9개") for e in stk.exp))
stk0, hk0, _c = run("kr", kr_pay)
check("깔때기 파일이 없으면 안내 + 스크리너는 그대로",
      "아직 받지 못했습니다" in hk0 and "단계별로 남은 종목" in hk0)

print("\n=== 국내 통과 판정 — 판정된 기준 중 비율 ===")
_k77 = _mk("K1", [P] * 7 + [U, U])          # 7/7 — 감가상각비가 없는 전형
_k67 = _mk("K2", [P] * 6 + [F] + [U, U])    # 6/7 = 86%
_k57 = _mk("K3", [P] * 5 + [F, F] + [U, U])  # 5/7 = 71%
_k45 = _mk("K4", [P] * 4 + [U] * 5)         # 4/4 이지만 판정이 너무 적다
check("비율 규칙 — 7/7 · 6/7 은 통과, 5/7 은 아님, 판정 6개 미만은 아님",
      [buffett.passes(x, 7, by_ratio=True) for x in (_k77, _k67, _k57, _k45)] == [True, True, False, False])
check("미국은 그대로 통과 수 — 6/7 은 7개에 못 미침",
      buffett.passes(_k77, 7) and not buffett.passes(_k67, 7))
import buffett_kr as _bk
check("국내 규칙 — 조사에서 나온 표준ID 가 들어 있다",
      "ifrs-full_Borrowings" in _bk.KR_RULES_BY_KEY["long_term_debt"].ids
      and "dart_CashAndDuefromBanks" in _bk.KR_RULES_BY_KEY["cash"].ids and _bk.KR_REV >= 4)
check("한국 화면 — 허용 미달 규칙을 적는다 (2026-11-13: 비율 → 미달 2개 이하 · 판정 7개 이상)",
      "확인된 미달 2개 이하 · 판정된 기준 7개 이상" in hk
      and "주주이익 · 설비투자" in hk and "품질 통과 (미달 2개 이하)" in hk)

print("\n=== 밸류에이션 탭 — 가격 축이 깔때기와 같은 규칙 ===")
import reverse_dcf as _rdcf
import verdict as _vd


def _run_dcf(cap, hist=None):
    return _rdcf.run(_rdcf.Inputs(ticker="V", market_cap=cap, net_debt=0.0,
                                  fcf_history=[(int(y), float(v)) for y, v in (hist or _fcf)]))


v_light = _vd.build(_all9, _run_dcf(2.0e9))
v_heavy = _vd.build(_all9, _run_dcf(2.0e10))
check("싸면 ① (품질 통과 · 가격 부담 낮음), 비싸면 ②",
      (v_light.quadrant, v_light.price_state) == (1, "light")
      and (v_heavy.quadrant, v_heavy.price_state) == (2, "heavy"))
check("과거 성장률은 앞 3년 평균 → 뒤 3년 평균 (7년)",
      v_light.historical_span == 7 and abs(v_light.historical_growth - 0.08) < 0.005)
_edge_cap = next((c for c in (x * 1e8 for x in range(20, 120))
                  if _vd.build(_all9, _run_dcf(c)).price_state == "edge"), None)
v_edge = _vd.build(_all9, _run_dcf(_edge_cap)) if _edge_cap else None
check("할인율 10% 에서만 성립하면 '경계' — ①이 아니라 ②이고 그 이유를 적는다",
      v_edge is not None and v_edge.quadrant == 2
      and any("경계" in c and "12%" in c for c in v_edge.caveats), str(_edge_cap))
v_fin = _vd.build(_all9, _run_dcf(2.0e9), financial=True)
check("금융업은 가격을 판정하지 않는다 (사분면 없음 · 사유 표시)",
      v_fin.quadrant == 0 and v_fin.implied_growth is None and "금융업" in v_fin.dcf_error)
_fast = [[2016 + i, round(100e6 * 1.30 ** i)] for i in range(10)]      # 과거 연 30%
v_cap = _vd.build(_all9, _run_dcf(6.0e10, _fast))
check("과거 성장률 상한 15% — 과거 30% 여도 요구가 15% 를 넘으면 낮음이 아니다",
      v_cap.implied_growth > 0.15 and v_cap.implied_growth < v_cap.historical_growth
      and v_cap.price_state == "heavy" and any("까지만" in c for c in v_cap.caveats),
      f"요구 {v_cap.implied_growth:.3f} · 과거 {v_cap.historical_growth:.3f}")
check("밸류에이션 탭이 주식보상비용을 뺀 FCF 를 쓴다 (깔때기와 같은 입력)",
      'funnel.dcf_inputs(screen)' in app_src and 'financial=screen.ticker in fin' in app_src)

print("\n=== 규칙 변경의 영향 — 사분면이 바뀐 종목 ===")
v_moved = _vd.build(_all9, _run_dcf(_edge_cap), legacy_dcf=_run_dcf(_edge_cap))
v_same = _vd.build(_all9, _run_dcf(2.0e9), legacy_dcf=_run_dcf(2.0e9))
v_fin2 = _vd.build(_all9, _run_dcf(2.0e9), financial=True, legacy_dcf=_run_dcf(2.0e9))
for _v, _t in ((v_moved, "EDGE"), (v_same, "SAME"), (v_fin2, "BANK")):
    _v.ticker = _t
check("예전 규칙의 위치를 같이 계산한다 — 경계 종목은 ① → ②",
      (v_moved.prev_quadrant, v_moved.quadrant) == (1, 2)
      and (v_same.prev_quadrant, v_same.quadrant) == (1, 1)
      and (v_fin2.prev_quadrant, v_fin2.quadrant) == (1, 0) and v_light.prev_quadrant == -1)
_line = ui.render_rule_change([v_moved, v_same, v_fin2])
check("바뀐 종목만 한 줄로 — 설명 문구를 꺼도 보이는 줄",
      'class="dash-legend"' in _line and "3종목 중 2종목" in _line and "<b>EDGE</b> ① → ②" in _line
      and "<b>BANK</b> ① → 판정 안 함" in _line and "SAME" not in _line, _line[:200])
check("바뀐 종목이 없으면 없다고 적고, 계산해 둔 것이 없으면 아무것도 그리지 않는다",
      "위치가 바뀐 종목이 없습니다" in ui.render_rule_change([v_same])
      and ui.render_rule_change([v_light]) == "")
check("사분면 지도 아래에 붙는다 · 머리글이 새 규칙을 말한다",
      "가격 규칙 변경(11/12)의 영향" in ui.render_quadrant_map([v_moved, v_same])
      and "할인율 8~12% 전 구간" in ui.render_quadrant_map([v_same]))
_qm = ui.render_quadrant_map([v_moved, v_same, v_fin2])
check("사분면 지도는 표가 아니라 2×2 칸 — 칸마다 제목 · 종목 수 · 종목 (폰에서 머리글이 어긋나지 않게)",
      'class="dash-qmap"' in _qm and "<table" not in _qm.split("dash-legend")[0]
      and _qm.count('class="qc') == 5 and "① 품질 통과 · 가격 부담 낮음" in _qm
      and '가격 판정 안 함 (역DCF 불가 · 금융업)</span><span class="qn">1</span><span class="qv">BANK' in _qm)
_card = ui.render_verdict(v_moved)
check("판단 카드 맨 위에 가격 판정과 근거가 늘 보인다 (경계 · 12% 일 때 숫자)",
      'class="dash-vhead"' in _card and "가격 경계" in _card and "할인율 12%면" in _card
      and "과거 연 8.0%" in _card and "예전 규칙에서는 ①" in _card and "시작 해와 끝 해" in _card)
check("상한이 걸리면 근거 줄에 적는다 · 금융업은 사유를 적는다",
      "15%까지만 인정" in ui.render_verdict(v_cap) and "가격 판정 안 함" in ui.render_verdict(v_fin2)
      and "금융업" in ui.render_verdict(v_fin2) and "예전 규칙" not in ui.render_verdict(v_light))

print("\n=== 밸류에이션 카드 — 판정만 먼저, 나머지는 '자세히' ===")
_c2 = ui.render_verdict(v_moved, prompt="질문 본문")
_top, _folded = _c2.split('<details class="dash-more', 1)
check("먼저 보이는 것: 위치 · 판정 줄 · 근거 · 주의 문구",
      "dash-verdict-pos" in _top and "dash-vhead" in _top and "가격 경계" in _top
      and "dash-verdict-cav" in _top)
check("접힌 것: 판단 요약 · 다음에 확인할 것 · Claude 질문 (지우지 않고 접기만)",
      "다음에 확인할 것" in _folded and "질문 본문" in _folded and "사업의 질" in _folded
      and "다음에 확인할 것" not in _top and "질문 본문" not in _top)
check("render_more — 빈 내용이면 그리지 않고, 제목은 글자로만",
      ui.render_more("제목", "") == "" and "&lt;b&gt;" in ui.render_more("<b>", "<i>x</i>")
      and "<i>x</i>" in ui.render_more("<b>", "<i>x</i>"))
check("접는 제목이 없는 화면에서는 종목 이름을 카드에 적는다",
      "dash-verdict-tkr" in ui.render_verdict(v_moved, show_name=True)
      and "dash-verdict-tkr" not in _c2)
check("밸류에이션 탭 — 판단을 먼저 그리고 기준 9개 · 역DCF · 지표는 접는다",
      app_src.count('ui.render_more("자세히 — 사업의 질') == 2
      and 'ui.render_more("자세히 — 가격 (역DCF 숫자 · 밸류에이션 지표)"' in app_src
      and "ui.render_price_block(price" in app_src)

print("\n=== 폰에서 글자 줄이기 — 긴 설명은 두 줄만, 누르면 펼침 ===")
_long = "가" * 30 + " <b>굵게</b> " + "나" * 60
_cl = ui.clamp(_long)
check("긴 글은 접는 칸으로 — 글은 한 글자도 지우지 않는다",
      _cl.startswith('<details class="dash-clamp">') and _long in _cl and "<summary>" in _cl)
check("짧은 글은 그대로 (태그는 글자 수에서 뺀다)",
      ui.clamp("짧은 글 <b>" + "x" * 5 + "</b>") == "짧은 글 <b>xxxxx</b>"
      and ui.clamp("<b>" + "가" * 60 + "</b>") == "<b>" + "가" * 60 + "</b>")
check("한 줄만 보이는 변형", 'class="dash-clamp one"' in ui.clamp("가" * 30, limit=24, one=True))
check("기호 풀이 줄(render_legend)은 길면 접힌다 — 짧으면 그대로",
      "dash-clamp" in ui.render_legend("가" * 100) and "dash-clamp" not in ui.render_legend("○ 통과 · ✗ 미달"))
_ul = hq.split('class="dash-legend">')[1][:260]
check("후보 줄 — 기준 시각과 출처가 맨 앞 (접어도 보인다)",
      _ul.index("심사 ") < _ul.index("위키백과") < _ul.index("S&amp;P 500 구성 종목")
      and "<b>후보 5종목</b>" in _ul, _ul[:150])
_pl = next(x for x in hq.split('class="dash-legend">') if "가격 부담 높음 아님</b>" in x)[:200]
check("가격 줄 — 계산 시각과 출처가 맨 앞", _pl.index("가격 계산") < _pl.index("가격 부담 높음 아님")
      and "야후" in _pl[:120] and "SEC EDGAR" in _pl[:120], _pl[:120])
check("한국 품질 줄 — 심사 시각과 출처가 맨 앞",
      hk.index("품질 심사 ") < hk.index("확인된 미달") and "DART 사업보고서" in hk)
check("미국 발굴 — 기준 정의와 기준표는 접어 둔다 (지우지 않음)",
      any(e.startswith("버핏식 품질 기준 9개 — 정의와 통과 조건") for e in stq.exp)
      and "dash-criteria" in hq)
import theme as _th2
check("접는 칸의 모양 — 두 줄 · 누르면 펼침",
      "details.dash-clamp:not([open]) > summary .t" in _th2.build_css("kr")
      and "-webkit-line-clamp: 2" in _th2.build_css("kr") and '"더 보기"' in _th2.build_css("kr"))

print("\n=== 숫자 칸을 누르면 넘어간다 (2026-11-12 사용자 보고) ===")
# 2026-11-13: 링크는 화면을 통째로 다시 불러와 느렸습니다 — 고르는 칸 하나로 합칩니다.
check("단계표에는 누를 수 없는 칸만 (후보 · 재무 받음 · 통과) — 링크 없음",
      hq.count('class="fn-step') == 3 and "fn-link" not in hq and "<a " not in hq.split("dash-funnel")[1].split("</div></div>")[0])
check("가격 · 차트 단계는 고르는 칸으로 — 이름표가 보이고 '바로 바뀐다' 고 적는다",
      stq.seg["disc_stage"][2] is None and "바로 바뀝니다" in stq.seg["disc_stage"][0])
stu, hu, _c = run("us", _pay2, funnel_payload=_fpay, url_stage="p")
check("주소의 stage=p 로 들어와도 가격 단계 목록이 열린다 (예전 링크 호환 · 11/17 '높음 아님')",
      hu.count('class="pk-n"') == 2 and "품질 통과 + 가격 부담 높음 아님" in hu)
stu2, hu2, _c = run("us", _pay2, funnel_payload=_fpay, url_stage="zzz")
check("이상한 stage 값은 무시한다 (품질 단계)", hu2.count('class="pk-n"') == 3)
check("깔때기 파일이 없으면 링크도 없다", "fn-link" not in hn)
check("한국 품질 깔때기도 같다 — 링크 없음 · 고르는 칸에 숫자",
      "fn-link" not in hk and len(stk.seg["disc_kr_stage"][1]) == 3 and "<th>차트</th>" not in hk
      and stk.seg["disc_kr_stage"][1][1].startswith("+ 가격 부담 높음 아님 (")
      and stk.seg["disc_kr_stage"][1][2].startswith("+ 선행 EPS · 실적 추세 = 후보 ("))
_qm2 = ui.render_quadrant_map([v_moved, v_same], href_fn=lambda t: f"?m=us&s=valuation&pick={t}")
check("사분면의 종목 이름이 그 종목으로 가는 링크다",
      '<a class="qk" href="?m=us&amp;s=valuation&amp;pick=EDGE" target="_self">EDGE</a>' in _qm2
      and "<a " not in ui.render_quadrant_map([v_moved]).split("dash-legend")[0])
check("밸류에이션 탭 — 누르는 칸으로 종목을 골라 맨 위에 펼친다 (다시 불러오지 않음)",
      'key="val_pick"' in app_src and "key=lambda t: t[0].ticker != pick" in app_src
      and 'getattr(st, "pills", None) or st.segmented_control' in app_src
      and "pick=" not in app_src.split("def render_valuation_tab")[1].split("\ndef ")[0])
_kv = _vd.build(_all9, _run_dcf(2.0e9)); _kv.ticker, _kv.name = "005930", "삼성전자"
_uv = _vd.build(_all9, _run_dcf(2.0e9)); _uv.ticker, _uv.name = "MSFT", "Microsoft"
check("국내 종목은 번호가 아니라 회사 이름으로 (미국은 티커)",
      ui.verdict_name(_kv) == "삼성전자" and ui.verdict_name(_uv) == "MSFT"
      and "삼성전자" in ui.render_quadrant_map([_kv, _uv]) and "005930" not in ui.render_quadrant_map([_kv, _uv])
      and 'nm} ({tk})' in app_src)

print("\n=== 선행 EPS 상승세 — 향후 12개월 추정의 90일 변화 ===")
_now = 1_794_500_000.0                                  # 2026-11-12 무렵
_half = _now + 0.5 * 365.25 * 86400                     # 올해 회계연도가 반 남음 → w = 0.5
_raw = {"e0": 10.0, "e1": 12.0, "m0": 9.9, "m1": 11.9, "p0": 9.5, "p1": 11.5, "fye": _half, "cur": "USD"}
_e = funnel.eps_part(_raw, now=_now)
check("NTM = 올해 · 내년 추정을 남은 달 수로 섞는다 (반 남으면 반반)",
      abs(_e["w"] - 0.5) < 0.01 and abs(_e["n"] - 11.0) < 0.01, str(_e))
check("90일 변화율 — 같은 비중으로 섞은 90일 전 값과 견준다 (11.0 ÷ 10.5 − 1)",
      abs(_e["c90"] - (11.0 / 10.5 - 1)) < 1e-6 and abs(_e["c30"] - (11.0 / 10.9 - 1)) < 1e-6)
_late = funnel.eps_part(dict(_raw, fye=_now + 30 * 86400), now=_now)
check("회계연도 말이 가까우면 내년 추정의 비중이 커진다", _late["w"] < 0.1 and _late["n"] > 11.8)
check("추정이 0 이하면 변화율을 내지 않는다 · 자료가 없으면 None",
      funnel.eps_part(dict(_raw, p0=-1.0, p1=-2.0), now=_now)["c90"] is None
      and funnel.eps_part(None) is None and funnel.eps_part({"e0": None, "e1": None}) is None)
check("표의 글 · 판정 줄의 글",
      funnel.eps_cells(_e)[0].startswith("▲ +4.8%") and "추정 11.00" in funnel.eps_cells(_e)[1]
      and funnel.eps_chip(_e) == "선행 EPS ▲ +4.8% (90일)"
      and funnel.eps_cells(None) == ("—", "") and funnel.eps_chip({"n": 1.0, "c90": None}) == ""
      and funnel.eps_arrow(-0.02) == "▼" and funnel.eps_arrow(0.001) == "→")
with tempfile.TemporaryDirectory() as out:
    pathlib.Path(out, "universe_us.json").write_text(universe.dump({
        "rules": {}, "members": [], "errors": {},
        "screens": [dict(buffett.to_summary(_all9, s="Utilities", d=_d), t="BRK.B")]}), encoding="utf-8")
    fe = collect.build_funnel_us(None, out, caps_fn=lambda sy: {x: 2.0e9 for x in sy},
                                 ohlc_fn=lambda sy: demo_mod.demo_chart_ohlc([(x, x) for x in sy]),
                                 eps_fn=lambda sy: {x: _raw for x in sy} if "BRK-B" in list(sy) else {})
    _fr = universe.parse(pathlib.Path(out, "funnel_us.json").read_text(encoding="utf-8"))["rows"][0]
    # 12/09: 같은 요청 맨 앞에 관심 종목(funnel.watch_symbols)도 묻습니다 — 'BRK-B 가 들어 있으면' 으로
    check("수집기가 선행 EPS 를 깔때기 파일에 싣는다 (야후 표기 BRK-B 로 묻고 BRK.B 로 적음)",
          fe["eps"] == 1 and _fr["t"] == "BRK.B" and _fr["f"]["n"] > 0 and "c90" in _fr["f"], str(_fr.get("f")))
    _boom = lambda sy: (_ for _ in ()).throw(RuntimeError("야후 실패"))  # noqa: E731
    fe3 = collect.build_funnel_us(None, out, caps_fn=lambda sy: {}, ohlc_fn=lambda sy: ({}, {}),
                                  eps_fn=_boom)
    check("선행 EPS 를 못 받으면 방금 지난 값을 이어 씀 (11/17 종목마다)",
          fe3["eps"] == 1 and fe3["eps_carry"]["carried"] == 1, str(fe3.get("eps_carry")))
    pathlib.Path(out, "funnel_us.json").unlink()
    fe2 = collect.build_funnel_us(None, out, caps_fn=lambda sy: {}, ohlc_fn=lambda sy: ({}, {}),
                                  eps_fn=_boom)
    check("선행 EPS 를 못 받아도 깔때기의 나머지는 간다 (지난 파일 없음)", fe2["eps"] == 0 and fe2["n"] == 1)
_fp3 = {"made": 1, "rows": [{"t": "L1", "f": _e, "p": cheap, "c": {"side": "os", "st": {}}}]}
ste3, he3, _c = run("us", _pay2, funnel_payload=_fp3)
check("발굴 카드 — 등 순서 품질 → 가격 → 선행 EPS · 차트 없음 (11/17 표 → 카드)",
      he3.index('ic-l">품질<') < he3.index('ic-l">가격<') < he3.index('ic-l">선행 EPS<')
      and "<th>차트</th>" not in he3 and "▲ +4.8%" in he3 and "향후 12개월 EPS 추정" in he3)
_ve = _vd.build(_all9, _run_dcf(2.0e9)); _ve.eps = _e
_hv = ui.render_verdict(_ve)
check("밸류에이션 카드 — 판정 줄 맨 앞에 선행 EPS (없으면 그리지 않음)",
      _hv.index("선행 EPS ▲ +4.8% (90일)") < _hv.index("품질 9/9") and "e-up" in _hv
      and "선행 EPS" not in ui.render_verdict(v_light))

print("\n=== 상태 한 줄은 넓은 화면에서 꺾이지 않는다 (2026-11-17) ===")
import theme as _th3
check("묵은 값 안내는 줄 길이 제한을 풀어 그린다 (다른 안내는 그대로 78ch)",
      'dash-notice-wide' in ui.render_notice("x", wide=True) and 'dash-notice-wide' not in ui.render_notice("x")
      and ".dash-footnote.dash-notice-wide { max-width: none; }" in _th3.build_css("kr")
      and "stale_slot.markdown(ui.render_notice(notice, wide=True)" in app_src)

print("\n=== 내 종목에 괴리율 기준 가격(현대차 · 삼성전자우)이 섞이지 않는다 (2026-11-17) ===")
import ast as _ast
_tree = _ast.parse(app_src)
_ns = {"config": config}
for _fn in ("_reference_only",):
    exec(compile(_ast.Module(body=[n for n in _tree.body if isinstance(n, _ast.FunctionDef) and n.name == _fn],
                             type_ignores=[]), "app.py", "exec"), _ns)
_ref = {i.symbol for i in config.SECTION_LOCAL.instruments if _ns["_reference_only"](i, set())}
check("관심도 보유도 아닌 국내 본주만 기준 가격으로 본다 (삼성전자 · SK하이닉스는 아님)",
      {"005935"} <= _ref and "005930" not in _ref and "000660" not in _ref, str(_ref))
_hy = next(i for i in config.SECTION_LOCAL.instruments if i.symbol == "005935")
check("보유하면 내 종목으로 들어온다", not _ns["_reference_only"](_hy, {"005935"}))
_src_watch = app_src.split("def _kr_watch_codes")[1].split("\ndef ")[0]
check("내 종목 코드 목록(수급 · 실적)에 국내 본주를 넣지 않는다 · 내 종목 탭의 '국내 본주 더 보기' · 배당도 거른다",
      "SECTION_LOCAL" not in _src_watch and app_src.count("_reference_only(") >= 3)

print("\n=== 후보 한 줄 — 셈이 맞아야 한다 ===")
_p = {"members": [{"ticker": f"A{i}", "index": True} for i in range(515)] + [{"ticker": "W", "index": False}],
      "rules": {"S&P 500 구성 종목": {"n": 503}, "나스닥100 에만 있는 종목": {"n": 15}}}
_line = universe.rule_text("us", _p)
check("겹쳐 센 종목을 빼는 항이 보인다 (503 + 15 + 1 − 3 = 516)",
      "− 같은 회사의 다른 주식 3" in _line and _line.endswith("= 516종목"), _line)
_k = {"members": [{"ticker": str(i), "index": i < 200} for i in range(350)],
      "rules": {"코스피200 구성 종목": {"n": 200}, "코스닥 시가총액 상위 150": {"n": 150}}}
_kl = universe.rule_text("kr", {"members": [dict(m, index=True) for m in _k["members"]], "rules": _k["rules"]})
check("이름이 숫자로 끝나면 숫자를 두 번 쓰지 않는다", "상위 150 150" not in _kl and _kl.endswith("= 350종목"), _kl)

print("\n" + "=" * 54)
if FAILURES:
    print(f"실패 {len(FAILURES)}건: {FAILURES}")
    sys.exit(1)
print("전부 통과")
