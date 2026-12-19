"""Resolve a request against one snapshot. No desktop input or approval here."""

import re

from .core import Target, normalize

_STOP = re.compile(
    r"지(?:는|도)?(?:마|말|않)|진(?:마|말|않)|말아|말자|누르지|하지$|"
    r"안(?:돼|되|할|해|하|눌|누르|열|켜|꺼|보내)|못(?:해|하|눌|누르|열)|"
    r"취소(?:해|하|할|시|좀)|그만|중단|중지|멈춰|아무거나|"
    r"거나|또는|그리고|하고|(?:이)?랑|및|[,&/+]|말구|아니라|아닌|빼고|대신|"
    r"^(?:승인|아니|그거|이거|저거|그것)|취소(?:요)?$|"
    r"^(?:네|예|응|그래|그래요|yes|no|cancel|ok|stop|버튼|메뉴|링크|탭)$"
)
_NEG = re.compile(
    r"\b(?:안|못|no|nor|but|except|without|skip|\w+n['’]t|dont|never|not|avoid|instead|or|and|stop)\b"
)
_JAMO = re.compile(r"[ㄱ-ㅎㅏ-ㅣᄀ-ᇿ]")
_ADDRESS = (
    "주소창",
    "주소표시줄",
    "주소표시줄및검색창",
    "주소및검색창",
    "주소창및검색창",
    "addressbar",
    "addressandsearchbar",
    "omnibox",
    "url창",
)
_ALIASES = (
    _ADDRESS,
    ("설정", "settings", "환경설정"),
    ("모양", "appearance", "테마"),
    ("뒤로", "뒤로가기", "이전페이지", "back"),
    ("새로고침", "다시로드", "refresh", "reload"),
    ("다운로드", "download", "내려받기"),
    ("검색", "search", "찾기"),
    ("다음", "next"),
    ("도움말", "help"),
    ("저장", "save"),
    ("닫기", "close"),
    ("취소", "cancel"),
    ("인쇄", "print"),
    ("유튜브", "youtube"),
    ("네이버", "naver"),
)
_ACTION = re.compile(
    r"(?:어디(?:에)?(?:있어|있나요|야|에요|예요)?|"
    r"(?:찾아|가리켜|보여|알려|눌러|열어|짚어|클릭해|표시해)"
    r"(?:줘|주세요|줄래|봐)?|클릭)$"
)
_PARTICLE = re.compile(r"(?:을|를|이|가|은|는|만|으로|좀)$")
_ROLE = re.compile(r"(?:버튼|메뉴|탭|링크)$")


def compact(text):
    return normalize(text).replace(" ", "")


def is_address_label(label: str) -> bool:
    return compact(label) in _ADDRESS


def _stems(q):
    # Keep the literal as well. A final particle may belong to a name (e.g. 나이).
    actionless = _ACTION.sub("", q).removesuffix("좀")
    bare = _PARTICLE.sub("", actionless)
    return {q, actionless, bare, _ROLE.sub("", bare)} - {""}


def _parse(query):
    text = normalize(query)
    q = compact(text).rstrip("!.?")
    if (
        not q
        or _STOP.search(q)
        or _NEG.search(text)
        or _JAMO.search(q)
        or _ACTION.fullmatch(q)
        or "\n" in query
        or "\r" in query
        or text.endswith(("...", "누르", "클릭하"))
    ):
        return None
    parts = q.split("말고")
    if len(parts) > 2 or any(not part for part in parts):
        return None
    # Only allow a noun contrast.
    if len(parts) == 2 and (
        _STOP.search(parts[1])
        or _ACTION.search(parts[0])
        or parts[0].endswith(("지", "진", "지는", "지도"))
    ):
        return None
    return parts


def blocked(query: str) -> bool:
    """Reject incomplete, negative and cancellation requests before model use."""
    return _parse(query) is None


def _aliases(stems):
    return stems.union(*(group for group in _ALIASES if stems.intersection(group)))


def _matches(target, names):
    # A bilingual caption must agree on both sides. "Save / Delete" is unsafe.
    return compact(target.label) in names or all(
        compact(part) in names for part in target.label.split("/")
    )


def resolve(query: str, targets: list[Target], selector=None) -> list[Target]:
    """Return exact candidates locally. A model may only suggest, never approve."""
    parts = _parse(query)
    if not parts or not targets:
        return []
    stem = parts[-1]
    names = _aliases(_stems(stem))
    if len(parts) == 2:
        excluded = _aliases(_stems(parts[0]))
        if names.intersection(excluded) or not any(
            _matches(t, excluded) for t in targets
        ):
            return []
    if any(word in stem for word in _ADDRESS):
        # Browser page search and arbitrary links are not the address bar.
        if not names.intersection(_ADDRESS):
            return []
        return [t for t in targets if t.role == "Edit" and is_address_label(t.label)]
    hits = [t for t in targets if _matches(t, names)]
    if hits or selector is None or len(parts) == 2:
        return hits
    # Do not let the model break a tie between e.g. 언어 설정 and 소리 설정.
    if sum(compact(t.label).endswith(tuple(names)) for t in targets) > 1:
        return []
    chosen = selector(query, targets)
    if chosen not in targets:
        raise ValueError("Selection outside snapshot")
    # A generic "검색" must never promote the omnibox to a page search field.
    if is_address_label(chosen.label) or (
        "/" in chosen.label and not _matches(chosen, names)
    ):
        return []
    return [t for t in targets if compact(t.label) == compact(chosen.label)]
