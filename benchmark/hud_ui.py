"""Real CLI process HUD E2E receipts; never approves desktop mutations."""
import json, os, shutil, subprocess, tempfile, threading, time
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]

class ProcessServer:
    def __init__(self, tmp):
        import sys, queue
        from urllib.parse import urlsplit
        env = dict(os.environ)
        for key in ('CUEGLIDE_BASE_URL','CUEGLIDE_MODEL','CUEGLIDE_API_KEY','DOKKAEBI_ALLOW_CLAUDE_CLI','DOKKAEBI_GEMINI_KEY'):
            env.pop(key, None)
        env.update(LOCALAPPDATA=tmp, PROGRAMDATA=tmp, PYTHONIOENCODING='utf-8')
        self.process = subprocess.Popen([sys.executable,'-m','cueglide.hud','--no-window'],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        q=queue.Queue()
        threading.Thread(target=lambda:q.put(self.process.stdout.readline()),daemon=True).start()
        self.errors=[]
        threading.Thread(target=lambda:self.errors.extend(self.process.stderr.readlines()),daemon=True).start()
        try:self.url=q.get(timeout=25).strip()
        except queue.Empty:self.close();raise RuntimeError('CLI startup timed out')
        if not self.url.startswith('http://127.0.0.1:'):self.close();raise RuntimeError('CLI did not emit local URL')
        u=urlsplit(self.url);self.origin=u.scheme+'://'+u.netloc
        self.token=u.query.split('t=',1)[1]
    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)


