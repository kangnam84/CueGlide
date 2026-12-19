"""Resolve a request against one snapshot. No desktop input or approval here."""

import re
import unicodedata

from .core import Target, normalize

_STOP = re.compile(
    r"지(?:는|도|만)?(?:마|말|않)|진(?:마|말|않)|말아|말자|누르지|하지$|"
    r"(?:안|못)(?:돼|되|할|해|하|눌|누르|열|켜|꺼|보내|클릭|저장|삭제|찾아|가리켜)|"
    r"금지|싫어|필요없|말았|말길|말고는|취소(?:해|하|할|시|좀|했|됨|부탁)|"
    r"그만|중단|중지|멈춰|멈추|정지해|아무거나|아무것|"
    r"거나|또는|혹은|그리고|하고|(?:이)?랑|및|[,&/+;|→]|말구|아니|아닌|빼고|대신|"
    r"다음에|이어서|그다음|동시에|둘다|모두|전부|한꺼번에|고나서|"
    r"누르고|열고|닫고|찾고|클릭후|한후|먼저|그렇게|그대로해|"
    r"^(?:승인|동의해|그거|이거|저거|그것|그걸|이걸|저걸|그버튼|저버튼|이버튼)|"
    r"취소(?:요)?$|^(?:네|예|응|그래|그래요|좋아|알겠어|오케이|계속|실행|"
    r"yes|no|cancel|ok|okay|stop|버튼|메뉴|링크|탭|위치|어디|그냥)$"
)
_NEG = re.compile(
    r"\b(?:안|못|후|이후|다음으로|no|nor|but|except|without|skip|\w+n['’]t|dont|never|not|avoid|"
    r"instead|or|and|then|stop|abort|neither|both|exclude|hold|postpone|defer|"
    r"omit|delay|maybe|should|unsure|later)\b"
)
# A location question can be answered. A request for advice about whether
# to act, or a decision to defer or exclude something, cannot nominate a row.
_HOLD = re.compile(
    r"않|원치|불필요|원하지|거부|거절|반대|동의못|동의안|허용안|"
    r"(?:생각|마음|의사|의향|계획|필요|의도|이유)(?:이|은|도|이전혀|이별로)?없|"
    r"보류|나중에|미루|미뤄|미룰|연기해|잠시만|잠깐만|일단두|내버려|그대로두|"
    r"제외|생략|빼줘|빼주|빼세요|빼자|뺀뒤|건너뛰|건너뛸|"
    r"말까|말지|할까|할지|해야하|해야할|해야되|해도될|해도돼|해도되|"
    r"(?:눌러|열어|닫아|켜|꺼)도(?:될|돼|되)|고민|망설|"
    r"확신(?:이)?없|아직결정|결정못|할필요|맞을까|안전한가|안전할까"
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
_ADDRESS_REQUESTS = _ADDRESS + (
    "주소입력창",
    "주소입력란",
    "주소입력줄",
    "주소줄",
    "주소바",
    "url입력창",
    "url입력란",
    "인터넷주소창",
    "웹주소창",
)
_ALIASES = (
    _ADDRESS_REQUESTS,
    ("설정", "settings", "환경설정", "preferences"),
    ("모양", "appearance", "테마", "theme"),
    ("뒤로", "뒤로가기", "이전페이지", "back", "goback"),
    ("앞으로", "앞으로가기", "다음페이지", "forward", "goforward"),
    ("새로고침", "다시로드", "refresh", "reload", "reloadthispage"),
    ("새탭", "newtab"),
    ("새창", "newwindow"),
    ("홈", "홈으로", "home"),
    ("즐겨찾기", "북마크", "bookmarks", "favorites"),
    ("방문기록", "history"),
    ("다운로드", "download", "내려받기"),
    ("검색", "search", "찾기"),
    ("페이지에서찾기", "페이지내검색", "이페이지에서찾기", "findinpage"),
    ("이전", "previous"),
    ("다음", "next"),
    ("도움말", "help"),
    ("저장", "save"),
    ("다른이름으로저장", "새이름으로저장", "saveas"),
    ("복사", "copy"),
    ("붙여넣기", "paste"),
    ("열기", "open"),
    ("확인", "ok"),
    ("적용", "apply"),
    ("삭제", "delete"),
    ("편집", "edit"),
    ("알림", "notifications"),
    ("보내기", "send"),
    ("받은편지함", "inbox"),
    ("첨부파일", "파일첨부", "attachfile"),
    ("로그인", "login", "signin"),
    ("로그아웃", "logout", "signout"),
    ("닫기", "close"),
    ("취소", "cancel"),
    ("인쇄", "print"),
    ("유튜브", "youtube"),
    ("네이버", "naver"),
)
_PREFIX = re.compile(
    r"^(?:혹시|도깨비야|여기서|여기에서|이화면에서|현재화면에서|"
    r"지금창에서|이창에서|브라우저에서|크롬에서|엣지에서|저기요|좀)+"
)
_ACTION = re.compile(
    r"(?:어디(?:에)?(?:있(?:어(?:요)?|나요|습니까|을까(?:요)?|는지|죠|니|나)|"
    r"인가요|일까(?:요)?|야|죠|에요|예요|있음|지|인지|요)?|"
    r"(?:찾아|가리켜|가르쳐|보여|알려|눌러|열어|짚어|클릭해|표시해|"
    r"안내해|강조해|비춰|찾아봐|하이라이트해)"
    r"(?:줘요?|주세요|주셔요|주실래요?|줄래요?|주실수있나요|줄수있어(?:요)?|"
    r"주시겠어요|주시겠습니까|주실수있을까요|봐요?|줄수있나요|주기|주십시오)?|"
    r"(?:위치|표시|안내|클릭|찾기)부탁(?:해요?|드립니다)?|클릭|"
    r"부탁(?:해요?|드립니다)?|있는곳|있는위치)$"
)
_PARTICLE = re.compile(r"(?:을|를|이|가|은|는|만|으로|좀|요)$")
_ROLE = re.compile(r"(?:버튼|메뉴|탭|링크|항목|아이콘|옵션|체크박스)$")
_LOCATION = re.compile(
    r"(?:(?:의)?(?:위치|있는곳|있는자리)|(?:켜|끄|여|보|바꾸|설정하)는(?:곳|방법|메뉴))$"
)


def compact(text):
    return normalize(text).replace(" ", "")


def is_address_label(label: str) -> bool:
    return compact(label) in _ADDRESS


def _stems(q):
    # Keep the literal as well. A final particle may belong to a name (e.g. 나이).
    cur = _PREFIX.sub("", q)
    names = {q, cur}
    # A nested question such as "위치가 어디에 있는지 알려 주세요".
    for pattern in (
        _ACTION,
        _ACTION,
        _PARTICLE,
        _PARTICLE,
        _LOCATION,
        _PARTICLE,
        _ROLE,
    ):
        cur = pattern.sub("", cur.removesuffix("좀"))
        names.add(cur)
    return names - {""}


def _parse(query):
    if len(query) > 300 or any(unicodedata.category(c) in {"Cc", "Cf"} for c in query):
        return None
    text = normalize(query)
    q = compact(text).rstrip("!.?")
    if (
        not q
        or _STOP.search(
            q.replace("주소표시줄및검색창", "주소창")
            .replace("주소창및검색창", "주소창")
            .replace("주소및검색창", "주소창")
        )
        or _NEG.search(text.replace("address and search bar", "address bar"))
        or _HOLD.search(q)
        or _JAMO.search(q)
        or _ACTION.fullmatch(q)
        or text.endswith("...")
        or q.endswith(
            (
                "누르",
                "클릭하",
                "찾아주",
                "가리켜주",
                "보여주",
                "알려주",
                "하려다",
                "하다가",
                "말고",
                "말고요",
            )
        )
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


_COMPONENTS = {
    "설정": ("바꾸", "변경", "조절"),
    "download": ("내려받",),
    "검색": ("찾",),
}


def _grounded(stem, target):
    """Require the proposed caption or its meaning to appear in the request.

    The selector can interpret a descriptive question. It cannot turn an
    unrelated or missing control into an actionable suggestion.
    """
    label = compact(target.label)
    if not label or "/" in label or is_address_label(label):
        return False
    # Never let a model infer a consequential action from an indirect phrase.
    if re.search(
        r"결제|구매|이체|송금|주문|삭제|전송|보내기|제출|탈퇴|승인|"
        r"종료|로그아웃|공유|게시|업로드|초대|차단|구독|동의|해지|"
        r"pay|purchase|buy|delete|send|submit|approve|upload|share|publish|"
        r"logout|signout|exit|quit|endmeeting|^(저장|save)$",
        label,
    ):
        return False
    if any(len(word) >= 2 and word in stem for word in _aliases({label})):
        return True
    # Require every meaningful component of a paraphrased compound caption.
    words = [w for w in normalize(target.label).split() if w not in {"내", "in", "the"}]
    return len(words) > 1 and all(
        any(term in stem for term in _aliases({word}).union(_COMPONENTS.get(word, ())))
        for word in words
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
    if any(word in stem for word in _ADDRESS_REQUESTS):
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
    # Duplicate labels may be listed but must never auto-select a single row.
    rows = [t for t in targets if compact(t.label) == compact(chosen.label)]
    if len(rows) == 1 and not _grounded(stem, chosen):
        return []
    return rows
