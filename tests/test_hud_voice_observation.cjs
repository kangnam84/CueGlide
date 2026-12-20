const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../cueglide/hud/static/hud.js'),'utf8');
function setup(search=''){
 const nodes={input:{value:''},voiceTranscript:{textContent:''}},calls=[],events=[];
 const c={window:{DokkaebiI18n:{lang:'ko'},dispatchEvent:e=>events.push(e)},location:{search},URLSearchParams,CustomEvent:class{constructor(type,init){this.type=type;this.detail=init.detail}},Date,$:id=>nodes[id],cancelled:false,recognition:{stop(){}},stopMeter(){},event(type,data){c.state=data.status},state:'idle',approval:null,userSettings:{autoVoiceSend:true,depth:'balanced'},api:async(...args)=>{calls.push(args);return {ok:true}},notice(){},t:k=>k,demo:false};
 vm.createContext(c);
 for(const name of ['send','voiceObservation','handleDictationResult','installVoiceTestSeam'])vm.runInContext(source.match(new RegExp('^(?:async )?function '+name+'\\(.*$','m'))[0],c);
 c.installVoiceTestSeam();return {c,nodes,calls,events};
}
test('test seam requires explicit flag; final events contain metadata only',async()=>{
 assert.equal(setup().c.window.__dokkaebiVoiceTest,undefined);
 assert.equal(setup('?voiceTest=0').c.window.__dokkaebiVoiceTest,undefined);
 const {c,calls,events}=setup('?voiceTest=1');
 await c.window.__dokkaebiVoiceTest.injectResult('private dictation',false);
 assert.equal(c.window.__dokkaebiVoiceLedger,undefined);
 await c.window.__dokkaebiVoiceTest.injectResult('private dictation');
 assert.equal(calls.length,1);
 assert.deepEqual(Array.from(c.window.__dokkaebiVoiceLedger,x=>x.type),['dictation_final','auto_send']);
 for(const x of c.window.__dokkaebiVoiceLedger){assert.deepEqual(Object.keys(x),['type','length','ts']);assert.equal(x.length,17);assert.ok(x.ts>0);}
 assert.ok(!JSON.stringify(events).includes('private dictation'));
 for(let i=0;i<110;i++)c.voiceObservation('dictation_final',1);
 assert.equal(c.window.__dokkaebiVoiceLedger.length,100);
});
test('auto send off, busy, rejection, and cancelled paths never claim a submission',async()=>{
 for(const mode of ['off','busy','rejected','failed']){
  const {c,calls}=setup('?voiceTest=1');
  if(mode==='off')c.userSettings.autoVoiceSend=false;
  if(mode==='busy')c.approval={id:'pending'};
  if(mode==='rejected')c.api=async()=>({ok:false});
  if(mode==='failed')c.api=async()=>{throw Error('offline')};
  await c.window.__dokkaebiVoiceTest.injectResult('example');
  assert.deepEqual(Array.from(c.window.__dokkaebiVoiceLedger,x=>x.type),['dictation_final']);
  if(mode==='off'||mode==='busy')assert.equal(calls.length,0);
 }
 const {c}=setup();c.cancelled=true;c.handleDictationResult({results:[]});assert.equal(c.window.__dokkaebiVoiceLedger,undefined);
});
test('auto_send occurs only after successful API completion; manual send is not auto_send',async()=>{
 const {c,nodes}=setup('?voiceTest=1');let resolve;c.api=()=>new Promise(r=>resolve=r);
 const pending=c.window.__dokkaebiVoiceTest.injectResult('example');
 assert.equal(c.window.__dokkaebiVoiceLedger.length,1);
 resolve({ok:true});await pending;assert.equal(c.window.__dokkaebiVoiceLedger[1].type,'auto_send');
 c.api=async()=>({ok:true});nodes.input.value='manual';await c.send();assert.equal(c.window.__dokkaebiVoiceLedger.length,2);
 assert.ok(source.includes('recognition.onresult=e=>{if(cancelled)return;return handleDictationResult(e)}'));
});
