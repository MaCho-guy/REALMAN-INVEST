"""
리포트 AI 요약 — 무엇을 요약하고, 어떻게 저장하고, 얼마나 쓰나.

수집기가 Claude API 로 요약한 글을 summaries.json 한 파일에 모아 data
브랜치에 올립니다. 앱은 그 파일을 읽어 반도체 리포트 카드에 붙입니다.

    {"version": 1, "items": {"industry:46967": {"summary": "…", "title": …,
      "broker": …, "date": …, "model": …, "at": 1794450000,
      "input_tokens": …, "output_tokens": …}}}

**비용을 묶는 장치.**
  · 이미 요약한 리포트는 다시 보내지 않습니다 (리서치 번호로 기억).
  · 한 번 돌 때 새로 요약하는 건수에 상한이 있습니다 (config.SUMMARY_MAX_NEW).
  · 목록마다 최근 몇 건만 봅니다 (config.SUMMARY_PER_LIST).
  · 리포트마다 앞 SUMMARY_MAX_PAGES 쪽만 보냅니다. 큰 PDF 도 받아서 앞쪽만
    자르고, 자른 것이 20 MB 를 넘으면 쪽수를 더 줄입니다.

**요약에 넣지 않는 것.** 투자의견 · 목표주가 · 매수/매도 권유 · 주가 방향 예측(단기 전망).
이 대시보드는 추천과 목표주가를 제시하지 않습니다 (증권사가 낸 숫자는 카드의 '증권사
제시' 줄에 따로 있습니다).

**규칙을 두 겹으로 (2026-12-04).** 프로젝트 필수 규칙은 넷 — 원문에 있는 내용만 ·
출처(쪽수) 표시 · 매수/매도 추천 · 목표주가 · 단기 전망 금지 · 원문에 없으면 "확인 불가".
12/03 점검에서 지시문에 뒤의 둘이 없었고, 요약 68건 중 2건이 추천 · 목표주가 문장을
옮겼습니다("분할매수를 검토할 시점" · "목표주가 변경을 하지 않았다").
  ① 지시문(PROMPT)에 빠진 규칙을 넣음.
  ② 코드로 한 번 더 — 추천 · 목표주가 문장(BANNED)은 저장할 때와 화면에 그릴 때
     줄째 뺍니다(scrub). 지시문만으로는 2/68 이 샜기 때문입니다. 예전에 저장된 요약은
     파일을 고치지 않고 그릴 때만 빼며, 리포트가 아직 목록에 있으면 다시 요약합니다
     (needs_redo). 뺀 줄 수는 카드에 적습니다.
  ③ 주가 방향 예측은 문장 모양이 너무 다양해 코드로 빼지 않습니다(지시문에 맡김) —
     의심 줄 수만 셉니다(OUTLOOK · tools/check_summaries.py).
"""
from __future__ import annotations

import json
import re
import time

VERSION = 1
#: 저장 파일에 남겨 둘 최대 건수 (오래된 것부터 버림).
KEEP_MAX = 400

PROMPT = """첨부한 PDF 는 한국 증권사의 리포트다. 한국어로 요약해라.

형식 (이 세 줄머리를 그대로 쓰고, 각 항목은 '- ' 로 시작하는 짧은 문장):
핵심 주장
- (최대 3개)
근거 숫자
- (최대 3개. 숫자와 단위, 괄호 안에 쪽수. 예: DRAM 계약가 +12% (3쪽))
가정 · 위험
- (리포트가 스스로 밝힌 전제나 위험, 최대 2개. 받은 쪽에 없으면 '- 확인 불가')

규칙:
- 문서에 적힌 내용만 쓴다. 문서에 없는 해석이나 배경 지식을 더하지 않는다.
- 투자의견, 목표주가, 매수·매도 권유, 업종 비중 의견(비중확대·축소), 추천 종목은 옮기지 않는다. "목표주가 유지 · 변경 없음", "분할매수를 검토할 시점" 처럼 돌려 말한 것도 옮기지 않는다.
- 주가 방향 예측(단기 전망)은 옮기지 않는다 — 주가가 오를 것 · 내릴 것, 반등 · 조정 · 박스권, 상승 여력, 저점 · 고점 판단, 매수 시점. 주가는 이미 지나간 사실(기간과 등락률)만 쓴다. 요약은 실적 · 업황 · 가격 · 수급 · 투자(CapEx)의 사실과 근거에 쓴다.
- 문서의 일부(앞쪽)만 받았을 수 있다. 받은 쪽에 있는 내용만 쓴다. 받은 쪽에서 확인할 수 없는 것은 짐작해 채우지 말고 '확인 불가' 라고 쓴다.
- 문장을 그대로 베끼지 말고 짧게 다시 쓴다.
- 전체 450자 이내. 머리말이나 맺음말을 붙이지 않는다."""


