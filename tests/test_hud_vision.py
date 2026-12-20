import struct
import unittest
from unittest.mock import patch
from cueglide.hud import vision as v

class VisionTests(unittest.TestCase):
    def setUp(self):
        p=patch.object(v,'capture',return_value=(b'png',(-100,20,900,520)))
        p.start();self.addCleanup(p.stop)

    def test_coordinates(self):
        for answer in ['```json\n[{"text":"button","rect":[100,200,500,800]}]\n```','{"text":"button","bbox":[100,200,500,800]}']:
            self.assertEqual(v.locate('button',1,lambda m:answer)[0]['rect'],[0,120,400,420])

    def test_invalid(self):
        for box in ['[-1,0,500,500]','[0,0,1001,500]','[500,0,0,500]','[0,0,0,0]','[true,0,500,500]','[0,0,NaN,500]']:
            self.assertEqual(v.locate('x',1,lambda m:'{"rect":'+box+'}'),[])

    def test_multiple(self):
        self.assertEqual(len(v.locate('x',1,lambda m:'{"rect":[0,0,100,100]} then {"rect":[200,200,400,400]}')),0)

    def test_verify(self):
        self.assertEqual(v.verify(1,'done',lambda m:'{"ok":true,"reason":"done"}'),(True,'done'))
        self.assertFalse(v.verify(1,'done',lambda m:'{"ok":"true"}')[0])

    def test_messages(self):
        def model(messages):
            self.assertTrue(messages[1]['content'][1]['image_url']['url'].startswith('data:image/png;base64,'))
            return 'summary'
        self.assertEqual(v.describe(1,'what?',model),'summary')

    def test_png(self):
        png=v._png(bytes([0,0,255,255])*8,4,2,2)
        self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('!II',png[16:24]),(2,1))

class RevalidationTests(unittest.TestCase):
    def frame(self, value=0):
        return v._png(bytes([value,value,value,255])*10000,100,100),(0,0,100,100)

    def test_small_change_and_outside_change(self):
        self.assertTrue(v.region_matches(self.frame(100),self.frame(110),[30,30,60,60]))
        pixels=bytearray(bytes([100,100,100,255])*10000)
        pixels[:400]=bytes([255,255,255,255])*100
        self.assertTrue(v.region_matches(self.frame(100),(v._png(pixels,100,100),(0,0,100,100)),[30,30,60,60]))

    def test_blinking_cursor(self):
        pixels=bytearray(bytes([100,100,100,255])*10000)
        for y in range(35,55): pixels[(y*100+40)*4:(y*100+40)*4+4]=bytes([255]*4)
        self.assertTrue(v.region_matches(self.frame(100),(v._png(pixels,100,100),(0,0,100,100)),[30,30,60,60]))

    def test_relocate_once(self):
        for rect, expected in [([31,31,61,61],True),([60,60,90,90],False)]:
            with patch.object(v,'locate',return_value=[{'rect':rect}]) as locate:
                self.assertEqual(v.revalidate('button',1,None,[30,30,60,60],self.frame(),self.frame(255)),expected)
                locate.assert_called_once_with('button',1,None)

    def test_no_relocate_for_small_change(self):
        with patch.object(v,'locate') as locate:
            self.assertTrue(v.revalidate('button',1,None,[30,30,60,60],self.frame(100),self.frame(101)))
            locate.assert_not_called()

    def test_invalid_and_missing(self):
        self.assertFalse(v.region_matches((b'bad',(0,0,100,100)),self.frame(),[30,30,60,60]))
        self.assertEqual(v.box_iou([0,0,10,10],[0,0,6,10]),0.6)
        with patch.object(v,'locate',return_value=[]):
            self.assertFalse(v.revalidate('button',1,None,[30,30,60,60],self.frame(),self.frame(255)))

