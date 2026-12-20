const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../cueglide/hud/static/hud.js'),'utf8');
test('vision picker filters capabilities, preserves labels, and saves independently',async()=>{
 const select={options:[],replaceChildren(){this.options=[]},append(o){this.options.push(o)},value:'auto'},feedback={},calls=[];
 const c={document:{createElement:()=>({})},$:id=>id==='visionModel'?select:feedback,t:k=>k,userSettings:{vision_model:'auto'},api:async(p,d)=>{calls.push({p,d});return {ok:true}}};vm.createContext(c);
 for(const name of ['renderVisionModels','changeVisionModel'])vm.runInContext(source.match(new RegExp('^(?:async )?function '+name+'\\(.*$','m'))[0],c);
 c.renderVisionModels([{id:'chat',vision:false},{id:'vision',vision:true,label:'Vision Latest'},{id:'off',vision:true,enabled:false},{id:'cloud',vision:true,available:false,reason:'key required'}]);
 assert.deepEqual(Array.from(select.options,o=>o.value),['auto','vision','cloud']);assert.equal(select.options[1].textContent,'Vision Latest');assert.equal(select.options[2].disabled,true);
 select.value='vision';await c.changeVisionModel();assert.equal(calls[0].p,'/api/settings');assert.equal(JSON.stringify(calls[0].d),'{"vision_model":"vision"}');assert.equal(c.userSettings.vision_model,'vision');
 c.api=async()=>{throw Error('rejected')};select.value='auto';await c.changeVisionModel();assert.equal(select.value,'vision');
 c.userSettings.vision_model='removed';c.renderVisionModels([]);assert.equal(select.value,'removed');assert.equal(select.options[1].disabled,true);
});
