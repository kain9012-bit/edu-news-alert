from __future__ import annotations

import hashlib
import html as html_lib
import io
import json
import os
import re
import struct
import sys
import time
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlparse, urlunparse
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    import olefile
except ImportError:  # pragma: no cover - optional outside the workflow
    olefile = None

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover - optional outside the workflow
    PdfReader = None

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT / "public"
SOURCES_PATH = ROOT / "crawler" / "sources.json"
NEWS_PATH = PUBLIC_DIR / "news.json"
LATEST_PATH = PUBLIC_DIR / "latest.json"
STATUS_PATH = PUBLIC_DIR / "status.json"
PUBLIC_SOURCES_PATH = PUBLIC_DIR / "sources.json"

KST = timezone(timedelta(hours=9))
RETENTION_DAYS = int(__import__("os").environ.get("RETENTION_DAYS", "14"))
COLLECTION_WINDOW_HOURS_OVERRIDE = __import__("os").environ.get("COLLECTION_WINDOW_HOURS")
BRIEFING_HOUR_KST = int(__import__("os").environ.get("BRIEFING_HOUR_KST", "8"))
# 마감 시각보다 이만큼 일찍 돌려도 '오늘 마감분'으로 본다.
# GitHub 예약 실행이 몇 시간씩 밀려서 수집을 앞당겨 걸어두기 위한 여유값.
BRIEFING_EARLY_GRACE_MINUTES = int(
    __import__("os").environ.get("BRIEFING_EARLY_GRACE_MINUTES", "0")
)
MAX_ITEMS_TOTAL = int(__import__("os").environ.get("MAX_ITEMS_TOTAL", "3000"))
MAX_ITEMS_PER_SOURCE = int(__import__("os").environ.get("MAX_ITEMS_PER_SOURCE", "20"))
TIMEOUT_SECONDS = int(__import__("os").environ.get("REQUEST_TIMEOUT_SECONDS", "30"))

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "edu-news-alert/0.1 (+https://github.com/kain9012-bit/edu-news-alert)",
        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.7,en;q=0.6",
    }
)
SESSION.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=3,
            connect=3,
            read=2,
            backoff_factor=1.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=frozenset(["GET", "HEAD"]),
        )
    ),
)
SESSION.mount("http://", HTTPAdapter(max_retries=2))

DATE_PATTERNS = [
    r"(20\d{2})[.\-/년\s]+(\d{1,2})[.\-/월\s]+(\d{1,2})",
    r"(\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})",
]

GENERIC_TITLE_PHRASES = [
    "상단영역",
    "시스템안내",
    "전북교육소식",
    "제주교육소식",
    "요청하신 페이지를 찾을수 없습니다",
    "요청하신 페이지를 찾을 수 없습니다",
    "자율 균형 미래 경기도교육청",
    "GYEONGGIDO OFFICE OF EDUCATION",
    "보도자료 | 경기도교육청",
    "보도자료",
    "뉴스/소식",
]

PREFER_LIST_TITLE = {
    "gyeonggi",
    "busan",
    "daegu",
    "incheon",
    "sejong",
    "gyeongbuk",
    # chungnam은 2026-10 '본청소식' 게시판으로 옮긴 뒤 목록 링크에 본문 미리보기가
    # 붙어 나와 목록 제목을 쓰면 제목이 오염된다. 상세 페이지 og:title을 쓴다.
    "jeju",
}

DATA_ID_ONLY_SOURCES = {
    "gyeonggi",
    "busan",
    "incheon",
    "chungbuk",
    "gyeongbuk",
    # 세종·대구는 목록 <a>의 href가 javascript:라 데이터 속성에서만 글번호를 얻는다.
    "sejong",
    "daegu",
}

# 목록 앵커에서 글번호를 담고 있는 데이터 속성 후보.
# 세종: <a class="nttInfoBtn" data-id="3072510">
# 대구: <a data-nm="nttSn" data-param="2212832">
SEQ_DATA_ATTRS = (
    "data-id",
    "data-param",
    "data-ntt-sn",
    "data-nttsn",
    "data-seq",
    "data-board-seq",
)
# 기본 선택자를 넓히면 좌측 메뉴의 data-id까지 글로 잡힌다(충북에서 확인).
# 사이트별로 sources.json의 linkSelector로만 넓힌다.
DEFAULT_SEQ_ANCHOR_SELECTOR = "a.nttInfoBtn[data-id]"

RETIRED_SOURCE_IDS = {
    "gwangju",
    "jeonnam",
    "jeonbuk_institute",
    "jeonbuk_support",
    "jngj_s1n2",
    "jngj_s1n3",
}

NOTICE_TITLE_PHRASES = [
    "보도자료 서식",
    "보도(홍보)자료 제출방법",
    "보도자료 작성 서식",
]

TITLE_SELECTORS = {
    "seoul": [".news_view_tit", ".view_title", "h1", "h2"],
    "gyeonggi": [".board_view .tit", ".view_title", ".title", "h1", "h2"],
    "busan": [".bbs_ViewA h3", "h3", ".tit"],
    "daegu": [".bbs_ViewA h3", "h3"],
    "incheon": [".bbs_ViewA h3", ".bbs_ViewA", ".subContent"],
    "gwangju": [".subject", ".view_top .subject"],
    "daejeon": ["article.board-text h2.tit", "#container h2.tit"],
    "ulsan": ["h3.vtitle .tit", ".bd-view__vhead h3.vtitle .tit", ".bd-view__vhead h3.vtitle"],
    "sejong": [".bbs_ViewA h3", ".bbs_ViewA", "#cntntsView"],
    "gangwon": [".board_detail .title", ".bo_head .title"],
    "chungbuk": [".bbs_ViewA h3", "h3"],
    "chungnam": ["article.board-text h1.tit", ".board-text h1.tit", ".tit"],
    "jeonnam": [".article-view-header h3.heading", ".aht-title-view", "header.article-view-header h3.heading"],
    "jngj_s1n1": [".article-view-header h3.heading", ".aht-title-view", "header.article-view-header h3.heading"],
    "gyeongbuk": ["th.title", ".title"],
    "gyeongnam": [".bd-view__vhead h3.vtitle .tit", ".bd-view__vhead h3.vtitle", ".bd-view__vhead .tit"],
    "jeju": [".bdvTit", ".bdvTitWrap .bdvTit"],
    "moe": ["h3", ".tit", ".title"],
}

CONTENT_SELECTORS = {
    "jeonbuk": [".bbs_con", ".board_view"],
    # 2026-09 개편으로 .board-content-inner 로 바뀌었다. 옛 선택자도 남겨 둔다.
    "seoul": [".board-content-inner", "#view_txt", ".news_view", ".view_cont"],
    "gyeonggi": [".bbsV_cont", "#contents", ".board_view", ".view_cont"],
    "busan": [".bbsV_cont"],
    "daegu": [".bbsV_cont"],
    "incheon": [".bbsV_cont"],
    "gwangju": [".press_content", "#EditorViewer"],
    "daejeon": [".viewBox"],
    "ulsan": [".bd-view__vcontent .txt", ".bd-view__vcontent"],
    "sejong": [".bbsV_cont"],
    "gangwon": [".bo_con"],
    "chungbuk": [".bbsV_cont"],
    # .article_body: 2026-10 '본청소식'(news/view.do) / .viewBox: 옛 '언론보도' 게시판
    "chungnam": [".article_body", ".viewBox"],
    "jeonnam": ["#article-view-content-div"],
    "jngj_s1n1": ["#article-view-content-div"],
    "gyeongbuk": [],
    "gyeongnam": [".bd-view__vcontent .txt", ".bd-view__vcontent"],
    "jeju": [".bdvCntWrap"],
    "moe": ["#txt"],
}