class PerformanceTests(unittest.TestCase):
    def test_patch_alignment_and_roi(self):
        pixels=bytes([0,10,20,255])*100*50
        with patch.object(v,'_capture_raw',side_effect=[(bytes([0,10,20,255])*96*32,(10,20,110,70)),(pixels,(10,20,110,70))]):
            full=v.capture(1)[0]; roi=v.capture(1,roi=(10,20,110,70))[0]
        self.assertEqual(struct.unpack('!II',full[16:24]),(96,32))
        self.assertEqual(struct.unpack('!II',roi[16:24]),(100,50))

    def test_cache_skips_encoding(self):
        pixels=bytes([1,2,3,255])*1024
        with patch.object(v,'_capture_raw',return_value=(pixels,(0,0,10,10))):
            v.capture(1)
            with patch.object(v,'_encode',side_effect=AssertionError('cache miss')):
                v.capture(1)

    def test_cancel_before_and_after_model(self):
        import threading
        cancel=threading.Event();cancel.set()
        with patch.object(v,'capture',side_effect=AssertionError('capture')):
            self.assertEqual(v.locate('x',1,None,cancel=cancel),[])
        cancel.clear()
        def model(messages): cancel.set();return '[0,0,1000,1000]'
        with patch.object(v,'capture',return_value=(b'png',(0,0,10,10))):
            self.assertEqual(v.locate('x',1,model,cancel=cancel),[])

    def test_warmer_focus_and_idle(self):
        import time
        frame=(v._png(bytes([0,0,0,255])*100,10,10),(0,0,10,10))
        from unittest.mock import Mock
        cap=Mock(return_value=frame)
        cache=v.FrameCache(1,capture_fn=cap,active_fn=lambda:True,idle_timeout=.01)
        cache._refresh()
        self.assertEqual(cache.get(),frame)
        time.sleep(.6)
        self.assertFalse(cache._thread.is_alive())
        cache.active_fn=lambda:False
        with self.assertRaises(RuntimeError): cache.get()
        cache.close()


class RoiPrivacyTests(unittest.TestCase):
    def setUp(self):
        geometry=patch.object(v,'_window_bounds',return_value=(0,0,1000,1000))
        geometry.start();self.addCleanup(geometry.stop)
    def test_all_model_apis_receive_only_roi(self):
        import base64
        roi=(10,20,30,40)
        png=v._png(bytes([1,2,3,255])*400,20,20)
        def model(messages):
            image=messages[1]['content'][1]['image_url']['url']
            self.assertEqual(base64.b64decode(image.split(',')[1]),png)
            return '{"ok":true,"reason":"yes"}'
        for call in [lambda:v.locate('x',1,model,roi=roi),lambda:v.describe(1,'x',model,roi=roi),lambda:v.verify(1,'x',model,roi=roi)]:
            with patch.object(v,'capture',return_value=(png,roi)) as capture:
                call()
                self.assertEqual(capture.call_args.kwargs['roi'],roi)
        with patch.object(v,'locate',return_value=[]) as locate:
            v.revalidate('x',1,model,roi,(b'bad',roi),after=(b'bad',roi),roi=roi)
            self.assertEqual(locate.call_args.kwargs['roi'],roi)

    def test_model_patch_choice(self):
        self.assertEqual(v.patch_size('qwen3.8-27b'),32)
        self.assertEqual(v.patch_size('Qwen2.5-VL'),28)
        self.assertEqual(v._dimensions(1920,1080,1024,32),(1024,576))

class ConnectionReuseTests(unittest.TestCase):
    def test_keep_alive_and_failure_reset(self):
        from unittest.mock import MagicMock
        import json
        connection=MagicMock()
        response=connection.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({'choices':[{'message':{'content':'[]'}}]}).encode()
        with patch.object(v.http.client,'HTTPConnection',return_value=connection) as factory:
            model=v.OpenAICompatVision('http://localhost:8000/v1','qwen3')
            self.assertEqual(model([]),'[]');self.assertEqual(model([]),'[]')
            factory.assert_called_once()
            response.status=302
            with self.assertRaises(RuntimeError):model([])
            connection.close.assert_called_once()
            self.assertIsNone(model._connection)

class StructuredGroundingTests(unittest.TestCase):
    def test_bbox_2d_and_absence(self):
        with patch.object(v,'capture',return_value=(b'png',(0,0,1000,1000))):
            rows=v.locate('x',1,lambda m:'[{"text":"x","bbox_2d":[10,20,30,40]}]')
            self.assertEqual(rows[0]['rect'],[10,20,30,40])
            self.assertEqual(v.locate('absent',1,lambda m:'[]'),[])

    def test_schema_only_for_grounding(self):
        import json
        from unittest.mock import MagicMock
        connection=MagicMock();response=connection.getresponse.return_value
        response.status=200;response.read.return_value=b'{"choices":[{"message":{"content":"[]"}}]}'
        with patch.object(v.http.client,'HTTPConnection',return_value=connection):
            model=v.OpenAICompatVision('http://localhost/v1','qwen3')
            model([{'role':'system','content':v.GROUNDING_SYSTEM}])
            payload=json.loads(connection.request.call_args.kwargs['body'])
            self.assertEqual(payload['response_format']['json_schema']['schema']['properties']['control_box']['maxItems'],4)
            self.assertFalse(payload['chat_template_kwargs']['enable_thinking'])
            model([{'role':'system','content':'describe'}])
            self.assertNotIn('response_format',json.loads(connection.request.call_args.kwargs['body']))

