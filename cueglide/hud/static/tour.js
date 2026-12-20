/* Host checks settings before calling start(lang,t). mountSettings(lang,t) adds replay. */
(() => {
  'use strict';
  const key='dokkaebi.tour.v2.complete';
  const steps=[['#orb','core'],['#composer','command'],['#mode','mode'],['#context','context'],['.system','telemetry']];
  const fallback={core:'The core shows the assistant state.',command:'Enter sends. Shift+Enter adds a line. Esc stops.',mode:'Ask requests approval. Auto still asks for risky actions.',context:'Check the window and target before saying “click there”.',telemetry:'Check CPU, memory, model and latency. Missing values are not zero.',next:'Next',skip:'Skip',done:'Done',replay:'Show introduction',progress:'Introduction'};
  let close=null;
  function start(lang,t){
    if(close)close(false);
    const tr=k=>{const v=typeof t==='function'?t('tour.'+k):null;return v&&v!=='tour.'+k?v:fallback[k];};
    const previous=document.activeElement, root=document.createElement('div');root.lang=lang||'en';
    root.className='dokkaebi-tour';root.style.cssText='position:fixed;inset:0;z-index:2147483000';
    const light=document.createElement('div');light.style.cssText='position:fixed;pointer-events:none;border:2px solid var(--tour-cyan);box-shadow:0 0 18px var(--tour-blue),0 0 0 9999px color-mix(in srgb,var(--tour-bg) 88%,transparent)';
    const card=document.createElement('section');card.setAttribute('role','dialog');card.setAttribute('aria-modal','true');card.setAttribute('aria-labelledby','dk-tour-heading');
    card.style.cssText='position:fixed;box-sizing:border-box;width:min(360px,calc(100vw - 24px));max-height:calc(100vh - 24px);overflow:auto;background:var(--tour-bg);color:var(--hud-text,#CFE3FF);padding:22px;border:1px solid var(--tour-blue);border-radius:0;box-shadow:0 0 24px color-mix(in srgb,var(--tour-blue) 35%,transparent);font:16px/1.6 var(--hud-sans,Pretendard,"Malgun Gothic","Segoe UI",sans-serif)';
    const heading=document.createElement('h2');heading.id='dk-tour-heading';heading.style.cssText='font:14px/1.6 var(--hud-mono,"Cascadia Mono",Consolas,monospace);text-transform:uppercase;letter-spacing:2px;color:var(--tour-cyan);padding:8px';
    const body=document.createElement('p'), skip=document.createElement('button'), next=document.createElement('button');
    for(const b of [skip,next]){b.type='button';b.style.cssText='padding:9px 16px;margin:4px;background:var(--tour-blue);color:white;border:1px solid var(--tour-cyan);border-radius:0;font:inherit';}
    skip.textContent=tr('skip');card.append(heading,body,skip,next);const style=document.createElement('style');style.textContent=`.dokkaebi-tour{--tour-bg:var(--hud-bg,#030814);--tour-blue:var(--hud-blue,#2F7BFF);--tour-cyan:var(--hud-cyan,#38D6FF)}.dokkaebi-tour section:before,.dokkaebi-tour section:after{content:"";position:absolute;width:18px;height:18px;pointer-events:none;border:3px solid var(--tour-cyan)}.dokkaebi-tour section:before{left:0;top:0;border-right:0;border-bottom:0}.dokkaebi-tour section:after{right:0;bottom:0;border-left:0;border-top:0}.dokkaebi-tour button:focus-visible{outline:3px solid var(--tour-cyan);outline-offset:3px}.dokkaebi-tour button:hover{filter:brightness(1.2)}`;root.append(style,light,card);document.body.append(root);let index=0;
    function place(){const r=document.querySelector(steps[index][0])?.getBoundingClientRect();light.hidden=!r||!r.width||!r.height;if(!light.hidden)Object.assign(light.style,{left:r.left-6+'px',top:r.top-6+'px',width:r.width+12+'px',height:r.height+12+'px'});const h=card.offsetHeight,w=card.offsetWidth;Object.assign(card.style,{left:Math.max(12,Math.min(innerWidth-w-12,r?r.left:12))+'px',top:Math.max(12,Math.min(innerHeight-h-12,r?r.bottom+16:12))+'px'});}
    function show(){heading.textContent=tr('progress')+' · '+(index+1)+' / 5';body.textContent=tr(steps[index][1]);next.textContent=tr(index===4?'done':'next');place();next.focus();}
    function end(remember=true){if(remember)try{localStorage.setItem(key,'yes');}catch{}root.remove();document.removeEventListener('keydown',keys,true);window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);close=null;if(previous?.isConnected)previous.focus();if(remember)window.dispatchEvent(new CustomEvent("dokkaebi:tourcomplete",{detail:{version:2}}));}
    function keys(e){e.stopImmediatePropagation();if(e.key==='Escape'){e.preventDefault();end();}else if(e.key==='Tab'){e.preventDefault();(document.activeElement===next?skip:next).focus();}}
    skip.onclick=()=>end();next.onclick=()=>{if(index===4)end();else{index++;show();}};close=end;document.addEventListener('keydown',keys,true);window.addEventListener('resize',place);window.addEventListener('scroll',place,true);show();
  }
  function mountSettings(lang,t){const prefs=document.querySelector('#prefs');if(!prefs)return;let b=document.querySelector('#dokkaebi-tour-replay');if(!b){b=document.createElement('button');b.id='dokkaebi-tour-replay';b.type='button';prefs.append(b);}const v=typeof t==='function'?t('tour.replay'):null;b.textContent=v&&v!=='tour.replay'?v:fallback.replay;b.onclick=()=>{prefs.close();start(lang,t);};}
  window.DokkaebiTour={start,mountSettings};
})();



