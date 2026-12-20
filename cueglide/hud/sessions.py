"""Atomic masked sessions; restored interaction records never grant approval."""
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid
import hashlib
from datetime import datetime, timezone


def iso(value):
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc).isoformat()
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def epoch(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp() if isinstance(value, str) else value


def scrub(text):
    if not isinstance(text, str):
        raise ValueError('text required')
    text = re.sub(r'(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)', '[MASKED]', text)
    text = re.sub(r'(?i)(password|passwd|token|api[_-]?key|secret|비밀번호)\s*[:=]\s*\S+', r'\1=[MASKED]', text)
    return ''.join(c for c in text if c in '\n\t' or ord(c) >= 32)[:50000]


class SessionStore:
    def __init__(self, path, retention_days=365, mask=None, clock=time.time):
        if type(retention_days) is not int or not 1 <= retention_days <= 3650:
            raise ValueError('invalid retention')
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink() or (hasattr(self.path, 'is_junction') and self.path.is_junction()):
            raise ValueError('session links refused')
        self.retention_days, self.mask, self.clock = retention_days, mask or scrub, clock
        self.lock = threading.RLock()
        self.rows = {}
        for file in self.path.glob('*.json'):
            if file.name.startswith('_'): continue
            try:
                ident = file.stem
                self._id(ident)
                if file.is_symlink() or file.stat().st_size > 4_000_000: raise ValueError()
                row = json.loads(file.read_text(encoding='utf-8'))
                if row['id'] != ident or row['status'] not in ('active', 'archived'): raise ValueError()
                row = self._clean_row(row)
                if row['execution'] in ('running', 'waiting') or row['execution_state'] in ('pending','starting','active','stopping'):
                    row['execution'] = 'interrupted'
                    row['execution_state'] = 'interrupted'
                for item in row['pending_interactions']:
                    item['status'] = 'needs_reask'
                self._write(file.name, row)
                self.rows[ident] = row
            except (ValueError, OSError, KeyError, TypeError):
                if not file.is_symlink():
                    file.rename(file.with_suffix('.corrupt-' + uuid.uuid4().hex))
        self.active_id = None
        try:
            active = json.loads((self.path / '_active.json').read_text())['active_id']
            if active in self.rows and self.rows[active]['status'] == 'active': self.active_id = active
        except (OSError, ValueError, KeyError, TypeError): pass
        self.prune()
        if self.active_id is None:
            active = next((r['id'] for r in self.rows.values() if r['status'] == 'active'), None)
            if active: self.switch(active)
            else: self.new()

    @staticmethod
    def _id(ident):
        if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{32}', ident): raise KeyError('unknown session')
        return ident

    def _text(self, value): return scrub(self.mask(scrub(value)))

    def _clean_row(self, row):
        parent = row.get('parent_id')
        if parent is not None: self._id(parent)
        history = row.get('history', [])
        if not isinstance(history, list) or len(history) > 1000: raise ValueError('invalid history')
        messages = []
        for msg in history:
            if not isinstance(msg, dict) or msg.get('role') not in ('user','assistant','system'): raise ValueError('invalid message')
            messages.append({'role': msg['role'], 'content': self._text(msg['content'])})
        title = self._text(row.get('title', '새 대화')).strip()[:120] or '새 대화'
        execution = row.get('execution','idle')
        if execution not in ('idle','running','waiting','interrupted','error'): raise ValueError('invalid execution')
        execution_state=row.get('execution_state','idle')
        if execution_state not in ('idle','pending','starting','active','stopping','interrupted','error'): raise ValueError('invalid execution state')
        interactions = []
        for item in row.get('pending_interactions', []):
            if (not isinstance(item, dict) or item.get('session_id') != row['id'] or item.get('kind') != 'approval'
                    or item.get('status') not in ('pending','needs_reask')): raise ValueError('invalid interaction')
            interactions.append({k:item[k] for k in ('id','session_id','kind','tier','created','expires','status')})
        return dict(id=row['id'], created=iso(row['created']), updated=iso(row['updated']), status=row['status'],
                    title=title, parent_id=parent, handoff=self._text(row.get('handoff','')), history=messages,
                    execution=execution, execution_state=execution_state, starred=row.get('starred') is True, pending_interactions=interactions,
                    handoff_id=row.get('handoff_id'), title_edited=row.get('title_edited') is True)

    def _write(self, name, data):
        dest = self.path / name
        if dest.is_symlink(): raise ValueError('session links refused')
        fd, temp = tempfile.mkstemp(dir=self.path, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump(data, out, ensure_ascii=False, allow_nan=False); out.flush(); os.fsync(out.fileno())
            os.replace(temp, dest)
        finally:
            Path(temp).unlink(missing_ok=True)

    def _save(self, row):
        clean = self._clean_row(row)
        self._write(clean['id'] + '.json', clean)
        self.rows[clean['id']] = clean
        return self.get(clean['id'])

    def get(self, ident):
        with self.lock:
            row = self.rows[self._id(ident)]
            return json.loads(json.dumps(row)) | {'read_only': row['status'] == 'archived'}

    def summary(self, ident):
        row = self.get(ident)
        return {k: row[k] for k in ('id','title','created','updated','parent_id','status','execution','execution_state','starred')} | {'turns': sum(m['role']=='user' for m in row['history'])}

    def list(self, archived=False, q='', starred=None):
        with self.lock:
            return [self.summary(r['id']) for r in sorted(self.rows.values(), key=lambda r:r['updated'], reverse=True) if (r['status']=='archived') == archived and q.casefold() in r['title'].casefold() and (starred is None or r['starred'] == starred)]

    def new(self, title='새 대화', parent_id=None, handoff='', history=None, handoff_id=None):
        with self.lock:
            if parent_id is not None: self.get(parent_id)
            now = self.clock()
            row = dict(id=uuid.uuid4().hex, title=title, parent_id=parent_id, created=now, updated=now, status='active', handoff=handoff, history=history or [], handoff_id=handoff_id)
            self._save(row); self.switch(row['id'])
            return self.get(row['id'])

    def switch(self, ident):
        with self.lock:
            row = self.get(ident)
            if row['read_only']: raise PermissionError('archived session')
            if self.active_id and self.active_id != ident and self.active_id in self.rows:
                prior = self.get(self.active_id)
                for item in prior['pending_interactions']: item['status'] = 'needs_reask'
                if prior['pending_interactions']: self._save(prior)
            self._write('_active.json', {'active_id': ident}); self.active_id = ident
            return row

    def update(self, ident, *, title=None, history=None, handoff=None, execution=None, execution_state=None, starred=None, pending_interactions=None):
        with self.lock:
            row = self.get(ident)
            if row['read_only']: raise PermissionError('archived session')
            if title is not None:
                if not isinstance(title,str) or not title.strip() or len(title)>120: raise ValueError('invalid title')
                row['title'] = title
                row['title_edited'] = True
            if history is not None:
                row['history'] = history
                if row['title']=='새 대화' and not row['title_edited']: row['title'] = next((m['content'][:80] for m in history if m.get('role')=='user'), row['title'])
            if handoff is not None: row['handoff'] = handoff
            if execution is not None: row['execution'] = execution
            if execution_state is not None: row['execution_state'] = execution_state
            if starred is not None:
                if type(starred) is not bool: raise ValueError('invalid star')
                row['starred'] = starred
            if pending_interactions is not None: row['pending_interactions'] = pending_interactions
            row['updated'] = self.clock()
            return self._save(row)

    def archive(self, ident):
        with self.lock:
            row = self.get(ident)
            previous=self.active_id
            if self.active_id == ident: self.new()
            row['status']='archived'; row['execution']='idle'; row['execution_state']='idle'; row['pending_interactions']=[]; row['updated']=self.clock()
            try: self._save(row)
            except Exception:
                if previous==ident and self.active_id!=previous: self.switch(previous)
                raise
            summary = self.summary(ident); self.prune(); return summary

    def handoff(self, payload):
        with self.lock:
            parent = payload.get('parent_id') or self.active_id
            handoff_id = payload.get('handoff_id') or hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            prior = next((r for r in self.rows.values() if r.get('handoff_id') == handoff_id), None)
            if prior: return self.get(prior['id'])
            row = self.new(payload.get('title') or '새 대화', parent, payload.get('handoff',''), payload.get('history',[]), handoff_id)
            self.archive(parent)
            return row

    def prune(self):
        with self.lock:
            cutoff = self.clock() - self.retention_days * 86400
            for ident, row in list(self.rows.items()):
                if ident != self.active_id and row['status']=='archived' and epoch(row['updated']) < cutoff:
                    file = self.path / (ident + '.json')
                    if file.resolve().parent != self.path.resolve() or file.is_symlink(): raise ValueError('unsafe session path')
                    file.unlink(missing_ok=True); del self.rows[ident]

    def interaction(self, ident, tier):
        with self.lock:
            row = self.get(self.active_id)
            item = dict(id=ident, session_id=self.active_id, kind='approval', tier=tier,
                        created=iso(self.clock()), expires=iso(self.clock()+120), status='pending')
            items = [x for x in row['pending_interactions'] if x['id'] != ident] + [item]
            self.update(self.active_id, pending_interactions=items)
            return item

    def can_resolve(self, ident):
        return any(item['id']==ident and item['status']=='pending' and epoch(item['expires'])>self.clock()
                   for item in self.get(self.active_id)['pending_interactions'])

    def resolve(self, ident):
        self.update(self.active_id, pending_interactions=[i for i in self.get(self.active_id)['pending_interactions'] if i['id']!=ident])

    def prompts(self):
        file = self.path / '_prompts.json'
        if not file.exists(): return []
        try:
            if file.is_symlink(): raise ValueError()
            rows = json.loads(file.read_text(encoding='utf-8'))
            if not isinstance(rows,list) or len(rows)>200: raise ValueError()
            return [dict(id=self._id(r['id']), text=self._text(r['text'])[:500], created=iso(r['created']), used=int(r['used'])) for r in rows]
        except (ValueError, KeyError, TypeError):
            file.rename(file.with_suffix('.corrupt-' + uuid.uuid4().hex)); return []

    def add_prompt(self, text):
        with self.lock:
            if not isinstance(text,str) or not text.strip() or len(text)>500: raise ValueError('invalid prompt')
            rows = self.prompts()
            if len(rows)>=200: raise ValueError('prompt limit')
            row = dict(id=uuid.uuid4().hex, text=self._text(text), created=iso(self.clock()), used=0)
            self._write('_prompts.json',rows+[row]); return row

    def delete_prompt(self, ident):
        with self.lock:
            rows = self.prompts(); self._id(ident)
            if not any(r['id']==ident for r in rows): raise KeyError(ident)
            self._write('_prompts.json',[r for r in rows if r['id']!=ident])