class VisionBenchmarkEndpointTests(unittest.TestCase):
    def test_missing_configuration(self):
        from benchmark.vision_bench import endpoint_config, grounding_bench, heldout_bench
        for fn in (lambda:endpoint_config(None),grounding_bench,heldout_bench):
            with self.assertRaisesRegex(ValueError,'--endpoints'):fn()

    def test_explicit_environment_and_dpapi(self):
        from benchmark.vision_bench import endpoint_config
        import tempfile,json,os
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'endpoints.json'
            row={'name':'fixture','base_url':'http://localhost:8000/v1','model':'fake','id':'fixture'}
            path.write_text(json.dumps([row]),encoding='utf-8')
            with patch.dict(os.environ,{'VISION_TEST_KEY':'fake-secret'}):
                self.assertEqual(endpoint_config(path,key_env='VISION_TEST_KEY'),('http://localhost:8000/v1','fake','fake-secret'))
            with patch('cueglide.hud.secrets_store.SecretsStore.get',return_value='dpapi-test') as get:
                self.assertEqual(endpoint_config(path,key_env=None,secrets_dir=directory)[2],'dpapi-test')
                get.assert_called_with('fixture')
            row['api_key']='must-not-load';path.write_text(json.dumps([row]),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'inline api_key'):endpoint_config(path)

    def test_cli_missing_endpoint_fails_before_capture(self):
        from benchmark.vision_bench import main
        with patch('sys.argv',['vision_bench','--mode','heldout']),patch('sys.stderr'):
            with self.assertRaises(SystemExit) as raised:main()
            self.assertEqual(raised.exception.code,2)

class IsolatedWindowCaptureTests(unittest.TestCase):
    def fake_windows(self, success=True):
        from unittest.mock import MagicMock
        import ctypes
        user,gdi=MagicMock(),MagicMock()
        # HUD covers the whole target in the desktop, but is a different window.
        self.hud_rect=(10,20,110,100)
        self.target_color=bytes([10,20,30,255])
        self.hud_color=bytes([240,1,1,255])
        def rect(hwnd,out):
            out._obj.left,out._obj.top,out._obj.right,out._obj.bottom=(10,20,110,100)
            return 1
        user.GetWindowRect.side_effect=rect;user.IsIconic.return_value=0
        user.GetDC.return_value=1;user.PrintWindow.return_value=int(success)
        gdi.CreateCompatibleDC.return_value=2;gdi.CreateCompatibleBitmap.return_value=3;gdi.SelectObject.return_value=4
        def read(dc,bmp,start,height,buffer,header,usage):
            w=struct.unpack('<i',header.raw[4:8])[0]
            ctypes.memmove(buffer,self.target_color*w*height,w*height*4)
            return height
        gdi.GetDIBits.side_effect=read
        # Any screen copy would observe the overlapping HUD, and must not occur.
        gdi.BitBlt.side_effect=AssertionError('HUD-contaminated desktop copy')
        return user,gdi

    def test_overlap_window_and_roi_ignore_desktop(self):
        user,gdi=self.fake_windows()
        with patch.object(v.C,'WinDLL',side_effect=lambda name,**kw:user if name=='user32' else gdi,create=True):
            pixels,bounds=v._capture_raw(101,method='bitblt')
            self.assertEqual(bounds,self.hud_rect)
            self.assertEqual(pixels,self.target_color*100*80)
            pixels,bounds=v._capture_raw(101,roi=(30,40,50,60),method='bitblt')
            self.assertEqual(bounds,(30,40,50,60))
            self.assertEqual(pixels,self.target_color*20*20)
        self.assertEqual(user.PrintWindow.call_count,2)
        self.assertEqual(user.PrintWindow.call_args.args[2],2)
        gdi.BitBlt.assert_not_called();gdi.StretchBlt.assert_not_called()

    def test_printwindow_failure_never_calls_model_or_desktop(self):
        from unittest.mock import Mock
        for roi in (None,(30,40,50,60)):
            user,gdi=self.fake_windows(False);model=Mock()
            with patch.object(v.C,'WinDLL',side_effect=lambda name,**kw:user if name=='user32' else gdi,create=True):
                with self.assertRaises(v.WindowCaptureUnavailable):v.describe(101,'screen?',model,roi=roi)
            model.assert_not_called();gdi.BitBlt.assert_not_called();gdi.StretchBlt.assert_not_called()
            gdi.DeleteDC.assert_called();gdi.DeleteObject.assert_called();user.ReleaseDC.assert_called()


