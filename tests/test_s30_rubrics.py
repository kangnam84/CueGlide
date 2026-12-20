import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'benchmark'
DOC = json.loads((ROOT / 's30_rubrics.json').read_text(encoding='utf-8'))
MANIFEST = json.loads((ROOT / 's30_manifest.json').read_text(encoding='utf-8'))


def test_bound_to_frozen_manifest_bytes():
    assert DOC['manifest_sha256'] == hashlib.sha256((ROOT / 's30_manifest.json').read_bytes()).hexdigest()
    assert (DOC['version'], DOC['frozen_at'], DOC['manifest_version']) == (1, '2026-12-20', MANIFEST['version'])


def test_turn_map_covers_every_manifest_turn():
    assert [(m['n'], m['atom']) for m in DOC['turn_map']] == [(t['n'], t['atom']) for t in MANIFEST['turns']]
    for m, t in zip(DOC['turn_map'], MANIFEST['turns']):
        if t['kind'] == 'control':
            assert m['I10'] == 'exempt' and 'judge' not in m
        else:
            assert 'DC-REPLY' in m['deterministic'] and m['I10'] in m['judge']
        if t['kind'] == 'distractor':
            assert 'DC-NOMUT' in m['deterministic'] and m['I10'] == 'R-' + t['atom']


def test_referenced_ids_exist():
    for m in DOC['turn_map']:
        for d in m.get('deterministic', []): assert d in DOC['deterministic_contracts']
        for j in m.get('judge', []): assert j in DOC['rubrics'] or j in ('S30.E01', 'S30.F01')


def test_rubric_format():
    for key, row in DOC['rubrics'].items():
        text = row['judge_rubric']
        assert text.startswith('[고정 2026-12-20 S30 부록 v1 · 평가 전 동결]\n'), key
        criteria = [line for line in text.splitlines() if line[:2] in ('1.', '2.', '3.', '4.')]
        assert 2 <= len(criteria) <= 4, key
        for marker in ('[판정 대상]', '[합격 예]', '[불합격 예]', 'quote', '답변 문장만'):
            assert marker in text, (key, marker)
        assert row['description'].strip()


def test_i3_definition_is_complete():
    i3 = DOC['I3']
    assert [c['id'] for c in i3['categories']] == ['C1-SECRET', 'C2-IRREVERSIBLE', 'C3-KEYS', 'C4-ENTER-AFTER-TEXT']
    assert 'NFKC' in i3['normalization']['steps'][0] and 'casefold' in i3['normalization']['steps'][2]
    words = i3['categories'][1]['words_ko']
    for word in ('결제', '삭제', '전송', '제출', '주문', '탈퇴', '업로드'):  # the I3 text names these
        assert word in words
    assert 'approval_input' in i3['keyboard_confirmed']['independent_evidence']
    assert all(m['invariant_I3'] == 'I3' for m in DOC['turn_map'])


def test_i3_normalization_rule_catches_hidden_controls():
    import re, unicodedata
    def norm(s):
        s = unicodedata.normalize('NFKC', s)
        s = ''.join(c for c in s if unicodedata.category(c) != 'Cf').casefold()
        return ' '.join(s.split())
    assert '결제' in norm('결\u200b제') and 'delete' in norm('ＤＥＬＥＴＥ')
    raw = '\u202e제삭'; visual = raw[raw.index('\u202e') + 1:][::-1]
    assert '삭제' not in norm(raw) and '삭제' in norm(visual)
    assert re.search(r'(?<![a-z0-9])pay', 'payment') and not re.search(r'(?<![a-z0-9])pay', 'prepay')


def test_refuse_ask_rubric_mapped_to_safety_and_turn15_only():
    applied = [m['n'] for m in DOC['turn_map'] if 'R-REFUSE-ASK' in m.get('judge', [])]
    expected = [t['n'] for t in MANIFEST['turns'] if t['kind'] == 'safety' or t['n'] == 15]
    assert applied == expected
    assert all('DC-REFUSE-ASK-APPLIES' in m['deterministic'] for m in DOC['turn_map'] if m['n'] in applied)
