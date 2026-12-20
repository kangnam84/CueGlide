/* 도깨비 코어 (Dokkaebi Core) — WebGL1 plasma orb, no dependencies.
 *
 *   DokkaebiCore.mount(canvasOrContainer)
 *   DokkaebiCore.setState('idle'|'listening'|'thinking'|'acting'|'waiting')
 *   DokkaebiCore.setLevel(0..1)   // microphone level while listening
 *   DokkaebiCore.destroy()
 *
 * One fragment shader draws everything: a noise-displaced sphere with
 * domain-warped internal plasma, fresnel rim, in-shader bloom halo, three
 * rotating gauge rings (ticks, partial arcs, dotted) and drifting motes.
 * State changes ease parameters (never jump). Hidden tab = no frames.
 * prefers-reduced-motion = one static frame per change. No WebGL = Canvas2D.
 */
(function () {
  'use strict';

  var STATES = {
    //          amp    flow  ring  pulse warm  glow  breath spin
    idle:      [0.030, 0.35, 0.10, 0.0,  0.0,  0.85, 1.0,   0.10],
    listening: [0.060, 0.60, 0.20, 0.0,  0.0,  1.00, 0.4,   0.18],
    thinking:  [0.045, 1.60, 1.10, 0.0,  0.0,  1.05, 0.3,   0.55],
    acting:    [0.050, 0.90, 0.45, 1.0,  0.0,  1.15, 0.3,   0.25],
    waiting:   [0.035, 0.30, 0.08, 0.0,  1.0,  0.95, 0.7,   0.06]
  };
  var KEYS = ['amp', 'flow', 'ring', 'pulse', 'warm', 'glow', 'breath', 'spin'];

  var VERT = 'attribute vec2 aPos;void main(){gl_Position=vec4(aPos,0.0,1.0);}';

  var FRAG = [
    '#ifdef GL_FRAGMENT_PRECISION_HIGH',
    'precision highp float;',
    '#else',
    'precision mediump float;',
    '#endif',
    'uniform vec2 uRes;uniform float uTime,uFlowT,uRingT,uSpinT,uAmp,uPulse,uWarm,uGlow,uBreath,uLevel;',
    // Ashima / Stefan Gustavson 3D simplex noise (MIT)
    'vec3 m289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}',
    'vec4 m289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}',
    'vec4 perm(vec4 x){return m289(((x*34.0)+1.0)*x);}',
    'vec4 tis(vec4 r){return 1.79284291400159-0.85373472095314*r;}',
    'float snoise(vec3 v){',
    ' const vec2 C=vec2(1.0/6.0,1.0/3.0);const vec4 D=vec4(0.0,0.5,1.0,2.0);',
    ' vec3 i=floor(v+dot(v,C.yyy));vec3 x0=v-i+dot(i,C.xxx);',
    ' vec3 g=step(x0.yzx,x0.xyz);vec3 l=1.0-g;vec3 i1=min(g.xyz,l.zxy);vec3 i2=max(g.xyz,l.zxy);',
    ' vec3 x1=x0-i1+C.xxx;vec3 x2=x0-i2+C.yyy;vec3 x3=x0-D.yyy;i=m289(i);',
    ' vec4 p=perm(perm(perm(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));',
    ' float n_=0.142857142857;vec3 ns=n_*D.wyz-D.xzx;vec4 j=p-49.0*floor(p*ns.z*ns.z);',
    ' vec4 x_=floor(j*ns.z);vec4 y_=floor(j-7.0*x_);vec4 x=x_*ns.x+ns.yyyy;vec4 y=y_*ns.x+ns.yyyy;vec4 h=1.0-abs(x)-abs(y);',
    ' vec4 b0=vec4(x.xy,y.xy);vec4 b1=vec4(x.zw,y.zw);vec4 s0=floor(b0)*2.0+1.0;vec4 s1=floor(b1)*2.0+1.0;vec4 sh=-step(h,vec4(0.0));',
    ' vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;',
    ' vec3 p0=vec3(a0.xy,h.x);vec3 p1=vec3(a0.zw,h.y);vec3 p2=vec3(a1.xy,h.z);vec3 p3=vec3(a1.zw,h.w);',
    ' vec4 nm=tis(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));p0*=nm.x;p1*=nm.y;p2*=nm.z;p3*=nm.w;',
    ' vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);m=m*m;',
    ' return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));}',
    'float fbm(vec3 p){float s=0.0,a=0.5;for(int i=0;i<3;i++){s+=a*snoise(p);p=p*2.03+vec3(1.7,9.2,3.1);a*=0.5;}return s;}',
    'float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}',
    'const float TAU=6.2831853;',
    'const vec3 DEEP=vec3(0.020,0.055,0.200);const vec3 BLUE=vec3(0.184,0.482,1.0);',
    'const vec3 CYAN=vec3(0.220,0.839,1.0);const vec3 AMBER=vec3(1.0,0.710,0.278);',
    // thin line with pixel-width antialiasing
    'float line(float d,float w,float px){return 1.0-smoothstep(w,w+px*1.5,abs(d));}',
    'void main(){',
    ' float S=0.5*min(uRes.x,uRes.y);vec2 p=(gl_FragCoord.xy-0.5*uRes)/S;float px=1.0/S;',
    ' float r=length(p);float a=atan(p.y,p.x);',
    ' vec3 rim=mix(CYAN,AMBER,uWarm);vec3 halo=mix(mix(BLUE,CYAN,0.35),AMBER,uWarm);',
    ' float R0=0.46*(1.0+0.022*sin(uTime*1.25)*uBreath+0.05*uLevel);',
    ' vec2 ca=vec2(cos(a),sin(a));',
    ' float d=0.65*snoise(vec3(ca*1.3,uFlowT*0.30))+0.35*snoise(vec3(ca*3.1,uFlowT*0.55+7.0));',
    ' float R=R0*(1.0+uAmp*d);',
    ' vec3 col=vec3(0.0);float alpha=0.0;',
    // ---- sphere body
    ' if(r<R+2.0*px){',
    '  float Rz=mix(R0,R,smoothstep(0.35,0.95,r/R0));float rr=min(r,Rz*0.9999);float z=sqrt(Rz*Rz-rr*rr);vec3 n=normalize(vec3(p,z));',
    '  float depth=z/Rz;float fres=pow(1.0-n.z,2.2);',
    '  float cs=cos(uSpinT),sn=sin(uSpinT);vec3 q=vec3(p.x*cs-z*sn,p.y,p.x*sn+z*cs)*(1.35/R0*0.46);',
    '  vec3 w=vec3(fbm(q+vec3(0.0,0.0,uFlowT*0.25)),fbm(q+vec3(5.2,1.3,-uFlowT*0.22)),0.0);',
    '  float v=fbm(q*1.2+1.6*w+vec3(0.0,uFlowT*0.18,0.0));',
    '  float I=smoothstep(-0.30,0.70,v);',
    '  float vein=pow(1.0-abs(snoise(q*1.6+1.8*w+vec3(uFlowT*0.15))),14.0)*smoothstep(0.15,0.8,I);',
    '  vec3 L=normalize(vec3(-0.45,0.55,0.75));float shade=0.55+0.45*max(dot(n,L),0.0);',
    '  vec3 body=mix(DEEP,BLUE*0.85,I*0.85)*shade;',
    '  body+=mix(BLUE,CYAN,0.55)*0.55*exp(-(rr*rr)/(Rz*Rz)*2.6)*(0.55+0.6*I);',
    '  body*=0.5+0.7*pow(depth,0.7);',
    '  body+=mix(CYAN,vec3(0.85,0.98,1.0),0.35)*vein*(0.45+0.55*depth)*(0.6+0.6*uGlow);',
    '  float coreL=pow(depth,6.0)*(0.22+0.28*I)*(1.0+0.7*uPulse*(0.5+0.5*sin(uTime*7.0)));',
    '  body+=vec3(0.62,0.92,1.0)*coreL;',
    '  float spec=pow(max(dot(reflect(-L,n),vec3(0.0,0.0,1.0)),0.0),48.0);',
    '  body+=vec3(0.75,0.95,1.0)*spec*0.22;',
    '  vec3 rimB=mix(mix(rim,vec3(0.45,0.72,1.0),0.45),rim,uWarm);body+=rimB*fres*(1.15+0.8*uWarm+0.6*uLevel);',
    '  body=1.0-exp(-body*1.25);float Y=dot(body,vec3(0.2126,0.7152,0.0722));body=max(mix(vec3(Y),body,1.3),0.0);',
    '  float m=1.0-smoothstep(R-1.5*px,R+0.5*px,r);col=body*m;alpha=m;',
    ' }',
    // ---- outer bloom (in-shader approximation, additive)
    ' float e=max(r-R,0.0);',
    ' float g=(0.55*exp(-e*14.0)+0.22*exp(-e*4.5))*uGlow*(1.0+0.6*uLevel);',
    ' col+=halo*g*(1.0-alpha);',
    // ---- acting: expanding cyan shock rings
    ' for(int k=0;k<2;k++){float ph=fract(uTime*0.75+float(k)*0.5);float pr=R+0.04+ph*0.5;',
    '  col+=CYAN*line(r-pr,0.004,px)*(1.0-ph)*(1.0-ph)*uPulse*0.9;',
    '  col+=CYAN*exp(-abs(r-pr)*40.0)*(1.0-ph)*uPulse*0.12;}',
    // ---- gauge rings
    ' float a1=fract((a+uRingT*0.35)/TAU);float a2=fract((a-uRingT*0.22)/TAU);float a3=fract((a+uRingT*0.12)/TAU);',
    ' vec3 rc=mix(mix(BLUE,CYAN,0.5),AMBER,uWarm*0.85);',
    // ring 1: hairline + ticks (major every 6)
    ' float r1=0.62;float base1=line(r-r1,0.0015,px)*0.30;',
    ' float tk=fract(a1*120.0);float tick=line(tk-0.5,0.06,0.03)*step(r1,r)*(1.0-step(r1+0.020,r));',
    ' float maj=step(fract(a1*20.0),0.05)*step(r1,r)*(1.0-step(r1+0.038,r));',
    ' float fade1=0.55+0.45*sin(a1*TAU+uTime*0.6);',
    ' col+=rc*(base1+tick*0.40*fade1+maj*0.70);',
    // ring 2: three partial arcs, brighter heads
    ' float r2=0.72;float seg=fract(a2*3.0);float arc=smoothstep(0.0,0.02,seg)*(1.0-smoothstep(0.26,0.28,seg));',
    ' float head=smoothstep(0.18,0.27,seg)*arc;',
    ' col+=mix(rc,CYAN,0.6)*line(r-r2,0.0022,px)*(arc*0.55+head*0.6);',
    ' col+=rc*line(r-r2,0.0008,px)*0.10;',
    // ring 3: dotted, half-visible sweep
    ' float r3=0.84;float dots=line(fract(a3*180.0)-0.5,0.12,0.06);',
    ' float sweep=smoothstep(0.0,0.5,sin(a3*TAU)*0.5+0.5);',
    ' col+=rc*line(r-r3,0.0025,px)*dots*sweep*0.45;',
    // ---- motes in polar cells
    ' float band=(r-0.50)/0.46;',
    ' if(band>0.0&&band<1.0){',
    '  float cells=56.0;float rb=floor(band*7.0);float ang=fract(a/TAU+uTime*0.006*(1.0+rb*0.25)+hash(vec2(rb,1.0)));',
    '  float ci=floor(ang*cells);vec2 id=vec2(ci,rb);float h=hash(id);',
    '  if(h>0.55){float ca2=(ci+0.2+0.6*hash(id+3.1))/cells;float cr=0.50+(rb+0.2+0.6*hash(id+7.7))/7.0*0.46;',
    '   float ang2=(ca2-uTime*0.006*(1.0+rb*0.25)-hash(vec2(rb,1.0)))*TAU;vec2 c=cr*vec2(cos(ang2),sin(ang2));',
    '   float tw=0.5+0.5*sin(uTime*(1.0+2.0*h)+h*40.0);float dd=length(p-c);',
    '   col+=mix(CYAN,vec3(1.0),0.3)*exp(-dd*dd/(px*px*2.2))*tw*0.55*(1.0-smoothstep(0.85,1.0,band));}',
    ' }',
    ' gl_FragColor=vec4(col,alpha);',
    '}'
  ].join('\n');

  var inst = null;

  function prefersReduced() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function Core(target) {
    this.ownCanvas = false;
    if (target && target.tagName === 'CANVAS') {
      this.canvas = target;
    } else {
      var c = document.createElement('canvas');
      c.className = 'dk-core';
      c.setAttribute('aria-hidden', 'true');
      c.style.cssText = 'display:block;width:100%;height:100%;pointer-events:none';
      (target || document.body).appendChild(c);
      this.canvas = c;
      this.ownCanvas = true;
    }
    this.state = 'idle';
    this.level = 0;
    this.levelS = 0;
    this.p = {};
    var s = STATES.idle;
    for (var i = 0; i < KEYS.length; i++) this.p[KEYS[i]] = s[i];
    this.t = 0; this.flowT = 0; this.ringT = 0; this.spinT = 0;
    this.last = 0; this.raf = 0; this.running = false;
    this.reduced = prefersReduced();
    this.scale = 1;
    this._bind();
    this.gl = this._initGL();
    if (!this.gl) this.ctx = this.canvas.getContext('2d');
    this.mode = this.gl ? 'webgl' : (this.ctx ? 'canvas2d' : 'none');
    this.canvas.setAttribute('data-core', this.mode);
    this._resize();
    this._kick();
  }

  Core.prototype._bind = function () {
    var self = this;
    this._onVis = function () { document.hidden ? self._stop() : self._kick(); };
    this._onResize = function () { self._resize(); self._kick(true); };
    this._onLost = function (e) { e.preventDefault(); self._stop(); self.gl = null; };
    this._onRestored = function () { self.gl = self._initGL(); self._resize(); self._kick(true); };
    document.addEventListener('visibilitychange', this._onVis);
    window.addEventListener('resize', this._onResize);
    this.canvas.addEventListener('webglcontextlost', this._onLost);
    this.canvas.addEventListener('webglcontextrestored', this._onRestored);
    if (window.ResizeObserver) { this._ro = new ResizeObserver(this._onResize); this._ro.observe(this.canvas); }
    if (window.matchMedia) {
      this._mq = window.matchMedia('(prefers-reduced-motion: reduce)');
      this._onMq = function () { self.reduced = self._mq.matches; self._stop(); self._kick(true); };
      if (this._mq.addEventListener) this._mq.addEventListener('change', this._onMq);
    }
  };

  Core.prototype._initGL = function () {
    var opts = { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false,
      preserveDrawingBuffer: false, powerPreference: 'low-power' };
    var gl = null;
    try { gl = this.canvas.getContext('webgl', opts) || this.canvas.getContext('experimental-webgl', opts); } catch (e) { gl = null; }
    if (!gl) return null;
    function sh(type, src) {
      var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { if (window.console) console.warn('[core]', gl.getShaderInfoLog(s)); return null; }
      return s;
    }
    var vs = sh(gl.VERTEX_SHADER, VERT), fs = sh(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return null;
    var pr = gl.createProgram(); gl.attachShader(pr, vs); gl.attachShader(pr, fs); gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return null;
    gl.useProgram(pr);
    var buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var loc = gl.getAttribLocation(pr, 'aPos'); gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.u = {};
    var names = ['uRes', 'uTime', 'uFlowT', 'uRingT', 'uSpinT', 'uAmp', 'uPulse', 'uWarm', 'uGlow', 'uBreath', 'uLevel'];
    for (var i = 0; i < names.length; i++) this.u[names[i]] = gl.getUniformLocation(pr, names[i]);
    gl.disable(gl.BLEND);
    gl.clearColor(0, 0, 0, 0);
    return gl;
  };

  Core.prototype._resize = function () {
    var c = this.canvas, r = c.getBoundingClientRect();
    var cssW = r.width || c.clientWidth || c.width || 300, cssH = r.height || c.clientHeight || c.height || 300;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var px = Math.max(cssW, cssH) * dpr;
    // keep fill cost low on big / hi-dpi canvases (~0.75 at 1080p HUD sizes)
    this.scale = this.gl ? (px > 1100 ? 0.6 : px > 640 ? 0.75 : 1) : 1;
    var w = Math.max(2, Math.round(cssW * dpr * this.scale)), h = Math.max(2, Math.round(cssH * dpr * this.scale));
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  };

  Core.prototype._kick = function (redraw) {
    if (this.reduced) { this._frame(this.last || 0, true); return; }
    if (this.running || document.hidden) return;
    this.running = true;
    this.last = 0;
    var self = this;
    this.raf = requestAnimationFrame(function step(ts) {
      if (!self.running) return;
      self._frame(ts, false);
      self.raf = requestAnimationFrame(step);
    });
  };

  Core.prototype._stop = function () { this.running = false; if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; };

  Core.prototype._frame = function (ts, still) {
    var dt = this.last ? Math.min((ts - this.last) / 1000, 0.1) : 1 / 60;
    this.last = ts;
    var target = STATES[this.state] || STATES.idle, k = still ? 1 : 1 - Math.exp(-dt * 4.0);
    for (var i = 0; i < KEYS.length; i++) this.p[KEYS[i]] += (target[i] - this.p[KEYS[i]]) * k;
    var lv = this.state === 'listening' ? this.level : 0;
    this.levelS += (lv - this.levelS) * (still ? 1 : 1 - Math.exp(-dt * (lv > this.levelS ? 18 : 6)));
    if (still) {
      // a calm representative frame per state
      this.t = 2.4; this.flowT = 3.0; this.ringT = 1.2; this.spinT = 0.8;
    } else {
      this.t += dt;
      this.flowT += dt * (this.p.flow + this.levelS * 1.2);
      this.ringT += dt * this.p.ring;
      this.spinT += dt * this.p.spin;
    }
    if (this.gl) this._drawGL(); else if (this.ctx) this._draw2D();
  };

  Core.prototype._drawGL = function () {
    var gl = this.gl, u = this.u, p = this.p, c = this.canvas;
    gl.viewport(0, 0, c.width, c.height);
    gl.uniform2f(u.uRes, c.width, c.height);
    gl.uniform1f(u.uTime, this.t); gl.uniform1f(u.uFlowT, this.flowT);
    gl.uniform1f(u.uRingT, this.ringT); gl.uniform1f(u.uSpinT, this.spinT);
    gl.uniform1f(u.uAmp, p.amp + this.levelS * 0.07); gl.uniform1f(u.uPulse, p.pulse);
    gl.uniform1f(u.uWarm, p.warm); gl.uniform1f(u.uGlow, p.glow); gl.uniform1f(u.uBreath, p.breath);
    gl.uniform1f(u.uLevel, this.levelS);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };

  // ---- Canvas2D fallback: same composition, simplified shading
  function mix(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; }
  function rgba(c, a) { return 'rgba(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ',' + a + ')'; }
  var C_BLUE = [47, 123, 255], C_CYAN = [56, 214, 255], C_AMBER = [255, 181, 71], C_DEEP = [5, 14, 51];

  Core.prototype._draw2D = function () {
    var x = this.ctx, c = this.canvas, W = c.width, H = c.height, p = this.p, t = this.t;
    var S = Math.min(W, H) / 2, cx = W / 2, cy = H / 2, TAU = Math.PI * 2;
    var R = S * 0.46 * (1 + 0.022 * Math.sin(t * 1.25) * p.breath + 0.05 * this.levelS);
    var rim = mix(C_CYAN, C_AMBER, p.warm), ringC = mix(mix(C_BLUE, C_CYAN, 0.5), C_AMBER, p.warm * 0.85);
    x.clearRect(0, 0, W, H);
    x.globalCompositeOperation = 'lighter';
    var g = x.createRadialGradient(cx, cy, R * 0.9, cx, cy, S);
    g.addColorStop(0, rgba(mix(C_BLUE, rim, 0.4), 0.35 * p.glow)); g.addColorStop(1, rgba(C_BLUE, 0));
    x.fillStyle = g; x.fillRect(0, 0, W, H);
    x.globalCompositeOperation = 'source-over';
    // wobbly body
    x.beginPath();
    for (var i = 0; i <= 96; i++) {
      var a = i / 96 * TAU, d = Math.sin(a * 3 + this.flowT * 1.3) * 0.6 + Math.sin(a * 5 - this.flowT * 0.9) * 0.4;
      var rr = R * (1 + (p.amp + this.levelS * 0.1) * d);
      i ? x.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr) : x.moveTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr);
    }
    var b = x.createRadialGradient(cx - R * 0.25, cy - R * 0.3, R * 0.05, cx, cy, R * 1.05);
    b.addColorStop(0, 'rgba(235,248,255,0.95)'); b.addColorStop(0.25, rgba(C_CYAN, 0.9));
    b.addColorStop(0.6, rgba(C_BLUE, 0.9)); b.addColorStop(0.92, rgba(C_DEEP, 0.95)); b.addColorStop(1, rgba(rim, 1));
    x.fillStyle = b; x.fill();
    x.lineWidth = Math.max(1, S * 0.012); x.strokeStyle = rgba(rim, 0.85); x.stroke();
    // rings
    x.globalCompositeOperation = 'lighter';
    x.lineWidth = Math.max(1, S * 0.004);
    x.strokeStyle = rgba(ringC, 0.3); x.beginPath(); x.arc(cx, cy, S * 0.62, 0, TAU); x.stroke();
    for (var k = 0; k < 120; k++) {
      var ta = k / 120 * TAU - this.ringT * 0.35, len = k % 6 === 0 ? 0.038 : 0.02;
      x.strokeStyle = rgba(ringC, k % 6 === 0 ? 0.7 : 0.3);
      x.beginPath(); x.moveTo(cx + Math.cos(ta) * S * 0.62, cy + Math.sin(ta) * S * 0.62);
      x.lineTo(cx + Math.cos(ta) * S * (0.62 + len), cy + Math.sin(ta) * S * (0.62 + len)); x.stroke();
    }
    x.lineWidth = Math.max(1, S * 0.006); x.strokeStyle = rgba(mix(ringC, C_CYAN, 0.6), 0.7);
    for (var s = 0; s < 3; s++) {
      var a0 = s / 3 * TAU + this.ringT * 0.22;
      x.beginPath(); x.arc(cx, cy, S * 0.72, a0, a0 + TAU * 0.09); x.stroke();
    }
    if (p.pulse > 0.01) {
      for (var q = 0; q < 2; q++) {
        var ph = (t * 0.75 + q * 0.5) % 1;
        x.strokeStyle = rgba(C_CYAN, (1 - ph) * (1 - ph) * p.pulse * 0.9);
        x.beginPath(); x.arc(cx, cy, R + S * (0.04 + ph * 0.5), 0, TAU); x.stroke();
      }
    }
    x.globalCompositeOperation = 'source-over';
  };

  Core.prototype.setState = function (s, instant) {
    if (!STATES[s]) s = 'idle';
    this.state = s;
    this.canvas.setAttribute('data-state', s);
    if (instant) { var t = STATES[s]; for (var i = 0; i < KEYS.length; i++) this.p[KEYS[i]] = t[i]; }
    if (this.reduced) this._frame(0, true);
  };

  Core.prototype.setLevel = function (v) {
    v = +v; this.level = v > 1 ? 1 : v > 0 ? v : 0;
  };

  Core.prototype.destroy = function () {
    this._stop();
    document.removeEventListener('visibilitychange', this._onVis);
    window.removeEventListener('resize', this._onResize);
    this.canvas.removeEventListener('webglcontextlost', this._onLost);
    this.canvas.removeEventListener('webglcontextrestored', this._onRestored);
    if (this._ro) this._ro.disconnect();
    if (this._mq && this._mq.removeEventListener) this._mq.removeEventListener('change', this._onMq);
    var ext = this.gl && this.gl.getExtension('WEBGL_lose_context');
    if (ext) ext.loseContext();
    if (this.ownCanvas && this.canvas.parentNode) this.canvas.parentNode.removeChild(this.canvas);
    this.gl = this.ctx = null;
  };

  window.DokkaebiCore = {
    states: Object.keys(STATES),
    mount: function (target) {
      if (inst) inst.destroy();
      if (typeof target === 'string') target = document.querySelector(target);
      inst = new Core(target);
      return inst.mode;
    },
    setState: function (s, instant) { if (inst) inst.setState(s, instant); },
    setLevel: function (v) { if (inst) inst.setLevel(v); },
    destroy: function () { if (inst) { inst.destroy(); inst = null; } },
    get mode() { return inst ? inst.mode : 'none'; }
  };
})();
