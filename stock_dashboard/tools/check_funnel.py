"""깔때기 · 오늘 볼 종목 점검 — data 브랜치 파일로 화면과 같은 규칙을 다시 셉니다.

    python tools/check_funnel.py              # git 의 data 브랜치에서 읽음 (git fetch origin data:data 먼저)
    python tools/check_funnel.py --dir 경로    # 받아 둔 JSON 폴더에서 읽음

나오는 것 (시장마다): 후보 → 품질 통과(화면 규칙) → 가격 내역 → 오늘 볼 종목.
'틀림' 줄이 하나라도 나오면 종료 코드 1 — 아래 검사:
  · 오늘 볼 종목의 모든 종목이 품질 통과 집합 안에 있다
  · 오늘 볼 종목의 모든 종목에 가격 판정이 붙어 있다 (가격 높음도 빠지지 않는다)
  · 국내 품질 통과 종목은 전부 깔때기 파일에 가격 · 차트 줄이 있다 (미리 계산 범위 안)
  · 순위에서 같은 비율 · 같은 통과 수끼리는 선행 EPS 90일이 큰 순
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import buffett  # noqa: E402
import chart_signals  # noqa: E402
import funnel  # noqa: E402
import integrate  # noqa: E402
import kr_screen  # noqa: E402
import universe  # noqa: E402

FILES = ("universe_us", "funnel_us", "funnel_kr", "chart_us", "chart_kr", "universe_kr")


def load(name: str, folder: str | None) -> dict:
    if folder:
        with open(os.path.join(folder, f"{name}.json"), encoding="utf-8") as fh:
            return json.load(fh)
    out = subprocess.run(["git", "show", f"data:{name}.json"], cwd=HERE,
                         capture_output=True, check=True)
    return json.loads(out.stdout)


def check_market(market: str, d: dict) -> list[str]:
    bad: list[str] = []
    screens = (d["universe_us"] if market == "us" else d["funnel_kr"]).get("screens") or []
    frows = {r["t"].replace(".", "-"): r for r in d[f"funnel_{market}"].get("rows") or []}
    quality = funnel.quality_tickers(screens, market)
    scs = [x for x in (buffett.from_summary(s) for s in screens) if x and x.ok]
    print(f"\n[{market.upper()}] 심사 {len(screens)} · 재무 받음 {len(scs)} · "
          f"품질 통과(화면 규칙) {len(quality)} · 깔때기 파일 줄 {len(frows)}")
    if market == "kr":
        old = sum(1 for x in scs if buffett.passes(x, 7, by_ratio=True))
        held = sum(1 for x in scs if buffett.held_back_kr(x))
        print(f"  예전 규칙(판정 중 7/9) {old} · 증거 부족 보류 {held}")
    missing = sorted(quality - set(frows))
    if missing:
        bad.append(f"{market}: 품질 통과인데 깔때기 줄이 없음 {missing[:10]}")
    b = funnel.breakdown([frows.get(t) for t in quality])
    print("  " + funnel.breakdown_text(b, len(quality)).replace("<b>", "").replace("</b>", ""))

    # 순위 — 동점끼리 EPS 순
    eps = {t: ((r.get("f") or {}).get("c90")) for t, r in frows.items()}
    ranked = buffett.rank_with_eps([x for x in scs if x.ticker.replace(".", "-") in quality],
                                   {k.replace("-", "."): v for k, v in eps.items()} | eps)
    for a, c in zip(ranked, ranked[1:]):
        if (a.judged_ratio, a.passed_count) == (c.judged_ratio, c.passed_count):
            ea, ec = eps.get(a.ticker.replace(".", "-")), eps.get(c.ticker.replace(".", "-"))
            if ea is None and ec is not None or (ea is not None and ec is not None and ea < ec):
                bad.append(f"{market}: 동점 정렬 어긋남 {a.ticker}({ea}) 앞 {c.ticker}({ec})")

    # 오늘 볼 종목
    items = d[f"chart_{market}"].get("rows") or []
    rows = [r for r in (chart_signals.row_from_dict(x) for x in items) if r is not None]
    new = {str(x.get("ticker")) for x in items if x.get("new")}
    semis = {str(x.get("ticker")) for x in items if x.get("s")}
    picks = chart_signals.today_picks(rows, quality, set(), semis, new)
    loose = chart_signals.today_picks(rows, set(frows), set(), semis, new)
    print(f"  오늘 볼 종목 {len(picks)} (예전처럼 깔때기 줄 전부를 쓰면 {len(loose)})")
    for r in picks[:10]:
        fr = frows.get(r.ticker) or {}
        state = funnel.price_state(fr.get("p"))
        gap = funnel.gap_text(fr.get("p"))
        warn = " · EPS 하향 경고" if funnel.eps_down(fr.get("f")) else ""
        print(f"    {r.ticker:8} {r.name[:14]:14} 가격 {state:5} {gap}"
              f" · {funnel.eps_chip(fr.get('f')) or '선행 EPS 추정 없음'}{warn}")
        if r.ticker not in quality:
            bad.append(f"{market}: 오늘 볼 종목 {r.ticker} 가 품질 통과가 아님")
        if r.ticker not in frows:
            bad.append(f"{market}: 오늘 볼 종목 {r.ticker} 에 가격 판정 줄이 없음")
    return bad


def check_kr_extra(d: dict) -> list[str]:
    """거래 스크리너(순위 기준) 종목 수 · 통합 후보."""
    bad: list[str] = []
    u = d["universe_kr"]
    profiles = universe.restore(kr_screen.VolProfile, u.get("profiles"))
    values = universe.restore(kr_screen.ValueRow, u.get("values"))
    th = kr_screen.adaptive_thresholds(profiles, values)
    hits = kr_screen.adaptive_hits(profiles, values, th)
    fk = d["funnel_kr"]
    scr = {s["t"]: buffett.from_summary(s) for s in fk.get("screens") or []}
    # 12/15: 심사 묶음 ⊆ 오늘 대상 목록 (목록 밖 종목이 후보로 남지 않게 — 수집기가 뺌)
    ids = {m.get("code") for m in u.get("members") or []}
    outside = sorted(t for t in scr if t not in ids)
    print(f"\n[KR 대상 목록] 목록 {len(ids)} · 심사 묶음 {len(scr)} · 목록 밖 심사 줄 {len(outside)}"
          + (f" ({', '.join(outside[:8])})" if outside else ""))
    if outside and ids:
        bad.append(f"대상 목록 밖 종목 {len(outside)}개가 심사 묶음에 남음 — 후보가 될 수 있음 "
                   "(12/15 고침 전 수집 파일이면 다음 수집 뒤 다시 볼 것)")
    print("\n[KR 거래 스크리너 — 순위 기준]")
    for k, lst in hits.items():
        qn = sum(1 for h in lst if scr.get(h.ticker) is not None
                 and (buffett.passes_kr(scr[h.ticker]) or buffett.held_back_kr(scr[h.ticker])))
        print(f"  {k:12} {len(lst):3}종목 · 품질 통과·보류 {qn}")
        if not 5 <= len(lst) <= 25:
            print(f"    (참고) 목표 5~25 밖")
    frows = {r["t"]: r for r in fk.get("rows") or []}
    items = d["chart_kr"].get("rows") or []
    rows = {r.ticker: r for r in (chart_signals.row_from_dict(x) for x in items) if r}
    cands = integrate.build(fk.get("screens") or [], frows, rows, hits,
                            {x["ticker"] for x in items if x.get("s")},
                            {x["ticker"] for x in items if x.get("new")})
    picks, out = integrate.split(cands)
    print(f"\n[KR 통합 후보] 품질 통과 {len(cands)} → 후보 {len(picks)} · 빠짐 {len(out)}")
    lamp = {"g": "●", "y": "◐", "r": "✕", "-": "○"}
    for i, c in enumerate(picks[:integrate.MAX_PICKS], 1):
        ls = " ".join(f"{n}{lamp[c.lamps[k]]}" for k, n in
                      (("quality", "품질"), ("price", "가격"), ("eps", "EPS")))
        print(f"  {i:2}. {c.name[:12]:12} {c.ticker} 근거 {c.greens}/3 · {ls}"
              f"{' · 타이밍' if c.timing else ''}")
        print(f"      가격: {c.notes['price']} | EPS: {c.notes['eps']} | 차트: {c.notes['chart']}")
        if c.excluded or c.lamps["quality"] != "g":
            bad.append(f"통합 후보 {c.ticker} 가 관문을 통과하지 않았는데 후보에 있음")
    for c in out:
        print(f"  빠짐: {c.name[:12]:12} {c.ticker} — {c.excluded}")
        if c.lamps["price"] != "r" and not funnel.eps_down(frows.get(c.ticker, {}).get("f")):
            bad.append(f"{c.ticker} 가 이유 없이 빠짐")
    keys = [c.sort_key() for c in picks]
    if keys != sorted(keys):
        bad.append("통합 후보 순서가 규칙과 다름")
    return bad


def check_growth(d: dict) -> list[str]:
    """성장형 (11/13) — 심사 묶음에 gr 이 있으면 시장마다 후보 수 · 앞 5종목."""
    import growth  # noqa: PLC0415
    bad: list[str] = []
    for market, uni, fun, ch in (("us", "universe_us", "funnel_us", "chart_us"),
                                 ("kr", "funnel_kr", "funnel_kr", "chart_kr")):
        screens = d[uni].get("screens") or []
        have = sum(1 for x in screens if x.get("gr"))
        print(f"\n[{market.upper()} 성장형] 성장 지표 있는 종목 {have}/{len(screens)}")
        if not have:
            print("  (수집기가 새 기준으로 다시 심사하기 전 — 건너뜀)")
            continue
        fix = (lambda t: t) if market == "kr" else (lambda t: str(t).replace("-", "."))
        rows = {fix(r.ticker): r for r in (chart_signals.row_from_dict(x)
                                            for x in d[ch].get("rows") or []) if r}
        frows = {r["t"]: r for r in d[fun].get("rows") or []}
        gpass = [x for x in screens if growth.passes(x.get("gr"), market)]
        nof = [x["t"] for x in gpass if x["t"] not in frows]
        cands = integrate.build_growth(screens, frows, rows, market=market)
        p, o = integrate.split(cands)
        print(f"  성장 품질 통과 {len(gpass)} → 후보 {len(p)} · 빠짐 {len(o)}"
              f" · 가격 · EPS 줄 없음 {len(nof)}")
        if nof:
            bad.append(f"{market}: 성장 품질 통과인데 깔때기 줄 없음 {nof[:8]}")
        for i, c in enumerate(p[:5], 1):
            print(f"   {i}. {c.name[:16]:16} {c.ticker} {c.greens}/3 · {c.notes['price'][:40]}"
                  f" | {c.notes['eps']}")
        td = sum(1 for x in screens if (x.get("gr") or {}).get("td"))
        print(f"  실적 추세 악화(td) {td}종목")
    return bad


def _inputs(d: dict, market: str):
    """후보 계산 재료 (screens, frows, rows, semis, new) — 수집기 _market_inputs 와 같은 키."""
    fix = (lambda t: t) if market == "kr" else (lambda t: str(t).replace("-", "."))
    screens = (d["universe_us"] if market == "us" else d["funnel_kr"]).get("screens") or []
    items = [x for x in d[f"chart_{market}"].get("rows") or [] if isinstance(x, dict)]
    rows = {fix(r.ticker): r for r in (chart_signals.row_from_dict(x) for x in items) if r}
    frows = {r["t"]: r for r in d[f"funnel_{market}"].get("rows") or [] if isinstance(r, dict)}
    semis = {fix(x.get("ticker")) for x in items if x.get("s")}
    new = {fix(x.get("ticker")) for x in items if x.get("new")}
    return screens, frows, rows, semis, new


def _counts(market: str, inp) -> tuple:
    """(품질 통과, 안정형 후보, 성장 품질 통과, 성장형 후보, 품질 통과인데 가격 · EPS 줄 없음)"""
    screens, frows, rows, semis, new = inp
    cands = integrate.build(screens, frows, rows, {}, semis, new, market=market)
    st, _o = integrate.split(cands)
    gc = integrate.build_growth(screens, frows, rows, semis, new, market, {c.ticker for c in st})
    gp, _go = integrate.split(gc)
    return len(cands), len(st), len(gc), len(gp), sum(1 for c in cands if c.ticker not in frows)


#: 문턱 민감도 — (이름, 모듈, 속성, 값들). 가운데 값이 지금 규칙이어야 함 (아니면 '틀림').
SENS = (
    ("품질 · 미국 통과 수 ≥", "config", "DISCOVER_QUALITY_MIN", (6, 7, 8), "us"),
    ("품질 · 한국 허용 미달 ≤", "config", "KR_QUALITY_MAX_FAIL", (1, 2, 3), "kr"),
    ("품질 · 한국 판정 수 ≥", "config", "KR_QUALITY_MIN_KNOWN", (6, 7, 8), "kr"),
    ("관문 · 선행 EPS 90일 ≤", "config", "EPS_DOWN_WARN", (-0.03, -0.05, -0.08), None),
    ("성장 품질 통과 수 ≥", "growth", "GROWTH_MIN_PASS", (5, 6, 7), None),
    ("성장형 관문 · PEG >", "growth", "PEG_OK", (2.0, 2.5, 3.0), None),
)


def check_sensitivity(d: dict) -> list[str]:
    """문턱을 한 칸씩 움직이면 후보 수가 어떻게 바뀌나 (11/13 저녁, '스크리너 기준 발전 방향' 1단계).

    값을 잠시 바꿔 화면 규칙(integrate)을 다시 돌리고 원래대로 돌려놓습니다. 품질을 넓히면
    깔때기 파일의 미리 계산 범위(6개 기준 이상) 밖 종목은 가격 · EPS 줄이 없어 '가격 계산
    없음' 으로 들어갑니다 — 마지막 칸에 그 수를 적습니다.
    """
    import config  # noqa: PLC0415
    import growth  # noqa: PLC0415

    mods = {"config": config, "growth": growth}
    bad: list[str] = []
    print("\n[문턱 민감도 — 한 칸씩 움직였을 때]  ★ = 지금 규칙")
    print("  시장 기준                       값     품질통과 안정형후보 성장품질 성장형후보 줄없음")
    for market in ("us", "kr"):
        inp = _inputs(d, market)
        base = _counts(market, inp)
        for label, mod, attr, vals, only in SENS:
            if only and only != market:
                continue
            m = mods[mod]
            cur = getattr(m, attr)
            if cur not in vals:
                bad.append(f"민감도: {attr} 지금 값 {cur} 이 표({vals})에 없음 — 표를 고칠 것")
                continue
            for v in vals:
                setattr(m, attr, v)
                try:
                    c = _counts(market, inp)
                finally:
                    setattr(m, attr, cur)
                star = "★" if v == cur else " "
                print(f"  {market.upper():3} {label:24} {star}{v!s:6} {c[0]:6} {c[1]:9} {c[2]:8} "
                      f"{c[3]:9} {c[4]:5}")
                if v == cur and c != base:
                    bad.append(f"민감도: {market} {attr} 지금 값 줄 {c} ≠ 기본 계산 {base}")
        if _counts(market, inp) != base:
            bad.append(f"민감도: {market} 값을 돌려놓은 뒤 결과가 달라짐")
    return bad


def check_eps_carry(d: dict) -> list[str]:
    """선행 EPS 이어 쓰기 (11/14, funnel.carry_eps) — 걸렸으면 보고하고 규칙대로인지 확인."""
    import config  # noqa: PLC0415

    bad: list[str] = []
    for m in ("us", "kr"):
        pay = d[f"funnel_{m}"]
        rows = [r for r in pay.get("rows") or [] if isinstance(r, dict)]
        old = [r for r in rows if (r.get("f") or {}).get("old")]
        c = pay.get("eps_carry")
        have = sum(1 for r in rows if r.get("f"))
        print(f"[{m.upper()} 선행 EPS] 있는 줄 {have}/{len(rows)}"
              + (f" · ⚠ 이어 씀 {c.get('carried')} (이번 받음 {c.get('cur')} · 지난 {c.get('prev')}"
                 f" · 오래돼 못 이음 {c.get('stale')})" if c else " · 이어 쓰기 없음"))
        if old and not c:
            bad.append(f"{m}: 지난 값(old) 줄 {len(old)}개인데 eps_carry 기록이 없음")
        if c and c.get("carried") != len(old):
            bad.append(f"{m}: eps_carry.carried {c.get('carried')} ≠ old 줄 {len(old)}")
        made = pay.get("made") or 0
        late = [r["t"] for r in old if made - float(r["f"]["old"]) > config.EPS_CARRY_MAX_HOURS * 3600]
        if late:
            bad.append(f"{m}: {config.EPS_CARRY_MAX_HOURS}시간 넘은 값을 이어 씀 {late[:5]}")
    return bad


def check_valband(d: dict) -> list[str]:
    """자기 과거 범위 대비 밸류에이션 위치 (12/09, valband.py) — 깔때기 줄 · 관심 종목 줄의 v.
    몇 줄에 실렸는지 보고하고, 값이 말이 되는지(0 ≤ q ≤ 1 · lo ≤ med ≤ hi · 달 수) 확인."""
    import valband  # noqa: PLC0415

    bad: list[str] = []
    for m in ("us", "kr"):
        pay = d[f"funnel_{m}"]
        rows = [r for r in pay.get("rows") or [] if isinstance(r, dict)]
        watch = [w for w in pay.get("watch") or [] if isinstance(w, dict)]
        screens = (pay.get("screens") if m == "kr" else d["universe_us"].get("screens")) or []
        n_in = sum(1 for s_ in screens if isinstance(s_, dict) and s_.get("v"))
        have = [r for r in rows if isinstance(r.get("v"), dict)]
        wv = [w for w in watch if isinstance(w.get("v"), dict)]
        cut = sum(1 for r in have if r["v"].get("cut"))
        print(f"[{m.upper()} 밸류에이션 위치] 연도별 재무(v) {n_in}종목 · 깔때기 줄 {len(have)}/{len(rows)} · "
              f"관심 종목 {len(wv)}/{len(watch)} · PBR {sum(1 for r in have if 'pbr' in r['v'])} · "
              f"PER {sum(1 for r in have if 'per' in r['v'])} · 분할 의심으로 앞 달 버림 {cut}"
              + ("" if n_in else " — 아직 없음 (다시 심사한 회차부터)"))
        for r in have + wv:
            for k in ("pbr", "per"):
                x = r["v"].get(k)
                if x is None:
                    continue
                if not (0 <= x.get("q", -1) <= 1 and x.get("lo", 1) <= x.get("med", 0) <= x.get("hi", 0)
                        and valband.MIN_MONTHS <= x.get("n", 0) <= valband.MAX_MONTHS and x.get("x", 0) > 0):
                    bad.append(f"{m}: {r.get('t')} {k} 값이 이상함 {x}")
        adj = [r for r in have if r["v"].get("adj")]
        if m == "us":
            # 주식 수 보정(12/09 저녁) — 보정 전(q0)과 얼마나 달라졌나
            diffs = sorted(abs(r["v"]["pbr"]["q"] - r["v"]["pbr"]["q0"]) for r in adj
                           if "pbr" in r["v"] and r["v"]["pbr"].get("q0") is not None)
            big = sorted(((r["v"]["pbr"]["q"] - r["v"]["pbr"]["q0"], r["t"]) for r in adj
                          if "pbr" in r["v"] and r["v"]["pbr"].get("q0") is not None))
            print(f"    주식 수 보정 {len(adj)}/{len(have)}종목 (그중 부분 보정 "
                  f"{sum(1 for r in adj if r['v'].get('adj') == 2)})"
                  + (f" · PBR 위치가 바뀐 폭 가운데값 {diffs[len(diffs) // 2] * 100:.0f}%p · 최대 "
                     f"{diffs[-1] * 100:.0f}%p · 가장 내려간 3 {[(t, round(d * 100)) for d, t in big[:3]]}"
                     f" · 가장 올라간 3 {[(t, round(d * 100)) for d, t in big[-3:]]}" if diffs else ""))
            for r in adj:
                for k in ("pbr", "per"):
                    q0 = (r["v"].get(k) or {}).get("q0")
                    if (r["v"].get(k) is not None) and not (q0 is not None and 0 <= q0 <= 1):
                        bad.append(f"us: {r.get('t')} {k} 보정했는데 q0 가 없음")
        elif adj:
            bad.append(f"kr: 주식 수 보정 표시가 {len(adj)}줄 (한국은 보정하지 않음)")
        for w in wv[:8]:
            print(f"    관심 {w['t']:8} {valband.line(w['v'])}"
                  + (" · 주식 수 보정" if w["v"].get("adj") else ""))
        qs = sorted((r["v"]["pbr"]["q"], r["t"]) for r in have if "pbr" in r["v"])
        if qs:
            print(f"    PBR 위치 가운데값 {qs[len(qs) // 2][0] * 100:.0f}% · 가장 낮은 3 "
                  f"{[(t, round(q * 100)) for q, t in qs[:3]]} · 가장 높은 3 "
                  f"{[(t, round(q * 100)) for q, t in qs[-3:]]}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    a = ap.parse_args()
    d = {n: load(n, a.dir) for n in FILES}
    bad = (check_market("us", d) + check_market("kr", d) + check_kr_extra(d)
           + check_growth(d) + check_sensitivity(d) + check_eps_carry(d) + check_valband(d))
    try:
        import paper  # noqa: PLC0415
        pf = load("paper_portfolio", a.dir)
        print(f"\n[모의 매수 실험] 시작 {pf.get('start')} · 마지막 {pf.get('last')}")
        for m in ("us", "kr"):
            for tr in ("stable", "growth"):
                smy = paper.summary(pf, m, tr)
                if smy["n"]:
                    print(f"  {m}/{tr}: {smy}")
                    for p_ in [x for x in pf["pos"] if x["m"] == m and x["track"] == tr]:
                        print(f"    {p_['t']:8} {p_['n'][:14]:14} {p_['p0']} → {p_.get('p1') or p_.get('p')}"
                              f" {paper.ret(p_) * 100:+.1f}% · {p_['state']} {p_.get('why', '')}")
    except Exception as exc:  # noqa: BLE001
        print(f"\n[모의 매수 실험] 파일 없음 ({type(exc).__name__})")
    try:
        bt = load("backtest_tech", a.dir)
        print(f"\n[차트 전략 백테스트] made {bt.get('made')}")
        for m in ("kr", "us"):
            r = bt.get(m) or {}
            print(f"  {m}: 종목 {r.get('n_syms')} · 기간 {r.get('window')} · 오늘 신호 "
                  f"A {len((r.get('signals') or {}).get('A') or [])} · C "
                  f"{len((r.get('signals') or {}).get('C') or [])}")
            for k, v in (r.get("variants") or {}).items():
                print(f"    {k:6} 거래 {v['trades']:3} 승률 {v['win']} 평균 {v['avg']} 가운데 {v['med']}"
                      f" 초과 {v['excess']} 보유 {v['hold']} {v['why']}")
            tm = r.get("timing")
            if not tm:
                print("    T      타이밍 꼬리표 단독 — 아직 없음 (11/13 저녁 이후 수집부터)")
            for g in ("all", "qual"):
                for h, v in ((tm or {}).get(g) or {}).items():
                    print(f"    T {g:4} {h}봉 사례 {v['n']}(날 {v['days']}) 평균 {v['avg']} 가운데 {v['med']}"
                          f" 오른 비율 {v['win']} 기준 {v['base']} 차이 {v['diff']}")
    except Exception as exc:  # noqa: BLE001
        print(f"\n[차트 전략 백테스트] 파일 없음 ({type(exc).__name__})")
    print()
    for b in bad:
        print("틀림:", b)
    print("통과" if not bad else f"틀림 {len(bad)}건")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
