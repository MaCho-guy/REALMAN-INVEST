"""
실시간 주식 대시보드 — Streamlit 앱.

실행:
    streamlit run app.py

구성:
  상단 탭      섹션 전환 (관심종목 / 밸류에이션 / 공시 분석 / DEX 선물 / …)
  설정 패널   등락 색상, 갱신, 환율 — 페이지 상단
  카드 제목    클릭하면 야후·네이버·Hyperliquid 해당 종목 페이지로 이동

jusikbot.com 의 정보 구조를 참고했으나 UI·코드는 전부 직접 작성한 것입니다.
이 앱은 정보 제공용이며 투자 판단의 근거가 아닙니다.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

from concurrent.futures import ThreadPoolExecutor

import streamlit as st


def _missing_files() -> list[str]:
    """BUILD.json 에 있는데 서버에 없는 .py 파일.

    모듈 하나가 빠지면 아래 import 에서 바로 죽고, 스트림릿 클라우드는 오류
    내용을 가립니다('redacted'). 그래서 import **전에** 파일 목록부터 대조해
    무엇이 빠졌는지 화면에 적고 멈춥니다. BUILD.json 이 없으면 검사를
    건너뜁니다 (그때는 원래 오류가 그대로 납니다).
    """
    import json  # noqa: PLC0415

    base = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, "BUILD.json"), encoding="utf-8") as fh:
            names = list(json.load(fh))
    except Exception:  # noqa: BLE001
        return []
    return sorted(n for n in names if n.endswith(".py")
                  and not os.path.exists(os.path.join(base, n)))


_MISSING = _missing_files()
if _MISSING:
    st.error(
        "**올라가지 않은 파일이 있어 앱을 시작할 수 없습니다.**\n\n"
        + "\n".join(f"- `{n}`" for n in _MISSING)
        + "\n\n받은 **전체 패키지 zip** 을 `stock_dashboard/` 에 풀어 "
          "통째로 덮어쓰십시오. 파일 하나만 빠져도 그 파일을 쓰는 모든 "
          "화면이 멈춥니다.")
    st.stop()


def _build_id() -> str:
    """지금 서버에 놓인 파일 묶음의 지문 — BUILD.json 내용의 해시."""
    import hashlib  # noqa: PLC0415

    base = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, "BUILD.json"), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except OSError:
        try:
            return f"mtime:{os.path.getmtime(os.path.abspath(__file__))}"
        except OSError:
            return ""


def _drop_stale_modules(modules=None, build: str | None = None) -> list[str]:
    """새 파일이 올라왔는데 **메모리에는 옛 모듈**이 남아 있으면 내보냅니다.

    2026-11-12 실제 사고. 새 묶음을 올린 뒤 앱이
    `AttributeError … config.QUOTE_WAIT_FRESH_SEC` 로 멈췄습니다. 저장소의
    config.py 에는 그 값이 있었습니다 — 서버 프로세스가 **예전에 불러 둔
    config 를 그대로 쥐고** 새 app.py 만 다시 돌린 것입니다. 스트림릿은
    본문(app.py)은 매번 새로 읽지만 import 한 모듈은 프로세스에 남깁니다.
    앱을 재부팅하면 풀리지만, 올릴 때마다 재부팅할 수는 없습니다.

    그래서 import **전에** 확인합니다: 지금 파일 묶음(BUILD.json)이 이
    프로세스가 마지막으로 정상 시작한 묶음과 다르면, 이 폴더에서 불러온
    모듈을 전부 내보내 아래 import 가 새 파일을 읽게 합니다. 저장해 둔
    값(swr)도 같이 사라지지만 임시 폴더 사본과 스냅샷에서 다시 채웁니다.
    돌려주는 것은 내보낸 모듈 이름입니다.
    """
    modules = sys.modules if modules is None else modules
    build = _build_id() if build is None else build
    if not build or getattr(sys, "_dash_build", None) == build:
        return []
    base = os.path.dirname(os.path.abspath(__file__)) + os.sep
    dropped = []
    for name, mod in list(modules.items()):
        if name in ("__main__", "__mp_main__"):
            continue
        path = getattr(mod, "__file__", None)
        if path and os.path.abspath(path).startswith(base):
            dropped.append(name)
    for name in dropped:
        modules.pop(name, None)
    return sorted(dropped)


# 스트림릿이 본문으로 돌릴 때만 (수집기·테스트가 모듈로 불러올 때는 건드리지 않음)
_DROPPED = _drop_stale_modules() if __name__ == "__main__" else []

import swr  # noqa: E402

# 저장된 값이 있으면 **묵었어도 먼저** 그리고 뒤에서 새로 받습니다 (이틀까지).
# 휴대폰으로 가끔 열면 값이 매번 stale 을 넘겨 있어서 열 때마다 처음처럼
# 기다렸습니다. 묵은 값을 보여줄 때는 화면 위에 '몇 분 전 값' 이라고 적고,
# 새 값이 오면 화면을 한 번 자동으로 다시 그립니다 (_refresh_watch).
swr.HARD_STALE = 2 * 86_400

import brief
import buildstamp
import briefing_store as bfs
import inflation
import kr_screen
import sector_heat
import semi_research
import report_summary
import universe
import funnel
import chart_signals
import integrate
import daily_brief
import calendar_events
import portfolio
import flows
import dividends
import earnings
import perf
import threading
import time
import liquidity
import value as vl
import analysis_store
import components as ui
import config
import cycle
import cycle_backtest
import cycle_phase
import hyperscaler_capex
from sources import customs_trade
import buffett
import buffett_kr
import demo as demo_mod
import macro as macro_mod
import reverse_dcf as rdcf
import runner
import summary as sm
import verdict as vd
import signals as sig_mod
import compute
from compute import compute_premium, pick_quote, resolve_fx
from config import Section
from sources import (
    dart, edgar, edgar_facts, edgar_xbrl, feargreed, fred, hyperliquid,
    naver, news, research, vix, yahoo,
)
from sources import safe
from sources.model import Quote
import theme
from theme import build_css

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ANALYSIS_PATH = os.path.join(BASE_DIR, config.ANALYSIS_DIR)
BRIEFING_PATH = os.path.join(BASE_DIR, config.BRIEFING_DIR)
PHASE_PATH = os.path.join(BASE_DIR, cycle_phase.PHASE_FILE)


def load_phase() -> "cycle_phase.Phase":
    """사이클 국면 판정 기록 (cycle_phase.json). 캐시하지 않습니다 — 2KB 파일이라
    매번 읽어도 1ms 안쪽이고, 캐시하면 파일을 고쳐 올린 뒤에도 옛 판정이
    남습니다. 파일이 없거나 깨져도 던지지 않습니다 (Phase.error)."""
    return cycle_phase.load(PHASE_PATH)


@swr.cached(86_400, disk=False)
def load_backtest():
    """체크리스트 백테스트 — 번들한 MU 분기 이력 (과거 자료라 바뀌지 않음)."""
    return cycle_backtest.run_file(os.path.join(BASE_DIR, cycle_backtest.DATA_FILE))


def _today_kst() -> dt.date:
    return dt.datetime.now(KST).date()


# ──────────────────────────────────────────────────────────────────────────────
# 데이터 로딩
# ──────────────────────────────────────────────────────────────────────────────

def _any_quote_ok(payload) -> bool:
    """시세를 하나라도 받았는가. 전부 실패한 결과가 좋은 직전 값을 덮지 않게."""
    try:
        return any(q.ok for bucket in payload.values() for q in bucket.values())
    except Exception:  # noqa: BLE001
        return False


# ──────────────────────────────────────────────────────────────────────────────
# 저장 방식 — swr.py (2026-11-11)
#
# 아래 로더는 전부 st.cache_data 대신 swr.cached 를 씁니다. 저장 시간이
# 지나도 **직전 값을 바로 보여주고 뒤에서 새로 받습니다** — 1분 지난 시세
# 때문에 화면이 멈추지 않습니다. 받은 값은 임시 폴더에도 남겨, 앱이 다시
# 켜져도 처음부터 받지 않습니다. 로더 안에서 st 를 부르지 않으므로 작업
# 스레드에서 미리 받아 둘 수 있습니다 (_warm_market).
# ──────────────────────────────────────────────────────────────────────────────

# wait_fresh: 저장된 시세가 60초를 넘겼으면 새 시세를 **3초까지** 기다립니다.
# 그 안에 오면 새 값만 보이고, 안 오면 그때만 묵은 값을 먼저 보여줍니다
# (2026-11-12 "옛 시세가 안 보이게" — 열자마자 뜨는 것과의 절충).
@swr.cached(config.CACHE_TTL_SEC, stale=1_800, keep=_any_quote_ok,
            wait_fresh=config.QUOTE_WAIT_FRESH_SEC)
def load_all(use_demo: bool) -> dict[str, dict[str, Quote]]:
    """모든 소스에서 시세를 모읍니다. 소스별 실패는 격리됩니다."""
    if use_demo:
        return demo_mod.demo_payload()

    payload: dict[str, dict[str, Quote]] = {"yahoo": {}, "naver": {}, "hyperliquid": {}}
    jobs = (
        ("yahoo", yahoo.fetch_quotes, config.live_symbols("yahoo")),
        ("naver", naver.fetch_quotes, config.live_symbols("naver")),
        ("hyperliquid", hyperliquid.fetch_quotes, config.live_symbols("hyperliquid")),
    )

    light = set(config.light_yahoo_symbols())

    def one(job):
        bucket, fetch, symbols = job
        try:
            if bucket == "yahoo":
                return bucket, fetch(symbols, light=light)
            return bucket, fetch(symbols)
        except Exception as exc:  # noqa: BLE001
            return bucket, {
                s: Quote.failed(s, f"{bucket} 소스 전체 실패: {exc}") for s in symbols
            }

    # 세 소스는 서로 기다릴 이유가 없습니다 — 전에는 야후 → 네이버 →
    # 하이퍼리퀴드를 차례로 기다렸습니다.
    with ThreadPoolExecutor(max_workers=3) as pool:
        for bucket, got in pool.map(one, jobs):
            payload[bucket] = got
    return payload


@swr.cached(600)
def load_fundamentals(use_demo: bool) -> dict[str, dict]:
    """밸류에이션 지표는 자주 바뀌지 않으므로 캐시를 10분으로 둡니다."""
    symbols = [sym for _label, sym in config.VALUATION_TICKERS]
    if use_demo:
        return demo_mod.demo_fundamentals(symbols, config.VALUATION_FIELDS)
    try:
        return yahoo.fetch_fundamentals(symbols, config.VALUATION_FIELDS)
    except Exception as exc:  # noqa: BLE001
        return {s: {"_error": str(exc)} for s in symbols}


@swr.cached(config.EDGAR_CACHE_TTL_SEC)
def load_filings(use_demo: bool) -> tuple[dict[str, list], dict[str, str]]:
    """EDGAR 공시. 캐시가 길어 화면을 그릴 때마다 요청하지 않습니다."""
    if use_demo:
        return demo_mod.demo_filings(), {}
    tickers = config.edgar_tickers()
    if not tickers:
        return {}, {}
    try:
        return edgar.fetch_for_tickers(
            tickers,
            config.EDGAR_USER_AGENT,
            cik_overrides=config.EDGAR_CIK_OVERRIDES,
            limit=config.EDGAR_FILING_LIMIT,
        )
    except Exception as exc:  # noqa: BLE001
        return {}, {t: f"EDGAR 조회 실패: {exc}" for t in tickers}


@swr.cached(config.DART_MAP_CACHE_TTL_SEC)
def load_corp_codes() -> tuple[dict, str]:
    """종목코드 → DART 고유번호 매핑. (매핑, 오류메시지)"""
    try:
        return dart.fetch_corp_codes(), ""
    except dart.DartKeyMissing as exc:
        return {}, str(exc)
    except Exception as exc:  # noqa: BLE001
        return {}, f"DART 고유번호 조회 실패: {exc}"


@swr.cached(config.DART_CACHE_TTL_SEC)
def load_dart_disclosures(use_demo: bool,
                          key_fp: str = "") -> tuple[dict[str, list], dict[str, str]]:
    """국내 공시 목록.

    key_fp 는 **쓰지 않습니다.** 캐시 키를 바꾸려고만 받습니다 —
    Secrets 에 DART 키를 넣는 순간 지문이 달라져 캐시가 자동으로
    무효화됩니다. 없으면 키 없이 실패한 결과가 TTL 동안 그대로
    남아서, 키를 넣어도 바뀌지 않습니다.
    """
    """한국 종목 공시. 키가 없으면 빈 결과 + 안내 메시지."""
    codes = config.dart_stock_codes()
    if use_demo:
        return demo_mod.demo_dart_disclosures(), {}
    if not codes:
        return {}, {}

    corp_map, map_err = load_corp_codes()
    if map_err:
        return {}, {"DART": map_err}

    out: dict[str, list] = {}
    errors: dict[str, str] = {}
    for code in codes:
        corp = dart.resolve_corp_code(code, corp_map, config.DART_CORP_CODE_OVERRIDES)
        if corp is None:
            errors[code] = f"'{code}' 의 DART 고유번호를 찾지 못했습니다."
            continue
        try:
            out[code] = dart.fetch_disclosures(
                corp,
                since_days=config.DART_DISCLOSURE_DAYS,
                limit=config.DART_DISCLOSURE_LIMIT,
            )
        except dart.DartError as exc:
            errors[code] = str(exc)
    return out, errors


@swr.cached(1_800, stale=6 * 3_600)
def load_my_filings(codes: tuple[str, ...], use_demo: bool, key_fp: str = ""
                    ) -> tuple[list, dict[str, str]]:
    """내 종목(보유 + 관심)의 공시 — **유형을 가리지 않고** 종목별로. 30분 저장.

    (시장 공시 모양의 목록 — 최신순, {코드: 실패 사유})
    """
    if use_demo:
        found = []
        for code, items in demo_mod.demo_dart_disclosures().items():
            if code in codes:
                found += [dart.to_market_filing(d, code) for d in items]
        return sorted(found, key=lambda f: f.date, reverse=True), {}
    if not codes:
        return [], {}
    corp_map, map_err = load_corp_codes()
    if map_err:
        return [], {"DART": map_err}

    def one(code: str):
        corp = dart.resolve_corp_code(code, corp_map, config.DART_CORP_CODE_OVERRIDES)
        if corp is None:
            return code, [], f"'{code}' 의 DART 고유번호를 찾지 못했습니다."
        try:
            items = dart.fetch_disclosures(corp, since_days=config.MY_FILINGS_DAYS,
                                           limit=config.MY_FILINGS_LIMIT)
        except dart.DartError as exc:
            return code, [], str(exc)
        return code, [dart.to_market_filing(d, code) for d in items], ""

    found, errors = [], {}
    for code, items, err in _pool_map(one, codes):
        found += items
        if err:
            errors[code] = err
    return sorted(found, key=lambda f: (f.date, f.rcept_no), reverse=True), errors


@swr.cached(config.DART_FINANCIALS_CACHE_TTL_SEC, stale=14 * 86_400)
def load_us_inventory_trends(use_demo: bool) -> tuple[dict[str, object], dict[str, str]]:
    """미국 기업 재고 지표 — EDGAR XBRL. 키가 필요 없습니다."""
    if use_demo:
        return demo_mod.demo_us_inventory_trends(), {}

    return _fetch_us_trends(list(config.CYCLE_US_TICKERS))


def _fetch_us_trends(tickers: list[str], names: dict | None = None,
                     quarters: int | None = None) -> tuple[dict[str, object], dict[str, str]]:
    """티커 목록 → EDGAR XBRL 재고 추세. 메모리 3사 · 트랙별 재고가 같이 씁니다."""
    names = names or {}
    if not tickers:
        return {}, {}

    trends: dict[str, object] = {}
    errors: dict[str, str] = {}

    try:
        ticker_map = edgar.fetch_ticker_map(config.EDGAR_USER_AGENT)
    except Exception as exc:  # noqa: BLE001
        return {}, {t: f"CIK 매핑 실패: {exc}" for t in tickers}

    for ticker in tickers:
        cik = config.EDGAR_CIK_OVERRIDES.get(ticker) or ticker_map.get(ticker.upper())
        if cik is None:
            errors[ticker] = f"'{ticker}' 의 CIK 를 찾지 못했습니다."
            continue

        collected: dict[str, list] = {}
        warnings: list[str] = []
        for key in ("inventory", "cost_of_sales", "revenue"):
            try:
                tag, facts = edgar_xbrl.fetch_first_available(
                    cik, cycle.XBRL_TAGS[key], config.EDGAR_USER_AGENT)
                collected[key] = facts
            except edgar_xbrl.XbrlError as exc:
                collected[key] = []
                warnings.append(f"{key}: {exc}")

        if not collected.get("inventory") or not collected.get("cost_of_sales"):
            errors[ticker] = (
                f"{ticker} 재고·매출원가를 가져오지 못했습니다."
                + (f" ({warnings[0]})" if warnings else "")
            )
            continue

        name = names.get(ticker) or next(
            (i.name for i in config.SECTION_WATCHLIST.instruments if i.symbol == ticker), ticker)
        trends[ticker] = cycle.build_trend_from_xbrl(
            name, ticker,
            collected["inventory"], collected["cost_of_sales"],
            collected.get("revenue") or [],
            quarters=quarters or config.CYCLE_XBRL_QUARTERS,
            errors=warnings,
        )

    return trends, errors


@swr.cached(config.DART_FINANCIALS_CACHE_TTL_SEC, stale=14 * 86_400)
def load_track_inventory(use_demo: bool) -> tuple[dict[str, dict], dict[str, str]]:
    """트랙별 재고 (낸드 · 레거시) — {트랙: {티커: 추세 또는 None}}, {티커: 오류}.

    데모에서는 비웁니다 — 가짜 재고로 트랙 카드에 신호를 붙이면 오해를 부릅니다.
    """
    if use_demo:
        return {}, {}
    groups: dict[str, dict] = {}
    errors: dict[str, str] = {}
    for track, tickers in config.CYCLE_TRACK_TICKERS.items():
        trends, errs = _fetch_us_trends(list(tickers), config.CYCLE_TRACK_NAMES)
        groups[track] = {t: trends.get(t) for t in tickers}
        errors.update(errs)
    return groups, errors


@swr.cached(7 * 86_400, stale=30 * 86_400, keep=lambda v: bool(v and v[0]), version=1)
def load_kr_backtest(use_demo: bool, key_fp: str = "", latest_marker: str = ""):
    """국내 2사 백테스트 — DART 2015년 1분기부터 최신 분기까지 (회사당 약 47회 호출).

    과거 분기는 바뀌지 않아 일주일 저장합니다. latest_marker 는 재고 지표(5분기)가 찾은
    최신 분기 — 새 분기보고서가 잡히면 표식이 바뀌어 자동으로 다시 받습니다. 반환: ({종목코드: cycle_backtest.Result}, {종목코드: 오류})
    """
    if use_demo:
        return {}, {"demo": "데모 모드에서는 받지 않습니다"}
    corp_map, map_err = load_corp_codes()
    if map_err:
        return {}, {"DART": map_err}
    results, errors = {}, {}
    for inst in config.cycle_instruments():
        corp = dart.resolve_corp_code(inst.symbol, corp_map, config.DART_CORP_CODE_OVERRIDES)
        if corp is None:
            errors[inst.symbol] = "DART 고유번호를 찾지 못했습니다"
            continue
        collected, warns = [], []
        year, quarter = dart.latest_available_quarter()
        while year >= 2015:
            try:
                accounts = dart.fetch_financials(corp, year, quarter, fs_div=config.CYCLE_FS_DIV)
                if accounts:
                    collected.append((year, quarter, config.CYCLE_FS_DIV, accounts))
            except dart.DartError as exc:
                if "조회된 데이터가 없습니다" not in str(exc):
                    warns.append(f"{year} {quarter}: {exc}")
            year, quarter = dart.previous_quarter(year, quarter)
        trend = cycle.build_trend(inst.name, inst.symbol, collected, warns)
        qs = cycle_backtest.from_trend(trend)
        latest = trend.latest.label if trend.latest else ""
        src = (f"DART 전체 재무제표(연결) {len(collected)}개 보고서 · 최신 {latest}. "
               "4분기 = 사업보고서 연간 − 3분기 누적(계산).")
        res = cycle_backtest.run(qs, company=inst.name, source=src, unit="KRW")
        results[inst.symbol] = res
        if warns:
            errors[inst.symbol] = f"{len(warns)}건 경고 — {warns[0]}"
    return results, errors


@swr.cached(43_200, stale=14 * 86_400)
def load_customs_memory(use_demo: bool, key_fp: str):
    """관세청 메모리(HS 8542.32) 수출 단가 — 월별. key_fp 는 키가 생기거나 바뀌면
    캐시를 새로 받게 하는 지문입니다 (키 자체는 캐시 키에 넣지 않음)."""
    if use_demo:
        return None, "데모 모드에서는 받지 않습니다"
    series = customs_trade.fetch(_today_kst())
    return series, series.error


@swr.cached(86_400, stale=14 * 86_400)
def load_hyperscaler_capex(use_demo: bool):
    """하이퍼스케일러 4사 설비투자 — 분기 공시라 하루 캐시면 충분합니다."""
    if use_demo:
        return None, "데모 모드에서는 받지 않습니다"
    try:
        ticker_map = edgar.fetch_ticker_map(config.EDGAR_USER_AGENT)
    except Exception as exc:  # noqa: BLE001
        return None, f"CIK 매핑 실패: {exc}"
    try:
        table = hyperscaler_capex.fetch(config.EDGAR_USER_AGENT, ticker_map,
                                        config.EDGAR_CIK_OVERRIDES)
    except Exception as exc:  # noqa: BLE001
        return None, f"수집 실패: {exc}"
    return table, ""


@swr.cached(config.DART_FINANCIALS_CACHE_TTL_SEC, stale=14 * 86_400)
def load_inventory_trends(use_demo: bool, key_fp: str = "") -> tuple[dict[str, object], dict[str, str]]:
    """재고 지표(레이어 2). 분기별 재무제표를 모아 추세로 만듭니다."""
    if use_demo:
        return demo_mod.demo_inventory_trends(), {}

    instruments = config.cycle_instruments()
    if not instruments:
        return {}, {}

    corp_map, map_err = load_corp_codes()
    if map_err:
        return {}, {"DART": map_err}

    trends: dict[str, object] = {}
    errors: dict[str, str] = {}

    for inst in instruments:
        corp = dart.resolve_corp_code(
            inst.symbol, corp_map, config.DART_CORP_CODE_OVERRIDES)
        if corp is None:
            errors[inst.symbol] = f"'{inst.symbol}' 의 DART 고유번호를 찾지 못했습니다."
            continue

        collected: list[tuple[int, str, str, list]] = []
        warnings: list[str] = []
        year, quarter = dart.latest_available_quarter()

        for _ in range(config.CYCLE_QUARTERS_BACK):
            try:
                accounts = dart.fetch_financials(
                    corp, year, quarter, fs_div=config.CYCLE_FS_DIV)
                if accounts:
                    collected.append((year, quarter, config.CYCLE_FS_DIV, accounts))
            except dart.DartError as exc:
                # 013(데이터 없음)은 정상 — 아직 공시 안 된 분기입니다
                if "조회된 데이터가 없습니다" not in str(exc):
                    warnings.append(f"{year} {quarter}: {exc}")
            year, quarter = dart.previous_quarter(year, quarter)

        if not collected:
            errors[inst.symbol] = (
                f"{inst.name} 의 재무제표를 가져오지 못했습니다."
                + (f" ({warnings[0]})" if warnings else "")
            )
            continue

        trends[inst.symbol] = cycle.build_trend(
            inst.name, inst.symbol, collected, warnings)

    return trends, errors


@swr.cached(config.NEWS_CACHE_TTL_SEC)
def load_news(targets: tuple[tuple[str, str, str], ...], use_demo: bool) -> dict[str, list]:
    """신호가 잡힌 종목에만 헤드라인을 붙입니다."""
    if not targets:
        return {}
    if use_demo:
        return demo_mod.demo_news([t[0] for t in targets])
    try:
        return news.fetch_for_many(list(targets), limit=config.NEWS_PER_TICKER)
    except Exception:  # noqa: BLE001 - 뉴스는 보조이므로 조용히 비웁니다
        return {}


def _chart_ttl(market: str = "kr", use_demo: bool = False) -> float:
    """차트 조건을 얼마나 자주 다시 계산하나 — 장중 5분, 그 밖에는 1시간.

    일봉 지표는 종가에 확정되지만, 장중에도 '오늘 봉이 지금 가격에서
    끝난다면' 의 값은 계속 움직입니다. 1시간에 한 번이면 장중에 보기에
    너무 굼떴습니다 (2026-11-12 "차트는 실시간이어야 쓸만하지 않나").
    """
    try:
        return config.CHART_TTL_OPEN_SEC if calendar_events.is_open(market) \
            else config.CHART_TTL_CLOSED_SEC
    except Exception:  # noqa: BLE001
        return 3_600.0


def _chart_bars_ttl(market: str = "kr", ticker: str = "", use_demo: bool = False) -> float:
    return _chart_ttl(market, use_demo)


@swr.cached(_chart_bars_ttl, stale=6 * 3_600)
def load_chart_bars(market: str, ticker: str, use_demo: bool):
    """종목 하나의 일봉(시·고·저·종·거래량·날짜) — 캔들 차트용. (묶음, 오류)

    2026-11-12 "차트 연동". 표(load_chart_rows)는 50종목의 판정만 들고 있고
    원래 봉은 버립니다 — 전 종목의 봉을 다 들고 다니면 스냅샷이 두 배가
    됩니다. 차트는 **고른 한 종목만** 그리므로 그때 한 번 받습니다 (요청 1회,
    장중 5분 · 그 밖에는 1시간 저장). 출처와 순서는 표와 같습니다.
    """
    if use_demo:
        cands = config.chart_candidates(market)
        ohlc, errs = demo_mod.demo_chart_ohlc(cands)
        return (ohlc.get(ticker) or {}), errs.get(ticker, "")
    if market == "kr":
        data, err = naver.fetch_ohlc(ticker)
        if data:
            return data, ""
        try:
            syms = kr_screen.yahoo_symbols(ticker)
            got, _e = yahoo.fetch_ohlc(list(syms))
            for sym in syms:
                if got.get(sym):
                    return got[sym], ""
        except Exception as exc:  # noqa: BLE001
            return {}, f"{err or '네이버 실패'} → 야후도 실패: {type(exc).__name__}"
        return {}, f"{err or '네이버 실패'} → 야후도 비었음"
    try:
        got, errs = yahoo.fetch_ohlc([ticker])
    except Exception as exc:  # noqa: BLE001
        return {}, f"야후 일봉 실패: {type(exc).__name__}"
    return (got.get(ticker) or {}), (errs.get(ticker, "") if not got.get(ticker) else "")


def kr_ohlc_for(codes: list[str]) -> tuple[dict, dict]:
    """국내 일봉 — 네이버 먼저, 못 받은 종목만 야후(.KS/.KQ). ({코드: 봉}, {코드: 이유}).

    화면(load_chart_rows)과 수집기(chart_kr.json)가 같이 씁니다.
    """
    ohlc, nerr = naver.fetch_ohlc_many(codes)
    missing = [c for c in codes if c not in ohlc]
    yahoo_note = "야후도 비었음"
    if missing:
        try:
            got, _ye = yahoo.fetch_ohlc(
                kr_screen.all_symbols([(c, "") for c in missing]))
        except Exception as exc:  # noqa: BLE001
            got, yahoo_note = {}, f"야후도 실패: {type(exc).__name__}"
        for code in missing:
            for sym in kr_screen.yahoo_symbols(code):
                if got.get(sym):
                    ohlc[code] = got[sym]
                    break
    errs = {c: f"{nerr.get(c, '네이버 실패')} → {yahoo_note}"
            for c in codes if c not in ohlc}
    return ohlc, errs


@swr.cached(_chart_ttl, stale=6 * 3_600)
def load_chart_rows(market: str, use_demo: bool):
    """차트 조건 — 후보의 1년 일봉(고·저·종) → 종목별 지표 한 줄.

    한국은 네이버 먼저, 못 받은 종목만 야후(.KS/.KQ). 미국은 야후.
    장중에는 5분, 장이 닫히면 1시간 저장합니다 (_chart_ttl). 장중의 오늘
    봉은 아직 완성되지 않은 값이라, 지표도 장 마감 뒤에 확정됩니다.
    """
    cands = config.chart_candidates(market)
    if use_demo:
        ohlc, errs = demo_mod.demo_chart_ohlc(cands)
        return chart_signals.build_rows(cands, ohlc, errs)
    ohlc: dict = {}
    errs: dict[str, str] = {}
    if market == "kr":
        ohlc, errs = kr_ohlc_for([c for c, _n in cands])
    else:
        try:
            ohlc, errs = yahoo.fetch_ohlc([t for t, _n in cands])
        except Exception as exc:  # noqa: BLE001
            errs = {t: f"야후 일봉 실패: {exc}" for t, _n in cands}
    return chart_signals.build_rows(cands, ohlc, errs)


@swr.cached(900)
def load_daily_brief(market: str, use_demo: bool):
    """전일 장 브리핑 — 지수·업종 ETF·보유 종목의 최근 한 달 일봉.

    15분 저장. '끝난 거래일' 판정이 현재 시각에 달려 있어서(장 마감 전후로
    결과가 바뀝니다) 길게 저장하면 마감 뒤에도 그 전날을 보여줍니다.
    """
    spec = config.daily_brief_spec(market)
    now = dt.datetime.now(KST)
    if use_demo:
        today = now.astimezone(ZoneInfo(spec["tz"])).date().isoformat()
        bars, errs = demo_mod.demo_daily_bars(market, today)
    else:
        try:
            bars, errs = yahoo.fetch_daily_bars(config.daily_brief_symbols(market))
        except Exception as exc:  # noqa: BLE001
            bars, errs = {}, {s_: f"{type(exc).__name__}: {exc}"
                              for s_, _l in spec["indices"]}
    return daily_brief.build(market, spec, bars, now, errs)


@swr.cached(1_800)
def load_close_headlines(use_demo: bool):
    """한국장·미국장 마감 기사 제목 (구글 뉴스). {키: [Headline]}."""
    specs = tuple(config.DAILY_BRIEF[m]["news"] for m in config.DAILY_BRIEF)
    if use_demo:
        return demo_mod.demo_sector_news(specs + (("_", "_", "_"),))[0]
    try:
        # 마감 기사는 오늘 · 어제 것만 (11/13 '오래된 기사' 점검 때 같이 고침)
        return news.fetch_sector_news(specs, limit=3, max_days=2)[0]
    except Exception:  # noqa: BLE001 - 기사는 보조입니다
        return {}


@swr.cached(1_800)
def load_research(kind: str, use_demo: bool):
    """증권사 리포트 목록 (산업분석 / 시황정보). (목록, 오류)."""
    if use_demo:
        ind, mk = demo_mod.demo_research()
        return (ind if kind == "industry" else mk), ""
    try:
        return research.fetch(
            kind, pages=config.RESEARCH_PAGES if kind == "industry" else 1)
    except Exception as exc:  # noqa: BLE001
        return [], f"{type(exc).__name__}: {exc}"


@swr.cached(1_800, stale=7 * 86_400)
def load_universe(market: str, use_demo: bool) -> dict:
    """전수 심사 결과 — 수집기가 data 브랜치에 올린 universe_{us|kr}.json.

    {} 이면 파일이 아직 없거나 깨진 것 — 화면은 손으로 고른 후보로 돌아갑니다.
    이 서버는 전수 심사를 **직접 하지 않습니다** (미국 500 · 한국 350종목은
    화면에서 받을 양이 아닙니다 — universe.py 머리말). 30분 저장.
    """
    if use_demo:
        return {}
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    url = config.UNIVERSE_URLS.get(market)
    if not url:
        return {}
    req = urllib.request.Request(url, headers={"User-Agent": "dash-universe/1",
                                               "Accept-Encoding": "gzip"})
    config.add_github_auth(req)  # 비공개 저장소(11/13)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            blob = resp.read(8_000_000)
            if resp.headers.get("Content-Encoding") == "gzip":
                import gzip  # noqa: PLC0415
                blob = gzip.decompress(blob)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}
        raise
    return universe.parse(blob.decode("utf-8", "replace"))


@swr.cached(600, stale=7 * 86_400)        # 11/16: 30분 → 10분 (새 요약이 빨리 보이게)
def load_report_summaries(use_demo: bool) -> dict:
    """리포트 AI 요약 — 수집기가 data 브랜치에 올린 summaries.json.

    {"items": {이름: 항목}, "made": 만든 시각(초), "note": 없을 때의 사유}.
    요약은 이 서버가 만들지 않습니다 (키를 서버에 두지 않으려고). 수집기가
    Claude API 로 만들어 올린 파일을 읽기만 합니다. 10분 저장(11/16, 전 30분).
    파일이 아직 없는 것(404)은 실패가 아니라 '아직 켜지 않음' 입니다.
    """
    if use_demo:
        return {"items": demo_mod.demo_report_summaries(), "made": 0, "note": ""}
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    req = urllib.request.Request(config.SUMMARY_URL, headers={"User-Agent": "dash-summary/1"})
    config.add_github_auth(req)  # 비공개 저장소(11/13)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            text = resp.read(4_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"items": {}, "made": 0, "note": "아직 요약 파일이 없습니다"}
        raise
    items = report_summary.parse(text)
    made = 0
    try:
        made = int(json.loads(text).get("made") or 0)
    except Exception:  # noqa: BLE001
        pass
    return {"items": items, "made": made, "note": "" if items else "요약 파일이 비어 있습니다"}


@swr.cached(3 * 3_600, stale=2 * 86_400)
def load_semi_research(use_demo: bool) -> dict:
    """반도체 리포트 — 산업분석 중 반도체 + 삼성전자·SK하이닉스 종목 리포트.

    {"industry": [Report], "stocks": {코드: [Report]}, "errors": {이름: 사유},
     "scanned": 훑은 산업 리포트 수}. 3시간 저장.
    리포트마다 미리보기·PDF·증권사 의견을 채우려면 상세를 따로 불러야
    해서(건당 요청 1회) 목록마다 앞 SEMI_DETAIL_LIMIT 건만 채웁니다.
    """
    if use_demo:
        return demo_mod.demo_semi_research()
    out: dict = {"industry": [], "stocks": {}, "errors": {}, "scanned": 0}
    try:
        everything, err = research.fetch("industry", pages=config.SEMI_RESEARCH_PAGES)
    except Exception as exc:  # noqa: BLE001
        everything, err = [], f"{type(exc).__name__}: {exc}"
    out["scanned"] = len(everything)
    semis = [r for r in everything if semi_research.is_semi(r)]
    if err and not everything:
        out["errors"]["산업분석"] = err
    try:
        research.enrich(semis, limit=config.SEMI_DETAIL_LIMIT)
    except Exception:  # noqa: BLE001 - 미리보기는 없어도 목록은 씁니다
        pass
    out["industry"] = semis

    def one(pair):
        code, name = pair
        try:
            items, e = research.fetch_stock(code, pages=config.SEMI_STOCK_PAGES)
            research.enrich(items, limit=config.SEMI_DETAIL_LIMIT)
            return code, name, items, e
        except Exception as exc:  # noqa: BLE001
            return code, name, [], f"{type(exc).__name__}: {exc}"

    for code, name, items, e in _pool_map(one, semi_research.STOCKS, workers=2):
        out["stocks"][code] = items
        if e and not items:
            out["errors"][name] = e
    return out


@swr.cached(21_600)
def load_release_dates(use_demo: bool, key_fp: str = ""):
    """FRED 발표 일정 (앞으로 60일). (응답, 오류). 하루에 몇 번 바뀌지 않습니다."""
    if use_demo:
        return demo_mod.demo_fred_release_dates(), ""
    try:
        return fred.fetch_release_dates(60), ""
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


@swr.cached(86_400)
def load_sector_names(pairs: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """ETF 이름 — 코드 검증용. 이름은 바뀌지 않으므로 하루 동안 저장합니다.

    전에는 30분마다 일봉과 함께 14번 더 불렀습니다. 야후의 .info 는
    종목당 1초 안팎이라 섹터 온도를 여는 시간의 큰 몫이었습니다.
    """
    names: dict[str, str] = {}
    try:
        info = yahoo.fetch_fundamentals([sym for _c, sym in pairs], ())
        for code, sym in pairs:
            names[code] = str((info.get(sym) or {}).get("_name") or "")
            if names[code] == sym:      # 이름을 못 받으면 심볼을 돌려줍니다
                names[code] = ""
    except Exception:  # noqa: BLE001 - 이름은 검증용이라 없어도 됩니다
        pass
    return names


@swr.cached(1_800)
def load_sector_heat(use_demo: bool):
    """KODEX 업종 ETF 14개 → 섹터 온도.

    일봉은 장중에도 1일 수익률이 바뀌므로 캐시를 30분으로 둡니다.
    이름(야후 shortName)은 코드 검증용이라 같이 받습니다 — 한 번 더
    호출하는 비용(14회)이 들지만, 틀린 코드를 조용히 쓰는 것보다 낫습니다.
    """
    specs = config.KR_SECTOR_ETFS
    if use_demo:
        return demo_mod.demo_sector_heat(specs)
    # 2026-11-12 실제 화면: 코스피가 +3.7% 인 장중에 KODEX 200 의 '1일' 이
    # +0.8% 였습니다 — 야후 일봉이 **어제까지**였고, 화면은 그걸 모르고
    # '1일' 이라고 적었습니다. 네이버 일봉을 먼저 받고(차트 조건과 같은
    # 출처), 마지막 봉 날짜를 같이 들고 와서 화면이 '언제까지 반영됐는지'
    # 적게 합니다. 못 받은 종목만 야후로 메웁니다.
    syms = {s[0]: f"{s[0]}.KS" for s in specs}
    codes = list(syms)
    dates: dict[str, str] = {}
    closes, _vols, nerr = naver.fetch_daily_many(codes, dates=dates)
    errors = {c: nerr.get(c, "") for c in codes if c not in closes}
    missing = [c for c in codes if c not in closes]
    if missing:
        ydates: dict[str, str] = {}
        try:
            got, yerr = yahoo.fetch_closes([syms[c] for c in missing], dates=ydates)
        except Exception as exc:  # noqa: BLE001
            got, yerr = {}, {syms[c]: f"{type(exc).__name__}: {exc}" for c in missing}
        for code in missing:
            sym = syms[code]
            if got.get(sym):
                closes[code] = got[sym]
                dates[code] = ydates.get(sym, "")
                errors.pop(code, None)
            else:
                errors[code] = (f"{nerr.get(code, '네이버 실패')} → "
                                f"야후: {yerr.get(sym, '비었음')}")
    names = load_sector_names(tuple(syms.items()))
    closes = {code: closes.get(code) or [] for code in codes}
    return sector_heat.build(specs, closes, names, errors, dates)


@swr.cached(3_600)
def load_kr_vol_profiles(use_demo: bool):
    """국내 후보(코스피 + 코스닥)의 1년 일봉 → 변동성 프로파일.

    **네이버 먼저, 실패한 종목만 야후.** 전에는 야후만 썼는데 코스피/
    코스닥 접미사를 몰라 종목마다 두 번씩(최대 80회) 불렀고, 클라우드에서
    야후가 막히면 전부 비어 '0건' 이 됐습니다. 오류 사전에는 출처를 같이
    적어 화면의 '걸러진 단계' 표가 원인을 말할 수 있게 합니다.
    """
    cands = list(config.screen_kr_candidates())
    if use_demo:
        # 데모 함수가 이미 (프로파일들, 오류)를 돌려줍니다. 한 번 더 싸면
        # 화면이 (목록, 사전)을 프로파일로 읽다 죽습니다 (2026-11-12 발견).
        return demo_mod.demo_kr_vol_profiles(cands)
    return kr_vol_profiles_for(cands)


def kr_vol_profiles_for(cands: list) -> tuple[list, dict]:
    """후보 목록 → (변동성 프로파일들, 오류). 화면과 수집기(전수 심사)가 같이 씁니다."""
    codes = [c for c, _n in cands]
    closes, vols, nerr = naver.fetch_daily_many(codes)
    missing = [c for c in codes if c not in closes]
    yerr: dict[str, str] = {}
    if missing:
        yvols: dict[str, list[float]] = {}
        try:
            ycl, _ye = yahoo.fetch_closes(
                kr_screen.all_symbols([(c, "") for c in missing]), volumes=yvols)
        except Exception as exc:  # noqa: BLE001
            ycl, yerr = {}, {c: f"야후도 실패: {exc}" for c in missing}
        for code in missing:
            for sym in kr_screen.yahoo_symbols(code):
                if ycl.get(sym):
                    closes[code], vols[code] = ycl[sym], yvols.get(sym) or []
                    break
    profiles, errors = [], {}
    for code, name in cands:
        if code not in closes:
            errors[code] = (f"{nerr.get(code, '네이버 실패')} → "
                            f"{yerr.get(code, '야후도 비었음')}")
            continue
        prof = kr_screen.profile(code, name, closes[code], vols.get(code))
        profiles.append(prof)
        if prof.error:
            errors[code] = prof.error
    return profiles, errors


@swr.cached(3_600)
def load_kr_value_rows(use_demo: bool):
    """국내 후보의 PBR · PER · 배당수익률.

    **네이버 투자지표 먼저, 빈 종목만 야후.** 야후 .info 는 국내 종목의
    PER·PBR 을 자주 비워 두고, 종목당 1~2초라 50종목이면 느립니다.
    두 출처 모두 '집계값' 이라 기준 시점이 다를 수 있습니다 — 화면에
    그렇게 적습니다.
    """
    cands = list(config.screen_kr_candidates())
    if use_demo:
        return demo_mod.demo_kr_value_rows(cands)
    return kr_value_rows_for(cands)


def kr_value_rows_for(cands: list, *, yahoo_fallback: bool = True) -> list:
    """후보 목록 → PBR · PER · 배당 줄. 화면과 수집기(전수 심사)가 같이 씁니다.

    yahoo_fallback=False 면 네이버가 비운 종목을 야후로 다시 묻지 않습니다 —
    야후 .info 는 종목당 1~2초라 350종목 전수 심사에서는 쓰지 않습니다.
    """
    nav = naver.fetch_valuation_many([c for c, _n in cands])
    rows: list = []
    need_yahoo = []
    for code, name in cands:
        got = nav.get(code) or {}
        if got.get("error") == "" :
            rows.append(kr_screen.ValueRow(
                ticker=code, name=name, pbr=got.get("pbr"), per=got.get("per"),
                div_yield=got.get("div_yield")))
        else:
            need_yahoo.append((code, name, got.get("error") or "네이버 실패"))
    if not need_yahoo:
        return rows
    if not yahoo_fallback:
        return rows + [kr_screen.ValueRow(c, n, error=e) for c, n, e in need_yahoo]
    cands = [(c, n) for c, n, _e in need_yahoo]
    nerr = {c: e for c, _n, e in need_yahoo}
    fields = (("priceToBook", "PBR", "num2"),
              ("trailingPE", "PER", "num2"),
              ("dividendYield", "배당수익률", "pct"))
    syms: list[str] = []
    for code, _n in cands:
        syms.extend(kr_screen.yahoo_symbols(code))
    try:
        raw = yahoo.fetch_fundamentals(syms, fields)
    except Exception as exc:  # noqa: BLE001
        return rows + [kr_screen.ValueRow(c, n, error=f"{nerr[c]} → 야후 실패: {exc}")
                       for c, n in cands]
    for code, name in cands:
        got = {}
        for sym in kr_screen.yahoo_symbols(code):
            cell = raw.get(sym) or {}
            if cell.get("_error") is None and any(
                    cell.get(k) is not None for k in
                    ("priceToBook", "trailingPE", "dividendYield")):
                got = cell
                break
        dy = got.get("dividendYield")
        # 야후는 배당수익률을 0.025(비율) 로 줄 때와 2.5(%) 로 줄 때가
        # 둘 다 있습니다. 1 미만이면 비율로 보고 100 을 곱합니다.
        if dy is not None and dy < 1.0:
            dy *= 100.0
        rows.append(kr_screen.ValueRow(
            ticker=code, name=name,
            pbr=got.get("priceToBook"), per=got.get("trailingPE"),
            div_yield=dy,
            error="" if got else f"{nerr[code]} → 야후도 비었음",
        ))
    return rows


@swr.cached(3_600)
def load_inflation(use_demo: bool, key_fp: str = ""):
    """물가 계열 → 속도 분석. 월 1회 발표라 캐시를 1시간으로 둡니다."""
    specs = config.INFLATION_SERIES
    if use_demo:
        return demo_mod.demo_inflation(specs), {}
    series, errors = fred.fetch_many([sid for sid, _l, _sa in specs], years=3)
    out = []
    for sid, label, sa in specs:
        ser = series.get(sid)
        if ser is None:
            out.append(inflation.Reading(
                key=sid, label=label, seasonally_adjusted=sa,
                error=errors.get(sid, "계열을 받지 못했습니다.")))
            continue
        pts = [(o.date.isoformat(), o.value) for o in ser.observations]
        out.append(inflation.build(sid, label, pts, seasonally_adjusted=sa))
    return out, errors


@swr.cached(3_600)
def load_liquidity(use_demo: bool, key_fp: str = ""):
    """순유동성 + 참고 계열."""
    if use_demo:
        return demo_mod.demo_liquidity()
    ids = [sid for _k, sid, _l, _u in config.LIQUIDITY_SERIES]
    ids += [row[0] for row in config.LIQUIDITY_EXTRA]
    series, errors = fred.fetch_many(ids, years=2)

    def comp(key, sid, label, unit):
        ser = series.get(sid)
        if ser is None or not ser.observations:
            return liquidity.Component(
                key=key, label=label, unit=unit,
                error=errors.get(sid, f"{sid} 를 받지 못했습니다."))
        obs = ser.observations
        # 4주 전 — 주간 계열이면 4개 전, 일간이면 20개 전쯤입니다.
        back = 4 if len(obs) < 200 else 20
        prev = obs[-back].value if len(obs) > back else None
        return liquidity.Component(
            key=key, label=label, unit=unit, raw=obs[-1].value,
            period=obs[-1].date.isoformat(), prev=prev)

    parts = [comp(k, sid, lab, u)
             for k, sid, lab, u in config.LIQUIDITY_SERIES]
    nl = liquidity.net_liquidity(*parts)

    # 참고 계열도 **단위를 검사합니다.** 전에는 검사 없이 그대로 찍어서,
    # 단위가 틀리면 조용히 이상한 숫자가 나갔습니다 (TGA 가 그랬습니다).
    extra = []
    for sid, label, unit, currency, lo, hi in config.LIQUIDITY_EXTRA:
        ser = series.get(sid)
        if ser is None or not ser.observations:
            extra.append((label, "—", (errors.get(sid) or "받지 못함")[:44]))
            continue
        obs = ser.observations[-1]
        c = liquidity.Component(key=sid, label=label, unit=unit,
                                raw=obs.value, currency=currency,
                                sane_range=(lo, hi))
        problem = c.sanity()
        if problem:
            extra.append((label, "— (단위 확인 필요)", problem[:120]))
            continue
        extra.append((label, f"{c.billions / 1000:,.2f}조 {currency}",
                      obs.date.isoformat()))
    return nl, extra


@swr.cached(3_600, version=3)       # 3: 계열 교체 (2026-11-12)
def load_kr_macro(use_demo: bool, key_fp: str = ""):
    """한국 경제지표 (FRED 경유). 2026-11-12 살아 있는 계열로 교체."""
    if use_demo:
        return demo_mod.demo_kr_macro(config.KR_MACRO_SERIES)
    series, errors = fred.fetch_many(
        [sid for sid, _l in config.KR_MACRO_SERIES], years=3)
    return [
        macro_mod.kr_macro_row(label, config.KR_MACRO_KIND.get(sid, "index"),
                               series.get(sid), errors.get(sid, ""))
        for sid, label in config.KR_MACRO_SERIES
    ]


@swr.cached(1_800, version=1)
def load_sector_news(use_demo: bool):
    """섹터별 헤드라인. 30분 캐시 — 뉴스는 보조입니다.

    섹터마다 SECTOR_NEWS_POOL(8)개 묶음을 순위대로 돌려줍니다 (11/16). 섹터 칸은
    앞 SECTOR_NEWS_PER(3)개만 보이고, 나머지는 '오늘 꼭 읽기' 판정 후보입니다.
    """
    if use_demo:
        return demo_mod.demo_sector_news(config.KR_SECTORS)
    try:
        # 11/13 '읽을만한 정보로': 최신순 → 사건별 순위 (sources/news.rank_stories)
        return news.fetch_sector_news(config.KR_SECTORS,
                                      limit=config.SECTOR_NEWS_POOL,
                                      max_days=config.SECTOR_NEWS_DAYS,
                                      rank=True,
                                      must=config.SECTOR_NEWS_MUST,
                                      avoid=config.SECTOR_NEWS_AVOID,
                                      tier=config.NEWS_TIER_SOURCES)
    except Exception as exc:  # noqa: BLE001
        return {}, {"_": f"{type(exc).__name__}: {exc}"}


@swr.cached(1_800, version=1)
def load_us_news(use_demo: bool):
    """미국 주제별 헤드라인 (config.US_SECTORS). 한국 섹터 뉴스와 같은 틀 · 30분 캐시.

    11/19 사용자: "미국장은 왜 한국 뉴스가 뜨지 — 미국 걸로". 구글 뉴스를 한국어로 부르되
    주제가 미국입니다 (연준 · 물가 · 뉴욕증시 · 빅테크 · 반도체 · 헬스케어 · 리츠 · 스테이블코인 · 정책).
    """
    if use_demo:
        return demo_mod.demo_sector_news(config.US_SECTORS)
    try:
        return news.fetch_sector_news(config.US_SECTORS,
                                      limit=config.SECTOR_NEWS_POOL,
                                      max_days=config.SECTOR_NEWS_DAYS,
                                      rank=True,
                                      must=config.SECTOR_NEWS_MUST,
                                      avoid=config.SECTOR_NEWS_AVOID,
                                      tier=config.NEWS_TIER_SOURCES)
    except Exception as exc:  # noqa: BLE001
        return {}, {"_": f"{type(exc).__name__}: {exc}"}


def _news_mine(use_demo: bool) -> dict[str, tuple[str, ...]]:
    """'내 종목' 이름표 — 보유(Secrets) + 관심종목. {표시 이름: (제목에서 찾을 낱말, …)}.

    미국 종목은 한국 매체가 쓰는 이름(config.NEWS_NAME_KO)으로 찾고, 모르는
    종목은 뺍니다 (영문 티커로 찾으면 엉뚱한 기사에 걸림). ETF 도 뺍니다.
    이 이름표는 화면에만 쓰고 어디에도 저장하지 않습니다.
    """
    names: list[str] = []
    kr_names = _kr_name_map()
    try:
        positions, _bad, _src = portfolio.load(use_demo)
    except Exception:  # noqa: BLE001
        positions = []
    for p in positions:
        nm = (kr_names.get(p.symbol) if p.market == "kr"
              else config.NEWS_NAME_KO.get(p.symbol, ""))
        names.append(nm or "")
    for inst in config.SECTION_WATCHLIST.instruments:
        names.append(inst.name if inst.source == "naver"
                     else config.NEWS_NAME_KO.get(inst.symbol, ""))
    out: dict[str, tuple[str, ...]] = {}
    for nm in names:
        nm = (nm or "").strip()
        if len(nm) < 2 or "ETF" in nm or nm in out:
            continue
        out[nm] = (nm, *config.NEWS_NAME_ALIASES.get(nm, ()))
    return out


def _news_upcoming(use_demo: bool) -> list[tuple[str, tuple[str, ...]]]:
    """며칠 안 일정 → [(꼬리표 '금통위 D-2', 찾을 낱말)] (11/16 제안 2).

    주요 일정 탭과 같은 목록(공식 표 + FRED 발표일, 기다리지 않음). 실패하면 빈 목록.
    """
    try:
        events, _w, today = _calendar_events(None, use_demo,
                                             days=config.NEWS_SCHEDULE_DAYS, soft=True)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for e in events:
        for key, words in config.NEWS_SCHEDULE_WORDS.items():
            if key in e.title:
                out.append((f"{key} {calendar_events.d_day(e, today)}", words))
                break
    return out


def _news_triage(sector_news: dict, use_demo: bool):
    """섹터 뉴스 → (꼭 읽기, 볼 만함). 실패하면 빈 둘 — 뉴스는 보조입니다."""
    try:
        return news.triage(sector_news or {}, kinds=config.NEWS_EVENT_KINDS,
                           light=config.NEWS_LIGHT_WORDS,
                           target_words=config.NEWS_TARGET_WORDS,
                           mine=_news_mine(use_demo), upcoming=_news_upcoming(use_demo),
                           amount_rules=config.NEWS_AMOUNT_RULES,
                           rules=config.NEWS_TRIAGE_RULES)
    except Exception:  # noqa: BLE001
        return [], []


def _filings_ok(value) -> bool:
    scan = value[0] if isinstance(value, tuple) and value else None
    return bool(getattr(scan, "filings", None))


@swr.cached(1_800, stale=6 * 3_600, keep=_filings_ok)
def load_market_filings(use_demo: bool, key_fp: str = ""):
    """시장 전체 주요 공시 → (FilingScan, 오류).

    주말을 넘겨도 비지 않게 5일을 봅니다. 30분 캐시 + 6시간 묵은 값 허용 —
    공시는 장중에도 계속 올라오지만 30분 늦는다고 판단이 바뀌는 종류는
    아닙니다 (급한 건 HTS 알림이 먼저입니다)."""
    if use_demo:
        return demo_mod.demo_filing_scan(), ""
    try:
        return dart.scan_market_filings(days=5, limit=300), ""
    except Exception as exc:  # noqa: BLE001
        return dart.FilingScan(filings=[]), f"{type(exc).__name__}: {exc}"


@swr.cached(86_400)
def load_kr_companies(codes: tuple[str, ...], use_demo: bool,
                      key_fp: str = "") -> dict:
    """국내 기업개황. 회사 정보는 거의 안 바뀌므로 캐시를 하루로 둡니다.

    key_fp 는 DART 키 지문입니다 — 키를 바꿨는데 실패한 결과가 캐시에
    남아 있으면 넣어도 안 바뀝니다. 캐시 키에 넣어 자동 무효화합니다.
    """
    if not codes:
        return {}
    if use_demo:
        return demo_mod.demo_kr_companies(codes)
    out: dict = {}
    try:
        corp_map = dart.fetch_corp_codes()
    except Exception as exc:  # noqa: BLE001
        return {c: dart.CompanyProfile(stock_code=c, error=str(exc))
                for c in codes}
    for code in codes:
        try:
            corp = dart.resolve_corp_code(code, corp_map)
            if not corp:
                out[code] = dart.CompanyProfile(
                    stock_code=code, error="DART 고유번호를 찾지 못했습니다.")
                continue
            out[code] = dart.fetch_company(corp, code)
        except Exception as exc:  # noqa: BLE001
            out[code] = dart.CompanyProfile(stock_code=code, error=str(exc))
    return out


@swr.cached(21_600, version=2)      # 2: 제목 검색으로 찾기 — 저장된 '못 찾음' 을 버림
def load_kr_exports(use_demo: bool):
    """한국 반도체 수출. 월 1회 발표라 캐시를 6시간으로 둡니다.

    실패를 예외로 올리지 않습니다 — 이 경로는 검증되지 않았고, 막혔다고
    메모리 사이클 탭 전체가 비면 안 됩니다. 실패 사유를 함께 돌려줍니다.
    """
    if use_demo:
        return demo_mod.demo_kr_exports(), ""
    try:
        from sources import kr_exports as kx
        return kx.fetch_latest(), ""
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


def fetch_remote_briefings(today: dt.date | None = None, get=None) -> list:
    """briefings 브랜치의 아침 브리핑 — 최근 며칠 치를 날짜로 직접 찾아 받습니다.

    마크다운(.md)만 받습니다 — 화면은 이 글을 HTML 로 풀지 않고 마크다운으로만
    그립니다. 없는 날(404)은 건너뛰고, 통신 실패는 그 날짜만 빠집니다.
    """
    import concurrent.futures as cf  # noqa: PLC0415
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    today = today or dt.datetime.now(KST).date()
    days = [(today - dt.timedelta(days=i)).isoformat()
            for i in range(config.BRIEFING_REMOTE_DAYS)]
    base = os.path.join(swr.DISK_DIR, "briefings_remote")
    os.makedirs(base, exist_ok=True)

    def one(day: str):
        url = config.BRIEFING_REMOTE_URL.format(date=day)
        try:
            if get is not None:
                text = get(url)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "dash-briefing/1"})
                config.add_github_auth(req)  # 비공개 저장소(11/13)
                with urllib.request.urlopen(req, timeout=6) as resp:
                    text = resp.read(400_000).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - 없는 날 · 통신 실패
            return None
        if not text or not text.strip():
            return None
        path = os.path.join(base, f"{day}.md")
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError:
            return None
        return bfs.load_one(path)

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        got = [b for b in pool.map(one, days) if b is not None]
    got.sort(key=lambda b: b.date, reverse=True)
    return got


@swr.cached(900, stale=2 * 86_400)
def load_remote_briefings(use_demo: bool) -> list:
    """아침 브리핑 (briefings 브랜치). 15분 저장 — 아침에 올라온 글이 곧 보이게."""
    if use_demo:
        return []
    return fetch_remote_briefings()


@swr.cached(60, disk=False)
def load_briefings() -> list:
    """증시 브리핑 — 저장소 폴더(briefings/)의 글 + briefings 브랜치의 아침 브리핑.

    같은 날짜가 둘 다 있으면 폴더의 글(손으로 넣은 것)을 씁니다. 아침 브리핑은
    **기다리지 않습니다** — 받아 둔 것이 있으면 쓰고, 없으면 뒤에서 받기 시작해
    다음 화면부터 보입니다.
    """
    try:
        remote = load_remote_briefings.peek(False) or []
    except Exception:  # noqa: BLE001
        remote = []
    return _merge_briefings(bfs.load_all(BRIEFING_PATH), remote)


def _merge_briefings(local: list, remote: list) -> list:
    have = {b.date for b in local}
    out = list(local) + [b for b in remote if b.date not in have]
    out.sort(key=lambda b: b.date, reverse=True)
    return out


@swr.cached(config.MACRO_CACHE_TTL_SEC)
def load_macro(use_demo: bool, key_fp: str = "") -> tuple[dict, dict]:
    """FRED 매크로 계열. 키가 필요 없어 설정 없이 바로 동작합니다.

    캐시가 깁니다 — 월간 통계는 하루에 몇 번 조회해도 같은 값입니다.
    """
    if use_demo:
        return demo_mod.demo_macro_series()
    try:
        return fred.fetch_many(config.macro_series_ids(),
                               years=config.MACRO_SERIES_YEARS)
    except Exception as exc:  # noqa: BLE001
        return {}, {sid: str(exc) for sid in config.macro_series_ids()}


@swr.cached(config.SCREEN_CACHE_TTL_SEC, stale=config.SCREEN_STALE_SEC)
def load_screens(use_demo: bool) -> tuple[dict, dict]:
    """버핏식 스크리닝. 기업당 companyfacts 1회 요청.

    캐시가 24시간입니다 — 연간 재무제표는 1년에 한 번 바뀝니다.
    """
    if use_demo:
        return demo_mod.demo_screens()

    tickers = config.screen_tickers()
    th = config.screen_thresholds()
    try:
        ticker_map = edgar.fetch_ticker_map(config.EDGAR_USER_AGENT)
    except Exception as exc:  # noqa: BLE001
        return {}, {t: f"티커 매핑 실패: {exc}" for t in tickers}

    ciks: dict[str, int] = {}
    errors: dict[str, str] = {}
    for ticker in tickers:
        cik = (config.EDGAR_CIK_OVERRIDES.get(ticker)
               or ticker_map.get(ticker.upper())
               # BRK-B 처럼 EDGAR 가 하이픈을 쓰는 경우
               or ticker_map.get(ticker.upper().replace(".", "-")))
        if cik is None:
            errors[ticker] = "CIK 를 찾지 못했습니다 (SEC 신고 기업이 아닐 수 있습니다)."
            continue
        ciks[ticker] = cik

    facts_map, fetch_errors = edgar_facts.fetch_many(
        ciks, config.EDGAR_USER_AGENT, keep=buffett.KEEP_TAGS)
    errors.update(fetch_errors)

    screens: dict[str, object] = {}
    for ticker, facts in facts_map.items():
        screens[ticker] = buffett.screen_company(
            ticker, facts, years=config.SCREEN_YEARS, th=th)
    return screens, errors


@swr.cached(600)
def load_market_caps(tickers: tuple[str, ...], use_demo: bool) -> dict[str, float]:
    """시가총액 — 역DCF 의 유일한 외부 입력값입니다.

    FCF 와 순부채는 공시에서 나오지만 시가총액은 시세라서 야후에서 받습니다.
    """
    if use_demo:
        caps = dict(demo_mod.demo_market_caps())
        caps.update(demo_mod.demo_kr_market_caps())
        return {t: caps[t] for t in tickers if t in caps}
    out: dict[str, float] = {}
    for ticker in tickers:
        try:
            value = yahoo.fetch_market_cap(ticker)
            if value:
                out[ticker] = value
        except Exception:  # noqa: BLE001
            continue
    return out


def _attach_dcf(screens: list, use_demo: bool, *, currency: str = "USD",
                cap_source: str = "") -> list:
    """스크리닝 결과에 역DCF 와 판단 재료를 붙입니다."""
    usable = [s for s in screens if s.ok]
    caps = load_market_caps(tuple(s.ticker for s in usable), use_demo)
    # 금융업은 FCF 기반 역DCF 를 적용하지 않습니다 — 업종은 전수 심사 파일에서 읽습니다
    # (미국만. 파일이 없으면 구분하지 못해 예전처럼 계산합니다).
    fin: set[str] = set()
    if currency == "USD":
        fin = {m.get("ticker") for m in (_universe_or_none("us", use_demo).get("members") or [])
               if m.get("sector") == "Financials"}
    out = []
    for screen in usable:
        inputs = rdcf.inputs_from_screen(
            screen, caps.get(screen.ticker), currency=currency,
            market_cap_source=cap_source or ("데모 데이터" if use_demo else "yfinance"))
        # 예전 규칙이었다면의 결과 — 규칙을 바꾼 영향을 화면에 보이는 데만 씁니다
        legacy = rdcf.run(rdcf.inputs_from_screen(
            screen, caps.get(screen.ticker), currency=currency))
        # 종목 발굴 깔때기와 같은 FCF — 주식보상비용을 뺀 값 (계정이 있는 회사만)
        adj = funnel.dcf_inputs(screen)
        if adj and adj.get("sbc"):
            inputs.fcf_history = [(int(y), float(v)) for y, v in adj["f"]]
            inputs.sources["FCF"] += " − 주식보상비용"
        result = rdcf.run(inputs)
        out.append((screen, result,
                    vd.build(screen, result, financial=screen.ticker in fin,
                             legacy_dcf=legacy,
                             market="kr" if currency == "KRW" else "us")))
    return out


@swr.cached(3_600, stale=36 * 3_600)
def load_treasury_curve(use_demo: bool) -> list:
    """재무부 일별 수익률 곡선 — 이번 달 + 지난달 (약 2 KB · 0.5초). 1시간 저장.

    FRED 의 2년 · 10년물과 같은 숫자를 하루 먼저 줍니다 (sources/treasury.py).
    """
    if use_demo:
        return []
    from sources import treasury  # noqa: PLC0415
    return treasury.fetch_recent(_today_kst())


def _risk_free_pct(use_demo: bool) -> float | None:
    """FRED 10년물(DGS10) 최신값. 가격 조건의 기준선에 씁니다.

    받아오지 못하면 None 을 돌려주고, value.Thresholds 가 기본값으로
    넘어갑니다 — 금리를 못 받았다고 가격 조건 전체를 못 쓰게 만들 이유가
    없습니다. 화면에는 '미연동' 이라고 적힙니다.
    """
    try:
        series_map, _errors = load_macro(use_demo, fred.key_fingerprint())
    except Exception:  # noqa: BLE001
        return None
    series = series_map.get("DGS10")
    obs = getattr(series, "latest", None) if series is not None else None
    return obs.value if obs is not None else None


def _price_screens(triples: list, use_demo: bool) -> dict:
    """가격 조건 판정을 티커별로 돌려줍니다.

    **_attach_dcf 의 반환 튜플을 건드리지 않습니다.** 3개를 4개로 늘리면
    풀어 쓰는 자리를 한 곳이라도 놓쳤을 때 배포 후 ValueError 로 죽습니다
    (실제로 한 번 겪었습니다). 별도 dict 로 두면 기존 자리는 그대로입니다.

    시가총액은 load_market_caps 가 캐시하므로, _attach_dcf 가 이미 같은
    인자로 불렀다면 추가 호출이 없습니다 — **정렬 전에** 부르십시오.
    """
    if not triples:
        return {}
    th = vl.Thresholds(risk_free_pct=_risk_free_pct(use_demo))
    caps = load_market_caps(tuple(t[0].ticker for t in triples), use_demo)
    return {t[0].ticker: vl.build(t[0], t[1], caps.get(t[0].ticker), th)
            for t in triples}


def _render_screen_body(triples: list, *, min_pass: int, show_source: bool,
                        criteria) -> None:
    """미국·국내 공통 렌더링."""
    screens = [t[0] for t in triples]
    verdicts = [t[2] for t in triples]

    st.markdown(
        ui.render_footnote(
            "<b>기준별 통과율</b> — 0% 나 100% 에 가까운 기준은 구분을 못 하고 "
            "있다는 뜻이니 기준선을 조정할 후보입니다: "
            + " · ".join(
                f"{c.name.replace(' 꾸준히', '')} "
                f"{sum(1 for s in screens if s.checks[i].passed)}/{len(screens)}"
                for i, c in enumerate(criteria))
        ),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_screen_table(screens, criteria), unsafe_allow_html=True)

    st.markdown(
        ui.render_section_head(
            "사분면 지도", "사업의 질(가로) × 가격의 기대(세로)", len(verdicts)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_quadrant_map(verdicts), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "①~④ 는 <b>좋고 나쁨의 순서가 아닙니다.</b> ① 이 항상 좋은 것도 "
            "아닙니다 — 시장이 알고 있는 위험을 가격에 반영했을 수 있습니다. "
            "네 칸은 <b>다음에 무엇을 확인해야 하는가</b>가 다를 뿐입니다."
        ),
        unsafe_allow_html=True,
    )

    shortlist = [t for t in triples if t[0].passed_count >= min_pass]
    st.markdown(
        ui.render_section_head(
            ("전체 종목" if min_pass <= 0 else f"{min_pass}개 이상 통과"),
            "각 카드의 질문을 Claude 에 붙여넣으면 정독이 시작됩니다",
            len(shortlist)),
        unsafe_allow_html=True,
    )
    for screen, result, verdict_obj in shortlist:
        # 판정과 근거를 먼저, 나머지는 '자세히' 로 접습니다 (지우지 않음 — 2026-11-12)
        st.markdown(
            ui.render_verdict(verdict_obj, prompt=vd.prompt_for(verdict_obj, screen),
                              show_name=True)
            + ui.render_more("자세히 — 사업의 질 (기준별 숫자와 근거)",
                             ui.render_screen(screen, show_source=show_source))
            + ui.render_more("자세히 — 가격 (역DCF 숫자)", ui.render_dcf_cells(result)),
            unsafe_allow_html=True,
        )
    if not shortlist:
        st.markdown(
            ui.render_footnote(
                "기준을 낮추거나 <code>config.py</code> 의 기준선을 조정하십시오. "
                "통과 기업이 0개인 것도 정보입니다."
            ),
            unsafe_allow_html=True,
        )


def render_premium_tab(data: dict[str, dict[str, Quote]], fx,
                       interval: int | None) -> None:
    """괴리율 · 국내 본주 — 하나의 화면. 계산 사슬이 그대로 보입니다."""
    import datetime as _dt

    foreign = list(config.SECTION_ADR.instruments)
    local = list(config.SECTION_LOCAL.instruments)
    rows, unpaired = compute.build_premium_rows(foreign, local, data, fx)

    state, state_detail = compute.kospi_state()
    now_kst = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9)))
    live_detail = (f"{now_kst:%H:%M:%S} KST"
                   + (f" · {interval}초마다 갱신" if interval else " · 수동 갱신"))

    st.markdown(
        ui.render_section_head(
            "괴리율 · 국내 본주",
            "해외 상장 한국 종목과 국내 본주를 한 화면에서 — 계산 사슬 전체",
            len(rows) + len(unpaired),
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="margin:-4px 0 10px">'
        + ui.render_live_badge("실시간", "on" if interval else "", live_detail)
        + "  "
        + ui.render_live_badge("코스피", state, state_detail)
        + "</div>",
        unsafe_allow_html=True,
    )

    if state == "frozen":
        st.markdown(
            ui.render_footnote(
                "<b>지금 괴리율은 실제 가격차가 아닙니다.</b> 국내 장이 닫혀 "
                "본주가가 종가로 고정돼 있으므로, 이 수치는 <b>마감 이후 해외에서 "
                "벌어진 움직임</b>을 본주 기준으로 환산한 값입니다. "
                "코스피가 열리면 본주가가 움직이면서 괴리가 좁혀지는 것이 "
                "보통입니다."
            ),
            unsafe_allow_html=True,
        )

    for row in rows:
        st.markdown(ui.render_premium_pair(row, fx=fx), unsafe_allow_html=True)

    if unpaired:
        st.markdown(
            ui.render_section_head(
                "짝이 없는 국내 종목", "해외 상장이 없어 괴리율을 낼 수 없습니다",
                len(unpaired)),
            unsafe_allow_html=True,
        )
        cards = "".join(
            ui.render_card(inst, (data.get(inst.source) or {}).get(inst.symbol), fx)
            for inst in unpaired
        )
        st.markdown(f'<div class="dash-grid cols-4">{cards}</div>',
                    unsafe_allow_html=True)

    st.markdown(
        ui.render_footnote(
            "괴리율 = (해외가격 × 환율 ÷ 환산주수) ÷ 국내 본주가 − 1. "
            "해외 종목에 프리/애프터장 가격이 있으면 <b>그것을 우선</b> 씁니다 — "
            "야간 괴리율이 이 화면의 주 용도입니다.<br>"
            "<b>괴리율이 크다는 사실만으로 차익거래 기회가 아닙니다.</b> "
            "SK하이닉스 ADR 은 본주→ADR 전환이 발행주식수의 2.5% 로 제한되어 "
            "차익거래로 괴리가 좁혀지기 어렵습니다. 세금·수수료·환전 비용도 "
            "이 수치에 반영되어 있지 않습니다."
        ),
        unsafe_allow_html=True,
    )


# ──────────────────────────────────────────────────────────────────────────────
# 0. 요약 — 휴대폰 10초 화면
# ──────────────────────────────────────────────────────────────────────────────

def render_summary_tab(data: dict[str, dict[str, Quote]], fx,
                       use_demo: bool, *, market: str = "all") -> None:
    """요약 — 판정 한 줄 + 눌리는 카드. 다른 화면이 이미 받아 둔 값만 씁니다.

    11/19: 이 화면에는 카드만 둡니다. 전에는 섹터 막대 · 후보 · 뉴스 · 일정 · 전일 장 ·
    신호 상세가 쌓여 휴대폰 6화면 길이였습니다 (같은 내용이 각자 화면에도 있었음).
    """
    found, instruments, trends, _filings, _errors = _detect_signals(
        data, use_demo, market=market, soft=True)
    # 요약은 "지금 N건" 과 "이번 주 N건" 을 구분해 적어야 해서 세 갈래가
    # 필요합니다. signals.split_by_urgency 는 둘을 합쳐 두 갈래로 주므로
    # **여기서 직접 나눕니다** — 다른 파일을 함께 고쳐야 하는 변경을 피하려는
    # 것입니다. 파일을 손으로 맞추다 보면 한쪽만 올라가 AttributeError 가
    # 납니다. 세 줄짜리 분류라 공유 함수로 뺄 이득이 적습니다.
    collapsed = sig_mod.collapse(found)
    urgent = [s for s in collapsed if s.severity >= 3]
    soon = [s for s in collapsed if s.severity == 2]

    # 시장마다 둘째 줄이 다릅니다 — 미국은 심리(공포탐욕·VIX), 한국은
    # 섹터 온도. 안 쓰는 쪽은 **받아오지 않습니다**.
    fg = vix_state = None
    sector_rows = None
    if market == "kr":
        sector_rows = load_sector_heat(use_demo)
    else:
        fg = load_feargreed(use_demo)
        vix_state = load_vix(use_demo)
    series_map, errors = load_macro(use_demo, fred.key_fingerprint())
    readings = macro_mod.build_readings(config.macro_series(), series_map, errors)

    # ── 카드 한 줄씩만 (11/19) ────────────────────────────────────────────
    # 섹터 막대 · 후보 3 · 뉴스 5 · 일정 · 전일 장 · 신호 상세는 각자 화면에만 있습니다.
    # 여기서는 그 화면들이 이미 받아 둔 값으로 **한 줄**만 만들고, 카드를 누르면 갑니다.
    # 넷 다 기다리지 않습니다(_soft) — 아직 없으면 그 줄만 '받는 중'.
    picks, picks_when = None, ""
    if not use_demo:
        try:
            cands, meta = _integrated(use_demo, market)
            picks, _out = integrate.split(cands)
            picks_when = _when_kst(meta.get("p"))
        except Exception:  # noqa: BLE001 - 요약은 이것 때문에 깨지면 안 됩니다
            picks = None
    news_pair = None
    try:
        # 그 시장의 뉴스 — 한국은 섹터 뉴스, 미국은 주제별 뉴스 (11/19)
        if market == "us":
            got = (load_us_news(use_demo) if use_demo
                   else _soft(load_us_news, use_demo, default=None))
        else:
            got = (load_sector_news(use_demo) if use_demo
                   else _soft(load_sector_news, use_demo, default=None))
        if got is not None:
            news_pair = _news_triage(got[0], use_demo)
    except Exception:  # noqa: BLE001
        news_pair = None
    sessions: dict = {}
    for m in [market] + [k for k in config.DAILY_BRIEF if k != market]:
        try:
            sessions[m] = (load_daily_brief(m, use_demo) if use_demo
                           else _soft(load_daily_brief, m, use_demo, default=None))
        except Exception:  # noqa: BLE001
            sessions[m] = None
    events, today = None, _today_kst()
    try:
        evs, _w, today = _calendar_events(data, use_demo, days=7, soft=True)
        # 중요한 것 + 고른 시장의 이틀 안 일정(월물 만기처럼 평소엔 작은 것도)
        events = [e for e in evs if e.importance >= 2
                  or (e.market == market and (e.day - today).days <= 2)][:6]
    except Exception:  # noqa: BLE001
        events = None

    summary = sm.build(
        urgent=urgent, soon=soon, holdings_total=len(instruments),
        fg=fg, vix_state=vix_state, trends=trends, macro_readings=readings,
        market=market, sector_rows=sector_rows,
        # 데모 재고 숫자로 기록을 대조하면 가짜 '기록과 다름' 이 뜹니다
        phase=load_phase(), today=today, phase_check=not use_demo,
        picks=picks, picks_when=picks_when, news=news_pair,
        sessions=sessions, events=events,
    )

    st.markdown(ui.render_summary(summary, market), unsafe_allow_html=True)

    if summary.all_quiet:
        st.markdown(
            ui.render_footnote(
                "<b>조용한 게 정상입니다.</b> 이 화면은 뉴스 피드가 아니라 "
                "<b>임계값을 건드린 것만</b> 올립니다 — 올라온 게 없으면 "
                "앱을 닫아도 됩니다."
            ),
            unsafe_allow_html=True,
        )


# ──────────────────────────────────────────────────────────────────────────────
# 1. 내 종목 — 변화 감지 + 시세 + 공시 분석
# ──────────────────────────────────────────────────────────────────────────────

def _portfolio_quote(p, data):
    """보유 종목의 시세 — 관심종목 정의가 있으면 그걸로, 없으면 즉석 정의."""
    for inst in (*config.SECTION_WATCHLIST.instruments, *config.SECTION_LOCAL.instruments):
        if inst.symbol == p.symbol:
            return pick_quote(inst, data), inst.name
    inst = config.Instrument(p.symbol, p.symbol, p.source,
                             currency="KRW" if p.market == "kr" else "USD")
    q = pick_quote(inst, data)
    name = (getattr(q, "extra", None) or {}).get("name") if q is not None else None
    return q, (name or p.symbol)


def _render_portfolio(data, fx, use_demo: bool, market: str) -> None:
    """보유 평가 — Secrets 의 PORTFOLIO 가 있을 때만. 없으면 넣는 법 한 줄."""
    positions, bad, source = portfolio.load(use_demo)
    if not positions:
        st.markdown(ui.render_portfolio_setup(), unsafe_allow_html=True)
        return
    names: dict = {}
    quotes: dict = {}
    for p in positions:
        quotes[p.symbol], names[p.symbol] = _portfolio_quote(p, data)
    usd = getattr(fx, "usdkrw", None)
    total = portfolio.valuate(positions, lambda p: quotes.get(p.symbol), usd, names)
    mine = [p for p in positions if p.market == market]
    if not mine:
        st.markdown(ui.render_notice(
            f"<b>{config.MARKETS.get(market, '')} 종목 보유가 없습니다.</b> 계좌 전체 "
            f"평가금액 {ui._won(total.value_krw)} · 손익 {ui._won(total.pnl_krw, True)}"),
            unsafe_allow_html=True)
        return
    summ = portfolio.valuate(mine, lambda p: quotes.get(p.symbol), usd, names)
    st.markdown(ui.render_section_head(
        "보유 평가", "수량·평균단가 기준 · 원화 환산", len(mine)),
        unsafe_allow_html=True)
    st.markdown(ui.render_portfolio(summ, source=source, bad=bad, total=total),
                unsafe_allow_html=True)


def _render_holding_checks(shown, use_demo: bool, market: str) -> None:
    """내 종목 기준 점검 (11/13) — 찾기 › 후보와 같은 기준(integrate.assess).

    보유(Secrets 의 PORTFOLIO) + 관심 종목 가운데 품질 심사 대상인 것만. 점검 필요(후보
    관문에 걸림)가 위, 나머지는 접는 칸. 수집기 파일만 읽습니다.
    """
    _cands, meta = _integrated(use_demo, market)
    screens = {r.get("t"): r for r in (meta.get("screens") or []) if isinstance(r, dict)}
    frows, rows = meta.get("frows") or {}, meta.get("rows") or {}
    wrows = meta.get("wrows") or {}
    names: dict = {}
    for inst in shown:
        names[inst.symbol] = inst.name
    try:
        positions, _bad, _src = portfolio.load(use_demo)
        for p in positions:
            if p.market == market:
                names.setdefault(p.symbol, p.symbol)
    except Exception:  # noqa: BLE001
        pass
    fix = (lambda t: t) if market == "kr" else (lambda t: str(t).upper().replace("-", "."))
    items, skipped = [], 0
    for sym, nm in names.items():
        t = fix(sym)
        if t not in screens:
            skipped += 1
            continue
        items.append(integrate.assess(screens[t], frows.get(t) or wrows.get(t), rows.get(t), market,
                                      name=nm if nm != sym else "", ticker=t))
    if not items:
        return
    warn = [c for c in items if c.notes.get("flags")]
    ok = [c for c in items if not c.notes.get("flags")]
    st.markdown(ui.render_section_head(
        "기준 점검 — 내 종목",
        f"{config.where('picks', market)} 화면과 같은 기준 · 점검 필요 {len(warn)} · "
        f"가격 {_when_kst(meta.get('p'))} 수집", len(items)), unsafe_allow_html=True)
    if warn:
        st.markdown(ui.render_holding_checks(warn), unsafe_allow_html=True)
    else:
        st.markdown(ui.render_notice("점검 필요 종목이 없습니다 — 추정이 깎이거나 실적이 계속 "
                                     "꺾이는 종목은 없습니다."), unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        "<b>점검 필요</b> = 나빠지는 신호 — 선행 EPS 90일 −5% 이하(추정이 깎이는 중) · 실적 추세 "
        "악화(매출 · 영업이익 3년 연속 감소). 품질 미달 · 가격 부담 높음은 업종 · 성장 단계에 따라 "
        "원래 그럴 수 있어 등 색(주의)으로만 보입니다. <b>매도 신호가 아니라 공시를 다시 읽어 볼 "
        f"이유</b>입니다. 등은 {config.where('picks', market)} 화면과 같음"
        + (f" · 품질 심사 대상이 아닌 {skipped}종목(ETF · 지수 밖)은 뺐습니다" if skipped else "")),
        unsafe_allow_html=True)
    _vb_note = _valband_note(market, items, meta)
    if _vb_note:
        st.markdown(ui.render_legend(_vb_note.replace("카드 맨 아래 줄", "종목 줄 아래")),
                    unsafe_allow_html=True)
    if ok:
        with st.expander(f"나머지 {len(ok)}종목 — 나빠지는 신호 없음 (등 보기)",
                         expanded=bool(not warn)):
            st.markdown(ui.render_holding_checks(ok), unsafe_allow_html=True)


def _thesis_source(use_demo: bool):
    """Secrets 의 THESIS (표) — 없으면 환경변수 THESIS(TOML 글), 그것도 없으면 None.
    데모 모드는 thesis.DEMO. 보유 정보라 저장소 · data 브랜치 · 로그에는 쓰지 않습니다."""
    import thesis  # noqa: PLC0415

    if use_demo:
        return thesis.DEMO
    try:
        got = st.secrets.get("THESIS")
    except Exception:  # noqa: BLE001 - secrets 파일이 없는 PC 등
        got = None
    return got if got is not None else os.environ.get("THESIS")


def _th_at(ts, verb: str) -> str:
    """'12/08 15:51 수집' — 시각이 없으면 '수집 시각 모름' (데모 · 수집기 파일을 못 받음).
    _when_kst 의 '?' 는 다른 화면이 쓰니 그대로 둡니다."""
    return f"{_when_kst(ts)} {verb}" if ts else f"{verb} 시각 모름"


def _thesis_facts(sym: str, market: str, meta: dict, phase, quote, today, div_hist, div_note: str) -> dict:
    """한 종목의 사실 — 판정은 thesis.evaluate. 모두 이미 받아 둔 값(수집기 파일 · 사이클 기록 ·
    시세 · 배당 캐시)이라 새로 받는 것이 없습니다."""
    import thesis  # noqa: PLC0415

    facts: dict = {}
    screens = {thesis.norm(r.get("t")): r for r in (meta.get("screens") or []) if isinstance(r, dict)}
    frows = {thesis.norm(k): v for k, v in (meta.get("wrows") or {}).items()}   # 관심 종목 줄(12/09) 먼저,
    frows.update({thesis.norm(k): v for k, v in (meta.get("frows") or {}).items()})  # 깔때기 줄이 이김
    summ, fr = screens.get(sym), frows.get(sym) or {}
    facts["fund_src"] = f"수집기 · {_th_at(meta.get('p'), '수집')}"
    src = "DART" if market == "kr" else "SEC"
    facts["quality_src"] = f"{src} 재무 · {_th_at(meta.get('q'), '심사')}"
    facts["price_src"] = f"역DCF · {_th_at(meta.get('p'), '수집')}"
    if summ:
        sc = buffett.from_summary(summ)
        if sc is not None and sc.ok:
            facts["quality"] = bool(buffett.quality_pass(sc, market))
            facts["quality_note"] = f"판정 {sc.known_count} 중 통과 {sc.passed_count} · 미달 {sc.failed_count}"
        gr = summ.get("gr")
        facts["td"] = bool(gr.get("td")) if isinstance(gr, dict) and gr else None
    if fr:
        f = fr.get("f") or {}
        facts["eps90"] = f.get("c90")
        facts["eps_note"] = funnel.eps_old_note(f).strip() if f.get("old") else ""
        if f.get("c90") is None:
            facts["eps_note"] = "선행 EPS 추정 없음 (야후)"
        if "p" in fr:
            facts["price_state"] = funnel.price_state(fr.get("p"))
            facts["price_note"] = integrate._price(fr)[1]
        else:                                   # 관심 종목 줄 — 선행 EPS 만 있음
            facts["price_state"] = "na"
            facts["price_note"] = "가격 계산 대상 아님 (품질 6개 기준 미만)"
    elif summ:
        facts["eps_note"] = "선행 EPS · 가격 계산 대상 아님 (품질 6개 기준 미만)"
        facts["price_note"] = "가격 계산 대상 아님 (품질 6개 기준 미만)"
    facts["eps_src"] = f"야후 애널리스트 평균 · {_th_at(meta.get('p'), '수집')}"
    if phase is not None and phase.ok:
        facts["phases"] = {t.key: (t.phase, t.short) for t in phase.tracks}
        facts["main_track"] = phase.checklist_track
        facts["lit"] = phase.lit_count
        facts["inventory"] = phase.layer2_lit
        stale = " · 판정 14일 넘음 — 점검 필요" if phase.is_stale(today) else ""
        facts["cycle_src"] = (f"사이클 판정 기록 {phase.as_of:%m/%d}{stale}"
                              if phase.as_of else "사이클 판정 기록")
    high = (getattr(quote, "extra", None) or {}).get("high_52w") if quote is not None else None
    price = getattr(quote, "price", None) if quote is not None else None
    if price and isinstance(high, (int, float)) and high > 0:
        facts["off_high"] = price / high - 1
        facts["high_src"] = (f"{'네이버' if market == 'kr' else '야후'} 시세 · 52주 고점 "
                             + (f"{high:,.0f}" if market == "kr" else f"{high:,.2f}"))
    else:
        facts["high_src"] = "시세에 52주 고점이 없음"
    if div_hist is None:
        facts["div_note"] = div_note
    else:
        facts["div_change"], facts["div_note"] = thesis.dividend_change(div_hist, today)
    facts["div_src"] = "야후 배당 기록 · 12시간 저장"
    return facts


def _render_thesis(shown, data, use_demo: bool, market: str) -> None:
    """논거 점검 (12/08, thesis.py) — 보유 종목마다 내가 적은 '산 이유 · 팔 조건' 을 지금 데이터로 대조.

    Secrets 의 THESIS 표만 읽습니다(공개 저장소 · data 브랜치 · 로그에 안 씀). 조건이 없는
    보유 종목은 Secrets 에 붙여 넣을 초안을 보여 줍니다."""
    import thesis  # noqa: PLC0415

    today = _today_kst()
    items, problems = thesis.parse(_thesis_source(use_demo))
    try:
        positions = portfolio.load(use_demo)[0]
    except Exception:  # noqa: BLE001
        positions = []
    held_all = {thesis.norm(p.symbol): p for p in positions}
    held = {k for k, p in held_all.items() if p.market == market}
    mine = {k: v for k, v in items.items() if thesis.market_of(k) == market}
    if not mine and not held and not problems:
        return
    names: dict = {}
    quotes: dict = {}
    for inst in (*config.SECTION_WATCHLIST.instruments, *config.SECTION_LOCAL.instruments):
        k = thesis.norm(inst.symbol)
        if k in mine or k in held:
            names.setdefault(k, inst.name)
            quotes.setdefault(k, pick_quote(inst, data))
    for k in held | set(mine):
        if k in held_all and k not in quotes:
            q, nm = _portfolio_quote(held_all[k], data)
            quotes[k], names[k] = q, names.get(k) or nm
    if market == "kr":
        kr_names = _kr_name_map()
        for k in held | set(mine):
            if not names.get(k) or names[k] == k:
                names[k] = kr_names.get(k, k)
    phase = load_phase()
    meta = _integrated(use_demo, market)[1] if (mine or held) else {}
    div_raw, div_wait = None, ""
    if any(c.kind == "dividend" for th in mine.values() for c in th.conds):
        try:
            targets = _dividend_targets(use_demo)
            div_raw = load_dividends.peek(tuple(x[0] for x in targets), use_demo)
        except Exception:  # noqa: BLE001
            div_raw = None
        if div_raw is None:
            div_wait = "배당 기록을 받는 중 — 잠시 뒤 다시 열면 붙음"
    div_by = {}
    for ysym, d in (div_raw or {}).items():
        key = ysym.split(".")[0] if ysym.upper().endswith((".KS", ".KQ")) else thesis.norm(ysym)
        div_by[key] = (d or {}).get("history") or []
    cards = []
    for k, th in mine.items():
        hist = div_by.get(k) if div_raw is not None else None
        note = div_wait if div_raw is None else ("" if k in div_by else "배당 기록 대상 아님 (보유 · 관심에 없음)")
        facts = _thesis_facts(k, market, meta, phase, quotes.get(k), today, hist, note)
        cards.append((th, thesis.evaluate(th, facts)))
    cards = thesis.order(cards, today)
    sm = thesis.summary(cards, today)
    missing = sorted(held - set(mine))
    st.markdown(ui.render_section_head(
        "논거 점검 — 내 종목",
        f"내가 적은 팔 조건을 지금 데이터로 대조 · 켜짐 {sm['on']}종목 · 다시 볼 날 지남 {sm['late']} · "
        f"기준: 수집기 {_th_at(meta.get('p'), '수집') if meta else '—'} · 사이클 기록 · 시세"
        + (" · 데모 — 지어낸 예시" if use_demo else ""), len(cards)), unsafe_allow_html=True)
    probs = list(problems)
    if sm["bad"]:
        probs.append(f"읽지 못한 조건 {sm['bad']}개 — 카드의 '읽지 못함' 줄을 고쳐 주세요(조건 메뉴의 이름 그대로)")
    if probs:
        st.markdown(ui.render_notice("<b>THESIS 확인 필요</b> — " + " · ".join(ui._esc(x) for x in probs)),
                    unsafe_allow_html=True)
    if cards:
        st.markdown(ui.render_thesis_cards(cards, today, names, held), unsafe_allow_html=True)
    elif not problems:
        st.markdown(ui.render_notice(
            f"<b>보유 {len(held)}종목에 산 이유 · 팔 조건이 아직 없습니다.</b> 아래 초안을 고쳐 Secrets 에 "
            "붙여 넣으면, 여기서 매번 지금 데이터와 대조합니다(켜짐 · 꺼짐 · 판정 불가)."), unsafe_allow_html=True)
    if missing and cards:
        st.markdown(ui.render_legend(
            f"조건 없는 보유 {len(missing)}종목: " + " · ".join(ui._esc(names.get(k, k)) for k in missing)
            + " — 초안은 아래 접는 칸"), unsafe_allow_html=True)
    no_th = [k for k in held_all if k not in items]
    if no_th:
        exposure = getattr(phase, "exposure", {}) if phase is not None else {}
        screened: set = set()
        with_eps: set = set()
        for mk in {thesis.market_of(k) for k in no_th}:
            mm = meta if mk == market and meta else _integrated(use_demo, mk)[1]
            screened |= {thesis.norm(r.get("t")) for r in (mm.get("screens") or []) if isinstance(r, dict)}
            with_eps |= {thesis.norm(t) for t, fr in {**(mm.get("wrows") or {}), **(mm.get("frows") or {})}.items()
                         if ((fr or {}).get("f") or {}).get("c90") is not None}
        rows = []
        for k in sorted(no_th, key=lambda x: (thesis.market_of(x) != market, x)):
            if k in exposure:
                kind = "memory" if k in with_eps else "memory_only"
            else:
                kind = "screened" if k in screened else "other"
            rows.append((k, names.get(k) or getattr(held_all.get(k), "symbol", k), kind))
        with st.expander(f"초안 — 조건 없는 보유 {len(no_th)}종목 (한 · 미 같이, Secrets 에 붙여 넣기)",
                         expanded=not cards):
            text = thesis.draft(rows, today)
            try:                                  # 폰에서 옆으로 밀지 않게 — 스트림릿 1.39+
                st.code(text, language="toml", wrap_lines=True)
            except TypeError:
                st.code(text, language="toml")
            st.markdown(ui.render_legend(
                "산 이유(why)와 조건(sell)을 고친 뒤 Streamlit Cloud → 앱 설정 → Secrets 의 맨 아래에 붙여 "
                "넣습니다([표] 아래 줄은 모두 그 표에 들어가 위에 두면 API 키 같은 설정이 빠짐). 초안의 조건은 자동 판정 예시일 뿐이고, 무엇을 팔 조건으로 둘지는 직접 정합니다. "
                "메모리 사이클 종목 · 품질 심사 종목 · 그 밖(ETF 등)에 따라 예시가 다릅니다."),
                unsafe_allow_html=True)
    with st.expander("조건 메뉴 — 자동으로 판정되는 이름", expanded=False):
        st.markdown(ui.render_thesis_menu(), unsafe_allow_html=True)
        st.markdown(ui.render_legend(
            "<b>켜짐</b> = 내가 적은 조건이 지금 데이터로 성립 — 매도 지시가 아니라 적어 둔 기준을 다시 볼 때라는 "
            "뜻입니다. <b>판정 불가</b> = 그 종목에 그 데이터가 없음(ETF · 지수 밖 · 추정 없음). 조건은 Secrets 에만 "
            "있고 공개 저장소 · 수집기에는 가지 않습니다."), unsafe_allow_html=True)


def render_holdings_tab(data: dict[str, dict[str, Quote]], fx,
                        use_demo: bool, phone: bool = False,
                        *, market: str = "all") -> None:
    """내가 가진 종목에 대해 알아야 할 전부를 한 화면에.

    예전에는 '변화 감지' · '관심종목' · '공시 분석' 세 탭이었습니다. 보유 종목을
    볼 때는 늘 세 탭을 다 열어야 했으니 나뉘어 있을 이유가 없었습니다.
    순서가 중요합니다 — **지금 확인할 것이 맨 위**, 그다음 시세, 그다음 분석.
    """
    watchlist = config.SECTION_WATCHLIST
    local = config.SECTION_LOCAL

    # 표가 먼저 — 가진 종목의 숫자와 신호 개수를 한눈에. 자세한 신호는
    # 그 아래 '변화 감지' 가 그립니다.
    shown = config.filter_instruments(watchlist.instruments, market)
    try:
        found = _detect_signals(data, use_demo, market=market, soft=True)[0]
    except Exception:  # noqa: BLE001 - 신호를 못 구해도 표는 그립니다
        found = []
    _render_portfolio(data, fx, use_demo, market)
    if market in ("kr", "us"):
        try:
            _render_thesis(shown, data, use_demo, market)
        except Exception as exc:  # noqa: BLE001 - 논거 칸이 내 종목 화면을 무너뜨리지 않게
            st.markdown(ui.render_notice(
                f"논거 점검을 그리지 못했습니다 ({type(exc).__name__})."), unsafe_allow_html=True)

    # 차트 상태 칸 — 이미 받아 둔 일봉이 있을 때만. 없으면 이번엔 빼고
    # 뒤에서 받기 시작합니다 (내 종목 화면이 50종목 일봉을 기다리지 않게).
    chart_rows = None
    chart_from = ""
    try:
        got = load_chart_rows.peek(market, use_demo)
        if got is not None:
            chart_rows = {r.ticker: r for r in got}
    except Exception:  # noqa: BLE001
        chart_rows = None
    if chart_rows is None and market in ("kr", "us") and not use_demo:
        # 일봉을 아직 안 받았으면 수집기 파일(chart_{market}.json)로 — 11/13 09:23 폰:
        # '차트 조건 — 내 종목' 칸이 없음 (차트 조건 탭을 먼저 열어야만 생겼음)
        try:
            payload = load_universe(f"chart_{market}", use_demo) or {}
            got = [chart_signals.row_from_dict(d) for d in payload.get("rows") or []]
            got = {r.ticker: r for r in got if r is not None}
            if got:
                chart_rows = got
                made = payload.get("made")
                chart_from = (dt.datetime.fromtimestamp(float(made), KST).strftime("%m/%d %H:%M")
                              + " 수집 기준" if made else "수집기 파일 기준")
        except Exception:  # noqa: BLE001
            chart_rows = None
    st.markdown(
        ui.render_section_head("보유 · 관심 종목", watchlist.subtitle,
                               len(shown)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_holdings_table(
        [(inst, pick_quote(inst, data),
          [s for s in found if getattr(s.inst, "symbol", None) == inst.symbol])
         for inst in shown], chart_rows=chart_rows,
        phase=load_phase(), today=_today_kst(),
        detail_href=((lambda i: config.screen_href(market, "stock", c=i.symbol))
                     if market in config.MARKETS else None)), unsafe_allow_html=True)
    if market in ("kr", "us") and not use_demo:
        try:
            _render_holding_checks(shown, use_demo, market)
        except Exception as exc:  # noqa: BLE001 - 점검 칸이 내 종목 화면을 무너뜨리지 않게
            st.markdown(ui.render_notice(
                f"기준 점검을 그리지 못했습니다 ({type(exc).__name__})."), unsafe_allow_html=True)
    if chart_rows is None:
        st.markdown(ui.render_notice(
            "차트 상태는 일봉을 받는 중이라 이번 화면에서는 뺐습니다 — 다시 "
            "열면 붙습니다."), unsafe_allow_html=True)
    else:
        # 차트 조건 — 내 종목만 (11/13 '찾기 › 차트 조건' 에서 옮겨 옴: "보유종목 탭이랑은 나눠줘")
        mine = [chart_rows[i.symbol] for i in shown if i.symbol in chart_rows]
        mine = [r for r in mine if r.ok] + [r for r in mine if not r.ok]
        missing = len(shown) - len(mine)
        if mine:
            n_os = sum(1 for r in mine if r.ok and r.side == "os")
            n_entry = sum(1 for r in mine if chart_signals.is_os_entry(r))
            with st.expander(f"차트 조건 — 내 종목 {len(mine)} · 과매도 쪽 {n_os} · "
                             f"과매도 진입 {n_entry}", expanded=False):
                st.markdown(ui.render_chart_table(mine, limit=len(mine)),
                            unsafe_allow_html=True)
                st.markdown(ui.render_notice(
                    (f"<b>{chart_from}</b> · " if chart_from else "")
                    + f"기준은 '{config.where('timing', market)}' 화면과 같습니다."
                    + (f" {missing}종목은 차트 계산 대상이 아닙니다 (ETF · 지수 밖 종목)."
                       if chart_from and missing else "")), unsafe_allow_html=True)

    # 실적 서프라이즈 — 내 종목 (2026-11-13 사용자: "내 종목에 대한 실적서프라이즈는
    # 그 칸에서 보여주면"). 예전 '오늘 › 실적' 탭의 화면입니다 — 그 탭은 같은 날 없앴습니다.
    # 켤 때만 받습니다 — 접는 칸은 닫혀 있어도 안을 계산해서 이 탭이 느려집니다.
    if market in ("kr", "us") and st.toggle("실적 서프라이즈 보기 (내 종목)", value=False,
                                            key=f"hold_earn_{market}"):
        try:
            render_earnings_tab(use_demo, market=market)
        except Exception as exc:  # noqa: BLE001 - 실적이 내 종목 화면을 무너뜨리지 않게
            st.markdown(ui.render_notice(
                f"<b>실적을 받지 못했습니다.</b> {type(exc).__name__} — 잠시 뒤 스위치를 "
                "다시 켜 보십시오."), unsafe_allow_html=True)

    render_signals_tab(data, use_demo, market=market)

    # 국내 본주(삼성전자우 · 현대차 등)는 괴리율 계산용 기준 가격이라 내 종목에서
    # 빼고, 괴리율 탭에만 둡니다 (2026-11-17 사용자 요청). 보유했으면 위 보유 표에 나옵니다.
    others = [i for i in local.instruments
              if not _reference_only(i, _kr_held_codes(use_demo))
              and i.symbol not in {w.symbol for w in watchlist.instruments}
              and config.in_market(i, market)]
    if others:
        with st.expander(f"국내 본주 {len(others)}종목 더 보기", expanded=False):
            more = "".join(
                ui.render_card(inst,
                               (data.get(inst.source) or {}).get(inst.symbol), fx)
                for inst in others
            )
            st.markdown(f'<div class="dash-grid cols-4">{more}</div>',
                        unsafe_allow_html=True)

    # ── 공시 분석 — 섹션 전체를 접습니다 ────────────────────────────────────
    # 분석 본문만 접어도 위젯이 20개 넘게 남아 화면이 길어집니다. '내 종목' 은
    # 시세와 변화 감지를 보러 오는 화면이니, 분석은 **통째로 접고** 요약 한 줄만
    # 밖에 둡니다 — 어느 종목에 분석이 있는지는 접힌 채로도 보여야 합니다.
    summary = _analysis_summary()
    with st.expander(f"공시 분석 — {summary}", expanded=False):
        render_analysis_tab(embed=True, phone=phone)


def _stock_pick(market: str, shown: list) -> str:
    """종목 상세에서 볼 종목 — 주소(?c=)로 들어오면 그 종목, 아니면 고른 것, 없으면 첫 종목."""
    syms = [i.symbol for i in shown]
    names = {i.symbol: i.name for i in shown}
    key = f"stock_pick_{market}"
    if st.session_state.get(key) not in syms:
        try:
            want = st.query_params.get("c", "")
        except Exception:  # noqa: BLE001
            want = ""
        last = st.session_state.get(f"_{key}_last")
        st.session_state[key] = (want if want in syms else last if last in syms else syms[0])
    choice = None
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            choice = picker("종목", syms, key=key, format_func=lambda t: names.get(t, t),
                            label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            choice = None
    if choice not in syms and picker is None:
        choice = st.selectbox("종목", syms, key=f"{key}_s",
                              format_func=lambda t: f"{names.get(t, t)} · {t}")
    if choice not in syms:                      # 고른 칸을 다시 눌러 선택이 풀림 → 직전 종목
        choice = st.session_state.get(f"_{key}_last")
    if choice not in syms:
        choice = syms[0]
    st.session_state[f"_{key}_last"] = choice
    try:
        if st.query_params.get("c") != choice:
            st.query_params["c"] = choice
    except Exception:  # noqa: BLE001
        pass
    return choice


def render_stock_tab(data: dict[str, dict[str, Quote]], fx, use_demo: bool,
                     *, market: str = "kr") -> None:
    """종목 상세 — 종목 하나에 대한 것을 한 페이지에 (2026-11-19).

    구조 점검: 삼성전자 하나를 보려면 내 종목 → 수급 → 차트 → 반도체 리포트 → 메모리
    사이클 → 주요 일정, 메뉴 여섯 곳을 돌아야 했습니다. 여기서는 **이미 다른 화면이 받아
    둔 값**을 그 종목 것만 추려 세로로 쌓습니다 — 새로 만든 계산은 없습니다.
    순서: 변한 것 → 최근 공시 → 재무 기준 → 차트 → 수급(한국) → 일정.
    구역 하나가 실패해도 나머지는 그립니다.
    """
    shown = config.filter_instruments(config.SECTION_WATCHLIST.instruments, market)
    if not shown:
        st.markdown(ui.render_notice("이 시장에는 보유 · 관심 종목이 없습니다."),
                    unsafe_allow_html=True)
        return
    sym = _stock_pick(market, shown)
    inst = next(i for i in shown if i.symbol == sym)
    quote = pick_quote(inst, data)
    key = inst.analysis_key or inst.symbol

    def guard(name: str, fn) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - 구역 하나가 화면 전체를 무너뜨리지 않게
            st.markdown(ui.render_notice(
                f"<b>{name}</b> 구역을 그리지 못했습니다 ({type(exc).__name__})."),
                unsafe_allow_html=True)

    try:
        found, _insts, _trends, filings, _errors = _detect_signals(
            data, use_demo, market=market, soft=True)
    except Exception:  # noqa: BLE001
        found, filings = [], {}
    sigs = [s for s in found
            if getattr(s.inst, "symbol", None) == sym and not s.aggregate]
    held = sym in (_kr_held_codes(use_demo) if market == "kr" else _us_held_symbols(use_demo))
    try:
        chips = ui.phase_chips_html(load_phase(), sym, _today_kst())
    except Exception:  # noqa: BLE001
        chips = ""
    st.markdown(ui.render_stock_head(
        inst, quote, ["보유" if held else "관심", getattr(inst, "exchange", "") or ""], chips),
        unsafe_allow_html=True)

    toc = [("st-sig", "변한 것"), ("st-fil", "최근 공시"), ("st-chk", "재무 기준"),
           ("st-cht", "차트"), ("st-flw", "수급"), ("st-cal", "일정")]
    if market != "kr":
        toc = [t for t in toc if t[0] != "st-flw"]
    st.markdown(ui.render_stock_toc(toc), unsafe_allow_html=True)

    # ── 변한 것 ───────────────────────────────────────────────────────────
    def part_signals() -> None:
        st.markdown(ui.anchor("st-sig") + ui.render_section_head(
            "변한 것", "최근 7일 새 공시 · 실적 임박 · 급변 · 52주 위치 — 내 종목 화면과 같은 판정",
            None), unsafe_allow_html=True)
        if not sigs:
            st.markdown(ui.render_notice("이 종목에 올라온 것이 없습니다 — 조용함이 정상입니다."),
                        unsafe_allow_html=True)
            return
        targets = tuple(sig_mod.news_targets(sigs, limit=1))
        heads = (load_news(targets, use_demo) if use_demo
                 else _soft(load_news, targets, use_demo, default={})) or {}
        for i, sig in enumerate(sigs):
            # 한 종목 화면 — 관련 헤드라인은 첫 카드에만 (12/08, 카드마다 같은 3줄이었음)
            st.markdown(ui.render_signal_card(sig, heads.get(sym) if i == 0 else None),
                        unsafe_allow_html=True)

    # ── 최근 공시 ─────────────────────────────────────────────────────────
    def part_filings() -> None:
        rows = list(filings.get(key) or [])
        st.markdown(ui.anchor("st-fil") + ui.render_section_head(
            "최근 공시", "DART · SEC EDGAR — '새' 는 최근 7일 안의 주요 공시", None),
            unsafe_allow_html=True)
        html = ui.render_filing_list(rows)
        st.markdown(html or ui.render_notice(
            "공시 목록을 아직 못 받았거나 공시 대상이 아닙니다 (ETF 등)."),
            unsafe_allow_html=True)

    # ── 재무 기준 (후보와 같은 등) ────────────────────────────────────────
    def part_checks() -> None:
        st.markdown(ui.anchor("st-chk"), unsafe_allow_html=True)
        if use_demo:
            st.markdown(ui.render_section_head("재무 기준", "품질 · 가격 · 선행 EPS", None)
                        + ui.render_notice("데모에는 수집기 파일이 없습니다."),
                        unsafe_allow_html=True)
            return
        _render_holding_checks([inst], use_demo, market)

    # ── 차트 ──────────────────────────────────────────────────────────────
    def part_chart() -> None:
        st.markdown(ui.anchor("st-cht") + ui.render_section_head(
            "차트", f"일봉 지표의 지금 상태 — 기준은 {config.where('timing', market)} 화면과 같음",
            None), unsafe_allow_html=True)
        row = None
        got = load_chart_rows.peek(market, use_demo) if hasattr(load_chart_rows, "peek") else None
        if got:
            row = next((r for r in got if r.ticker == sym), None)
        if row is None and not use_demo:
            payload = load_universe(f"chart_{market}", use_demo) or {}
            for d in payload.get("rows") or []:
                r = chart_signals.row_from_dict(d)
                if r is not None and r.ticker == sym:
                    row = r
                    break
        if row is None:
            st.markdown(ui.render_notice(
                "차트 조건 값이 아직 없습니다 (ETF · 지수 밖 종목이거나 일봉을 받는 중)."),
                unsafe_allow_html=True)
        else:
            st.markdown(ui.render_chart_table([row], limit=1), unsafe_allow_html=True)
        if st.toggle("캔들 차트 보기 (일봉을 새로 받습니다)", value=False,
                     key=f"stock_kchart_{market}"):
            ohlc, err = load_chart_bars(market, sym, use_demo)
            if not ohlc:
                st.markdown(ui.render_notice(
                    f"<b>일봉을 받지 못했습니다.</b> {_esc_plain(err)}"), unsafe_allow_html=True)
            else:
                bars = chart_signals.CHART_BARS[1]
                series = chart_signals.chart_series(sym, inst.name, ohlc, int(bars))
                link, link_name = _chart_link(sym, market)
                st.markdown(ui.render_kchart(series, link=link, link_label=link_name),
                            unsafe_allow_html=True)

    # ── 수급 (한국) ───────────────────────────────────────────────────────
    def part_flows() -> None:
        st.markdown(ui.anchor("st-flw") + ui.render_section_head(
            "수급 — 외국인 · 기관", "5일 · 20일 누적, 금액은 근사 — 수급 화면과 같은 값", None),
            unsafe_allow_html=True)
        codes = tuple(_kr_watch_codes(use_demo))
        raw = (load_kr_flows(codes, use_demo) if use_demo
               else _soft(load_kr_flows, codes, use_demo, default=None))
        if raw is None:
            st.markdown(ui.render_notice("수급을 받는 중입니다 — 받으면 자동으로 채워집니다."),
                        unsafe_allow_html=True)
            return
        rows, src, err = raw.get(sym, ([], "", "받지 못함"))
        one = flows.summarize(sym, rows, name=inst.name, source=src, error=err, held=held)
        st.markdown(ui.render_flow_table([one]), unsafe_allow_html=True)

    # ── 일정 ──────────────────────────────────────────────────────────────
    def part_calendar() -> None:
        st.markdown(ui.anchor("st-cal") + ui.render_section_head(
            "일정", "앞으로 45일 — 이 종목의 실적 · 배당락 (전체는 "
            f"{config.where('calendar', market)})", None), unsafe_allow_html=True)
        events, _w, today = _calendar_events(data, use_demo, days=45, soft=True)
        words = [w for w in (inst.name, sym) if w]
        mine = [e for e in events if any(w in f"{e.title} {e.note}" for w in words)]
        if not mine:
            st.markdown(ui.render_notice("앞으로 45일 안에 이 종목의 일정이 없습니다."),
                        unsafe_allow_html=True)
            return
        st.markdown(ui.render_calendar(mine, today, market=market, compact=True),
                    unsafe_allow_html=True)

    guard("변한 것", part_signals)
    guard("최근 공시", part_filings)
    guard("재무 기준", part_checks)
    guard("차트", part_chart)
    if market == "kr":
        guard("수급", part_flows)
    guard("일정", part_calendar)

    doc = analysis_store.load_all(ANALYSIS_PATH, [key]).get(key) if inst.analysis_key else None
    if doc is not None and not doc.is_empty:
        st.markdown(ui.render_notice(
            f"<b>공시 분석</b>이 있습니다 ({doc.generated or '날짜 없음'}) — "
            f"{config.where('holdings', market)} 맨 아래 '공시 분석' 에서 엽니다."),
            unsafe_allow_html=True)


def _analysis_summary() -> str:
    """접힌 상태에서도 보이는 한 줄 요약."""
    instruments = config.analysis_instruments()
    docs = analysis_store.load_all(
        ANALYSIS_PATH, [i.analysis_key for i in instruments])
    ready = [i for i in instruments if not docs[i.analysis_key].is_empty]
    stale = [i for i in ready if docs[i.analysis_key].is_stale]

    if not ready:
        return f"생성된 분석 없음 (대상 {len(instruments)}종목)"
    names = ", ".join(i.analysis_key for i in ready[:4])
    if len(ready) > 4:
        names += f" 외 {len(ready) - 4}"
    text = f"{names} ({len(ready)}/{len(instruments)}종목)"
    if stale:
        text += f" · {len(stale)}건 오래됨"
    return text


# ──────────────────────────────────────────────────────────────────────────────
# 2. 종목 발굴 — 52주 위치 × 버핏식 품질
# ──────────────────────────────────────────────────────────────────────────────

# load_discovery_quotes / _discovery_instruments 는 2026-11-11 에 지웠습니다.
# 52주 위치 축을 발굴에서 뺐고(미국), 국내는 야후 일봉에서 직접 고·저를
# 계산하므로(kr_screen) 시세 스냅샷이 더 필요하지 않습니다. 빈 함수로
# 남겨두면 다음에 "이건 왜 안 쓰지" 를 다시 따져야 합니다.


def render_screener_tab(use_demo: bool, *, market: str = "kr") -> None:
    """거래 스크리너 (한국) — 종목 발굴에서 나눈 탭 (2026-11-13)."""
    _discover_kr(use_demo, part="screener")


def _kr_trade_hits(use_demo: bool) -> tuple[dict, dict, dict]:
    """거래 스크리너 여섯 개(순위 기준판) — (hits, 기준값, universe_kr 묶음). 못 읽으면 빈 것."""
    payload = _universe_or_none("kr", use_demo)
    if not payload.get("profiles"):
        return {}, {}, payload
    profiles = universe.restore(kr_screen.VolProfile, payload.get("profiles"))
    values = universe.restore(kr_screen.ValueRow, payload.get("values"))
    th = kr_screen.adaptive_thresholds(profiles, values)
    return kr_screen.adaptive_hits(profiles, values, th), th, payload


def _integrated(use_demo: bool, market: str = "kr") -> tuple[list, dict]:
    """후보 (integrate.build) + 기준 시각들. 파일만 읽습니다 (통신 없음).

    한국: 품질 · 가격 · EPS = funnel_kr.json, 거래 = universe_kr.json, 차트 = chart_kr.json.
    미국(11/13): 품질 = universe_us.json, 가격 · EPS = funnel_us.json, 차트 = chart_us.json
    (차트 파일은 야후 표기 BRK-B → 심사 표기 BRK.B 로 맞춤). 거래 스크리너는 한국만.
    """
    fpay = _universe_or_none(f"funnel_{market}", use_demo)
    cpay = _universe_or_none(f"chart_{market}", use_demo)
    if market == "kr":
        hits, _th, upay = _kr_trade_hits(use_demo)
        screens, q_made = fpay.get("screens") or [], fpay.get("q_made")
    else:
        hits, upay = {}, {}
        uni = _universe_or_none("us", use_demo)
        screens, q_made = uni.get("screens") or [], uni.get("made")
    frows = {r.get("t"): r for r in (fpay.get("rows") or []) if isinstance(r, dict)}
    items = [d for d in (cpay.get("rows") or []) if isinstance(d, dict)]
    fix = (lambda t: t) if market == "kr" else (lambda t: str(t).replace("-", "."))
    rows = {}
    for d in items:
        r = chart_signals.row_from_dict(d)
        if r is not None:
            rows[fix(r.ticker)] = r
    semis = {fix(d.get("ticker")) for d in items if d.get("s")}
    new = {fix(d.get("ticker")) for d in items if d.get("new")}
    cands = integrate.build(screens, frows, rows, hits, semis, new, market=market)
    # 12/09: 깔때기 밖 관심 종목의 선행 EPS 줄 (수집기 funnel.watch_rows — 가격 · 차트 칸 없음).
    # 후보 계산(integrate.build)에는 넣지 않고 내 종목 · 근거 · 논거 점검의 '선행 EPS' 에만.
    wrows = {r.get("t"): r for r in (fpay.get("watch") or []) if isinstance(r, dict) and r.get("t")}
    meta = {"q": q_made, "p": fpay.get("made"), "c": cpay.get("made"),
            "t": upay.get("made"), "have": bool(screens),
            "eps_carry": fpay.get("eps_carry") if isinstance(fpay.get("eps_carry"), dict) else None,
            "chart": bool(items), "trade": bool(hits), "market": market,
            "screens": screens, "frows": frows, "wrows": wrows, "rows": rows, "semis": semis, "new": new}
    return cands, meta


def _valband_src(market: str, vals: list, meta: dict) -> str:
    """'과거 대비' 줄의 출처 · 기준 시각 한 구절 (12/09)."""
    ats = [float(v["at"]) for v in vals if isinstance(v, dict) and v.get("at")]
    src = ("재무 DART · 월봉 네이버" if market == "kr"
           else "재무 · 주식 수 SEC · 월봉 · 분할 야후")
    return (f"출처 {src}(주 1회 다시 받음" + (f" · 최근 {_when_kst(max(ats))}" if ats else "")
            + f") · 시가총액 · 주가 {_when_kst(meta.get('p'))} 수집")


def _valband_note(market: str, cands, meta: dict) -> str:
    """'과거 …' 줄 설명 (12/09, valband.py) — 그 줄이 붙은 종목이 하나라도 있을 때만.
    글만 돌려줌 (출처 · 기준 시각 포함). 범위 · 가운데값 같은 자세한 값은 근거 탭."""
    vals = [c.val for c in cands or [] if isinstance(getattr(c, "val", None), dict)]
    if not vals:
        return ""
    shares = ("과거 시가총액은 그 달 종가에 주식 수를 곱해 어림합니다 — <b>미국은 SEC 의 회계연도별 주식 "
              "수(분할 반영)로 보정</b>하고, 보정하지 못한 종목은 지금 주식 수 기준이라 자사주를 많이 "
              "사들인 회사의 위치가 실제보다 높게 나옵니다(종목별 보정 여부는 근거 화면)."
              if market != "kr" else
              "과거 시가총액은 <b>지금 주식 수 × 그 달 종가</b>로 어림해(한국은 연도별 주식 수를 받는 곳이 "
              "없음), 자사주를 많이 사들인 회사는 지금 위치가 실제보다 높게(증자가 많았으면 낮게) 나옵니다.")
    return ("<b>과거 n년</b>(카드 맨 아래 줄 — 판정 · 순서에 안 씀) = 지금 PBR · PER 이 그 종목 "
            "자신의 지난 최대 10년 월말 값들 가운데 어디쯤인가. '아래 34%' 는 지금보다 배수가 낮았던 "
            "달이 34% 라는 뜻(0% 가장 쌈 · 100% 가장 비쌈). PBR = 시가총액 ÷ 자본, PER = 시가총액 ÷ "
            f"최근 회계연도 순이익(선행 아님 · 적자인 달은 뺌). {shares} 범위 · 가운데값은 "
            f"{config.where('basis', market)} 화면의 '과거 범위 대비' 칸. 배수 값 자체는 계산 기준이 "
            "달라 포털 표기와 다를 수 있습니다(같은 기준으로 자기 과거와 견주는 용도). "
            + _valband_src(market, vals, meta))


def _kr_integrated(use_demo: bool) -> tuple[list, dict]:
    return _integrated(use_demo, "kr")


def _when_kst(ts) -> str:
    return dt.datetime.fromtimestamp(float(ts), KST).strftime("%m/%d %H:%M") if ts else "?"


def render_picks_tab(use_demo: bool, *, market: str = "kr") -> None:
    """찾기 › 통합 후보 (한국) — 네 모델의 등을 종목마다 나란히 (integrate.py)."""
    kr = market == "kr"
    st.markdown(ui.render_section_head(
        f"후보 · {'한국' if kr else '미국'}",
        "좋은 회사인가 · 싼가 · 이익 전망이 깎이고 있지 않은가"), unsafe_allow_html=True)
    if use_demo:
        st.markdown(ui.render_notice("데모에는 수집기 파일이 없습니다."), unsafe_allow_html=True)
        return
    cands, meta = _integrated(use_demo, market)
    st.markdown(ui.render_legend(
        (f"<b>품질 심사 {_when_kst(meta['q'])}</b> (DART) · <b>가격 {_when_kst(meta['p'])}</b> "
         f"(역DCF · 시가총액 네이버) · <b>차트 {_when_kst(meta['c'])}</b> (네이버 일봉) · "
         f"<b>거래 {_when_kst(meta['t'])}</b> (네이버 일봉 · 야후 지표)" if kr else
         f"<b>품질 심사 {_when_kst(meta['q'])}</b> (SEC EDGAR) · <b>가격 {_when_kst(meta['p'])}</b> "
         f"(역DCF · 시가총액 야후) · <b>차트 {_when_kst(meta['c'])}</b> (야후 일봉)")
        + " — 전부 수집기 파일 기준 · 선행 EPS 는 야후 애널리스트 평균"),
        unsafe_allow_html=True)
    if not meta["have"]:
        st.markdown(ui.render_notice(
            f"품질 심사 파일({'funnel_kr' if kr else 'universe_us'}.json)을 읽지 못해 "
            "후보를 고르지 못했습니다."), unsafe_allow_html=True)
        return
    carry = meta.get("eps_carry") or {}
    if carry.get("carried"):
        # 11/14 — 선행 EPS 가 빈 종목은 지난 수집 값을 이어 씀 (11/17 부터 종목마다, funnel.carry_eps)
        st.markdown(ui.render_notice(
            f"<b>선행 EPS {carry['carried']}종목은 지난 수집 값</b>입니다 — 이번 수집({_when_kst(meta['p'])})에서 "
            f"야후 추정을 못 받은 종목(받음 {carry.get('cur', '?')} · 지난번 {carry.get('prev', '?')})은 72시간 안의 "
            "지난 값을 이어 썼습니다. 종목별 시각은 등 설명에 '(지난 수집 … 값)' 으로 붙습니다."
            + (f" 너무 오래된 {carry['stale']}종목은 '추정 없음'." if carry.get("stale") else "")),
            unsafe_allow_html=True)
    missing = [n for k, n in (("chart", "차트"), ("trade", "거래"))
               if not meta[k] and (kr or k != "trade")]
    if missing:
        st.markdown(ui.render_notice(
            f"{' · '.join(missing)} 파일을 읽지 못해 그 등은 '없음' 으로 둡니다."),
            unsafe_allow_html=True)
    # 안정형 | 성장형 (11/13) — 성장형은 따로 계산하고 안정형 목록 · 순서는 건드리지 않습니다
    tracks = {"stable": "안정형", "growth": "성장형"}
    track = None
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            track = picker("트랙", list(tracks), default="stable", key=f"picks_track_{market}",
                           format_func=lambda k: tracks[k], label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            track = None
    if track not in tracks:
        track = st.radio("트랙", list(tracks), horizontal=True, key=f"picks_track_r_{market}",
                         format_func=lambda k: tracks[k], label_visibility="collapsed")
    if track == "growth":
        _render_growth_picks(cands, meta, market)
        return
    picks, out = integrate.split(cands)
    # 12/03: 폰에서는 앞 두 줄만 보이고 누르면 펼칩니다(넓은 화면은 그대로 전부). 그래서
    # 접혀도 보여야 하는 것 — 오늘 몇 종목인지 · 매수 권유가 아니라는 것 — 을 맨 앞에 둡니다.
    st.markdown(ui.render_notice(ui.clamp(
        f"오늘 <b>{len(picks)}종목</b>(품질 통과 {len(cands)} 가운데) — "
        "<b>먼저 공시를 읽어볼 종목이지 매수 권유가 아닙니다.</b> "
        f"<b>규칙 한 문장</b> — 품질 기준({'확인된 미달 2개 이하' if kr else '9개 중 7개 이상'})을 "
        "통과하고, 가격 부담이 높지 않고, 선행 EPS 90일이 "
        f"−{abs(config.EPS_DOWN_WARN) * 100:g}% 아래로 깎이지 않은 종목. 충족한 등이 많은 순, "
        "같으면 선행 EPS 90일 변화가 큰 순 → 가격 여유 큰 순(타이밍 꼬리표는 맨 마지막).",
        phone=True)), unsafe_allow_html=True)
    if picks:
        st.markdown(ui.render_candidate_cards(picks, integrate.MAX_PICKS),
                    unsafe_allow_html=True)
        if len(picks) > integrate.MAX_PICKS:
            st.markdown(ui.render_legend(
                f"앞 {integrate.MAX_PICKS}종목만 보입니다 (후보 {len(picks)})."),
                unsafe_allow_html=True)
    else:
        st.markdown(ui.render_notice("오늘은 관문을 통과한 종목이 없습니다 — 그것도 답입니다."),
                    unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        f"<b>등</b> — 품질: 9개 기준 중 {'확인된 미달 2개 이하' if kr else '7개 이상 통과'} · "
        "가격: 역DCF 요구 성장률 ≤ 과거 (낮음=충족, 경계·판정 안 함=보통) · 선행 EPS: 90일 "
        "상향=충족, 보합·소폭 하향=보통 · <b>타이밍</b>: CCI · 스토캐스틱이 최근 3거래일 안에 "
        "과매도로 들어감(순서에서는 맨 마지막 — 단독 효과가 약함, "
        f"{config.where('paper', market)}의 차트 전략 백테스트 T). 한 종목의 자세한 근거는 "
        f"{config.where('basis', market)}, 차트는 {config.where('timing', market)}"
        + (f", 거래 패턴은 {config.where('screener', market)}" if kr else "")),
        unsafe_allow_html=True)
    _vb_note = _valband_note(market, picks[:integrate.MAX_PICKS], meta)
    if _vb_note:
        st.markdown(ui.render_legend(_vb_note), unsafe_allow_html=True)
    if out:
        with st.expander(f"관문에서 빠진 품질 통과 종목 {len(out)}개 — 이유", expanded=False):
            st.markdown(ui.render_candidate_excluded(out), unsafe_allow_html=True)
    _picks_history_line(market, use_demo)


def _picks_history_line(market: str, use_demo: bool) -> None:
    """후보 기록 몇 일치가 쌓였는지 (picks_log, 11/13) — 성과 비교는 4주 뒤부터."""
    import picks_log  # noqa: PLC0415

    try:
        n, first = picks_log.summary(_universe_or_none("picks_history", use_demo), market)
    except Exception:  # noqa: BLE001
        n, first = 0, ""
    st.markdown(ui.render_legend(
        f"<b>후보 기록</b> {n}일치" + (f" ({first}부터)" if first else "")
        + " — 날마다 안정형 · 성장형 후보와 종가를 남깁니다. '후보에 오른 종목이 이후 시장 · 관문에서 "
        f"빠진 종목보다 어땠나' 는 {config.where('paper', market)} › 후보 성과 검증(12/08부터), "
        "모의 매수 기록은 같은 화면의 모의 매수."),
        unsafe_allow_html=True)


def _render_paper(market: str, use_demo: bool) -> None:
    """모의 매수 실험 (paper.py, 11/13) — 후보 상위를 샀다고 치고 근거가 깨지면 판 기록."""
    import paper  # noqa: PLC0415

    pf = _universe_or_none("paper_portfolio", use_demo)
    st.markdown(ui.render_section_head(
        "모의 매수 실험", f"시작 {str(pf.get('start') or '—')[:16]} · 마지막 판정 "
        f"{str(pf.get('last') or '—')[:16]} · 수집 회차마다 다시 판정"), unsafe_allow_html=True)
    if not pf.get("pos"):
        st.markdown(ui.render_notice(
            "아직 시작 전입니다 — 다음 수집(15:43 · 06:43)에서 시장마다 안정형 상위 "
            f"{paper.STABLE_N} · 성장형 상위 {paper.GROWTH_N}종목을 그 회차 종가로 '산' 것으로 "
            "시작합니다."), unsafe_allow_html=True)
        return
    html = ui.render_paper(pf, market)
    st.markdown(html or ui.render_notice("이 시장에는 아직 묶음이 없습니다."),
                unsafe_allow_html=True)
    # 규칙 — 두 줄에서 접히는 legend 대신 잘리지 않는 상자 (11/13 17:20 "밑에 글자 잘림")
    import growth  # noqa: PLC0415
    st.markdown(ui.render_rule_box("규칙", [
        f"<b>무엇을</b> — 첫 회차(11/13 16:44)에 시장마다 후보 목록의 <b>안정형 1~{paper.STABLE_N}위 · "
        f"성장형 1~{paper.GROWTH_N}위</b>를 그대로 — 사람이 고르지 않고 그 회차의 후보 순서로 정함(11/13 당시 순서: 충족 수 → "
        "타이밍 → 선행 EPS → 가격 여유 · 성장형은 PEG. 11/17 부터 후보 탭은 타이밍을 맨 뒤로 — "
        "이미 산 묶음은 그대로). 이후 추가 매수 없음",
        f"<b>얼마나</b> — 묶음마다 <b>{paper.CAPITAL['kr']:,}원</b>(미국 <b>${paper.CAPITAL['us']:,}</b>)을 "
        "종목 수로 똑같이 나눠 그 회차 종가에 삼(소수 주 — 비중을 정확히 같게) · <b>가격</b> = 그 회차 "
        "종가 날짜의 일봉 종가(11/17 저녁부터 — 전에는 차트 가격이라 한국 16:44 회차는 시간외 가격이 섞임)",
        f"<b>빈자리</b> — 판 자리는 판 회차(또는 그다음 수집)의 후보 순서에서 <b>지금 들고 있지 않은 "
        f"상위 종목</b>으로 채움 — 판 돈 전부를 새로 산 종목에 똑같이 나눔 · 안정형 {paper.STABLE_N}개 · "
        f"성장형 {paper.GROWTH_N}개를 유지(11/17 저녁부터 — 그 전에는 판 돈을 현금으로 두어 묶음이 "
        "점점 현금이 됐음) · 예전에 판 종목도 다시 후보면 살 수 있음",
        "<b>매도(안정형)</b> — 품질 통과 상실 · 가격 부담 높음 · 선행 EPS 90일 −5% 이하 · "
        "실적 추세 악화 중 하나라도 생긴 회차의 종가",
        f"<b>매도(성장형)</b> — 성장 품질 {growth.GROWTH_MIN_PASS}개 미만 · PEG {growth.PEG_OK} 초과 · "
        "선행 EPS 90일 −5% 이하 중 하나라도 생긴 회차의 종가",
        "<b>매도(대상 목록 이탈)</b> — 보유 종목이 그 회차 대상 목록(지수 구성 · 코스닥 시가총액 "
        "상위 150)에서 빠지면 그 회차 종가 날짜의 일봉 종가로 팜(12/03부터 — 전에는 '판정 불가' 로 "
        "가격이 멈춘 채 자리를 차지). 빈 자리는 '빈자리' 규칙대로 — 살 후보가 없으면 사지 않고 현금",
        "<b>기록</b> — 등이 바뀌면 '변경', 판정할 데이터가 없으면 팔지 않고 '판정 불가', 규칙이 "
        "바뀌면 그 묶음을 실험에서 빼고(기록은 남김) 새 규칙으로 다시 시작",
        f"<b>비교</b> — 같은 기간 시장({paper.BENCH[market]}). 수수료 · 세금 · 환율 없음 · 실제 "
        "체결가 아님 — 규칙을 점검하려는 기록이지 투자 성과가 아닙니다",
    ]), unsafe_allow_html=True)


def _render_growth_picks(stable_cands: list, meta: dict, market: str) -> None:
    """후보 › 성장형 (11/13, growth.py · integrate.build_growth)."""
    import growth  # noqa: PLC0415

    stable = {c.ticker for c in integrate.split(stable_cands)[0]}
    cands = integrate.build_growth(meta.get("screens") or [], meta.get("frows") or {},
                                   meta.get("rows") or {}, meta.get("semis") or set(),
                                   meta.get("new") or set(), market, stable)
    have = any(isinstance(s, dict) and s.get("gr") for s in meta.get("screens") or [])
    rmin = growth.REV_MIN.get(market, 0.15) * 100
    st.markdown(ui.render_notice(ui.clamp(
        "<b>안정형과 따로 계산하며 안정형 판단에 섞지 않습니다.</b> 성장주는 기대가 꺾이면 "
        "크게 빠집니다 — 먼저 공시를 읽어볼 종목이지 매수 권유가 아닙니다. "
        f"<b>규칙 한 문장</b> — 성장 품질 7개 중 {growth.GROWTH_MIN_PASS}개 이상(매출 3년 연 "
        f"{rmin:.0f}%↑ · 매출총이익률 유지 · 영업 레버리지 · 영업현금흐름 플러스 · Rule of "
        f"{growth.RULE40_MIN.get(market, 40):.0f} · 주식보상비 ≤ 매출 {growth.SBC_REV_MAX * 100:.0f}% · "
        f"재무 안전)을 넘고, PEG(선행 PER ÷ 내년 EPS 성장률)가 {growth.PEG_OK} 이하이고, 선행 EPS "
        f"90일이 −{abs(config.EPS_DOWN_WARN) * 100:g}% 아래로 깎이지 않은 종목. "
        "판정할 수 없는 기준은 통과로 세지 않습니다"
        + (f" — <b>한국은 주식보상비를 DART 재무에서 읽을 수 없어(판정 불가), "
           f"{growth.GROWTH_MIN_PASS}개 이상 = 나머지 {len(growth.NAMES) - 1}개 "
           + ("전부 통과" if growth.GROWTH_MIN_PASS >= len(growth.NAMES) - 1
              else f"중 {growth.GROWTH_MIN_PASS}개") + f"</b>입니다(미국은 7개 중 미달 · 판정 불가를 합쳐 "
           f"{len(growth.NAMES) - growth.GROWTH_MIN_PASS}개까지)" if market == "kr" else "")
        + ". 충족한 등이 많은 순, 같으면 성장 품질을 더 많이 통과한 순 → 선행 EPS 90일 → PEG 낮은 순"
        "(타이밍 꼬리표는 맨 마지막).",
        phone=True)),
        unsafe_allow_html=True)
    if not have:
        st.markdown(ui.render_notice(
            "<b>성장 지표가 아직 파일에 없습니다.</b> 수집기가 새 기준으로 다시 심사하면 "
            "채워집니다 (미국 약 70초 · 한국 DART 약 19분, 다음 수집부터)."),
            unsafe_allow_html=True)
        return
    picks, out = integrate.split(cands)
    if picks:
        st.markdown(ui.render_candidate_cards(picks, integrate.MAX_PICKS), unsafe_allow_html=True)
        if len(picks) > integrate.MAX_PICKS:
            st.markdown(ui.render_legend(
                f"앞 {integrate.MAX_PICKS}종목만 보입니다 (후보 {len(picks)})."),
                unsafe_allow_html=True)
    else:
        st.markdown(ui.render_notice("오늘은 성장형 관문을 넘은 종목이 없습니다."),
                    unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        "<b>등</b> — 성장 품질: 7개 중 통과 수 · 가격 PEG: ≤ "
        f"{growth.PEG_GOOD} 충족, ≤ {growth.PEG_OK} 보통 · 추정 흐름: 선행 EPS 30일 · 90일 둘 다 "
        "상향이면 충족 · <b>타이밍</b>: 차트 과매도 진입 · 순서: 충족 수 → 성장 품질 통과 수 → 선행 EPS "
        "90일 → PEG 낮은 순 → 타이밍 · 선행 EPS · 내년 성장률은 야후 애널리스트 평균"),
        unsafe_allow_html=True)
    _vb_note = _valband_note(market, picks[:integrate.MAX_PICKS], meta)
    if _vb_note:
        st.markdown(ui.render_legend(_vb_note), unsafe_allow_html=True)
    if out:
        with st.expander(f"관문에서 빠진 성장 품질 통과 종목 {len(out)}개 — 이유", expanded=False):
            st.markdown(ui.render_candidate_excluded(out), unsafe_allow_html=True)


def _pick_one(label: str, options: list, key: str, fmt) -> str:
    """누르는 칩 하나 고르기 (st.pills → segmented_control → radio). 세션 키에 값을 둠."""
    if not options:
        return None
    cur = st.session_state.get(key)
    if cur not in options:
        st.session_state[key] = options[0]
    for name in ("pills", "segmented_control"):
        fn = getattr(st, name, None)
        if fn is None:
            continue
        try:
            got = fn(label, options, key=key, format_func=fmt, selection_mode="single",
                     label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            continue
        if got not in options:          # 다시 누르면 선택이 풀림 → 직전 값 유지
            got = cur if cur in options else options[0]
        return got
    return st.radio(label, options, key=key + "_r", format_func=fmt, horizontal=True,
                    label_visibility="collapsed")


def render_basis_tab(data, fx, use_demo: bool, phone: bool = False, *,
                     market: str = "kr") -> None:
    """찾기 › 근거 (한국) — 한 종목이 왜 후보인지 · 왜 빠졌는지 (11/13).

    예전의 '품질 깔때기' · '밸류에이션' 탭은 지우지 않고 아래 스위치 안에 둡니다.
    """
    kr = market == "kr"
    st.markdown(ui.render_section_head(
        f"근거 · {'한국' if kr else '미국'}", "종목 하나를 골라 왜 후보인지 · 왜 빠졌는지 봅니다"),
        unsafe_allow_html=True)
    if use_demo:
        st.markdown(ui.render_notice("근거 화면은 수집기 파일로만 그립니다."),
                    unsafe_allow_html=True)
        return
    cands, meta = _integrated(use_demo, market)
    fpay = _universe_or_none(f"funnel_{market}", use_demo)
    screens = [x for x in (buffett.from_summary(r) for r in (meta.get("screens") or [])) if x]
    if not screens:
        st.markdown(ui.render_notice(
            f"품질 심사 파일({'funnel_kr' if kr else 'universe_us'}.json)을 읽지 못했습니다."),
            unsafe_allow_html=True)
    else:
        frows = {r.get("t"): r for r in (fpay.get("rows") or []) if isinstance(r, dict)}
        by_c = {c.ticker: c for c in cands}
        by_s = {sc.ticker: sc for sc in screens}
        picks, out = integrate.split(cands)
        held_b = [sc for sc in screens if integrate.held_back(sc, market)]
        rest = sorted([sc for sc in screens if sc.ok and sc.ticker not in by_c
                       and not integrate.held_back(sc, market)],
                      key=lambda x: (x.failed_count, -x.passed_count, x.name))
        order = ([c.ticker for c in picks] + [c.ticker for c in out]
                 + [sc.ticker for sc in held_b] + [sc.ticker for sc in rest])

        import growth  # noqa: PLC0415
        gr_of = {r.get("t"): r.get("gr") for r in (meta.get("screens") or [])
                 if isinstance(r, dict) and r.get("gr")}

        def _state(t):
            g = " · 성장형 통과" if growth.passes(gr_of.get(t), market) else ""
            c = by_c.get(t)
            if c is not None:
                return ("후보" if not c.excluded else "빠짐") + g
            sc = by_s.get(t)
            return ("보류" if sc is not None and integrate.held_back(sc, market)
                    else "품질 미달") + g

        # 11/13 18:25 "후보 종목을 손으로 넘기기 불편 — 후보 · 빠짐 · 품질 미달을 따로 누르게,
        # 아래 내용은 접었다 폈다" → 묶음 고르기 → 그 묶음 종목 고르기(20개 이하면 누르는 칩,
        # 넘으면 고르는 칸) → 종목 카드는 늘 보이고 나머지는 접는 카드
        groups_b = [("picks", "후보", [c.ticker for c in picks]),
                    ("out", "빠짐", [c.ticker for c in out]),
                    ("held", "보류", [sc.ticker for sc in held_b]),
                    ("rest", "품질 미달", [sc.ticker for sc in rest])]
        groups_b = [g for g in groups_b if g[2]]
        gkeys = [g[0] for g in groups_b]
        glabel = {g[0]: f"{g[1]} {len(g[2])}" for g in groups_b}
        gitems = {g[0]: g[2] for g in groups_b}
        prev_pick = st.session_state.get(f"basis_pick_{market}")
        gk = f"basis_grp_{market}"
        if st.session_state.get(gk) not in gkeys:
            st.session_state[gk] = next((g for g in gkeys if prev_pick in gitems[g]),
                                        gkeys[0] if gkeys else None)
        grp = _pick_one("묶음", gkeys, gk, glabel.get)
        items = gitems.get(grp) or order
        pk = f"basis_pick_{market}_{grp}"
        if st.session_state.get(pk) not in items:
            st.session_state[pk] = prev_pick if prev_pick in items else items[0]
        name_of = (lambda t: by_s[t].name[:12] + (" ·성장" if growth.passes(gr_of.get(t), market)
                                                   else ""))
        if len(items) <= 20:
            pick = _pick_one("종목", items, pk, name_of)
        else:
            pick = st.selectbox(f"종목 ({len(items)}개)", items, key=pk,
                                format_func=lambda t: f"{_state(t)} · {by_s[t].name[:18]} · {t}")
        if pick not in by_s:
            pick = items[0]
        st.session_state[f"basis_pick_{market}"] = pick
        c, sc, fr = by_c.get(pick), by_s.get(pick), frows.get(pick) or (meta.get("wrows") or {}).get(pick) or {}
        if c is not None:
            st.markdown(ui.render_candidate_cards([c], 1), unsafe_allow_html=True)
            why = (f"<b>빠진 이유</b> — {c.excluded}" if c.excluded
                   else "<b>후보</b> — 세 관문(품질 · 가격 · 선행 EPS)을 모두 넘었습니다")
            st.markdown(ui.render_notice(
                f"{why} · 차트: {c.notes.get('chart', '')} · 거래 스크리너: "
                f"{c.notes.get('trade', '')}"), unsafe_allow_html=True)
        elif sc is not None:
            st.markdown(ui.render_notice(
                f"<b>{_state(pick)}</b> · {by_s[pick].name} {pick} — 판정 {sc.known_count} 중 통과 "
                f"{sc.passed_count} · 미달 {sc.failed_count} (통과 기준: "
                + (f"확인된 미달 {config.KR_QUALITY_MAX_FAIL}개 이하 · 판정 "
                   f"{config.KR_QUALITY_MIN_KNOWN}개 이상)" if kr else
                   f"9개 중 {config.DISCOVER_QUALITY_MIN}개 이상 통과)")),
                unsafe_allow_html=True)
        if fr:
            pv, pn = funnel.price_cells(fr.get("p"))
            ev, en = funnel.eps_cells(fr.get("f"))
            with st.expander(f"가격 · 선행 EPS — {pv} · {ev}", expanded=False):
                st.markdown(ui.render_legend(
                    f"<b>가격(역DCF 요구 성장률)</b> {pv} — {pn} · <b>선행 EPS 90일</b> {ev} {en} "
                    f"· 가격 계산 {_when_kst(meta.get('p'))}"), unsafe_allow_html=True)
        # 과거 범위 대비 밸류에이션 (12/09) — 카드에는 위치만, 범위 · 가운데값 · 보정 여부는 여기
        import valband as _vbm  # noqa: PLC0415
        _vv = integrate._val(fr)
        _vd = _vbm.detail(_vv, market) if _vv else []
        if _vd:
            with st.expander(f"과거 범위 대비 — {_vbm.line(_vv)}", expanded=False):
                st.markdown(ui.render_rule_box(
                    "과거 범위 대비 밸류에이션 (참고 — 판정에 안 씀)",
                    _vd + [_valband_src(market, [_vv], meta)]), unsafe_allow_html=True)
        # 추가 확인 (11/13) — 후보 판정에 넣지 않는 참고 항목
        summ = next((r for r in (meta.get("screens") or [])
                     if isinstance(r, dict) and r.get("t") == pick), None)
        q_tickers = [c.ticker for c in cands]
        med = integrate.median_fpe(meta.get("frows") or {}, meta.get("rows") or {}, q_tickers)
        ck = integrate.checklist(summ, fr, (meta.get("rows") or {}).get(pick), market, med)
        n_ok = sum(1 for x in ck if x[0] == "pass")
        with st.expander(f"추가 확인 — 좋음 {n_ok} / {len(ck)}", expanded=False):
            st.markdown(ui.render_checklist(
                ck, title="추가 확인", sub="후보 판정(품질 · 가격 · 선행 EPS)과 별개로 보는 참고 항목"),
                unsafe_allow_html=True)
        if summ and summ.get("gr"):
            gcs = growth.checks(summ.get("gr"), market)
            n_g = sum(1 for c_ in gcs if c_[2] == "pass")
            with st.expander(f"성장 품질 7개 — 통과 {n_g}", expanded=False):
                st.markdown(ui.render_checklist(
                    [(st_, f"{nm}", tx) for _k, nm, st_, tx in gcs],
                    title=f"성장 품질 7개 — 통과 {n_g}",
                    sub=f"성장형 후보 판정에 쓰는 항목 · {growth.GROWTH_MIN_PASS}개 이상 통과해야 성장형"),
                    unsafe_allow_html=True)
        if sc is not None:
            with st.expander(f"품질 9개 기준 — 통과 {sc.passed_count} · 미달 {sc.failed_count} · "
                             f"판정 불가 {9 - sc.known_count}", expanded=False):
                st.markdown(ui.render_legend(
                    f"{'DART 사업보고서' if kr else 'SEC EDGAR 10년 재무'} · 심사 "
                    f"{_when_kst(meta.get('q'))}"), unsafe_allow_html=True)
                st.markdown(ui.render_screen(sc, show_source=False), unsafe_allow_html=True)
    # 예전 탭 두 개 — 지우지 않고 스위치로 (접는 칸 안에 접는 칸 불가라 스위치)
    if st.toggle("품질 깔때기 전체 보기 (단계표 · 통과 종목 표 · 보류)", value=False,
                 key=f"basis_funnel_{market}"):
        if kr:
            _discover_kr(use_demo, part="funnel")
        else:
            _discover_us(use_demo)
    if st.toggle("밸류에이션 사분면 보기 (손으로 고른 목록 · 처음 1~3분)", value=False,
                 key=f"basis_val_{market}"):
        # (줄을 나눈 이유: smoke_test 가 'render_valuation_tab(data, fx,' 첫 호출에서
        #  opts["phone"] 전달을 확인합니다 — 그 검사는 화면 분기 쪽 호출을 보려는 것)
        render_valuation_tab(
            data, fx, use_demo, phone, market=market)


def _view_pick(views: dict, key: str, default: str) -> str:
    """화면 안의 보기 고르기 (가로 칸). 고른 칸을 다시 누르면 None 이 와서 기본값으로."""
    pick = None
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            pick = picker("보기", list(views), default=default, key=key,
                          format_func=lambda k: views[k], label_visibility="collapsed")
            if pick not in views:
                pick = default
        except Exception:  # noqa: BLE001
            pick = None
    if pick not in views:
        pick = st.radio("보기", list(views), horizontal=True, key=f"{key}_r",
                        format_func=lambda k: views[k], label_visibility="collapsed")
    return pick if pick in views else default


def render_timing_tab(use_demo: bool, *, market: str = "kr") -> None:
    """차트 조건 (한 · 미) — 일봉 지표로 본 **지금 상태**. 참고용.

    11/19 사용자: "차트 조건 · 거래 스크리너 · 실험은 일부러 나눈 것 — 묶어서 보되 확실히
    분별 가게". 한 메뉴의 안쪽 탭 셋이 됐고, 이 화면은 '상태' 만 봅니다:
    ① 후보 · 내 종목 위치(기본, 11/17 사용자 선택 A) ② 차트 조건 전체 목록.
    과거에 돌려 본 결과(전략 백테스트)는 '검증' 이라 실험 화면으로 옮겼습니다.
    """
    st.markdown(ui.render_section_head(
        f"차트 조건 · {'한국' if market == 'kr' else '미국'}",
        "참고용 — 지금 차트가 어디쯤인지만 봅니다 (재무 판단은 후보 · 근거에서)"),
        unsafe_allow_html=True)
    views = {"pos": "후보 · 내 종목 위치", "chart": "전체 목록"}
    pick = _view_pick(views, f"chart_view2_{market}", "pos")
    if pick == "chart":
        render_chart_tab(use_demo, market=market, today=False)
    else:
        _render_chart_position(market, use_demo)


def render_lab_tab(use_demo: bool, *, market: str = "kr") -> None:
    """실험 (한 · 미) — 규칙이 통했는지 **검증한 기록**. 실제 매매가 아닙니다 (11/19).

    둘을 한 화면에: ① 모의 매수(후보 규칙을 가상으로 사고판 기록, 11/13)
    ② 차트 전략 백테스트(CCI · −DMI · OBV 규칙을 과거 1년 일봉에, 11/13).
    """
    views = {"paper": "모의 매수 (후보 규칙)", "eval": "후보 성과 검증", "test": "차트 전략 백테스트"}
    pick = _view_pick(views, f"lab_view_{market}", "paper")
    if pick == "test":
        _render_backtest(market, use_demo)
    elif pick == "eval":
        _render_picks_eval(market, use_demo)
    else:
        _render_paper(market, use_demo)


def _render_picks_eval(market: str, use_demo: bool) -> None:
    """후보 성과 검증 (12/08, picks_eval.py) — 후보에 오른 종목이 그 뒤 시장 · 관문에서 빠진
    종목보다 나았나. 수집기가 후보 기록 + 일봉으로 계산한 picks_eval.json 만 읽음(통신 1번)."""
    import picks_eval  # noqa: PLC0415

    res = _universe_or_none("picks_eval", use_demo) or {}
    r = res.get(market) or {}
    src = "네이버 금융" if market == "kr" else "Yahoo Finance"
    st.markdown(ui.render_section_head(
        "후보 성과 검증",
        f"후보에 오른 종목이 그 뒤 시장 · 관문에서 빠진 종목보다 나았나 · 출발일 {r.get('starts', 0)}일 "
        f"({r.get('first') or '—'} ~ {r.get('last') or '—'}) · 계산 {_when_kst(res.get('made'))} · "
        f"출처 후보 기록 + {src} 일봉(조정 종가)"), unsafe_allow_html=True)
    if not r or r.get("skipped") or not r.get("h"):
        why = r.get("skipped") if r else ""
        st.markdown(ui.render_notice(
            "아직 결과가 없습니다 — 다음 수집(06:43 · 15:43)에서 처음 계산됩니다."
            + (f" ({why})" if why else "")), unsafe_allow_html=True)
        return
    hs = sorted(r["h"], key=int)
    best = picks_eval.best_horizon(r)
    labels = {h: f"{h}거래일" + ("" if (r["h"][h] or {}).get("mature") else " (대기)") for h in hs}
    h = _view_pick(labels, f"pe_h_{market}", best)
    st.markdown(ui.render_notice(ui.picks_eval_headline(r, h)), unsafe_allow_html=True)
    html = ui.render_picks_eval(r, market, h)
    if html:
        st.markdown(html, unsafe_allow_html=True)
    st.markdown(ui.render_rule_box("읽는 법", [
        "<b>출발</b> — 후보 기록 하루 = 출발일 하나. 그날 기록 시각의 종가(한국 15:30 · 미국 06:00 "
        "KST 기준)에 묶음 종목을 똑같이 샀다고 보고, 지수 거래일로 N일 뒤 종가까지의 수익률",
        "<b>시장 대비</b> — 묶음 평균 수익률 − 같은 기간 지수(KODEX 200 · SPY). 그날 묶음 안 종목을 "
        "똑같이 평균한 뒤, 출발일들을 똑같이 평균(종목이 많은 날이 결과를 끌지 않게)",
        "<b>묶음</b> — 관문에서 빠짐 = 품질은 통과했는데 가격 부담 높음 · 선행 EPS 90일 −5% 이하 · "
        "실적 추세 악화에 걸린 종목(한 종목이 여러 이유에 들 수 있음) · 품질 미달 표본 = 미달 종목 중 "
        "늘 같은 12분의 1 · 일봉이 없는 종목(대상 목록에서 빠짐 등)은 빼고 '뺀 n건'(종목 × 출발일)으로 적음",
        "<b>주의</b> — 출발일이 하루씩 겹쳐(20거래일 창 둘이 19일을 같이 씀) 'n일' 은 독립 표본 n개가 "
        "아닙니다. 한 장세만 담긴 <b>첫 측정</b>이지 규칙이 맞다 · 틀렸다는 결론이 아닙니다. "
        "후보는 그 종가를 본 뒤에 정해지므로 '그 종가에 샀다' 는 조금 유리한 가정(모의 매수와 같음) · "
        "수수료 · 세금 없음 · 실제 매매 아님",
    ]), unsafe_allow_html=True)


def _render_chart_position(market: str, use_demo: bool) -> None:
    """후보(안정형 · 성장형) + 내 종목(보유 · 관심)의 차트 위치 — 수집기 차트 파일만 읽음 (11/17)."""
    cands, meta = _integrated(use_demo, market)
    rows = meta.get("rows") or {}
    if not rows:
        st.markdown(ui.render_notice(
            "차트 파일이 아직 없습니다 — 다음 수집(06:43 · 15:43) 뒤에 나옵니다."),
            unsafe_allow_html=True)
        return
    growth_c = integrate.build_growth(meta.get("screens") or [], meta.get("frows") or {},
                                      rows, set(meta.get("semis") or ()),
                                      set(meta.get("new") or ()), market=market)
    fix = (lambda t: t) if market == "kr" else (lambda t: str(t).replace("-", "."))

    def _item(c, extra=()):
        return (rows.get(c.ticker), c.name, c.ticker,
                [*extra] + (["타이밍"] if getattr(c, "timing", False) else []))

    stable = [c for c in cands if not c.excluded][:10]
    grow = [c for c in growth_c if not c.excluded][:10]
    # 내 종목 — 보유(Secrets) + 관심종목. 이름은 차트 파일 이름. ETF · 지수 밖이면 '계산 없음'
    mine: dict[str, list] = {}
    try:
        positions, _bad, _src = portfolio.load(use_demo)
    except Exception:  # noqa: BLE001
        positions = []
    for p in positions:
        if p.market == market:
            mine.setdefault(fix(p.symbol), []).append("보유")
    wl = ([c for c, _n in config.watchlist_kr()] if market == "kr"
          else config.watchlist_us_tickers())
    for t in wl:
        tags = mine.setdefault(fix(t), [])
        if "보유" not in tags:
            tags.append("관심")
    names = {fix(c.ticker): c.name for c in [*cands, *growth_c]}
    if market == "kr":
        names.update({c: n for c, n in config.watchlist_kr()})
    mine_items = [(rows.get(t), (rows[t].name if t in rows else "") or names.get(t, ""), t, tags)
                  for t, tags in mine.items()]
    mine_items.sort(key=lambda x: (x[0] is None, x[1]))
    ok_all = [r for r in rows.values() if r.ok]
    n_os = sum(1 for r in ok_all if r.side == "os")
    st.markdown(ui.render_notice(
        f"<b>차트 {_when_kst(meta.get('c'))}</b> ({'네이버' if market == 'kr' else '야후'} 일봉) — "
        "후보는 재무로 고른 종목, 여기는 '지금 차트상 어디쯤인가' 만 봅니다 (판정 · 순서에 안 씀). "
        f"시장 전체로는 <b>과매도 쪽 {n_os} / {len(ok_all)}</b> "
        f"({n_os / len(ok_all) * 100:.0f}%)" if ok_all else ""), unsafe_allow_html=True)
    # 12/09 — 지금 과매도 쪽 비율이 지난 1년 중 어디쯤인가 · 높았던 날 뒤 지수 (techtest.breadth)
    # 12/10 — 등락비율 ADR(20일): 지금 과매도 · 과열 선의 어느 쪽인가 (techtest.adr)
    # 둘 다 수집기 계산. 한 상자에 상태 두 문장 + 안내 한 번 — 그 뒤 수익률 숫자는 카드에만
    # (두 문장에 수익률까지 넣으면 폰에서 위쪽이 201px — 12/10 프리뷰).
    # 파일이 없거나 예전 파일이면 그 문장만 안 나옵니다.
    _mk = []
    try:
        _bt = (_universe_or_none("backtest_tech", use_demo) or {}).get(market) or {}
        _mk = [t for t in (
            ui.breadth_now_text(_bt.get("breadth"), "",
                                ratio=(n_os / len(ok_all)) if ok_all else None, brief=True),
            ui.adr_now_text(_bt.get("adr"), "", brief=True)) if t]
    except Exception:  # noqa: BLE001
        _mk = []
    if _mk:
        st.markdown(ui.render_notice(
            "<br>".join(_mk) + f"<br>이런 날 뒤 지수가 어땠는지는 {config.where('paper', market)}의 "
            "차트 전략 백테스트 M · R 카드"), unsafe_allow_html=True)
    st.markdown(ui.render_chart_position([
        ("후보 · 안정형", [_item(c) for c in stable]),
        ("후보 · 성장형", [_item(c) for c in grow]),
        ("내 종목 (보유 · 관심)", mine_items),
    ]), unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        "<b>쪽</b> = CCI · 스토캐스틱 · 볼린저 %B 세 지표로 가른 과매도 · 과매수(숫자 = 그쪽 지표 수, "
        "기준은 '차트 조건 (전체 목록)' 과 같음) · <b>과매도 진입</b> = 최근 3봉 안에 기준선 아래로(후보 "
        "'타이밍' 꼬리표와 같은 판정) · <b>20일선 대비</b> = 종가 ÷ 20일 이동평균 − 1 · "
        "<b>참고</b> — 지난 1년 백테스트에서 이 신호들이 종목 고르기에 보탠 차이는 작았습니다"
        f"({config.where('paper', market)}의 차트 전략 백테스트 · T 카드). 시장 전체가 과매도 "
        "쪽으로 쏠린 날에는 '과매도 쪽' 이 흔해서 구별력이 "
        "더 낮습니다."), unsafe_allow_html=True)


def _render_backtest(market: str, use_demo: bool) -> None:
    """차트 전략 실험 (techtest.py, 11/13) — CCI · −DMI · OBV 규칙을 과거 1년 일봉에 돌린 결과."""
    import techtest  # noqa: PLC0415

    bt = _universe_or_none("backtest_tech", use_demo) or {}
    res = bt.get(market) or {}
    win = res.get("window") or {}
    st.markdown(ui.render_section_head(
        "차트 전략 백테스트",
        f"과거 일봉 백테스트 · 기간 {win.get('from', '—')} ~ {win.get('to', '—')} · 후보 "
        f"{res.get('n_syms', 0)}종목 · 계산 {_when_kst(bt.get('made'))} · 출처 "
        f"{'네이버 금융' if market == 'kr' else 'Yahoo Finance'} 일봉"), unsafe_allow_html=True)
    # 11/17 사용자 선택 C — 카드 9장을 다 펴 두지 않고: 한 줄 요약 → '후보 전체 대비'
    # 위 2개 → T 카드 · 오늘 신호 · 최근 거래 → 나머지 변형은 접는 칸
    ranked = ui.backtest_rank(res) if res else []
    html = ui.render_backtest(res, market, keys=ranked[:2]) if res else ""
    if not html:
        st.markdown(ui.render_notice(
            "아직 결과가 없습니다 — 다음 수집(15:43 · 06:43)에서 처음 계산됩니다."),
            unsafe_allow_html=True)
        return
    summ = ui.render_backtest_summary(res)
    if summ:
        st.markdown(ui.render_notice(summ), unsafe_allow_html=True)
    st.markdown(html, unsafe_allow_html=True)
    import techtest as _tt  # noqa: PLC0415
    rest = [k for k in _tt.VARIANTS if k not in ranked[:2]
            and (res.get("variants") or {}).get(k)]
    if rest:
        with st.expander(f"나머지 변형 {len(rest)}개 (후보 전체 대비 큰 순)", expanded=False):
            st.markdown(ui.render_backtest(
                res, market, keys=[k for k in ranked if k in rest]
                + [k for k in rest if k not in ranked], extras=False),
                unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        "<b>규칙</b> — 매수: CCI(13) 과매도 탈출 시도 · 탈출 + −DI(14) 가 최근 3봉 안에 30 아래로 + "
        "OBV 가 10일 평균 위 · 5일 전보다 높음 → 그날 종가. 대기: 보유 중 CCI ≥ +100 · −DI ≤ 10. "
        "매도: 대기 뒤 CCI 가 +100 아래로 · −DI 가 전일보다 오름 → 그날 종가. 안전장치: 종가 손절 "
        f"−{techtest.STOP * 100:.0f}% · {techtest.ARM_WAIT}봉 안에 대기 못 가면 정리 · 최대 "
        f"{techtest.MAX_HOLD}봉. 비용 왕복 {techtest.COST * 100:.2f}% 차감. "
        "<b>변형</b> — 거래량 배수(5일 ÷ 20일 ≥ 1.2배 · 증가 중) · 대기 −DI 15 · 대기 5봉 창(최근 5봉 안에 "
        "CCI ≥ +100 · −DI ≤ 10 이 각각 한 번씩) · B: ADX 꺾임 추가 · "
        "S: A + 슬로우 스토캐스틱(12,5,5) — 최근 3봉 안에 %K 가 %D 를 위로, 최근 5봉 안에 %K ≤ 30 · "
        "S 거래량 배수: S 의 거래량을 배수로 · SX: S 로 사고 %K ≥ 80 뒤 %K 가 %D 아래로 지나면 매도 · "
        "C: B + 오늘 기준 품질 통과·보류 · 선행 EPS 90일 −5% 초과 — <b>오늘의 재무로 과거 신호를 "
        "거르므로 실제보다 좋게 나올 수 있음(미리 보기 편향)</b>. "
        "<b>T 타이밍 꼬리표 단독</b> — 후보 순서에 쓰는 '과매도 진입'(CCI 나 스토캐스틱이 최근 3봉 "
        "안에 기준선 아래로 · 종목의 쪽이 과매도, 화면과 같은 판정)이 처음 뜬 날 종가 → 20 · 60봉 뒤 "
        "종가. 같은 종목군을 아무 날이나 샀을 때 평균보다 나아야 꼬리표를 순서에 쓸 근거가 됨(11/17 부터 차이가 작아 순서 맨 마지막으로만 씀). "
        "급락일에 사례가 몰리면 실제 표본은 '나온 날' 수에 가까움. "
        "<b>M 시장 전체 과매도 비율</b> — 지수 구성 종목 가운데 '과매도 쪽'(차트 조건과 같은 판정) 비율을 "
        "지난 1년 날마다 다시 세어, 높은 날(상위 25%) · 보통 · 낮은 날(하위 25%) 뒤 20 · 60거래일 지수 "
        "수익률을 비교. 창이 서로 겹치므로 '겹치지 않는 창' 수가 실제 표본에 가까움 · 구간 경계는 기간 전체를 "
        "보고 정한 값(그날에는 알 수 없던 기준) · 종목 판정에는 안 씀. "
        "<b>R 등락비율 ADR(20일)</b> — 최근 20거래일의 오른 종목 수 합 ÷ 내린 종목 수 합 × 100(지수 구성 "
        "종목 기준 — 거래소 전체 ADR 과 값이 다름). 75% 이하(과매도) · 120% 이상(과열)이던 날 뒤 20 · "
        "60거래일 지수 수익률을 아무 날과 비교 · 종목 판정에는 안 씀. "
        "<b>비교</b> — 같은 기간 후보 전체를 같은 비중으로 들고 있었을 때와의 차이. "
        "<b>한계</b> — 대상은 <b>오늘의</b> 지수 구성 종목(한국 코스피200 · 코스닥150, 미국 S&P 500 · 나스닥100)이라 그사이 빠진 종목은 없음 · 1년치(앞 30봉은 지표 준비) · 한 장세에 쏠릴 수 있음 · 거래 수가 적으면 "
        "우연일 수 있음. 공부용 기록이며 매수 권유가 아닙니다."), unsafe_allow_html=True)


def render_discover_tab(use_demo: bool, *, market: str = "all") -> None:
    """종목 발굴 — 시장마다 **다른 도구**를 씁니다.

    전에는 한·미 모두 '52주 위치 × 버핏식 품질' 사분면이었습니다. 미국에는
    맞지만 국내에는 맞지 않았습니다:

    - 미국은 후보가 68종목이고 재무가 안정적이라 **품질 기준만으로도**
      목록이 줄어듭니다. 52주 위치는 거기에 모멘텀을 섞는 축이라, 장기
      보유 판단에는 오히려 잡음이었습니다. 그래서 뺐습니다.
    - 국내는 후보가 50종목 남짓이라 재무 기준으로 거의 안 걸러지고, 대신
      **주가 변동성이 훨씬 큽니다.** 그래서 변동성을 축으로 씁니다.
    """
    if market == "kr":
        _discover_kr(use_demo, part="funnel")
    else:
        _discover_us(use_demo)


def _criteria_block(th, *, market: str, quality_min: int | None = None) -> str:
    """버핏식 품질 기준의 정의 + 기준표 (HTML).

    2026-11-12 "버핏식 품질 기준이 뭔지 정의돼 있지 않다". 통과선은 판정에
    쓰는 Thresholds 에서 읽어 적습니다 — 화면의 숫자와 판정이 어긋나지 않게.
    """
    rows = buffett.criteria_rules(th)
    counts = buffett.provenance_counts()
    src = ("출처 표시 — <b>버핏 원문</b> " f"{counts.get('verbatim', 0)}개"
           "(1986년 주주서한의 주주이익 정의) · <b>인용 관행</b> "
           f"{counts.get('practice', 0)}개(버핏 사례에 흔히 붙는 기준선) · "
           f"<b>제 기준</b> {counts.get('mine', 0)}개(원칙을 숫자로 옮기며 제가 정한 선). ")
    data = ("숫자는 SEC EDGAR 의 회사 제출 재무(XBRL), 최근 10개 회계연도입니다. "
            if market != "kr" else
            "숫자는 DART 사업보고서, 최근 10개 회계연도입니다. 기준선은 미국보다 "
            "낮춘 값입니다 (한국 상장사의 ROE 분포가 낮아 그대로 쓰면 거의 전부 "
            "탈락합니다 — 제가 정한 선입니다). ")
    cut = (f"아래 목록의 '통과' 는 <b>{len(rows)}개 중 {quality_min}개 이상</b> 통과입니다 "
           "(슬라이더로 바꿉니다). " if quality_min else "")
    if market == "kr":
        cut = (f"국내 '통과' 는 <b>확인된 미달 {config.KR_QUALITY_MAX_FAIL}개 이하 · 판정된 기준 "
               f"{config.KR_QUALITY_MIN_KNOWN}개 이상</b>입니다 — 9개가 다 판정되면 미국 "
               f"{len(rows)}개 중 {config.DISCOVER_QUALITY_MIN}개와 같은 선이고, 판정 불가는 "
               "미달로 세지 않습니다. ")
    return ui.render_criteria_table(
        rows, title=f"버핏식 품질 기준 {len(rows)}개 — 정의와 통과 조건",
        intro=buffett.DEFINITION,
        foot=(cut + src + data
              + "숫자가 5년치 미만이면 '판정 불가' 이고 미달로 세지 않습니다. "
              "<b>해자 · 경영진 · 내가 이해하는 사업인가</b>는 숫자로 걸러지지 "
              "않습니다 — 이 목록은 '살 종목' 이 아니라 '공시를 읽어볼 종목' 입니다."))


# ── 미국 — 버핏식 품질 기준만 ────────────────────────────────────────────

@swr.cached(6 * 3600, stale=7 * 86_400)
def load_eps_trend(tickers: tuple[str, ...], use_demo: bool) -> dict:
    """선행 EPS 추정 추이를 따로 받습니다 — 깔때기 파일에 없는 종목(보유 종목 등)용.

    {티커: funnel.eps_part 결과}. 야후, 종목당 0.3~1초 · 6시간 저장.
    """
    if use_demo or not tickers:
        return {}
    raw = yahoo.fetch_eps_trend([t.replace(".", "-") for t in tickers])
    out = {}
    for t in tickers:
        part = funnel.eps_part(raw.get(t.replace(".", "-")))
        if part:
            out[t] = part
    return out


def _eps_for(tickers: tuple[str, ...], use_demo: bool) -> dict:
    """티커별 선행 EPS 변화 — 깔때기 파일(미국 · 한국)을 먼저 보고, 없는 것만 따로 받습니다."""
    out: dict = {}
    for mkt in ("funnel_us", "funnel_kr"):
        for r in (_universe_or_none(mkt, use_demo).get("rows") or []):
            if isinstance(r, dict) and r.get("f") and r.get("t") in tickers:
                out[r["t"]] = r["f"]
    missing = tuple(t for t in tickers if t not in out)
    if missing:
        try:
            out.update(load_eps_trend(missing, use_demo))
        except Exception:  # noqa: BLE001 - 못 받아도 화면은 그대로 (칸만 비움)
            pass
    return out


def _stage_now(key: str) -> str:
    """깔때기에서 지금 볼 단계 — 'q' 품질 · 'p' 가격까지 · 'e' 선행 EPS · 실적 추세까지(= 후보).

    고르는 칸(key)을 이미 눌렀으면 그 값, 아니면 주소의 stage(단계 칸을 눌러 들어온
    경우), 둘 다 없으면 'q'. 단계표를 고르는 칸보다 먼저 그리기 때문에, 고르는 칸의
    값을 여기서 미리 읽습니다.

    11/17 사용자: 품질 깔때기에서 '차트 과매도 쪽'(예전 'c') 단계를 뺌 — 후보 판정에는
    차트를 쓰지 않으므로(타이밍 꼬리표는 순서 맨 뒤에만). 예전 세션 값 · 주소의 'c' 는
    그 바로 앞 단계 'p' 로 엽니다(고르는 칸에 없는 값을 넘기면 스트림릿이 오류).
    11/17 저녁 사용자 승인: 셋째 단계 'e'(선행 EPS · 실적 추세) 추가 — 끝 숫자 = 후보 수.
    """
    cur = st.session_state.get(key)
    if cur == "c":
        st.session_state[key] = cur = "p"
    if cur in ("q", "p", "e"):
        return cur
    url = st.query_params.get("stage", "")
    url = "p" if url == "c" else url
    return url if url in ("q", "p", "e") else "q"


def _universe_or_none(market: str, use_demo: bool) -> dict:
    """전수 심사 파일 (없거나 못 받으면 빈 묶음 — 화면은 예전 후보로 돌아갑니다)."""
    if use_demo:
        return {}
    try:
        got = load_universe(market, use_demo)
    except Exception:  # noqa: BLE001
        return {}
    return got if isinstance(got, dict) else {}


def _universe_line(market: str, payload: dict) -> str:
    """후보를 어떻게 정했는지 + 언제 심사했는지 (HTML, 꺼도 보이는 줄)."""
    made = payload.get("made")
    when = (dt.datetime.fromtimestamp(made, KST).strftime("%m/%d %H:%M") if made else "?")
    src = ("위키백과의 지수 구성 종목 표 · 재무는 SEC EDGAR" if market == "us"
           else "네이버 증권의 지수 구성 종목 · 시가총액 순위")
    # render_legend 가 글자를 한 번 바꿔 줍니다 — 여기서 또 바꾸면 'S&amp;P' 로 보입니다
    # 기준 시각과 출처를 맨 앞에 — 길면 두 줄만 보이므로(ui.clamp) 뒤에 두면 가려집니다
    n = len(payload.get("members") or [])
    return (f"<b>후보 {n}종목</b> · 심사 {when} · 출처: {src} — "
            f"{universe.rule_text(market, payload)}")


def _fallback_note(market: str) -> str:
    n = len(config.screen_tickers()) if market == "us" else len(config.screen_kr_candidates())
    return ("<b>전수 심사 결과를 아직 받지 못했습니다.</b> 아침 수집기(06:30 · 15:50)가 "
            "지수 구성 종목 전부를 심사해 올리면 그 결과로 바뀝니다. 지금은 "
            f"<b>제가 손으로 고른 후보 {n}종목</b>만 보여 줍니다 — 기준에 맞을 법한 "
            "회사를 미리 고른 목록이라 통과율이 실제보다 높게 나옵니다.")


#: 품질 깔때기 카드 설명 (11/17 — 표 → 카드)
_FUNNEL_CARD_LEGEND = (
    "<b>오른쪽 위</b> = 후보 관문 결과(<b>후보</b> / <b>빠짐 · 이유</b> — 가격 높음 · EPS 하향 · "
    "실적 추세 악화) · <b>품질</b> 통과 수 / 9 (초록 = 미달 없음 · 노랑 = 미달 있음) · "
    "<b>가격</b> 역DCF 낮음 · 경계 · 높음(요구 = 지금 주가가 요구하는 FCF 성장률, 과거 = 실제) · "
    "<b>선행 EPS</b> 90일 변화 · 아래 칩 = 기준 9개(<b>✗</b> 미달 · <b>?</b> 판정 불가, 표시 없음 = 통과) · "
    "<b>★</b> 내 관심종목 · <b>순서</b> = 판정된 기준 중 통과 비율 → 통과 수 → 선행 EPS 90일")


def _discover_us(use_demo: bool) -> None:
    """미국 발굴 — S&P 500 + 나스닥100 전수 심사 결과를 읽어 버핏식 기준으로 거릅니다.

    2026-11-12 까지는 제가 고른 71종목이 후보였습니다 (순환 — universe.py 머리말).
    이제 후보는 지수 구성 종목 전부이고, 심사는 수집기가 미리 합니다. 파일이
    없을 때만 예전 목록으로 돌아가고, 그 사실을 화면에 적습니다.

    52주 위치는 기준에 넣지 않습니다 — 신고가는 '최근 많이 오른 주식' 이지
    '좋은 주식' 이 아닙니다. 가격은 밸류에이션 탭이 공시 숫자와 견줍니다.
    """
    payload = _universe_or_none("us", use_demo)
    from_file = bool(payload.get("screens"))
    st.markdown(
        ui.render_section_head(
            "종목 발굴 · 미국",
            (f"지수 구성 종목 전수 심사 → 버핏식 품질 기준 {len(buffett.CRITERIA)}개"
             if from_file else
             f"버핏식 품질 기준 {len(buffett.CRITERIA)}개 — 읽을 목록을 줄입니다")),
        unsafe_allow_html=True,
    )
    if from_file:
        st.markdown(ui.render_legend(_universe_line("us", payload)), unsafe_allow_html=True)
    elif not use_demo:
        st.markdown(ui.render_notice(_fallback_note("us")), unsafe_allow_html=True)

    sectors: dict[str, str] = {}
    if from_file:
        all_screens = [x for x in (buffett.from_summary(r) for r in payload["screens"]) if x]
        errors = dict(payload.get("errors") or {})
        # 받기는 했지만 연간 숫자를 못 읽은 종목도 '빠진 종목' 에 이유와 함께
        errors.update({x.ticker: x.error for x in all_screens if not x.ok and x.error})
        sectors = {x.ticker: x.sector for x in all_screens}
        n_members = len(payload.get("members") or []) or len(all_screens) + len(errors)
    else:
        got = _soft_main(load_screens, use_demo, what="미국 10년치 재무 심사")
        if got is None:
            return
        screens_map, errors = got
        all_screens = list(screens_map.values())
        n_members = len(all_screens) + len(errors)

    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        quality_min = st.slider(
            "품질 기준 통과 수 (이상이면 '통과')",
            1, len(buffett.CRITERIA),
            min(config.DISCOVER_QUALITY_MIN, len(buffett.CRITERIA)), key="disc_q")
    sector_names = sorted({v for v in sectors.values() if v})
    pick_sector = ""
    with col2:
        if sector_names:
            counts = {name: sum(1 for v in sectors.values() if v == name)
                      for name in sector_names}
            pick_sector = st.selectbox(
                "업종", [""] + sector_names, key="disc_sector",
                format_func=lambda k: (f"{universe.sector_label(k)} ({counts[k]})"
                                       if k else f"전체 ({len(all_screens)})"))
    with col3:
        show_source = st.toggle("기준 출처·한계", value=False, key="disc_src")

    # 정의 · 기준표는 접어 둡니다 (한국 · 밸류에이션 탭과 같게). 2026-11-12 "폰에서
    # 글자가 너무 많다" — 기준 9줄과 설명 두 문단이 표보다 먼저 화면을 채웠습니다.
    with st.expander(f"버핏식 품질 기준 {len(buffett.CRITERIA)}개 — 정의와 통과 조건",
                     expanded=False):
        st.markdown(_criteria_block(config.screen_thresholds(), market="us",
                                    quality_min=quality_min),
                    unsafe_allow_html=True)

    screens = buffett.rank(all_screens)
    usable = [s_ for s_ in screens if s_.ok]
    # 통과 = 통과 수가 기준 이상. 그 안의 순서는 '판정된 기준 중 통과 비율' —
    # 판정 불가가 낀 종목이 통과 수만으로 밀리지 않게 (buffett.rank_by_ratio).
    passed_all = buffett.rank_by_ratio(
        [s_ for s_ in usable if s_.passed_count >= quality_min])
    passed = [s_ for s_ in passed_all
              if not pick_sector or sectors.get(s_.ticker) == pick_sector]
    # 보류 — 미달은 1개 이하인데 판정 불가가 많아 기준에 못 미친 종목. 숫자를
    # 못 읽은 것이지 떨어진 것이 아니라서 따로 보여 줍니다 (통과로 세지는 않음).
    held_back = buffett.rank_by_ratio(
        [s_ for s_ in usable
         if s_.passed_count < quality_min and s_.failed_count <= 1 and s_.known_count >= 1
         and s_.passed_count + s_.unknown_count >= quality_min
         and (not pick_sector or sectors.get(s_.ticker) == pick_sector)])

    # 깔때기 ② 가격 · ③ 차트 — 품질을 통과한 종목에만 수집기가 미리 계산해 둔 값
    # (funnel.py). 전 종목에 다 돌리지 않고 좁혀 가며 겁니다.
    fpay = _universe_or_none("funnel_us", use_demo) if from_file else {}
    fmap = {r.get("t"): r for r in (fpay.get("rows") or []) if isinstance(r, dict)}

    def _fp(t):
        return (fmap.get(t) or {}).get("p")

    if fmap:
        # 비율 · 통과 수가 같으면 선행 EPS 90일 변화 큰 순 (2026-11-13)
        eps_c = {t: ((r or {}).get("f") or {}).get("c90") for t, r in fmap.items()}
        passed_all = buffett.rank_with_eps(passed_all, eps_c)
        passed = buffett.rank_with_eps(passed, eps_c)
    # 11/17 저녁(사용자 승인): 깔때기 단계를 후보 관문과 같게 — ② 가격 부담 '높음' 아님
    # ③ 선행 EPS 90일 −5% 초과 · 실적 추세 악화 아님. 기본 설정에서 ③ 의 수 = 후보 수.
    gr_of = {r.get("t"): r.get("gr") for r in (payload.get("screens") or [])
             if isinstance(r, dict)} if from_file else {}
    light = [s_ for s_ in passed if integrate.price_gate_ok(fmap.get(s_.ticker))]
    gated = [s_ for s_ in light
             if integrate.trend_gate_ok(fmap.get(s_.ticker), gr_of.get(s_.ticker))]

    # 가격 단계는 이 표에 그리지 않고 **바로 아래 고르는 칸**에 숫자와 함께 둡니다.
    # (11/17 사용자: '차트 과매도 쪽' 단계 · 차트 칸은 뺌 — _stage_now 머리말)
    # 2026-11-12~13 폰 확인: 표의 숫자 칸은 눌러도 반응이 없었고(글자뿐), 링크로
    # 바꾸니 화면을 통째로 다시 불러와 느렸습니다. 고르는 칸은 다시 불러오지 않습니다.
    stage = _stage_now("disc_stage") if fmap else "q"

    # 어디서 얼마나 줄었는지 — 후보 → 재무 받음 → 통과
    st.markdown(ui.render_funnel([
        kr_screen.FunnelStep("후보", n_members),
        kr_screen.FunnelStep("재무 받음", len(usable),
                             "못 받은 종목은 아래 '이유 보기'" if errors else ""),
        kr_screen.FunnelStep(f"{quality_min}개 이상 통과", len(passed_all)),
    ] + ([kr_screen.FunnelStep(universe.sector_label(pick_sector), len(passed))]
         if pick_sector else []),
        errors, title="단계별로 남은 종목"),
        unsafe_allow_html=True)
    if sectors and not pick_sector:
        st.markdown(ui.render_sector_pass(usable, passed_all, sectors, universe.sector_label),
                    unsafe_allow_html=True)

    held = set(config.watchlist_us_tickers())
    sector_ko = {k: universe.sector_label(v) for k, v in sectors.items()}
    if fmap:
        stage_names = {"q": f"품질 통과 ({len(passed)})",
                       "p": f"+ 가격 부담 높음 아님 ({len(light)})",
                       "e": f"+ 선행 EPS · 실적 추세 = 후보 ({len(gated)})"}
        stage = st.segmented_control(
            "어디까지 좁혀 볼지 누르세요 (바로 바뀝니다)", list(stage_names),
            default=stage, key="disc_stage",
            format_func=lambda k: stage_names[k]) or "q"
        if passed:
            st.markdown(ui.render_legend(funnel.breakdown_text(
                funnel.breakdown([fmap.get(s_.ticker) for s_ in passed]), len(passed))),
                unsafe_allow_html=True)
        made_f = fpay.get("made")
        unknown_p = sum(1 for s_ in passed if not funnel.price_known(_fp(s_.ticker)))
        st.markdown(ui.render_legend(
            "<b>가격 계산 "
            + (dt.datetime.fromtimestamp(made_f, KST).strftime("%m/%d %H:%M") if made_f else "?")
            + "</b> (시세 야후 · 재무 SEC EDGAR) — "
            "<b>단계는 후보 관문과 같습니다</b> — ② <b>가격 부담 높음 아님</b>: 역DCF 로 역산한 "
            "'지금 주가가 요구하는 FCF 성장률' 이 과거 실제 FCF 성장률을 넘으면 '높음' 으로 빼고, "
            "낮음(할인율 8~12% 전 구간에서 요구 ≤ 과거) · 경계(10% 에서만 성립) · 판정 안 함은 남김 · "
            f"③ <b>선행 EPS 90일</b> −{abs(config.EPS_DOWN_WARN) * 100:g}% 이하 · <b>실적 추세 악화</b>"
            "(매출 · 영업이익 3년 연속 동반 감소)를 뺌 — 업종 · 통과 수를 기본값으로 두면 ③ 의 수가 "
            "후보 목록의 수와 같음 · 과거 성장률은 앞 3년 평균 → 뒤 3년 평균, "
            f"연 {config.FUNNEL_HIST_GROWTH_CAP * 100:g}% 까지만 인정 · FCF 에서 주식보상비용 차감 · "
            "금융업은 판정하지 않음 · "
            "<b>선행 EPS 90일</b> = 향후 12개월 EPS 추정(애널리스트 평균 · 야후)이 90일 전보다 "
            "얼마나 바뀌었나 (올해 · 내년 추정을 남은 달 수로 섞음)"
            + (f" · 가격을 판정하지 못한 {unknown_p}종목(FCF 적자 · 사이클 왜곡 · 과거 성장률 "
               "계산 불가 · 금융업)은 '높음' 이 아니라 ② 에 남습니다" if unknown_p else "")),
            unsafe_allow_html=True)
    quality_n = len(passed)
    passed = {"q": passed, "p": light, "e": gated}.get(stage, passed)
    if not passed:
        st.markdown(
            ui.render_notice(
                ("<b>통과한 종목이 없습니다.</b> 기준을 한두 칸 낮추거나 업종을 "
                 f"'전체' 로 바꿔 보십시오 — {len(buffett.CRITERIA)}개를 전부 넘는 "
                 "기업은 드뭅니다.") if not quality_n else
                (f"<b>이 단계까지 남은 종목이 없습니다.</b> 품질 통과 {quality_n}종목 가운데 "
                 "조건을 다 만족하는 종목이 지금은 없습니다 — 한 단계 앞을 보십시오.")),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            ui.render_section_head(
                {"q": "통과 종목", "p": "품질 통과 + 가격 부담 높음 아님",
                 "e": "후보 — 품질 · 가격 · 선행 EPS · 실적 추세 관문 통과"}.get(stage, "통과 종목"),
                "판정된 기준 중 통과 비율 순", len(passed)),
            unsafe_allow_html=True,
        )
        top = passed[:config.DISCOVER_US_ROWS]
        # 한눈표 — 어느 종목이 어느 기준에서 걸렸는지. 펼치지 않고 비교합니다.
        # 11/17 — 표 대신 카드(후보 카드와 같은 틀). 표(render_screen_table)는 보류 ·
        # 관심종목 미달 접는 칸에서 그대로 씀
        st.markdown(ui.render_funnel_cards(top, buffett.CRITERIA, rows=fmap, gr=gr_of,
                                           held=held, sectors=sector_ko, rank_from=1),
                    unsafe_allow_html=True)
        st.markdown(ui.render_legend(_FUNNEL_CARD_LEGEND
            + (f" · 통과 {len(passed)}종목 중 위 {len(top)}종목"
               if len(passed) > len(top) else "")),
            unsafe_allow_html=True)
        rest = passed[len(top):]
        if rest:
            with st.expander(f"나머지 통과 종목 {len(rest)}개 ({len(top) + 1}위부터)",
                             expanded=False):
                st.markdown(ui.render_funnel_cards(
                    rest[:300], buffett.CRITERIA, rows=fmap, gr=gr_of, held=held,
                    sectors=sector_ko, rank_from=len(top) + 1),
                    unsafe_allow_html=True)
        # 자세히 — 종목마다 접는 칸 30개를 늘어놓던 것을 한 칸으로 줄였습니다.
        # 고른 한 종목만 그리므로 화면도 짧고 보내는 양도 적습니다.
        by_ticker = {s_.ticker: s_ for s_ in passed}
        order = {s_.ticker: i + 1 for i, s_ in enumerate(passed)}
        if st.session_state.get("disc_pick") not in by_ticker:
            st.session_state.pop("disc_pick", None)
        picked = st.selectbox(
            "자세히 볼 종목 (10년 숫자 · 기준별 근거)", list(by_ticker), key="disc_pick",
            format_func=lambda t: (f"{order[t]}위 · " + ("★ " if t in held else "")
                                   + f"{t} · {by_ticker[t].name[:28]} · "
                                   f"{by_ticker[t].score_label}"))
        if picked in by_ticker:
            st.markdown(ui.render_screen(by_ticker[picked], show_source=show_source),
                        unsafe_allow_html=True)

    if held_back:
        with st.expander(
                f"판정이 모자라 보류 {len(held_back)}개 — 미달 1개 이하인데 "
                f"판정 불가 때문에 {quality_min}개에 못 미침", expanded=False):
            st.markdown(ui.render_legend(
                "떨어진 것이 아니라 <b>숫자를 못 읽은 것</b>입니다 — 통과로 세지 않고 "
                "따로 둡니다. <b>?</b> 가 실제로 통과인지는 공시에서 직접 확인해야 합니다."),
                unsafe_allow_html=True)
            st.markdown(ui.render_screen_table(
                held_back[:60], buffett.CRITERIA, held=held, sectors=sector_ko, rank_from=1),
                unsafe_allow_html=True)

    # 내 관심종목이 어디서 걸렸는지 — 통과하지 못했어도 보여 줍니다
    mine = [s_ for s_ in usable if s_.ticker in held and s_.passed_count < quality_min]
    if mine:
        with st.expander(f"내 관심종목 중 미달 {len(mine)}개 — 어느 기준에서 걸렸나",
                         expanded=False):
            st.markdown(ui.render_screen_table(mine, buffett.CRITERIA, held=held),
                        unsafe_allow_html=True)


def _kr_quality_block(use_demo: bool) -> None:
    """국내 품질 깔때기 — 버핏식 기준 9개 → 가격(역DCF 요구 성장률). (11/17 차트 단계 뺌)

    수집기가 코스피200 + 코스닥150 을 DART 사업보고서로 심사해 올린 funnel_kr.json
    을 읽기만 합니다 (tools/collect.build_funnel_kr). 파일이 없으면 아무것도
    그리지 않습니다 — 아래 여섯 스크리너는 그대로 나옵니다.
    """
    fpay = _universe_or_none("funnel_kr", use_demo)
    all_screens = [x for x in (buffett.from_summary(r) for r in (fpay.get("screens") or [])) if x]
    if not all_screens:
        return
    usable = [s_ for s_ in all_screens if s_.ok]
    errors = dict(fpay.get("errors") or {})
    errors.update({x.ticker: x.error for x in all_screens if not x.ok and x.error})
    fmap = {r.get("t"): r for r in (fpay.get("rows") or []) if isinstance(r, dict)}

    qmin = min(config.DISCOVER_QUALITY_MIN, len(buffett.CRITERIA))
    # 국내 품질 통과 = 확인된 미달 2개 이하 · 판정 7개 이상 (buffett.passes_kr, 2026-11-13).
    # 순서는 판정 중 통과 비율 → 통과 수 → 선행 EPS 90일 변화.
    eps_c = {t: ((r or {}).get("f") or {}).get("c90") for t, r in fmap.items()}
    quality = buffett.rank_with_eps(
        [s_ for s_ in usable if buffett.passes_kr(s_)], eps_c)
    held_back = buffett.rank_with_eps(
        [s_ for s_ in usable if buffett.held_back_kr(s_)], eps_c)
    max_fail, min_known = config.KR_QUALITY_MAX_FAIL, config.KR_QUALITY_MIN_KNOWN
    bar = f"미달 {max_fail}개 이하"
    # 11/17 저녁(사용자 승인): 단계 = 후보 관문 (미국 깔때기와 같음 — 그쪽 주석)
    gr_of = {r.get("t"): r.get("gr") for r in (fpay.get("screens") or []) if isinstance(r, dict)}
    light = [s_ for s_ in quality if integrate.price_gate_ok(fmap.get(s_.ticker))]
    gated = [s_ for s_ in light
             if integrate.trend_gate_ok(fmap.get(s_.ticker), gr_of.get(s_.ticker))]
    verdicts = [c.verdict for s_ in usable for c in s_.checks]
    unknown_pct = (verdicts.count("unknown") / len(verdicts) * 100) if verdicts else 0.0
    q_made, made = fpay.get("q_made"), fpay.get("made")

    def _when(ts):
        return dt.datetime.fromtimestamp(ts, KST).strftime("%m/%d %H:%M") if ts else "?"

    st.markdown(ui.render_section_head(
        "품질 깔때기 · 한국",
        f"대형주 전수 → 버핏식 품질 기준 {len(buffett.CRITERIA)}개 → 가격 → 선행 EPS · 실적 추세 = 후보"),
        unsafe_allow_html=True)
    st.markdown(ui.render_legend(
        f"<b>품질 심사 {_when(q_made)}</b> (DART 사업보고서) · <b>가격 계산 {_when(made)}</b> — "
        f"<b>품질</b> = 확인된 미달 {max_fail}개 이하 · 판정된 기준 {min_known}개 이상 "
        f"(미국 9개 중 {qmin}개와 같은 허용 폭 — 판정 불가는 미달로 세지 않음 · 최근 10년) · "
        f"전체 판정 가운데 <b>판정 불가 {unknown_pct:.0f}%</b> — 감가상각비가 재무제표 본문에 "
        "없는 회사가 많아 <b>주주이익 · 설비투자</b> 두 기준은 대부분 판정 불가입니다 · "
        "<b>단계는 후보 관문과 같습니다</b> — ② <b>가격 부담 높음 아님</b>(역DCF 요구 FCF 성장률이 "
        f"과거 실제 성장률(연 {config.FUNNEL_HIST_GROWTH_CAP * 100:g}% 까지만 인정)을 넘는 '높음' 만 뺌 · 낮음 · "
        "경계 · 판정 안 함은 남김) · ③ <b>선행 EPS 90일</b> "
        f"−{abs(config.EPS_DOWN_WARN) * 100:g}% 이하 · <b>실적 추세 악화</b>(매출 · 영업이익 3년 연속 동반 "
        "감소)를 뺌 — ③ 의 수 = 후보 목록의 수 · "
        f"<b>선행 EPS 90일</b> = 향후 12개월 EPS 추정(야후)의 90일 변화"),
        unsafe_allow_html=True)
    stage = _stage_now("disc_kr_stage")
    st.markdown(ui.render_funnel([
        kr_screen.FunnelStep("후보", int(fpay.get("n_members") or len(all_screens) + len(errors))),
        kr_screen.FunnelStep("재무 받음", len(usable),
                             "못 받은 종목은 아래 '이유 보기'" if errors else ""),
        kr_screen.FunnelStep(f"품질 통과 ({bar})", len(quality)),
    ], errors, title="단계별로 남은 종목"), unsafe_allow_html=True)
    if quality:
        st.markdown(ui.render_legend(funnel.breakdown_text(
            funnel.breakdown([fmap.get(s_.ticker) for s_ in quality]), len(quality))),
            unsafe_allow_html=True)

    stage_names = {"q": f"품질 통과 ({len(quality)})",
                   "p": f"+ 가격 부담 높음 아님 ({len(light)})",
                   "e": f"+ 선행 EPS · 실적 추세 = 후보 ({len(gated)})"}
    stage = st.segmented_control(
        "어디까지 좁혀 볼지 누르세요 (바로 바뀝니다)", list(stage_names),
        default=stage, key="disc_kr_stage",
        format_func=lambda k: stage_names[k]) or "q"
    shown = {"q": quality, "p": light, "e": gated}.get(stage, quality)
    held = {c for c, _n in config.watchlist_kr()}
    if not shown:
        st.markdown(ui.render_notice(
            "<b>이 단계까지 남은 종목이 없습니다.</b> "
            + (f"품질 통과 {len(quality)}종목 가운데 조건을 다 만족하는 종목이 지금은 없습니다 — "
               "한 단계 앞을 보십시오." if quality else
               f"품질 기준({bar} · 판정 {min_known}개 이상)을 통과한 종목이 없습니다.")),
            unsafe_allow_html=True)
    else:
        top = shown[:config.DISCOVER_US_ROWS]
        st.markdown(ui.render_funnel_cards(top, buffett.CRITERIA, rows=fmap, gr=gr_of,
                                           held=held, rank_from=1),
                    unsafe_allow_html=True)
        st.markdown(ui.render_legend(_FUNNEL_CARD_LEGEND
            + " — 이 목록은 '살 종목' 이 아니라 '공시를 읽어볼 순서' 입니다"
            + (f" · {len(shown)}종목 중 위 {len(top)}종목" if len(shown) > len(top) else "")),
            unsafe_allow_html=True)
        rest = shown[len(top):]
        if rest:
            with st.expander(f"나머지 {len(rest)}개 ({len(top) + 1}위부터)", expanded=False):
                st.markdown(ui.render_funnel_cards(
                    rest[:300], buffett.CRITERIA, rows=fmap, gr=gr_of, held=held,
                    rank_from=len(top) + 1), unsafe_allow_html=True)
        by_ticker = {s_.ticker: s_ for s_ in shown}
        order = {s_.ticker: i + 1 for i, s_ in enumerate(shown)}
        if st.session_state.get("disc_kr_pick") not in by_ticker:
            st.session_state.pop("disc_kr_pick", None)
        picked = st.selectbox(
            "자세히 볼 종목 (기준별 근거)", list(by_ticker), key="disc_kr_pick",
            format_func=lambda t: (f"{order[t]}위 · " + ("★ " if t in held else "")
                                   + f"{by_ticker[t].name[:20]} · {t} · "
                                   f"{by_ticker[t].score_label}"))
        if picked in by_ticker:
            st.markdown(ui.render_screen(by_ticker[picked], show_source=False),
                        unsafe_allow_html=True)
    if held_back:
        with st.expander(f"증거 부족 보류 {len(held_back)}개 — 미달 {max_fail}개 이하인데 "
                         f"판정된 기준이 {min_known}개 미만", expanded=False):
            st.markdown(ui.render_legend(
                "떨어진 것이 아니라 <b>숫자로 확인한 기준이 적은 것</b>입니다 — 통과로 세지 "
                "않고 따로 둡니다. <b>?</b> 가 실제로 통과인지는 사업보고서에서 직접 확인해야 "
                "합니다."), unsafe_allow_html=True)
            st.markdown(ui.render_screen_table(
                held_back[:60], buffett.CRITERIA, held=held, rank_from=1),
                unsafe_allow_html=True)
    with st.expander("버핏식 품질 기준 9개 — 국내 통과 조건", expanded=False):
        st.markdown(_criteria_block(buffett_kr.kr_thresholds(), market="kr"),
                    unsafe_allow_html=True)


# ── 국내 — 변동성 + 밸류 ────────────────────────────────────────────────

def _discover_kr(use_demo: bool, part: str = "funnel") -> None:
    """국내 발굴 — part='funnel' 품질 깔때기 / 'screener' 주가 · 거래 스크리너.

    2026-11-13 사용자(폰): "종목발굴 안에 품질깔때기 / 거래 스크리너 둘 다 있으니까
    폰 화면에서 너무 길어지고 — 다른 탭으로 각기 정리". 두 화면은 질문이 다릅니다
    (재무 품질 → 가격 / 주가 · 거래 패턴). 탭: '품질 깔때기' · '거래 스크리너'.
    """
    payload = _universe_or_none("kr", use_demo)
    from_file = bool(payload.get("profiles"))
    n_cands = (len(payload.get("members") or []) if from_file
               else len(config.screen_kr_candidates()))
    if part == "funnel":
        fpay = _universe_or_none("funnel_kr", use_demo)
        if fpay.get("screens"):
            _kr_quality_block(use_demo)      # 제목 · 기준 시각은 이 안에서 그립니다
        else:
            st.markdown(ui.render_section_head(
                "품질 깔때기 · 한국", "재무 품질 → 가격(역DCF)"),
                unsafe_allow_html=True)
            st.markdown(ui.render_notice(
                "<b>품질 심사 결과(funnel_kr.json)를 아직 받지 못했습니다.</b> 수집기가 "
                "06:30 · 15:50 에 올립니다. 주가 · 거래 기준 목록은 '거래 스크리너' 탭에 "
                "있습니다."), unsafe_allow_html=True)
        return
    st.markdown(
        ui.render_section_head(
            "거래 스크리너 · 한국",
            ("대형주 350종목 — 변동성 · 신고가 · 전통 밸류 · 상대강도 · 낙폭 · 거래대금"
             if from_file else
             "변동성 × 신고가 × 전통 밸류 — 국내는 재무만으로 안 걸러집니다")),
        unsafe_allow_html=True,
    )
    if from_file:
        st.markdown(ui.render_legend(_universe_line("kr", payload)), unsafe_allow_html=True)
    elif not use_demo:
        st.markdown(ui.render_notice(_fallback_note("kr")), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            f"<b>왜 미국과 기준이 다른가.</b> 국내 후보 "
            f"{n_cands}종목(코스피 + 코스닥)은 "
            "재무 기준만으로는 거의 걸러지지 않습니다. 대신 주가 "
            "변동성이 미국보다 큽니다 — 52주 신고가를 단독으로 쓰면 "
            "급등 후 되돌림 구간이 대거 섞입니다. 그래서 <b>변동성이 "
            "잦아든 상태</b>와 <b>거래대금 바닥</b>을 같이 봅니다. "
            "코스닥에는 '거래가 없어서 안 움직인' 종목이 흔한데, "
            "변동성 수축만으로는 그걸 구분하지 못합니다."),
        unsafe_allow_html=True,
    )

    # 2026-11-13: 고정 기준(50종목 시절) → 후보 안에서의 순위 기준 (kr_screen.adaptive_*).
    # 장세가 바뀌어도 스크리너마다 5~25종목 안팎. 파일이 없으면 예전 고정 기준.
    if from_file:
        hits, th, _up = _kr_trade_hits(use_demo)
        screens_def = kr_screen.screen_rules(th)
    else:
        th, screens_def = {}, kr_screen.KR_SCREENS

    with st.expander("여섯 스크리너의 기준 — 숫자와 말뜻", expanded=False):
        st.markdown(
            ui.render_criteria_table(
                [{"short": t, "rule": r} for _k, t, r, _c in screens_def],
                intro="스크리너마다 <b>다른 질문</b>을 합니다. 한 점수로 합치지 않고, "
                      "한 번에 하나씩 골라 봅니다. ①③④⑤는 <b>후보 안에서의 순위</b>로 "
                      "기준을 정합니다 — 시장 전체가 빠지거나 올라도 목록 길이가 크게 "
                      "튀지 않습니다. 괄호 안이 이번 수집의 실제 기준값입니다 "
                      "(<code>kr_screen.py</code> ADAPT_*)."),
            unsafe_allow_html=True)
        st.markdown(ui.render_terms(kr_screen.KR_TERMS), unsafe_allow_html=True)

    if from_file:
        profiles = universe.restore(kr_screen.VolProfile, payload.get("profiles"))
        value_rows = universe.restore(kr_screen.ValueRow, payload.get("values"))
        vol_errors = dict(payload.get("errors") or {})
    else:
        profiles, vol_errors = load_kr_vol_profiles(use_demo)
        value_rows = load_kr_value_rows(use_demo)

    if not from_file:
        hits = {
            "contraction": kr_screen.contraction_hits(profiles),
            "near_high": kr_screen.near_high_hits(profiles),
            "value_trad": kr_screen.value_hits(value_rows),
            "rs": kr_screen.relative_strength_hits(profiles),
            "rebound": kr_screen.rebound_hits(profiles),
            "surge": kr_screen.turnover_surge_hits(profiles),
        }

    # 품질 연결 (2026-11-13) — 결과마다 품질 상태 · 선행 EPS 를 붙이고, 기본은
    # '품질 통과 · 보류만'. 전에는 반등 · 밸류 결과의 절반 이상이 품질 기준 4개 이상 미달이었습니다.
    fpay = _universe_or_none("funnel_kr", use_demo)
    q_map = {sc.ticker: sc for sc in (buffett.from_summary(r) for r in (fpay.get("screens") or []))
             if sc is not None}
    f_map = {r.get("t"): r for r in (fpay.get("rows") or []) if isinstance(r, dict)}
    only_q = bool(q_map) and st.toggle(
        "품질 통과 · 보류 종목만", value=True, key="kr_scr_q",
        help="품질 깔때기 기준(미달 2개 이하)을 넘었거나, 판정이 모자라 보류인 종목만 봅니다. "
             "끄면 여섯 스크리너의 원래 결과가 전부 나옵니다.")

    def _qstate(t):
        sc = q_map.get(t)
        if sc is None or not sc.ok:
            return "?", "품질 판정 없음"
        if buffett.passes_kr(sc):
            return "pass", f"통과 · 미달 {sc.failed_count}"
        if buffett.held_back_kr(sc):
            return "held", f"보류 · 판정 {sc.known_count}"
        return "fail", f"미달 {sc.failed_count}개"

    def _decorate(lst):
        out = []
        for h in lst:
            state, label = _qstate(h.ticker)
            if only_q and state not in ("pass", "held"):
                continue
            eps_v, _note = funnel.eps_cells((f_map.get(h.ticker) or {}).get("f"))
            out.append(kr_screen.Hit(
                ticker=h.ticker, name=h.name, reasons=list(h.reasons),
                metrics=[("품질", label), ("선행 EPS 90일", eps_v)] + list(h.metrics),
                sort_key=h.sort_key))
        return out

    raw_n = {k: len(v) for k, v in hits.items()}
    hits = {k: _decorate(v) for k, v in hits.items()}

    picker = getattr(st, "segmented_control", None)
    labels = {k: t for k, t, _r, _c in screens_def}
    keys = [k for k, _t, _r, _c in screens_def]
    choice = None
    if picker is not None:
        try:
            choice = picker(
                "스크리너", keys, default=keys[0], key="kr_scr",
                format_func=lambda k: f"{labels[k]} ({len(hits[k])})",
                label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            choice = None
    if choice is None:
        choice = st.radio(
            "스크리너", keys, horizontal=True, key="kr_scr_r",
            format_func=lambda k: f"{labels[k]} ({len(hits[k])})",
            label_visibility="collapsed")
    if choice not in labels:
        choice = keys[0]

    _key, title, rule, caveat = next(
        x for x in screens_def if x[0] == choice)
    picked = hits[choice]
    st.markdown(ui.render_screener_head(title, rule, len(picked), caveat),
                unsafe_allow_html=True)
    if only_q:
        st.markdown(ui.render_legend(
            f"원래 결과 {raw_n.get(choice, 0)}종목 가운데 품질 통과 · 보류 <b>{len(picked)}종목</b> "
            f"(품질 심사 {_when_kst(fpay.get('q_made'))} · DART). 스위치를 끄면 전부 보입니다."),
            unsafe_allow_html=True)

    # 단계별로 몇 종목이 남는지 — 0 건이 '데이터 실패' 인지 '기준 탈락'
    # 인지 바로 보이게 합니다.
    if from_file and th:
        v_err = {r.ticker: r.error for r in value_rows if r.error}
        steps = kr_screen.adaptive_funnel(choice, n_cands, profiles, value_rows, th)
        st.markdown(ui.render_funnel(steps, v_err if choice == "value_trad" else vol_errors,
                                     title="단계별로 남은 종목"),
                    unsafe_allow_html=True)
    elif choice in kr_screen.VOL_SCREENS:
        steps = kr_screen.funnel(choice, n_cands, profiles)
        st.markdown(ui.render_funnel(steps, vol_errors,
                                     title="단계별로 남은 종목"),
                    unsafe_allow_html=True)
    else:
        v_err = {r.ticker: r.error for r in value_rows if r.error}
        st.markdown(ui.render_funnel(kr_screen.value_funnel(value_rows), v_err,
                                     title="단계별로 남은 종목"),
                    unsafe_allow_html=True)

    if not picked and only_q and raw_n.get(choice):
        st.markdown(ui.render_notice(
            f"<b>원래 결과 {raw_n[choice]}종목 가운데 품질 통과 · 보류 종목이 없습니다.</b> "
            "위 '품질 통과 · 보류 종목만' 스위치를 끄면 전부 보입니다."), unsafe_allow_html=True)
        return
    if not picked:
        st.markdown(
            ui.render_notice(
                "<b>이 기준을 통과한 종목이 없습니다.</b> 위 단계표에서 "
                "숫자가 크게 줄어든 칸이 원인입니다 — '일봉 받음' 이나 "
                "'지표 받음' 에서 줄었다면 데이터 문제이고, 그 뒤에서 "
                "줄었다면 지금 시장에 그런 종목이 없는 것입니다. 기준은 "
                "느슨하게 하지 않습니다 — 하락장에서는 <b>④ 시장 대비 강한 "
                "종목</b> · <b>⑤ 낙폭 과대 + 되돌림</b> 이 다른 질문으로 "
                "같은 후보를 봅니다."),
            unsafe_allow_html=True,
        )
        return

    st.markdown(ui.render_hit_table(picked, limit=config.DISCOVER_TABLE_ROWS),
                unsafe_allow_html=True)
    if len(picked) > config.DISCOVER_TABLE_ROWS:
        st.markdown(ui.render_legend(
            f"통과 {len(picked)}종목 중 위 {config.DISCOVER_TABLE_ROWS}종목만 표에 "
            "실었습니다 (스크리너의 정렬 순)."), unsafe_allow_html=True)

    companies = load_kr_companies(
        tuple(h.ticker for h in picked[:12]), use_demo, dart.key_fingerprint())
    headlines = load_news(
        tuple((h.ticker, h.name, "naver") for h in picked[:12]), use_demo)
    cli = runner.cli_info()

    for idx, hit in enumerate(picked[:12]):
        with st.expander(f"{hit.name} · {hit.ticker}", expanded=(idx == 0)):
            st.markdown(ui.render_hit_metrics(hit), unsafe_allow_html=True)
            st.markdown(ui.render_hit_reasons(hit), unsafe_allow_html=True)

            st.markdown(ui.render_section_head("기업 개요", "DART 기업개황"),
                        unsafe_allow_html=True)
            st.markdown(
                ui.render_company_overview(companies.get(hit.ticker),
                                           search_name=hit.name),
                unsafe_allow_html=True,
            )

            items = headlines.get(hit.ticker) or []
            st.markdown(
                ui.render_section_head("최근 뉴스", "구글 뉴스 · 제목과 링크만",
                                       len(items)),
                unsafe_allow_html=True,
            )
            st.markdown(
                ui.render_news_block(items, limit=5)
                or ui.render_footnote("최근 헤드라인을 찾지 못했습니다."),
                unsafe_allow_html=True,
            )

            _render_skill_buttons(hit.ticker, hit.name, cli)


def _render_skill_buttons(code: str, name: str, cli) -> None:
    """3대 분석 스킬 — 어디서든 돌릴 수 있게.

    **스트림릿 클라우드에서는 `claude -p` 가 돌지 않습니다.** 컨테이너에
    실행 파일도 로그인 세션도 없습니다. '느려서' 가 아니라 '없어서' 안
    됩니다. 그래서 실행 경로를 셋으로 나눴습니다:

      1. 로컬에서 `streamlit run app.py` — 버튼이 그대로 돕니다
      2. 휴대폰·PC 어디서든 — Claude 앱/웹을 **프롬프트가 채워진 채로**
         열어주는 링크 (`claude://claude.ai/new?q=` / `claude.ai/new?q=`).
         공식 딥링크라 앱이 깔려 있으면 앱이 열리고, 없으면 웹이 열립니다.
      3. PC 에서 Claude Code 로 — `claude://code/new?q=…&folder=…`

    2번이 휴대폰에서 쓰는 길입니다. 누르면 프롬프트가 입력창에 채워진
    채로 열리므로, 읽어보고 보내기만 하면 됩니다.
    """
    st.markdown(
        ui.render_section_head("3대 분석", "어디서 돌릴지 고르십시오",
                               len(analysis_store.KINDS)),
        unsafe_allow_html=True,
    )

    if cli.available:
        cols = st.columns(len(analysis_store.KINDS))
        for col, (kind, label, desc) in zip(cols, analysis_store.KINDS):
            with col:
                if st.button(f"▶ {label}", key=f"kr_run_{code}_{kind}",
                             help=f"{desc} — 이 컴퓨터에서 바로 실행",
                             use_container_width=True):
                    runner.start_job(
                        ANALYSIS_PATH, BASE_DIR, code, name, kind,
                        max_turns=st.session_state.get(
                            "max_turns", runner.DEFAULT_MAX_TURNS),
                        permission_mode=st.session_state.get(
                            "permission_mode", runner.DEFAULT_PERMISSION_MODE),
                        skill_commands=st.session_state.get("skill_commands"),
                    )
                    st.rerun()
        st.caption(f"이 컴퓨터에서 바로 실행합니다 ({cli.summary}). "
                   "결과는 `analysis/` 폴더에 쌓이고 '공시 분석' 탭에서 읽힙니다.")
    else:
        st.caption(
            "**이 환경에는 `claude` 실행 파일이 없습니다** — 느린 게 아니라 "
            "아예 없습니다. 대신 아래 링크를 누르면 Claude 앱(또는 웹)이 "
            "**프롬프트가 채워진 채로** 열립니다. 휴대폰에서도 됩니다."
        )

    st.markdown(ui.render_skill_links(code, name), unsafe_allow_html=True)

    with st.expander("직접 붙여넣을 명령", expanded=False):
        st.code("\n".join(analysis_store.skill_command(k, code, name)
                          for k, _l, _d in analysis_store.KINDS),
                language="text")
        st.caption(
            "Claude 앱·웹 어디든 붙여넣으면 됩니다. 이 프로젝트에 스킬이 "
            "등록돼 있어야 슬래시 명령이 동작합니다."
        )


# ──────────────────────────────────────────────────────────────────────────────
# 뉴스 · 공시 · 지표
# ──────────────────────────────────────────────────────────────────────────────

def _chart_link(ticker: str, market: str) -> tuple[str, str]:
    """바깥 차트로 가는 주소 — (주소, 이름)."""
    import urllib.parse as _up

    if market == "kr":
        return (f"https://m.stock.naver.com/domestic/stock/{_up.quote(ticker)}/total",
                "네이버 증권")
    return f"https://finance.yahoo.com/quote/{_up.quote(ticker)}/chart", "야후 파이낸스"


def _render_kchart_block(chosen, held, market: str, use_demo: bool, slot: str = "") -> None:
    """표 아래의 차트 한 장 — 종목과 기간을 고릅니다.

    표의 판정과 **같은 함수**로 계산한 선을 그립니다 (chart_signals.chart_series).
    종목을 바꿀 때만 그 종목의 봉을 한 번 받습니다.
    """
    rows = [r for r in chosen if r.ok][:60]
    if not rows:
        return
    st.markdown(
        ui.render_section_head("차트", "캔들 · 이동평균 · 일목 구름 · 볼린저 + 지표 패널",
                               None),
        unsafe_allow_html=True)
    by = {r.ticker: r for r in rows}
    order = [r.ticker for r in rows]
    # 내 종목이 목록에 있으면 그것부터 보여 줍니다
    first = next((t for t in order if t in held), order[0])
    c1, c2 = st.columns([3, 2])
    with c1:
        pick = st.selectbox(
            "차트 볼 종목", order, index=order.index(first),
            key=f"kchart_pick_{market}{slot}",
            format_func=lambda t: (("★ " if t in held else "") + f"{by[t].name} · {t}"
                                   if t in by else t))
    with c2:
        bars = st.radio("기간 (봉)", list(chart_signals.CHART_BARS), index=1,
                        horizontal=True, key=f"kchart_bars_{market}{slot}")
    if pick not in by:
        pick = first
    if bars not in chart_signals.CHART_BARS:
        bars = chart_signals.CHART_BARS[1]
    try:
        ohlc, err = load_chart_bars(market, pick, use_demo)
    except Exception as exc:  # noqa: BLE001 - 차트가 표를 무너뜨리지 않게
        ohlc, err = {}, f"{type(exc).__name__}"
    if not ohlc:
        st.markdown(ui.render_notice(
            f"<b>{_esc_plain(by[pick].name)} 일봉을 받지 못했습니다.</b> "
            f"{_esc_plain(err)}"), unsafe_allow_html=True)
        return
    series = chart_signals.chart_series(pick, by[pick].name, ohlc, int(bars))
    link, link_name = _chart_link(pick, market)
    st.markdown(ui.render_kchart(series, link=link, link_label=link_name),
                unsafe_allow_html=True)
    st.markdown(ui.render_footnote(
        "선은 위 표의 판정과 같은 계산입니다 — 점선은 기준선(CCI ±100 · 스토캐스틱 "
        f"{chart_signals.STOCH_OVERSOLD:g}/{chart_signals.STOCH_OVERBOUGHT:g} · −DI 30/10). "
        "이 종목의 봉은 방금 따로 받아서, 표(최대 5분 전)와 마지막 봉 값이 조금 다를 수 "
        "있습니다. 차트 위의 상태 이름은 이 봉으로 다시 낸 것입니다."),
        unsafe_allow_html=True)


def _merge_chart_file(rows: list, use_demo: bool, market: str = "kr"
                      ) -> tuple[list, set, set, str]:
    """차트 조건 — 화면이 지금 받은 줄 + 수집기 파일(chart_{market}.json)의 나머지 종목.

    (합친 줄, 반도체 코드, 파일에서 온 코드, 안내 글). 2026-11-13 '한국 350종목 전수',
    같은 날 미국(약 516종목)도. 화면이 직접 받는 목록(한국 약 50 · 미국 약 70)은 장중 5분마다 다시 계산되는 값을 그대로 쓰고,
    나머지는 수집기(하루 두 번)가 계산한 값입니다. 파일이 없거나 깨졌으면 지금
    목록만 보여 줍니다 — 화면은 깨지지 않습니다.
    """
    if use_demo:
        return rows, set(), set(), ""
    try:
        payload = load_universe(f"chart_{market}", use_demo) or {}
    except Exception as exc:  # noqa: BLE001
        return rows, set(), set(), (f"전수 파일(chart_{market}.json)을 읽지 못해 지금 목록 "
                                    f"{len(rows)}종목만 봅니다 — {type(exc).__name__}")
    items = payload.get("rows") if isinstance(payload.get("rows"), list) else []
    if not items:
        return rows, set(), set(), (f"전수 파일(chart_{market}.json)이 아직 없어 지금 목록 "
                                    f"{len(rows)}종목만 봅니다.")
    live = {r.ticker for r in rows}
    extra = []
    for d in items:
        r = chart_signals.row_from_dict(d)
        if r is not None and r.ticker not in live:
            extra.append(r)
    semi_info = payload.get("semi") if isinstance(payload.get("semi"), dict) else {}
    semis = {str(d.get("ticker")) for d in items if isinstance(d, dict) and d.get("s")}
    made = payload.get("made")
    when = (dt.datetime.fromtimestamp(float(made), KST).strftime("%m/%d %H:%M")
            if made else "시각 모름")
    n_ok = sum(1 for r in extra if r.ok)
    src = semi_info.get("src") or ""
    basis = "네이버 업종" if market == "kr" else "위키백과 GICS 세부 업종"
    if src in ("naver", "web"):
        semi_txt = (f"반도체 {len(semis)}종목은 {basis} "
                    f"'{_esc_plain(semi_info.get('name') or '')}' 기준으로 맨 위에 둡니다.")
    elif src == "prev" and semis:
        semi_txt = (f"반도체 {len(semis)}종목 — 이번 수집에서 {basis}을 받지 못해 "
                    "지난 분류를 다시 썼습니다.")
    else:
        semi_txt = "반도체 분류를 받지 못해 순서에 반영하지 않았습니다."
    feed = "네이버 일봉(못 받은 종목은 야후)" if market == "kr" else "야후 일봉"
    note = (f"<b>{when} 수집기 기준</b> · {feed} — 지금 목록 "
            f"{len(rows)}종목은 화면이 직접 계산하고, 나머지 {len(extra)}종목"
            f"(계산 {n_ok})은 수집기가 하루 두 번(06:30 · 15:50) 계산한 값입니다. {semi_txt}")
    return rows + extra, semis, {r.ticker for r in extra}, note


def _chart_quality_rows(market: str, use_demo: bool) -> dict | None:
    """품질 통과 종목의 깔때기 줄 {티커(차트 표기): {f, p, c}} — 못 읽으면 None.

    깔때기 파일(funnel_{market}.json)의 줄 = 품질 통과 종목. 가격 판정(p)과
    선행 EPS(f)를 '오늘 볼 종목' 의 근거 줄에 씁니다. 티커는 한국 코드 · 미국 야후
    심볼(BRK-B)로 맞춥니다.
    """
    try:
        f = load_universe(f"funnel_{market}", use_demo) or {}
    except Exception:  # noqa: BLE001
        return None
    rows = f.get("rows") if isinstance(f.get("rows"), list) else None
    if not rows:
        return None
    out = {str(r.get("t", "")).replace(".", "-"): r for r in rows if isinstance(r, dict)}
    # 깔때기 파일의 줄은 '미리 계산해 두는' 6개 기준 이상이라 화면의 품질 통과보다
    # 넓습니다 (2026-11-13 실측: 미국 189 · 한국 55 vs 깔때기 130 · 23). 깔때기 화면과
    # 같은 규칙(buffett.quality_pass)으로 줄입니다. 심사 묶음을 못 읽으면 줄 전부를 씁니다.
    try:
        src = (_universe_or_none("us", use_demo).get("screens") if market == "us"
               else f.get("screens"))
        if src:
            keep = funnel.quality_tickers(src, market)
            out = {t: r for t, r in out.items() if t in keep}
    except Exception:  # noqa: BLE001 - 못 줄이면 예전처럼
        pass
    return out


_PRICE_WORD = {"light": "가격 부담 낮음", "edge": "가격 경계", "heavy": "가격 부담 높음",
               "na": "가격 판정 안 함"}
_ENTRY_NAME = {"cci": "CCI", "stoch": "스토캐스틱", "bb": "볼린저"}


def _pick_item(row, frow: dict | None, semis: set, new: set, market: str = "kr",
               spark=None) -> dict:
    """오늘 볼 종목 카드 한 장의 재료 — 전부 수집기 파일에 있는 값입니다."""
    import funnel  # noqa: PLC0415

    entered = {k for k in chart_signals.SIDED if row.states.get(k) == chart_signals.ENTRY}
    names = [_ENTRY_NAME.get(k, k) for k in chart_signals.SIDED if k in entered]
    facts = [" · ".join(names) + " 과매도 진입" if names else "과매도 진입"]
    state = funnel.price_state((frow or {}).get("p")) if frow else ""
    f = (frow or {}).get("f") or {}
    if frow:
        facts.append(_PRICE_WORD.get(state, ""))
        facts.append(funnel.eps_chip(frow.get("f")))
    tags = (["새로"] if row.ticker in new else []) + (["반도체"] if row.ticker in semis else [])
    # 가격 부담 높음은 목록에서 빼지 않고 표시만 합니다 (2026-11-13 사용자) — 얼마나
    # 높은지(요구 − 과거 성장률, %p)를 같이 적습니다.
    word = _PRICE_WORD.get(state, "") if frow else ""
    if state == "heavy":
        gp = funnel.price_gap((frow or {}).get("p"))
        if gp is not None:
            word += f" +{gp * 100:,.1f}%p"
    px = row.price
    price_txt = ("" if px is None else
                 (f"{px:,.0f}원" if market == "kr" else f"${px:,.2f}"))
    gap = ((px / row.ma20 - 1) * 100 if (px and row.ma20) else None)
    return {"name": row.name, "ticker": row.ticker, "tags": tags, "facts": facts,
            "price_txt": price_txt, "gap20": gap,
            "price_state": state, "price_word": word,
            "eps_c90": f.get("c90"), "eps_warn": funnel.eps_down(f),
            "cci": row.cci, "stoch_k": row.stoch_k,
            "entered": entered, "vol_ratio": row.vol_ratio,
            "cci_lo": chart_signals.CCI_OVERSOLD, "stoch_lo": chart_signals.STOCH_OVERSOLD,
            "spark": spark or []}


def _render_today_picks(market: str, use_demo: bool, held: set) -> int:
    """오늘 볼 종목 — 품질 통과 ∩ 과매도 진입, 내 종목 제외. 수집기 파일 기준.

    2026-11-13 사용자: "종목이 너무 많아서 다 보는 건 불가능" → 추천안(첫 화면을
    교집합으로 + 지난 수집 대비 '새로' 표시) 선택, "보유종목 탭이랑은 나눠줘".
    09:23 폰 확인: "표가 무슨 뜻인지 모르겠다 · 너무 길다 · 수집 시각이 안 보인다"
    → 지표 표 대신 종목당 두 줄(이름 / 왜 여기 있는지), 수집 시각은 제목 바로 아래.
    파일 두 개(chart · funnel)만 읽습니다 — 일봉을 새로 받지 않습니다.
    돌려주는 것: 파일의 종목 수 (전체 목록 스위치 글에 씀, 못 읽으면 0).
    """
    if use_demo:
        st.markdown(ui.render_section_head("오늘 볼 종목", "데모에는 수집기 파일이 없습니다",
                                           None), unsafe_allow_html=True)
        return 0
    try:
        payload = load_universe(f"chart_{market}", use_demo) or {}
        why = "아직 없음"
    except Exception as exc:  # noqa: BLE001
        payload, why = {}, type(exc).__name__
    items = payload.get("rows") if isinstance(payload.get("rows"), list) else []
    made = payload.get("made")
    when = (dt.datetime.fromtimestamp(float(made), KST).strftime("%m/%d %H:%M") + " 수집"
            if made else "수집 시각 모름")
    st.markdown(ui.render_section_head(
        "오늘 볼 종목", f"{when} · 재무 품질은 좋은데 최근 며칠 새 크게 내린 종목", None),
        unsafe_allow_html=True)
    if not items:
        st.markdown(ui.render_notice(
            f"전수 파일(chart_{market}.json)을 읽지 못했습니다 ({why}). 아래 '전체 목록' 은 "
            "볼 수 있습니다."), unsafe_allow_html=True)
        return 0
    quality = _chart_quality_rows(market, use_demo)
    if quality is None:
        st.markdown(ui.render_notice(
            f"품질 판정 파일(funnel_{market}.json)을 읽지 못해 오늘 볼 종목을 고르지 "
            "못했습니다. 아래 '전체 목록' 은 볼 수 있습니다."), unsafe_allow_html=True)
        return len(items)
    rows = [r for r in (chart_signals.row_from_dict(d) for d in items) if r is not None]
    semis = {str(d.get("ticker")) for d in items if isinstance(d, dict) and d.get("s")}
    new = {str(d.get("ticker")) for d in items if isinstance(d, dict) and d.get("new")}
    every = chart_signals.today_picks(rows, set(quality), set(), semis, new)
    # 가격 부담 높음 · 선행 EPS −5% 이하는 빼지 않고 **뒤로** (2026-11-13) — 통합 후보의
    # 관문과 같은 두 조건입니다. 그 안의 순서는 원래대로.
    def _warn(r):
        fr = quality.get(r.ticker) or {}
        return funnel.price_state(fr.get("p")) == "heavy" or funnel.eps_down(fr.get("f"))
    every = [r for r in every if not _warn(r)] + [r for r in every if _warn(r)]
    picks = [r for r in every if r.ticker not in held]
    mine = len(every) - len(picks)
    src = "네이버 일봉" if market == "kr" else "야후 일봉"
    st.markdown(ui.render_notice(
        f"<b>{len(picks)}종목</b> — 재무 품질 통과 {len(quality)}종목 가운데 최근 3거래일 안에 "
        f"CCI 나 스토캐스틱이 과매도 기준선 아래로 내려간 종목 ({src})."
        + (f" 내 종목 {mine}개는 '내 종목' 탭에." if mine else "")
        + " 가격 부담 높음 · 선행 EPS 하향(−5% 이하)은 빼지 않고 뒤에 둡니다."
        + " 공시를 읽어볼 순서이지 매수 신호가 아닙니다."), unsafe_allow_html=True)
    # 수집 시각에 그 시장이 열려 있었으면 마지막 봉은 장중 값입니다 (수집은 예약보다
    # 늦게 돌거나 손으로 돌릴 수 있습니다) — 그렇다고 적습니다.
    try:
        kind, _n = calendar_events.bar_note(
            str(payload.get("bar") or ""), market,
            dt.datetime.fromtimestamp(float(made), KST) if made else None)
    except Exception:  # noqa: BLE001
        kind = ""
    if made and kind == "live":
        st.markdown(ui.render_notice(
            "<b>장중에 수집한 값입니다</b> — 마지막 봉이 종가가 아니라서 목록이 다음 "
            "수집에서 바뀔 수 있습니다."), unsafe_allow_html=True)
    if not picks:
        st.markdown(ui.render_notice(
            "오늘은 해당 종목이 없습니다 — 그것도 답입니다."), unsafe_allow_html=True)
        return len(items)
    shown = picks[:TODAY_PICKS_MAX]
    # 3개월 선 — 수집기가 과매도 진입 종목에만 최근 60봉 종가(sp)를 싣습니다
    sparks = {str(d.get("ticker")): d.get("sp") for d in items
              if isinstance(d, dict) and d.get("sp")}
    st.markdown(ui.render_pick_cards([
        _pick_item(r, quality.get(r.ticker), semis, new, market, sparks.get(r.ticker))
        for r in shown]), unsafe_allow_html=True)
    if len(picks) > len(shown):
        st.markdown(ui.render_notice(
            f"앞 {len(shown)}종목만 보입니다. 나머지 {len(picks) - len(shown)}종목은 아래 "
            "'전체 목록' 에서."), unsafe_allow_html=True)
    if st.toggle("이 종목들 차트 보기", value=False, key=f"chart_today_k_{market}"):
        _render_kchart_block(shown, set(), market, use_demo, slot="_today")
    return len(items)


#: '오늘 볼 종목' 에 보이는 최대 수 (성공 기준: 첫 화면 10종목 이하)
TODAY_PICKS_MAX = 10


def render_chart_tab(use_demo: bool, *, market: str = "kr", today: bool = True) -> None:
    """차트 조건 — 일목 양운 · CCI · MACD · 스토캐스틱 슬로우 · −DI (일봉).

    2026-11-13 구성: 첫 화면은 **오늘 볼 종목**(품질 통과 ∩ 과매도 진입, 내 종목
    제외) 10종목 이하. 수백 종목의 전체 목록과 조건 고르기는 '전체 목록' 스위치를
    켜야 그립니다. 보유 · 관심 종목의 차트 상태는 '내 종목' 탭으로 옮겼습니다.

    지표마다 **지금 상태**(과매도 진입 · 구간 · 탈출 시도 · 탈출, 과매수
    근접 …)를 이름으로 보여주고, 한 점수로 합치지 않습니다.
    """
    conds = chart_signals.CONDITIONS
    held = {i.symbol for i in config.SECTION_WATCHLIST.instruments
            if config.in_market(i, market)}
    # 탭 이름이 이미 '차트 조건' 이라 맨 위 제목은 두지 않습니다 (폰에서 한 줄이라도 짧게)
    if today:
        n_file = _render_today_picks(market, use_demo, held)

        # 전체 목록은 켤 때만 — 지금 목록(약 50종목)의 일봉 계산도 이때 합니다.
        # 첫 화면이 그 계산을 기다리던 것이 '조금 느리게 열림'(11/13 09:23)의 원인.
        show_all = st.toggle("전체 목록 보기 · 조건으로 고르기"
                             + (f" ({n_file}종목)" if n_file else ""), value=False,
                             key=f"chart_all_{market}")
        if not show_all:
            return
    # today=False — 한국 '차트·거래' 탭(11/13): '오늘 뭘 볼까' 는 찾기 › 후보 한 곳에서만
    # 답하고, 여기서는 사용자가 고른 '차트 조건' 이므로 전체 목록을 바로 그립니다.
    live_rows = load_chart_rows(market, use_demo)
    rows, semis, from_file, file_note = live_rows, set(), set(), ""
    if market in ("kr", "us"):
        rows, semis, from_file, file_note = _merge_chart_file(list(live_rows), use_demo, market)
    ok_rows = [r for r in rows if r.ok]
    st.markdown(
        ui.render_footnote(
            "<b>읽어볼 목록이지 매매 신호가 아닙니다.</b> 지표는 지난 가격을 "
            "다시 정리한 값이고 방향을 말해주지 않습니다. 장중에는 오늘 "
            "봉이 완성되지 않아 값과 거래량 배수가 마감 때와 다릅니다."),
        unsafe_allow_html=True,
    )
    # 장중이라고 무조건 '잠정' 이라 적지 않습니다 — 받은 일봉의 마지막 봉이
    # 정말 오늘 것인지 날짜로 확인합니다 (출처가 장중 봉을 안 줄 수 있음).
    if not use_demo:
        # 장중 봉 판정은 화면이 직접 받은 줄로만 합니다 (파일 줄은 수집 시각의 봉)
        kind, note = calendar_events.bar_note(chart_signals.last_bar(live_rows), market)
        if kind == "live":
            age = load_chart_rows.age(market, use_demo)
            when = ("" if age is None else
                    f" {dt.datetime.fromtimestamp(time.time() - age, KST):%H:%M} 기준 · ")
            note += (f" ({when}{config.CHART_TTL_OPEN_SEC // 60}분마다 다시 "
                     "계산합니다.)")
        if note:
            st.markdown(ui.render_notice(note), unsafe_allow_html=True)
    st.markdown(ui.render_chart_counts(
        chart_signals.counts(rows), len(ok_rows), len(rows), conds),
        unsafe_allow_html=True)
    if file_note:
        st.markdown(ui.render_footnote(file_note), unsafe_allow_html=True)

    names = {k: n for k, n, _r in conds}
    keys = list(names)
    picked: list = []
    pills = getattr(st, "pills", None)
    if pills is not None:
        try:
            picked = pills("모두 해당해야 하는 조건", keys,
                           selection_mode="multi", key=f"chart_req_{market}",
                           format_func=lambda k: names[k]) or []
        except Exception:  # noqa: BLE001
            pills = None
    if pills is None:
        picked = st.multiselect("모두 해당해야 하는 조건", keys,
                                key=f"chart_req_m_{market}",
                                format_func=lambda k: names[k])
    required = tuple(k for k in keys if k in picked)

    side_names = dict(chart_signals.SIDES)
    side = st.radio("쪽", list(side_names), horizontal=True,
                    key=f"chart_side_{market}",
                    format_func=lambda k: side_names[k],
                    help="CCI · 스토캐스틱 · 볼린저 %B 로 가릅니다 (표의 '쪽' 칸). "
                         "MACD 는 방향 지표라 쪽을 가르는 데 쓰지 않습니다.")
    if side not in side_names:
        side = ""

    # 내 종목(보유·관심)만 보는 스위치와 ★ 표시는 '내 종목' 탭으로 옮겼습니다 (11/13).
    only_semi = (st.toggle(f"반도체만 ({len(semis)})", value=False,
                           key=f"chart_semi_{market}") if semis else False)

    # 쪽이 어떻게 갈렸는지 — 고르기 전에 숫자로 보여 줍니다. 건수는 설명 문구를
    # 꺼도(기본) 보여야 해서 legend 로, 기준은 접어 둡니다.
    tally = {"os": 0, "ob": 0, "mixed": 0, "": 0}
    for r in ok_rows:
        tally[r.side] = tally.get(r.side, 0) + 1
    st.markdown(ui.render_legend(
        f"<b>쪽 분류</b> — 과매도 <b>{tally['os']}</b> · 과매수 <b>{tally['ob']}</b> · "
        f"엇갈림 {tally['mixed']} · 어느 쪽도 아님 {tally['']} "
        f"(계산된 {len(ok_rows)}종목 · CCI · 스토캐스틱 · 볼린저 %B 기준)"),
        unsafe_allow_html=True)
    with st.expander("과매도 · 과매수를 가르는 기준", expanded=False):
        st.markdown(ui.render_criteria_table(
            [{"short": f"CCI({chart_signals.CCI_WINDOW})",
              "rule": f"과매도 {chart_signals.CCI_OVERSOLD:g} 이하 · 과매수 "
                      f"+{chart_signals.CCI_OVERBOUGHT:g} 이상 · 가운데 선 "
                      f"{chart_signals.CCI_MID:g} · 근접 {chart_signals.CCI_NEAR_LOW:g} / "
                      f"+{chart_signals.CCI_NEAR:g}"},
             {"short": "스토캐스틱 %K",
              "rule": f"과매도 {chart_signals.STOCH_OVERSOLD:g} 이하 · 과매수 "
                      f"{chart_signals.STOCH_OVERBOUGHT:g} 이상 · 가운데 선 "
                      f"{chart_signals.STOCH_MID:g} · 근접 {chart_signals.STOCH_NEAR_LOW:g} / "
                      f"{chart_signals.STOCH_NEAR:g}"},
             {"short": "볼린저 %B",
              "rule": f"하단 근접 {chart_signals.BB_NEAR:g} 이하 · 이탈 0 미만 / 상단 근접 "
                      f"{1 - chart_signals.BB_NEAR:g} 이상 · 돌파 1 초과"},
             {"short": "상태 이름",
              "rule": "근접(기준선 가까이에서 그쪽으로 가는 중) → 진입(최근 3봉 안에 "
                      "기준선을 넘음) → 구간 → 탈출 시도(구간 안에서 전일보다 돌아섬) → "
                      "탈출(최근 3봉 안에 기준선을 나왔고 아직 가운데 선 전). 과매수 쪽은 "
                      "'이탈'"},
             {"short": "종목의 쪽",
              "rule": "세 지표 중 하나라도 그쪽 상태이고 반대쪽이 없으면 그쪽 (표의 n/3 은 "
                      "그쪽 지표 수). 둘 다 있으면 엇갈림. 근거가 '탈출'뿐인데 CCI 나 %K 가 "
                      "이미 가운데 선을 넘었으면 그쪽으로 치지 않음"},
             {"short": "MACD",
              "rule": "쪽을 가르는 데 쓰지 않음 — 방향 지표라 과매도·과매수 기준선이 없음. "
                      "'좁혀짐' = MACD 선과 시그널선의 차이가 전일보다 줄어듦"}],
            intro="기준선 숫자는 <code>chart_signals.py</code> 맨 위에서 바꿉니다."),
            unsafe_allow_html=True)

    chosen = chart_signals.select(rows, required, side)
    if only_semi:
        chosen = [r for r in chosen if r.ticker in semis]
    elif semis:
        # 반도체를 맨 위로 — 같은 묶음 안의 순서(해당 수 · 쪽 지표 수 · CCI)는 그대로
        chosen = sorted(chosen, key=lambda r: r.ticker not in semis)
    label = (" + ".join(names[k] for k in required)
             if required else "조건을 고르지 않음 — 해당 수 많은 순")
    if side:
        label += f" · {side_names[side]}"
    if only_semi:
        label += " · 반도체만"
    elif semis:
        label += " · 반도체 먼저"
    if len(chosen) > 30:
        label += " · 표는 앞 30종목"
    st.markdown(ui.render_notice(
        f"<b>{len(chosen)}종목</b> · {label}"), unsafe_allow_html=True)

    if not chosen:
        st.markdown(ui.render_notice(
            "<b>이 조합에 모두 해당하는 종목이 없습니다.</b> 조건을 하나 "
            "빼거나 '쪽' 을 전체로 바꿔 보십시오. 위 칸의 숫자가 조건별 "
            "해당 종목 수입니다."
            if ok_rows else
            "<b>일봉을 받은 종목이 없습니다.</b> 설정 → 진단의 "
            "'국내 데이터 출처 확인' 으로 연결을 확인하십시오."),
            unsafe_allow_html=True)
    else:
        st.markdown(ui.render_chart_table(chosen, semi=semis), unsafe_allow_html=True)
        _render_kchart_block(chosen, set(), market, use_demo)
        for idx, row in enumerate(chosen[:12]):
            with st.expander(f"{row.name} · {row.ticker} · {row.met}/{len(keys)}",
                             expanded=False):
                st.markdown(ui.render_chart_detail(row, conds),
                            unsafe_allow_html=True)

    failed = {r.ticker: r.error for r in rows if r.error}
    if failed:
        with st.expander(f"계산하지 못한 종목 {len(failed)}개 — 이유"):
            st.markdown(ui.render_notice("<br>".join(
                f"<code>{t}</code> {e}" for t, e in list(failed.items())[:60])),
                unsafe_allow_html=True)


def _calendar_events(data, use_demo: bool, days: int = 45, soft: bool = False):
    """(사건 목록, 경고, 오늘). 요약과 일정 탭이 같이 씁니다.

    soft=True (요약): 미국 지표 발표일을 기다리지 않습니다 — 표로 가진 일정
    (통화정책·만기·휴장)은 바로 나오고 발표일은 받는 대로 붙습니다."""
    today = dt.datetime.now(KST).date()
    if soft and not use_demo:
        payload, err = _soft(load_release_dates, use_demo, fred.key_fingerprint(),
                             default=(None, ""))
    else:
        payload, err = load_release_dates(use_demo, fred.key_fingerprint())
    watch = [i for i in config.SECTION_WATCHLIST.instruments if i.source == "yahoo"]
    events, warns = calendar_events.build(
        today, days, fred_payload=payload, quotes=(data or {}).get("yahoo", {}),
        instruments=watch)
    if err:
        warns = [f"미국 지표 발표일을 받지 못했습니다 — {err}"] + warns
    return events, warns, today


def render_calendar_tab(data, use_demo: bool, *, market: str = "kr") -> None:
    """주요 일정 — 통화정책 · 지표 발표 · 만기 · 휴장 · 실적, 앞으로 45일.

    두 시장을 함께 보여주고, 고르지 않은 시장의 일정은 흐리게 둡니다.
    미국 일정이 한국 시장을 움직이고 그 반대도 있어서, 빼면 놓칩니다.
    """
    events, warns, today = _calendar_events(data, use_demo)
    # 배당락일(발표·추정)을 같은 달력에 넣습니다. 실패해도 나머지 일정은 그립니다.
    try:
        div_views = _dividend_views(data, use_demo, today)
    except Exception as exc:  # noqa: BLE001
        div_views = []
        warns = warns + [f"배당 정보를 받지 못했습니다 — {type(exc).__name__}"]
    if div_views:
        events = sorted(
            events + dividends.calendar_events(
                div_views, today, today + dt.timedelta(days=45)),
            key=lambda e: (e.date, -e.importance, e.market))
    st.markdown(
        ui.render_section_head(
            "주요 일정", "앞으로 45일 · 고른 시장은 칩을 진하게", len(events)),
        unsafe_allow_html=True,
    )
    only = st.toggle(f"{config.MARKETS.get(market, '')} 시장만", value=False,
                     key=f"cal_only_{market}")
    shown = [e for e in events if e.market == market] if only else events
    st.markdown(ui.render_calendar(shown, today, market=market),
                unsafe_allow_html=True)
    for w in warns:
        st.markdown(ui.render_notice(w), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "<b>출처:</b> FOMC 연준 공식 일정 (2027년은 잠정) · 금통위 한국은행 의결 "
            "일정 · 휴장일 거래소 공지 · 미국 지표 발표일 FRED · 만기일은 규칙"
            "(한국 매월 둘째 목요일, 미국 셋째 금요일)으로 계산하고 휴장이면 앞 "
            "거래일로 당깁니다 · 실적일은 야후 예정일이라 바뀔 수 있습니다 · "
            "배당락일은 야후 발표일이 있으면 그것, 없으면 직전 배당 간격으로 "
            "<b>추정</b>합니다. 한국 경제지표 발표일과 국내 종목 실적일은 "
            "아직 없습니다."),
        unsafe_allow_html=True,
    )
    if div_views:
        st.markdown(ui.render_section_head(
            "배당 일정", "관심·보유 종목 — 다음 배당락일 · 최근 12개월 배당",
            sum(1 for v in div_views if v.count)), unsafe_allow_html=True)
        st.markdown(ui.render_dividend_table(div_views, today, market=market),
                    unsafe_allow_html=True)


def _render_daily_briefs(use_demo: bool, market: str) -> None:
    """전일 장 브리핑 — 고른 시장이 먼저, 다른 시장이 그다음.

    두 시장을 다 보여주는 이유: 한국 종목을 보는 날에도 간밤 미국장은
    배경이고, 미국 종목을 보는 날에도 한국장(반도체)은 같은 업종의 다른
    시간대입니다. 실패해도 요약의 나머지는 그려야 하므로 통째로 감쌉니다.
    """
    try:
        order = [market] + [m for m in config.DAILY_BRIEF if m != market]
        if use_demo:
            heads = load_close_headlines(use_demo)
            reports = load_research("market", use_demo)[0]
            briefs = {m: load_daily_brief(m, use_demo) for m in order}
        else:
            # 기다리지 않습니다 — 기사·리포트는 없으면 빈 채로, 브리핑은
            # 아직 못 받은 시장만 '받는 중' 으로 둡니다.
            heads = _soft(load_close_headlines, use_demo, default={})
            reports = _soft(load_research, "market", use_demo, default=([], ""))[0]
            briefs = {m: _soft(load_daily_brief, m, use_demo, default=None)
                      for m in order}
        st.markdown(
            ui.render_section_head(
                "전일 장 마감 숫자", "마지막으로 마감한 거래일 — 일봉에서 뽑은 숫자만, 해석 없이",
                None),
            unsafe_allow_html=True,
        )
        for m in order:
            brief = briefs.get(m)
            if brief is None:
                st.markdown(ui.render_notice(
                    f"<b>{config.MARKETS.get(m, m)} 전일 장 숫자를 받는 중입니다.</b> "
                    "받으면 자동으로 채워집니다."), unsafe_allow_html=True)
                continue
            key = config.DAILY_BRIEF[m]["news"][0]
            st.markdown(
                ui.render_daily_brief(
                    brief, heads.get(key) or (),
                    reports if m == "kr" else ()),
                unsafe_allow_html=True,
            )
        st.markdown(
            ui.render_footnote(
                "<b>'왜' 는 적지 않습니다.</b> 숫자만으로는 이유를 알 수 없어서, "
                "움직임만 적고 이유는 마감 기사와 증권사 시황 리포트 링크로 "
                "넘깁니다. 장중에는 오늘 봉을 빼고 그 전 거래일을 보여줍니다."),
            unsafe_allow_html=True,
        )
    except Exception as exc:  # noqa: BLE001
        st.markdown(ui.render_notice(
            f"<b>전일 장 마감 숫자를 그리지 못했습니다.</b> {type(exc).__name__}"),
            unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────────────────────────
# 수급 · 배당 · 실적 서프라이즈 (2026-11-11)
# ──────────────────────────────────────────────────────────────────────────────

def _kr_held_codes(use_demo: bool) -> set[str]:
    """실제 보유(PORTFOLIO) 국내 종목만."""
    try:
        positions, _bad, _src = portfolio.load(use_demo)
    except Exception:  # noqa: BLE001
        return set()
    return {p.symbol for p in positions if p.market == "kr"}


def _us_held_symbols(use_demo: bool) -> set[str]:
    try:
        positions, _bad, _src = portfolio.load(use_demo)
    except Exception:  # noqa: BLE001
        return set()
    return {p.symbol for p in positions if p.market == "us"}


def _kr_name_map() -> dict[str, str]:
    names: dict[str, str] = {}
    try:
        for code, name in config.chart_candidates("kr"):
            names.setdefault(code, name)
    except Exception:  # noqa: BLE001
        pass
    for section in config.SECTIONS:
        for inst in section.instruments:
            if inst.source == "naver" and inst.symbol.isdigit():
                names[inst.symbol] = inst.name
    return names


def _reference_only(inst, held: set[str] | None = None) -> bool:
    """괴리율 계산용 기준 가격으로만 들어 있는 국내 본주인가 (관심도 보유도 아님).

    SECTION_LOCAL 에는 ADR · GDS 와 견줄 국내 본주(삼성전자우 등)가 있습니다(현대차는 12/09 뺌).
    이 종목들은 **괴리율 탭의 기준 가격**이지 내 종목이 아닙니다.
    2026-11-17 사용자: "내 종목에 현대차랑 삼성전자우 있는 거 수정 요망".
    """
    watch = {i.symbol for i in config.SECTION_WATCHLIST.instruments}
    return (inst in config.SECTION_LOCAL.instruments and inst.symbol not in watch
            and inst.symbol not in (held or set()))


def _kr_watch_codes(use_demo: bool) -> list[str]:
    """보유 → 관심 순서, 중복 없이. 국내 본주(괴리율 기준 가격)는 넣지 않습니다
    — 보유했거나 관심종목에 있을 때만 들어갑니다 (_reference_only)."""
    held = _kr_held_codes(use_demo)
    out = list(sorted(held))
    for inst in config.SECTION_WATCHLIST.instruments:
        if inst.source == "naver" and inst.symbol.isdigit():
            out.append(inst.symbol)
    return list(dict.fromkeys(out))


def _pool_map(fn, items, workers: int = 4) -> list:
    items = list(items)
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as pool:
        return list(pool.map(fn, items))


@swr.cached(1_800, stale=6 * 3_600)
def load_kr_flows(codes: tuple[str, ...], use_demo: bool) -> dict:
    """{코드: (일별 수급 최신순, 출처, 실패 사유)}. 30분 캐시.

    네이버 수급은 장 마감 뒤 확정치가 올라옵니다. 장중 숫자는 잠정입니다.
    """
    if use_demo:
        return demo_mod.demo_kr_flows(codes)
    from sources import naver_extra  # noqa: PLC0415
    got = _pool_map(lambda c: naver_extra.fetch_flows(c, 40), codes)
    return dict(zip(codes, got))


@swr.cached(43_200, stale=3 * 86_400)
def load_dividends(symbols: tuple[str, ...], use_demo: bool) -> dict:
    """{야후 심볼: {history, ex_date, pay_date, error}}. 12시간 캐시."""
    if use_demo:
        return demo_mod.demo_dividends(symbols)
    from sources import yahoo_events  # noqa: PLC0415
    return yahoo_events.fetch_many(yahoo_events.fetch_dividends, list(symbols))


@swr.cached(21_600, stale=2 * 86_400)
def load_us_earnings(symbols: tuple[str, ...], use_demo: bool) -> dict:
    """{티커: {rows, error}}. 6시간 캐시."""
    if use_demo:
        return demo_mod.demo_us_earnings(symbols)
    from sources import yahoo_events  # noqa: PLC0415
    return yahoo_events.fetch_many(yahoo_events.fetch_earnings, list(symbols))


@swr.cached(21_600, stale=2 * 86_400)
def load_kr_quarters(codes: tuple[str, ...], use_demo: bool) -> dict:
    """{코드: (분기 목록, 실패 사유)}. 6시간 캐시."""
    if use_demo:
        return demo_mod.demo_kr_quarters(codes)
    from sources import naver_extra  # noqa: PLC0415
    return dict(zip(codes, _pool_map(naver_extra.fetch_quarter, codes)))


def render_supply_tab(use_demo: bool) -> None:
    """한국 — 종목별 외국인·기관 수급 (5일 · 20일)."""
    held = _kr_held_codes(use_demo)
    names = _kr_name_map()
    mine = _kr_watch_codes(use_demo)
    wide = st.toggle(f"심사 대상 전체도 보기 (약 {len(config.chart_candidates('kr'))}종목 — 오래 걸림)",
                     value=False, key="supply_wide")
    codes = list(mine)
    if wide:
        codes += [c for c, _n in config.chart_candidates("kr") if c not in codes]
    raw = load_kr_flows(tuple(codes), use_demo)
    sums = []
    for code in codes:
        rows, src, err = raw.get(code, ([], "", "받지 못함"))
        sums.append(flows.summarize(code, rows, name=names.get(code, code),
                                    source=src, error=err, held=code in held))
    sums.sort(key=flows.rank_key)
    ok = [s for s in sums if not s.error]
    last = max((s.last_date for s in ok), default="")
    st.markdown(
        ui.render_section_head(
            "수급 — 외국인 · 기관",
            (f"{last} 까지 · " if last else "") + "5일 · 20일 누적, 금액은 근사",
            len(ok)),
        unsafe_allow_html=True)
    st.markdown(ui.render_flow_table(sums), unsafe_allow_html=True)
    srcs = sorted({s.source for s in ok if s.source})
    st.markdown(ui.render_footnote(
        "<b>숫자만 셉니다.</b> 순매수는 원인이기도 하고 결과이기도 해서(오르니까 "
        "사는 것일 수도) 방향을 말해주지 않습니다. 금액은 '그날 순매수 주식 수 × "
        "그날 종가' 의 합이라 실제 체결 금액과 다릅니다. 장중에는 잠정치이고 장 "
        "마감 뒤 확정됩니다. 연속 일수는 최근부터 같은 방향이 이어진 날 수 "
        "(+ 순매수 / − 순매도). 출처: " + (_esc_plain(", ".join(srcs)) if srcs else "—")
        + ". <b>공매도·신용잔고는 아직 없습니다</b> — 이 서버에서 닿는 출처를 "
        "확인한 뒤 붙입니다 (설정 → 진단 → '국내 수급·실적 확인')."),
        unsafe_allow_html=True)


def _dividend_targets(use_demo: bool) -> list[tuple[str, str, str, bool]]:
    """(야후 심볼, 이름, 시장, 보유) — 관심 + 보유 (괴리율 기준 가격만인 국내 본주는 뺌)."""
    us_held = _us_held_symbols(use_demo)
    kr_held = _kr_held_codes(use_demo)
    out: dict[str, tuple[str, str, str, bool]] = {}
    for section in (config.SECTION_WATCHLIST, config.SECTION_LOCAL):
        for inst in section.instruments:
            if _reference_only(inst, kr_held):
                continue                       # 괴리율 기준 가격일 뿐인 국내 본주
            if inst.source == "yahoo":
                out[inst.symbol] = (inst.symbol, inst.name, "us",
                                    inst.symbol in us_held)
            elif inst.source == "naver" and inst.symbol.isdigit():
                ysym = inst.fundamental_symbol or f"{inst.symbol}.KS"
                out[ysym] = (ysym, inst.name, "kr", inst.symbol in kr_held)
    names = _kr_name_map()
    for code in kr_held:
        if not any(k.startswith(code + ".") for k in out):
            out[f"{code}.KS"] = (f"{code}.KS", names.get(code, code), "kr", True)
    for sym in us_held:
        out.setdefault(sym, (sym, sym, "us", True))
    return list(out.values())


def _price_for(data, ysym: str) -> float | None:
    code = ysym.split(".")[0]
    for bucket, key in (("yahoo", ysym), ("naver", code)):
        q = ((data or {}).get(bucket) or {}).get(key)
        if q is not None and getattr(q, "price", None):
            return q.price
    return None


def _dividend_views(data, use_demo: bool, today) -> list:
    targets = _dividend_targets(use_demo)
    raw = load_dividends(tuple(t[0] for t in targets), use_demo)
    views = []
    for ysym, name, market, held in targets:
        d = raw.get(ysym) or {}
        views.append(dividends.analyze(
            ysym, name, market, d.get("history") or [], today,
            announced_ex=d.get("ex_date") or "", pay_date=d.get("pay_date") or "",
            price=_price_for(data, ysym), currency="KRW" if market == "kr" else "USD",
            error=d.get("error") or "", held=held))
    return views


def _latest_kr_earnings_filings(use_demo: bool) -> dict:
    """시장 공시 캐시에서 잠정실적 공시만 (기다리지 않음 — 있으면 씀)."""
    try:
        value = load_market_filings.peek(use_demo, dart.key_fingerprint())
    except Exception:  # noqa: BLE001
        value = None
    scan = value[0] if isinstance(value, tuple) and value else None
    out: dict = {}
    for f in getattr(scan, "filings", None) or []:
        if f.kind == "실적" and f.stock_code and f.stock_code not in out:
            out[f.stock_code] = f
    return out


def render_earnings_tab(use_demo: bool, *, market: str = "kr") -> None:
    """실적 서프라이즈 — 발표 실적 vs 발표 전 추정치."""
    today = dt.datetime.now(KST).date()
    if market == "us":
        us_held = _us_held_symbols(use_demo)
        targets = [(i.symbol, i.name) for i in config.SECTION_WATCHLIST.instruments
                   if i.source == "yahoo"]
        targets += [(s, s) for s in sorted(us_held)
                    if s not in {t for t, _n in targets}]
        raw = load_us_earnings(tuple(t for t, _n in targets), use_demo)
        views = [earnings.us_view(sym, name, (raw.get(sym) or {}).get("rows"),
                                  today, error=(raw.get(sym) or {}).get("error", ""),
                                  held=sym in us_held)
                 for sym, name in targets]
        st.markdown(ui.render_section_head(
            "실적 서프라이즈 · 미국", "EPS 추정치 vs 발표치 — 최근 4분기",
            sum(1 for v in views if v.reported)), unsafe_allow_html=True)
        st.markdown(ui.render_us_earnings(views, today), unsafe_allow_html=True)
        return

    held = _kr_held_codes(use_demo)
    names = _kr_name_map()
    # 내 종목(보유 + 관심)만, 순서는 보유 먼저. 국내 본주(SECTION_LOCAL —
    # 현대차 · 삼성전자우)는 괴리율 계산용 기준 가격이라 뺍니다 (11/14 사용자:
    # "나 현대차 없는데 왜 들어가 있지" — _kr_watch_codes 를 쓰던 탓).
    _mine = _kr_my_codes(use_demo)
    codes = [c for c in _kr_watch_codes(use_demo) if c in _mine]
    raw = load_kr_quarters(tuple(codes), use_demo)
    store = earnings.ConsensusStore(os.path.join(swr.DISK_DIR, "consensus.json"))
    filings = _latest_kr_earnings_filings(use_demo)
    views = []
    for code in codes:
        periods, err = raw.get(code, ([], "받지 못함"))
        views.append(earnings.kr_view(
            code, names.get(code, code), periods,
            store=None if use_demo else store, today=today, error=err,
            held=code in held, filing=filings.get(code)))
    if use_demo:
        demo_mod.demo_fill_kr_surprise(views)
    st.markdown(ui.render_section_head(
        "실적 서프라이즈 · 한국", "최근 분기 실적 · 전년 동기 대비 · 다음 분기 컨센서스",
        sum(1 for v in views if v.latest)), unsafe_allow_html=True)
    st.markdown(ui.render_kr_earnings(views), unsafe_allow_html=True)


def render_research_tab(use_demo: bool) -> None:
    """산업 리포트 — 증권사 산업분석 리포트를 업종별로 정리 (제목·링크).

    본문과 요약문은 싣지 않습니다 (증권사 저작물). 제목·증권사·날짜와
    원문 링크만 두고, 요약은 'Claude 에 요약 요청' 링크로 넘깁니다 —
    이 서버에는 문서를 읽고 요약할 AI 가 없습니다.
    """
    reports, err = load_research("industry", use_demo)
    lo, hi = research.date_range(reports)
    span = f"{lo[5:]} ~ {hi[5:]}" if lo else "기간 알 수 없음"
    st.markdown(
        ui.render_section_head(
            "산업 리포트", f"증권사 산업분석 · 네이버 증권 리서치 · {span}",
            len(reports)),
        unsafe_allow_html=True,
    )
    if not reports:
        st.markdown(ui.render_notice(
            "<b>리포트 목록을 받지 못했습니다.</b> "
            f"{err or '사유 없음'} — 설정 → 진단의 '리서치 목록 확인' 을 "
            "누르면 실제 응답이 어떻게 왔는지 나옵니다."),
            unsafe_allow_html=True)
        return
    st.markdown(
        ui.render_footnote(
            "<b>제목과 링크만 싣습니다.</b> 리포트 본문은 증권사의 저작물이라 "
            "옮기지 않고 원문으로 보냅니다. 증권사 리포트는 매수 의견 비중이 "
            "매우 높습니다 — 결론보다 근거가 된 숫자를 보십시오."),
        unsafe_allow_html=True,
    )
    groups = research.by_category(reports)
    st.markdown(
        ui.render_section_head("업종별 보고서 수",
                               "어느 업종에 리포트가 몰리는가", len(groups)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_research_counts(groups), unsafe_allow_html=True)

    cats = ["전체"] + [c for c, _rs in groups]
    counts = {c: len(rs) for c, rs in groups}
    pick = st.selectbox(
        "업종", cats, key="research_cat",
        format_func=lambda c: c if c == "전체" else f"{c} ({counts.get(c, 0)})")
    if pick not in cats:
        pick = "전체"
    shown = reports if pick == "전체" else dict(groups).get(pick, [])
    st.markdown(
        ui.render_section_head(
            "리포트 목록" if pick == "전체" else f"{pick} 리포트",
            "제목을 누르면 원문이 열립니다", len(shown)),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_research_table(shown, show_category=(pick == "전체")),
        unsafe_allow_html=True,
    )
    if pick != "전체" and shown:
        st.markdown(
            ui.render_prompt_links(research.summary_prompt(pick, shown)),
            unsafe_allow_html=True,
        )
        st.markdown(
            ui.render_footnote(
                "링크를 누르면 이 업종 리포트의 제목과 PDF 주소가 채워진 채로 "
                "Claude 가 열립니다. Claude 가 PDF 를 열지 못하면 파일을 내려받아 "
                "첨부하십시오."),
            unsafe_allow_html=True,
        )


def render_semi_research_tab(use_demo: bool) -> None:
    """반도체 리포트 — 묶음 요약 + 리포트별 미리보기 (산업 · 삼성전자 · SK하이닉스).

    2026-11-12 요청. 요약은 세 가지입니다 — (1) 코드가 세는 묶음 요약,
    (2) 리포트별 본문 앞부분, (3) AI 요약 (수집기가 Claude API 로 만들어
    data 브랜치에 올린 것 — report_summary.py). 전문은 싣지 않고 원문·PDF 로
    보냅니다 (semi_research.py 머리말 참고).
    """
    data = load_semi_research(use_demo)
    try:
        summ = load_report_summaries(use_demo)
    except Exception as exc:  # noqa: BLE001 - 요약이 없어도 리포트는 보여 줍니다
        summ = {"items": {}, "made": 0, "note": f"요약 파일을 받지 못했습니다 ({type(exc).__name__})"}
    summaries = summ.get("items") or {}
    industry = list(data.get("industry") or [])
    stocks = data.get("stocks") or {}
    errors = data.get("errors") or {}
    total = len(industry) + sum(len(v) for v in stocks.values())
    st.markdown(
        ui.render_section_head(
            "반도체 리포트", "증권사 산업분석(반도체) · 삼성전자 · SK하이닉스", total),
        unsafe_allow_html=True)
    shown = [r for r in industry + [x for v in stocks.values() for x in v]
             if report_summary.key_of(r) in summaries]
    if shown:
        ai_line = (f"<b>AI 요약</b> 표시가 붙은 카드 {len(shown)}건은 Claude 가 PDF 를 "
                   "읽고 쓴 것입니다 — 숫자는 괄호 안 쪽수로 원문과 맞춰 보십시오 "
                   "(AI 는 숫자를 잘못 옮길 수 있습니다)."
                   + (" 마지막으로 만든 때 "
                      + dt.datetime.fromtimestamp(summ["made"], KST).strftime("%m/%d %H:%M")
                      + "." if summ.get("made") else ""))
    else:
        ai_line = ("<b>AI 요약</b>은 아직 없습니다 — GitHub 저장소 Secrets 에 "
                   "<code>ANTHROPIC_API_KEY</code> 를 넣고 collect 를 돌리면 붙습니다"
                   + (f" ({_esc_plain(summ.get('note'))})" if summ.get("note") else "") + ".")
    st.markdown(ui.render_footnote(
        "맨 위 상자는 코드가 센 <b>묶음 요약</b>(건수 · 증권사 · 자주 나온 말)이고, "
        "카드의 글은 리포트 <b>본문 앞부분</b>입니다. " + ai_line
        + " 전문은 증권사의 저작물이라 싣지 않고 제목(원문)과 PDF 로 보냅니다. "
        "증권사 리포트는 매수 의견 비중이 매우 높습니다 — 결론보다 근거가 된 "
        "숫자를 보십시오."),
        unsafe_allow_html=True)
    if errors:
        st.markdown(ui.render_notice(
            "<b>받지 못한 것:</b> "
            + " / ".join(f"{k} — {v}" for k, v in errors.items())[:300]),
            unsafe_allow_html=True)
    if not total:
        st.markdown(ui.render_notice(
            "<b>리포트를 받지 못했습니다.</b> 설정 → 진단의 '리서치 종목·상세 "
            "확인' 을 누르면 실제 응답이 나옵니다."), unsafe_allow_html=True)
        return

    names = dict(semi_research.STOCKS)
    views = [("industry", f"산업 — 반도체 ({len(industry)})")] + [
        (code, f"{names.get(code, code)} ({len(stocks.get(code) or [])})")
        for code, _n in semi_research.STOCKS]
    labels = dict(views)
    keys = [k for k, _l in views]
    choice = None
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            choice = picker("보기", keys, default=keys[0], key="semi_view",
                            format_func=lambda k: labels[k],
                            label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            choice = None
    if choice is None:
        choice = st.radio("보기", keys, horizontal=True, key="semi_view_r",
                          format_func=lambda k: labels[k],
                          label_visibility="collapsed")
    if choice not in labels:
        choice = keys[0]

    if choice == "industry":
        picked, what = industry, "반도체 산업"
    else:
        picked, what = list(stocks.get(choice) or []), names.get(choice, choice)
    if not picked:
        st.markdown(ui.render_notice(
            f"<b>{what} 리포트가 없습니다.</b>"
            + (f" 산업분석 {data.get('scanned', 0)}건을 훑었지만 반도체 업종이 "
               "없었습니다." if choice == "industry" else "")),
            unsafe_allow_html=True)
        return

    st.markdown(ui.render_digest(semi_research.digest(picked, what),
                                 semi_research.keyword_counts(picked)),
                unsafe_allow_html=True)
    if choice != "industry":
        ops = semi_research.opinion_summary(picked)
        if ops["with_goal"] or ops["opinions"]:
            bits = []
            if ops["opinions"]:
                bits.append("의견 " + " · ".join(f"{k} {n}건" for k, n in ops["opinions"]))
            if ops["with_goal"]:
                bits.append(f"목표주가 {ops['low']:,.0f}원 ~ {ops['high']:,.0f}원 "
                            f"({ops['with_goal']}건)")
            moves = [f"{label} {ops[key]}건" for key, label in
                     (("up", "상향"), ("down", "하향"), ("keep", "유지")) if ops[key]]
            if moves:
                bits.append("직전 대비 " + " · ".join(moves))
            st.markdown(ui.render_notice(
                "<b>증권사가 낸 숫자입니다</b> (이 화면의 의견이 아닙니다) — "
                + " / ".join(bits)
                + f". 상세를 받은 최근 {config.SEMI_DETAIL_LIMIT}건 기준이고, "
                "평균을 내어 하나의 숫자로 만들지 않습니다."),
                unsafe_allow_html=True)

    st.markdown(ui.render_report_cards(picked, limit=20, summaries=summaries),
                unsafe_allow_html=True)
    rest = picked[20:]
    if rest:
        with st.expander(f"이전 리포트 {len(rest)}건 (제목만)"):
            st.markdown(ui.render_research_table(rest, limit=60, show_category=False),
                        unsafe_allow_html=True)
    with_pdf = [r for r in picked if r.link]
    if with_pdf:
        st.markdown(ui.render_prompt_links(
            research.summary_prompt(what, with_pdf)), unsafe_allow_html=True)
        st.markdown(ui.render_footnote(
            "리포트끼리 <b>엇갈리는 주장</b>이나 <b>근거가 된 숫자</b>까지 "
            "정리하려면 위 링크를 누르십시오 — 제목과 PDF 주소가 채워진 채로 "
            "Claude 가 열립니다."), unsafe_allow_html=True)


def render_sector_heat_tab(use_demo: bool) -> None:
    """섹터 온도 — 업종별로 어디가 뜨겁고 어디가 식었나."""
    rows = load_sector_heat(use_demo)
    st.markdown(
        ui.render_section_head(
            "섹터 온도", "KODEX 업종 ETF · KODEX 200 대비 1개월 순",
            len([r for r in rows if not r.benchmark])),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "<b>왜 'KODEX 200 대비' 로 줄을 세우나.</b> 업종 하나가 5% 올랐어도 "
            "시장 전체가 6% 올랐다면 그 업종은 <b>덜 오른</b> 것입니다. "
            "업종 순환(어디로 돈이 옮겨가나)을 보려면 절대 수익률이 아니라 "
            "시장 대비 수익률을 봐야 합니다.<br>"
            "업종지수를 직접 받을 공개 경로가 없어 <b>ETF 를 대용</b>으로 "
            "씁니다. 운용보수·추적오차 때문에 실제 업종지수와 조금 다를 수 "
            "있습니다."),
        unsafe_allow_html=True,
    )
    if not use_demo:
        _kind, note = calendar_events.bar_note(sector_heat.as_of(rows), "kr")
        if note:
            st.markdown(ui.render_notice(note), unsafe_allow_html=True)
    # 2026-11-13 사용자: "변화 흐름이 무엇을 이야기하는지" — 판독 문장 + 4칸
    # 흐름 지도를 맨 위에. 아래 칩 · 막대 · 격자 · 표는 그대로 둡니다.
    # 2026-11-13 사용자 승인: 기준선을 업종 평균(동일가중)으로도 — KODEX 200 은
    # 반도체 비중이 커서 반도체가 크게 움직인 주에는 나머지가 전부 '꺾임' 으로 보임.
    bases = {"k200": "KODEX 200 대비", "ew": "업종 평균 대비"}
    base = None
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            base = picker("흐름 기준", list(bases), default="k200",
                          key="sector_flow_base", format_func=lambda k: bases[k],
                          label_visibility="collapsed")
        except Exception:  # noqa: BLE001
            base = None
    if base is None and picker is None:
        base = st.radio("흐름 기준", list(bases), horizontal=True,
                        key="sector_flow_base_r", format_func=lambda k: bases[k],
                        label_visibility="collapsed")
    if base not in bases:   # 고른 칸을 다시 누르면 None — 기본값으로
        base = "k200"
    st.markdown(ui.render_sector_flow(rows, base), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "<b>흐름 지도 읽는 법.</b> 업종을 두 숫자로 나눕니다 — <b>3개월</b> "
            "시장 대비(중기 위치)와 <b>1주</b> 시장 대비(최근 방향). 상대 순환 "
            "그래프(RRG)를 단순화한 것이라, 아래 기간별 수익률 격자에서 업종의 "
            "3개월 · 1주 칸에 KODEX 200 의 같은 칸을 빼면 그대로 검산됩니다. "
            "1주 차이가 ±1%p 안이면 '방향 없음' 으로 둡니다. "
            "KODEX 200 은 시가총액 비중대로 담아서 큰 업종(반도체)이 크게 "
            "움직인 주에는 나머지 업종의 '시장 대비' 가 반대로 기웁니다. "
            "<b>업종 평균</b>은 업종 ETF 를 같은 비중으로 매일 평균한 선이라 "
            "반도체도 한 표입니다 — 두 기준이 같은 말을 하면 그 흐름은 쏠림이 "
            "아니라 실제 업종 순환에 가깝습니다."),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_sector_heat_summary(rows), unsafe_allow_html=True)
    # 2026-11-13 폰: "너무 허접하고 비어 보임" — 순위 막대 + 온도 격자를 먼저,
    # 원래 표(52주 위치 · 3개월 추이까지)는 접는 칸으로.
    st.markdown(ui.render_sector_bars(rows), unsafe_allow_html=True)
    st.markdown(ui.render_sector_heatgrid(rows), unsafe_allow_html=True)
    with st.expander("자세히 — 52주 위치 · 3개월 추이 · 종목코드", expanded=False):
        st.markdown(ui.render_sector_heat(rows), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "색 진하기는 크기입니다 — 기간마다 눈금이 다릅니다(1일 ±3% · "
            "1주 ±6% · 1개월 ±12% · 3개월 ±25% 에서 가장 진함). 하나로 두면 "
            "1일은 늘 연하고 3개월은 늘 진해서 색이 정보를 못 줍니다.<br>"
            "52주 위치는 지난 1년 저가(왼쪽)~고가(오른쪽) 사이 어디인지입니다. "
            "3개월 추이의 점선은 시작점입니다."),
        unsafe_allow_html=True,
    )


def _kr_my_codes(use_demo: bool) -> set[str]:
    """보유(PORTFOLIO) + 관심(워치리스트) 국내 종목 코드."""
    codes = {i.symbol for i in config.SECTION_WATCHLIST.instruments
             if i.source == "naver" and i.symbol.isdigit()}
    try:
        positions, _bad, _src = portfolio.load(use_demo)
        codes |= {p.symbol for p in positions if p.market == "kr"}
    except Exception:  # noqa: BLE001 — 보유 파싱 실패가 공시 화면을 막으면 안 됨
        pass
    return codes


def _multi_pick(label: str, options: list[str], key: str,
                fmt=None, help_text: str = "") -> list[str]:
    """여러 개 고르기 — st.pills 가 있으면 칩, 없으면 multiselect."""
    fmt = fmt or (lambda x: x)
    # 새로고침으로 선택지가 바뀌면(그 유형 공시가 사라짐) 세션에 남은 옛 값이
    # 위젯 오류를 냅니다. 그리기 전에 지금 있는 선택지만 남깁니다.
    for k in (key, key + "_m"):
        old = st.session_state.get(k)
        if isinstance(old, (list, tuple)):
            keep = [x for x in old if x in options]
            if len(keep) != len(old):
                st.session_state[k] = keep
    pills = getattr(st, "pills", None)
    if pills is not None:
        try:
            picked = pills(label, options, selection_mode="multi",
                           format_func=fmt, key=key, help=help_text or None)
            return list(picked or [])
        except TypeError:
            pass
    return list(st.multiselect(label, options, format_func=fmt,
                               key=key + "_m", help=help_text or None))


def _render_my_filings(my_codes: set, use_demo: bool, groups=(), subs=()) -> None:
    """내 종목(보유 + 관심)의 공시 — 유형을 가리지 않고 종목별로.

    시장 공시(중요 유형만 · 300건)에서 거르지 않습니다 — 2026-11-12
    "내 종목만 했을 때 안 보임". 그리고 시장 공시를 **못 받았을 때도**
    이 목록은 따로 받아 보여줍니다 (받는 길이 다릅니다).
    """
    mine, m_errs = load_my_filings(tuple(sorted(my_codes)), use_demo,
                                   dart.key_fingerprint())
    chosen = [f for f in mine
              if (not groups or f.kind in groups) and (not subs or f.sub in subs)]
    st.markdown(ui.render_notice(
        f"<b>내 종목 {len(my_codes)}개의 공시 {len(chosen)}건</b> — 최근 "
        f"{config.MY_FILINGS_DAYS}일, 유형을 가리지 않고 전부"
        + (f" (위에서 고른 분류만 · 전체 {len(mine)}건)"
           if (groups or subs) and len(chosen) != len(mine) else "")
        + (" · 받지 못한 종목: " + ", ".join(sorted(m_errs)) if m_errs else "")),
        unsafe_allow_html=True)
    if chosen:
        st.markdown(ui.render_market_filings(chosen, held=my_codes),
                    unsafe_allow_html=True)
    elif mine:
        st.markdown(ui.render_footnote(
            "고른 분류에 해당하는 공시가 없습니다 — 위의 분류를 지우면 "
            "전부 보입니다."), unsafe_allow_html=True)
    else:
        st.markdown(ui.render_footnote(
            f"최근 {config.MY_FILINGS_DAYS}일 동안 내 종목의 공시가 없습니다."
            + (" " + " / ".join(f"{c}: {e}" for c, e in m_errs.items())[:200]
               if m_errs else "")), unsafe_allow_html=True)


def _render_market_filings(use_demo: bool) -> None:
    """시장 공시 — 묶음별 건수 → 필터(묶음·세부·시장·내 종목) → 표 → 설명."""
    scan, f_err = load_market_filings(use_demo, dart.key_fingerprint())
    filings = list(getattr(scan, "filings", []) or [])
    begin = getattr(scan, "begin", "") or ""
    st.markdown(
        ui.render_section_head(
            "한국 — 주요 공시",
            (f"{begin[5:]} 이후 · " if begin else "최근 5일 · ")
            + "코스피·코스닥 · 세부 유형별",
            len(filings)),
        unsafe_allow_html=True,
    )
    if f_err or not filings:
        st.markdown(ui.render_market_filings(filings, error=f_err, scan=scan),
                    unsafe_allow_html=True)
        # 시장 전체를 못 받았어도 내 종목 공시는 따로 받습니다 (요청이 다름).
        # 2026-11-12 실제 화면: 시장 공시가 시간 초과되자 '내 종목만' 스위치
        # 까지 같이 사라져, 정작 보려던 내 종목 공시를 볼 길이 없었습니다.
        mine_codes = _kr_my_codes(use_demo)
        if mine_codes:
            _render_my_filings(mine_codes, use_demo)
        return

    counts = dart.count_filings(filings)
    present = [g for g, _n, _s in counts]
    n_of = {g: n for g, n, _s in counts}
    groups = _multi_pick("분류", present, "filing_groups",
                         fmt=lambda g: f"{g} {n_of.get(g, 0)}",
                         help_text="아무것도 안 고르면 전부입니다.")
    st.markdown(ui.render_filing_counts(counts, active=groups),
                unsafe_allow_html=True)

    subs: list[str] = []
    if len(groups) == 1:
        sub_counts = next((sc for g, _n, sc in counts if g == groups[0]), [])
        sub_n = dict(sub_counts)
        subs = _multi_pick(f"{groups[0]} 세부", [s for s, _c in sub_counts],
                           f"filing_subs_{groups[0]}",
                           fmt=lambda x: f"{x} {sub_n.get(x, 0)}")

    my_codes = _kr_my_codes(use_demo)
    c1, c2 = st.columns([3, 2])
    with c1:
        picker = getattr(st, "segmented_control", None)
        opts = ["전체", "코스피", "코스닥"]
        market = None
        if picker is not None:
            try:
                market = picker("시장", opts, default="전체",
                                key="filing_market")
            except TypeError:
                market = None
        if market is None:
            market = st.radio("시장", opts, horizontal=True,
                              key="filing_market_r")
    with c2:
        only_mine = st.toggle(
            f"내 종목만 ({len(my_codes)})", value=False, key="filing_mine",
            disabled=not my_codes,
            help="보유(Secrets 의 PORTFOLIO)와 워치리스트의 국내 종목.")

    if only_mine:
        _render_my_filings(my_codes, use_demo, groups, subs)
    else:
        chosen = dart.filter_filings(
            filings, groups=groups, subs=subs,
            market="" if market in (None, "전체") else market)
        mine_hits = sum(1 for f in filings if f.stock_code in my_codes)
        st.markdown(ui.render_notice(
            f"<b>{len(chosen)}건</b> / 추린 공시 {len(filings)}건"
            + (f" · 읽은 공시 {scan.scanned:,}건" if getattr(scan, "scanned", 0) else "")
            + (f" · <b>내 종목 {mine_hits}건</b>" if mine_hits else "")),
            unsafe_allow_html=True)
        st.markdown(ui.render_market_filings(chosen, held=my_codes, scan=scan),
                    unsafe_allow_html=True)
    with st.expander("유형별로 무엇을 보면 되나"):
        st.markdown(ui.render_filing_guide(dart.DISCLOSURE_TYPES,
                                           dart.DISCLOSURE_GROUPS),
                    unsafe_allow_html=True)


_NEWS_RULE = (
    "구글 뉴스(한국어 기사) · 30분마다 새로 · <b>중요도</b> = 사건 종류(실적 · 수주 · 규제 · "
    "금리 · 가격 급변 …) + <b>내 종목</b>(보유 · 관심) + 금액 규모 + 3일 안 일정 + 보도 매체 수 "
    "· 새로움. 칼럼 · 행사 기사는 뺍니다. 카드 아래 꼬리표가 고른 이유입니다. "
    # 문턱은 config.NEWS_TRIAGE_RULES 를 그대로 읽습니다 — 손으로 적으면 숫자를 바꿀 때 낡습니다
    f"<b>꼭 읽기</b> = 점수 {config.NEWS_TRIAGE_RULES['must_min']:g} 이상 · "
    f"{config.NEWS_TRIAGE_RULES['must_hours']:g}시간 안 (최대 "
    f"{config.NEWS_TRIAGE_RULES['must_n']:g}건), "
    f"<b>볼 만함</b> = 점수 {config.NEWS_TRIAGE_RULES['worth_min']:g} 이상 · "
    f"{config.NEWS_TRIAGE_RULES['worth_hours']:g}시간 안 (최대 "
    f"{config.NEWS_TRIAGE_RULES['worth_n']:g}건) · 월요일은 "
    f"{config.NEWS_TRIAGE_RULES['weekend_hours']:g}시간(일요일은 그 절반) 더 거슬러 봅니다. "
    "제목과 링크만 가져옵니다.")
_NEWS_RULE_KR = (" 종목 뉴스와 다릅니다 — 종목 뉴스는 '내 종목에 무슨 일이' 고, 이건 "
                 "'내 종목이 속한 업종에 무슨 바람이' 입니다.")
_NEWS_RULE_US = (" <b>한국어로 쓰인 미국 기사</b>입니다 — 제목을 바로 읽을 수 있고 사건 판정 "
                 "낱말이 한국어라서입니다. 영문 원문 · 공시는 내 종목의 '공시 원문' 링크로 봅니다.")


def _render_news_block(sectors, loaded, use_demo: bool, *, key: str,
                       title: str, sub: str, unit: str = "섹터", rule: str = "") -> None:
    """뉴스 한 화면 — 한국 섹터 뉴스 · 미국 주제 뉴스가 같이 씁니다 (11/19).

    보기 둘: ① 오늘 중요한 것(꼭 읽기 · 볼 만함 카드) ② 섹터별 전체. 전에는 한 화면에
    설명 문단 → 카드 → 불릿 목록 → 접는 칸이 이어져 줄글로 읽혔습니다. 고른 기준은
    접힌 한 줄(ui.render_news_rule)로 옮겼습니다.
    """
    topic_news, topic_errors = loaded
    must, worth = _news_triage(topic_news, use_demo)
    labels = {k: lbl for k, lbl, _q in sectors}
    st.markdown(ui.render_section_head(title, sub, None), unsafe_allow_html=True)
    views = {"top": f"오늘 중요한 것 ({len(must) + len(worth)})",
             "all": f"{unit}별 전체 ({len(sectors)})"}
    pick = _view_pick(views, f"news_view_{key}", "top")
    st.markdown(ui.render_news_rule(_NEWS_RULE + rule), unsafe_allow_html=True)
    if pick == "all":
        # 11/16 '중복 · 가벼운 기사 빼기': 위 ①② 에 나온 사건 · 칼럼 · 행사는 빼고 다음 순위로
        shown = news.rest_by_sector(topic_news or {}, must + worth,
                                    light=config.NEWS_LIGHT_WORDS,
                                    per=config.SECTOR_NEWS_PER)
        errs = dict(topic_errors or {})
        for k, v in shown.items():
            if not v and (topic_news or {}).get(k):
                errs[k] = f"이 {unit} 기사는 '오늘 중요한 것' 에 있습니다."
        st.markdown(ui.render_notice(
            f"{unit}당 {config.SECTOR_NEWS_PER}건 · 최근 {config.SECTOR_NEWS_DAYS}일 · "
            "'오늘 중요한 것' 에 나온 기사와 칼럼 · 행사는 빼고 순위대로 · 같은 사건은 한 줄"
            "(<b>관련 N곳</b>)"), unsafe_allow_html=True)
        st.markdown(ui.render_sector_news(sectors, shown, errs), unsafe_allow_html=True)
    else:
        st.markdown(ui.render_news_triage(must, worth, labels), unsafe_allow_html=True)


def render_us_news_tab(use_demo: bool) -> None:
    """읽기 › 뉴스 (미국) — 주제별 뉴스. 한국 섹터 뉴스와 같은 판정 · 같은 모양 (11/19)."""
    _render_news_block(config.US_SECTORS, load_us_news(use_demo), use_demo, key="us",
                       title="미국 뉴스",
                       sub="연준 · 물가 · 뉴욕증시 · 빅테크 · 반도체 · 내 종목이 걸린 업종",
                       unit="주제", rule=_NEWS_RULE_US)


def _flows_korea(use_demo: bool) -> None:
    """읽기 › 뉴스 (한국) — 섹터 뉴스만. 11/19 사용자 "뉴스 · 공시 · 지표를 다른 탭으로":
    공시는 render_kr_filings_tab, 경제지표는 render_kr_macro_tab 으로 나눴습니다."""
    _render_news_block(config.KR_SECTORS, load_sector_news(use_demo), use_demo, key="kr",
                       title="한국 뉴스", sub="업종 바람이 먼저 불고 종목이 따라갑니다",
                       rule=_NEWS_RULE_KR)


def render_kr_filings_tab(use_demo: bool) -> None:
    """읽기 › 공시 (한국) — 시장 전체 주요 공시 (11/19 뉴스 · 공시 · 지표에서 나눔)."""
    _render_market_filings(use_demo)


def render_kr_macro_tab(use_demo: bool) -> None:
    """시장 › 한국 지표 — 한국 경제지표 (11/19 뉴스 · 공시 · 지표에서 나눔)."""
    kr_rows = load_kr_macro(use_demo, fred.key_fingerprint())
    st.markdown(
        ui.render_section_head("한국 — 경제지표", "FRED 경유 · 전년동월비 병기",
                               len(kr_rows)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_simple_rows(kr_rows), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "<b>FRED 에서 지금 갱신되는 한국 계열만 골랐습니다</b> (2026-11-12 "
            "확인). 소비자물가는 FRED 의 한국 계열이 2023년에 끊겨 뺐습니다 — "
            "물가까지 보려면 한국은행 ECOS 가 정확하지만 별도 키가 필요합니다. "
            "줄에 '갱신이 멈춘 계열' 이라고 뜨면 그 계열도 끊긴 것입니다."),
        unsafe_allow_html=True,
    )


def _flows_us(use_demo: bool) -> None:
    readings, _errs = load_inflation(use_demo, fred.key_fingerprint())
    st.markdown(
        ui.render_section_head("미국 — 물가 속도", "지수가 아니라 속도로",
                               len([r for r in readings if r.ok])),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "<b>전년동월비 하나만 보면 늦습니다</b> — 12개월 전 숫자를 아직 "
            "끌고 다니기 때문입니다. <b>3개월 연율</b>은 최근 3개월 변화를 "
            "1년치로 환산한 것이라 가장 빠릅니다. 3개월 연율이 전년동월비보다 "
            "높으면 물가가 다시 붙는 중이고, 낮으면 식는 중입니다 — "
            "이건 해석이 아니라 산술입니다.<br>"
            "비계절조정 계열(PPI 전체상품)은 전월비·연율을 내지 않습니다. "
            "계절 패턴이 물가 상승으로 보이기 때문입니다."),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_inflation_table(readings), unsafe_allow_html=True)
    st.caption(inflation.summary_line(readings))

    nl, extra = load_liquidity(use_demo, fred.key_fingerprint())
    st.markdown(
        ui.render_section_head("글로벌 — 유동성", "연준 순유동성 + 주요국 중앙은행"),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_liquidity(nl, extra), unsafe_allow_html=True)


def render_diag_panel() -> None:
    """진단 — 터미널 없이 버튼으로. 페이지 상단 패널에 들어갑니다.

    이 대시보드의 일부는 실제 API 응답을 받아본 적이 없습니다(개발 환경에서
    DART·SEC·FRED 가 차단). 버튼을 누르면 실제로 되는지 확인해 주고, 출력을
    복사해 Claude 에 붙이면 틀린 부분을 고칠 수 있습니다.
    """
    st.caption(
        "일부 데이터는 실제 응답으로 확인되지 않았습니다. 버튼을 누르면 "
        "실제로 되는지 확인합니다. 출력을 복사해 Claude 에 붙여넣으십시오. "
        "인증키는 출력에 들어가지 않습니다 (끝 4자리만)."
    )

    # 캐시 비우기 — 국내 재무는 24시간, 공시는 30분 캐시됩니다. DART 키를
    # 새로 넣으면 지문이 바뀌어 자동으로 무효화되지만, 그 밖의 이유로
    # 오래된 값을 치우고 싶을 때가 있습니다.
    if st.button("캐시 비우고 다시 불러오기", width="stretch"):
        st.cache_data.clear()
        swr.clear_all()
        st.success("캐시를 비웠습니다. 다음 화면부터 새로 받아옵니다.")
        st.rerun()
    st.caption(
        "국내 재무 24시간 · 공시 30분 · 시세 수십 초 단위로 캐시합니다. "
        "DART 키를 Secrets 에 **새로 넣은 경우에는 누를 필요가 없습니다** — "
        "키 지문이 바뀌면 캐시가 저절로 무효화됩니다."
    )

    import io
    from contextlib import redirect_stdout

    from tools import diagnose as diag

    # 키를 Secrets 에 넣기 전에 **되는지 먼저** 보고 싶을 때가 있습니다.
    # 여기에 넣은 값은 이 세션에서만 쓰이고 저장하지 않습니다.
    _fred_src = fred.key_source()
    st.caption(f"FRED 키 출처: **{_fred_src}**")
    if _fred_src != "Secrets (환경변수)":
        _typed = st.text_input(
            "FRED 키 임시 입력 (저장하지 않습니다)", value="",
            type="password", key="fred_tmp_key",
            help="Secrets 에 넣기 전에 되는지 확인용입니다. 새로고침하면 "
                 "사라집니다. 확인되면 Secrets 에 최상위 레벨로 "
                 'FRED_API_KEY = "…" 를 넣으십시오.',
        )
        if _typed and _typed.strip() != fred.api_key():
            fred.set_session_key(_typed)
            st.cache_data.clear()
            swr.clear_all()
            st.rerun()

    # 함수를 **이름으로** 찾습니다. 직접 참조하면 tools/diagnose.py 가
    # 옛날 파일일 때 이 목록을 만드는 순간 AttributeError 로 앱 전체가
    # 죽습니다 — 2026-11-11 에 실제로 그렇게 죽었습니다. 진단 하나가
    # 없는 것과 앱이 안 켜지는 것은 심각도가 다릅니다.
    specs = (
        ("fredkey", "FRED 키 확인 (한 계열만)", "diagnose_fred_key",
         "키 형식 → 연결 → 실제 호출을 순서대로 봅니다. 계열 14개를 다 "
         "돌리지 않아 **빠르고**, 실패하면 응답 본문에서 사유를 그대로 "
         "보여줍니다. 물가·유동성이 전부 비면 여기부터 누르십시오."),
        ("fred", "경제지표 계열 확인", "diagnose_fred",
         f"FRED 계열 {len(config.MACRO_SERIES)}개가 실제로 받아지는지. "
         "연결 자체도 먼저 시험합니다. 키 불필요."),
        ("fredx", "FRED 추가 계열 확인", "diagnose_fred_extra",
         "물가 6 · 유동성 6 · 한국 6 계열. 매크로 14개와 **다른 계열**이라 "
         "따로 봐야 합니다. 유동성은 받은 값의 크기까지 찍어서 단위가 "
         "맞는지 확인합니다 — 틀리면 1000배 어긋납니다. **인증키 필요.**"),
        ("screen", "미국 스크리너 확인", "diagnose_screen",
         "companyfacts 에서 계정이 잡히는지 (앞 8개 기업). 키 불필요."),
        ("xbrl", "재고 지표 확인 (미국)", "diagnose_xbrl",
         "MU 의 XBRL 태그와 DIO 계산. 키 불필요."),
        ("dart", "DART 확인 (국내)", "diagnose_dart",
         "재고 구성 계정과 DIO. **인증키 필요.**"),
        ("krexp", "반도체 수출 확인 (한국)", "diagnose_kr_exports",
         "산업통상부 보도자료 긁기. **한 번도 성공한 적 없는 경로입니다** — "
         "막혀 있으면 쓰지 않는 게 맞습니다. 키 불필요."),
        ("krsrc", "국내 데이터 출처 확인", "diagnose_kr_sources",
         "네이버 일봉·투자지표, DART 작은 요청·고유번호 ZIP 이 이 서버에서 "
         "닿는지와 걸린 시간. 한국 종목발굴이 0 건이거나 'DART 요청 실패' "
         "가 보이면 여기부터 누르십시오."),
        ("filings", "시장 공시 확인 (국내)", "diagnose_filings",
         "공시 유형(주요사항·거래소·지분)별로 실제로 몇 건이 오는지, "
         "어느 세부 유형으로 분류됐는지, **분류에서 빠진 제목**이 무엇인지. "
         "빠진 것 중 봐야 할 유형이 있으면 알려 주시면 넣습니다. "
         "**인증키 필요.**"),
        ("krsupply", "국내 수급·실적 확인", "diagnose_kr_supply",
         "네이버 수급 두 경로(모바일 JSON · PC 표)와 분기 실적표(컨센서스 "
         "포함)가 받아지는지, 필드가 제대로 읽히는지. 공매도·신용잔고 단서도 "
         "찾아 찍습니다. **세 경로 모두 실제 응답으로 검증하지 못했습니다.**"),
        ("yahooev", "야후 배당·실적 확인", "diagnose_yahoo_events",
         "배당 이력·다음 배당락일·EPS 추정 vs 실제가 오는지 (MSFT · O · 삼성전자)."),
        ("research", "리서치 목록 확인", "diagnose_research",
         "네이버 증권 리서치의 산업분석·시황 목록이 받아지는지, 줄마다 업종·"
         "제목·증권사·날짜·PDF 가 제대로 읽히는지. **이 해석기는 실제 응답으로 "
         "검증하지 못했으므로** 산업 리포트가 비거나 이상하면 눌러 보십시오."),
        ("research2", "리서치 종목·상세 확인", "diagnose_research_detail",
         "종목 리포트 목록(삼성전자)과 리포트 상세가 어떤 모양으로 오는지. "
         "반도체 리포트 화면의 근거 확인용."),
        ("universe", "발굴 후보 출처 확인", "diagnose_universe_sources",
         "S&P 500 목록(위키백과)과 네이버 시가총액 순위가 받아지는지, 어떤 모양인지. "
         "종목 발굴 후보를 규칙으로 정하는 근거 확인용."),
        ("ichimoku", "일목 구름 계산 확인", "diagnose_ichimoku",
         "삼성전자·SK하이닉스의 실제 일봉과 구름 계산 과정(9·26·52봉 최고·최저와 "
         "그 날짜)을 찍습니다. HTS 와 양운/음운이 다를 때 어느 칸이 다른지 "
         "맞춰 보는 용도."),
        ("krcode", "국내 종목코드 대조", "diagnose_kr_codes",
         "config 의 6자리 코드가 실제로 그 회사인지 DART corpCode.xml 로 "
         "맞춰봅니다. 코드가 틀리면 **다른 회사 재무를 조용히 가져옵니다.** "
         "코스닥을 추가한 뒤 한 번은 돌려야 합니다. **인증키 필요.**"),
    )
    checks = [(k, t, d, getattr(diag, fname, None))
              for k, t, fname, d in specs]
    stale = [t for _k, t, _d, fn in checks if fn is None]
    if stale:
        st.warning(
            "**tools/diagnose.py 가 이 버전과 맞지 않습니다.** "
            f"없는 진단: {', '.join(stale)}. 그 파일을 다시 올리십시오 — "
            "나머지 진단은 그대로 씁니다.",
            icon="⚠️",
        )
    checks = [c for c in checks if c[3] is not None]

    for key, title, desc, fn in checks:
        if st.button(title, key=f"diag_{key}", help=desc,
                     use_container_width=True):
            with st.spinner(f"{title} — 실제 응답을 받아오는 중…"):
                buffer = io.StringIO()
                try:
                    with redirect_stdout(buffer):
                        fn()
                    output = buffer.getvalue()
                except Exception as exc:  # noqa: BLE001
                    output = (buffer.getvalue()
                              + f"\n\n예외: {type(exc).__name__}: {exc}")
            # 진단 결과는 통째로 복사해 밖에 붙여넣는 글입니다 — 요청 주소에
            # 섞여 나온 인증키를 여기서 한 번 더 지웁니다.
            st.session_state[f"diag_out_{key}"] = safe.scrub(output)

        output = st.session_state.get(f"diag_out_{key}")
        if output:
            st.code(output, language="text")
            st.caption("전체 복사해서 Claude 에 붙여넣으십시오.")

    st.caption(
        "터미널에서도 됩니다: `python -m tools.diagnose --fred` "
        "(또는 `--screen`, `--xbrl`, `--dart`, 전부는 인자 없이)."
    )


def render_screen_kr_tab(use_demo: bool) -> None:
    """국내주식 발굴 — DART 사업보고서 기반. 인증키가 필요합니다."""
    candidates = config.screen_kr_candidates()
    st.markdown(
        ui.render_section_head(
            "국내주식 발굴 (버핏식 숫자 기준)",
            "DART 사업보고서 10년치 — 보고서 1회당 3년이 나옵니다",
            len(candidates),
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "<b>기준선이 미국과 다릅니다.</b> 미국 기준(ROE 15% 이상 10년 중 8년)을 "
            "한국 종목에 그대로 적용하면 거의 전부 탈락합니다 — 기업이 나빠서가 "
            "아니라 한국 상장사의 ROE 분포가 구조적으로 낮기 때문입니다. "
            "그러면 \"한국 주식은 다 안 좋다\" 는 결론이 나오는데 그건 "
            "<b>기준이 틀린 것</b>입니다. 그래서 ROE 10%·D/E 0.6·마진 ±7%p 로 "
            "낮췄습니다 — <b>버핏의 숫자가 아니라 제가 분포를 보고 정한 값</b>이니 "
            "<code>buffett_kr.KR_THRESHOLDS</code> 에서 바꾸십시오."
        ),
        unsafe_allow_html=True,
    )

    ok, msg = dart.key_status()
    if not ok and not use_demo:
        st.markdown(
            ui.render_footnote(
                f"<b>DART 인증키가 필요합니다.</b> {_esc_plain(msg)} "
                "환경변수 <code>DART_API_KEY</code> 에 넣으십시오 "
                "(opendart.fss.or.kr 에서 무료 발급). "
                "미국 발굴 탭은 키 없이 동작합니다."
            ),
            unsafe_allow_html=True,
        )
        return

    col1, col2 = st.columns([1, 1])
    with col1:
        min_pass = st.slider("최소 통과 기준 수", 0, len(buffett.CRITERIA),
                             round(len(buffett.CRITERIA) / 2),
                             key="screen_kr_min")
    with col2:
        show_source = st.toggle("각 기준의 출처와 한계 표시", value=False,
                                key="screen_kr_src")

    got = _soft_main(load_kr_screens, use_demo, dart.key_fingerprint(),
                     what="국내 10년치 재무 심사")
    if got is None:
        return
    screens_map, errors = got
    screens = buffett.rank(list(screens_map.values()))
    triples = _attach_dcf(screens, use_demo, currency="KRW")

    if not triples:
        st.markdown(
            ui.render_notice(
                "<b>스크리닝 결과가 없습니다.</b> "
                + (" · ".join(f"{t}: {m[:70]}" for t, m in list(errors.items())[:4])
                   if errors else "데이터를 받아오지 못했습니다.")
            ),
            unsafe_allow_html=True,
        )
        return

    _render_screen_body(triples, min_pass=min_pass, show_source=show_source,
                        criteria=buffett.CRITERIA)

    if errors:
        st.markdown(
            ui.render_notice(
                f"<b>조회 실패 {len(errors)}건:</b> "
                + " · ".join(f"{t} ({m[:50]})" for t, m in list(errors.items())[:5])
            ),
            unsafe_allow_html=True,
        )


@swr.cached(config.SCREEN_CACHE_TTL_SEC, stale=config.SCREEN_STALE_SEC)
def load_kr_screens(use_demo: bool, key_fp: str = "") -> tuple[dict, dict]:
    """국내 스크리닝. 종목당 사업보고서 4회 요청(각 3년)."""
    if use_demo:
        return demo_mod.demo_kr_screens()
    return kr_screens_for(config.screen_kr_candidates())


def kr_screens_for(candidates, *, keep_failed: bool = False) -> tuple[dict, dict]:
    """(코드, 이름) 목록을 DART 사업보고서로 심사합니다 — ({코드: Screen}, {코드: 이유}).

    화면(손으로 고른 후보)과 수집기(코스피200 + 코스닥150 전수)가 같이 씁니다.
    keep_failed 면 재무는 받았지만 연도 축을 못 만든 종목도 Screen 으로 돌려줍니다.
    """
    th = buffett_kr.kr_thresholds()
    try:
        corp_map = dart.fetch_corp_codes()
    except dart.DartError as exc:
        return {}, {code: f"고유번호 조회 실패: {exc}" for code, _n in candidates}

    latest_year, _q = dart.latest_available_quarter()
    screens: dict[str, object] = {}
    errors: dict[str, str] = {}

    jobs: list[tuple[str, str, str]] = []
    for code, name in candidates:
        corp = dart.resolve_corp_code(code, corp_map,
                                      config.DART_CORP_CODE_OVERRIDES)
        if not corp:
            errors[code] = "고유번호를 찾지 못했습니다."
            continue
        jobs.append((code, corp, name))

    def one(job: tuple[str, str, str]):
        code, corp, name = job
        try:
            return code, buffett_kr.fetch_and_screen(
                code, corp, name, latest_year=latest_year - 1,
                reports=config.SCREEN_KR_REPORTS,
                years=config.SCREEN_YEARS, th=th), None
        except Exception as exc:  # noqa: BLE001 - 한 종목 실패가 전체를 막으면 안 됩니다
            return code, None, f"{type(exc).__name__}: {exc}"

    # 종목당 사업보고서 4회씩 순차로 돌리면 30종목 = 120회 왕복입니다.
    # dart._throttle 이 시작 간격을 지키므로 겹쳐도 한도는 유지됩니다.
    if jobs:
        with ThreadPoolExecutor(max_workers=min(6, len(jobs))) as pool:
            for code, screen, err in pool.map(one, jobs):
                if err is not None:
                    errors[code] = err
                elif screen is not None and (screen.ok or keep_failed):
                    screens[code] = screen
                elif screen is not None:
                    errors[code] = screen.error
    return screens, errors


def _esc_plain(text: object) -> str:
    import html as _html
    return _html.escape(str(text), quote=True)


def render_screen_tab(use_demo: bool) -> None:
    """종목 발굴 — 버핏식 숫자 기준으로 '읽을 목록' 을 줄입니다."""
    st.markdown(
        ui.render_section_head(
            "종목 발굴 (버핏식 숫자 기준)",
            "10년치 공시로 후보를 줄입니다 — 매수 목록이 아닙니다",
            len(config.screen_tickers()),
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "<b>이 화면이 하는 일:</b> 10년치 공시 숫자로 <b>읽어볼 만한 후보</b>를 "
            "줄입니다. <b>하지 않는 일:</b> 무엇을 살지 판단하지 않습니다.<br>"
            "버핏 기준의 핵심인 <b>경제적 해자·경영진의 질·내가 이해하는 사업인가</b>는 "
            "숫자로 걸러지지 않습니다. 숫자가 좋은데 해자가 없는 회사가 많고, 그 구분은 "
            "10-K 와 어닝콜을 읽어야 압니다. 그래서 각 카드에 "
            "<b>그 다음에 물어볼 질문</b>을 붙였습니다.<br>"
            "<b>점수가 높다고 좋은 투자가 아닙니다</b> — 읽는 순서를 정하는 용도입니다."
        ),
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        min_pass = st.slider(
            "최소 통과 기준 수", 0, len(buffett.CRITERIA),
            round(len(buffett.CRITERIA) * 2 / 3), key="screen_min",
            help="이 수 이상 통과한 기업만 카드로 봅니다. 표에는 전부 나옵니다.")
    with col2:
        show_source = st.toggle(
            "각 기준의 출처와 한계 표시", value=False, key="screen_src",
            help="버핏 원문인지, 인용 관행인지, 제가 정한 기준인지")

    got = _soft_main(load_screens, use_demo, what="미국 10년치 재무 심사")
    if got is None:
        return
    screens_map, errors = got
    screens = buffett.rank(list(screens_map.values()))
    triples = _attach_dcf(screens, use_demo, currency="USD")
    usable = [t[0] for t in triples]

    if not usable:
        st.markdown(
            ui.render_notice(
                "<b>스크리닝 결과가 없습니다.</b> "
                + (" · ".join(f"{t}: {m[:70]}" for t, m in list(errors.items())[:4])
                   if errors else "데이터를 받아오지 못했습니다.")
            ),
            unsafe_allow_html=True,
        )
        return

    _render_screen_body(triples, min_pass=min_pass, show_source=show_source,
                        criteria=buffett.CRITERIA)

    failed = [(t, m) for t, m in errors.items()]
    if failed:
        st.markdown(
            ui.render_notice(
                f"<b>조회 실패 {len(failed)}건:</b> "
                + " · ".join(f"{t} ({m[:50]})" for t, m in failed[:6])
            ),
            unsafe_allow_html=True,
        )


@swr.cached(1800)
def load_feargreed(use_demo: bool):
    """CNN 공포탐욕지수. 실패하면 error 가 담긴 객체가 돌아옵니다 —
    문서화되지 않은 내부 엔드포인트라 다른 지표와 격리해 둡니다."""
    if use_demo:
        return demo_mod.demo_feargreed()
    return feargreed.fetch()


@swr.cached(300)
def load_vix(use_demo: bool):
    """VIX 기간구조 + 백분위.

    시세(야후)와 과거 이력(FRED VIXCLS)을 합칩니다. 둘 다 키가 필요 없습니다.
    """
    if use_demo:
        return demo_mod.demo_vix()

    symbols = [sym for sym, _l, _d, _v in vix.FAMILY]
    try:
        quotes = yahoo.fetch_quotes(symbols)
    except Exception as exc:  # noqa: BLE001
        state = vix.VixState()
        state.error = f"VIX 시세 조회 실패 — {exc}"
        return state

    series = None
    try:
        series = fred.fetch_series(
            vix.FRED_SERIES,
            start=dt.date.today() - dt.timedelta(days=365 * 5 + 10))
    except Exception:  # noqa: BLE001
        series = None
    return vix.build_state(quotes, series)


def _render_briefing_body(bf) -> None:
    """브리핑 본문. 마크다운은 st.markdown 이 렌더해야 합니다 —
    HTML 문자열로 만들면 '# 제목' 이 글자 그대로 보입니다.

    HTML 브리핑은 unsafe_allow_html 로 넣습니다. 내용이 **사용자 자신의
    저장소 파일**이라 외부 입력이 아닙니다.
    """
    if not bf.body.strip():
        return
    st.markdown(bf.body, unsafe_allow_html=bf.is_html)


def render_briefing_section(use_demo: bool, *, readings=None,
                            triggers=None, fg=None, vix_state=None,
                            sessions=None) -> None:
    """매크로 탭 맨 위.

    **대시보드가 가진 숫자로 직접 씁니다.** 전에는 외부 대시보드로 보내는
    링크였는데, 다른 화면으로 나가야 하면 이 대시보드를 여는 의미가
    없습니다. 카드는 조회용이고 브리핑은 통독용입니다.
    """
    exports, _exp_err = load_kr_exports(use_demo)
    trends, _tr_err = load_inventory_trends(use_demo, dart.key_fingerprint())

    lines = brief.compose(
        readings=readings, triggers=triggers, fg=fg, vix_state=vix_state,
        exports=exports, trends=trends, sessions=sessions,
        # 12/08: 이 브리핑은 매크로 탭에서만 그리고, 바로 아래가 '임계값 도달' 입니다 —
        # 같은 문장을 두 번 적지 않게 임계값은 이름 · 건수 한 줄로.
        fold_triggers=True,
    )
    st.markdown(
        ui.render_section_head(
            "증시 브리핑", "지금 화면의 숫자를 문장으로 — 오늘 달라진 것",
            len(lines)),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_brief(lines, brief.headline(lines), brief.as_of()),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "<b>새로 받아오는 데이터가 없습니다.</b> 아래 카드에 이미 있는 "
            "값을 문장으로 엮은 것이라, 브리핑 때문에 느려지지 않습니다. "
            "받지 못한 값은 그 줄을 통째로 건너뜁니다 — 빈칸을 '보합' 같은 "
            "말로 메우지 않습니다."
        ),
        unsafe_allow_html=True,
    )

    # 아침 브리핑(예약 작업이 쓴 글)은 2026-11-13 에 '오늘 › 아침 브리핑' 탭으로 옮겼습니다
    # (사용자: "매크로 탭에 넣지 말고 오늘 탭에"). 여기에는 숫자로 쓴 브리핑만 남습니다.


def render_briefing_tab(use_demo: bool) -> None:
    """오늘 › 아침 브리핑 — 매일 아침 예약 작업이 쓴 미국장 브리핑을 읽는 화면.

    2026-11-13 사용자: "폰에서 가독성이 너무 떨어지고 맨바탕에 글씨만 있어서 이상하다 —
    브라우저 · 폰 둘 다에서 읽기 좋게, 매크로 탭 말고 오늘 탭에". 고정폭 글 덩어리를
    구역 카드로 풀어 그립니다 (briefing_store.parse_block → ui.render_briefing_view).
    모양이 예상과 다른 글은 예전처럼 마크다운 그대로 보여 줍니다.
    """
    try:
        briefings = _merge_briefings(bfs.load_all(BRIEFING_PATH),
                                     load_remote_briefings(use_demo) or [])
    except Exception:  # noqa: BLE001
        briefings = load_briefings()
    if not briefings:
        st.markdown(ui.render_section_head("아침 브리핑", "매일 아침 예약 작업이 쓴 글", None),
                    unsafe_allow_html=True)
        st.markdown(ui.render_notice(
            "<b>아침 브리핑이 아직 없습니다.</b> 화~토 07:18 에 예약 작업이 쓴 글이 올라오면 "
            "여기에 보입니다 (최근 8일 안의 글)."), unsafe_allow_html=True)
        with st.expander("직접 쓴 브리핑을 넣는 방법", expanded=False):
            st.markdown(ui.render_briefing_empty(bfs.example_file()),
                        unsafe_allow_html=True)
        return

    by_date = {b.date: b for b in briefings}
    dates = list(by_date)
    pick = dates[0]
    if len(dates) > 1:
        pick = st.selectbox(
            "날짜", dates, index=0, key="briefing_date",
            format_func=lambda d: f"{d} · {by_date[d].short_title}" if d in by_date else d)
        if pick not in by_date:
            pick = dates[0]
    bf = by_date[pick]
    parsed, rest = None, bf.body
    if not bf.is_html:
        block, rest_md = bfs.split_block(bf.body)
        parsed = bfs.parse_block(block)
        if parsed is not None:
            rest = rest_md
    if parsed is None:
        st.markdown(ui.render_briefing_head(bf), unsafe_allow_html=True)
        _render_briefing_body(bf)
        return
    st.markdown(ui.render_briefing_view(bf, parsed, rest, fills=_briefing_fills(bf, use_demo)),
                unsafe_allow_html=True)


@swr.cached(1_800)
def load_brief_fill_bars(use_demo: bool) -> dict:
    """아침 브리핑 빈칸 채우기용 일봉 (지금은 ^SOX 하나, 11/13)."""
    if use_demo:
        return {}
    bars, _errs = yahoo.fetch_daily_bars(["^SOX"], period="1mo")
    return bars


def _briefing_fills(bf, use_demo: bool) -> dict:
    """브리핑이 '확인 불가' 로 둔 SOX 를 그 브리핑이 다루는 미국 거래일(브리핑 날짜 전날 이전의
    마지막 거래일) 종가로 — 출처 · 거래일을 같이 적음. 못 받으면 빈 dict (아무것도 안 붙음)."""
    try:
        bars = (_soft(load_brief_fill_bars, use_demo, default={}) or {}).get("^SOX") or []
        target = (dt.date.fromisoformat(bf.date) - dt.timedelta(days=1)).isoformat()
        rows = [(d, c) for d, c in bars if d <= target]
        if len(rows) < 2:
            return {}
        (d0, c0), (d1, c1) = rows[-2], rows[-1]
        pct = (c1 / c0 - 1.0) * 100.0
        arrow = "▲" if pct > 0 else ("▼" if pct < 0 else "")
        return {"sox": f"필라델피아 반도체(^SOX) {c1:,.2f} {arrow}{abs(pct):.2f}% · {d1[5:]} 종가 · 야후"}
    except Exception:  # noqa: BLE001
        return {}


def _macro_context(readings: list, data: dict, use_demo: bool) -> list:
    """경제지표 줄에 '다음 발표일' 과 '지금 시세' 를 붙입니다 (있는 것만).

    발표 일정은 **기다리지 않습니다** — 저장된 것이 있으면 쓰고, 없으면 이번
    화면은 '월 1회 발표' 로 적고 뒤에서 받습니다. 곁가지 때문에 표가 늦게
    뜨면 안 됩니다.
    """
    next_releases: dict = {}
    try:
        got = load_release_dates.peek(use_demo, fred.key_fingerprint())
        if got and got[0]:
            next_releases = calendar_events.next_release_dates(got[0])
    except Exception:  # noqa: BLE001
        next_releases = {}
    live: dict = {}
    wanted = {r.spec.live_symbol for r in readings if getattr(r.spec, "live_symbol", "")}
    for bucket in (data or {}).values():
        for sym in wanted:
            q = bucket.get(sym) if isinstance(bucket, dict) else None
            if q is not None and getattr(q, "ok", False) and sym not in live:
                live[sym] = (q.price, q.change)
    return macro_mod.attach_context(readings, next_releases=next_releases,
                                    live_quotes=live)


def render_macro_tab(data: dict[str, dict[str, Quote]], fx, use_demo: bool,
                     *, market: str = "all") -> None:
    """매크로 — 확인할 것 → 시세 → 심리 → 통계 순서.

    2026-11-11 개편. 전에는 시세 카드 7장 · 공포탐욕 · VIX · 임계값 카드 ·
    지표 카드 14장이 차례로 쌓여 세로 5,000px 가 넘었고, **확인해야 할
    임계값 도달**이 화면 세 장 아래에 있었습니다. 이제:

      1. 브리핑          — 사람이 읽는 문장
      2. 임계값 도달      — 한 줄씩. 헤드라인·질문은 접어 둠
      3. 시장가격         — 표 한 장 (카드 7장 대신)
      4. 심리            — 공포탐욕 | VIX 를 좌우로
      5. 경제지표 (FRED)  — 묶음별 표 한 장 (카드 14장 대신)
    """
    section = config.SECTION_BY_KEY.get("macro")

    # 통계는 1) 2) 5)가 같이 쓰므로 먼저 한 번 읽습니다 (캐시됨).
    series_map, errors = load_macro(use_demo, fred.key_fingerprint())
    readings = macro_mod.build_readings(config.macro_series(), series_map, errors)
    readings = _macro_context(readings, data, use_demo)
    # 재무부 곡선 — FRED 보다 하루 빠른 2년 · 10년물 종가. 못 받아도 화면은 그대로.
    try:
        macro_mod.attach_treasury(readings, load_treasury_curve(use_demo))
    except Exception:  # noqa: BLE001
        pass
    triggers = macro_mod.evaluate_all(readings)
    hit_keys = {t.reading.spec.key for t in triggers}

    # 1) 증시 브리핑 — **이 탭의 숫자와 연동** (2026-11-13 "알아서 연동되게").
    #    전에는 인자 없이 불러서 수출 · 재고 줄만 나왔고, 바로 아래의 임계값 · 심리 ·
    #    전일 장과는 따로 놀았습니다. 이제 임계값(2) · 공포탐욕 · VIX(4) · 전일 장
    #    (요약 탭과 같은 값)을 넘깁니다. 전일 장은 기다리지 않습니다 — 받아 둔 값이
    #    있으면 쓰고, 없으면 그 줄만 빠지고 뒤에서 받습니다.
    def _have(fn, *a):
        try:
            return fn.peek(*a)
        except Exception:  # noqa: BLE001
            return None

    def _try(fn, *a):      # 4)에서 어차피 받는 값 — 저장돼 있으면 바로 옵니다
        try:
            return fn(*a)
        except Exception:  # noqa: BLE001
            return None

    render_briefing_section(
        use_demo, readings=readings, triggers=triggers,
        fg=_try(load_feargreed, use_demo), vix_state=_try(load_vix, use_demo),
        sessions=[_have(load_daily_brief, m, use_demo)
                  for m in ([market] if market in config.DAILY_BRIEF else [])
                  + [m for m in config.DAILY_BRIEF if m != market]])

    # 2) 임계값을 건드린 것 — 이 화면에서 가장 먼저 봐야 하는 것
    if triggers:
        st.markdown(
            ui.render_section_head(
                "임계값 도달", "이 지표만 확인하십시오", len(triggers)),
            unsafe_allow_html=True,
        )
        st.markdown(ui.render_trigger_list(triggers), unsafe_allow_html=True)
        with st.expander("관련 헤드라인 · Claude 에 붙여넣을 질문", expanded=False):
            news_targets = tuple(
                macro_mod.news_queries(triggers, limit=config.MACRO_MAX_NEWS_TARGETS))
            headlines = load_news(news_targets, use_demo)
            for trig in triggers:
                st.markdown(
                    ui.render_macro_trigger(
                        trig,
                        macro_mod.prompt_for(trig),
                        headlines.get(trig.reading.spec.key) or (),
                    ),
                    unsafe_allow_html=True,
                )
    else:
        st.markdown(
            ui.render_notice(
                "<b>임계값에 닿은 지표가 없습니다.</b> 조용한 게 정상입니다 — "
                "이 탭은 뉴스 피드가 아니라, 지표가 실제로 움직였을 때만 "
                "올라오게 만들었습니다."
            ),
            unsafe_allow_html=True,
        )

    # 3) 시장가격 — 야후, 실시간. 표 한 장.
    #
    # 매크로는 **일부러 시장별로 나누지 않습니다.** 미국 10년 국채 금리와
    # 달러인덱스는 국내 종목만 보는 날에도 봐야 하는 숫자입니다. 나누면
    # 한국을 고른 날 금리가 사라져서, 분리가 아니라 누락이 됩니다.
    if section is not None:
        st.markdown(
            ui.render_section_head(section.title, section.subtitle,
                                   len(section.instruments)),
            unsafe_allow_html=True,
        )
        st.markdown(
            ui.render_quote_table(
                [(inst, pick_quote(inst, data)) for inst in section.instruments]),
            unsafe_allow_html=True,
        )
        if section.footnote:
            st.markdown(ui.render_footnote(section.footnote),
                        unsafe_allow_html=True)
    if market == "kr":
        st.markdown(
            ui.render_footnote(
                "<b>한국 화면에서도 매크로는 '공통' 입니다.</b> 미국 금리·"
                "원달러·유가·VIX 는 국내 종목만 보는 날에도 같은 배경이라, "
                "한국 쪽으로 옮겨 놓지 않고 두 시장이 같이 씁니다."),
            unsafe_allow_html=True,
        )

    # 4) 심리 — 공포탐욕과 VIX 는 같은 묶음이라 좌우로 둡니다. 좁은
    #    화면에서는 스트림릿이 알아서 위아래로 쌓습니다.
    fg = load_feargreed(use_demo)
    vix_state = load_vix(use_demo)
    col_fg, col_vix = st.columns(2, gap="medium")
    with col_fg:
        st.markdown(
            ui.render_section_head(
                "공포탐욕지수 (CNN)", "시장 심리 0~100 · 세부 지표 7개",
                7 if fg.ok else 0,
            ),
            unsafe_allow_html=True,
        )
        st.markdown(ui.render_feargreed(fg), unsafe_allow_html=True)
        st.markdown(
            ui.render_footnote(
                "숫자가 안 맞는다고 느끼시면 "
                f'<a class="dash-inline-link" href="{feargreed.CNN_PAGE}" '
                'target="_blank" rel="noopener noreferrer">CNN 공식 페이지</a>'
                " 와 직접 대조해 보십시오. "
                + ("<b>지금은 데모 모드라 가짜 숫자입니다.</b>" if use_demo else
                   "다르면 화면 위쪽 진단 패널 → 경제지표 확인을 돌려 출력을 "
                   "알려주십시오 — 응답 구조가 바뀌었을 수 있습니다.")
            ),
            unsafe_allow_html=True,
        )
        if fg.ok and fg.extremes:
            st.markdown(
                ui.render_footnote(
                    "<b>지금 지수를 끌고 있는 것:</b> "
                    + " · ".join(f"{c.label} {c.score:,.0f}({c.band})"
                                 for c in fg.extremes)
                    + ". 지수 한 숫자만 보면 같은 '탐욕 70' 이 주가 모멘텀 "
                    "때문인지 채권 수요 때문인지 알 수 없어서, 극단에 있는 "
                    "세부 지표를 따로 적었습니다."
                ),
                unsafe_allow_html=True,
            )
        st.markdown(
            ui.render_footnote(
                "<b>출처 주의 —</b> CNN 이 자기 페이지에서 쓰는 "
                "<b>문서화되지 않은 내부 엔드포인트</b>입니다. 공개 API 가 "
                "아니라 예고 없이 바뀌거나 막힐 수 있어, 실패해도 다른 지표에 "
                "영향이 가지 않게 격리했습니다. 이 지수는 <b>심리 지표이고 "
                "가치 판단이 아닙니다</b> — 탐욕 구간이라고 비싸다는 뜻이 "
                "아닙니다."
            ),
            unsafe_allow_html=True,
        )
    with col_vix:
        st.markdown(
            ui.render_section_head(
                "VIX 기간구조",
                "곡선의 모양 · 과거 대비 위치",
                sum(1 for p in vix_state.points if p.ok),
            ),
            unsafe_allow_html=True,
        )
        st.markdown(ui.render_vix(vix_state), unsafe_allow_html=True)
        st.markdown(
            ui.render_footnote(
                "<b>VIX 숫자 하나는 쓸모가 적습니다.</b> 18 이 높은지 낮은지는 "
                "맥락 없이 답할 수 없어서, VIX 값에 두 가지를 붙였습니다 — "
                "<b>과거 대비 백분위</b>(FRED VIXCLS 5년)와 <b>기간구조</b>"
                "(VIX9D→VIX→VIX3M→VIX6M 곡선의 모양).<br>"
                "평소에는 뒤 만기가 더 높습니다(<b>콘탱고</b>). 위기에는 앞이 "
                "치솟아 뒤보다 높아집니다(<b>백워데이션</b>) — 2010년 이후 "
                f"전체 거래일의 <b>{vix.BACKWARDATION_BASE_RATE:g}%</b> 에만 "
                "나타났으니, 드물기 때문에 신호가 됩니다."
            ),
            unsafe_allow_html=True,
        )

    # 전 계열이 실패하면 카드 14장이 전부 오류로 뜹니다. 그보다 **왜**
    # 와 **무엇을 하면 되는지** 를 한 번 적는 쪽이 낫습니다.
    if readings and all(getattr(r, "error", None) for r in readings):
        _blocked = sum(1 for r in readings
                       if "응답 없음" in (r.error or "")
                       or "건너뜀" in (r.error or ""))
        if _blocked:
            _kp = fred.key_problem()
            _hint = (f"<br>지금 설정된 키에 문제가 있습니다 — {_kp}" if
                     (fred.api_key() and _kp) else
                     "<br>무료 키 발급(즉시): "
                     '<a class="dash-inline-link" target="_blank" '
                     'rel="noopener noreferrer" '
                     'href="https://fred.stlouisfed.org/docs/api/api_key.html">'
                     "fred.stlouisfed.org/docs/api/api_key.html</a>")
            st.markdown(
                ui.render_footnote(
                    "<b>FRED 지표를 하나도 받지 못했습니다.</b> "
                    f"{_blocked}개 계열이 응답 없음으로 끝났습니다 — 계열 ID "
                    "문제가 아니라 이 서버에서 <code>fred.stlouisfed.org</code> "
                    "로 나가는 길이 막힌 것으로 보입니다. "
                    "<b>FRED_API_KEY</b> 를 Secrets 에 넣으면 다른 호스트"
                    "(<code>api.stlouisfed.org</code>)로 받아옵니다."
                    + _hint),
                unsafe_allow_html=True,
            )

    # 5) 전체 지표 — 위의 '임계값 도달' 이 요약이고 여기가 전체 목록입니다
    st.markdown(
        ui.render_section_head(
            "경제지표 (FRED)",
            "발표 주기가 있는 통계 — 실시간 시세는 위 표",
            len(readings),
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.render_footnote(
            "위 표는 <b>시장가격</b>(실시간), 아래는 <b>통계</b>입니다. "
            "통계는 정해진 날에만 새 값이 나옵니다 — CPI·고용은 <b>한 달에 한 번</b>, "
            "실업수당은 주 1회. 그래서 줄마다 <b>몇 월분인지</b>와 <b>다음 발표일</b>을 "
            "적었습니다 (예: 11월 중순에 보는 CPI 는 9월분이 최신일 수 있습니다). "
            "FRED 의 일별 금리는 다음 영업일에 올라오므로, 10년물은 "
            "<b>지금 시세</b>를 값 아래에 함께 적습니다. "
            "지수 계열(산업생산·PPI)은 기준연도가 바뀌어 레벨 비교가 불가능하므로 "
            "<b>전년 동기 대비</b>만 표시합니다."
        ),
        unsafe_allow_html=True,
    )

    # 설명 문구는 기본으로 꺼져 있어 위 설명이 안 보입니다. 금리가 며칠 전 값이라
    # '갱신이 안 된다' 로 읽혀서(2026-11-17), 그 이유만은 늘 보이게 한 줄로 둡니다.
    st.markdown(ui.render_legend(
        "<b>일별 금리 · 스프레드는 미국 공개 시각 기준</b> — 10년 · 2년물과 회사채 "
        "스프레드는 그날 값이 <b>다음 영업일 오후(미 동부)</b>에, 10년-2년 · 기대인플레는 "
        "그날 저녁에 FRED 에 올라옵니다. 한국 시간으로는 하루 이틀 늦게 보이는 것이 "
        "정상이고, 줄마다 '최신 · 다음 (한국 시각, 어림)' 을 적었습니다. 10년물 실시간 값은 "
        "'지금'(야후). <b>2년 · 10년물은 같은 숫자를 하루 먼저 올리는 미 재무부 곡선의 "
        "더 최근 종가</b>를 'M/D 값 재무부' 로 함께 적습니다 (판정은 FRED 값으로)."),
        unsafe_allow_html=True)

    show_why = st.toggle("각 지표를 보는 이유 표시", value=False,
                         key="macro_why",
                         help="왜 이 지표가 제 포트폴리오와 연결되는지")
    by_group: dict[str, list] = {}
    for reading in readings:
        by_group.setdefault(reading.spec.group, []).append(reading)
    # 12/16: 폰에서만 접음 — 이 표가 폰 매크로 화면 5,368px 중 1,811px(34%). 위 '지금 볼 것' 이
    # 요점이라 표는 눌러서 펼칩니다. PC 는 그대로 펼친 채(ui.ph_fold).
    st.markdown(
        ui.ph_fold(f"경제지표 전체 표 보기 · {len(readings)}개",
                   ui.render_macro_table(config.MACRO_GROUPS, by_group, hit_keys,
                                         show_why=show_why)),
        unsafe_allow_html=True,
    )

    unverified = [r.spec for r in readings if not r.spec.verified]
    if unverified:
        st.markdown(
            ui.render_footnote(
                "<b>계열 ID 미검증:</b> "
                + ", ".join(s.series_id for s in unverified)
                + ". 이 ID 들은 제가 직접 응답으로 확인하지 못했습니다 — "
                "<code>python -m tools.diagnose --fred</code> 로 검증하십시오. "
                "틀린 ID 는 404 로 조용히 비어 보입니다."
            ),
            unsafe_allow_html=True,
        )


# ──────────────────────────────────────────────────────────────────────────────
# 섹션 렌더링
# ──────────────────────────────────────────────────────────────────────────────

def render_section(section: Section, data: dict[str, dict[str, Quote]], fx,
                   *, market: str = "all") -> None:
    instruments = config.filter_instruments(section.instruments, market)
    st.markdown(
        ui.render_section_head(section.title, section.subtitle, len(instruments)),
        unsafe_allow_html=True,
    )
    if not instruments:
        st.markdown(
            ui.render_footnote(
                f"<b>{config.MARKETS.get(market, market)} 종목이 이 구역에 "
                "없습니다.</b> 맨 위에서 다른 시장을 고르십시오."),
            unsafe_allow_html=True,
        )
        return

    cols_per_row = max(1, section.columns)

    for start in range(0, len(instruments), cols_per_row):
        chunk = instruments[start : start + cols_per_row]
        columns = st.columns(cols_per_row, gap="small")
        for col, inst in zip(columns, chunk):
            quote = pick_quote(inst, data)

            premium = None
            if inst.local_peer and inst.common_shares_per_unit is not None and quote is not None:
                local = data.get("naver", {}).get(inst.local_peer)
                premium = compute_premium(inst, quote, local, fx)

            with col:
                st.markdown(ui.render_card(inst, quote, fx, premium), unsafe_allow_html=True)

    if section.footnote:
        st.markdown(ui.render_footnote(section.footnote), unsafe_allow_html=True)


def _valuation_label(screen, result, price, *, held: bool) -> str:
    """접힌 카드 제목. 펼치지 않고도 비교되도록 숫자를 다 적습니다.

    st.expander 의 제목은 **평문만** 들어갑니다(HTML 이 안 먹습니다).
    그래서 기호로 구분합니다.
    """
    # 국내 종목은 번호(005930)가 아니라 회사 이름으로 — 번호는 뒤에 작게 남깁니다
    tk, nm = str(screen.ticker), str(getattr(screen, "name", "") or "")
    parts = [f"{nm} ({tk})" if tk.isdigit() and nm and nm != tk else tk]
    if held:
        parts.append("보유")
    parts.append(f"질 {screen.passed_count}/{len(buffett.CRITERIA)}")
    if price is not None and price.ok:
        parts.append(f"가격 {price.passed_count}/{len(price.checks)}")
    else:
        parts.append("가격 판정 불가")
    if result is not None and getattr(result, "ok", False) \
            and result.implied_growth is not None:
        parts.append(f"요구 성장률 연 {result.implied_growth * 100:.1f}%")
    name = (screen.name or "").strip()
    head = f"{parts[0]} {name}" if name else parts[0]
    return f"{head}  ·  " + "  ·  ".join(parts[1:])


def render_valuation_tab(data: dict[str, dict[str, Quote]], fx,
                         use_demo: bool, phone: bool = False,
                         *, market: str = "all") -> None:
    """4. 걸러낸 종목 밸류에이션 — 역DCF 가 중심, 지표표는 보조.

    '걸러낸 종목' 은 두 갈래입니다: **내가 가진 것**(판단이 이미 필요함)과
    **발굴에서 품질 기준을 넘은 것**(판단이 곧 필요함). 둘을 같은 화면에 놓아야
    "가진 것 대신 이걸 볼 이유가 있나" 를 비교할 수 있습니다.
    """
    # 종목 수는 아래에서 _attach_dcf 를 돌려야 나옵니다. 헤더는 맨 위에
    # 있어야 하므로 자리만 잡아두고 개수가 나온 뒤에 채웁니다.
    head_slot = st.empty()
    st.markdown(
        ui.render_footnote(
            "<b>적정주가를 계산하지 않습니다.</b> 할인율·성장률 가정을 조금만 "
            "바꿔도 원하는 숫자가 나와서 판단 재료가 못 됩니다. 대신 방향을 "
            "뒤집어 <b>현재 가격이 요구하는 성장률</b>을 역산하고, 그걸 "
            "<b>과거 실제 성장률</b>과 비교합니다. FCF 와 순부채는 공시에서 "
            "자동으로 나오고, 외부에서 오는 건 시가총액 하나뿐입니다."
        ),
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        scope = st.radio("대상", ["보유 + 발굴 통과", "전체"], horizontal=True,
                         key="val_scope")
    with col2:
        show_source = st.toggle("기준 출처·한계 표시", value=False,
                                key="val_src")

    # 시장은 왼쪽 내비에서 고릅니다. 역DCF 는 통화가 섞이면 비교가 안 되고
    # (달러 FCF 와 원화 FCF 를 같은 표에 둘 수 없습니다) 재무 출처도
    # SEC/DART 로 갈리므로, '전체' 는 미국으로 봅니다.
    kr_only = market == "kr"
    if kr_only:
        got = _soft_main(load_kr_screens, use_demo, dart.key_fingerprint(),
                         what="국내 10년치 재무 심사")
        currency = "KRW"
        held = {i.symbol for i in config.SECTION_WATCHLIST.instruments
                if i.source == "naver"}
    else:
        got = _soft_main(load_screens, use_demo, what="미국 10년치 재무 심사")
        currency = "USD"
        held = {i.symbol for i in config.SECTION_WATCHLIST.instruments
                if i.source == "yahoo"}
    if got is None:
        return
    screens_map, errors = got

    screens = buffett.rank(list(screens_map.values()))
    if scope == "보유 + 발굴 통과":
        # '발굴 통과' 는 발굴 탭의 기본선과 같은 뜻이어야 합니다
        threshold = max(1, min(config.DISCOVER_QUALITY_MIN, len(buffett.CRITERIA)))
        screens = [s for s in screens
                   if s.ticker in held or s.passed_count >= threshold]

    triples = _attach_dcf(screens, use_demo, currency=currency)
    head_slot.markdown(
        ui.render_section_head(
            "밸류에이션 판단", "현재 가격이 요구하는 성장률 vs 과거 실제",
            len(triples)),
        unsafe_allow_html=True,
    )
    # **정렬 전에** 부릅니다 — load_market_caps 캐시 키가 티커 순서라
    # 정렬 후에 부르면 캐시를 놓치고 야후를 다시 칩니다.
    prices = _price_screens(triples, use_demo)
    if not triples:
        st.markdown(ui.render_empty_reason(
            n_total=len(screens_map), errors=errors,
            scope_hint=(scope != "전체" and not errors),
            source="DART" if kr_only else "SEC"), unsafe_allow_html=True)
        return

    # 보유 종목을 먼저 — 판단이 이미 필요한 것들입니다
    triples.sort(key=lambda t: (t[0].ticker not in held, -t[0].passed_count))

    # '사업의 질' 축이 무엇인지 — 기준표를 같은 화면에서 펼쳐 볼 수 있게
    with st.expander(f"'사업의 질' 은 무엇으로 재나 — 버핏식 품질 기준 "
                     f"{len(buffett.CRITERIA)}개", expanded=False):
        st.markdown(
            _criteria_block(buffett_kr.kr_thresholds() if kr_only
                            else config.screen_thresholds(),
                            market="kr" if kr_only else "us"),
            unsafe_allow_html=True)

    verdicts = [t[2] for t in triples]
    st.markdown(
        ui.render_section_head(
            "사분면 지도", "사업의 질(가로) × 가격의 기대(세로)", len(verdicts)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_quadrant_map(verdicts), unsafe_allow_html=True)
    # 바로 열 종목 — 지도의 이름은 글자라 눌러지지 않습니다. 바로 아래에 **누르는 칸**을
    # 둡니다 (사분면 순서 · 번호 표시). 누르면 그 종목이 맨 위에 펼쳐지고, 화면을 다시
    # 불러오지 않습니다 (2026-11-13: 링크 방식은 느렸습니다).
    vmap = {t[0].ticker: t[2] for t in triples}
    eps_by = _eps_for(tuple(vmap), use_demo)
    for tk_, v_ in vmap.items():
        v_.eps = eps_by.get(tk_)
    order_q = {1: 0, 2: 1, 3: 2, 4: 3, 0: 4}
    opts = [t for t, _v in sorted(vmap.items(), key=lambda kv: order_q.get(kv[1].quadrant, 9))]
    picker = getattr(st, "pills", None) or st.segmented_control
    pick = picker(
        "바로 열 종목을 누르세요 (맨 위에 펼쳐집니다)", opts, key="val_pick",
        format_func=lambda t: f"{ui.QUAD_SHORT[vmap[t].quadrant]} {ui.verdict_name(vmap[t])}") or ""
    if pick in vmap:
        triples = sorted(triples, key=lambda t: t[0].ticker != pick)   # 고른 종목을 맨 위로

    # 종목마다 접습니다. 펼친 상태로 5종목이면 페이지가 8,000px 가 넘어
    # 가격 조건이 어디 있는지 찾지 못합니다. 접힌 제목에 **질·가격 점수와
    # 판정을 그대로 적어서**, 펼치지 않고도 줄 세워 비교할 수 있게 합니다.
    for idx, (screen, result, verdict_obj) in enumerate(triples):
        price = prices.get(screen.ticker)
        label = _valuation_label(screen, result, price,
                                 held=screen.ticker in held)
        # 첫 종목만 펼쳐 둡니다 — 전부 접혀 있으면 빈 화면처럼 보이고,
        # 전부 펼치면 접는 의미가 없습니다.
        with st.expander(label, expanded=(idx == 0)):
            # 판정과 근거를 먼저, 나머지는 '자세히' 로 접습니다 (지우지 않음).
            # 2026-11-12 폰 확인: 종목 하나가 폰 두 화면을 넘고, 판단 요약이 맨 아래
            # 있어 "복잡하고 가시성이 떨어진다" 고 했습니다.
            st.markdown(
                ui.render_verdict(verdict_obj,
                                  prompt=vd.prompt_for(verdict_obj, screen))
                + ui.render_more("자세히 — 사업의 질 (기준별 숫자와 근거)",
                                 ui.render_screen(screen, show_source=show_source))
                + ui.render_more("자세히 — 가격 (역DCF 숫자 · 밸류에이션 지표)",
                                 ui.render_dcf_cells(result)
                                 + ui.render_price_block(price, show_source=show_source,
                                                         metrics_meta=vl.METRICS)),
                unsafe_allow_html=True,
            )

    if phone:
        st.caption(
            "야후 집계 지표(PER · PBR 등)는 9컬럼 표라서 휴대폰 모드에서는 "
            "생략합니다. 화면 위쪽 표시 패널에서 끄시면 나옵니다."
        )
    else:
        with st.expander(
            "야후 파이낸스 집계 지표 (PER · PBR 등) — 표가 넓어 가로 스크롤이 "
            "필요합니다", expanded=False,
        ):
            render_valuation(use_demo)


def render_valuation(use_demo: bool) -> None:
    st.markdown(
        ui.render_section_head(
            "밸류에이션 지표",
            "관심종목 기준 · 야후 파이낸스 집계값",
            len(config.VALUATION_TICKERS),
        ),
        unsafe_allow_html=True,
    )

    rows = load_fundamentals(use_demo)
    st.markdown(
        ui.render_valuation_table(config.VALUATION_TICKERS, config.VALUATION_FIELDS, rows),
        unsafe_allow_html=True,
    )

    errors = [f"{sym}: {row['_error']}" for sym, row in rows.items() if row.get("_error")]
    if errors:
        st.markdown(ui.render_footnote("조회 실패 — " + " / ".join(errors[:4])),
                    unsafe_allow_html=True)

    st.markdown(
        ui.render_footnote(
            "이 표의 수치는 야후 파이낸스 집계값이며 공시 원문(10-K/10-Q, 사업보고서)이 아닙니다. "
            "Forward PER 은 애널리스트 컨센서스 기반 추정치입니다. "
            "ETF(QQQ·SCHD·DRAM)는 개별 기업 지표가 비어 있는 항목이 많습니다. "
            "한국 종목은 야후의 한국물 집계가 부정확한 경우가 있으므로 DART 원문과 대조하십시오. "
            "공시 원문 기반 분석은 '공시 분석' 탭을 보십시오."
        ),
        unsafe_allow_html=True,
    )


# ──────────────────────────────────────────────────────────────────────────────
# 공시 분석 탭
# ──────────────────────────────────────────────────────────────────────────────

#: 받는 중 안내에 쓸 이름 (함수 이름 → 화면 표기)
SOFT_LABELS = {
    "load_filings": "미국 공시", "load_dart_disclosures": "국내 공시",
    "load_inventory_trends": "국내 재고 추세",
    "load_us_inventory_trends": "미국 재고 추세",
    "load_close_headlines": "마감 기사", "load_research": "시황 리포트",
    "load_daily_brief": "전일 브리핑", "load_release_dates": "발표 일정",
    "load_screens": "미국 재무 심사", "load_kr_screens": "국내 재무 심사",
    "load_brief_fill_bars": "SOX 일봉",
}


#: '받은 시각' 줄에 쓸 이름 — **모든** 받기 함수. 화면에 보이는 순서이기도 합니다.
#: 여기 없는 함수는 줄에 나오지 않으므로, 새 받기를 만들면 여기도 적습니다
#: (테스트가 빠진 것을 잡습니다).
FETCH_LABELS = {
    "load_all": "시세",
    "load_fundamentals": "밸류에이션 지표", "load_market_caps": "시가총액",
    "load_chart_rows": "차트 일봉",
    "load_macro": "경제지표(FRED)", "load_treasury_curve": "재무부 금리", "load_inflation": "물가", "load_liquidity": "유동성",
    "load_kr_macro": "한국 지표", "load_kr_exports": "수출 통계",
    "load_release_dates": "발표 일정",
    "load_feargreed": "공포탐욕", "load_vix": "VIX",
    "load_filings": "미국 공시", "load_dart_disclosures": "국내 공시",
    "load_market_filings": "시장 공시", "load_my_filings": "내 종목 공시",
    "load_corp_codes": "DART 고유번호",
    "load_kr_companies": "기업 개황",
    "load_inventory_trends": "국내 재고", "load_us_inventory_trends": "미국 재고",
    "load_track_inventory": "트랙별 재고", "load_customs_memory": "관세청 메모리 수출", "load_hyperscaler_capex": "하이퍼스케일러 CapEx",
    "load_backtest": "사이클 백테스트", "load_kr_backtest": "국내 백테스트",
    "load_screens": "미국 재무 심사", "load_kr_screens": "국내 재무 심사",
    "load_kr_value_rows": "국내 가치 지표", "load_kr_vol_profiles": "국내 변동성",
    "load_kr_flows": "수급", "load_kr_quarters": "분기 실적",
    "load_us_earnings": "미국 실적", "load_dividends": "배당",
    "load_sector_heat": "섹터 온도", "load_sector_names": "섹터 구성",
    "load_sector_news": "섹터 기사", "load_us_news": "미국 기사", "load_news": "헤드라인",
    "load_close_headlines": "마감 기사", "load_research": "리포트",
    "load_chart_bars": "차트 봉",
    "load_semi_research": "반도체 리포트",
    "load_report_summaries": "AI 요약",
    "load_universe": "전수 심사", "load_eps_trend": "선행 EPS 추정",
    "load_daily_brief": "전일 브리핑", "load_briefings": "브리핑 글",
    "load_remote_briefings": "아침 브리핑",
    "load_brief_fill_bars": "SOX 일봉",
}

#: 이 나이를 넘긴 값은 '몇 시간 전' 을 함께 적고 굵게 보입니다.
FETCH_OLD_SEC = 3_600


def _fetched_line(times: dict, now: float | None = None) -> str:
    """'받은 시각' 한 줄 (HTML). times: swr.served_times() — 없으면 빈 문자열.

    2026-11-12 "모든 지표 언제 받았는지 시간표기". 화면의 값은 출처마다 받은
    때가 다릅니다 (시세는 1분 전, 재무 심사는 아침 스냅샷). 무엇이 언제
    것인지 화면마다 맨 위에 적습니다. 같은 출처를 여러 번 받았으면 **가장
    오래된** 시각을 적습니다 — 실제보다 새것처럼 보이지 않게.
    """
    now = time.time() if now is None else now
    today = dt.datetime.fromtimestamp(now, KST).date()
    chips, old, oldest_all = [], [], None
    for name, label in FETCH_LABELS.items():
        if name not in times:
            continue
        oldest, _newest = times[name]
        when = dt.datetime.fromtimestamp(oldest, KST)
        clock = (f"{when:%H:%M}" if when.date() == today
                 else f"{when.month}/{when.day:02d} {when:%H:%M}")
        age = max(0.0, now - oldest)
        if oldest_all is None or oldest < oldest_all[0]:
            oldest_all = (oldest, clock)
        if age >= FETCH_OLD_SEC:
            chip = (f'<span class="old">{label} {clock} '
                    f'<i>{_age_text(age)} 전</i></span>')
            old.append(chip)
        else:
            chip = f"<span>{label} {clock}</span>"
        chips.append(chip)
    if not chips:
        return ""
    # 11/19: 한 줄로 접습니다 — 휴대폰에서 이 줄이 여섯 줄을 차지해 본문을 밀어냈습니다.
    # 접힌 줄에는 **오래된 것만**(없으면 '모두 최근') 적고, 누르면 전부 나옵니다
    # (11/12 "모든 지표 언제 받았는지" 는 그대로 — 한 번 눌러서 봅니다).
    if old:
        head = f"<span>오래된 것 {len(old)}</span>" + "".join(old[:3])
        if len(old) > 3:
            head += f"<span>외 {len(old) - 3}</span>"
    else:
        head = f"<span>{len(chips)}개 모두 최근 (가장 이른 것 {oldest_all[1]})</span>"
    return ('<details class="dash-times"><summary><b>받은 시각</b>' + head + "</summary>"
            '<div class="dt-all">' + "".join(chips) + "</div></details>")


def _soft(loader, *args, default):
    """**기다리지 않는** 받기. 저장된 값이 있으면 그것, 없으면 default.

    없을 때는 뒤에서 받기 시작하고, swr 이 '받는 중' 으로 적어 둡니다 —
    화면 위 안내와 자동 다시 그리기가 그 기록을 씁니다. 요약처럼 '먼저
    보여야 하는 화면' 의 곁가지에만 씁니다: 느린 재무 하나가 첫 화면
    전체를 붙잡지 않게 하려는 것입니다.
    """
    peek = getattr(loader, "peek", None)
    if peek is None:                      # 테스트용 가짜 등 — 그냥 부릅니다
        return loader(*args)
    got = peek(*args)
    return default if got is None else got


def _soft_main(loader, use_demo: bool, *rest, what: str, secs: str = "10~20초"):
    """화면의 **본문** 데이터를 기다리지 않고 받습니다.

    저장된 값이 있으면 그 값을 돌려주고, 없으면 '받는 중' 안내를 그린 뒤
    None 을 돌려줍니다 (부른 쪽은 거기서 그리기를 멈춥니다). 받기가 끝나면
    화면이 자동으로 다시 그려집니다. 10년치 재무처럼 처음 한 번이 긴 것에
    씁니다 — 12초 동안 빈 화면에 붙잡혀 있는 대신 다른 곳을 볼 수 있습니다.
    """
    if use_demo:
        return loader(use_demo, *rest)
    got = _soft(loader, use_demo, *rest, default=None)
    if got is None:
        st.markdown(ui.render_notice(
            f"<b>{what}을(를) 받는 중입니다</b> — 처음 한 번은 {secs} 걸립니다. "
            "받으면 이 화면이 자동으로 채워집니다. 그동안 다른 화면을 봐도 "
            "받기는 계속됩니다."), unsafe_allow_html=True)
    return got


def _detect_signals(data: dict[str, dict[str, Quote]], use_demo: bool,
                    *, market: str = "all", soft: bool = False):
    """변화 감지 한 번. 요약 탭과 변화 감지 탭이 **같은 경로**를 씁니다.

    두 화면이 다른 결과를 보여주면 신뢰를 잃으므로 함수 하나로 모았습니다.
    반환: (신호 목록, 종목 목록, 추세, 공시, 오류 모음)
    오류 모음은 {"edgar": {...}, "dart": {...}, "trend": {...}} 입니다 —
    화면에 "무엇을 못 받았는지" 를 적어야 하므로 버리지 않고 넘깁니다.
    """
    instruments = config.filter_instruments(
        config.SECTION_WATCHLIST.instruments, market)

    docs = analysis_store.load_all(
        ANALYSIS_PATH, [i.analysis_key for i in instruments if i.analysis_key]
    )

    # EDGAR(미국) + DART(한국) 공시를 하나로 — 두 Filing 이 같은 속성을
    # 제공하므로 signals 는 구분하지 않습니다.
    # soft=True (요약·내 종목): 공시와 재고 추세를 **기다리지 않습니다.**
    # 아직 없으면 빈 값으로 그리고, 받는 대로 화면이 한 번 다시 그려집니다.
    # 데모에서는 기다릴 게 없으니 그대로 부릅니다.
    dfp = dart.key_fingerprint()
    if soft and not use_demo:
        filings, filing_errors = _soft(load_filings, use_demo, default=({}, {}))
        dart_filings, dart_errors = _soft(load_dart_disclosures, use_demo, dfp,
                                          default=({}, {}))
        kr_trends, trend_errors = _soft(load_inventory_trends, use_demo, dfp,
                                        default=({}, {}))
        us_trends, us_trend_errors = _soft(load_us_inventory_trends, use_demo,
                                           default=({}, {}))
    else:
        filings, filing_errors = load_filings(use_demo)
        dart_filings, dart_errors = load_dart_disclosures(use_demo, dfp)
        kr_trends, trend_errors = load_inventory_trends(use_demo, dfp)
        us_trends, us_trend_errors = load_us_inventory_trends(use_demo)
    merged_filings = {**filings, **dart_filings}
    trends = {**kr_trends, **us_trends}
    errors = {
        "edgar": filing_errors,
        "dart": dart_errors,
        "trend": {**trend_errors, **us_trend_errors},
    }

    quotes: dict[str, Quote] = {}
    for inst in instruments:
        q = pick_quote(inst, data)
        if q is not None:
            quotes[inst.symbol] = q

    thresholds = sig_mod.Thresholds(
        move_pct=config.SIGNAL_MOVE_PCT,
        drawdown_pct=config.SIGNAL_DRAWDOWN_PCT,
        extreme_pct=config.SIGNAL_EXTREME_PCT,
        earnings_days=config.SIGNAL_EARNINGS_DAYS,
        stale_days=config.SIGNAL_STALE_DAYS,
    )
    found = sig_mod.detect(instruments, quotes, docs, merged_filings,
                           thresholds=thresholds, trends=trends)
    return found, instruments, trends, merged_filings, errors


def render_signals_tab(data: dict[str, dict[str, Quote]], use_demo: bool,
                       *, market: str = "all") -> None:
    """변화 감지 — 뭘 봐야 하는지 알려주는 화면."""
    instruments = config.filter_instruments(
        config.SECTION_WATCHLIST.instruments, market)

    st.markdown(
        ui.render_section_head(
            "변화 감지",
            "새 공시 · 실적 임박 · 분석 노후화 · 비정상 등락 · 52주 위치",
            len(instruments),
        ),
        unsafe_allow_html=True,
    )

    # 요약 탭과 **같은 경로**를 씁니다 (_detect_signals). 두 화면이 다른 결과를
    # 보여주면 신뢰를 잃습니다.
    found, _inst, _trends, _filings, errs = _detect_signals(
        data, use_demo, market=market, soft=True)
    filing_errors = errs["edgar"]
    dart_errors, trend_errors = errs["dart"], errs["trend"]

    # 뉴스는 공시·급등락 신호가 잡힌 종목에만
    targets = tuple(sig_mod.news_targets(found, limit=config.NEWS_MAX_TICKERS))
    headlines = load_news(targets, use_demo)

    counts = sig_mod.summarize(found)
    st.markdown(ui.render_signal_summary(counts, len(found)), unsafe_allow_html=True)

    if filing_errors:
        with st.expander(f"EDGAR 조회 실패 {len(filing_errors)}건"):
            for ticker, err in filing_errors.items():
                st.markdown(f"**{ticker}** — {err}")
            st.caption(
                "SEC 는 API 키 대신 연락처가 담긴 User-Agent 를 요구합니다. "
                "config.py 의 EDGAR_USER_AGENT 에 본인 이메일을 넣으십시오."
            )

    all_dart_errors = {**dart_errors, **trend_errors}
    if all_dart_errors:
        key_ok, key_msg = dart.key_status()
        with st.expander(
            ("DART 인증키 미설정 — 한국 종목 공시·재고 지표 비활성"
             if not key_ok else f"DART 조회 실패 {len(all_dart_errors)}건")
        ):
            if not key_ok:
                st.markdown(
                    "**한국 종목(삼성전자·SK하이닉스) 공시 감지와 재고 지표에는 "
                    "DART 인증키가 필요합니다.** 무료입니다.\n\n"
                    "1. https://opendart.fss.or.kr 회원가입 (이메일 인증)\n"
                    "2. '인증키 신청/관리' → 신청\n"
                    "3. '오픈API 이용현황' 에서 40자리 키 확인\n"
                    "4. 환경변수로 설정한 뒤 앱 재시작\n"
                )
                st.code('export DART_API_KEY="40자리키"      # macOS/Linux\n'
                        'setx DART_API_KEY "40자리키"        # Windows',
                        language="bash")
                st.caption(
                    "키는 환경변수로만 받습니다 — config.py 에 적으면 압축 파일이나 "
                    "저장소에 섞여 나갑니다."
                )
            else:
                for code, err in all_dart_errors.items():
                    st.markdown(f"**{code}** — {err}")

    # ── 신호 목록 ────────────────────────────────────────────────────────────
    # 지금·이번 주는 펼쳐서, 참고는 접어서 — 화면이 할 일 목록으로 범람하지 않게
    urgent, fyi = sig_mod.split_by_urgency(found)
    cli = runner.cli_info()
    # 12/08: 같은 종목 카드가 여럿이면(새 공시 + 52주 위치) 관련 헤드라인 3줄이 카드마다
    # 똑같이 반복됐습니다 — 그 종목의 **첫 카드에만** 붙입니다. 뉴스를 받는 횟수는 그대로.
    news_shown: set = set()

    def draw(sig, slot) -> None:
        sym = sig.inst.symbol
        heads = None if sym in news_shown else headlines.get(sym)
        if heads:
            news_shown.add(sym)
        slot.markdown(
            ui.render_signal_card(sig, heads),
            unsafe_allow_html=True,
        )
        if not sig.prompt:
            return
        with slot.expander("Claude 에 물어볼 질문"):
            st.code(sig.prompt, language="text")
            st.caption("박스 우측 상단 복사 버튼으로 복사해 Claude 대화창에 붙여넣으십시오.")
            if (cli.available and not sig.aggregate
                    and sig.kind in ("new_filing", "stale", "never", "partial")
                    and sig.inst.analysis_key):
                st.caption(f"또는 이 화면 맨 아래 '공시 분석' 에서 {sig.inst.name} 를 바로 "
                           "실행할 수 있습니다.")

    for sig in urgent:
        draw(sig, st)

    if fyi:
        if urgent:
            st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)
        with st.expander(f"참고 {len(fyi)}건", expanded=not urgent):
            for sig in fyi:
                draw(sig, st)

    if not found:
        st.caption(
            "임계값은 config.py 에서 조절합니다 — "
            f"등락 ±{config.SIGNAL_MOVE_PCT:.0f}%, "
            f"낙폭 {config.SIGNAL_DRAWDOWN_PCT:.0f}%, "
            f"실적 D-{config.SIGNAL_EARNINGS_DAYS}, "
            f"노후화 {config.SIGNAL_STALE_DAYS}일."
        )

    # 한국 종목 안내는 DART 키가 실제로 있는지에 따라 달라집니다. 전에는
    # 키를 넣은 뒤에도 '키 발급이 필요합니다' 라고 계속 적혀 있었습니다.
    _kr_note = (
        "한국 종목(삼성전자·SK하이닉스)은 EDGAR 에 없어 <b>DART 오픈API</b> 로 "
        "따로 받아옵니다. "
        if dart.api_key() else
        "한국 종목(삼성전자·SK하이닉스)은 EDGAR 에 없어 공시 감지가 되지 "
        "않습니다 — <b>DART_API_KEY</b> 를 Secrets 에 넣으면 받아옵니다. "
    )
    st.markdown(
        ui.render_footnote(
            "공시는 SEC EDGAR 공개 API(키 불필요)에서 실시간으로 받아옵니다. "
            + _kr_note
            + "헤드라인은 제목과 링크만 가져오며, 공시나 급등락이 감지된 "
            "종목에만 붙습니다."
        ),
        unsafe_allow_html=True,
    )


def _render_phase(phase, trends: dict, track_groups: dict | None = None,
                  track_errors: dict | None = None, use_demo: bool = False) -> None:
    """국면 보드 + 체크리스트 · 이력 · 백테스트 · 트랙별 재고(접힘). 데모에서는
    trends={} 로 대조를 끕니다 — 가짜 재고 숫자로 대조하면 '기록과 다름' 이 거짓으로 뜹니다."""
    today = _today_kst()
    try:
        checks = cycle_phase.cross_check(phase, trends)
    except Exception:  # noqa: BLE001 - 대조가 실패해도 판정 기록은 보여줍니다
        checks = {}
    try:
        track_inv = cycle_phase.track_inventory(track_groups or {}, track_errors)
    except Exception:  # noqa: BLE001
        track_inv = {}
    st.markdown(
        ui.render_section_head(
            "사이클 국면",
            "4트랙 판정 기록 · 체크리스트 §5 규칙 · 재고 3항목은 공시와 자동 대조",
            None),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_phase_board(phase, today, checks, track_inv), unsafe_allow_html=True)
    if getattr(phase, "ok", False):
        n_auto = sum(1 for c in checks.values() if c.state != "unknown")
        diff = len(cycle_phase.disagreements(checks))
        label = (f"전환 체크리스트 10개 — 점등 {phase.lit_count}"
                 + (f" · 공시 대조 {n_auto}개" if n_auto else "")
                 + (f" · 기록과 다름 {diff}" if diff else ""))
        with st.expander(label, expanded=bool(diff)):
            st.markdown(ui.render_phase_checklist(phase, today, checks),
                        unsafe_allow_html=True)
        if phase.history:
            with st.expander(f"판정 이력 {len(phase.history)}건 — 최근 "
                             f"{phase.history[-1].as_of:%m/%d}", expanded=False):
                st.markdown(ui.render_phase_history(phase), unsafe_allow_html=True)
    if track_inv:
        with st.expander("트랙별 재고 — 낸드 · 레거시 대표 기업 (참고)", expanded=False):
            st.markdown(ui.render_track_inventory(track_inv, phase), unsafe_allow_html=True)
    bt = load_backtest()
    marker = "|".join(f"{k}:{t.latest.label}" for k, t in sorted((trends or {}).items())
                      if k.isdigit() and getattr(t, "latest", None))
    kr_bt, kr_bt_err = (({}, {}) if use_demo else
                        _soft(load_kr_backtest, False, dart.key_fingerprint(), marker,
                              default=(None, {})))
    with st.expander("체크리스트 백테스트 — 재고 규칙이 과거 피크에서 언제 켜졌나", expanded=False):
        st.markdown(ui.render_cycle_backtest(bt), unsafe_allow_html=True)
        if kr_bt is None:
            st.markdown(ui.render_notice(
                "<b>국내 2사(DART 2015~) 백테스트를 받는 중입니다</b> — 처음 한 번은 1분 안팎 "
                "걸립니다. 받으면 화면이 자동으로 채워집니다."), unsafe_allow_html=True)
        else:
            for code, res in kr_bt.items():
                st.markdown(ui.render_cycle_backtest(res), unsafe_allow_html=True)
            for code, err in (kr_bt_err or {}).items():
                st.caption(f"{code}: {err}")


def render_cycle_tab(use_demo: bool, *, market: str = "all") -> None:
    """재고 지표 — 반도체 사이클 레이어 2. 메모리 3사를 한 화면에서 비교."""
    # 이 화면만은 **시장 선택을 따르지 않습니다.** 메모리 재고 사이클은
    # 삼성전자·SK하이닉스·마이크론 셋을 나란히 놓아야 읽히는 지표입니다.
    # 한쪽을 숨기면 "하이닉스 재고가 늘었다" 가 업황인지 회사 사정인지
    # 구분이 안 됩니다. 분리가 목적이 아니라 비교가 목적인 화면입니다.
    kr_instruments = config.cycle_instruments()
    us_tickers = list(config.CYCLE_US_TICKERS)

    # 사이클 국면 — 판정 기록이 맨 위 (2026-11-16 "사이클 국면까지 표시").
    # 재고 공시와 대조하려면 아래에서 받는 재고 추세가 필요해서, 자리만 먼저
    # 잡고 추세를 받은 뒤에 채웁니다. 재고를 못 받아도 국면 판정은 보입니다.
    phase = load_phase()
    phase_box = st.container()

    st.markdown(
        ui.render_section_head(
            "재고 지표 (레이어 2)",
            "DART 분기보고서 + EDGAR XBRL 에서 DIO · 재고-매출 갭을 직접 계산",
            len(kr_instruments) + len(us_tickers),
        ),
        unsafe_allow_html=True,
    )
    with st.expander("판단 근거 — 이 화면이 사이클을 읽는 방법", expanded=False):
        st.markdown(ui.render_criteria_table(
            cycle.judgement_rules(),
            intro="재고 지표로만 봅니다. 출처는 DART 분기보고서(삼성전자 · SK하이닉스)와 "
                  "SEC EDGAR XBRL(마이크론)이고, 각 패널에 기준 분기가 적혀 있습니다. "
                  "기준선은 <code>cycle.py</code> 의 값입니다.",
            foot="한국 2사는 분기보고서가 분기말 45일 뒤에 나와 마이크론보다 한 분기 "
                 "늦을 수 있습니다. 판정은 읽는 순서를 정하는 용도이지 매매 신호가 "
                 "아닙니다."), unsafe_allow_html=True)
    if True:  # 메모리 사이클은 어느 시장에서 열어도 같은 화면입니다
        st.markdown(
            ui.render_footnote(
                "<b>이 화면은 시장과 무관하게 한·미를 함께 보여줍니다.</b> "
                "삼성전자·SK하이닉스·마이크론의 재고를 나란히 놓아야 "
                "업황인지 회사 사정인지 구분이 됩니다."),
            unsafe_allow_html=True,
        )

    kr_trends, kr_errors = load_inventory_trends(
        use_demo, dart.key_fingerprint())
    us_trends, us_errors = load_us_inventory_trends(use_demo)

    track_groups, track_errors = _soft(load_track_inventory, use_demo, default=({}, {}))
    with phase_box:
        _render_phase(phase, {} if use_demo else {**us_trends, **kr_trends},
                      track_groups, track_errors, use_demo)
        # 레이어 1 두 번째 출처 — 관세청 메모리 수출 단가 (2026-11-16)
        _cu, _cu_err = _soft(load_customs_memory, use_demo, customs_trade.key_fingerprint(),
                             default=(None, "받는 중입니다 — 받으면 자동으로 채워집니다"))
        with st.expander("레이어 1 교차 확인 — 관세청 메모리 수출 단가 ($/kg)",
                         expanded=False):
            st.markdown(ui.render_customs_unit(_cu, _cu_err), unsafe_allow_html=True)

    # 잠정실적 레이더 — 재고 지표는 정식 분기보고서가 있어야 계산되는데,
    # 영업(잠정)실적은 그보다 2주쯤 먼저 나옵니다. 그 사이 기간에 메모리
    # 사이클에 대한 가장 이른 확정 숫자라 재고 지표 **위에** 둡니다.
    # 이미 받아둔 공시 목록을 쓰므로 추가 네트워크 호출이 없습니다.
    _disc, _disc_err = load_dart_disclosures(use_demo, dart.key_fingerprint())
    # 공시 목록은 관심종목 한국 종목 전부(공시 분석 탭과 같이 씀)라서 메모리
    # 종목(config.CYCLE_STOCK_CODES)만 골라 씁니다 — 11/13 삼성증권 잠정실적이
    # 섞여 나오던 것 고침.
    _prelim = cycle.radar_for_codes(_disc, config.CYCLE_STOCK_CODES)
    _disc_err = {k: v for k, v in _disc_err.items()
                 if k in config.CYCLE_STOCK_CODES or not k.isdigit()}

    # 미국 쪽 — MU 는 8-K Item 2.02(Results of Operations)로 실적을 먼저
    # 냅니다. 한국의 영업(잠정)실적과 같은 성격이라 **같은 목록에** 둡니다 —
    # 메모리 3사를 한 화면에서 비교하는 게 이 탭의 목적입니다.
    _edgar, _edgar_err = load_filings(use_demo)
    _us_names = {"MU": "Micron"}
    for _tkr in config.CYCLE_US_TICKERS:
        _prelim.extend(cycle.prelim_from_filings(
            _edgar.get(_tkr, []), _tkr, name=_us_names.get(_tkr, _tkr)))

    _prelim.sort(key=lambda f: f.rcept_dt, reverse=True)
    _radar_err = {**_disc_err, **{k: v for k, v in _edgar_err.items()
                                  if k in config.CYCLE_US_TICKERS}}
    st.markdown(
        ui.render_section_head(
            "잠정실적 레이더",
            "영업(잠정)실적 + 8-K Item 2.02 — 정식 보고서보다 먼저 나오는 숫자",
            len(_prelim)),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_prelim_radar(_prelim[:8], errors=_radar_err),
                unsafe_allow_html=True)

    # 한국 반도체 수출 — 공시보다도 빠릅니다. 월초에 전월치가 나오므로
    # 분기 실적을 기다리지 않고 수요를 읽는 유일한 월간 지표입니다.
    # 미국만 볼 때도 의미가 있지만(마이크론 수요의 선행 지표), 출처가
    # 산업통상자원부라 '한국' 쪽에 둡니다.
    if True:  # 사이클 탭은 공통 — 한국 수출도 같이 봅니다
        _exp, _exp_err = load_kr_exports(use_demo)
        st.markdown(ui.render_kr_exports(_exp, error=_exp_err),
                    unsafe_allow_html=True)

    # 하이퍼스케일러 CapEx — 레이어 4, HBM 수요의 상류 (2026-11-16)
    _cx, _cx_err = _soft(load_hyperscaler_capex, use_demo,
                         default=(None, "받는 중입니다 — 받으면 자동으로 채워집니다"))
    st.markdown(
        ui.render_section_head(
            "하이퍼스케일러 CapEx (레이어 4)",
            "Microsoft · Alphabet · Amazon · Meta 유형자산 취득 — SEC EDGAR XBRL, 분기",
            None),
        unsafe_allow_html=True,
    )
    st.markdown(ui.render_capex(_cx, _cx_err), unsafe_allow_html=True)
    st.markdown(
        ui.render_footnote(
            "<b>공시 안의 숫자를 읽어오지 않습니다.</b> 공정공시 본문 표는 "
            "회사·분기마다 형식이 달라서, 파싱해 조용히 틀린 숫자를 보여주는 "
            "것보다 링크로 열어보는 쪽이 안전합니다. 미국(8-K)은 SEC 가 "
            "항목 번호를 주므로 제목을 대조하지 않고 <b>Item 2.02</b> 로 "
            "정확히 걸러냅니다. 재고 지표(아래)는 정식 분기보고서·10-Q 가 "
            "올라온 뒤에야 갱신됩니다."),
        unsafe_allow_html=True,
    )

    key_ok, key_msg = dart.key_status()
    if not key_ok and not use_demo:
        st.info(
            f"**한국 2사는 DART 인증키가 필요합니다.** {key_msg}\n\n"
            "무료 발급: https://opendart.fss.or.kr → 인증키 신청/관리 → "
            "오픈API 이용현황에서 40자리 키 확인 → 환경변수 `DART_API_KEY` 설정 후 재시작.\n\n"
            "**마이크론(MU)은 키 없이 EDGAR XBRL 로 바로 나옵니다** — 아래에서 확인하십시오.",
            icon="🔑",
        )

    st.markdown(
        ui.render_footnote(
            "DIO 절대값은 의미가 없습니다 — <b>자사 역사적 밴드 내 위치</b>가 신호입니다. "
            "그래서 수집한 분기들의 최소·중간값·최대를 기준선으로 함께 표시합니다. "
            "한국 2사는 분기보고서가 분기말 후 45일에 공시되므로 기준 분기가 헤드라인 "
            "실적보다 한 분기 뒤처집니다. 마이크론은 10-Q 가 더 빨라 더 최신입니다 — "
            "<b>3사의 기준 분기가 다를 수 있으니 비교할 때 각 패널의 '기준' 표기를 "
            "확인하십시오.</b>"
        ),
        unsafe_allow_html=True,
    )

    # 미국(키 불필요) 먼저 — 키가 없어도 뭔가는 보여야 합니다
    for ticker in us_tickers:
        trend = us_trends.get(ticker)
        if trend is None:
            st.markdown(
                ui.render_analysis_missing(
                    f"{ticker} 재고 지표",
                    us_errors.get(ticker, "수집되지 않았습니다."),
                    ticker, "inventory",
                ),
                unsafe_allow_html=True,
            )
            continue
        st.markdown(ui.render_inventory_panel(trend, cycle.checklist(trend)),
                    unsafe_allow_html=True)

    for inst in kr_instruments:
        trend = kr_trends.get(inst.symbol)
        if trend is None:
            st.markdown(
                ui.render_analysis_missing(
                    f"{inst.name} 재고 지표",
                    kr_errors.get(inst.symbol,
                                  "DART 인증키가 필요합니다 (환경변수 DART_API_KEY)."),
                    inst.symbol, "inventory",
                ),
                unsafe_allow_html=True,
            )
            continue
        st.markdown(ui.render_inventory_panel(trend, cycle.checklist(trend)),
                    unsafe_allow_html=True)

    all_errors = {**us_errors, **kr_errors}
    if all_errors:
        with st.expander(f"수집 실패 {len(all_errors)}건"):
            for code, err in all_errors.items():
                st.markdown(f"**{code}** — {err}")

    st.markdown(
        ui.render_footnote(
            "<b>한국 2사(DART)</b> — 계정은 XBRL 표준계정ID(ifrs-full_Inventories 등)를 "
            "1순위로 맞추고, 표준ID 가 없을 때만 계정명으로 폴백합니다. 기업마다 계정명이 "
            "달라(매출액 / 수익(매출액) / 영업수익) 계정명만으로 필터링하면 절반이 빠집니다. "
            "연결(CFS) 기준이며 재무정보 API 는 2015년 이후만 제공합니다.<br>"
            "<b>마이크론(EDGAR XBRL)</b> — us-gaap 태그 후보를 순서대로 시도하고, 같은 기간이 "
            "여러 공시에 반복 실리므로 제출일이 가장 늦은 보고만 남깁니다. 구간의 실제 "
            "일수를 쓰기 때문에 53주 회계연도(14주 분기)도 정확히 반영됩니다.<br>"
            "<b>재고 구성(원재료·재공품·완제품)은 이 경로로 받을 수 없습니다.</b> "
            "2026년 11월 삼성전자·SK하이닉스 실제 응답을 확인한 결과, 재고 관련 "
            "계정은 <code>ifrs-full_Inventories</code> 한 줄뿐이었습니다. 구성은 "
            "사업보고서 <b>주석</b>에 있고 DART 의 전체 재무제표 API 는 본표만 "
            "줍니다. 고장이 아니라 데이터가 없는 것이고, 추정하지 않습니다. "
            "DIO 는 정상 산출됩니다."
        ),
        unsafe_allow_html=True,
    )


_STATUS_STYLE = {
    "running":   ("🔄", "실행 중"),
    "done":      ("✅", "완료"),
    "failed":    ("❌", "실패"),
    "timeout":   ("⏱️", "시간 초과"),
    "cancelled": ("⛔", "중단됨"),
    "idle":      ("", ""),
}


def _render_job_panel(inst, kind: str, label: str, job: runner.Job, cli: runner.CliInfo,
                      *, hosted: bool = False) -> None:
    """한 종류 분석의 실행 버튼 + 상태를 그립니다.

    hosted=True 이고 claude 가 없으면(올려 둔 서버) **실행 버튼을 그리지 않습니다** —
    거기서는 영영 꺼져 있을 버튼입니다. 보여 줄 상태도 없으면(대기) 줄 자체를 안 그립니다.
    PC 에서는 예전 그대로입니다.
    """
    icon, status_text = _STATUS_STYLE.get(job.status, ("", job.status))
    hide_run = hosted and not cli.available and not job.is_running
    if hide_run and job.status == "idle":
        return

    cols = st.columns([1.4, 1, 1, 2.6])

    with cols[0]:
        if hide_run:
            pass
        elif job.is_running:
            st.button("중단", key=f"cancel_{inst.analysis_key}_{kind}",
                      use_container_width=True,
                      on_click=runner.cancel_job,
                      args=(ANALYSIS_PATH, inst.analysis_key, kind))
        else:
            disabled = not cli.available
            btn_label = "다시 실행" if job.status == "done" else "분석 실행"
            if st.button(btn_label, key=f"run_{inst.analysis_key}_{kind}",
                         type="primary" if not disabled else "secondary",
                         disabled=disabled, use_container_width=True):
                runner.start_job(
                    ANALYSIS_PATH, BASE_DIR,
                    inst.analysis_key, inst.name, kind,
                    max_turns=st.session_state.get("max_turns", runner.DEFAULT_MAX_TURNS),
                    permission_mode=st.session_state.get(
                        "permission_mode", runner.DEFAULT_PERMISSION_MODE),
                    skill_commands=st.session_state.get("skill_commands"),
                )
                st.rerun()

    with cols[1]:
        if status_text:
            st.markdown(f"<div style='padding-top:7px'>{icon} {status_text}</div>",
                        unsafe_allow_html=True)

    with cols[2]:
        elapsed = job.elapsed_sec
        if elapsed is not None and job.status != "idle":
            mins, secs = divmod(elapsed, 60)
            st.markdown(f"<div style='padding-top:7px;color:#898781'>{mins}분 {secs}초</div>",
                        unsafe_allow_html=True)

    with cols[3]:
        bits = []
        if job.cost_usd is not None:
            bits.append(f"비용 ${job.cost_usd:.2f}")
        if job.num_turns is not None:
            bits.append(f"{job.num_turns}턴")
        if bits:
            st.markdown(
                f"<div style='padding-top:7px;color:#898781'>{' · '.join(bits)}</div>",
                unsafe_allow_html=True)

    if job.is_running:
        st.caption("Claude Code 가 백그라운드에서 돌고 있습니다. "
                   "이 창을 닫아도 작업은 계속되고, 다시 열면 상태가 보입니다.")
        log = runner.read_log(ANALYSIS_PATH, inst.analysis_key, kind, tail_bytes=1500)
        if log:
            with st.expander("실행 로그 (마지막 부분)"):
                st.code(log, language="text")

    if job.status in ("failed", "timeout", "cancelled") and job.error:
        st.error(job.error, icon="⚠️")
        log = runner.read_log(ANALYSIS_PATH, inst.analysis_key, kind, tail_bytes=3000)
        if log:
            with st.expander("실행 로그 (마지막 부분)"):
                st.code(log, language="text")


def render_analysis_tab(*, embed: bool = False,
                        phone: bool = False) -> None:
    """공시 분석.

    phone=True 면 본문을 **DOM 에 아예 넣지 않습니다.** 접기만 해도 스크롤은
    짧아지지만 수십 KB 가 전송되고, 휴대폰에서 읽을 분량이 아닙니다.

    embed=True 는 '내 종목' 탭에 들어갈 때입니다. 분석 본문(종목당 50KB 넘는
    HTML 3개)을 그대로 펼치면 보유 종목 화면이 스크롤 수십 번 길이가 됩니다.
    그래서 **목록과 실행 버튼만 펼치고 본문은 접습니다** — 읽을 때 열면 됩니다.
    """
    instruments = config.analysis_instruments()
    cli = runner.cli_info()
    # 올려 둔 서버(claude 를 깔 수 없는 곳)인가 — 거기서는 실행 버튼 · 설치 안내를 숨깁니다
    hosted = (not cli.available) and runner.is_hosted()

    st.markdown(
        ui.render_section_head(
            "공시 분석",
            "Claude Code 헤드리스 실행 + 결과 뷰어",
            len(instruments),
        ),
        unsafe_allow_html=True,
    )

    # ── 실행 환경 상태 ────────────────────────────────────────────────────────
    if hosted:
        # 2026-11-25 사용자 승인: 서버에서는 꺼진 '분석 실행' 버튼 3개와 PC 설치
        # 안내를 아예 숨깁니다 ("자꾸 보이는데 어떻게 해결해?" — 서버에서는 해결할
        # 것이 없는 문구였습니다). 새 분석은 Claude 대화에서 만들어 올리는 것으로
        # 정했으므로 그 길만 한 줄로 적습니다. PC 에서는 아래 예전 안내 그대로.
        st.markdown(ui.render_notice(
            "<b>이미 만든 분석을 보는 곳입니다.</b> 새 분석 · 다시 분석은 "
            "Claude 대화에서 요청하면 여기에 올라옵니다."), unsafe_allow_html=True)
    elif not cli.available:
        # 2026-11-12 실제 화면: 설치 안내가 든 노란 경고 상자가 휴대폰에서
        # 화면 3분의 1(288px)을 차지했습니다. 배포한 서버에는 claude CLI 를
        # 깔 수 없으니 그 안내는 대부분의 경우 쓸모가 없습니다 — 한 줄로
        # 줄이고, 설치 방법은 PC 에서 돌릴 때만 필요하므로 접어 둡니다.
        # 2026-11-25: 접어 둔 설치 안내가 '고쳐야 할 오류' 로 읽혔습니다 ("자꾸
        # 보이는데 어떻게 해결해?"). 서버에서는 고칠 것이 없다는 것과, 새 분석을
        # 얻는 실제 길(Claude 대화에서 요청)을 먼저 적습니다.
        st.markdown(ui.render_notice(
            "<b>이 서버에서는 분석을 새로 실행할 수 없습니다</b> — 이미 만든 "
            "분석은 아래에서 그대로 볼 수 있습니다. 새 분석 · 다시 분석은 "
            "Claude 대화에서 요청하면 여기에 올라옵니다 (아래 '분석 실행' "
            "버튼은 PC 전용이라 꺼져 있습니다)."), unsafe_allow_html=True)
        with st.expander("PC 에서 직접 실행하려면 (이 서버에서는 해당 없음)",
                         expanded=False):
            st.markdown(
                "**서버에 올린 앱에서는 설치할 것도 고칠 것도 없습니다 — 오류가 "
                "아닙니다.** 아래는 이 앱을 내 PC 에서 직접 띄워 '분석 실행' "
                "버튼을 쓰려는 경우에만 필요한 안내입니다.\n\n"
                f"{cli.summary}\n\n"
                "설치 후에도 버튼이 비활성이면, 터미널에서 `claude` 를 한 번 "
                "실행해 로그인을 마치고 이 앱을 재시작하십시오.")
    else:
        st.caption(f"🔌 {cli.summary} · {cli.path}")

    docs = analysis_store.load_all(ANALYSIS_PATH, [i.analysis_key for i in instruments])
    jobs = runner.poll_all(ANALYSIS_PATH, [i.analysis_key for i in instruments])
    n_running = runner.running_count(jobs)

    if n_running:
        st.info(f"{n_running}건이 실행 중입니다. 완료되면 자동으로 아래에 반영됩니다.",
                icon="🔄")

    st.markdown(ui.render_analysis_index(instruments, docs), unsafe_allow_html=True)

    ready = [i for i in instruments if not docs[i.analysis_key].is_empty]
    if not ready and cli.available:
        st.info("아직 생성된 분석이 없습니다. 종목을 고르고 '분석 실행'을 누르십시오.",
                icon="📄")

    labels = [f"{i.name} ({i.analysis_key})" for i in instruments]
    chosen_label = st.selectbox("종목 선택", labels, index=0)
    inst = instruments[labels.index(chosen_label)]
    doc = docs[inst.analysis_key]

    # ── 일괄 실행 ─────────────────────────────────────────────────────────────
    if cli.available:
        run_all, _spacer = st.columns([1.6, 5])
        with run_all:
            if st.button("3종 모두 실행", key=f"runall_{inst.analysis_key}",
                         use_container_width=True):
                for kind in analysis_store.KIND_KEYS:
                    runner.start_job(
                        ANALYSIS_PATH, BASE_DIR,
                        inst.analysis_key, inst.name, kind,
                        max_turns=st.session_state.get("max_turns", runner.DEFAULT_MAX_TURNS),
                        permission_mode=st.session_state.get(
                            "permission_mode", runner.DEFAULT_PERMISSION_MODE),
                        skill_commands=st.session_state.get("skill_commands"),
                    )
                st.rerun()

    st.markdown(ui.render_analysis_header(inst, doc), unsafe_allow_html=True)

    for warn in doc.warnings:
        st.warning(warn, icon="⚠️")

    if doc.is_stale:
        st.warning(
            f"이 분석은 {doc.age_days}일 전({doc.generated})에 생성됐습니다. "
            + ("그 사이 실적 발표가 있었다면 Claude 대화에서 다시 분석을 요청하십시오."
               if hosted else "그 사이 실적 발표가 있었다면 다시 실행하십시오."),
            icon="🕒",
        )

    kind_tabs = st.tabs([analysis_store.kind_label(k) for k, _l, _d in analysis_store.KINDS])
    for tab, (kind, label, desc) in zip(kind_tabs, analysis_store.KINDS):
        with tab:
            st.caption(desc)
            _render_job_panel(inst, kind, label, jobs[(inst.analysis_key, kind)], cli,
                              hosted=hosted)

            body = doc.html.get(kind)
            if body:
                size_kb = len(body) / 1024
                if phone:
                    # DOM 에 넣지 않습니다 — 전송량을 아끼는 게 목적입니다
                    st.caption(
                        f"{label} 전문 {size_kb:,.0f}KB — 휴대폰 모드에서는 "
                        "싣지 않습니다. 화면 위쪽 표시 패널에서 끄시거나 컴퓨터에서 "
                        "보십시오."
                    )
                elif embed:
                    # 내 종목 탭에서는 접어둡니다. 분량을 먼저 알려줘
                    # 열지 말지 판단할 수 있게 합니다.
                    with st.expander(f"{label} 전문 보기 ({size_kb:,.0f}KB)",
                                     expanded=False):
                        st.markdown(ui.render_analysis_body(body),
                                    unsafe_allow_html=True)
                else:
                    st.divider()
                    st.markdown(ui.render_analysis_body(body),
                                unsafe_allow_html=True)
            elif not jobs[(inst.analysis_key, kind)].is_running:
                cmd = analysis_store.skill_command(kind, inst.analysis_key, inst.name)
                st.markdown(
                    ui.render_analysis_missing(label, cmd, inst.analysis_key, kind,
                                               hosted=hosted, name=inst.name),
                    unsafe_allow_html=True,
                )

    # 출처 목록은 본문을 읽을 때 쓰는 것이라, 내 종목 탭에서는 생략합니다
    if doc.sources and not embed:
        st.markdown(ui.render_analysis_sources(doc.sources), unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────────────────────────
# 설정 패널 (페이지 상단)
# ──────────────────────────────────────────────────────────────────────────────

def _pane(label: str, help_text: str = ""):
    """설정 묶음 하나. st.popover 가 있으면 그걸, 없으면 expander 를 씁니다.

    popover 는 버튼을 누르면 떠오르는 작은 패널이라 페이지를 밀어내지
    않습니다. Streamlit 버전에 따라 없을 수 있어 대체 경로를 둡니다.
    """
    pop = getattr(st, "popover", None)
    if pop is not None:
        try:
            return pop(label, help=help_text, use_container_width=True)
        except TypeError:
            return pop(label)
    return st.expander(label)


def _is_phone() -> bool:
    """브라우저가 휴대폰인가 — 요청 머리글의 User-Agent 로 봅니다.

    스트림릿은 화면 폭을 서버에 알려주지 않습니다. 그래서 폭이 아니라
    기기 종류로 판단합니다: 접는 휴대폰은 펼쳐도 'Mobile' 이라 휴대폰으로
    잡힙니다 (그쪽이 가벼워서 손해가 없습니다). 못 읽으면 False.
    """
    try:
        ua = str(st.context.headers.get("User-Agent", ""))
    except Exception:  # noqa: BLE001 - st.context 는 1.37 이상
        return False
    return any(k in ua for k in ("Mobile", "Android", "iPhone"))


def controls() -> dict:
    """설정을 **페이지 안**에 둡니다.

    전에는 전부 사이드바에 있었는데, 왼쪽을 접었다 폈다 해야 해서 번거롭고
    휴대폰에서는 화면을 가립니다. 한 줄에 묶고, 자주 안 쓰는 것은 버튼을
    눌러 펼치는 패널에 넣습니다. 매일 쓰는 건 '지금 갱신' 하나뿐입니다.
    """
    # 테마 전환을 없앴습니다 (2026-11-11). 두 벌을 유지하면 한쪽에서만
    # 깨지는 버그가 계속 생기고 둘 다 어중간해집니다 — 실제로 각주 태그,
    # 링크 색, 차트 대비가 전부 한쪽에서만 틀렸습니다. 하나를 제대로
    # 만드는 쪽을 골랐습니다.
    # 한 줄: 표시 · 데이터 · 진단 · 갱신. 2026-11-12 실제 앱(휴대폰 폭)에서
    # 보니 설정 버튼 셋과 갱신 버튼이 위아래로 쌓여 **화면 한 장**을 쓰고
    # 있었습니다 (스트림릿은 좁은 화면에서 칸을 쌓습니다). 표식(.dash-ctrlmark)
    # 을 넣어 두면 theme.build_native_rules 가 이 줄만은 쌓지 않게 합니다.
    # 2026-11-13 폰: "표시 · 데이터 · 진단 · 갱신 칸이 생각보다 많이 잡아먹는다" —
    # 넷이 화면 폭을 나눠 쓰던 것을 **작은 버튼 둘**(설정 · 갱신)로, 오른쪽에 붙입니다.
    # 표시 · 데이터 · 진단은 '설정' 한 패널 안의 세 묶음입니다 (기능은 그대로).
    c2, c5 = st.columns([1, 1])
    with c2:
        st.markdown('<div class="dash-ctrlmark"></div>', unsafe_allow_html=True)
        pane = _pane("설정", "표시 · 데이터 · 진단")
    c3 = c4 = c2

    def _sub(title: str):
        st.markdown(f"**{title}**")

    with c2:
        with pane:
            _sub("표시")
            # 등락 색상 고르기를 없앴습니다 (2026-11-12 "빼고 한국식으로 고정").
            # 상승 적색 · 하락 청색 하나만 씁니다. 쓰지 않는 선택지는 설정을
            # 길게 만들 뿐입니다.
            convention = "kr"
            phone = st.toggle(
                "휴대폰 모드", value=_is_phone(),
                help="무거운 것을 아예 싣지 않습니다 — 공시 분석 본문(수십 KB)과 "
                     "넓은 지표표를 생략합니다. 요약·시세·매크로는 그대로입니다. "
                     "휴대폰 브라우저로 열면 처음부터 켜져 있습니다.",
            )
            stack = st.toggle(
                "좁은 화면에서 표를 카드로", value=True,
                help="휴대폰처럼 좁은 화면에서 표의 한 줄을 카드 한 장으로 "
                     "세웁니다 (옆으로 밀 필요 없음). 끄면 표를 그대로 두고 "
                     "옆으로 밀어서 봅니다. 넓은 화면에는 영향이 없습니다.",
            )
            # 기본은 끕니다. 화면마다 '왜 이렇게 계산하는가' 문단이 먼저
            # 나와서 숫자가 한참 아래로 밀렸습니다 (2026-11-11 "허접하고
            # 획일적"). 0 건·실패처럼 꼭 읽어야 하는 문장은 꺼도 남습니다.
            show_notes = st.toggle(
                "설명 문구 표시", value=False,
                help="각 지표를 '왜 그렇게 보는가' 하는 설명을 숨깁니다. "
                     "익숙해지면 끄십시오 — 숫자만 남아 훨씬 빨리 읽힙니다.",
            )

    with c3:
        with pane:
            st.divider()
            _sub("데이터")
            use_demo = st.toggle(
                "데모 모드 (오프라인)", value=False,
                help="네트워크 없이 레이아웃만 확인합니다. 표시되는 숫자는 "
                     "실제 시세가 아닙니다.",
            )
            # 기본은 꺼 둡니다. 켜 두면 주기마다 화면 전체를 다시 그려서
            # (스피너·깜빡임) 보는 중에 답답합니다. 시세를 지켜볼 때만 켭니다.
            auto = st.toggle("자동 갱신", value=config.AUTO_REFRESH_DEFAULT)
            interval = config.AUTO_REFRESH_SEC
            if auto:
                interval = st.slider("갱신 주기 (초)", 10, 300,
                                     config.AUTO_REFRESH_SEC, step=10)
            fx_manual = st.number_input(
                "환율 수동 지정 (USD/KRW)", min_value=0.0,
                value=float(config.FX_OVERRIDE or 0.0), step=1.0,
                help="0 이면 실시간 환율(KRW=X)을 사용합니다.",
            )

    with c4:
        with pane:
            st.divider()
            _sub("진단")
            # 진단 패널 하나 때문에 앱 전체가 안 켜지면 안 됩니다.
            # 2026-11-11 에 tools/diagnose.py 가 낡았다는 이유로 여기서
            # AttributeError 가 났고, controls() 안이라 화면이 통째로
            # 비었습니다. 파일이 섞였을 때 **고칠 방법을 보여줄 화면**
            # 자체가 사라지는 게 제일 나쁩니다.
            try:
                render_diag_panel()
            except Exception as exc:  # noqa: BLE001
                st.error(
                    f"**진단 패널을 그리지 못했습니다** ({type(exc).__name__}). "
                    "`tools/` 안의 파일이 이 버전과 맞지 않을 수 있습니다. "
                    "화면 맨 위 경고에 적힌 파일을 다시 올리십시오. "
                    "나머지 화면은 그대로 씁니다.",
                    icon="⚠️",
                )
            st.divider()
            st.caption(
                "공시 분석 탭의 '분석 실행' 은 Claude Code 를 "
                "헤드리스(`claude -p`)로 띄워 실제 스킬을 돌립니다. "
                "실행마다 토큰 비용이 발생합니다."
            )
            st.session_state["max_turns"] = st.slider(
                "최대 턴 수", 10, 80, runner.DEFAULT_MAX_TURNS, step=5,
                help="에이전트 루프 상한. 낮추면 비용이 줄지만 분석이 중간에 "
                     "끊길 수 있습니다.",
            )
            st.session_state["permission_mode"] = st.selectbox(
                "권한 모드",
                ["dontAsk", "acceptEdits", "bypassPermissions"],
                index=0,
                help=(
                    "무인 실행이므로 승인 대기 없이 돌아야 합니다. "
                    "allowedTools 로 도구를 "
                    f"({runner.DEFAULT_ALLOWED_TOOLS}) 로 제한해 두었습니다. "
                    "bypassPermissions 는 가장 넓은 권한이므로 권장하지 "
                    "않습니다."
                ),
            )
            st.caption("**스킬 슬래시 명령** — 플러그인으로 설치했다면 접두어가 "
                       "붙습니다. 터미널에서 `claude` 실행 후 `/` 를 입력하면 "
                       "정확한 이름이 보입니다.")
            cmds: dict[str, str] = {}
            for kind, label, _desc in analysis_store.KINDS:
                cmds[kind] = st.text_input(
                    label, value=runner.SKILL_COMMANDS[kind],
                    key=f"skillcmd_{kind}",
                )
            st.session_state["skill_commands"] = cmds

    with c5:
        if st.button("갱신", use_container_width=True,
                     help="시세를 지금 다시 받습니다."):
            load_all.clear()
            load_fundamentals.clear()
            st.rerun()

    return {
        "convention": convention,
        "phone": phone,
        "stack": stack,
        "notes": show_notes,
        "demo": use_demo,
        "auto": auto,
        "interval": interval,
        "fx_override": fx_manual or None,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 본문
# ──────────────────────────────────────────────────────────────────────────────

#: 섹션별 로딩 안내. 모든 load_* 가 show_spinner=False 라 아무것도
#: 안 띄우면 멈춘 것처럼 보입니다. 첫 로딩(캐시 없음) 기준 체감 시간을
#: 적습니다 — 과소 표기하면 "고장났나" 싶어 새로고침하게 됩니다.
SECTION_LOADING = {
    "summary": "요약 — 시세·공포탐욕·VIX·FRED 를 불러옵니다 (처음 10~30초)",
    "holdings": "내 종목 — 시세와 공시를 불러옵니다 (처음 10~30초)",
    "briefing": "아침 브리핑 — 오늘 아침 글을 받습니다",
    "stock": "종목 상세 — 시세 · 공시 · 수급 · 차트를 한 종목에 모읍니다 (처음 10~30초)",
    "discover": "종목 발굴 — 아침 수집기가 심사해 둔 결과를 읽습니다",
    "screener": "거래 스크리너 — 아침 수집기가 심사해 둔 결과를 읽습니다",
    "picks": "후보 — 수집기 파일을 읽습니다",
    "basis": "근거 — 수집기 파일을 읽습니다",
    "timing": "차트 조건 — 수집기 파일을 읽습니다 (전체 목록은 처음 10~30초)",
    "paper": "실험 — 모의 매수 · 차트 전략 백테스트 기록을 읽습니다",
    "macro": "매크로 — FRED 13종·VIX·공포탐욕 (처음 10~20초)",
    "chart": "차트 조건 — 후보 종목의 1년 일봉 (처음 10~30초)",
    "research": "산업 리포트 — 증권사 리포트 목록 (처음 5~10초)",
    "semi_research": "반도체 리포트 — 산업·삼성전자·SK하이닉스 (처음 5~15초)",
    "calendar": "주요 일정 — FRED 발표일 · 배당 이력 (처음 5~15초)",
    "supply": "수급 — 종목별 외국인·기관 순매매 (처음 5~15초)",
    "earnings": "실적 — 분기 실적과 추정치 (처음 5~15초)",
    "sector_heat": "섹터 온도 — 업종 ETF 14개 일봉 (처음 10~20초)",
    "kr_flows": "뉴스 — 섹터 뉴스 (처음 10~20초)",
    "kr_filings": "공시 — 시장 전체 DART 주요 공시 (처음 10~30초)",
    "kr_macro": "한국 지표 — FRED 한국 계열 (처음 5~15초)",
    "us_flows": "물가·유동성 — FRED 물가 6 · 유동성 6 (처음 10~20초)",
    "us_news": "뉴스 — 미국 주제별 헤드라인 (처음 10~20초)",
    "valuation": "밸류에이션 — 스크리닝 결과로 역DCF 를 계산합니다 (처음 1~3분)",
    "cycle": "메모리 사이클 — 재고 추이를 받아옵니다 (처음 20~60초)",
}


# ──────────────────────────────────────────────────────────────────────────────
# 속도 — 동시에 받아 두기 · 측정
# ──────────────────────────────────────────────────────────────────────────────

def _ctx_initializer():
    """작업 스레드에 스트림릿 실행 문맥을 붙이는 함수. 못 구하면 None.

    문맥이 없어도 캐시 함수는 돌지만 로그에 경고가 찍힙니다. 스트림릿
    내부 경로라 버전에 따라 없을 수 있어 실패는 조용히 넘깁니다.
    """
    try:
        from streamlit.runtime.scriptrunner import (
            add_script_run_ctx, get_script_run_ctx)
        ctx = get_script_run_ctx()
    except Exception:  # noqa: BLE001
        return None
    if ctx is None:
        return None

    def init() -> None:
        try:
            add_script_run_ctx(threading.current_thread(), ctx)
        except Exception:  # noqa: BLE001
            pass
    return init


def _quotes_fn():
    """시세 받는 함수 — 세션 첫 화면만 새 시세를 잠깐(3초까지) 기다리고, 그 뒤 탭을 옮길 때는
    묵은 시세를 바로 쓰고 뒤에서 새로 받음 (11/13 17:56 "탭이 한 번에 안 넘어감")."""
    try:
        first = not st.session_state.get("_quotes_once")
    except Exception:  # noqa: BLE001
        first = True
    return load_all if first or not hasattr(load_all, "quick") else load_all.quick


def _section_jobs(section: str, market: str, use_demo: bool) -> dict:
    """화면별로 **서로 기다릴 필요 없는** 데이터 받기. 이름 → 함수.

    지문(key_fingerprint)은 여기서, 즉 주 스레드에서 미리 계산합니다 —
    세션에 넣은 임시 키가 스레드에서 안 보일 수 있습니다.
    """
    dfp, ffp = dart.key_fingerprint(), fred.key_fingerprint()
    qfn = _quotes_fn()
    jobs: dict = {"시세": lambda: qfn(use_demo)}
    if section == "summary":
        jobs.update({
            "미국 공시": lambda: load_filings(use_demo),
            "국내 공시": lambda: load_dart_disclosures(use_demo, dfp),
            "국내 재고 추세": lambda: load_inventory_trends(use_demo, dfp),
            "미국 재고 추세": lambda: load_us_inventory_trends(use_demo),
            "매크로": lambda: load_macro(use_demo, ffp),
        })
        if market == "kr":
            jobs["섹터 온도"] = lambda: load_sector_heat(use_demo)
        else:
            jobs["공포탐욕"] = lambda: load_feargreed(use_demo)
            jobs["VIX"] = lambda: load_vix(use_demo)
            jobs["미국 뉴스"] = lambda: load_us_news(use_demo)
        jobs.update({
            "전일 브리핑 (한국)": lambda: load_daily_brief("kr", use_demo),
            "전일 브리핑 (미국)": lambda: load_daily_brief("us", use_demo),
            "마감 기사": lambda: load_close_headlines(use_demo),
            "섹터 뉴스": lambda: load_sector_news(use_demo),
            "시황 리포트": lambda: load_research("market", use_demo),
            "발표 일정": lambda: load_release_dates(use_demo, ffp),
        })
    elif section == "kr_flows":
        jobs["섹터 뉴스"] = lambda: load_sector_news(use_demo)
    elif section == "kr_filings":
        jobs["주요 공시"] = lambda: load_market_filings(use_demo, dfp)
    elif section == "kr_macro":
        jobs["국내 지표"] = lambda: load_kr_macro(use_demo, ffp)
    elif section == "us_news":
        jobs["미국 뉴스"] = lambda: load_us_news(use_demo)
    elif section == "us_flows":
        jobs.update({
            "물가": lambda: load_inflation(use_demo, ffp),
            "유동성": lambda: load_liquidity(use_demo, ffp),
        })
    elif section == "cycle":
        jobs.update({
            "미국 공시": lambda: load_filings(use_demo),
            "국내 공시": lambda: load_dart_disclosures(use_demo, dfp),
            "국내 재고 추세": lambda: load_inventory_trends(use_demo, dfp),
            "미국 재고 추세": lambda: load_us_inventory_trends(use_demo),
            "수출": lambda: load_kr_exports(use_demo),
        })
    elif section == "macro":
        jobs.update({
            "매크로": lambda: load_macro(use_demo, ffp),
            "재무부 금리": lambda: load_treasury_curve(use_demo),
            "공포탐욕": lambda: load_feargreed(use_demo),
            "VIX": lambda: load_vix(use_demo),
            # 경제지표 줄의 '다음 발표 11/13' 에 씁니다 (화면은 기다리지 않음)
            "발표 일정": lambda: load_release_dates(use_demo, ffp),
        })
    elif section == "valuation":
        jobs.update({
            "미국 재무 심사": lambda: load_screens(use_demo),
            "국내 재무 심사": lambda: load_kr_screens(use_demo, dfp),
        })
    elif section == "sector_heat":
        jobs["섹터 온도"] = lambda: load_sector_heat(use_demo)
    elif section == "research":
        jobs["산업 리포트"] = lambda: load_research("industry", use_demo)
    elif section == "semi_research":
        jobs["반도체 리포트"] = lambda: load_semi_research(use_demo)
    elif section == "calendar":
        jobs["발표 일정"] = lambda: load_release_dates(use_demo, ffp)
        # 대상 목록은 함수 안에서 만듭니다 — 여기서는 '무엇을 받을지' 만 정하고
        # 실제 계산은 받는 순간에 (테스트도 이 함수를 따로 떼어 부릅니다).
        jobs["배당"] = lambda: load_dividends(
            tuple(t[0] for t in _dividend_targets(use_demo)), use_demo)
    elif section == "supply":
        jobs["수급"] = lambda: load_kr_flows(
            tuple(_kr_watch_codes(use_demo)), use_demo)
    elif section == "earnings" and market == "kr":
        jobs["분기 실적"] = lambda: load_kr_quarters(
            tuple(c for c in _kr_watch_codes(use_demo)
                  if c in _kr_my_codes(use_demo)), use_demo)
        jobs["주요 공시"] = lambda: load_market_filings(use_demo, dfp)
    elif section == "earnings":
        jobs["실적 (야후)"] = lambda: load_us_earnings(
            tuple(i.symbol for i in config.SECTION_WATCHLIST.instruments
                  if i.source == "yahoo"), use_demo)
    elif section == "briefing":
        jobs.update({
            "아침 브리핑": lambda: load_remote_briefings(use_demo),
            "전일 브리핑 (한국)": lambda: load_daily_brief("kr", use_demo),
            "전일 브리핑 (미국)": lambda: load_daily_brief("us", use_demo),
            "마감 기사": lambda: load_close_headlines(use_demo),
            "시황 리포트": lambda: load_research("market", use_demo),
        })
    elif section == "holdings":
        jobs["일봉 (차트 조건)"] = lambda: load_chart_rows(market, use_demo)
    elif section == "stock":
        jobs.update({
            "미국 공시": lambda: load_filings(use_demo),
            "국내 공시": lambda: load_dart_disclosures(use_demo, dfp),
            "발표 일정": lambda: load_release_dates(use_demo, ffp),
        })
        if market == "kr":
            jobs["수급"] = lambda: load_kr_flows(
                tuple(_kr_watch_codes(use_demo)), use_demo)
    elif section == "chart":
        jobs["일봉 (차트 조건)"] = lambda: load_chart_rows(market, use_demo)
    elif section == "screener" or (section == "discover" and market == "kr"):
        jobs.update({
            "국내 일봉": lambda: load_kr_vol_profiles(use_demo),
            "국내 지표": lambda: load_kr_value_rows(use_demo),
        })
    elif section == "discover":
        jobs["미국 재무 심사"] = lambda: load_screens(use_demo)
    return jobs


def _warm_market(market: str, use_demo: bool) -> bool:
    """이 시장의 **다른 섹션** 데이터를 뒤에서 미리 받아 둡니다.

    지금 화면을 다 그린 뒤에 부릅니다 — 화면을 기다리게 하지 않습니다.
    한 시장에 10분에 한 번만 돌고, 이미 저장된 값이 있으면 실제로 받지
    않습니다 (swr 이 저장 시간을 봅니다). 그래서 처음 한 번만 무겁고,
    그 뒤로 섹션 버튼을 누르면 저장된 값이 바로 나옵니다.

    데모 모드에서는 하지 않습니다 — 가짜 값을 미리 만들 이유가 없습니다.
    """
    if use_demo:
        return False
    jobs: dict = {}
    for sec in config.market_tab_keys(market):
        for name, fn in _section_jobs(sec, market, use_demo).items():
            jobs.setdefault(name, fn)
    # 다른 시장의 요약도 — 시장 버튼을 누르면 바로 나오게
    other = next((m for m in config.MARKETS if m != market), None)
    if other:
        for name, fn in _section_jobs("summary", other, use_demo).items():
            jobs.setdefault(f"{other}:{name}", fn)
    return swr.warm(f"market:{market}", jobs, every=600)


def _prefetch(section: str, market: str, use_demo: bool, log) -> None:
    """이 화면이 쓸 데이터를 **동시에** 받아 캐시에 넣어 둡니다.

    아래의 원래 코드는 바꾸지 않습니다 — 같은 함수를 다시 부르면 캐시에서
    바로 나옵니다. 여기서 실패한 것은 원래 경로에서 평소처럼 오류로
    보입니다. 그래서 이 함수가 통째로 실패해도 화면은 예전처럼(느리게)
    그려질 뿐입니다.
    """
    if use_demo:
        return
    try:
        # 요약·내 종목은 **3초만** 기다립니다. 그 안에 못 끝낸 것(재무·공시)은
        # 뒤에서 계속 받고, 화면은 있는 것으로 먼저 그립니다. 이 두 화면의
        # 곁가지는 기다리지 않는 받기(_soft)를 쓰므로 빈 채로 그려졌다가
        # 받는 대로 채워집니다. 다른 화면은 그 데이터가 본문이라 기다립니다.
        budget = PREFETCH_BUDGET if section in SOFT_SECTIONS else None
        perf.run_parallel(_section_jobs(section, market, use_demo), log,
                          initializer=_ctx_initializer(), budget=budget)
    except Exception:  # noqa: BLE001
        pass


#: 먼저 그리고 나중에 채우는 화면과, 그 화면이 처음에 기다려 주는 시간(초)
SOFT_SECTIONS = ("summary", "holdings", "valuation", "discover", "screener")
PREFETCH_BUDGET = 3.0
#: 이보다 묵은 값을 보여줬으면 화면 위에 알리고, 새 값이 오면 다시 그립니다
STALE_NOTICE_SEC = 300.0
#: 자동 다시 그리기 연속 한도 — 받기가 계속 실패해도 돌고 돌지 않게
AUTO_RERUN_MAX = 3


def _age_text(seconds: float) -> str:
    if seconds < 3_600:
        return f"{max(1, round(seconds / 60))}분"
    if seconds < 86_400:
        return f"{seconds / 3_600:.0f}시간"
    return f"{seconds / 86_400:.0f}일"


def _stale_notice(oldest: float, pending: list[str]) -> str:
    """화면 위 안내 한 줄 (없으면 빈 문자열)."""
    # 12/03 디자인 점검: 묵은 값만 있을 때는 화면 위에 적지 않습니다. 그때는 자동으로
    # 다시 그리지 않으므로(_refresh_watch 는 '받는 중' 일 때만) "화면이 자동으로 바뀝니다" 가
    # 맞지 않았고, 같은 사실이 바로 아래 '받은 시각 — 오래된 것 N' 과 화면 맨 아래 줄에
    # 이미 있습니다. 폰에서 이 두 줄(약 30px)이 본문을 밀어냈습니다.
    if not pending:
        return ""
    parts = []
    if oldest >= STALE_NOTICE_SEC:
        parts.append(f"<b>저장해 둔 값을 먼저 보여드립니다</b> (가장 오래된 것 "
                     f"{_age_text(oldest)} 전)")
    names = list(dict.fromkeys(SOFT_LABELS.get(n, n) for n in pending))
    parts.append("<b>받는 중:</b> " + " · ".join(names))
    return " — ".join(parts) + ". 새 값이 오면 화면이 한 번 자동으로 바뀝니다."


def _refresh_watch(waiting: bool, auto_on: bool) -> None:
    """묵은 값·빈 값으로 먼저 그렸으면, 새 값이 왔을 때 **한 번** 다시 그립니다.

    2초마다 '뒤에서 받던 것이 끝났나' 만 보는 작은 조각입니다. 끝났으면 화면
    전체를 다시 돌립니다. 받기가 계속 실패하면 끝없이 돌 수 있어 연속
    AUTO_RERUN_MAX 번까지만 합니다 (기다릴 게 없는 화면이 한 번 그려지면
    횟수는 0 으로 돌아갑니다). 자동 갱신을 켠 상태에서는 그쪽이 주기적으로
    다시 그리므로 따로 하지 않습니다.
    """
    if not waiting:
        st.session_state["_auto_reruns"] = 0
        return
    if auto_on or not hasattr(st, "fragment"):
        return
    count = int(st.session_state.get("_auto_reruns", 0))
    if count >= AUTO_RERUN_MAX:
        return
    armed = time.time()

    @st.fragment(run_every=2)
    def _watch() -> None:
        # 그리는 중에 한 번 바로 실행됩니다 — 그때는 넘어갑니다
        if time.time() - armed < 1.5 or swr.busy() > 0:
            return
        st.session_state["_auto_reruns"] = count + 1
        st.rerun()

    try:
        _watch()
    except Exception:  # noqa: BLE001 - 자동 다시 그리기는 있으면 좋은 것
        pass


def _peek_section(market: str) -> str:
    """지금 그릴 섹션 — 내비보다 먼저 데이터를 받으려고 미리 읽습니다."""
    ordered = config.market_tab_keys(market)
    moved = config.TAB_MOVED.get(market, {})
    cand = st.session_state.get(f"nav_{market}")
    cand = moved.get(cand, cand)
    if cand not in ordered:
        try:
            cand = st.query_params.get("s", "")
        except Exception:  # noqa: BLE001
            cand = ""
        cand = moved.get(cand, cand)       # 예전 주소(?s=discover 등) → 옮긴 탭 (11/13)
    return cand if cand in ordered else ordered[0]


def _mobile_nav(market: str, labels: dict) -> None:
    """폰 접는 메뉴 — 지금 탭 이름이 적힌 한 줄 버튼 → 누르면 묶음별 버튼 (st.popover).
    popover 가 없는 스트림릿이면 아무것도 안 그림(세로 메뉴가 그대로 보임 — CSS 가 :has 로 판단)."""
    pop = getattr(st, "popover", None)
    if pop is None:
        return
    cur = _peek_section(market)
    label = f"{config.where(cur, market)}   ·   다른 메뉴"
    try:
        box = st.container(key="mnav_bar")
    except TypeError:                      # key 를 못 받는 예전 스트림릿
        return
    with box:
        try:
            ctx = pop(label, use_container_width=True)
        except TypeError:
            ctx = pop(label)
        with ctx:
            _section_nav(market, labels, mobile=True)


def _nav_button(label: str, key: str, active: bool, on_click, args) -> None:
    kw = dict(key=key, type="primary" if active else "secondary",
              on_click=on_click, args=args)
    try:
        st.button(label, width="stretch", **kw)
    except TypeError:   # width 가 없는 예전 스트림릿
        st.button(label, use_container_width=True, **kw)


def _section_nav(market: str, labels: dict, *, mobile: bool = False) -> str:
    """왼쪽 메뉴 — **진짜 버튼**으로 그립니다. 지금 화면 key 를 돌려줍니다.

    2026-11-19: 버튼 하나가 화면 하나가 아니라 **메뉴(묶음) 하나**입니다 (16칸 → 7칸).
    메뉴를 누르면 그 메뉴의 첫 화면으로 가고, 메뉴 안의 다른 화면은 본문 위 안쪽 탭
    (_sub_nav)으로 고릅니다. 화면 key 와 주소(?s=)는 그대로입니다.

    2026-11-11: 라디오를 CSS 로 목록처럼 꾸몄는데 실제 앱에서는 버튼
    모양이 안 보였습니다. 스트림릿 버튼은 테마가 직접 그리므로
    테두리가 항상 보이고, 지금 메뉴는 묶음 색으로 채워집니다.
    """
    key = f"nav_{market}"
    groups = config.tab_groups(market)
    ordered = [k for _g, items in groups for k, _l in items]
    cur = _peek_section(market)
    st.session_state[key] = cur
    cur_gi = config.menu_of(market, cur)

    def pick(k: str) -> None:
        st.session_state[key] = k

    # 메뉴마다 옅은 색 (11/13) — 표식과 같은 칸에 규칙을 실어 요소를 늘리지 않습니다
    import theme  # noqa: PLC0415

    sfx = "_m" if mobile else ""          # 폰 접는 메뉴(11/13 19:43)는 버튼 key 를 따로
    st.markdown(f'<div class="{"dash-navmark-m" if mobile else "dash-navmark"}"></div>'
                f"<style>{theme.nav_group_css(market, groups, mobile=mobile)}</style>",
                unsafe_allow_html=True)
    for gi, (gname, items) in enumerate(groups):
        if not items:
            continue
        first = items[0][0]
        _nav_button(gname, f"navbtn_{market}_{first}{sfx}", gi == cur_gi, pick, (first,))
    try:
        if st.query_params.get("s") != cur:
            st.query_params["s"] = cur
    except Exception:  # noqa: BLE001
        pass
    return cur if cur in ordered else ordered[0]


def _sub_pick(market: str, wkey: str, keys: tuple) -> None:
    """안쪽 탭을 눌렀을 때 — 고른 화면을 내비 상태에 적습니다 (다음 실행이 그걸 읽음)."""
    val = st.session_state.get(wkey)
    if val in keys:
        st.session_state[f"nav_{market}"] = val


def _sub_nav(market: str, active: str) -> None:
    """본문 위 안쪽 탭 — 지금 메뉴에 화면이 둘 이상일 때만 (11/19).

    고른 칸을 다시 누르면 segmented_control 이 None 을 돌려주는데, 그때는 내비 상태를
    건드리지 않고(_sub_pick) 다음 실행에서 지금 화면으로 다시 맞춥니다.
    """
    groups = config.tab_groups(market)
    gi = config.menu_of(market, active)
    keys = tuple(k for k, _l in groups[gi][1]) if groups else ()
    if len(keys) < 2:
        return
    names = {k: config.subtab_label(k, market) for k in keys}
    wkey = f"subnav_{market}_{gi}"
    st.markdown('<div class="dash-submark"></div>', unsafe_allow_html=True)
    picker = getattr(st, "segmented_control", None)
    if picker is not None:
        try:
            if st.session_state.get(wkey) != active:
                st.session_state[wkey] = active
            picker("화면", list(keys), key=wkey, format_func=lambda k: names[k],
                   label_visibility="collapsed", on_change=_sub_pick,
                   args=(market, wkey, keys))
            return
        except Exception:  # noqa: BLE001 - 위젯 인자는 버전마다 다릅니다
            pass
    rkey = wkey + "_r"
    if st.session_state.get(rkey) != active:
        st.session_state[rkey] = active
    st.radio("화면", list(keys), horizontal=True, key=rkey,
             format_func=lambda k: names[k], label_visibility="collapsed",
             on_change=_sub_pick, args=(market, rkey, keys))


def _peek_market() -> str:
    """제목줄에 적을 시장. 전환 위젯보다 **먼저** 그려지므로 세션·주소에서
    미리 읽습니다. 위젯을 누르면 스트림릿이 새 값을 세션에 넣고 처음부터
    다시 돌리므로 여기서 읽는 값이 곧 화면의 값입니다."""
    keys = list(config.MARKETS)
    for cand in (st.session_state.get("market"),
                 st.session_state.get("_market_last")):
        if cand in keys:
            return cand
    try:
        m = st.query_params.get("m", "")
    except Exception:  # noqa: BLE001
        m = ""
    return m if m in keys else config.DEFAULT_MARKET


def _market_switch() -> str:
    """한국 / 미국 — 화면 맨 위의 큰 전환. 고른 값을 돌려줍니다.

    **주소창에 남깁니다** (?m=kr). 새로고침해도, 휴대폰 홈 화면에 즐겨찾기를
    걸어도 마지막에 본 시장으로 열립니다. 세션 상태만 쓰면 새로고침할
    때마다 기본값으로 돌아갑니다.
    """
    keys = list(config.MARKETS)
    if "market" not in st.session_state:
        try:
            from_url = st.query_params.get("m", "")
        except Exception:  # noqa: BLE001 - 구버전 스트림릿
            from_url = ""
        st.session_state["market"] = (from_url if from_url in keys
                                      else config.DEFAULT_MARKET)

    st.markdown('<div class="dash-marketmark"></div>', unsafe_allow_html=True)
    last = st.session_state.get("_market_last")
    if last not in keys:
        last = st.session_state.get("market")
    if last not in keys:
        last = config.DEFAULT_MARKET

    # **'위젯이 없다' 와 '위젯이 None 을 돌려줬다' 를 구분합니다.**
    # segmented_control 은 이미 고른 칸을 다시 누르면 선택이 풀려 None 을
    # 돌려줍니다. 전에는 그걸 '위젯이 없다' 로 읽고 라디오로 내려갔다가,
    # 세션의 None 으로 index 를 찾다 ValueError 로 앱이 죽었습니다.
    # 휴대폰에서 '한국 시장' 을 두 번 누르면 그렇게 됩니다.
    picker = getattr(st, "segmented_control", None)
    used_picker = False
    choice = None
    if picker is not None:
        try:
            choice = picker(
                "시장", keys, key="market",
                format_func=lambda k: f"{config.MARKETS[k]} 시장",
                label_visibility="collapsed",
            )
            used_picker = True
        except Exception:  # noqa: BLE001 - 위젯 인자는 버전마다 다릅니다
            used_picker = False
    if not used_picker:
        choice = st.radio("시장", keys, horizontal=True, key="market_r",
                          index=keys.index(last),
                          format_func=lambda k: f"{config.MARKETS[k]} 시장",
                          label_visibility="collapsed")
    # 선택이 풀렸으면 직전 시장을 유지합니다 — 빈 화면을 만들지 않습니다.
    if choice not in keys:
        choice = last
    st.session_state["_market_last"] = choice
    try:
        if st.query_params.get("m") != choice:
            st.query_params["m"] = choice
    except Exception:  # noqa: BLE001
        pass
    return choice


def render_body(opts: dict) -> None:
    log = perf.RunLog()
    swr.reset_stale_served()
    # 서버가 막 깨어났으면(값이 하나도 없으면) 아침 수집기가 올려 둔
    # 스냅샷부터 읽습니다. 프로세스마다 한 번, 최대 4초. 그 뒤의 받기들은
    # 스냅샷 값을 '묵은 값' 으로 바로 쓰고 뒤에서 새로 받습니다.
    if not opts["demo"]:
        seed = log.measure("스냅샷", swr.load_seed_from, config.SEED_URL)
        if seed and seed.get("loaded"):
            st.session_state["_seed_note"] = seed
    # 시세와 이 화면의 데이터를 **동시에** 받기 시작합니다. 전에는 시세 →
    # 공시 → 재고 → 섹터 → 매크로를 한 줄로 기다렸습니다.
    _m = _peek_market()
    _prefetch(_peek_section(_m), _m, opts["demo"], log)
    _qfn = _quotes_fn()
    data = log.measure("시세", _qfn, opts["demo"]) if not log.items \
        else _qfn(opts["demo"])
    st.session_state["_quotes_once"] = True
    fx = resolve_fx(data.get("yahoo", {}), opts["fx_override"])

    now_kst = dt.datetime.now(KST)
    now_et = now_kst.astimezone(ET)
    clock = (
        f"KST {now_kst:%Y-%m-%d %H:%M:%S} · ET {now_et:%H:%M} · "
        f"USD/KRW {ui.fmt_num(fx.usdkrw, 2)}"
    )

    st.markdown(
        ui.render_topbar(
            "주식 대시보드", "내 종목 · 후보 · 시장 · 반도체", clock,
            market_label=f"{config.MARKETS.get(_peek_market(), '')} 시장"),
        unsafe_allow_html=True,
    )
    # 묵은 값·받는 중 안내가 들어갈 자리. 무엇을 묵은 값으로 그렸는지는 화면을
    # 다 그려야 알 수 있어서, 자리만 잡아 두고 끝에서 채웁니다.
    stale_slot = st.empty()

    if opts["demo"]:
        st.warning(
            "**데모 모드입니다.** 화면의 모든 숫자는 레이아웃 확인용 가짜 값이며 "
            "실제 시세가 아닙니다. 화면 위쪽 표시 패널에서 데모 모드를 끄십시오.",
            icon="⚠️",
        )

    if fx.usdkrw is None and not opts["demo"]:
        st.info(
            "USD/KRW 환율을 가져오지 못해 원화 환산과 괴리율이 표시되지 않습니다. "
            "화면 위쪽 표시 패널에서 환율을 수동 지정할 수 있습니다.",
            icon="ℹ️",
        )

    labels = dict(config.tab_labels())

    # ── 시장 — 최상위 축 ───────────────────────────────────────────────
    # 전에는 내비 맨 아래 작은 라디오였고 기본값이 '전체' 라 아무것도
    # 갈리지 않았습니다. 이제는 **가장 먼저** 고르고, 고른 시장에 따라
    # 왼쪽 섹션 목록 자체가 바뀝니다.
    market = _market_switch()
    opts["market"] = market
    labels = config.market_labels(market)      # 시장마다 다른 탭 이름 (미국 '차트', 11/13)

    # 시장 띠 — 어느 섹션을 보든 맨 위에 지수·환율·선물 숫자 6개.
    try:
        st.markdown(ui.render_market_strip(
            [(label, inst, pick_quote(inst, data))
             for inst, label in config.strip_instruments(market)]),
            unsafe_allow_html=True)
    except Exception:  # noqa: BLE001 - 띠가 실패해도 본문은 그립니다
        pass

    # st.tabs 는 보이지 않는 탭의 본문까지 전부 실행합니다 — 그래서
    # 선택한 섹션 하나만 실행하는 세로 내비를 씁니다.
    # 폰(11/13 19:43 사용자 승인 "메뉴를 한 줄로 접기"): '묶음 › 지금 탭 ▾' 한 줄을 누르면 메뉴가
    # 펼쳐짐. PC 에서는 이 줄을 숨기고 왼쪽 세로 메뉴를, 폰에서는 세로 메뉴를 숨김 (theme ⑦)
    _mobile_nav(market, labels)
    nav_col, body_col = st.columns([1, 5], gap="medium")

    with nav_col:
        active = _section_nav(market, labels)

    with body_col:
        # 지금 묶음의 색을 본문에 넘기고(구역 제목 띠), 맨 위에 '묶음 › 섹션' 을 적습니다
        _groups = config.tab_groups(market)
        _gi = next((i for i, (_g, items) in enumerate(_groups)
                    if any(k == active for k, _l in items)), 0)
        _multi = bool(_groups) and len(_groups[_gi][1]) > 1
        # 구역 제목 띠의 색 — 메뉴 색이 기본, '차트 조건 · 거래 스크리너 · 실험' 은 화면마다 따로
        st.markdown(
            f"<style>{theme.group_vars_css(_gi)}{theme.kind_vars_css(active)}</style>"
            f'<div class="dash-crumb{"" if _multi else " solo"}">'
            f'<span>{_groups[_gi][0] if _groups else ""}{" ›" if _multi else ""}</span>'
            f'{config.subtab_label(active, market) if _multi else ""}</div>',
            unsafe_allow_html=True)
        # 안쪽 탭 — 메뉴 안의 다른 화면 (11/19, 메뉴 16칸 → 7칸)
        _sub_nav(market, active)
        _kinds = ui.render_screen_kinds(
            active, [k for k, _l in _groups[_gi][1]] if _groups else [])
        if _kinds:
            st.markdown(_kinds, unsafe_allow_html=True)
        if opts["demo"]:
            st.markdown(ui.render_demo_banner(), unsafe_allow_html=True)

        # 이 화면의 값들을 언제 받았는지 적을 자리 — 다 그린 뒤에 채웁니다
        times_slot = st.empty()

        with st.spinner(SECTION_LOADING.get(active, "불러오는 중…")):
            if active == "summary":
                render_summary_tab(data, fx, opts["demo"], market=market)
            elif active == "holdings":
                render_holdings_tab(data, fx, opts["demo"], opts["phone"],
                                    market=market)
            elif active == "briefing":
                render_briefing_tab(opts["demo"])
                # 전일 장 숫자 — 11/19 요약에서 이리로 (아침 브리핑은 글, 이건 일봉 숫자)
                _render_daily_briefs(opts["demo"], market)
            elif active == "stock":
                render_stock_tab(data, fx, opts["demo"], market=market)
            elif active == "discover":
                render_discover_tab(opts["demo"], market=market)
            elif active == "screener":
                render_screener_tab(opts["demo"], market=market)
            elif active == "picks":
                render_picks_tab(opts["demo"], market=market)
            elif active == "basis":
                render_basis_tab(data, fx, opts["demo"], opts["phone"], market=market)
            elif active == "timing":
                render_timing_tab(opts["demo"], market=market)
            elif active == "paper":
                render_lab_tab(opts["demo"], market=market)
            elif active == "valuation":
                render_valuation_tab(data, fx, opts["demo"], opts["phone"],
                                     market=market)
            elif active == "chart":
                render_chart_tab(opts["demo"], market=market)
            elif active == "calendar":
                render_calendar_tab(data, opts["demo"], market=market)
            elif active == "research":
                render_research_tab(opts["demo"])
            elif active == "semi_research":
                render_semi_research_tab(opts["demo"])
            elif active == "supply":
                render_supply_tab(opts["demo"])
            elif active == "earnings":
                render_earnings_tab(opts["demo"], market=market)
            elif active == "sector_heat":
                render_sector_heat_tab(opts["demo"])
            elif active == "kr_flows":
                _flows_korea(opts["demo"])
            elif active == "kr_filings":
                render_kr_filings_tab(opts["demo"])
            elif active == "kr_macro":
                render_kr_macro_tab(opts["demo"])
            elif active == "us_flows":
                _flows_us(opts["demo"])
            elif active == "us_news":
                render_us_news_tab(opts["demo"])
            elif active == "macro":
                render_macro_tab(data, fx, opts["demo"], market=market)
            elif active == "cycle":
                render_cycle_tab(opts["demo"], market=market)
            else:
                section = config.SECTION_BY_KEY.get(active)
                if section is not None:
                    render_section(section, data, fx, market=market)

    # 무엇이 느린지 **숫자로** 남깁니다. "느리다" 를 고치려면 어디가
    # 느린지부터 알아야 합니다.
    if not opts["demo"]:
        try:
            fetched = _fetched_line(swr.served_times())
            if fetched:
                times_slot.markdown(fetched, unsafe_allow_html=True)
        except Exception:  # noqa: BLE001 - 곁가지가 화면을 막으면 안 됩니다
            pass
    stale = swr.stale_served()
    oldest, pending = swr.stale_report()
    line = log.summary_line()
    if stale:
        line += (f" · 직전 값으로 먼저 보여준 것 {len(stale)}건 "
                 "(뒤에서 새로 받는 중)")
    st.markdown(ui.render_notice(line), unsafe_allow_html=True)
    notice = _stale_notice(oldest, pending)
    if notice:
        stale_slot.markdown(ui.render_notice(notice, wide=True), unsafe_allow_html=True)
    # 자동 다시 그리기는 '받는 중'(요약 · 내 종목의 곁가지)일 때만 — 묵은 값만으로는 하지 않음.
    # 2초마다 도는 조각이 탭 누름과 겹치면 한 번에 안 넘어가는 것처럼 보였음 (11/13 17:56)
    _refresh_watch(bool(pending), bool(opts.get("auto")))

    # 다른 섹션 미리 받기 — 화면을 다 그린 **뒤**에 시작합니다
    try:
        _warm_market(market, opts["demo"])
    except Exception:  # noqa: BLE001 - 미리 받기 실패가 화면을 막으면 안 됩니다
        pass

    # 고지 문구 — 전에는 사이드바 맨 아래 있었는데 사이드바를 없앴습니다.
    # 본문 끝이 제자리입니다: 읽고 난 뒤에 보여야 합니다.
    st.markdown(
        ui.render_footnote(
            "정보 제공 목적이며 투자 판단의 근거가 아닙니다. 시세는 지연될 수 "
            "있고, 사용하는 데이터 소스는 어느 것도 공식 API 가 아닙니다."
        ),
        unsafe_allow_html=True,
    )


def _force_light_theme() -> None:
    """설정 파일 없이도 밝은 테마로 — 스트림릿의 테마 값을 코드에서 정합니다.

    2026-11-12 실제 앱 확인: .streamlit/config.toml 이 적용되지 않고
    있었습니다 (마지막 줄이 `fals` 로 잘려 문법 오류). 그러면 스트림릿은
    보는 기기의 다크/라이트 설정을 따라가고, 다크 모드 휴대폰에서는 기본
    부품의 흰 글자가 밝은 바탕에 묻혀 안 보였습니다 (차트 조건 화면에서
    31곳). 색은 theme.build_native_rules 가 CSS 로도 고정하지만, 여기서
    테마 자체를 바꿔 두면 CSS 가 닿지 않는 부품(떠오르는 메뉴 등)까지
    맞습니다. 스트림릿 내부 기능이라 실패하면 조용히 넘어갑니다.
    """
    try:
        from streamlit import config as _stcfg  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return
    changed = False
    for name, value in buildstamp.EXPECTED_THEME.items():
        option = f"theme.{name}"
        try:
            if _stcfg.get_option(option) != value:
                _stcfg.set_option(option, value)
                changed = True
        except Exception:  # noqa: BLE001
            return
    # 처음 한 번은 이미 옛 테마로 화면이 시작됐으므로 다시 그립니다.
    if changed and not st.session_state.get("_theme_forced"):
        st.session_state["_theme_forced"] = True
        try:
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            if type(exc).__name__ in ("RerunException", "StopException"):
                raise


def main() -> None:
    st.set_page_config(
        page_title="주식 대시보드",
        page_icon="📈",
        layout="wide",
        # 사이드바를 더 쓰지 않습니다 — 설정은 controls() 가 페이지 안에
        # 그립니다. 접었다 폈다 하는 동작이 번거롭고 휴대폰에서는 화면을
        # 가렸습니다.
        initial_sidebar_state="collapsed",
    )

    # 화면에 찍히는 모든 문구에서 인증키를 지웁니다. 이 앱은 주소만 알면
    # 누구나 볼 수 있고, 연결 실패 문구에는 요청 주소가 통째로 들어옵니다.
    safe.guard_streamlit(st)
    # 여기까지 왔으면 import 가 전부 새 파일로 끝난 것입니다 — 이 묶음을
    # '정상 시작한 묶음' 으로 적어, 다음부터는 모듈을 내보내지 않습니다.
    sys._dash_build = _build_id()
    _force_light_theme()

    # 파일 버전 검사를 **가장 먼저** 합니다. 일부만 올라간 상태면 아래
    # 코드가 AttributeError 로 죽는데, Streamlit Cloud 는 오류 본문을 가려서
    # 어느 파일인지 알 수 없습니다. 죽기 전에 파일 이름을 말해 줍니다.
    try:
        _check = getattr(buildstamp, "verify_cached", buildstamp.verify)
        _build = _check(BASE_DIR)
    except Exception:  # noqa: BLE001 - 검사가 앱을 막으면 안 됩니다
        _build = None
    if _build is not None and not _build.ok:
        st.markdown(ui.render_build_warning(_build), unsafe_allow_html=True)

    opts = controls()
    st.markdown(build_css(opts["convention"], stack=opts.get("stack", True)),
                unsafe_allow_html=True)
    if not opts.get("notes", True):
        # Streamlit 의 본문 컨테이너에 클래스를 걸 수 없어서, 설명 문구를
        # 숨기는 규칙을 전역으로 한 번 더 주입합니다. build_css 의 서명을
        # 바꾸지 않으려는 것입니다 — 테스트와 미리보기가 그걸 씁니다.
        st.markdown(
            "<style>.dash-footnote:not(.dash-notice),.dash-check-detail"
            "{display:none}</style>",
            unsafe_allow_html=True,
        )

    if opts["auto"] and hasattr(st, "fragment"):
        # Streamlit 1.37+ : 지정 주기마다 이 조각만 다시 실행합니다.
        @st.fragment(run_every=opts["interval"])
        def _auto() -> None:
            render_body(opts)

        _auto()
    else:
        render_body(opts)
        if opts["auto"]:
            st.caption(
                "자동 갱신에는 Streamlit 1.37 이상이 필요합니다. "
                "`pip install -U streamlit` 후 다시 실행하거나 '지금 갱신'을 누르십시오."
            )


if __name__ == "__main__":
    main()