# 대구는 상세 페이지에 본문이 없고 첨부 한글파일에만 내용이 있다.
PREFER_ATTACHMENT_SOURCES = {"gyeongbuk", "jeju", "moe", "daegu"}
DOCUMENT_EXTENSIONS = (".hwp", ".hwpx", ".pdf", ".docx")
BOILERPLATE_PHRASES = [
    "본문 바로가기",
    "본문바로가기",
    "메뉴열기",
    "전체메뉴",
    "QUICK MENU",
    "보도자료 게시판 상세보기 테이블",
    "이 보도자료의 첨부파일을 확인해 보세요",
    "첨부파일 다운로드 횟수",
    "개인정보처리방침",
    "콘텐츠 만족도 조사",
]
HARD_FAILURE_PHRASES = [
    "QUICK MENU",
    "본문 바로가기",
    "본문바로가기",
    "보도자료 게시판 상세보기 테이블",
    "이 보도자료의 첨부파일을 확인해 보세요",
]

REMOVE_SELECTORS = [
    "script",
    "style",
    "noscript",
    ".file",
    ".attach",
    ".view_file",
    ".bbsV_atchmnfl",
    ".fieldBox",
    ".bdvFileWrap",
    ".bd-view__vattach",
    ".bo_file",
    ".btn_area",
    ".btnGrp",
    ".sns",
    ".listNavi",
    ".hwp_editor_board_content",
    ".boardViewInfo",
    ".bdvTopWrap",
    ".view-btns",
]


def now_kst() -> datetime:
    return datetime.now(KST)


try:  # 한국 공휴일(음력·대체공휴일 포함). 없으면 주말만 쉬는 것으로 본다.
    import holidays as _holidays

    _KR_HOLIDAYS = _holidays.KR()
except Exception:  # noqa: BLE001
    _KR_HOLIDAYS = None


def is_business_day(day: date) -> bool:
    """주말·공휴일이 아닌 날. 보도자료가 올라오는 날을 뜻한다."""
    if day.weekday() >= 5:
        return False
    return not (_KR_HOLIDAYS is not None and day in _KR_HOLIDAYS)


def previous_business_day(day: date) -> date:
    cur = day - timedelta(days=1)
    for _ in range(30):  # 연휴가 아무리 길어도 30일은 넘지 않는다
        if is_business_day(cur):
            return cur
        cur -= timedelta(days=1)
    return cur


def collection_window_hours(window_end: datetime) -> int:
    """직전 영업일 마감부터 이번 마감까지를 모두 담는다.

    주말은 물론 추석·설 연휴도 자동으로 포함된다. 예를 들어 2026년 추석
    연휴(9/24~9/26) 뒤 첫 출근일인 9/28(월)은 9/23(수) 06:00부터 모은다.
    """
    if COLLECTION_WINDOW_HOURS_OVERRIDE:
        return max(1, int(COLLECTION_WINDOW_HOURS_OVERRIDE))
    previous = previous_business_day(window_end.date())
    return max(24, (window_end.date() - previous).days * 24)


def briefing_window(reference: datetime | None = None) -> tuple[datetime, datetime]:
    current = reference or now_kst()
    window_end = current.replace(hour=BRIEFING_HOUR_KST, minute=0, second=0, microsecond=0)
    if current + timedelta(minutes=BRIEFING_EARLY_GRACE_MINUTES) < window_end:
        window_end -= timedelta(days=1)
    window_hours = collection_window_hours(window_end)
    return window_end - timedelta(hours=window_hours), window_end


def read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return fallback


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def compact_for_comparison(text: str) -> str:
    return re.sub(r"[\s\u00a0]+", "", text or "").strip()


