"""
논거 점검 테스트 (12/08, thesis.py — 보유 종목마다 '산 이유 · 팔 조건' 을 지금 데이터로 대조).

    python tests/thesis_test.py

성공 기준(사용자 12/08 승인)
  1. 보유 종목 전부에 카드 (조건을 안 적은 종목은 '조건 없음' — 초안)
  2. 조건마다 판정 근거 숫자 · 출처 · 기준 시각
  3. Secrets 형식이 틀려도 화면이 안 깨지고, 어느 줄이 틀렸는지 알려 줌
  4. data 브랜치 · 수집 로그에 보유 정보가 남지 않음 (수집기는 THESIS 를 모름)
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tomllib

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ".")

import components as ui  # noqa: E402
import thesis as th  # noqa: E402

FAILURES: list[str] = []
TODAY = dt.date(2026, 12, 8)


def check(label, cond, detail=""):
    print(f"  {'OK  ' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(label)


print("=== 조건 읽기 ===")
k = {x: th.parse_cond(x) for x in (
    "선행EPS90 <= -5", "선행 EPS 90 ≤ −5%", "품질 미달", "quality_fail", "가격 부담 높음", "실적 추세 악화",
    "D램 국면 >= 3", "낸드 국면 >= 4", "국면 >= 3", "체크리스트 >= 6", "재고 점등", "고점 대비 <= -30",
    "배당 <= -10", "국면 >= 5", "eps", "모르는것 >= 3", "품질", "직접: HBM 점유율 1위 상실", "HBM 점유율 1위")}
check("메뉴 이름 → 종류 · 기호 · 숫자 (띄어쓰기 · ≤ · 유니코드 빼기 · %)",
      (k["선행EPS90 <= -5"].kind, k["선행EPS90 <= -5"].op, k["선행EPS90 <= -5"].value) == ("eps90", "<=", -5.0)
      and (k["선행 EPS 90 ≤ −5%"].kind, k["선행 EPS 90 ≤ −5%"].value) == ("eps90", -5.0)
      and k["품질 미달"].kind == k["quality_fail"].kind == "quality" and k["가격 부담 높음"].kind == "price"
      and k["실적 추세 악화"].kind == "trend" and k["재고 점등"].kind == "inventory"
      and k["체크리스트 >= 6"].kind == "lit" and k["고점 대비 <= -30"].kind == "drawdown"
      and k["배당 <= -10"].kind == "dividend")
check("사이클 국면 — 트랙(D램 · 낸드 · 기준 트랙)",
      (k["D램 국면 >= 3"].kind, k["D램 국면 >= 3"].track) == ("phase", "dram")
      and k["낸드 국면 >= 4"].track == "nand" and (k["국면 >= 3"].kind, k["국면 >= 3"].track) == ("phase", ""))
check("읽지 못함 — 국면 범위 밖 · 숫자 없는 숫자 조건 · 모르는 이름에 비교 기호 (이유 글 있음)",
      all(k[x].kind == th.BAD and k[x].warn for x in ("국면 >= 5", "eps", "모르는것 >= 3"))
      and "메뉴" in k["모르는것 >= 3"].warn)
check("직접 확인 — '직접:' 은 경고 없이, 메뉴와 비슷한 이름('품질')은 경고 붙여, 그 밖은 조용히",
      k["직접: HBM 점유율 1위 상실"].kind == th.MANUAL and not k["직접: HBM 점유율 1위 상실"].warn
      and k["품질"].kind == th.MANUAL and "비슷" in k["품질"].warn
      and k["HBM 점유율 1위"].kind == th.MANUAL and not k["HBM 점유율 1위"].warn)

print("\n=== Secrets 읽기 (성공 기준 3) ===")
SRC = {
    "MU": {"why": "HBM", "sell": ["선행EPS90 <= -5", "재고 점등"], "review": "2026-12-01"},
    "brk-b": {"why": "보험", "sell": "품질 미달; 가격 부담 높음", "review": dt.date(2027, 1, 5)},
    "005930": {"why": "메모리", "sell": ["D램 국면 >= 3"], "memo": "x", "review": "내일"},
    "SCHD": "배당",
}
items, probs = th.parse(SRC)
check("표 읽기 — 미국 대문자 · BRK-B → BRK.B · 한국 코드 · 날짜(글 · date) · 조건 글 하나를 ; 로 나눔",
      set(items) == {"MU", "BRK.B", "005930"} and items["MU"].review == dt.date(2026, 12, 1)
      and items["BRK.B"].review == dt.date(2027, 1, 5)
      and [c.kind for c in items["BRK.B"].conds] == ["quality", "price"])
check("틀린 곳을 줄로 알려 줌 — 표가 아닌 종목(파일 전체) · 모르는 칸 · 읽지 못한 날짜(그 종목)",
      any("SCHD" in p and "표 형식" in p for p in probs)
      and any("memo" in p for p in items["005930"].problems)
      and any("내일" in p for p in items["005930"].problems), str(probs) + str(items["005930"].problems))
swallowed = th.parse('PORTFOLIO = "MU:1@1"\n[THESIS."MU"]\nwhy = "a"\nsell = ["재고 점등"]\n'
                     'ANTHROPIC_API_KEY = "sk-비밀값"\nDART_API_KEY = "xyz"\n')
check("THESIS 를 위에 두어 뒤의 설정 줄이 표로 빨려 들어감 — 파일 전체 문제로 이름만 알림(값은 안 보임)",
      len(swallowed[1]) == 2 and "ANTHROPIC_API_KEY" in swallowed[1][0] and "맨 아래" in swallowed[1][0]
      and not any("비밀값" in p or "xyz" in p for p in swallowed[1]) and not swallowed[0]["MU"].problems
      and swallowed[0]["MU"].conds[0].kind == "inventory", swallowed)
check("소문자 모르는 칸은 예전처럼 그 카드에 (빨려 든 설정으로 보지 않음)",
      th.parse({"MU": {"why": "a", "memo": "b"}})[1] == []
      and any("memo" in p for p in th.parse({"MU": {"why": "a", "memo": "b"}})[0]["MU"].problems))
check("TOML 글로 적어도 읽음 · 형식 오류는 던지지 않고 글로", th.parse('[THESIS."MU"]\nwhy = "a"\nsell = ["재고 점등"]\n')[0]["MU"].conds[0].kind == "inventory"
      and th.parse('[THESIS.MU\nwhy=')[0] == {} and "TOML" in th.parse('[THESIS.MU\nwhy=')[1][0])
check("비었거나 이상한 값 — 빈 결과(던지지 않음)", th.parse(None) == ({}, []) and th.parse("") == ({}, [])
      and th.parse(3)[0] == {} and th.parse(3)[1])
check("데모 예시는 문제 없이 읽힘", th.parse(th.DEMO)[1] == [] and all(not t.problems for t in th.parse(th.DEMO)[0].values()))

print("\n=== 판정 (성공 기준 2 — 근거 숫자 · 출처) ===")
FACTS = {"eps90": -0.062, "eps_src": "야후 · 12/08 15:51 수집", "quality": False, "quality_note": "판정 9 중 통과 6 · 미달 3",
         "price_state": "heavy", "price_note": "요구 연 18%", "td": False, "fund_src": "수집기",
         "phases": {"dram": (2, "②후반"), "nand": (3, "③후반")}, "main_track": "dram", "lit": 4, "inventory": False,
         "cycle_src": "사이클 판정 기록 12/08", "off_high": -0.183, "high_src": "야후 시세", "div_change": -0.12,
         "div_note": "최근 4회 합 vs 그 전 4회 합", "div_src": "야후 배당"}
T1 = th.Thesis("MU", conds=[th.parse_cond(x) for x in (
    "선행EPS90 <= -5", "품질 미달", "가격 부담 높음", "실적 추세 악화", "D램 국면 >= 3", "낸드 국면 >= 3", "국면 >= 2",
    "체크리스트 >= 6", "재고 점등", "고점 대비 <= -30", "배당 <= -10", "직접: 점유율", "모르는것 >= 1")])
R = {r.cond.raw: r for r in th.evaluate(T1, FACTS)}
st_ = {x: R[x].state for x in R}
check("켜짐 · 꺼짐 — 값과 기준 비교", st_ == {
    "선행EPS90 <= -5": "on", "품질 미달": "on", "가격 부담 높음": "on", "실적 추세 악화": "off",
    "D램 국면 >= 3": "off", "낸드 국면 >= 3": "on", "국면 >= 2": "on", "체크리스트 >= 6": "off", "재고 점등": "off",
    "고점 대비 <= -30": "off", "배당 <= -10": "on", "직접: 점유율": "manual", "모르는것 >= 1": "bad"}, str(st_))
check("근거 글에 지금 값 · 기준 · 출처", "−6.2%" in R["선행EPS90 <= -5"].detail and "≤ −5%" in R["선행EPS90 <= -5"].detail
      and R["선행EPS90 <= -5"].src.startswith("야후") and "D램 ②후반 (기준 ≥ ③)" == R["D램 국면 >= 3"].detail
      and "점등 4/10" in R["체크리스트 >= 6"].detail and "−18.3%" in R["고점 대비 <= -30"].detail
      and "미달 3" in R["품질 미달"].detail and R["낸드 국면 >= 3"].src == "사이클 판정 기록 12/08"
      and "최근 4회" in R["배당 <= -10"].detail)
NA = {r.cond.raw: r for r in th.evaluate(T1, {"eps90": 3.0})}
check("판정 불가 — 데이터 없음(ETF · 지수 밖) · EPS 이상값(±100% 초과)은 켜짐으로 세지 않음",
      all(NA[x].state == "na" for x in NA if x not in ("직접: 점유율", "모르는것 >= 1"))
      and "이상값" in NA["선행EPS90 <= -5"].detail, str({x: NA[x].state for x in NA}))
check("가격 — 카드 글이 '가격 부담 …' 으로 시작하면 두 번 쓰지 않음",
      th.evaluate(th.Thesis("X", conds=[th.parse_cond("가격 부담 높음")]),
                  {"price_state": "heavy", "price_note": "가격 부담 높음 · 요구가 과거보다 +12.8%p"})[0].detail
      == "가격 부담 높음 · 요구가 과거보다 +12.8%p")
check("가격 '판정 안 함'(na) · 경계는 켜짐 아님",
      th.evaluate(th.Thesis("X", conds=[th.parse_cond("가격 부담 높음")]), {"price_state": "na"})[0].state == "na"
      and th.evaluate(th.Thesis("X", conds=[th.parse_cond("가격 부담 높음")]), {"price_state": "edge"})[0].state == "off")

print("\n=== 배당 · 다시 볼 날 · 순서 ===")
Q = [(f"2026-{m:02d}-15", 0.25) for m in (3, 6, 9)] + [("2025-12-14", .25), ("2025-09-15", .24), ("2025-06-15", .24),
                                                        ("2025-03-15", .24), ("2024-12-16", .24)]
ch, note = th.dividend_change(Q, TODAY)
check("배당 — 분기 배당 최근 4회 vs 그 전 4회 (+4.2%)", abs(ch - (1.0 / 0.96 - 1)) < 1e-9 and "4회" in note)
check("배당 — 배당락일이 1년 경계를 넘나들어도 회수로 셈(가짜 ±30% 없음)",
      abs(th.dividend_change([("2026-12-01", .25), ("2026-09-02", .25), ("2026-06-03", .25), ("2026-03-04", .25),
                              ("2025-12-09", .25), ("2025-09-03", .25), ("2025-06-04", .25), ("2025-03-05", .25)],
                             TODAY)[0]) < 1e-9)
check("배당 — 끊김(평소 간격 2배 넘게 없음) = −100% · 기록 모자람 = 없음",
      th.dividend_change([("2026-03-15", .25), ("2025-12-15", .25), ("2025-09-15", .25)], TODAY)[0] == -1.0
      and th.dividend_change([("2026-09-15", .25), ("2026-06-15", .25)], TODAY)[0] is None
      and th.dividend_change([], TODAY)[0] is None)
check("다시 볼 날 — 지남 · 7일 안 · 그 뒤 · 없음",
      th.review_state(th.Thesis("A", review=dt.date(2026, 12, 1)), TODAY) == ("late", "다시 볼 날 12/01 · 7일 지남")
      and th.review_state(th.Thesis("A", review=dt.date(2026, 12, 12)), TODAY)[0] == "soon"
      and th.review_state(th.Thesis("A", review=dt.date(2027, 3, 1)), TODAY)[0] == "ok"
      and th.review_state(th.Thesis("A"), TODAY) == ("", ""))
cards = th.order([(th.Thesis("Z"), []), (th.Thesis("A", review=dt.date(2026, 1, 1)), []),
                  (T1, th.evaluate(T1, FACTS))], TODAY)
check("순서 — 켜진 조건 많은 종목 → 다시 볼 날 지남 → 나머지", [t.symbol for t, _ in cards] == ["MU", "A", "Z"])
check("요약 — 켜짐 1종목 · 지남 1 · 읽지 못함 1", th.summary(cards, TODAY) == {"on": 1, "late": 1, "bad": 1})

print("\n=== 초안 (성공 기준 1) ===")
d = th.draft([("MU", "마이크론", "memory"), ("BRK.B", "버크셔", "screened"), ("SCHD", "SCHD", "other"),
              ("005930", "삼성전자", "memory"), ("402340", "SK스퀘어", "memory_only")], TODAY)
back = tomllib.loads(d)["THESIS"]
check("초안은 바로 붙여 넣을 수 있는 TOML — 점 있는 티커도 따옴표 · 종류별 예시 조건 · 90일 뒤 다시 볼 날",
      set(back) == {"MU", "BRK.B", "SCHD", "005930", "402340"} and back["MU"]["review"] == "2027-03-08"
      and back["402340"]["sell"] == ["재고 점등", "D램 국면 >= 3"]
      and "재고 점등" in back["MU"]["sell"] and "품질 미달" in back["BRK.B"]["sell"]
      and back["SCHD"]["sell"][0].startswith("직접:"), d[:200])
pi, pp = th.parse(back)
check("초안을 그대로 붙여 넣어도 읽지 못하는 조건 없음",
      not pp and all(c.kind != th.BAD for t in pi.values() for c in t.conds))
check("초안에 '권유 아님 · 직접 정함' 안내", "직접 정합니다" in d and "예시" in d)
check("초안 안내 — Secrets '맨 아래' 에 (위에 두면 뒤 설정이 표로 빨려 듦)",
      "맨 아래" in d and "PORTFOLIO 줄 아래" not in d)

print("\n=== 카드 ===")
html = ui.render_thesis_cards(cards, TODAY, {"MU": "마이크론"}, {"MU"})
check("카드 — 이름 · 보유/관심 · 켜짐 n/m · 다시 볼 날 · 산 이유 없음 안내 · 조건 줄과 근거",
      'class="dash-th"' in html and "마이크론" in html and "켜짐 6/" in html and ">보유<" in html
      and ">관심<" in html and "7일 지남" not in html and "다시 볼 날 01/01" in html
      and "산 이유가 비어 있음" in html and 'th-s on">켜짐' in html and "선행EPS90 &lt;= -5" in html
      and "야후 · 12/08 15:51 수집" in html and 'th-s bad">읽지 못함' in html, html[:300])
n_all = len(cards[[c[0].symbol for c in cards].index("MU")][1])
n_na = sum(1 for r in cards[[c[0].symbol for c in cards].index("MU")][1] if r.state == th.NA)
check("켜짐 n/m 의 m = 적은 조건 전부(카드 줄 수) · 못 본 조건은 '판정 불가 k' 로 따로",
      f"켜짐 6/{n_all}" in html and (f"판정 불가 {n_na}<" in html if n_na else True), (n_all, n_na))
check("판정 불가가 없으면 꼬리 없음",
      "판정 불가" not in ui.render_thesis_cards(
          [(th.Thesis("Z", conds=[th.parse_cond("가격 부담 높음")]),
            th.evaluate(th.Thesis("Z", conds=[th.parse_cond("가격 부담 높음")]), {"price_state": "light"}))],
          TODAY, {}, set()).split("th-list")[0])
check("조건이 없는 카드는 '조건 없음'", "조건 없음" in ui.render_thesis_cards([(th.Thesis("Z", why="a"), [])], TODAY, {}, set()))
check("글은 이스케이프 (산 이유에 꺾쇠)", "<script>" not in ui.render_thesis_cards(
    [(th.Thesis("Z", why="<script>x</script>"), [])], TODAY, {}, set()))
check("종목 칸 문제(모르는 칸 등)는 그 카드 안에", "모르는 칸" in ui.render_thesis_cards(
    [(items["005930"], [])], TODAY, {}, set()))
menu = ui.render_thesis_menu()
check("조건 메뉴 — 메뉴 예시 전부 · 직접 확인 · 출처", all(th.CONDITIONS[x][3] .replace("<", "&lt;").replace(">", "&gt;") in menu
                                                   for x in th.MENU) and "직접:" in menu and "수집기" in menu)

print("\n=== 화면 · 개인 정보 (성공 기준 4) ===")
app_src = open("app.py", encoding="utf-8").read()
check("내 종목 › 전체 — 보유 평가 바로 뒤, 실패해도 화면은 그대로(try)",
      app_src.index("_render_portfolio(data, fx, use_demo, market)\n    if market in") < app_src.index(
          "_render_thesis(shown, data, use_demo, market)")
      and "논거 점검을 그리지 못했습니다" in app_src)
check("THESIS 는 Secrets(st.secrets) · 환경변수에서만 — 데모는 지어낸 예시",
      'st.secrets.get("THESIS")' in app_src and 'os.environ.get("THESIS")' in app_src and "thesis.DEMO" in app_src)
collect_src = open("tools/collect.py", encoding="utf-8").read()
wf = open("../.github/workflows/collect.yml", encoding="utf-8").read()
check("수집기 · 워크플로는 THESIS 를 모름 — data 브랜치 · 수집 로그에 안 남음",
      "thesis" not in collect_src.lower() and "THESIS" not in wf)
check("새로 받는 데이터 없음 — 배당은 저장된 값만 엿봄(peek), 수집기 파일 · 사이클 기록 · 시세 재사용",
      "load_dividends.peek(" in app_src[app_src.index("def _render_thesis"):app_src.index("def render_holdings_tab")])
import theme  # noqa: E402
check("CSS", ".dash-th .th-card" in theme.build_css("kr") and ".dash-th .th-s.on" in theme.build_css("us"))

print("\n" + ("전부 통과" if not FAILURES else f"실패 {len(FAILURES)}건: {FAILURES}"))
sys.exit(1 if FAILURES else 0)
