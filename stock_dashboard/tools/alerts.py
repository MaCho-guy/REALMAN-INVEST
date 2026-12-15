"""대시보드 알림 (2026-12-09) — 수집이 끝난 뒤 '알릴 것' 만 골라 짧은 글로 냅니다.

사용자 12/09 "알림은 클로드앱 푸시로 진행해줘". 수집 깨우기 예약 작업(Claude, 매일 06:43 · 15:43
KST)이 수집을 시작시킨 뒤 이 스크립트를 부르고, 출력을 그 회차의 마지막 답으로 냅니다. 예약 작업의
'푸시 알림' 이 켜져 있으면 그 답이 폰으로 옵니다(Claude 앱). 토큰 · 비밀 값을 쓰지 않습니다.

**공개 정보만 읽습니다** — data 브랜치(수집기 파일) · main 의 사이클 기록 · GitHub 실행 결과 ·
briefings 브랜치. 보유(PORTFOLIO) · 팔 조건(THESIS)은 Streamlit Secrets 에만 있어 여기서는
읽지 않습니다(알림 글은 Claude 서버를 거치므로 일부러 뺌 — 사용자 12/08 "계좌노출은 피하고 싶고").

알리는 것 — 하나도 없으면 '알릴 것 없음 (…)' 한 줄:
  1. 수집 — 이번 실행이 실패 · 취소됐거나, 로그에 ⚠ 줄이 있거나, 스냅샷 받기가 10% 넘게 실패
  2. 모의 매수 — 이번 회차에 산 · 판 종목 (paper_portfolio.json events 중 시각 == last)
  3. 관심 종목 선행 EPS — 90일 변화가 이번 회차에 −5% 선 아래로 내려감
     (funnel_{kr,us}.json 의 watch — 지난 회차 값 p90 → 이번 c90, 이상값 ±100% 넘음은 뺌)
  4. 사이클 기록 — 지난 깨우기 뒤 main 에서 고쳐짐(국면 · 점등 · 상태가 바뀐 것) ·
     판정이 14일 넘음(아침 회차, 넘은 첫날과 그 뒤 7일마다)
  5. 아침 브리핑 — 오후 회차(화~토)에 오늘 날짜 브리핑 파일이 없음

    python3 stock_dashboard/tools/alerts.py --run <실행 id | latest> [--repo MaCho-guy/REALMAN-INVEST] [--wait 540]

실행이 아직 안 끝났으면 --wait 초까지 기다리고, 그래도 안 끝났으면 첫 줄이 '아직 수집 중' 이고
끝 코드 3 — 깨우기 작업이 같은 명령을 다시 부릅니다. 이 스크립트는 저장소에 아무것도 쓰지 않습니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent          # stock_dashboard/tools
APP_DIR = HERE.parent                                   # stock_dashboard
ROOT = APP_DIR.parent                                   # 저장소 맨 위
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

REPO = "MaCho-guy/REALMAN-INVEST"
KST = dt.timezone(dt.timedelta(hours=9))
#: 깨우기 예약 작업의 시각(KST) — 알림이 '지난 확인 뒤' 를 셀 때 씀
WAKES = ((6, 43), (15, 43))
#: 선행 EPS 이 값보다 크게 움직인 줄은 야후 이상값으로 보고 알리지 않음 (integrate.EPS_OUTLIER 와 같음)
EPS_OUTLIER = 1.0
TRACK_NAMES = {"dram": "D램", "nand": "낸드", "hbm": "HBM", "legacy": "레거시"}
MARKET_NAMES = {"kr": "한국", "us": "미국"}
PAPER_TRACKS = {"stable": "안정형", "growth": "성장형"}
CONCLUSION_WORDS = {"failure": "실패", "cancelled": "취소됨", "timed_out": "시간 초과",
                    "startup_failure": "시작 실패", "action_required": "확인 필요"}


# ── 시각 ──────────────────────────────────────────────────────────────────────────
def wake_window(now: dt.datetime) -> tuple[dt.datetime, dt.datetime]:
    """(지난 깨우기, 이번 깨우기) — now 이하 가장 최근 깨우기 시각과 그 앞 것 (KST)."""
    now = now.astimezone(KST)
    cands = []
    for back in (0, 1, 2):
        day = (now - dt.timedelta(days=back)).date()
        for h, m in WAKES:
            t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=KST)
            if t <= now:
                cands.append(t)
    cands.sort()
    return cands[-2], cands[-1]


def _kst(stamp: str | None) -> dt.datetime | None:
    """'2026-12-08T21:43:35Z' (GitHub) 또는 '2026-12-08 15:51' (KST, 수집기) → KST 시각."""
    if not stamp:
        return None
    s = str(stamp).strip()
    try:
        if "T" in s:
            return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(KST)
        return dt.datetime.strptime(s[:16], "%Y-%m-%d %H:%M").replace(tzinfo=KST)
    except ValueError:
        return None


# ── 1. 수집 ───────────────────────────────────────────────────────────────────────
_SNAP_RE = re.compile(r"실패 (\d+)/(\d+)")
#: 요약 실패 줄에서 원인 이름만 꺼냄 (키 값 · 응답 본문은 안 옮김 — collect.py 가 이미 가림)
SUMMARY_ERR_WORDS = ("authentication_error", "permission_error", "credit balance", "billing",
                     "rate_limit_error", "overloaded_error")


def run_lines(run: dict, log_text: str = "") -> list[str]:
    """이번 수집 실행 — 실패 · 경고만 (성공이고 깨끗하면 빈 목록)."""
    out = []
    start = _kst(run.get("createdAt"))
    when = f"{start:%H:%M} 시작" if start else "이번 회차"
    concl = run.get("conclusion") or ""
    if concl and concl != "success":
        out.append(f"수집 {CONCLUSION_WORDS.get(concl, concl)} ({when}) — 화면은 지난 회차 데이터")
    warns = []
    stop, last_err = "", ""
    for line in (log_text or "").splitlines():
        msg = line.split("Z ", 1)[-1].strip() if "Z " in line[:80] else line.strip()
        # 12/15 (사용자 승인): 리포트 AI 요약이 키 오류로 멈춰도 수집은 '성공' 이라 이틀간 몰랐음
        #  — collect.py 의 중단 문구(✗ 줄 다음 '→ … 남은 리포트는 보내지 않습니다')를 알림으로
        if msg.startswith("✗ ") and "Error" in msg:
            last_err = next((w for w in SUMMARY_ERR_WORDS if w in msg), last_err)
        if "남은 리포트는 보내지 않습니다" in msg and not stop:
            stop = ("API 키 또는 잔액 확인" if "키 또는 잔액" in msg
                    else "연달아 3건 실패" if "연달아" in msg else "중단")
        if "⚠" in msg:
            warns.append(msg)
        m = _SNAP_RE.search(msg) if "스냅샷" in msg else None
        if m and int(m.group(2)) and int(m.group(1)) * 10 > int(m.group(2)):
            warns.append(f"스냅샷 받기 실패 {m.group(1)}/{m.group(2)}")
    if warns:
        first = warns[0].replace("⚠", "").strip(" ·:")
        out.append(f"수집 경고 {len(warns)}줄 — {first[:70]}")
    if stop:
        out.append(f"리포트 AI 요약 중단 — {stop}" + (f" ({last_err})" if last_err else "")
                   + " · 새 리포트는 요약 없이 보임")
    return out


# ── 2. 모의 매수 ──────────────────────────────────────────────────────────────────
_PCT_RE = re.compile(r"\(([+\-−]?\d+(?:\.\d+)?%)\)")


def paper_lines(pf: dict, since: dt.datetime | None = None) -> list[str]:
    """이번 회차(시각 == last)에 산 · 판 종목 — 시장 · 묶음마다 한 줄.
    since 가 있고 last 가 그보다 앞이면(이번 실행이 모의 매수를 못 돌림) 알리지 않음 — 지난 거래를
    다시 알리지 않게."""
    last = (pf or {}).get("last")
    if not last:
        return []
    lt = _kst(last)
    if since is not None and (lt is None or lt < since - dt.timedelta(minutes=2)):
        return []
    names = {(p.get("m"), p.get("t")): p.get("n") for p in (pf.get("pos") or []) if isinstance(p, dict)}
    groups: dict[tuple[str, str], list[str]] = {}
    for ev in pf.get("events") or []:
        if not isinstance(ev, (list, tuple)) or len(ev) < 6 or ev[0] != last or ev[4] not in ("buy", "sell"):
            continue
        _d, m, track, t, kind, text = ev[:6]
        nm = names.get((m, t)) or t
        text = str(text or "")
        if kind == "sell":
            pct = _PCT_RE.search(text)
            why = text.split("—", 1)[1].strip() if "—" in text else ""
            why = why.replace("근거 깨짐:", "").strip()
            item = f"{nm} 매도" + (f" {pct.group(1)}" if pct else "") + (f" ({why[:28]})" if why else "")
        else:
            item = f"{nm} 매수" + ("(빈자리)" if "빈자리" in text else "")
        groups.setdefault((m, track), []).append(item)
    return [f"모의 매수 · {MARKET_NAMES.get(m, m)} {PAPER_TRACKS.get(tr, tr)}: " + " · ".join(items)
            for (m, tr), items in sorted(groups.items())]


# ── 3. 관심 종목 선행 EPS ─────────────────────────────────────────────────────────
def watch_names() -> dict[str, str]:
    """관심 목록(공개, config)의 {심사 표기: 이름}."""
    import config  # noqa: PLC0415

    out: dict[str, str] = {}
    for sec in (config.SECTION_LOCAL, config.SECTION_WATCHLIST):
        for inst in sec.instruments:
            sym = str(inst.symbol or "")
            key = sym if (sym.isdigit() and len(sym) == 6) else sym.upper().replace("-", ".")
            out.setdefault(key, inst.name)
    return out


def eps_lines(watch: list | None, names: dict | None = None, warn: float | None = None) -> list[str]:
    """이번 회차에 90일 변화가 경고선(config.EPS_DOWN_WARN, −5%) 아래로 내려간 관심 종목."""
    if warn is None:
        import config  # noqa: PLC0415
        warn = config.EPS_DOWN_WARN
    names = names or {}
    out = []
    for w in watch or []:
        if not isinstance(w, dict):
            continue
        c = (w.get("f") or {}).get("c90")
        p = w.get("p90")
        if c is None or p is None or abs(c) > EPS_OUTLIER or abs(p) > EPS_OUTLIER:
            continue
        if c <= warn < p:
            t = w.get("t")
            out.append(f"선행 EPS 하향: {names.get(t, t)} 90일 {c * 100:+.1f}% "
                       f"(지난 회차 {p * 100:+.1f}%, 야후)")
    return out


# ── 4. 사이클 기록 ────────────────────────────────────────────────────────────────
def _phase_diff(a: dict, b: dict) -> list[str]:
    out = []
    pa, pb = a.get("phases") or {}, b.get("phases") or {}
    for key in ("dram", "nand", "hbm", "legacy"):
        if pa.get(key) != pb.get(key) and pb.get(key):
            out.append(f"{TRACK_NAMES[key]} {pa.get(key) or '?'}→{pb[key]}")
    if a.get("lit") != b.get("lit") and b.get("lit") is not None:
        out.append(f"점등 {a.get('lit', '?')}→{b['lit']}/10")
    if a.get("status") != b.get("status") and b.get("status"):
        out.append(f"상태 {a.get('status') or '?'}→{b['status']}")
    return out


def cycle_lines(cyc: dict, now: dt.datetime, changed_at: dt.datetime | None,
                prev_wake: dt.datetime, cur_wake: dt.datetime) -> list[str]:
    """사이클 판정 기록(cycle_phase.json) — 지난 깨우기 뒤 고쳐졌으면 무엇이 바뀌었나 · 14일 넘음."""
    import cycle_phase  # noqa: PLC0415

    out = []
    as_of = None
    try:
        as_of = dt.date.fromisoformat(str(cyc.get("as_of"))[:10])
    except (TypeError, ValueError):
        pass
    if changed_at is not None and changed_at > prev_wake:
        hist = [h for h in (cyc.get("history") or []) if isinstance(h, dict)]
        label = f"사이클 기록 고침({as_of:%m/%d})" if as_of else "사이클 기록 고침"
        if len(hist) >= 2 and hist[-1].get("as_of") == cyc.get("as_of"):
            diff = _phase_diff(hist[-2], hist[-1])
            out.append(f"{label}: " + (" · ".join(diff) if diff else "국면 · 점등 그대로")
                       + (f" — {str(hist[-1].get('note'))[:40]}" if hist[-1].get("note") else ""))
        else:
            out.append(f"{label}: 가격 · 근거만 (판정 이력 줄 없음)")
    if as_of is not None and cur_wake.hour < 12:
        age = (now.astimezone(KST).date() - as_of).days
        lim = cycle_phase.STALE_PHASE_DAYS
        if age > lim and (age - lim - 1) % 7 == 0:
            out.append(f"사이클 판정 기록 {age}일 지남 (기준 {lim}일) — 다시 판정할 때")
    return out


# ── 5. 아침 브리핑 ────────────────────────────────────────────────────────────────
def briefing_lines(now: dt.datetime, cur_wake: dt.datetime, has_today: bool | None) -> list[str]:
    """오후 회차 · 화~토에 오늘 브리핑 파일이 없으면 한 줄. 모르면(has_today None) 아무것도."""
    day = now.astimezone(KST)
    if has_today is None or has_today or cur_wake.hour < 12 or day.weekday() not in (1, 2, 3, 4, 5):
        return []
    return [f"오늘({day:%m/%d}) 아침 브리핑이 대시보드에 저장되지 않음 (미국 휴장 다음 날이면 정상)"]


# ── 묶기 ──────────────────────────────────────────────────────────────────────────
def compose(lines: list[str], label: str) -> str:
    if not lines:
        return f"알릴 것 없음 ({label} 확인)"
    return "\n".join([f"대시보드 알림 {len(lines)}건 ({label})"] + [f"· {x}" for x in lines])


# ── 바깥 (git · gh) ───────────────────────────────────────────────────────────────
def _sh(args: list[str], timeout: float = 60.0) -> str:
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
    if r.returncode != 0:
        tail = ((r.stderr or r.stdout or "").strip().splitlines() or ["실패"])[-1]
        raise RuntimeError(tail)
    return r.stdout


def _json_at(ref: str, path: str) -> dict:
    try:
        return json.loads(_sh(["git", "show", f"{ref}:{path}"]))
    except Exception:  # noqa: BLE001
        return {}


def _run_info(repo: str, run: str) -> dict:
    if run == "latest":
        rows = json.loads(_sh(["gh", "run", "list", "-R", repo, "-w", "collect", "-L", "1",
                               "--json", "databaseId,status,conclusion,createdAt,event"]))
        return rows[0] if rows else {}
    return json.loads(_sh(["gh", "run", "view", str(run), "-R", repo,
                           "--json", "databaseId,status,conclusion,createdAt,event"]))


def _cycle_changed_at(repo: str) -> dt.datetime | None:
    out = _sh(["gh", "api", f"repos/{repo}/commits?path=stock_dashboard/cycle_phase.json&per_page=1",
               "--jq", ".[0].commit.committer.date"]).strip()
    return _kst(out)


def main(argv=None, *, runner=None, now: dt.datetime | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", default="latest")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--wait", type=float, default=540.0)
    a = ap.parse_args(argv)
    io = runner or {"run": _run_info, "log": lambda repo, rid: _sh(
        ["gh", "run", "view", str(rid), "-R", repo, "--log"], timeout=120),
        "fetch": lambda branch: _sh(["git", "fetch", "-q", "--depth", "1", "origin",
                                     f"+{branch}:refs/remotes/origin/{branch}"], timeout=120),
        "json": _json_at, "cycle_at": _cycle_changed_at,
        "has_brief": lambda name: subprocess.run(
            ["git", "cat-file", "-e", f"refs/remotes/origin/briefings:{name}"],
            cwd=str(ROOT), capture_output=True).returncode == 0,
        "cycle": lambda: json.loads((APP_DIR / "cycle_phase.json").read_text(encoding="utf-8")),
        "sleep": time.sleep}
    # 1) 실행이 끝날 때까지 (최대 --wait 초)
    t0 = time.time()
    try:
        run = io["run"](a.repo, a.run)
        while run.get("status") != "completed" and time.time() - t0 < a.wait:
            io["sleep"](20)
            run = io["run"](a.repo, str(run.get("databaseId") or a.run))
    except Exception as exc:  # noqa: BLE001
        print(f"알림 점검 실패: 수집 실행을 못 읽음 ({str(exc)[:80]})")
        return 1
    start = _kst(run.get("createdAt"))
    if run.get("status") != "completed":
        mins = int((dt.datetime.now(KST) - start).total_seconds() // 60) if start else 0
        print(f"아직 수집 중 ({mins}분째) — 같은 명령을 다시 실행")
        return 3
    now = now or dt.datetime.now(KST)
    prev_wake, cur_wake = wake_window(now)
    label = f"{start:%m/%d %H:%M} 수집" if start else "이번 수집"
    lines: list[str] = []
    try:
        lines += run_lines(run, io["log"](a.repo, run.get("databaseId")))
    except Exception:  # noqa: BLE001 - 로그를 못 읽어도 결과(실패 여부)는 위에서
        lines += run_lines(run, "")
    try:
        io["fetch"]("data")
        fetched = True
    except Exception as exc:  # noqa: BLE001
        fetched = False
        lines.append(f"알림 점검 일부 실패: data 브랜치를 못 받음 ({str(exc)[:60]})")
    if fetched and run.get("conclusion") == "success":
        ref = "refs/remotes/origin/data"
        try:
            lines += paper_lines(io["json"](ref, "paper_portfolio.json"), since=start)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"알림 점검 일부 실패: 모의 매수 ({type(exc).__name__})")
        try:
            names = watch_names()
            for m in ("kr", "us"):
                fp = io["json"](ref, f"funnel_{m}.json")
                made = fp.get("made")
                if made and start and dt.datetime.fromtimestamp(float(made), KST) < start:
                    continue                    # 이번 실행이 이 파일을 못 새로 씀 — 지난 값을 다시 알리지 않게
                lines += eps_lines(fp.get("watch"), names)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"알림 점검 일부 실패: 관심 종목 선행 EPS ({type(exc).__name__})")
    try:
        try:
            changed = io["cycle_at"](a.repo)
        except Exception:  # noqa: BLE001 - 고친 시각을 모르면 '고침' 알림만 건너뜀
            changed = None
        lines += cycle_lines(io["cycle"](), now, changed, prev_wake, cur_wake)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"알림 점검 일부 실패: 사이클 기록 ({type(exc).__name__})")
    try:                                        # 브리핑 브랜치는 없어도 다른 알림은 그대로
        io["fetch"]("briefings")
        lines += briefing_lines(now, cur_wake, io["has_brief"](f"{now.astimezone(KST):%Y-%m-%d}.md"))
    except Exception:  # noqa: BLE001
        pass
    print(compose(lines, label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