def semantic_comparison_key(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", text or "").lower()


def has_repeated_title(text: str, title: str) -> bool:
    title_core = re.sub(r"^\[[^\]]+\]", "", title or "").strip()
    title_key = semantic_comparison_key(title_core)
    text_key = semantic_comparison_key(text)
    return len(title_key) >= 8 and text_key.startswith(title_key)


def strip_repeated_title(text: str, title: str) -> str:
    cleaned = clean_content_text(text)
    compact_title = compact_for_comparison(title)
    if len(compact_title) < 8:
        return cleaned

    pattern = r"^\s*" + r"\s*".join(re.escape(char) for char in compact_title) + r"(?:\s+|$)"
    for _ in range(2):
        updated = re.sub(pattern, "", cleaned, count=1, flags=re.DOTALL).lstrip()
        if updated == cleaned:
            break
        cleaned = updated
    title_core = re.sub(r"^\[[^\]]+\]", "", title or "").strip()
    chars = semantic_comparison_key(title_core)
    if chars:
        separator = r"[^0-9A-Za-z가-힣]*"
        # 강원처럼 본문이 '□ 제목 □'로 시작하면 선행 기호 때문에 제목이 안 떨어져
        # has_repeated_title에 걸려 자료가 통째로 버려졌다. 앞머리 기호도 함께 먹는다.
        semantic_pattern = (
            r"^"
            + separator
            + separator.join(re.escape(char) for char in chars)
            # 제목 바로 뒤에 공백 없이 괄호·기호가 붙는 자료가 있어 공백만 기대하면 안 된다.
            + r"(?:[^0-9A-Za-z가-힣]|$)"
        )
        # 머리글과 본문 첫 문단에 제목이 두 번 나오는 자료가 있어 반복해서 떼어낸다.
        for _ in range(3):
            if not has_repeated_title(cleaned, title):
                break
            # semantic_comparison_key가 소문자로 바꾸므로 대소문자를 무시해야 한다.
            # (KAIST·AI·FFK처럼 본문이 대문자인 자료가 안 잡혀 통째로 버려졌다.)
            updated = re.sub(
                semantic_pattern, "", cleaned, count=1, flags=re.DOTALL | re.IGNORECASE
            ).lstrip()
            if updated == cleaned:
                break
            cleaned = updated
    return cleaned


def strip_attachment_header(text: str, title: str) -> str:
    cleaned = clean_content_text(text)
    lines = [line for line in cleaned.splitlines() if line.strip()]
    title_core = re.sub(r"^\[[^\]]+\]", "", title or "").strip()
    title_key = semantic_comparison_key(title_core)
    if len(title_key) < 8:
        return cleaned

    separator = r"[^0-9A-Za-z가-힣]*"
    title_pattern = separator.join(re.escape(char) for char in title_key)
    matches = list(re.finditer(title_pattern, cleaned, flags=re.DOTALL | re.IGNORECASE))
    for match in reversed(matches):
        remainder = clean_content_text(cleaned[match.end():])
        if len(normalize_space(remainder)) >= 10:
            return remainder

    for index, line in enumerate(lines):
        line_key = semantic_comparison_key(line)
        minimum_match_length = max(8, int(len(title_key) * 0.6))
        if len(line_key) >= minimum_match_length and (title_key in line_key or line_key in title_key):
            remainder = clean_content_text("\n".join(lines[index + 1:]))
            if len(normalize_space(remainder)) >= 10:
                return remainder
    return cleaned


def summary_quality_score(text: str, title: str = "") -> int:
    normalized = normalize_space(text)
    if not normalized:
        return -1000

    score = min(len(normalized), 1200)
    score += min(300, sum(normalized.count(mark) for mark in ["다.", "했다.", "밝혔다", "추진", "지원"]) * 30)
    score -= sum(350 for phrase in BOILERPLATE_PHRASES if phrase.lower() in normalized.lower())
    if has_repeated_title(text, title):
        score -= 120
    if len(normalized) < 120:
        score -= 500
    return score


def is_low_quality_summary(text: str, title: str = "") -> bool:
    normalized = normalize_space(text)
    if len(normalized) < 120:
        return True
    lowered = normalized.lower()
    if any(phrase.lower() in lowered for phrase in HARD_FAILURE_PHRASES):
        return True
    boilerplate_hits = sum(1 for phrase in BOILERPLATE_PHRASES if phrase.lower() in lowered)
    return boilerplate_hits >= 2 or summary_quality_score(text, title) < 100


def has_hard_failure_boilerplate(text: str) -> bool:
    lowered = normalize_space(text).lower()
    return any(phrase.lower() in lowered for phrase in HARD_FAILURE_PHRASES)


def stable_id(source_id: str, url: str) -> str:
    return f"{source_id}-{hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]}"


# 예열 요청을 이미 마친 사이트(호스트 기준). 매 요청마다 반복하지 않는다.
_WARMED_HOSTS: set[str] = set()


def warm_up(source: dict[str, Any] | None) -> None:
    """세션 쿠키가 없으면 SSO로 튕겨내는 사이트(대구)를 위해 먼저 몇 페이지를 훑는다."""
    urls = (source or {}).get("warmupUrls") or []
    if not urls:
        return
    host = urlparse(urls[0]).netloc
    if host in _WARMED_HOSTS:
        return
    for url in urls:
        try:
            SESSION.get(url, timeout=TIMEOUT_SECONDS)
        except requests.RequestException:
            pass
    _WARMED_HOSTS.add(host)


def apply_proxy(url: str, source: dict[str, Any] | None = None) -> str:
    """서울에서 도는 중계를 거치는 주소로 바꾼다.

    한국 공공기관 사이트 상당수가 해외 IP를 막아서, 미국에서 도는 GitHub
    Actions로는 기관이 하나씩 차례로 끊긴다(세종·인천·충북에서 확인).
    중계는 Vercel 서울 리전 함수(web/api/fetch-board.mjs)이고
    BOARD_PROXY_URL로 주소를 넘긴다. 설정이 없으면 직접 받는다(로컬·한국).
    """
    base = os.environ.get("BOARD_PROXY_URL", "").strip()
    if not base or (source or {}).get("proxy") is False:
        return url
    return f"{base.rstrip('/')}?url={quote(url, safe='')}"


def fetch_bytes(url: str, source: dict[str, Any] | None = None) -> bytes:
    """첨부파일도 게시판과 같은 길(서울 중계)로 받는다.

    교육부·경북·제주·대구는 본문이 웹페이지에 없고 첨부 한글파일에만 있어서,
    첨부만 직접 받다가 그 사이트가 막히면 '제목은 멀쩡한데 본문만 비는' 상태가
    된다. 중계가 말썽이면 직접 받는 것으로 되돌린다.
    """
    proxied = apply_proxy(url, source)
    if proxied != url:
        try:
            res = SESSION.get(proxied, timeout=TIMEOUT_SECONDS)
            res.raise_for_status()
            return res.content
        except requests.RequestException as exc:
            print(
                f"첨부 중계 실패({type(exc).__name__}) — 직접 요청으로 대체: {url[:80]}",
                file=sys.stderr,
            )
    res = SESSION.get(url, timeout=TIMEOUT_SECONDS, verify=tls_verify(source))
    res.raise_for_status()
    return res.content


# 중간 인증서를 빼고 보내는 사이트(강원)용. 기본 인증서 묶음에 보충 인증서를 더한다.
EXTRA_CA_PATH = Path(__file__).resolve().parent / "certs" / "extra-ca.pem"
_CA_BUNDLE: str | None = None


def ca_bundle() -> str:
    global _CA_BUNDLE
    if _CA_BUNDLE is None:
        import certifi
        import tempfile

        bundle = Path(tempfile.gettempdir()) / "edu-news-ca-bundle.pem"
        bundle.write_text(
            Path(certifi.where()).read_text(encoding="utf-8")
            + "\n"
            + EXTRA_CA_PATH.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        _CA_BUNDLE = str(bundle)
    return _CA_BUNDLE


def tls_verify(source: dict[str, Any] | None) -> bool | str:
    verify: bool | str = not (source or {}).get("verifySsl") is False
    if verify and (source or {}).get("extraCa") and EXTRA_CA_PATH.exists():
        verify = ca_bundle()
    return verify


def _get_text(url: str, source: dict[str, Any] | None) -> str:
    verify = tls_verify(source)
    res = SESSION.get(url, timeout=TIMEOUT_SECONDS, verify=verify)
    res.raise_for_status()
    if not res.encoding or res.encoding.lower() == "iso-8859-1":
        res.encoding = res.apparent_encoding or "utf-8"
    return res.text


def fetch_text(url: str, source: dict[str, Any] | None = None) -> str:
    """중계를 우선 쓰고, 중계가 말썽이면 직접 받는 것으로 되돌린다.

    중계 한 곳에 모든 기관이 걸리므로, 중계가 죽었을 때 전부 멈추지 않도록
    직접 요청을 남겨 둔다. 한국에서 돌릴 때는 애초에 중계를 타지 않는다.
    """
    warm_up(source)
    proxied = apply_proxy(url, source)
    if proxied == url:
        return _get_text(url, source)
    try:
        return _get_text(proxied, source)
    except requests.RequestException as exc:
        print(f"중계 실패({type(exc).__name__}) — 직접 요청으로 대체: {url[:90]}", file=sys.stderr)
        return _get_text(url, source)


def url_matches(url: str, source: dict[str, Any]) -> bool:
    include = source.get("include") or []
    exclude = source.get("exclude") or []
    if include and not all(part in url for part in include):
        return False
    return not any(part in url for part in exclude)


def add_query(url: str, params: dict[str, str]) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key, value in params.items():
        if value:
            query[key] = [value]
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))


def detail_url_from_seq(source: dict[str, Any], seq: str) -> str | None:
    detail_path = source.get("detailPath")
    seq_param = source.get("seqParam")
    if not detail_path or not seq_param or not seq:
        return None
    list_query = parse_qs(urlparse(source["listUrl"]).query)
    params = {seq_param: seq}
    # "key"는 강원처럼 게시판 식별자를 base64로 넘기는 곳에서 상세 조회에도 필요하다.
    for key in ["bbsId", "mi", "boardID", "m", "s", "searchCate", "key"]:
        if key in list_query:
            params[key] = list_query[key][0]
    params.update({str(key): str(value) for key, value in source.get("detailParams", {}).items()})
    return add_query(urljoin(source["listUrl"], detail_path), params)


# '제목 - 사이트명', '제목 | 기관명' 꼴에서 뒤쪽이 사이트·메뉴 이름이라는 단서.
TITLE_SUFFIX_HINTS = (
    "교육청", "교육부", "누리집", "홈페이지", "홍보관", "보도자료", "교육소식",
    "뉴스", "소식", "Office", "OFFICE", "Education", "EDUCATION",
)
# 앞쪽이 기관·학교 이름 하나뿐이면 '사이트명'을 뗀 게 아니라 제목을 자른 것이다
# (예: '대전시교육청 - IBO, 대전 IB 교육지구 협력 강화' → '대전시교육청').
ENTITY_ONLY = re.compile(
    r"^[가-힣A-Za-z0-9·\s]{0,20}(?:교육청|교육부|교육지원청|학교|고등학교|중학교|초등학교|고|중|초|대학교|대학|센터|교육원|연구원)$"
)


def strip_site_suffix(text: str) -> str:
    """끝에 붙은 사이트·메뉴 이름만 떼고, 제목 안의 붙임표는 건드리지 않는다."""
    for delimiter in [" < ", " | ", " - "]:
        if delimiter not in text:
            continue
        left, right = (part.strip() for part in text.split(delimiter, 1))
        if (
            len(left) >= 5
            and len(right) <= 30
            and any(hint in right for hint in TITLE_SUFFIX_HINTS)
            and not ENTITY_ONLY.match(left)
        ):
            return left
    return text


