"""Allowlisted, bounded local audit. No arguments, titles or text persisted."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import threading

_LOCK = threading.RLock()
TOOLS = frozenset(('list_windows', 'open_app', 'focus_window', 'find', 'highlight', 'move_pointer', 'click', 'type_text', 'press_keys', 'look'))
RESULTS = frozenset(('start', 'done', 'failed', 'denied', 'cancelled', 'error'))

class Audit:
    TOOLS = TOOLS
    MAX_FILE_BYTES = 1024 * 1024
    RETENTION_DAYS = 365

    def __init__(self, root=None, retention_days=None):
        self.retention_days = self.RETENTION_DAYS if retention_days is None else retention_days
        if type(self.retention_days) is not int or not 1 <= self.retention_days <= 3650:
            raise ValueError('감사 보존 기간은 1~3650일 정수여야 합니다')
        self.root = Path(root) if root is not None else Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Dokkaebi/audit'
        with _LOCK:
            self.root.mkdir(parents=True, exist_ok=True)
            self._cleanup()

    def _cleanup(self):
        cutoff = date.today() - timedelta(days=self.retention_days - 1)
        for path in self.root.glob('*.jsonl'):
            try:
                day = date.fromisoformat(path.stem)
            except ValueError:
                continue
            if day < cutoff and not path.is_symlink():
                path.unlink()

    def record(self, event: dict):
        # Turn identifiers are hashed too: caller-controlled strings can contain text.
        turn = str(event.get('turn', event.get('turn_id', '')))
        row = {'timestamp': datetime.now(timezone.utc).isoformat(),
               'turn': hashlib.sha256(turn.encode('utf-8')).hexdigest(),
               'tool': event.get('tool') if isinstance(event.get('tool'), str) and event.get('tool') in TOOLS else 'unknown',
               'result': event.get('result') if isinstance(event.get('result'), str) and event.get('result') in RESULTS else 'unknown',
               'approved': event.get('approved') if type(event.get('approved')) is bool else None,
               'mode': event.get('mode') if isinstance(event.get('mode'), str) and event.get('mode') in ('ask', 'auto') else 'unknown'}
        if row['tool'] == 'look':
            length = event.get('question_length')
            if type(length) is int and 0 <= length <= 1_000_000:
                row['question_length'] = length
            model_id = event.get('model_id')
            if isinstance(model_id, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}', model_id):
                row['model_id'] = model_id
        rule_id = event.get('rule_id')
        if isinstance(rule_id, str) and re.fullmatch(r'[0-9a-f]{32}', rule_id):
            row['rule_id'] = rule_id
        payload = (json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8')
        with _LOCK:
            self._cleanup()
            path = self.root / (date.today().isoformat() + '.jsonl')
            if path.is_symlink():
                raise OSError('감사 파일 링크는 허용되지 않습니다.')
            with path.open('ab') as stream:
                if stream.tell() + len(payload) > self.MAX_FILE_BYTES:
                    raise OSError('감사 파일 크기 한도에 도달했습니다.')
                stream.write(payload)

    def recent(self, n):
        if type(n) is not int or not 0 <= n <= 1000:
            raise ValueError('n은 0~1000 정수여야 합니다.')
        if not n:
            return []
        rows = []
        with _LOCK:
            self._cleanup()
            for path in sorted(self.root.glob('????-??-??.jsonl'), reverse=True):
                if path.is_symlink() or path.stat().st_size > self.MAX_FILE_BYTES:
                    continue
                batch = []
                for line in path.read_text(encoding='utf-8').splitlines():
                    try:
                        row = json.loads(line)
                        if isinstance(row, dict):
                            batch.append(row)
                    except ValueError:
                        continue
                rows.extend(reversed(batch))
                if len(rows) >= n:
                    break
        return rows[:n]