def run():
    from playwright.sync_api import sync_playwright
    ns=str(time.time_ns()); out=ROOT/'.lab/receipts'; out.mkdir(parents=True,exist_ok=True)
    report={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'cases':[],
      'scope':'Real python -m cueglide.hud --no-window subprocess; real agent, registry and HTTP/SSE; read-only list_windows; speech recognition fake.'}
    servers=[]
    with tempfile.TemporaryDirectory(prefix='hud-ui-') as tmp, patch.dict(os.environ,{'LOCALAPPDATA':tmp}), sync_playwright() as pw:
      policy_dir=Path(tmp)/'Dokkaebi';policy_dir.mkdir()
      (policy_dir/'policy.json').write_text(json.dumps({'allowed_model_hosts':['none'],'audit':False}),encoding='utf-8')
      def start():
        server=ProcessServer(tmp);servers.append(server);return server
      s=start()
      try:
        browser=pw.chromium.launch(channel='msedge',headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
      except Exception as e:
        for srv in servers:srv.close()
        raise RuntimeError('BROWSER_UNAVAILABLE: '+str(e)) from e
      try:
        context=browser.new_context(viewport={'width':1440,'height':900}); page=context.new_page(); page.set_default_timeout(4500)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.add_init_script("window.SpeechRecognition=class{start(){this.onstart?.()} abort(){this.onend?.()} stop(){this.onend?.()}}")
        def api(path,data=None):
          return page.evaluate('''async ([path,data])=>{let r=await fetch(path+'?t='+new URLSearchParams(location.search).get('t'),{method:data===null?'GET':'POST',headers:{'Content-Type':'application/json'},body:data===null?undefined:JSON.stringify(data)});return {status:r.status,data:await r.json()}}''',[path,data])
        def check(name,fn):
          before=len(errors)
          try:
            fn(); assert len(errors)==before, 'console/page errors: '+str(errors[before:]); result=dict(passed=True,reason='ok')
          except Exception as e:result=dict(passed=False,reason=str(e)[:900])
          report['cases'].append(dict(name=name,console_errors=errors[before:],**result))
        def require(value,reason):
          if not value:raise AssertionError(reason)
        def tour():
          page.goto(s.url);page.locator('.dokkaebi-tour').wait_for();page.locator('.dokkaebi-tour button').first.click()
          page.wait_for_function('!document.querySelector(".dokkaebi-tour")');page.wait_for_timeout(300)
          require(api('/api/settings')['data']['tourDone'],'tourDone not saved');page.reload();page.wait_for_timeout(500)
          require(page.locator('.dokkaebi-tour').count()==0,'tour repeated on reload')

        check('tour_first_visit_reload',tour)
        def settings():
          page.locator('#settings').click();page.locator('#assistantName').fill('QA도깨비');page.locator('#saveSettings').click();page.wait_for_timeout(200)
          require(api('/api/settings')['data']['assistantName']=='QA도깨비','name not persisted')
          require(page.locator('.brand strong').inner_text()=='QA도깨비','brand mismatch')
          for lang in ['ko','en','ja','zh']:
            page.locator('[data-lang='+lang+']').click();page.wait_for_timeout(150)
            missing=page.evaluate('''()=>[...document.querySelectorAll('[data-i18n]')].filter(e=>{let k=e.dataset.i18n;return DokkaebiI18n.t(k)===k}).map(e=>e.dataset.i18n)''')
            require(not missing,str(missing))
          page.locator('[data-lang=ko]').click();page.locator('#closePrefs').click()
        check('settings_name_languages',settings)
        def restart():
          nonlocal s
          page.goto('about:blank');old_port=s.origin;s.close();s=start();page.goto(s.url)
          page.wait_for_function('typeof userSettings !== "undefined" && userSettings.assistantName === "QA도깨비"')
          require(api('/api/settings')['data']['tourDone'],'tour lost after restart')
          require(page.locator('.dokkaebi-tour').count()==0,'tour repeated after restart')
          report['restart']={'new_port':s.origin!=old_port,'previous_exited':servers[-2].process.poll() is not None}
        check('real_process_restart_settings_tour',restart)
        def subscriptions():
          page.locator('#settings').click()
          for id,provider in [('claudeSubscription','claude'),('codexSubscription','codex')]:
            page.once('dialog',lambda d:d.accept());page.locator('#'+id).check()
            page.wait_for_function('(id)=>!document.getElementById(id).disabled',arg=id)
            require(api('/api/settings')['data']['subscriptions'][provider],provider+' not saved')
          page.locator('#closePrefs').click();page.locator('#modelPicker summary').click()
          page.wait_for_function('document.querySelector("[data-model=codex-local]")')
          for id in ['claude-opus','claude-sonnet','codex-local']: require(page.locator('[data-model='+id+']').count()==1,id+' missing')
          page.keyboard.press('Escape');page.locator('#settings').click()
          for id in ['claudeSubscription','codexSubscription']:
            page.locator('#'+id).uncheck();page.wait_for_function('(id)=>!document.getElementById(id).disabled',arg=id)
          page.locator('#closePrefs').click();page.locator('#modelPicker summary').click();page.wait_for_timeout(200)
          require(all(page.locator('[data-model='+id+']').count()==0 for id in ['claude-opus','claude-sonnet','codex-local']),'subscription remains');page.keyboard.press('Escape')
        check('subscription_visibility_real_registry',subscriptions)
        def input_modes():
          initial=api('/api/state')['data']
          require(not initial.get('model') or '미설정' in str(initial.get('model')), 'Real agent unexpectedly has a model: '+str(initial.get('model')))
          report['local_rule_model']=initial.get('model')
          if page.locator('#prefs').evaluate('(e)=>e.open'):page.locator('#closePrefs').click()
          page.locator('#input').fill('열린 창 알려줘');page.locator('#input').press('Shift+Enter');require('\n' in page.locator('#input').input_value(),'newline missing');page.locator('#input').press('Enter');page.wait_for_function('document.querySelectorAll("#history article.assistant").length > 0 && state === "idle"'); require(any(h.get('role')=='assistant' for h in api('/api/state')['data']['history']), 'no real assistant reply'); require(page.locator('#activity .event').count()>0,'list_windows not observed')
          for mode in ['auto','ask']:
            page.locator('[data-mode='+mode+']').click();page.wait_for_timeout(100);require(api('/api/state')['data']['mode']==mode,'mode mismatch')
          page.locator('#depthPicker summary').click();page.locator('#depthMenu button').last.click();page.wait_for_timeout(100);require(api('/api/settings')['data']['depth']=='deep','depth mismatch')
        check('input_real_local_rule_modes_depth',input_modes)
        def approval():
          page.locator('#input').fill('크롬 열어줘');page.locator('#input').press('Enter')
          page.locator('#approval').wait_for(state='visible');require(bool(page.locator('#approvalTimer').inner_text()),'timer absent')
          for id in ['approvalDeny','approvalAllow','approvalDeny']:
            page.keyboard.press('Tab');require(page.evaluate('document.activeElement.id')==id,'focus trap '+id)
          pending=api('/api/state')['data'].get('pending_approval');require(bool(pending),'no server pending approval')
          page.evaluate('streamConnection.close();connectEvents()');page.wait_for_timeout(500)
          require(page.locator('#approval').is_visible(),'approval not restored')
          page.keyboard.press('Escape');page.locator('#approval').wait_for(state='hidden')
          page.wait_for_function('state === "idle"')
          page.locator('#input').fill('크롬 열어줘');page.locator('#input').press('Enter');page.locator('#approval').wait_for(state='visible')
          page.keyboard.press('Tab');require(page.evaluate('document.activeElement.id')=='approvalDeny','deny focus')
          page.keyboard.press('Enter');page.locator('#approval').wait_for(state='hidden')
          require(page.evaluate('document.activeElement.id')=='input','approval focus not restored')
        check('approval_real_sse_reconnect_escape_enter_deny',approval)
        def activity_args():
          page.evaluate("event('tool',{id:'qa-args',name:'find',label:'QA args',phase:'done',args:{query:'QA_ARG_SENTINEL'},detail:'QA fixture'})")
          require('QA_ARG_SENTINEL' in page.locator('#activity').inner_text(),'ACTIVITY args not rendered (UI tool event fixture)')
        check('activity_args_rendering',activity_args)
        def voice():
          page.wait_for_function('state === "idle"');page.keyboard.press('Escape')
          page.once('dialog',lambda d:d.accept());page.locator('#mic').click();page.locator('#voiceMode').wait_for(state='visible');page.keyboard.press('Escape');page.locator('#voiceMode').wait_for(state='hidden')
        check('voice_fake_speech_escape',voice)
        check('region_button_clear_api',lambda: (require(page.locator('#selectRegion').is_visible(),'button hidden'),require(api('/api/region/clear',{})['status']==200,'clear failed')))
        for lang in ['ko','en','ja','zh']:
          def guide(lang=lang):
            tab=context.new_page();tab.on('pageerror',lambda e:errors.append(str(e)));tab.on('console',lambda m:errors.append(m.text) if m.type=='error' else None);r=tab.goto(s.origin+'/docs/guide/'+lang+'?t='+s.token)
            try:require(r.status==200,'guide HTTP');require(tab.locator('link[href="/static/hud.css"]').count()==1,'theme missing');require(tab.locator('body').evaluate('(e)=>getComputedStyle(e).getPropertyValue("--hud-bg").trim()')!='','theme not applied')
            finally:tab.close()
          check('guide_'+lang,guide)
        def model_picker():
          api('/api/settings',{'subscriptions':{'claude':True,'codex':True}})
          page.locator('#modelPicker summary').click();page.wait_for_timeout(300)
          rows=api('/api/models')['data']['models']
          for row in rows:
            if not row['available']:
              require(page.locator('[data-model="'+row['id']+'"]').is_disabled(),'unavailable model enabled')
              require(bool(row.get('reason')),'unavailable reason empty')
          available=[r for r in rows if r['available']]
          require(bool(available),'No available real registry model; selection cannot be verified')
          page.locator('[data-model="'+available[0]['id']+'"]').click();page.wait_for_timeout(300)
          labels=[page.locator(i).inner_text() for i in ['#selectedModel','#headerModel','#model']]
          require(len(set(labels))==1 and bool(labels[0]),'labels out of sync: '+str(labels))
          # Do not send any chat after selecting a real model.
          api('/api/settings',{'subscriptions':{'claude':False,'codex':False}})
        check('model_selection_real_registry_sync',model_picker)
        page.goto(s.url);page.wait_for_timeout(500);capture=out/('hud-ui-'+ns+'.png');page.screenshot(path=str(capture));report['capture']=str(capture)
        golden=ROOT/'.lab/golden-hud-v2.local.png'
        if golden.exists():dest=out/('hud-ui-'+ns+'-golden.png');shutil.copy2(golden,dest);report['golden']=str(dest)
        from PIL import Image, ImageChops
        current=Image.open(capture).convert('RGB');baseline=Image.open(golden).convert('RGB')
        report['pixel_diff']={'current_size':list(current.size),'golden_size':list(baseline.size),'threshold':16,'regions':{}}
        if baseline.size != current.size:
          report['pixel_diff']['normalization']='golden resized to current viewport for report only'
          baseline=baseline.resize(current.size)
        for name,rect in {'header':(0,0,1440,100),'transcript':(0,100,380,700),'core':(380,100,1030,700),'right':(1030,100,1440,700),'composer':(0,700,1440,900)}.items():
          diff=ImageChops.difference(current.crop(rect),baseline.crop(rect))
          pixels=list(diff.get_flattened_data()) if hasattr(diff,"get_flattened_data") else list(diff.getdata());report['pixel_diff']['regions'][name]=round(100*sum(max(px)>16 for px in pixels)/len(pixels),3)
        report['limitations']=['No actual mouse/keyboard desktop input. list_windows observes desktop read-only.', 'Approval Enter activates DENY to prevent launching a real app.', 'SpeechRecognition is fake; fake media flags used.', 'ACTIVITY args uses a browser tool-event fixture, not backend tool execution.', 'Pixel changes include animation/time/state and are informational, not visual pass criteria.']
        report['console_errors']=errors
      finally:
        browser.close()
        for srv in servers:srv.close()
    report['passed']=all(c['passed'] for c in report['cases']);receipt=out/('hud-ui-'+ns+'.json');receipt.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(receipt);return report

if __name__=='__main__':
    raise SystemExit(0 if run()['passed'] else 1)
