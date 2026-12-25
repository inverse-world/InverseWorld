(()=>{
'use strict';
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const bob=$('#bob'),peg=$('#known'),cord=$('#string'),target=$('#candidates'),guide=$('#expected'),result=$('#explain-result'),play=$('#play-physics');
const cx=341, low=317, rise=105, long=290, short=144, g=840;
const location=(r,a)=>[cx+r*Math.sin(a),low-r+r*Math.cos(a)];
const coord=v=>v.map(n=>n.toFixed(2)).join(' ');
let t=0;const times=[0],points=[],sections=320;
// Integrate dt = ds/v along each circular arc with continuous speed at
// the bottom. Sampling is denser near the two turning points.
for(const r of [long,short]){
 const limit=Math.acos(1-rise/r);
 const angle=j=>limit*(r===long?-Math.cos(Math.PI*j/(2*sections)):Math.sin(Math.PI*j/(2*sections)));
 if(!points.length)points.push(location(r,angle(0)));
 for(let j=1;j<=sections;j++){
  const a0=angle(j-1),a1=angle(j),mid=angle(j-.5);
  const v=Math.sqrt(2*g*(rise-r*(1-Math.cos(mid))));
  t+=r*(a1-a0)/v;times.push(t);points.push(location(r,a1));
 }
}
$('#track').setAttribute('d','M'+coord(points[0])+'A290 290 0 0 0 341 317A144 144 0 0 0 '+coord(points.at(-1)));
guide.setAttribute('d','M341 317A290 290 0 0 0 '+coord([2*cx-points[0][0],points[0][1]]));
const letters=['A','B','C'];
target.innerHTML=[89,173,247].map((y,i)=>'<g data-guess="'+letters[i]+'" transform="translate(341 '+y+')"><circle r="28" fill="transparent"/><circle r="17" class="peg-option"/><text text-anchor="middle" dy="5.5">'+letters[i]+'</text></g>').join('');
let phase=.27,prev=0,frame=null,visible=false,paused=matchMedia('(prefers-reduced-motion: reduce)').matches;
function draw(){
 const stamp=phase<t?phase:t*2-phase;
 let lo=0,hi=times.length-1;
 while(hi-lo>1){const m=(hi+lo)>>1;if(times[m]<stamp)lo=m;else hi=m}
 const weight=(stamp-times[lo])/(times[hi]-times[lo]);
 const [x,y]=points[lo].map((a,i)=>a+(points[hi][i]-a)*weight);
 bob.setAttribute('cx',x);bob.setAttribute('cy',y);
 cord.setAttribute('d','M341 27'+(x>=cx?'V173':'')+'L'+coord([x,y]));
}
function tick(now){
 if(prev)phase=(phase+Math.min(.07,(now-prev)*.001))%(t*2);
 prev=now;draw();frame=requestAnimationFrame(tick);
}
function run(){
 cancelAnimationFrame(frame);prev=0;
 play.setAttribute('aria-label',paused?'Play pendulum':'Pause pendulum');
 play.querySelector('use').setAttribute('href',paused?'#play':'#pause');
 if(!paused&&visible&&!document.hidden&&!$('#popup').open)frame=requestAnimationFrame(tick);
}
draw();play.onclick=()=>{paused=!paused;run()};
new IntersectionObserver(([e])=>{visible=e.isIntersecting;run()}).observe($('#experiment'));
new MutationObserver(run).observe($('#popup'),{attributes:true,attributeFilter:['open']});
document.addEventListener('visibilitychange',run);
function mode(forward,solved=false){
 const reveal=forward||solved;
 target.style.display=reveal?'none':'';
 peg.style.display=guide.style.display=reveal?'':'none';
 $('#peg-choices').hidden=reveal;$('#retry').hidden=!solved;
 $$('[data-pos],[data-guess]').forEach(el=>el.classList.remove('miss'));
 $$('[data-way]').forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.way==='forward')===forward)));
 $('#direction').textContent=forward?'Given the peg, predict the path.':'Given the path, locate the peg.';
 result.textContent=forward?'The peg shortens the swing on the right. The dashed arc shows the path without it.':solved?'Correct. B is the center of the shorter arc. The string pivots around it on the right.':'Choose the hidden peg.';
}
function check(letter){
 if(letter==='B'){mode(false,true);$('#retry').focus({preventScroll:true});return}
 $$('[data-pos="'+letter+'"],[data-guess="'+letter+'"]').forEach(el=>el.classList.add('miss'));
 result.textContent=letter==='A'?'A would give a wider arc. Try a lower peg.':'C would give a tighter arc. Try a higher peg.';
}
$$('[data-pos],[data-guess]').forEach(b=>b.onclick=()=>check(b.dataset.pos||b.dataset.guess));
$$('[data-way]').forEach(b=>b.onclick=()=>mode(b.dataset.way==='forward'));
$('#retry').onclick=()=>{mode(false);$('[data-pos="A"]').focus({preventScroll:true})};
mode(false);
})();
