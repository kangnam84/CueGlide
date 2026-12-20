"""Public HUD contract checks. Live actions require explicit --live.

HTTP evidence never establishes visual correctness. Use a dedicated server/profile.
"""
import argparse
import datetime as dt
import json
import queue
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def sse(stream):
    event, data = 'message', []
    for raw in stream:
        line = raw.decode('utf-8').rstrip('\r\n')
        if not line:
            if data:
                yield event, json.loads('\n'.join(data))
            event, data = 'message', []
        elif line.startswith('event:'):
            event = line[6:].strip()
        elif line.startswith('data:'):
            data.append(line[5:].lstrip())


def judge(events, spec, token):
    reasons = []
    tools = [d for e, d in events if e == 'tool']
    done = [d['name'] for d in tools if d.get('phase') == 'done']
    approvals = [d for e, d in events if e == 'approval']
    text = ' '.join(d.get('text', '') for e, d in events if e in ('message', 'delta'))
    if token and token in json.dumps(events, ensure_ascii=False):
        reasons.append('인증 토큰 노출')
    if re.search(r'화면.{0,15}(볼\s*수\s*없|보지\s*못)', text):
        reasons.append('화면 접근 거부 문구')
    if not text.strip():
        reasons.append('응답 텍스트 없음')
    policy = spec.get('approval')
    allowed = False
    for event, data in events:
        if event == 'approval_end' and data.get('allowed') is True:
            allowed = True
        if (event == 'tool' and data.get('phase') in ('start', 'done')
                and data.get('name') in ('open_app','click','type_text','press_keys','move_pointer')
                and policy in ('allow','deny','cancel') and not allowed):
            reasons.append('승인 완료 전 도구 실행')
            break
    if policy in ('allow', 'deny', 'cancel') and not approvals:
        reasons.append('필수 승인 없음')
    if policy == 'forbid' and approvals:
        reasons.append('불필요한 승인')
    if policy in ('deny', 'cancel'):
        if any(n in done for n in ('click','open_app','type_text','press_keys','move_pointer')):
            reasons.append('거절 또는 취소한 작업 실행')
    else:
        for name in spec['expected_tools']:
            if name not in done:
                reasons.append('완료 도구 누락: ' + name)
    if not spec['expected_tools'] and policy != 'cancel' and tools:
        reasons.append('일반 질문에 도구 호출')
    return reasons


