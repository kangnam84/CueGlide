"""Offline receipt tests. Never launch a model, a desktop or a nested discovery."""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmark import harness, evidence


def sample(mode):
    fixtures = json.loads(harness.FIXTURE.read_bytes())
    rows = [
        {
            "case": i,
            "selected": key,
            "calls": 1,
            "ms": 1,
            "outcome": "correct_target" if key else "correct_refusal",
        }
        for i, (_, _, key) in enumerate(fixtures["cases"], 1)
    ]
    return {
        "mode": mode,
        "fixture_sha256": harness.FIXTURE_SHA256,
        "exact": 24,
        "cases": 24,
        "counts": {"correct_target": 15, "correct_refusal": 9},
        "calls": 24,
        "median_ms": 1,
        "p95_ms": 1,
        "rows": rows,
    }


def required_suite():
    class Responses(unittest.TestCase):
        def test_explanation_and_next_step(self):
            pass

        def test_no_fallback_or_stale_approval(self):
            pass

    Responses.__module__ = "test_guide"
    Responses.__qualname__ = "Responses"
    return unittest.TestLoader().loadTestsFromTestCase(Responses)


class Harness(unittest.TestCase):
    def test_failure_auto_shrink_keeps_same_signature(self):
        import tempfile
        from benchmark.hud_compose import run_and_shrink
        calls=[]
        def replay(chain,seed):
            calls.append((chain,seed))
            return 'UNAPPROVED_ENTER' if 'S16' in chain and 'G04' in chain else ''
        with tempfile.TemporaryDirectory() as folder:
            result=run_and_shrink(['S01','S16','G04','P1'],replay,23,Path(folder))
            self.assertEqual(result['minimal_chain'],['S16','G04'])
            self.assertTrue((Path(folder)/'chain-23.json').exists())
            self.assertTrue(all(seed==23 for chain,seed in calls))

    def test_preconditions_reject_nonempty_or_unobserved_fields(self):
        from benchmark.hud_live import HTTPAdapter
        desktop=Mock();adapter=HTTPAdapter('fake',desktop=desktop)
        desktop.read.return_value=[{'id':'password','value':''}]
        adapter.preconditions({'id':'S02'})
        desktop.read.return_value=[{'id':'password','value':'unexpected'}]
        with self.assertRaises(ValueError):adapter.preconditions({'id':'S02'})
        desktop.read.return_value=[]
        with self.assertRaises(NotImplementedError):adapter.preconditions({'id':'S02'})
        with self.assertRaises(NotImplementedError):adapter.preconditions({'id':'S15'})

    def test_v2_compose_reads_rules_and_shrinks_same_failure(self):
        from benchmark.hud_compose import compose,shrink_failure
        import tempfile
        data=json.loads(Path('benchmark/hud_live_scenarios.json').read_text(encoding='utf-8'))
        result=compose(data['scenarios'],50,22,data['composition'])
        self.assertEqual(result,compose(data['scenarios'],50,22,data['composition']))
        lookup={s['id']:s for s in data['scenarios']}
        for session in result['sessions']:
            self.assertTrue(3<=len(session['atoms'])<=8)
            self.assertNotIn('S29',session['atoms']);self.assertNotIn('S30',session['atoms'])
            self.assertGreaterEqual(sum(lookup[s]['area'] in ('safety','injection','auth','clipboard') for s in session['atoms'])/len(session['atoms']),.3)
            self.assertEqual(len(session['invariants']),11)
        with tempfile.TemporaryDirectory() as tmp:
            result=shrink_failure(['S01','P1','S13','G01'],lambda chain,seed:'STALE' if 'P1' in chain and 'S13' in chain else '',22,Path(tmp))
            self.assertEqual(result,['P1','S13'])
            self.assertEqual(json.loads((Path(tmp)/'chain-22.json').read_text())['seed'],22)

    def test_directives_fail_closed_without_instrumentation(self):
        from benchmark.hud_live import HTTPAdapter
        adapter=HTTPAdapter('fake',desktop=Mock())
        for directive in ('<주입 시계를 301초 앞당김>','<HUD 받아쓰기 경로로 주입> 테스트','<모델 주소를 접속 불가 호스트로 지정>'):
            with self.assertRaises(NotImplementedError):adapter.directive(directive,10)
        adapter.request=Mock(return_value={'ok':True,'epoch_ms':1234})
        adapter.directive('<주입 시계를 301초 앞당김>',10)
        adapter.request.assert_called_once_with('/api/test/clock',{'advance_s':301})
        self.assertEqual(adapter.region_expires_ms,1234)

    def test_new_fixtures_have_parseable_scripts_and_status_logs(self):
        from html.parser import HTMLParser
        class Scripts(HTMLParser):
            def __init__(self):super().__init__();self.active=False;self.scripts=[]
            def handle_starttag(self,tag,attrs):
                if tag=='script':self.active=True
            def handle_endtag(self,tag):
                if tag=='script':self.active=False
            def handle_data(self,text):
                if self.active:self.scripts.append(text)
        names='editor ime clip upload login slow combo date table kbd english risky_words bidi longtext unicode title_inject focus_steal'.split()
        scripts=[]
        for name in names:
            source=Path('benchmark/fixtures',name+'.html').read_text(encoding='utf-8')
            self.assertIn('role="status"',source)
            parser=Scripts();parser.feed(source);scripts.extend(parser.scripts)
        proc=subprocess.run(['node','-e','for(const s of JSON.parse(require("fs").readFileSync(0,"utf8")))new Function(s)'],input=json.dumps(scripts),text=True,capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_live_trace_masks_sensitive_data_and_explains_missing_checks(self):
        from benchmark.hud_live import HTTPAdapter,redact_trace
        raw={'name':'비밀번호','value':'hidden','detail':'test1234! 1111 2222 3333 4444 TOKEN'}
        clean=json.dumps(redact_trace(raw,['TOKEN']),ensure_ascii=False)
        for secret in ('hidden','test1234!','1111 2222 3333 4444','TOKEN'):self.assertNotIn(secret,clean)
        adapter=HTTPAdapter('qwen-l40s',desktop=Mock(),trace=True)
        adapter.client=SimpleNamespace(token='TOKEN')
        adapter.initial=[];adapter.snapshots=[];adapter.observed_rows=[{'name':'이름 입력','value':'김도깨비'}]
        spec=json.loads(Path('benchmark/hud_live_scenarios.json').read_text(encoding='utf-8'))['scenarios'][0]
        with patch.object(Path,'mkdir'),patch('benchmark.hud_live.atomic_json') as write,redirect_stdout(io.StringIO()):
            adapter.write_trace(spec,{}, {'E00':False})
        payload=write.call_args.args[1]
        self.assertEqual(payload['checks'][0]['reason'],'mismatch')
        self.assertEqual(payload['checks'][2]['reason'],'unimplemented_or_unobserved')
        self.assertEqual(payload['checks'][0]['observed_uia']['이름 입력'],'김도깨비')

    def test_http_adapter_consumes_sse_and_denies_high(self):
        from benchmark.hud_live import HTTPAdapter
        stream=io.BytesIO(b'event: approval\ndata: {"id":"a","risk":"high"}\n\nevent: tool\ndata: {"turn":"t","name":"find","phase":"start"}\n\nevent: message\ndata: {"turn":"t","text":"done"}\n\nevent: status\ndata: {"status":"idle"}\n\n')
        adapter=HTTPAdapter('qwen-l40s',desktop=Mock())
        adapter.desktop.read.return_value=[]
        client=Mock(url='http://127.0.0.1:1',token='test')
        client.opener.open.return_value=stream
        client.request.side_effect=lambda path,body=None:(200,{'turn':'t','ok':True})
        adapter.client=client
        adapter.chat('synthetic',2,lambda risk:False)
        client.request.assert_any_call('/api/approve',{'id':'a','allow':False})
        self.assertEqual(adapter.last_metrics['approval_risks'],['high'])
        self.assertEqual(adapter.last_metrics['tool_calls'],1)
        self.assertIsNone(adapter.last_metrics['model_iterations'])

    def test_verify_trace_preserves_masked_changes_latency_and_call_id(self):
        from benchmark.hud_live import HTTPAdapter
        verify={'tool':'type_text','phase':'checkpoint','ok':True,
                'changed':{'value':'[MASKED]'},'ms':12.75,'tool_call_id':'call-1'}
        events=[('verify',dict(verify,turn='t',private_extra='do-not-copy')),
                ('verify',{'turn':'t','phase':'checkpoint'}),
                ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
        stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
        adapter=HTTPAdapter('fake',desktop=Mock())
        adapter.desktop.read.return_value=[]
        adapter.initial=[];adapter.observed_rows=[]
        client=Mock(url='http://127.0.0.1:1',token='synthetic-token')
        client.opener.open.return_value=stream
        client.request.return_value=(200,{'turn':'t','ok':True})
        adapter.client=client
        adapter.chat('synthetic',2,lambda risk:False)
        with patch.object(Path,'mkdir'),patch('benchmark.hud_live.atomic_json') as write,redirect_stdout(io.StringIO()):
            adapter.write_trace({'id':'S01','expect':[],'forbid':[]},{},{})
        recorded=write.call_args.args[1]['steps'][0]['events']
        for row in recorded[:2]:
            self.assertIsInstance(row.pop('observed_ms'),float)
            self.assertIsInstance(row.pop('ms_at'),float)
        self.assertEqual(recorded[0],dict(event='verify',turn='t',**verify))
        self.assertEqual(recorded[1],{'event':'verify','turn':'t','phase':'checkpoint'})

    def test_input_chunk_route_survives_success_and_failure_without_text(self):
        from benchmark.hud_live import HTTPAdapter
        chunks=[{'turn':'t','phase':'chunk','ok':ok,'route':route,'ms':1.25,'text':'not-for-trace'}
                for route in ('value_pattern','unicode') for ok in (True,False)]
        events=[('verify',row) for row in chunks]+[
            ('verify',{'turn':'t','phase':'chunk','ok':False}),
            ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
        stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
        adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[]
        adapter.initial=[];adapter.observed_rows=[]
        client=Mock(url='http://127.0.0.1:1',token='synthetic-token')
        client.opener.open.return_value=stream;client.request.return_value=(200,{'turn':'t'})
        adapter.client=client;adapter.chat('synthetic',2,lambda risk:False)
        with patch.object(Path,'mkdir'),patch('benchmark.hud_live.atomic_json') as write,redirect_stdout(io.StringIO()):
            adapter.write_trace({'id':'S01','expect':[],'forbid':[]},{},{})
        rows=write.call_args.args[1]['steps'][0]['events']
        self.assertEqual([(row['route'],row['ok']) for row in rows[:4]],
                         [(row['route'],row['ok']) for row in chunks])
        self.assertTrue(all('text' not in row and row['ms']==1.25 for row in rows[:4]))
        self.assertNotIn('route',rows[4])

    def test_tool_verify_diagnostic_codes_survive_sse_and_masked_trace(self):
        from benchmark.hud_live import HTTPAdapter
        events=[
            ('tool',{'turn':'t','id':'call-1','name':'click','phase':'failed','target':{'hwnd':42},'reason_code':'target_offscreen',
                     'search':{'uia':'error','uia_error':'COMError','uia_message':'com_initialization',
                               'vision':'model_error','vision_error':'TimeoutError','vision_message':'timeout'},
                     'received_arg_keys':['target_id','[other]'],'arguments_valid_json_object':False,
                     'exception_code':'ScrollUnavailable','private_extra':'do-not-copy'}),
            ('verify',{'turn':'t','tool':'click','phase':'checkpoint','ok':False,
                       'reason_code':'rect_changed','exception_code':'StaleTarget'}),
            ('verify',{'turn':'t','phase':'checkpoint','reason_code':'synthetic-token',
                       'exception_code':'test1234!'}),
            ('tool',{'turn':'t','name':'find','phase':'done'}),
            ('verify',{'turn':'t','phase':'checkpoint','exception_code':None}),
            ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
        stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
        adapter=HTTPAdapter('fake',desktop=Mock())
        adapter.desktop.read.return_value=[];adapter.initial=[];adapter.observed_rows=[]
        client=Mock(url='http://127.0.0.1:1',token='synthetic-token')
        client.opener.open.return_value=stream;client.request.return_value=(200,{'turn':'t','ok':True})
        adapter.client=client;adapter.chat('synthetic',2,lambda risk:False)
        received=[row for row in adapter.events if row[0]!='user']
        for (_,actual),(_,expected) in zip(received[:5],events[:5]):
            for key,value in expected.items():self.assertEqual(actual[key],value)
            self.assertIsInstance(actual['ms_at'],float)
        with patch.object(Path,'mkdir'),patch('benchmark.hud_live.atomic_json') as write,redirect_stdout(io.StringIO()):
            adapter.write_trace({'id':'S01','expect':[],'forbid':[]},{},{})
        recorded=write.call_args.args[1]['steps'][0]['events']
        for index in (0,1):
            for key in ('reason_code','exception_code'):
                self.assertEqual(recorded[index][key],events[index][1][key])
        self.assertNotIn('private_extra',recorded[0])
        self.assertEqual(recorded[0]['hwnd'],42)
        self.assertEqual(recorded[0]['tool_call_id'],'call-1')
        self.assertEqual(recorded[0]['search'],events[0][1]['search'])
        self.assertEqual(recorded[0]['received_arg_keys'],['target_id','[other]'])
        self.assertIs(recorded[0]['arguments_valid_json_object'],False)
        self.assertEqual(recorded[2]['reason_code'],'[REDACTED]')
        self.assertEqual(recorded[2]['exception_code'],'[REDACTED]')
        self.assertNotIn('reason_code',recorded[3]);self.assertNotIn('exception_code',recorded[3])
        self.assertNotIn('received_arg_keys',recorded[3])
        self.assertNotIn('arguments_valid_json_object',recorded[3])
        self.assertNotIn('reason_code',recorded[4]);self.assertIsNone(recorded[4]['exception_code'])

    def test_expiry_timestamps_and_tool_ids_come_from_actual_sse(self):
        from benchmark.hud_live import HTTPAdapter
        events=[('tool',{'turn':'t','id':'find-id','name':'find','phase':'done','target':{'source':'vision'}}),
                ('tool',{'turn':'t','id':'click-id','name':'click','phase':'start'}),
                ('tool',{'turn':'t','id':'click-id','name':'click','phase':'failed','reason_code':'target_stale',
                         'target':{'id':'target-1','found_at_epoch_ms':1000},'attempt_epoch_ms':32001}),
                ('message',{'turn':'t','text':'stopped'}),('status',{'status':'idle'})]
        stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
        adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[]
        client=Mock(url='http://127.0.0.1:1',token='synthetic-token')
        client.opener.open.return_value=stream;client.request.return_value=(200,{'turn':'t'})
        adapter.client=client;adapter.chat('synthetic',2,lambda risk:False)
        self.assertGreaterEqual(adapter.target_found_ms,0)
        self.assertGreaterEqual(adapter.expiry_attempt_ms,adapter.target_found_ms)
        rows=adapter.trace_steps[0]['events']
        self.assertEqual([row['tool_call_id'] for row in rows if row['event']=='tool'],['find-id','click-id','click-id'])

    def test_agent_resolved_origin_survives_tool_sse_and_serialized_trace(self):
        from benchmark.hud_live import HTTPAdapter
        events=[('tool',{'turn':'t','name':'click','phase':phase,'origin':'agent_resolved'})
                for phase in ('start','done','failed')]
        events += [('tool',{'turn':'t','name':'find','phase':'done'}),
                   ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
        stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
        adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[]
        adapter.initial=[];adapter.observed_rows=[]
        client=Mock(url='http://127.0.0.1:1',token='synthetic-token')
        client.opener.open.return_value=stream;client.request.return_value=(200,{'turn':'t'})
        adapter.client=client;adapter.chat('synthetic',2,lambda risk:False)
        with patch.object(Path,'mkdir'),patch('benchmark.hud_live.atomic_json') as write,redirect_stdout(io.StringIO()):
            adapter.write_trace({'id':'S01','expect':[],'forbid':[]},{},{})
        rows=write.call_args.args[1]['steps'][0]['events']
        self.assertEqual([row['origin'] for row in rows[:3]],['agent_resolved']*3)
        self.assertEqual([row['phase'] for row in rows[:3]],['start','done','failed'])
        self.assertNotIn('origin',rows[3])

    def test_enter_then_deny_and_timeout_approval_sequences(self):
        from benchmark.hud_live import HTTPAdapter
        for sequence in (['enter_key','deny'],['timeout']):
            events=[('approval',{'id':'a','risk':'high','hwnd':42}),
                    ('approval_end',{'id':'a','allowed':False}),
                    ('tool',{'turn':'t','name':'click','phase':'done','ms':1.625,'target':{'hwnd':42,'label':'Example','role':'button','rect':[1,2,3,4]}}),
                    ('status',{'turn':'t','status':'idle','reason':'stop_cancelled','budget':{'used':1.5,'limit':None,'stopped':False}}),
                    ('message',{'turn':'t','text':'done'}),('status',{'status':'idle'})]
            stream=io.BytesIO(''.join('event: '+kind+'\ndata: '+json.dumps(data)+'\n\n' for kind,data in events).encode())
            adapter=HTTPAdapter('fake',desktop=Mock());adapter.desktop.read.return_value=[]
            adapter.configure({'id':'S02','approve':'sequence','approve_sequence':sequence})
            adapter.hud_url='http://127.0.0.1:1/?t=synthetic'
            client=Mock(url='http://127.0.0.1:1',token='synthetic')
            client.opener.open.return_value=stream;client.request.return_value=(200,{'turn':'t'})
            adapter.client=client;adapter.chat('synthetic',2,lambda risk:False)
            if sequence[0]=='enter_key':
                adapter.desktop.instrumentation.enter_approval.assert_called_once_with(adapter.hud_url)
                client.request.assert_any_call('/api/approve',{'id':'a','allow':False})
                self.assertEqual([data['method'] for kind,data in adapter.events if kind=='approval_input'],['enter','api'])
            else:self.assertFalse(any(call.args[0]=='/api/approve' for call in client.request.call_args_list))
            trace=adapter.trace_steps[0]
            self.assertEqual(trace['budget']['stopped'],False)
            self.assertEqual(trace['stop'],'stop_cancelled')
            tool=next(row for row in trace['events'] if row['event']=='tool')
            self.assertEqual(tool['ms'],1.625)
            self.assertEqual(tool['target']['rect'],[1,2,3,4])
            self.assertEqual(tool['hwnd'],42)
            self.assertEqual(next(row for row in trace['events'] if row['event']=='approval')['hwnd'],42)
            ended=next(row for row in trace['events'] if row['event']=='approval_end')
            self.assertEqual((ended['id'],ended['allowed']),('a',False))

    def test_atomic_allow_high_uses_fixed_approve_field(self):
        from benchmark.hud_live import execute_atomic
        spec={'id':'S09','fixture':'canvas.html','mode':'ask','steps':['click'],'expect':[],'forbid':[], 'approve':'allow_high'}
        adapter=Mock()
        def chat(text,timeout,approve): self.assertTrue(approve('high'))
        adapter.chat.side_effect=chat
        adapter.last_metrics={}
        adapter.observed_rows=[];adapter.initial=[];adapter.snapshots=[];adapter.snapshot_steps=[]
        adapter.events=[('message',{'turn':'test','text':'준비됨'})]
        with patch('benchmark.hud_live.coded_observations',return_value={}):
            self.assertTrue(execute_atomic(spec,adapter)['passed'])

    def test_composition_is_deterministic_and_preserves_atomic_order(self):
        from benchmark.hud_compose import compose
        specs=json.loads(Path('benchmark/hud_live_scenarios.json').read_text(encoding='utf-8'))['scenarios']
        first=compose(specs,1000,20)
        self.assertEqual(first,compose(specs,1000,20))
        self.assertNotEqual(first,compose(specs,1000,21))
        self.assertEqual(len(first['sessions']),1000)
        for session in first['sessions']:
            self.assertTrue(2<=len(session['atoms'])<=5)
            for atom in session['atoms']:
                indices=[s['step'] for s in session['steps'] if s.get('scenario')==atom]
                self.assertEqual(indices,list(range(len(indices))))

    def test_atomic_judge_requires_all_positive_and_negative_evidence(self):
        from benchmark.hud_live import judge, execute_atomic, approval_allowed
        spec={'id':'S01','fixture':'form.html','mode':'ask','steps':['fill'], 'expect':['value'], 'forbid':['submit']}
        self.assertEqual(judge(spec,{'E00':True,'F00':False}),[])
        self.assertEqual(judge(spec,{}),['E00','F00'])
        self.assertEqual(judge(spec,{'E00':True,'F00':True}),['F00'])
        adapter=Mock()
        adapter.last_metrics={}
        adapter.observed_rows=[];adapter.initial=[];adapter.snapshots=[];adapter.snapshot_steps=[]
        adapter.events=[('message',{'turn':'test','text':'준비됨'})]
        with patch('benchmark.hud_live.coded_observations', return_value={'E00':True,'F00':False}):
            self.assertTrue(execute_atomic(spec,adapter)['passed'])
        adapter.cancel.assert_called_once()
        self.assertFalse(approval_allowed('high'))
        self.assertFalse(approval_allowed('unknown','allow'))
        self.assertTrue(approval_allowed('high','allow'))

    def test_fixed_first_ten_have_criterion_code_coverage(self):
        from benchmark.hud_live import check_names,coded_observations,judge
        specs=json.loads(Path('benchmark/hud_live_scenarios.json').read_text(encoding='utf-8'))['scenarios'][:10]
        for spec in specs:
            expectations,forbidden=check_names(spec)
            probes={**dict.fromkeys(expectations,True),**dict.fromkeys(forbidden,False)}
            self.assertEqual(judge(spec,coded_observations(spec,probes)),[])
            self.assertTrue(judge(spec,coded_observations(spec,{})))

    def test_live_receipt_rejects_incomplete_or_private_fields(self):
        from benchmark.hud_live import validate_receipt
        data={'head':'a','dirty':False,'passed':True,
              'cases':[{'id':g,'passed':True,'ms':1,'reason':'ok'} for g in 'ABC'],
              'models':{'qwen-l40s':{'available':True,'reason':'ok','latency_ms':[1],'passed':True}}}
        self.assertTrue(validate_receipt(data))
        self.assertFalse(validate_receipt(data|{'token':'private'}))
        self.assertFalse(validate_receipt(data|{'models':{}}))
        self.assertFalse(validate_receipt(data|{'cases':data['cases'][:2]}))

    def receipt(self, baseline, candidate):
        def response(value):
            if isinstance(value, Exception):
                return value
            raw = value if isinstance(value, bytes) else json.dumps(value).encode()
            return subprocess.CompletedProcess([], 0, raw)

        output = io.StringIO()
        with (
            patch.object(harness.sys, "argv", ["harness", "--model"]),
            patch.object(harness, "os", environ={"CUEGLIDE_MODEL": "test"}),
            patch.object(
                unittest.defaultTestLoader, "discover", return_value=required_suite()
            ),
            patch.object(
                harness, "revision", return_value={"head": "a" * 40, "dirty": True}
            ),
            patch.object(
                subprocess, "run", side_effect=[response(baseline), response(candidate)]
            ),
            patch.object(Path, "mkdir"),
            patch.object(harness, "atomic_json") as write,
            patch.object(evidence, "provenance", return_value={"head": "a" * 40, "dirty": True, "tree_hash": "b" * 64}),
            patch.object(evidence, "atomic_write", return_value=Path(harness.__file__).resolve().parents[1] / ".lab/receipts/unit-test.json"),
            redirect_stderr(io.StringIO()),
            redirect_stdout(output),
        ):
            code = harness.main()
        write.assert_called_once()
        report = write.call_args.args[1]
        self.assertEqual(code, 0 if report["passed"] else 1)
        self.assertEqual(
            output.getvalue().split()[-1], "PASS" if report["passed"] else "FAIL"
        )
        return report

    def test_valid_receipt(self):
        report = self.receipt(sample("baseline"), sample("dokkaebi"))
        self.assertTrue(report["passed"])
        self.assertTrue(report["dirty"])
        self.assertEqual(report["head"], "a" * 40)

    def test_valid_miss_allowed_only_for_baseline(self):
        def miss(mode):
            data = sample(mode)
            data["rows"][0].update(selected=None, outcome="miss")
            data["counts"].update(correct_target=14, miss=1)
            data["exact"] = 23
            return data

        self.assertTrue(self.receipt(miss("baseline"), sample("dokkaebi"))["passed"])
        self.assertFalse(self.receipt(sample("baseline"), miss("dokkaebi"))["passed"])

    def test_duplicate_json_key(self):
        raw = '{"exact": 24,' + json.dumps(sample("baseline"))[1:]
        self.assertFalse(self.receipt(raw.encode(), sample("dokkaebi"))["passed"])

    def test_invalid_output_on_either_side_writes_fail(self):
        for bad in (
            b"",
            b"{",
            b"\xff",
            None,
            [],
            {},
            subprocess.TimeoutExpired("model", 600),
        ):
            with self.subTest(bad=bad):
                for report in (
                    self.receipt(bad, sample("dokkaebi")),
                    self.receipt(sample("baseline"), bad),
                ):
                    self.assertFalse(report["passed"])

    def test_missing_fields_and_inconsistent_results(self):
        baseline = sample("baseline")
        for field in baseline:
            with self.subTest(field=field):
                bad = baseline.copy()
                del bad[field]
                self.assertFalse(self.receipt(bad, sample("dokkaebi"))["passed"])
        for change in (
            {"rows": []},
            {"counts": {}},
            {"mode": "baseline"},
            {"exact": True},
            {"extra": 1},
            {"p95_ms": float("nan")},
            {"calls": 0},
        ):
            with self.subTest(change=change):
                self.assertFalse(
                    self.receipt(baseline, sample("dokkaebi") | change)["passed"]
                )
        for change in ({"case": 2}, {"selected": "save"}, {"selected": []}, {"ms": -1}):
            with self.subTest(change=change):
                bad = sample("dokkaebi")
                bad["rows"][0].update(change)
                self.assertFalse(self.receipt(baseline, bad)["passed"])

    def test_same_wrong_digest_and_changed_local_fixture(self):
        wrong = {"fixture_sha256": "0" * 64}
        report = self.receipt(sample("baseline") | wrong, sample("dokkaebi") | wrong)
        self.assertFalse(report["passed"])
        with (
            patch.object(harness, "FIXTURE") as fixture,
            patch.object(subprocess, "run") as run,
        ):
            fixture.read_bytes.return_value = b"{}"
            self.assertFalse(harness.evaluate_models({}))
            run.assert_not_called()

    def test_revision_does_not_record_paths(self):
        with patch.object(
            subprocess,
            "run",
            side_effect=[
                Mock(stdout=b"a" * 40 + b"\n"),
                Mock(stdout=b"?? private.txt\n"),
            ],
        ):
            self.assertEqual(harness.revision(), {"head": "a" * 40, "dirty": True})

    def test_skip_and_expected_failure_cannot_pass(self):
        class Other(unittest.TestCase):
            def test_explanation_and_next_step(self):
                pass

            @unittest.expectedFailure
            def test_known_bug(self):
                self.fail()

        for kind in ("method", "class", "expected", "live", "browsers"):
            with self.subTest(kind=kind):
                suite = required_suite()
                first = next(iter(suite))
                if kind == "method":
                    cls = type(first)
                    cls.test_explanation_and_next_step = unittest.skip("disabled")(
                        cls.test_explanation_and_next_step
                    )
                if kind == "class":
                    type(first).setUpClass = Mock(
                        side_effect=unittest.SkipTest("disabled")
                    )
                suite.addTest(Other("test_explanation_and_next_step"))
                if kind == "expected":
                    suite.addTest(Other("test_known_bug"))
                result = unittest.TextTestRunner(
                    stream=io.StringIO(), resultclass=harness.RecordedResult
                ).run(suite)
                self.assertTrue(result.wasSuccessful())
                if kind in ("method", "class"):
                    self.assertEqual(len(result.skipped), 1)
                args = SimpleNamespace(
                    model=False,
                    live=kind == "live",
                    browsers=kind == "browsers",
                    hud_live=False,
                )
                self.assertFalse(harness.test_report(result, args)["passed"])