class BoxSanityTests(unittest.TestCase):
    def test_canvas_wide_box_retry_then_reject(self):
        from unittest.mock import Mock
        model=Mock(return_value='{"text":"drawn button","rect":[100,200,900,300]}')
        with patch.object(v,'capture',return_value=(b'png',(0,0,1280,900))):
            result=v.locate('drawn button',1,model)
        self.assertEqual(result,[]);self.assertEqual(result.reason,'vision_box_implausible')
        self.assertEqual(model.call_count,2)

    def test_tight_retry_and_label_match(self):
        from unittest.mock import Mock
        with patch.object(v,'capture',return_value=(b'png',(0,0,1280,900))):
            model=Mock(side_effect=['{"text":"button","rect":[100,200,900,300]}','{"text":"button","rect":[100,200,260,270]}'])
            self.assertTrue(v.locate('button',1,model)[0]['tight'])
            rows=v.locate('button',1,lambda m:'[{"label":"wrong","rect":[500,200,600,300]},{"label":"button","rect":[100,200,260,270]}]')
            self.assertEqual(rows[0]['rect'],[128,180,333,243])
        self.assertFalse(v.plausible_box([0,0,100,100],(0,0,1280,900),30))

class SmallControlRegressionTests(unittest.TestCase):
    def test_small_control_is_not_rejected_and_names_normalize(self):
        self.assertTrue(v.plausible_box([100,100,113,113],(0,0,1280,900),20))
        with patch.object(v,'capture',return_value=(b'png',(0,0,1280,900))):
            result=v.locate('SEND report',1,lambda messages:'[{"label":"Send  report!","rect":[10,10,20,20]},{"label":"Archive","rect":[50,10,60,20]}]')
            self.assertEqual(len(result),1)
            self.assertTrue(result[0]['tight'])


class AbsentLabelTests(unittest.TestCase):
    def test_absent_contradictory_and_unlabelled_boxes_rejected(self):
        from unittest.mock import Mock
        with patch.object(v,'capture',return_value=(b'png',(0,0,1280,900))):
            for answer in ['[50,200,100,230]','{"absent":true,"text":"","rect":[]}','{"absent":false,"text":"불러오기","rect":[50,200,100,230]}']:
                model=Mock(return_value=answer)
                rows=v.locate('다음 버튼',1,model)
                self.assertEqual(rows,[]);self.assertEqual(rows.reason,'vision_label_absent')
                model.assert_called_once()
            self.assertEqual(len(v.locate('다음 버튼',1,lambda m:'{"absent":false,"text":"다음","rect":[50,200,100,230]}')),1)

class TransportLedgerTests(unittest.TestCase):
    def test_block_and_redaction(self):
        from unittest.mock import Mock
        emit=Mock()
        row=v.transport_record('https://private-host.example/v1','blocked',999,'private-model-name',emit)
        self.assertEqual(set(row),{'epoch_ms','endpoint_kind','policy_decision','bytes_sent','provider'})
        self.assertEqual(row['bytes_sent'],0);self.assertEqual(row['provider'],'unknown')
        self.assertEqual(row['endpoint_kind'],'cloud')
        emit.assert_called_once_with('vision_transport',row)
        self.assertNotIn('private',str(row))
        self.assertEqual(v.transport_record('http://127.0.0.1','allowed')['endpoint_kind'],'loopback')
        synthetic_lan=str(v.ipaddress.IPv4Address(0xC0A80102))
        self.assertEqual(v.transport_record('http://'+synthetic_lan,'allowed')['endpoint_kind'],'lan')

    def test_adapter_records_payload_and_emits_without_images(self):
        import json
        from unittest.mock import MagicMock,Mock
        connection=MagicMock();response=connection.getresponse.return_value
        response.status=200;response.read.return_value=b'{"choices":[{"message":{"content":"[]"}}]}'
        emit=Mock()
        with patch.object(v.http.client,'HTTPConnection',return_value=connection):
            model=v.OpenAICompatVision('http://localhost/v1','qwen3','secret',emit=emit)
            model([{'role':'user','content':'sensitive-image-placeholder'}])
            self.assertEqual(model.last_transport['bytes_sent'],len(connection.request.call_args.kwargs['body']))
            self.assertEqual(len(model.transport_ledger),1)
            self.assertNotIn('secret',json.dumps(model.last_transport))
            self.assertNotIn('sensitive',json.dumps(model.last_transport))
            self.assertEqual(emit.call_args.args[0],'vision_transport')