#: 요약에 옮기면 안 되는 문장 (추천 · 목표주가) — 걸린 줄은 저장 · 표시 때 줄째 뺍니다.
#: 좁게 잡습니다: 사실 문장에 흔한 낱말(비중 · 매수 · 목표)은 꼴이 분명할 때만.
#: 12/04 실제 요약 68건: 걸린 줄 2 (둘 다 실제 위반), "HBM 비중 확대" · "출하 목표가 상향" 같은 줄은 안 걸림.
BANNED: tuple[tuple[str, str], ...] = (
    ("목표주가", r"목표\s?주가|적정\s?주가|\bTP\s*[\d:]"),
    ("투자의견", r"투자\s?의견|(Buy|BUY|매수)\s*(의견|유지|상향|하향)|의견\s*(Buy|BUY|매수)"
                 r"|Overweight|Underweight|비중\s?(확대|축소)\s*(의견|유지|제시|추천)"
                 r"|(업종|섹터)\s*(투자)?\s*비중\s?(확대|축소)|[Tt]op\s?[Pp]ick|최선호|(추천|관심|선호)\s?종목"),
    ("매수 · 매도 권유", r"분할\s?매수|저가\s?매수|조정\s*시\s*매수"
                         r"|매수\s*(를|을)?\s*(추천|권고|권유|검토|유효|기회|관점|전략|대응|접근|시점)"
                         r"|매도\s*(를|을)?\s*(추천|권고|권유)|비중을?\s*(늘릴|늘려|줄일|줄여)"),
)
#: 주가 방향 예측으로 보이는 문장 — **빼지 않고 세기만** 합니다 (지시문이 잘 듣는지 재는 용도).
#: 꼴이 다양해 놓치는 것("당분간 박스권")과 잘못 잡는 것("과거 저점에서 … 반등의 조건은 아니었음")이 다 있습니다.
OUTLOOK = (r"상승\s?여력|업사이드|[Uu]pside|단기[^\n]{0,6}주가|박스권"
           r"|주가[^\n]{0,20}(전망|예상|반등|랠리|조정|회복|모멘텀|바닥|저점|고점)")
_BANNED_RE = tuple((name, re.compile(pat)) for name, pat in BANNED)
_OUTLOOK_RE = re.compile(OUTLOOK)
#: 뺀 줄만 있던 항목에 대신 넣는 줄
#: (BANNED 에 걸리는 낱말을 쓰면 이 줄이 다시 걸리므로 낱말을 피함 — 테스트로 확인)
SCRUB_NOTE = "(규칙에 따라 옮기지 않은 문장)"


_ITEM_RE = re.compile(r"^\s*(?:[-•·*]\s|\d+[.)]\s)")


def _is_item(line: str) -> bool:
    """항목 줄인가 — '- ' · '• ' · '· ' 와, 모델이 형식을 어겨 쓴 '* ' · '1. ' 도."""
    return bool(_ITEM_RE.match(line))


def violations(text: str) -> list[tuple[str, str]]:
    """요약 글에서 규칙에 걸린 줄 — [(걸린 규칙 이름, 줄)]. 줄머리(핵심 주장 등)는 보지 않음."""
    out = []
    for raw in (text or "").replace("\r", "").split("\n"):
        if not _is_item(raw):
            continue
        for name, rx in _BANNED_RE:
            if rx.search(raw):
                out.append((name, raw.strip()))
                break
    return out


def outlook_lines(text: str) -> list[str]:
    """주가 방향 예측으로 보이는 줄 (세기만 — 화면 · 저장에는 영향 없음)."""
    return [raw.strip() for raw in (text or "").replace("\r", "").split("\n")
            if _is_item(raw) and _OUTLOOK_RE.search(raw)]


def scrub(text: str) -> tuple[str, int]:
    """추천 · 목표주가 문장을 줄째 뺀 글과 뺀 줄 수. 한 묶음의 줄이 다 빠지면 SCRUB_NOTE 한 줄."""
    bad = {line for _name, line in violations(text)}
    if not bad:
        return text, 0
    out, dropped = [], 0
    pending_head = False      # 바로 앞이 줄머리이고 그 아래 남은 항목이 아직 없음
    lost_here = False
    for raw in (text or "").replace("\r", "").split("\n"):
        if raw.strip() in bad:
            dropped += 1
            lost_here = True
            continue
        if raw.strip() and not _is_item(raw):          # 새 줄머리
            if pending_head and lost_here:
                out.append(f"- {SCRUB_NOTE}")
            pending_head, lost_here = True, False
        elif raw.strip():
            pending_head = False
        out.append(raw)
    if pending_head and lost_here:
        out.append(f"- {SCRUB_NOTE}")
    return "\n".join(out), dropped


def key_of(report) -> str:
    """리포트를 가리키는 이름 — 'industry:46967' · 'company:97570'."""
    rid = (getattr(report, "research_id", "") or "").strip()
    if not rid:
        return ""
    kind = "company" if getattr(report, "kind", "") == "company" else "industry"
    return f"{kind}:{rid}"


