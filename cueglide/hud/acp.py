"""Minimal ACP v1 client. No filesystem, terminal, or tool execution service."""
import json
import os
import queue
import subprocess
import tempfile
import threading
import time


class ACPError(RuntimeError):
    def __init__(self, message, code='model_error'):
        super().__init__(message)
        self.code = code


def chat(command, args, prompt, *, env, cancel=None, timeout=90, popen=None):
    if not isinstance(command, str) or not command.strip():
        raise ACPError('등록된 ACP 명령이 필요합니다.')
    if cancel is not None and cancel.is_set():
        raise ACPError('ACP 요청 취소됨', 'cancelled')
    popen = popen or subprocess.Popen
    with tempfile.TemporaryDirectory(prefix='dokkaebi-acp-') as cwd:
        process = popen([command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
                        cwd=cwd, env=env, shell=False,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        incoming = queue.Queue(maxsize=256)
        finished = threading.Event()
        def read():
            try:
                while not finished.is_set():
                    line = process.stdout.readline(1048577)
                    if not line or len(line) > 1048576:
                        break
                    try:
                        incoming.put(json.loads(line), timeout=.1)
                    except (ValueError, queue.Full):
                        break
            finally:
                try: incoming.put_nowait(None)
                except queue.Full: pass
        threading.Thread(target=read, daemon=True).start()
        deadline = time.monotonic() + timeout
        texts = []
        total_text = 0
        def send(value):
            process.stdin.write(json.dumps(value, ensure_ascii=False) + '\n')
            process.stdin.flush()
        def rpc(number, method, params):
            nonlocal total_text
            send({'jsonrpc':'2.0','id':number,'method':method,'params':params})
            while True:
                if cancel is not None and cancel.is_set():
                    raise ACPError('ACP 요청 취소됨', 'cancelled')
                if time.monotonic() >= deadline:
                    raise ACPError('ACP 응답 시간 초과', 'timeout')
                try: message = incoming.get(timeout=.05)
                except queue.Empty: continue
                if message is None:
                    raise ACPError('ACP 연결이 종료되었습니다.', 'unavailable')
                if 'method' in message and 'id' in message:
                    if message['method'] == 'session/request_permission':
                        send({'jsonrpc':'2.0','id':message['id'], 'result':{'outcome':{'outcome':'cancelled'}}})
                        raise ACPError('ACP 도구 권한 요청을 거절했습니다.')
                    send({'jsonrpc':'2.0','id':message['id'], 'error':{'code':-32601,'message':'Client capability disabled'}})
                    raise ACPError('ACP 파일/터미널/도구 요청은 지원하지 않습니다.')
                if message.get('method') == 'session/update':
                    update = message.get('params', {}).get('update', {})
                    kind = update.get('sessionUpdate')
                    if kind in ('tool_call','tool_call_update'):
                        raise ACPError('ACP 도구 실행 시도를 차단했습니다.')
                    if kind == 'agent_message_chunk':
                        content = update.get('content', {})
                        if content.get('type') == 'text':
                            value = content.get('text', '')
                            if not isinstance(value, str): raise ACPError('ACP 응답 형식 오류')
                            total_text += len(value)
                            if total_text > 1000000: raise ACPError('ACP 응답 크기 초과')
                            texts.append(value)
                if message.get('id') == number:
                    if 'error' in message:
                        # Do not expose raw provider errors or echoed prompts.
                        error = message['error']
                        code = 'auth' if error.get('code') == -32000 else 'model_error'
                        raise ACPError('ACP 오류. 에이전트 로그인과 등록 설정을 확인하세요.', code)
                    return message.get('result', {})
        try:
            init = rpc(1,'initialize',{'protocolVersion':1,'clientCapabilities':{
                'fs':{'readTextFile':False,'writeTextFile':False},'terminal':False},
                'clientInfo':{'name':'dokkaebi','version':'1'}})
            if init.get('protocolVersion') != 1:
                raise ACPError('ACP v1 호환 에이전트가 필요합니다.')
            session = rpc(2,'session/new',{'cwd':cwd,'mcpServers':[]})
            session_id = session.get('sessionId')
            if not isinstance(session_id,str) or not session_id:
                raise ACPError('ACP 세션 응답 오류')
            result = rpc(3,'session/prompt',{'sessionId':session_id,'prompt':[{'type':'text','text':prompt}]})
            if result.get('stopReason') == 'cancelled':
                raise ACPError('ACP 요청 취소됨','cancelled')
            return ''.join(texts)
        finally:
            finished.set()
            if process.poll() is None:
                process.kill()
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired: pass
            for stream in (process.stdin,process.stdout):
                try: stream.close()
                except (OSError,AttributeError): pass