def clean_candidate_title(text: str) -> str:
    # 경북 목록은 제목의 따옴표를 두 번 감싸 내보내 '&apos;'가 글자로 남는다.
    text = html_lib.unescape(html_lib.unescape(text or ""))
    text = normalize_space(text)
    text = re.sub(r"^(닫기\s+)+", "", text)
    text = strip_site_suffix(text)
    for marker in ["작성자", "등록일", "조회수", "담당부서", "▢", "□", "○"]:
        idx = text.find(marker)
        if idx > 8:
            text = text[:idx]
    text = re.sub(r"\s+\d{4}[.-]\d{2}[.-]\d{2}.*$", "", text)
    text = re.sub(r"\s+\d{2}[.-]\d{2}[.-]\d{2}.*$", "", text)
    # 목록 번호('38505 제목')를 뗀다. '2027 수능…'처럼 연도로 시작하는 제목은 남긴다.
    text = re.sub(r"^(?!20[2-4]\d\s)\d+\s+", "", text)
    text = re.sub(r"\s*새글\s*$", "", text)
    # 세종·강원처럼 제목 앞에 새글 표시(N/NEW/새글)가 붙는 목록을 정리한다.
    text = re.sub(r"^(?:N|NEW|새글)\s+(?=\S)", "", text)
    return normalize_space(text).strip(" -|·")


# 메뉴·사이트 이름. 제목 '전체'가 이것일 때만 버린다. 예전엔 '보도자료'가 들어가기만
# 해도 버려서 "…우수 보도자료 첫 시상" 같은 진짜 제목이 사이트 이름으로 바뀌었다.
GENERIC_TITLE_EXACT = {
    "보도자료", "뉴스/소식", "경남교육홍보관", "교육홍보관", "서울교육소식",
    "충남에듀있슈", "민원/참여", "대구교육홍보관", "강원교육홍보관",
}


def is_generic_title(text: str) -> bool:
    title = normalize_space(text or "")
    if len(title) < 5 and title not in {"보도자료"}:
        return True
    bare = re.sub(r"[\s|>:·\-]+", "", title)
    if title in GENERIC_TITLE_EXACT or bare in {re.sub(r"[\s|>:·\-]+", "", g) for g in GENERIC_TITLE_EXACT}:
        return True
    # 사이트 이름 뒤에 메뉴 경로가 붙은 꼴('경남교육홍보관 : HOME > 보도자료')
    if any(title.startswith(g) and re.search(r"HOME|>|:", title) for g in GENERIC_TITLE_EXACT):
        return True
    return any(phrase in title for phrase in GENERIC_TITLE_PHRASES if phrase not in GENERIC_TITLE_EXACT)


def needs_refetch(item: dict[str, Any]) -> bool:
    title = item.get("title", "")
    summary = item.get("summary", "")
    return (
        is_generic_title(title)
        or is_low_quality_summary(summary, title)
        or has_repeated_title(summary, title)
    )


def is_usable_item(item: dict[str, Any]) -> bool:
    if item.get("sourceId") in RETIRED_SOURCE_IDS:
        return False
    title = normalize_space(item.get("title", ""))
    summary = normalize_space(item.get("summary", ""))
    if item.get("sourceId") == "incheon" and not item.get("bundleIndex") and re.search(r"외\s*\d+건", title):
        return False
    return (
        bool(title)
        and title != "제목 없음"
        and not is_generic_title(title)
        and not is_notice_title(title)
        and len(summary) >= 40
        and not has_hard_failure_boilerplate(summary)
        and not has_repeated_title(summary, title)
    )


def row_text(tag: Any) -> str:
    parent = tag.find_parent(["tr", "li", "div", "article"])
    return normalize_space(parent.get_text(" ", strip=True)) if parent else normalize_space(tag.get_text(" ", strip=True))


def is_notice_title(text: str) -> bool:
    title = normalize_space(text or "")
    return any(phrase in title for phrase in NOTICE_TITLE_PHRASES)


def collect_moe_links(source: dict[str, Any], soup: BeautifulSoup) -> list[dict[str, str]]:
    seen: set[str] = set()
    links: list[dict[str, str]] = []
    for a in soup.find_all("a"):
        onclick = str(a.get("onclick") or "")
        match = re.search(r"goView\(['\"](\d+)['\"]\s*,\s*['\"](\d+)['\"]", onclick)
        if not match:
            continue
        board_id, board_seq = match.groups()
        url = add_query(
            urljoin(source["listUrl"], source.get("detailPath") or "/boardCnts/viewRenew.do"),
            {
                "boardID": board_id,
                "boardSeq": board_seq,
                "lev": "0",
                "m": "020402",
                "s": "moe",
            },
        )
        title = clean_candidate_title(a.get_text(" ") or row_text(a))
        if is_notice_title(title) or not url_matches(url, source) or url in seen:
            continue
        seen.add(url)
        links.append({"url": url, "title": title, "listText": row_text(a)})
    return links[:MAX_ITEMS_PER_SOURCE]


def _rss_field(block: str, tag: str) -> str:
    match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", block, re.S | re.I)
    if not match:
        return ""
    value = re.sub(r"^<!\[CDATA\[|\]\]>$", "", match.group(1).strip())
    return normalize_space(html_lib.unescape(value))


def collect_rss_links(source: dict[str, Any]) -> list[dict[str, str]]:
    """RSS 피드로 특정 섹션만 정확히 수집한다.

    전남광주 통합청처럼 목록 페이지의 섹션 필터와 페이지네이션이 HTTP 요청에서
    동작하지 않는 사이트를 위해, CMS가 제공하는 섹션별 RSS(예: 본청 전용 S1N1.xml)를
    사용한다. 피드는 서버에서 이미 해당 섹션만 담아 주므로 배지 필터가 필요 없다.
    """
    feed_url = source["rssUrl"]
    xml = fetch_text(feed_url, source)
    seen_ids: set[str] = set()
    links: list[dict[str, str]] = []

    for block in re.findall(r"<item>(.*?)</item>", xml, re.S | re.I):
        link = _rss_field(block, "link")
        if not link or not url_matches(link, source):
            continue
        query = parse_qs(urlparse(link).query)
        idxno = (query.get("idxno") or [""])[0]
        if idxno and idxno in seen_ids:
            continue
        title = clean_candidate_title(_rss_field(block, "title"))
        if not title or is_notice_title(title):
            continue
        pub_date = _rss_field(block, "pubDate")
        if idxno:
            seen_ids.add(idxno)
        links.append({"url": link, "title": title, "listText": f"{pub_date} {title}".strip()})

    return links[:MAX_ITEMS_PER_SOURCE]


def canonical_url(url: str, source: dict[str, Any]) -> str:
    """글 주소를 정해진 쿼리만 남긴 한 가지 꼴로 맞춘다.

    충남 본청소식은 같은 글이 머리기사 자리에서는 m=0201 없이, 목록에서는 붙여서
    나온다. 주소가 다르면 글 고유번호(stable_id)도 달라져 같은 글이 두 번 쌓이므로,
    sources.json의 canonicalParams에 적힌 쿼리만 그 순서대로 남긴다.
    """
    keep = source.get("canonicalParams")
    if not keep:
        return url
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if not all(query.get(name) for name in keep):
        return url
    return urlunparse(parsed._replace(query=urlencode([(n, query[n][0]) for n in keep])))