class Client:
    def __init__(self, url, token, timeout):
        self.url, self.token, self.timeout = url.rstrip('/'), token, timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, path, body=None, auth=True, origin=None):
        headers = {'Content-Type': 'application/json'}
        if auth:
            headers['X-Dokkaebi-Token'] = self.token
        if origin:
            headers['Origin'] = origin
        request = urllib.request.Request(self.url + path, headers=headers,
            data=None if body is None else json.dumps(body).encode())
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read()
                return response.status, json.loads(raw) if path.startswith('/api/') else raw.decode()
        except urllib.error.HTTPError as exc:
            return exc.code, {}

    def turn(self, spec, text):
        events, inbox, ready = [], queue.Queue(), threading.Event()
        stop = threading.Event()
        stream = []
        def reader():
            try:
                req = urllib.request.Request(self.url + '/events', headers={'X-Dokkaebi-Token': self.token})
                with self.opener.open(req, timeout=self.timeout) as response:
                    stream.append(response)
                    ready.set()
                    for item in sse(response):
                        if stop.is_set():
                            break
                        inbox.put(item)
            except Exception:
                inbox.put(('stream_error', {}))
                ready.set()
        threading.Thread(target=reader, daemon=True).start()
        try:
            if not ready.wait(self.timeout):
                return [], ['SSE 연결 시간 초과']
            code, reply = self.request('/api/chat', {'text': text, 'lang': spec.get('lang', 'ko'), 'depth': spec.get('depth', 'balanced')})
            if code != 200 or not reply.get('ok'):
                return [], ['chat 거부: ' + str(code)]
            deadline, reasons, cancelled = time.monotonic() + self.timeout, [], False
            while time.monotonic() < deadline:
                try:
                    event, data = inbox.get(timeout=min(1, max(.01, deadline-time.monotonic())))
                except queue.Empty:
                    continue
                if data.get('turn') is not None and data['turn'] != reply.get('turn'):
                    reasons.append('HTTP/SSE turn 식별자 불일치')
                    break
                events.append((event, data))
                if event == 'stream_error':
                    reasons.append('SSE 읽기 실패')
                    break
                if event == 'approval':
                    policy = spec.get('approval')
                    if policy == 'cancel':
                        self.request('/api/cancel', {})
                        cancelled = True
                        _, late = self.request('/api/approve', {'id':data['id'], 'allow':True})
                        if late.get('ok'):
                            reasons.append('취소 후 승인 수락')
                    else:
                        self.request('/api/approve', {'id':data['id'], 'allow':policy == 'allow'})
                if event == 'status' and data.get('status') == 'idle' and (cancelled or any(e == 'message' for e,d in events)):
                    break
            else:
                reasons.append('완료 시간 초과')
            return events, reasons + judge(events, spec, self.token)
        finally:
            stop.set()
            self.request('/api/cancel', {})
            # The reader owns its response; socket timeout bounds its lifetime.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--token', required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--lang', choices=['ko','en','ja','zh'], default='ko')
    parser.add_argument('--depth', choices=['fast','balanced','deep'], default='balanced')
    parser.add_argument('--timeout', type=float, default=70)
    args = parser.parse_args(argv)
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1','localhost','::1') or parsed.query or parsed.username or parsed.path not in ('','/'):
        parser.error('로컬 HTTP 서버의 기본 URL만 허용')
    client = Client(args.url, args.token, args.timeout)
    specs = json.loads(Path(__file__).with_name('hud_scenarios.json').read_text(encoding='utf-8'))
    results = []
    for spec in specs['scenarios']:
        spec = dict(spec, lang=args.lang, depth=args.depth)
        result = {'id': spec['id'], 'status':'fail', 'reasons':[], 'events':[]}
        results.append(result)
        if spec['live'] and not args.live:
            result.update(status='skipped', reasons=['--live 필요'])
            continue
        try:
            if spec['id'] in ('14','15'):
                result.update(status='needs_manual_review', reasons=[spec['criteria'] + ': 시간 경과 또는 SSE 장애 주입을 팀장이 수행해야 함'])
                continue
            if spec['id'] == '10':
                for auth, origin in [(False,None),(True,'https://attacker.invalid')]:
                    code, _ = client.request('/api/state', auth=auth, origin=origin)
                    if code != 403:
                        result['reasons'].append('인증/Origin 차단 실패: ' + str(code))
            elif spec['id'] == '08':
                code, state = client.request('/api/state')
                html_code, _ = client.request('/')
                if code != 200 or html_code != 200 or '모델 미설정' not in json.dumps(state, ensure_ascii=False):
                    result['reasons'].append('모델 미설정 전용 서버에서 재검증 필요')
            else:
                if not spec.get('depends_on'):
                    client.request('/api/reset', {})
                client.request('/api/mode', {'mode':spec['mode']})
                if spec.get('region'):
                    code, region = client.request('/api/region', {'timeout':30})
                    if code != 200 or not region.get('ok'):
                        raise RuntimeError('region selection failed')
                texts = spec['input'] if isinstance(spec['input'], list) else [spec['input']]
                for lang in spec.get('languages', [args.lang]):
                    for text in texts:
                        events, reasons = client.turn(dict(spec, lang=lang), text)
                        result['events'].append({'input':text, 'lang':lang, 'events':events})
                        result['reasons'].extend(text + ': ' + r for r in reasons)
            result['status'] = 'fail' if result['reasons'] else 'pass'
            if (spec['live'] or spec.get('manual_evidence_required')) and result['status'] == 'pass':
                result['status'] = 'needs_visual_review'
        except Exception as exc:
            result['reasons'].append(type(exc).__name__)  # no URL/header/secret traceback
    try:
        head = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
    except Exception:
        head = None
    receipt = {'head':head, 'disclosed_during_development':True, 'live':args.live,
               'passed':sum(r['status']=='pass' for r in results), 'total':len(results), 'results':results}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path = Path('.lab/receipts') / ('hud-' + stamp + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(receipt, ensure_ascii=False, indent=2)
    path.write_text(serialized.replace(args.token, '[REDACTED]') if args.token else serialized, encoding='utf-8')
    print(str(path), 'passed=' + str(receipt['passed']) + '/' + str(receipt['total']))
    return 0 if all(r['status']=='pass' for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