class PartialTransportTests(unittest.TestCase):
    def test_send_failure_is_not_complete(self):
        from unittest.mock import MagicMock
        connection=MagicMock();connection.request.side_effect=OSError('partial send unknown')
        with patch.object(v.http.client,'HTTPConnection',return_value=connection):
            model=v.OpenAICompatVision('http://localhost/v1','qwen3')
            with self.assertRaises(RuntimeError):model([])
            self.assertFalse(model.last_transport_complete)
            self.assertEqual(len(model.transport_ledger),1)
            self.assertEqual(model.last_transport['policy_decision'],'allowed')


class SeparateEvidenceTests(unittest.TestCase):
    def test_clickable_box_is_independent_of_label(self):
        with patch.object(v,'capture',return_value=(b'png',(0,0,1000,1000))):
            rows=v.locate('Enable alerts',1,lambda m:'{"control_box":[10,20,25,35],"visible_text":"Enable alerts","absent":false}')
            self.assertEqual(rows[0]['rect'],[10,20,25,35])
            self.assertEqual(v.locate('Next',1,lambda m:'{"control_box":[10,20,25,35],"visible_text":"Load","absent":false}'),[])
            self.assertEqual(v.locate('Next',1,lambda m:'{"control_box":[],"visible_text":"","absent":true}'),[])


class RoiBoxGeometryTests(unittest.TestCase):
    def test_same_canvas_button_passes_tight_roi_without_full_capture(self):
        from unittest.mock import Mock
        roi=(100,100,340,200)
        # 200px button occupies 83% of a 240px ROI, but only 15.6% of window.
        model=Mock(return_value='{"control_box":[83,150,917,850],"visible_text":"Canvas action","absent":false}')
        with patch.object(v,'_window_bounds',return_value=(0,0,1280,900)),patch.object(v,'capture',return_value=(b'png',roi)) as capture:
            rows=v.locate('Canvas action',1,model,roi=roi)
        self.assertEqual(rows[0]['rect'],[120,115,320,185])
        model.assert_called_once();capture.assert_called_once()
        self.assertEqual(capture.call_args.kwargs['roi'],roi)

    def test_full_window_size_guard_retained(self):
        from unittest.mock import Mock
        model=Mock(return_value='{"control_box":[0,0,1000,500],"visible_text":"button","absent":false}')
        with patch.object(v,'_window_bounds',return_value=(0,0,1280,900)),patch.object(v,'capture',return_value=(b'png',(100,100,800,300))):
            rows=v.locate('button',1,model,roi=(100,100,800,300))
        self.assertEqual(rows,[]);self.assertEqual(rows.reason,'vision_box_implausible')
        self.assertEqual(model.call_count,2)

    def test_sparse_height_is_not_representative_but_supported_median_applies(self):
        answer='{"control_box":[100,100,250,180],"visible_text":"button","absent":false}'
        with patch.object(v,'capture',return_value=(b'png',(0,0,1280,900))):
            for count in (None,0,1,2):
                self.assertEqual(len(v.locate('button',1,lambda m:answer,median_control_height=20,median_control_height_count=count)),1)
            rows=v.locate('button',1,lambda m:answer,median_control_height=20,median_control_height_count=3)
            self.assertEqual(rows.reason,'vision_box_implausible')

    def test_roi_window_move_and_missing_geometry_fail_closed(self):
        from unittest.mock import Mock
        model=Mock(return_value='{"control_box":[100,100,250,180],"visible_text":"button","absent":false}')
        with patch.object(v,'_window_bounds',side_effect=[(0,0,1280,900),(10,0,1290,900)]),patch.object(v,'capture',return_value=(b'png',(100,100,300,200))):
            self.assertEqual(v.locate('button',1,model,roi=(100,100,300,200)).reason,'vision_window_changed')
        model.reset_mock()
        with patch.object(v,'_window_bounds',side_effect=v.WindowCaptureUnavailable('unavailable')):
            self.assertEqual(v.locate('button',1,model,roi=(100,100,300,200)).reason,'vision_window_unavailable')
        model.assert_not_called()