def collect_links(source: dict[str, Any], html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    seen: set[str] = set()
    links: list[dict[str, str]] = []
    source_id = source["id"]

    if source_id == "moe":
        return collect_moe_links(source, soup)

    if source_id not in DATA_ID_ONLY_SOURCES:
        for a in soup.find_all("a"):
            href = a.get("href") or ""
            title = clean_candidate_title(a.get_text(" ") or row_text(a))
            if not href or is_notice_title(title):
                continue
            url = canonical_url(urljoin(source["listUrl"], href), source)
            if url_matches(url, source) and url not in seen:
                seen.add(url)
                links.append({"url": url, "title": title, "listText": row_text(a)})

    seq_param = source.get("seqParam")
    if seq_param:
        if source_id in DATA_ID_ONLY_SOURCES:
            tags = soup.select(source.get("linkSelector") or DEFAULT_SEQ_ANCHOR_SELECTOR)
        else:
            tags = soup.find_all(True)
        for tag in tags:
            attrs = tag.attrs
            seq = None
            for name in SEQ_DATA_ATTRS:
                if attrs.get(name):
                    seq = str(attrs.get(name))
                    break
            if not seq:
                onclick = str(attrs.get("onclick") or "")
                match = re.search(r"(?:nttSn|boardSeq|dataId|seq)['\"\s,:=]+(\d+)", onclick)
                if not match:
                    match = re.search(r"\b(\d{5,})\b", onclick)
                if match:
                    seq = match.group(1)
            url = detail_url_from_seq(source, seq or "")
            # 대구처럼 링크 텍스트에 부서·날짜가 섞이는 곳은 title 속성이 더 정확하다.
            title = clean_candidate_title(
                str(attrs.get("title") or "") or tag.get_text(" ") or row_text(tag)
            )
            if is_notice_title(title):
                continue
            if url and url_matches(url, source) and url not in seen:
                seen.add(url)
                links.append({"url": url, "title": title, "listText": row_text(tag)})

    return links[:MAX_ITEMS_PER_SOURCE]


def parse_date(text: str) -> str:
    text = text or ""
    for pattern in DATE_PATTERNS:
        match = re.search(pattern, text)
        if not match:
            continue
        y, m, d = [int(x) for x in match.groups()]
        if y < 100:
            y += 2000
        try:
            return datetime(y, m, d, tzinfo=KST).date().isoformat()
        except ValueError:
            pass
    try:
        return date_parser.parse(text, fuzzy=True).date().isoformat()
    except Exception:
        return now_kst().date().isoformat()


def item_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = date_parser.parse(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt
    except Exception:
        return None


def within_collection_window(item: dict[str, Any], window_start: datetime, window_end: datetime) -> bool:
    value = item.get("date") or item.get("publishedAt") or item.get("collectedAt")
    dt = item_datetime(value)
    if not dt:
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
        return window_start.date() <= dt.date() <= window_end.date()
    return window_start <= dt <= window_end


def meta_content(soup: BeautifulSoup, *selectors: str) -> list[str]:
    values = []
    for selector in selectors:
        node = soup.select_one(selector)
        if node and node.get("content"):
            values.append(str(node.get("content")))
    return values


def extract_title(soup: BeautifulSoup, fallback: str, source: dict[str, Any]) -> str:
    source_id = source["id"]
    candidates: list[str] = []
    fallback_title = clean_candidate_title(fallback or "")

    if source_id == "jeju" and fallback_title and not is_generic_title(fallback_title):
        return fallback_title[:200]

    if source_id in PREFER_LIST_TITLE and fallback_title:
        candidates.append(fallback_title)

    for selector in TITLE_SELECTORS.get(source_id, []):
        found = soup.select_one(selector)
        if found:
            candidates.append(found.get_text(" ", strip=True))

    candidates.extend(meta_content(soup, 'meta[property="og:title"]', 'meta[name="twitter:title"]'))

    page_text = normalize_space(soup.get_text("\n", strip=True))
    if source_id.startswith("jeonbuk"):
        for pattern in [r"네이버밴드 공유\s+(?:닫기\s+)?(.{5,180}?)\s+작성자\s*:?"]:
            match = re.search(pattern, page_text)
            if match:
                candidates.append(match.group(1))

    for selector in ["h1", "h2", "h3", "h4", ".title", ".view_title", ".view-title", ".tit"]:
        found = soup.select_one(selector)
        if found:
            candidates.append(found.get_text(" ", strip=True))

    if source_id not in PREFER_LIST_TITLE and fallback_title:
        candidates.append(fallback_title)
    if soup.title:
        candidates.append(soup.title.get_text(" ", strip=True))

    for candidate in candidates:
        title = clean_candidate_title(candidate)
        if not is_generic_title(title):
            return title[:200]
    return fallback_title if fallback_title and not is_generic_title(fallback_title) else "제목 없음"


def clean_content_text(text: str) -> str:
    lines = [normalize_space(line) for line in (text or "").replace("\r", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


def selector_text(soup: BeautifulSoup, selector: str) -> str:
    node = soup.select_one(selector)
    if not node:
        return ""
    node_soup = BeautifulSoup(str(node), "lxml")
    for bad_selector in REMOVE_SELECTORS:
        for bad in node_soup.select(bad_selector):
            bad.decompose()
    return clean_content_text(node_soup.get_text("\n", strip=True))


def normalize_extracted_document_text(text: str) -> str:
    text = html_lib.unescape(text or "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return clean_content_text(text)


def extract_hwpx_text_from_bytes(data: bytes) -> str:
    if not data.startswith(b"PK"):
        return ""
    texts: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [
                name for name in archive.namelist()
                if name.lower().endswith(".xml")
                and ("section" in name.lower() or "bodytext" in name.lower())
            ]
            for name in sorted(names):
                try:
                    root = ET.fromstring(archive.read(name))
                except Exception:
                    continue
                paragraphs = [element for element in root.iter() if element.tag.split("}")[-1].lower() == "p"]
                if paragraphs:
                    for paragraph in paragraphs:
                        parts = [
                            element.text or ""
                            for element in paragraph.iter()
                            if element.tag.split("}")[-1].lower() in {"t", "text"}
                        ]
                        if any(part.strip() for part in parts):
                            texts.append("".join(parts))
                else:
                    texts.extend(
                        element.text
                        for element in root.iter()
                        if element.tag.split("}")[-1].lower() in {"t", "text"} and element.text
                    )
    except Exception:
        return ""
    return normalize_extracted_document_text("\n".join(texts))


def extract_docx_text_from_bytes(data: bytes) -> str:
    if not data.startswith(b"PK"):
        return ""
    texts: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
            for paragraph in (element for element in root.iter() if element.tag.split("}")[-1].lower() == "p"):
                parts = [
                    element.text or ""
                    for element in paragraph.iter()
                    if element.tag.split("}")[-1].lower() == "t"
                ]
                if any(part.strip() for part in parts):
                    texts.append("".join(parts))
    except Exception:
        return ""
    return normalize_extracted_document_text("\n".join(texts))


def extract_hwp_text_from_bytes(data: bytes) -> str:
    if not data.startswith(b"\xd0\xcf\x11\xe0") or olefile is None:
        return ""
    texts: list[str] = []
    try:
        with olefile.OleFileIO(io.BytesIO(data)) as document:
            compressed = False
            if document.exists("FileHeader"):
                header = document.openstream("FileHeader").read()
                if len(header) >= 40:
                    compressed = bool(struct.unpack_from("<I", header, 36)[0] & 0x01)
            section_names = [
                "/".join(entry)
                for entry in document.listdir(streams=True, storages=False)
                if "/".join(entry).startswith("BodyText/Section")
            ]
            section_names.sort(key=lambda name: int(re.search(r"Section(\d+)$", name).group(1)) if re.search(r"Section(\d+)$", name) else 999999)
            for name in section_names:
                raw = document.openstream(name).read()
                if compressed:
                    try:
                        raw = zlib.decompress(raw, -15)
                    except Exception:
                        continue
                position = 0
                while position + 4 <= len(raw):
                    header = struct.unpack_from("<I", raw, position)[0]
                    position += 4
                    tag_id = header & 0x3FF
                    size = (header >> 20) & 0xFFF
                    if size == 0xFFF:
                        if position + 4 > len(raw):
                            break
                        size = struct.unpack_from("<I", raw, position)[0]
                        position += 4
                    payload = raw[position:position + size]
                    position += size
                    if tag_id == 67 and payload:
                        texts.append(payload.decode("utf-16le", errors="ignore"))
    except Exception:
        return ""
    return normalize_extracted_document_text("\n".join(texts))


def extract_pdf_text_from_bytes(data: bytes) -> str:
    if not data.startswith(b"%PDF") or PdfReader is None:
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
        return normalize_extracted_document_text("\n".join((page.extract_text() or "") for page in reader.pages))
    except Exception:
        return ""


def extract_attachment_document_text(data: bytes, filename: str = "") -> str:
    lowered = filename.lower()
    if data.startswith(b"%PDF") or lowered.endswith(".pdf"):
        return extract_pdf_text_from_bytes(data)
    if data.startswith(b"\xd0\xcf\x11\xe0") or lowered.endswith(".hwp"):
        return extract_hwp_text_from_bytes(data)
    if data.startswith(b"PK"):
        if lowered.endswith(".docx"):
            return extract_docx_text_from_bytes(data)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return extract_docx_text_from_bytes(data)
        except Exception:
            return ""
        return extract_hwpx_text_from_bytes(data)
    return ""


def direct_attachment_candidates(soup: BeautifulSoup, detail_url: str) -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        href = str(link.get("href") or "")
        label = normalize_space(link.get_text(" ", strip=True))
        context_parts = [label]
        parent = link.parent
        for _ in range(3):
            if not parent or not getattr(parent, "get_text", None):
                break
            parent_text = normalize_space(parent.get_text(" ", strip=True))
            if parent_text and len(parent_text) <= 800:
                context_parts.append(parent_text)
            parent = parent.parent
        context = " ".join(context_parts)
        joined = f"{href} {context}".lower()
        extension = next((ext for ext in DOCUMENT_EXTENSIONS if ext in joined), "")
        if not extension or href.lower().startswith("javascript:"):
            continue
        url = urljoin(detail_url, href)
        if url in seen:
            continue
        seen.add(url)
        filename = next((part for part in context_parts if extension in part.lower()), "") or label or f"attachment{extension}"
        candidates.append((url, filename))
    return candidates[:3]


def extract_gyeongbuk_attachment_text(soup: BeautifulSoup, detail_url: str) -> str:
    match = re.search(r"fileView\('([^']+)'\)", str(soup))
    if not match:
        return ""
    try:
        api_url = urljoin(detail_url, "/common/nttGetFilePath.do")
        response = SESSION.post(api_url, data={"fileKey": match.group(1)}, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        info = response.json()
        if info.get("resultAt") != "Y" or not info.get("filePath"):
            return ""
        file_url = urljoin(detail_url, info["filePath"])
        return extract_attachment_document_text(fetch_bytes(file_url), file_url)
    except Exception:
        return ""


def script_attachment_candidates(soup: BeautifulSoup, detail_url: str) -> list[tuple[str, str]]:
    """<a href>가 아니라 스크립트 안에만 첨부 경로가 있는 게시판을 위한 보조 경로.

    대구는 목록·상세 모두 fileView('해시') 형태라 링크에서 파일을 찾을 수 없고,
    실제 경로는 '/upload/...hwpx' 문자열로만 남아 있다.
    """
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for path in re.findall(r"['\"](/[^'\"\s]*?\.(?:hwpx|hwp|pdf|docx))['\"]", str(soup), re.I):
        url = urljoin(detail_url, path)
        if url in seen:
            continue
        seen.add(url)
        found.append((url, path.rsplit("/", 1)[-1]))
    return found[:3]


def extract_direct_attachment_text(soup: BeautifulSoup, detail_url: str) -> str:
    best = ""
    # 링크 후보가 있어도 대구처럼 '#none' 같은 껍데기일 수 있어 스크립트 경로도 함께 본다.
    candidates = direct_attachment_candidates(soup, detail_url)
    known = {url for url, _ in candidates}
    candidates = candidates + [
        c for c in script_attachment_candidates(soup, detail_url) if c[0] not in known
    ]
    for file_url, filename in candidates:
        try:
            text = extract_attachment_document_text(fetch_bytes(file_url), filename)
        except Exception:
            continue
        if len(normalize_space(text)) > len(normalize_space(best)):
            best = text
    return best


def extract_attachment_text(soup: BeautifulSoup, source: dict[str, Any], detail_url: str) -> str:
    if source["id"] == "gyeongbuk":
        text = extract_gyeongbuk_attachment_text(soup, detail_url)
        if text:
            return text
    return extract_direct_attachment_text(soup, detail_url)


def extract_summary(soup: BeautifulSoup, source: dict[str, Any], title: str = "") -> str:
    candidates: list[str] = []
    for selector in CONTENT_SELECTORS.get(source["id"], []):
        text = selector_text(soup, selector)
        if text:
            candidates.append(text)
    if not candidates:
        return ""
    best = max(candidates, key=lambda text: summary_quality_score(text, title))
    return strip_repeated_title(best, title)[:5000]


def choose_best_summary(title: str, html_text: str, attachment_text: str, source_id: str) -> tuple[str, str]:
    html_clean = strip_repeated_title(html_text, title)
    attachment_clean = strip_repeated_title(strip_attachment_header(attachment_text, title), title)
    html_score = summary_quality_score(html_clean, title)
    attachment_score = summary_quality_score(attachment_clean, title)
    prefer_attachment = source_id in PREFER_ATTACHMENT_SOURCES and len(normalize_space(attachment_clean)) >= 120
    if attachment_clean and (prefer_attachment or attachment_score > html_score + 80):
        return attachment_clean[:5000], "attachment"
    return html_clean[:5000], "html"


def strip_title_prefix(source: dict[str, Any], title: str) -> str:
    """제목 앞머리의 사이트 고유 표기를 걷어낸다.

    강원은 게시판 제목에 '[안전복지과 윤세영]'처럼 담당부서·담당자를 붙여 둔다.
    보고서에서는 잡음이므로 sources.json의 titleStripPrefix 규칙으로만 떼어낸다.
    """
    pattern = source.get("titleStripPrefix")
    if not pattern:
        return title
    cleaned = re.sub(pattern, "", normalize_space(title or ""), count=1)
    cleaned = normalize_space(cleaned).lstrip(" -·:|")
    # 통째로 지워지는 제목은 원문을 그대로 둔다.
    return cleaned if len(cleaned) >= 8 else title


def load_mirror(source: dict[str, Any]) -> dict[str, Any] | None:
    """담당자 PC가 받아 깃허브 태그에 올려 둔 게시글 묶음을 읽는다(울산).

    울산은 2026-12-22부터 GitHub·Vercel 접속을 받지 않고 일반 인터넷 회선은 받는다.
    그래서 쪽지 발송 프로그램이 PC가 켜져 있는 동안 새 글을 받아 올린다.
    중계 주소가 없을 때(국내 PC에서 직접 돌릴 때)는 게시판을 바로 읽으면 되므로 쓰지 않는다.
    """
    url = source.get("mirrorUrl")
    if not url or not os.environ.get("BOARD_PROXY_URL", "").strip():
        return None
    res = SESSION.get(url, timeout=TIMEOUT_SECONDS)
    if res.status_code == 404:
        raise RuntimeError("PC가 올려 둔 자료가 아직 없습니다")
    res.raise_for_status()
    return res.json()


def mirror_links(source: dict[str, Any], mirror: dict[str, Any]) -> list[dict[str, str]]:
    links = []
    for page in mirror.get("items") or []:
        url = canonical_url(str(page.get("url") or ""), source)
        if url.startswith(source["baseUrl"] + "/") and url_matches(url, source) and page.get("html"):
            links.append({"url": url, "title": "", "html": page["html"], "mirrored": "1"})
    return links


def collect_detail(source: dict[str, Any], link: dict[str, str]) -> dict[str, Any]:
    html = link.get("html") or fetch_text(link["url"], source)
    soup = BeautifulSoup(html, "lxml")
    all_text = soup.get_text(" ")
    title = extract_title(soup, link.get("title", ""), source)
    # 상세 페이지에서 제목에 본문이 딸려 붙는 경우가 있어(예: 서울 입장문),
    # 목록 제목이 멀쩡하면 그것을 쓰고, 없으면 과도하게 긴 제목을 잘라낸다.
    list_title = normalize_space(link.get("title", ""))
    if len(title) > 90:
        if len(list_title) >= 8 and not is_generic_title(list_title) and len(list_title) < len(title):
            title = list_title
        else:
            title = title[:90].rsplit(" ", 1)[0] + "…"
    title = strip_title_prefix(source, title)
    date = parse_date(all_text + " " + link.get("listText", ""))
    html_summary = extract_summary(soup, source, title)
    attachment_summary = ""
    if source["id"] in PREFER_ATTACHMENT_SOURCES or is_low_quality_summary(html_summary, title):
        attachment_summary = extract_attachment_text(soup, source, link["url"])
    summary, content_origin = choose_best_summary(title, html_summary, attachment_summary, source["id"])
    return {
        "id": stable_id(source["id"], link["url"]),
        "sourceId": source["id"],
        "source": source["name"],
        "title": title,
        "date": date,
        "url": link["url"],
        "summary": summary,
        "contentOrigin": content_origin,
        "contentQuality": summary_quality_score(summary, title),
        "collectedAt": now_kst().isoformat(timespec="seconds"),
    }


def cleanup_incheon_split_title(title: str) -> str:
    title = normalize_space(title or "")
    title = re.sub(r"\s+([,.:;!?])", r"\1", title)
    title = re.sub(r"([‘“\"\(\[])\s+", r"\1", title)
    title = re.sub(r"\s+([’”\"\)\]])", r"\1", title)
    title = re.sub(r"(\d)\s+(년|월|일|명|개|곳|회|차|기|학년)", r"\1\2", title)
    title = re.sub(r"\s*·\s*", "·", title)
    title = re.sub(r"\s*,\s*", ", ", title)
    return normalize_space(title).strip(" ,")


def infer_incheon_split_title(section: str, fallback_title: str = "") -> str:
    lines = [line.strip() for line in (section or "").splitlines() if line.strip()]
    if not lines:
        return cleanup_incheon_split_title(fallback_title)
    first = re.sub(r"^\d{1,2}\.\s*", "", lines[0]).strip()
    joined = normalize_space(" ".join(lines[:30]))
    org = first.strip(" ,")
    if org and len(org) >= 3:
        second_pos = joined.find(org, len(org))
        if second_pos > len(org):
            return cleanup_incheon_split_title(joined[:second_pos])
    chunks = []
    for line in lines[:8]:
        clean_line = re.sub(r"^\d{1,2}\.\s*", "", line).strip()
        if not clean_line:
            continue
        chunks.append(clean_line)
        candidate = cleanup_incheon_split_title(" ".join(chunks))
        if re.search(r"(실시|개최|운영|모집|가동|상영|전달|시행|확대|선정|발간|지원|추진)$", candidate):
            return candidate
        if len(candidate) >= 45 and len(chunks) >= 2:
            return candidate
    return cleanup_incheon_split_title(first or fallback_title)


def split_incheon_bundle_items(item: dict[str, Any]) -> list[dict[str, Any]]:
    if item.get("sourceId") != "incheon":
        return [item]
    text = item.get("summary") or ""
    if not text:
        return [item]

    raw_markers = list(re.finditer(r"(?m)^\s*(\d{1,2})\.\s*(?=\S|\n|$)", text))
    if len(raw_markers) < 2:
        return [item]

    markers = []
    for marker in raw_markers:
        after = text[marker.end() : marker.end() + 250]
        first_line = ""
        for line in after.splitlines():
            line = line.strip()
            if line:
                first_line = line
                break
        if len(first_line) >= 5 and any(
            word in first_line for word in ["인천", "교육청", "교육지원청", "도서관", "학교"]
        ):
            markers.append(marker)
    if len(markers) < 2:
        return [item]

    ntt_match = re.search(r"nttSn=(\d+)", item.get("url", ""))
    ntt_sn = ntt_match.group(1) if ntt_match else hashlib.sha1(item.get("url", "").encode("utf-8")).hexdigest()[:12]
    split_items: list[dict[str, Any]] = []
    for idx, marker in enumerate(markers, start=1):
        section_start = marker.end()
        section_end = markers[idx].start() if idx < len(markers) else len(text)
        section = text[section_start:section_end].strip()
        if len(section) < 150:
            continue
        title = infer_incheon_split_title(section, item.get("title", ""))
        if not title:
            continue
        split_items.append(
            {
                **item,
                "id": stable_id("incheon", f"{item.get('url', '')}#bundle-{ntt_sn}-{idx:02d}"),
                "title": title[:200],
                "summary": strip_repeated_title(section, title)[:5000],
                "contentQuality": summary_quality_score(strip_repeated_title(section, title), title),
                "bundleIndex": idx,
                "bundleTotal": len(markers),
            }
        )
    return split_items or [item]


def title_excluded(source: dict[str, Any], title: str) -> bool:
    """보도자료가 아닌 공지(예: 대전 '주간행사계획')를 제목 패턴으로 걸러낸다."""
    return any(pattern in (title or "") for pattern in source.get("titleExclude", []) or [])


def collect_source(
    source: dict[str, Any],
    existing_by_id: dict[str, dict[str, Any]],
    window_start: datetime,
    window_end: datetime,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    started = now_kst().isoformat(timespec="seconds")
    skipped_existing = 0
    skipped_old = 0
    detail_failures = 0
    refreshed_existing = 0
    attachment_extracted = 0
    try:
        mirror = load_mirror(source)
        if mirror is not None:
            links = mirror_links(source, mirror)
        elif source.get("rssUrl"):
            links = collect_rss_links(source)
        else:
            html = fetch_text(source["listUrl"], source)
            links = collect_links(source, html)
        items = []
        for link in links:
            if title_excluded(source, link.get("title", "")):
                skipped_old += 1
                continue
            item_id = stable_id(source["id"], link["url"])
            existing = existing_by_id.get(item_id)
            if existing and source["id"] != "incheon" and not needs_refetch(existing):
                skipped_existing += 1
                continue
            try:
                item = collect_detail(source, link)
                # 목록 제목이 비어 있던 경우를 대비해 상세 제목으로도 한 번 더 거른다.
                if title_excluded(source, item.get("title", "")):
                    skipped_old += 1
                    continue
                if item.get("contentOrigin") == "attachment":
                    attachment_extracted += 1
                expanded_items = split_incheon_bundle_items(item)
                kept_any = False
                for expanded in expanded_items:
                    expanded_existing = existing_by_id.get(expanded["id"]) or existing
                    # PC가 늦게 받은 글은 「전국 보도자료」 목록에만 채운다. 보고서는 아래 main()에서
                    # 다른 기관과 똑같이 날짜로 가르므로, 기준 시간이 지난 글은 실리지 않는다.
                    if (
                        within_collection_window(expanded, window_start, window_end)
                        or expanded_existing
                        or link.get("mirrored")
                    ):
                        items.append(expanded)
                        kept_any = True
                        if expanded_existing:
                            refreshed_existing += 1
                    else:
                        skipped_old += 1
                if not kept_any and not expanded_items:
                    skipped_old += 1
            except Exception as exc:
                detail_failures += 1
                print(f"detail failed {source['id']} {link['url']}: {exc}")
        # PC가 며칠 꺼져 있으면 예전 자료만 읽고 조용히 넘어가므로 실패로 알린다.
        stale = ""
        if mirror is not None:
            saved_at = item_datetime(mirror.get("savedAt"))
            if not saved_at or saved_at < window_start:
                stale = f"PC가 자료를 올린 지 오래됐습니다(마지막 {str(mirror.get('savedAt'))[:16]})"
        return items, {
            "sourceId": source["id"],
            "source": source["name"],
            "status": "failed" if stale else "success",
            **({"error": stale, "noRetry": True} if stale else {}),
            "foundLinks": len(links),
            "fetched": len(items),
            "refreshedExisting": refreshed_existing,
            "skippedExisting": skipped_existing,
            "skippedOutsideWindow": skipped_old,
            "detailFailures": detail_failures,
            "attachmentExtracted": attachment_extracted,
            "startedAt": started,
            "finishedAt": now_kst().isoformat(timespec="seconds"),
        }
    except Exception as exc:
        return [], {
            "sourceId": source["id"],
            "source": source["name"],
            "status": "failed",
            "foundLinks": 0,
            "fetched": 0,
            "refreshedExisting": refreshed_existing,
            "skippedExisting": skipped_existing,
            "skippedOutsideWindow": skipped_old,
            "detailFailures": detail_failures,
            "attachmentExtracted": attachment_extracted,
            "error": str(exc)[:500],
            "startedAt": started,
            "finishedAt": now_kst().isoformat(timespec="seconds"),
        }


def within_retention(item: dict[str, Any], cutoff: datetime) -> bool:
    value = item.get("publishedAt") or item.get("date") or item.get("collectedAt")
    dt = item_datetime(value)
    if not dt:
        return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
        return dt.date() >= cutoff.date()
    return dt >= cutoff


def dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[str, dict[str, Any]] = {}
    for item in items:
        key = "::".join(
            [
                normalize_space(item.get("url", "")),
                normalize_space(item.get("title", "")),
            ]
        )
        current = deduped.get(key)
        if not current or (item.get("collectedAt", "") > current.get("collectedAt", "")):
            deduped[key] = item
    return list(deduped.values())


def normalize_source_names(items: list[dict[str, Any]], source_names: dict[str, str]) -> list[dict[str, Any]]:
    for item in items:
        source_id = item.get("sourceId")
        if source_id in source_names:
            item["source"] = source_names[source_id]
    return items


# 한 기관이 붙지 않아 그날 보도자료가 통째로 빠지는 일을 줄인다.
# 07:00 보고서 시각을 놓치면 안 되므로 횟수와 시간을 모두 묶어 둔다.
RETRY_ROUNDS = 2
RETRY_WAIT_SECONDS = (30, 60)
RETRY_BUDGET_SECONDS = 300


def retry_failed_sources(
    sources: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    all_new: list[dict[str, Any]],
    existing_by_id: dict[str, dict[str, Any]],
    window_start: datetime,
    window_end: datetime,
) -> None:
    """접속에 실패한 기관만 잠시 뒤 다시 시도한다.

    러너에서 한국 공공기관 사이트로 붙을 때 하루 한두 곳이 무작위로 실패한다.
    06:05 수집에서 빠지면 그 기관 자료는 그날 보고서에 아예 들어가지 못하므로,
    다른 기관을 다 돈 뒤에 실패한 곳만 다시 두드린다. 계속 안 되면 포기하고
    failed로 남겨 알림이 나가게 둔다.
    """
    by_id = {s["id"]: s for s in sources}
    started = time.monotonic()

    for attempt in range(RETRY_ROUNDS):
        pending = [
            r for r in runs
            if (r["status"] != "success" or not r.get("foundLinks")) and not r.get("noRetry")
        ]
        if not pending:
            return
        if time.monotonic() - started > RETRY_BUDGET_SECONDS:
            print(f"재시도 시간({RETRY_BUDGET_SECONDS}초)을 넘겨 중단합니다.")
            return

        wait = RETRY_WAIT_SECONDS[min(attempt, len(RETRY_WAIT_SECONDS) - 1)]
        names = ", ".join(r["source"] for r in pending)
        print(f"재시도 {attempt + 1}/{RETRY_ROUNDS} — {wait}초 뒤 {names}")
        time.sleep(wait)

        for run in pending:
            source = by_id.get(run["sourceId"])
            if not source:
                continue
            items, fresh = collect_source(source, existing_by_id, window_start, window_end)
            if fresh["status"] != "success" or not fresh.get("foundLinks"):
                print(f"  {run['source']} 재시도 실패")
                continue
            print(f"  {run['source']} 재시도 성공 (목록 {fresh['foundLinks']}건)")
            all_new.extend(items)
            for item in items:
                existing_by_id[item["id"]] = item
            fresh["retriedAttempt"] = attempt + 1
            runs[runs.index(run)] = fresh


def public_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_names: set[str] = set()
    output = []
    for source in sources:
        name = source["name"]
        if name in seen_names:
            continue
        seen_names.add(name)
        output.append({"id": source["id"], "name": name, "enabled": source.get("enabled", True)})
    return output


def main() -> None:
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    sources = [s for s in read_json(SOURCES_PATH, []) if s.get("enabled", True)]
    old_items = read_json(NEWS_PATH, [])
    existing_by_id = {item.get("id", ""): item for item in old_items if item.get("id")}
    window_start, window_end = briefing_window()

    all_new: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    for source in sources:
        print(f"collect {source['id']} {source['name']}")
        items, run = collect_source(source, existing_by_id, window_start, window_end)
        all_new.extend(items)
        for item in items:
            existing_by_id[item["id"]] = item
        runs.append(run)

    retry_failed_sources(sources, runs, all_new, existing_by_id, window_start, window_end)

    merged: dict[str, dict[str, Any]] = {item.get("id", ""): item for item in old_items if item.get("id")}
    for item in all_new:
        merged[item["id"]] = {**merged.get(item["id"], {}), **item}

    cutoff = window_end - timedelta(days=RETENTION_DAYS)
    source_names = {source["id"]: source["name"] for source in sources}
    kept = normalize_source_names(
        dedupe_items([item for item in merged.values() if within_retention(item, cutoff) and is_usable_item(item)]),
        source_names,
    )
    kept.sort(key=lambda x: (x.get("date") or "", x.get("collectedAt") or ""), reverse=True)
    kept = kept[:MAX_ITEMS_TOTAL]
    briefing_items = [item for item in kept if within_collection_window(item, window_start, window_end)]
    collected_at = now_kst().isoformat(timespec="seconds")
    window_hours = int((window_end - window_start).total_seconds() // 3600)

    # 게시판 주소가 바뀌어도 서버가 오류 없이 메인 화면을 돌려주는 곳이 있다.
    # (2026-09 전북 개편 때 나흘간 조용히 0건이었다.) 목록이 비면 눈에 띄게 알린다.
    empty = [run for run in runs if not run.get("foundLinks")]
    for run in empty:
        print(
            f"::warning::{run['source']}({run['sourceId']}) 목록이 0건입니다. "
            "게시판 주소가 바뀌었을 수 있습니다."
        )

    status = {
        "ok": all(run["status"] == "success" for run in runs) and not empty,
        "emptySources": [run["sourceId"] for run in empty],
        "retentionDays": RETENTION_DAYS,
        "collectionWindowHours": window_hours,
        "briefingWindowStart": window_start.isoformat(timespec="seconds"),
        "briefingWindowEnd": window_end.isoformat(timespec="seconds"),
        "total": len(kept),
        "briefingTotal": len(briefing_items),
        "newlyCollected": len([item for item in all_new if item["id"] not in {old.get("id") for old in old_items}]),
        "updatedOrCollected": len(all_new),
        "collectedAt": collected_at,
        "runs": runs,
    }
    latest = {
        "collectedAt": status["collectedAt"],
        "windowStart": status["briefingWindowStart"],
        "windowEnd": status["briefingWindowEnd"],
        "windowHours": window_hours,
        "total": len(briefing_items),
        "items": briefing_items,
        "runs": runs,
    }

    write_json(NEWS_PATH, kept)
    write_json(LATEST_PATH, latest)
    write_json(STATUS_PATH, status)
    write_json(PUBLIC_SOURCES_PATH, public_sources(sources))

    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