def parse(text: str) -> dict:
    """저장 파일 글 → {이름: 항목}. 깨졌으면 빈 묶음."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {}
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, dict):
        return {}
    return {str(k): v for k, v in items.items()
            if isinstance(v, dict) and isinstance(v.get("summary"), str) and v["summary"].strip()}


def dump(items: dict) -> str:
    """{이름: 항목} → 저장 파일 글. 최근 KEEP_MAX 건만."""
    ordered = sorted(items.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:KEEP_MAX]
    return json.dumps({"version": VERSION, "made": int(time.time()),
                       "items": dict(ordered)}, ensure_ascii=False, indent=1)


def targets(lists: dict, existing: dict, per_list: int, max_new: int) -> list:
    """새로 요약할 리포트들. lists: {묶음 이름: [Report]} — 묶음을 돌아가며 고릅니다.

    PDF 주소가 있고 아직 요약이 없는 것만. 한 묶음이 상한을 다 쓰지 않게
    묶음마다 한 건씩 번갈아 뽑습니다 (최신 것부터).
    """
    queues = []
    for reports in lists.values():
        q = [r for r in list(reports)[:per_list]
             if key_of(r) and (key_of(r) not in existing or needs_redo(existing[key_of(r)]))
             and str(getattr(r, "pdf", "") or "").startswith(("https://", "http://"))]
        if q:
            queues.append(q)
    out, seen = [], set()
    while queues and len(out) < max_new:
        for q in list(queues):
            if not q:
                queues.remove(q)
                continue
            r = q.pop(0)
            if key_of(r) not in seen:
                seen.add(key_of(r))
                out.append(r)
            if len(out) >= max_new:
                break
        queues = [q for q in queues if q]
    return out


def entry(report, summary: str, model: str, usage: dict | None = None) -> dict:
    usage = usage or {}
    # 12/04: 추천 · 목표주가 문장은 저장하지 않음 (지시문이 놓쳤을 때의 두 번째 겹)
    summary, _dropped = scrub(summary)
    return {
        "summary": clean(summary), "title": getattr(report, "title", ""),
        "broker": getattr(report, "broker", ""), "date": getattr(report, "date", ""),
        "model": model, "at": int(time.time()),
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "pages_total": int(usage.get("pages_total") or 0),
        "pages_sent": int(usage.get("pages_sent") or 0),
    }


def needs_redo(item: dict) -> bool:
    """저장된 요약이 잘린 것인가 — 그렇다면 다시 요약합니다.

    2026-11-12 첫 실행(max_tokens 700)에서 출력이 딱 700 토큰에 끊긴 요약이
    저장됐습니다. 그때는 쪽수 칸이 없었으므로 그것으로 가립니다.

    2026-12-04: 추천 · 목표주가 문장이 든 요약도 다시 요약합니다(새 지시문으로). 새로 저장하는
    글은 entry 가 그런 줄을 빼므로, 다시 요약한 뒤에는 여기에 또 걸리지 않습니다(돈이 반복해 나가지 않음).
    """
    if violations(str(item.get("summary") or "")):
        return True
    return (not item.get("pages_sent")) and int(item.get("output_tokens") or 0) == 700


def clean(text: str, limit: int = 900) -> str:
    """요약 글을 다듬습니다 — 빈 줄·마크다운 굵은 표시 제거, 너무 길면 자름."""
    lines = []
    for raw in (text or "").replace("\r", "").split("\n"):
        line = raw.strip().replace("**", "").lstrip("#").strip()
        if line:
            lines.append(line)
    out = "\n".join(lines)
    return out if len(out) <= limit else out[:limit].rstrip() + "…"


def blocks(summary: str) -> list[tuple[str, list[str]]]:
    """요약 글 → [(줄머리, [항목…])]. 줄머리가 없으면 ('', [줄…]) 하나.

    추천 · 목표주가 문장은 여기서도 뺍니다 — 예전에 저장된 요약(파일은 그대로)을 그릴 때를 위해."""
    out: list[tuple[str, list[str]]] = []
    for line in clean(scrub(summary)[0]).split("\n"):
        if line.startswith(("- ", "• ", "· ")):
            if not out:
                out.append(("", []))
            out[-1][1].append(line[2:].strip())
        else:
            out.append((line.rstrip(":："), []))
    return [(h, items) for h, items in out if h or items]


def cost_usd(items: dict, in_per_mtok: float, out_per_mtok: float) -> float:
    """저장된 사용량으로 대략 든 돈 (참고용 — 실제 청구는 Console 을 보십시오)."""
    tin = sum(int(v.get("input_tokens") or 0) for v in items.values())
    tout = sum(int(v.get("output_tokens") or 0) for v in items.values())
    return tin / 1e6 * in_per_mtok + tout / 1e6 * out_per_mtok
