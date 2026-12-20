"""Parse a complete request locally before any step is offered to the engine."""

import re
import unicodedata
from dataclasses import dataclass

from .dokkaebi import blocked, compact


@dataclass(frozen=True)
class Step:
    query: str
    expect: str = ""
    state: int | None = None


_JOIN = re.compile(
    r"(열고|누르고|클릭하고|선택하고|켜고|끄고|연\s+후|누른\s+후|"
    r"클릭한\s+후|선택한\s+후|켠\s+후|끈\s+후)"
    r"(?:\s+나서)?(?:\s*,\s*|\s+|$)"
    r"(?:(?:그리고|그\s*다음(?:에)?|이어서)\s+)?"
    r"| (?:그리고|그 *다음에?|이어서) "
)
_ACTION = re.compile(
    r"(열기|누르기|클릭|선택|켜기|끄기|"
    r"(?:열어|눌러|클릭해|선택해|켜|꺼)(?:\s*(?:줘요?|주세요|주십시오))?|"
    r"여세요|누르세요|클릭하세요|선택하세요|켜세요|끄세요)$"
)
_RISK = re.compile(
    r"주문(?!내역$)|결제|결재|구매|이체|송금|입금|출금|환불|예약|"
    r"삭제|제거|지우|지워|초기화|포맷|비우기|전송|보내|발송|제출|"
    r"탈퇴|승인|종료|로그인|로그아웃|공유|게시|업로드|초대|차단|구독|"
    r"동의|해지|저장|적용|허용|권한|설치|실행|다운로드|비밀번호|인증|"
    r"pay|purchase|buy|order|checkout|transfer|delete|remove|reset|send|"
    r"submit|approve|upload|share|publish|logout|signout|login|signin|exit|"
    r"quit|save|install|download|allow|accept|confirm|apply|"
    r"비번|암호|확정|endmeeting|password|subscribe|erase|format"
)
_CONSENT_OR_REPEAT = re.compile(
    r"확인(?:했|하였|해|할|함|완료|됐)|허락|동의|승낙|알겠|알았|오케이|"
    r"^(?:네|예|응|넵|그래|좋아|맞아|좋습니다|맞습니다|yes|ok|okay)(?:요)?$|"
    r"무한|반복|계속|때까지|될동안|매번|자동으로|연속|연타|끊임없이|"
    r"(?:여러|몇|한|두|세|네|다섯|여섯|수십|수백|[0-9]+)(?:번|회)|"
    r"repeat|loop|forever|until|again|keepclicking"
)
_UNCLEAR = re.compile(
    r"취소|cancel|말고|말아|안돼|하지마|아무|어느|어떤|뭐|어디|"
    r"알아서|적당히|둘중|중하나|그중|하나만|아마|이나|또는|"
    r"하지|말자|잠깐|보류|안켜|안꺼|안끄|못끄|지말|지마|"
    r"그다음|이어서|나서|[이그저](?:거|것|걸|버튼|메뉴)|"
    r"^(?:확인|다음으로|먼저|후|켜|꺼|끄기|켜기|열기|선택|누르기|줘|주세요)$"
)


def _label(value: str) -> str:
    name = compact(value)
    if (
        not re.fullmatch(r"[가-힣A-Za-z0-9]+(?: [가-힣A-Za-z0-9]+)*", value)
        or blocked(value)
        or _CONSENT_OR_REPEAT.search(name)
        or _UNCLEAR.search(name)
        or _ACTION.search(value)
        or re.search(r"(?:와|(?<!결)과|나) |(?:^| )(?:안|못)$", value)
        or re.search(
            r"열고|누르고|켜고|끄고|눌러|열어|해줘|주세요|(?:와|(?<!결)과|나)$", name
        )
    ):
        raise ValueError("각 단계에 화면의 항목 이름을 하나씩 명확하게 적어 주세요.")
    if _RISK.search(name):
        raise ValueError("위험한 작업이 포함되어 전체 요청을 거부했습니다.")
    return value


def _step(part: str, verb: str = "") -> Step:
    raw, arrow, result = part.partition("=>")
    raw = raw.strip()
    if not raw or blocked(raw) or (verb and arrow):
        raise ValueError("취소·부정 또는 불완전한 단계가 있어 진행할 수 없습니다.")
    if re.search(
        r"(?:안|못)(?:켜|꺼|끄|켠|끈|열|누르|눌러|클릭|선택)", compact(raw + verb)
    ):
        raise ValueError("부정 표현을 제외하고 원하는 작업만 적어 주세요.")
    action = _ACTION.search(raw)
    if action and not verb:
        verb = action.group()
        raw = raw[: action.start()].rstrip()
    if verb:
        raw = re.sub(r"(?:을|를)?\s*(?:좀)?$", "", raw).strip()
    state = None
    if verb.startswith(("켜", "켠")):
        state = 1
    elif verb.startswith(("꺼", "끄", "끈")):
        state = 0
    return Step(_label(raw), _label(result.strip()) if arrow else "", state)


def parse(text: str) -> list[Step]:
    """Accept →, newlines or Korean sequences. Only => sets an expectation."""
    if not isinstance(text, str) or len(text) > 1800:
        raise ValueError("요청을 1800자 이내의 문장으로 입력해 주세요.")
    text = unicodedata.normalize("NFKC", text.replace("\r\n", "\n"))
    if any(c != "\n" and unicodedata.category(c) in {"Cc", "Cf"} for c in text):
        raise ValueError("제어 문자를 제거해 주세요.")
    steps = []
    for line in re.split(r"[→\n]", text.strip()):
        line = " ".join(line.split())
        start = 0
        for match in _JOIN.finditer(line):
            steps.append(_step(line[start : match.start()], match[1] or ""))
            start = match.end()
        steps.append(_step(line[start:]))
    if not 1 <= len(steps) <= 6:
        raise ValueError("한 번에 1~6단계만 요청해 주세요.")
    return steps
