// A pair of slowly winding wavefronts. The lines are redrawn in screen space.
(()=>{
'use strict';
const c=document.querySelector('#traces'),g=c.getContext('2d'),hero=c.parentElement;
const control=document.querySelector('.toggle-motion'),modal=document.querySelector('#popup');
const reduce=matchMedia('(prefers-reduced-motion:reduce)');
let paused=reduce.matches||!!navigator.connection?.saveData,visible=true,id=0,previous=0,t=0,W=0,H=0,r=1;
const S=Math.sin,C=Math.cos,pi=Math.PI;
const steps=202;
const points=Array.from({length:steps},(_,i)=>{
 const a=2*pi*i/steps;
 return [C(a),S(a),C(3*a),S(3*a),C(5*a),S(5*a),C(2*a),S(2*a)]
});
function field(){
 const small=W<=640, narrow=W<=900;
 const z=Math.min(W/1480,1.3),u=.29+t*.105;
 const count=small?78:146;
 g.save();g.translate(W*.5,H*.5);
 for(let i=count;i>=0;i--){
   const s=i/count, k=S(s*21+u*3.1),w=C(s*18.3+u*3.8);
   const rx=W*((small?.52:narrow?.385:.345)+.35*s+.012*k+.005*w);
   const ry=H*((small?.472:.52)+s*.31+.067*k);
   const ar=-.102+.121*S(s*6.6-u*.9),a=C(ar),b=S(ar);
   const d=s*15.8+u*2.6,e=s*12.7+u*1.65,h=s*25-u*1.7;
   const A=.112*C(d),B=.112*S(d),L=.046*C(e),O=.046*S(e),U=.057*C(h),V=.057*S(h);
   const power=(.5+.5*C(s*33.1+u*5.7))**4;
   g.beginPath();
   for(const p of points){
     const rad=1+A*p[2]+B*p[3]+L*p[4]-O*p[5]+U*p[6]+V*p[7];
     const x=rx*rad*p[0],y=ry*(rad*p[1]+.078*w*p[6]+.074*S(d+1)*p[3]);
     g.lineTo(x*a-y*b,y*a+x*b)
   }
   g.closePath();
   g.strokeStyle=i%17===0?'#780d27':i%7===0?'#cf5c45':'#990e27';
   g.lineWidth=(.77+.21*power+.17*(i%17===0))*Math.max(.83,z);
   g.globalAlpha=(.29+.43*power+.11*(i%7===0))*(small?.84:1);
   g.stroke()
 }
 g.restore();
}
function draw(){
 g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,W,H);
 field();
 g.globalCompositeOperation='destination-out';
 g.save();
 g.translate(W*.5,H*.5);
 const narrow=W<=900,small=W<=640;
 g.scale(W*(small?.59:narrow?.47:.411),H*(small?.65:.704));
 const m=g.createRadialGradient(0,0,0,0,0,1);
 m.addColorStop(0,'#fff');m.addColorStop(.744,'#fff');m.addColorStop(.83,'#ffffffdc');m.addColorStop(.948,'#ffffff11');m.addColorStop(1,'#fff0');
 g.fillStyle=m;g.fillRect(-1,-1,2,2);
 g.restore();g.globalCompositeOperation='source-over';
}
function fit(){
 W=hero.clientWidth;H=hero.clientHeight;r=Math.min(devicePixelRatio||1,2);
 c.width=Math.round(W*r);c.height=Math.round(H*r);draw();
}
function frame(now){
 if(now-previous>=1000/24){
   t+=previous?Math.min(.09,(now-previous)/1000):0;previous=now;draw();
 }
 id=requestAnimationFrame(frame)
}
function sync(){
 cancelAnimationFrame(id);previous=0;
 control.title=(paused?'Play':'Pause')+' animation';
 control.setAttribute('aria-label',control.title);
 control.querySelector('use').setAttribute('href',paused?'#play':'#pause');
 if(!paused&&visible&&!document.hidden&&!modal.open)id=requestAnimationFrame(frame)
}
control.onclick=()=>{paused=!paused;sync()};
reduce.addEventListener('change',e=>{paused=e.matches;sync()});
document.addEventListener('visibilitychange',sync);
new ResizeObserver(fit).observe(hero);
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(hero);
new MutationObserver(sync).observe(modal,{attributes:true,attributeFilter:['open']});
fit();sync();
})();
