(()=>{
'use strict';
const $=(sel,root=document)=>root.querySelector(sel),all=(sel,root=document)=>Array.from(root.querySelectorAll(sel));
const icon=name=>'<svg class="ico" aria-hidden="true"><use href="#'+name+'"/></svg>';
const tag=n=>'Q'+('00'+n).slice(-3),family=q=>families.find(a=>a[3].includes(+q.slice(1)));
const content=$('#popup .pop-content'),panel=$('#popup'),title=$('#pop-title');
const base='assets/media/';
const asset=window.iwAsset||((name)=>name);
let filter=-1,more=false,activeSample='',indexFilter=-1,fromIndex=null;

for(const a of all('[data-link]')){
 const link=window.projectLinks[a.dataset.link];
 if (link) {
   a.href=link; a.target='_blank'; a.rel='noopener noreferrer';
   a.removeAttribute('aria-disabled'); a.removeAttribute('tabindex');
   if(a.dataset.label)a.setAttribute('aria-label',a.dataset.label);
   a.querySelector('.tooltip')?.remove();
 } else {
   a.removeAttribute('href');a.setAttribute('aria-disabled','true');
   a.addEventListener('click',e=>{e.preventDefault();a.focus({preventScroll:true})});
 }
}
$('.dots').innerHTML=Array.from({length:100},(_,i)=>'<i class="'+(i<54?'full':i<84?'partial':'zero')+'"></i>').join('');
function init(){renderGallery()}
function menu(value){
 $('nav').classList.toggle('active',value);$('.hamburger').setAttribute('aria-expanded',String(value));
 $('.hamburger').innerHTML=icon(value?'close':'menu');
}
$('.hamburger').onclick=()=>menu(!$('nav').classList.contains('active'));
document.addEventListener('click',e=>{if(!e.composedPath().includes($('.hamburger'))&&$('nav').classList.contains('active'))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('nav').classList.contains('active'))menu(false)});
function updateActive(){
 let current='overview';
 for(const s of all('main section'))if(s.getBoundingClientRect().top<=Math.min(240,window.innerHeight*.35))current=s.id;
 if(window.scrollY+innerHeight>=document.documentElement.scrollHeight-3)current='citation';
 for(const el of all('nav a')){if(el.hash==='#'+current)el.setAttribute('aria-current','location');else el.removeAttribute('aria-current')}
}
window.addEventListener('scroll',updateActive,{passive:true});window.addEventListener('resize',updateActive);window.addEventListener('hashchange',updateActive);updateActive();
const copyBib=$('#copy-bib'),bib=$('#bibtex'),status=$('#copyStatus');
let copyTimer;
copyBib.hidden=false;
copyBib.addEventListener('click',async()=>{
 clearTimeout(copyTimer);
 try{
  await navigator.clipboard.writeText(bib.textContent);
  status.textContent='Copied!';
 }catch{
  const range=document.createRange();
  range.selectNodeContents(bib);
  const selection=window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
  status.textContent='Selected · copy manually';
 }
 copyTimer=setTimeout(()=>{status.textContent='Copy BibTeX'},3500);
});

function wave(a,card=false,second=null){
 const line=(arr,y,h)=>arr.map((v,i)=>{let l=Math.max(1.1,h*v);return 'M'+(i*3+7)+' '+(y-l).toFixed(1)+'v'+(2*l).toFixed(1)}).join(' ');
 if(card){
   const path=second?line(a,122,98)+line(second,274,98):line(a,196,150);
   return '<svg viewBox="0 0 600 400" preserveAspectRatio="none" class="wave" role="img" aria-label="Audio waveform"><rect width="600" height="400" fill="'+(second?'#791125':'#3d2027')+'"/><g stroke="#ffebd4" opacity=".19" stroke-width="1">'+Array.from({length:15},(_,i)=>'<path d="M'+i*40+' 20v360"/>').join('')+'</g><path d="'+path+'" stroke="#ffecd5" stroke-width="1.85" transform="translate(29 0) scale(.9 1)"/></svg>';
 }
 return '<svg class="wave" viewBox="0 0 600 128" preserveAspectRatio="none" aria-hidden="true"><path d="'+line(a,64,62)+'" stroke="#d0878d" stroke-width="1.9"/><path class="played" d="'+line(a,64,62)+'" stroke="#fff6e7" stroke-width="2" style="clip-path:inset(0 100% 0 0)"/></svg>'
}
function chooseFilters(root,value,handler){
 root.replaceChildren();
 [['All'],...groups.map(a=>[a[0]])].forEach(([name],n)=>{
  const b=document.createElement('button');b.className='chip';b.textContent=name;b.setAttribute('aria-pressed',String(n-1===value));
  b.onclick=()=>{handler(n-1);(all('button',root)[n]||b).focus({preventScroll:true})};root.append(b);
 });
}
function renderGallery(){
 chooseFilters($('#filters'),filter,n=>{filter=n;more=false;renderGallery()});
 let list=samples.filter(q=>filter===-1||family(q.id)[0]===filter),show=more?list:list.slice(0,4);
 $('#gallery').innerHTML=show.map(q=>{
  let video=q.files[0].endsWith('.mp4'),kind=family(q.id)[0];
  const illustration=['Q065','Q055','Q078','Q069'].includes(q.id);
  let pic=illustration?'<img width="960" height="624" alt="" src="'+asset(base+q.id.toLowerCase()+'-thumb.webp')+'">':q.peaks?wave(q.peaks[0],true,q.peaks[1]):'<img loading="lazy" width="840" height="560" alt="" src="'+asset(base+q.id.toLowerCase()+'-cover.webp')+'">';
  return '<button class="task" data-sample="'+q.id+'"><span class="cover">'+pic+'<span class="spot">'+icon(q.peaks?'audio':video?'play':'zoom')+'</span></span><span class="meta"><span>'+q.id+'</span><span>'+groups[kind][0]+'</span></span><span class="task-title">'+cases[q.id][0][0]+'</span></button>'
 }).join('');
 $('#more').hidden=list.length<=4;$('#more').textContent=more?'Show fewer':'View all 12 examples';
}
$('#more').onclick=()=>{more=!more;renderGallery();if(more)all('.task')[4]?.focus({preventScroll:true});else $('.sampletitle').scrollIntoView({block:'start'})};
function stopMedia(){for(const a of all('video,audio',content)){a.pause();a.removeAttribute('src');a.load()}}
function openDialog(mode,s){
 stopMedia();panel.className=mode;title.textContent=s;content.replaceChildren();
 if(!panel.open){panel.showModal()}else $('.close').focus({preventScroll:true});
 $('.pop-body').scrollTop=0;
}
function closeDialog(){panel.close()}
$('.close').onclick=closeDialog;
panel.onclose=()=>{stopMedia();activeSample='';content.replaceChildren();fromIndex=null};
panel.addEventListener('click',e=>{if(e.target===panel){let r=panel.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeDialog()}});
panel.addEventListener('cancel',e=>{if(panel.classList.contains('zoomed')){e.preventDefault();$('.the-image').click()}});
all('.film-launch').forEach(btn=>btn.onclick=()=>{
 openDialog('film','InverseWorld');
 const video=document.createElement('video');
 video.controls=true;video.playsInline=true;video.preload='auto';
 video.poster=asset('assets/film-poster.jpg');
 video.src=window.iwAsset?asset('assets/InverseWorld.mp4'):'assets/InverseWorld.mp4?v=6ba52e94';
 video.setAttribute('aria-label','InverseWorld launch film');
 const captions=document.createElement('track');captions.kind='captions';captions.srclang='en';captions.label='English';captions.src=asset('assets/en.vtt');
 video.append(captions);content.append(video);
 $('video',content).play().catch(()=>{});
});
const visualNames={Q010:['Writing hand with the tip of the pen outside the frame'],Q013:['Hand operating a phone calculator'],Q065:['Flickering light from an unseen film on a curtain'],Q031:['Dry soil with cracks A and B marked'],Q037:['Streetlights and shadows on a tiled plaza'],Q048:['Folded paper'],Q055:['Dots in two rotating hemispheres'],Q057:['A moving point with labeled candidate peg positions']};
function openTask(id){
 const q=samples.find(o=>o.id===id);if(!q)return;
 activeSample=q.id;
 openDialog('sample',cases[id][0][0]);
 const f=family(id),video=q.files[0].endsWith('.mp4'),typ=q.peaks?'Audio':video?'Video':'Image';
 content.innerHTML='<div class="detail"><div class="mediawrap"></div><div class="info"><div class="detail-tags"><span>'+q.id+'</span><span>'+f[1][0]+'</span><span>'+typ+'</span></div><p class="copy"></p><details class="cue"><summary>'+'What to look for'+'</summary><p></p></details></div></div><div class="pager"><button class="previous"></button><span class="indexcount"></span><button class="next">'+'Next example'+'</button></div>';
 $('.copy',content).textContent=q.text[0].replace('Please Determine','Please determine');
 $('.cue p',content).textContent=cases[id][1][0];
 if(q.peaks)$('.cue summary',content).textContent='What to listen for';
 const m=$('.mediawrap',content);
 if(video){
  m.innerHTML='<video controls playsinline preload="metadata" poster="'+asset(base+id.toLowerCase()+'-cover.webp')+'" src="'+asset(base+q.files[0])+'" aria-label="'+visualNames[id][0]+'"></video><div class="media-caption" role="group" aria-label="'+'Playback speed'+'">'+[.25,.5,1].map(x=>'<button class="viewbtn" data-speed="'+x+'" aria-pressed="'+(x===1)+'">'+x+'×</button>').join('')+'</div>';
  const player=$('video',m);
  all('.viewbtn',m).forEach(b=>b.onclick=()=>{player.playbackRate=+b.dataset.speed;player.play().catch(()=>{})});
  player.onratechange=()=>all('.viewbtn',m).forEach(b=>b.setAttribute('aria-pressed',String(player.playbackRate===+b.dataset.speed)));
 } else if(q.peaks){
  m.innerHTML=q.files.map((file,i)=>'<div class="audio-item"><div class="audio-label">'+(id==='Q006'?(i?'Recording B':'Recording A'):f[1][0])+'</div>'+wave(q.peaks[i])+'<audio aria-label="'+'Recording '+(i+1)+'" controls preload="metadata" src="'+asset(base+file)+'"></audio></div>').join('');
  const players=all('audio',m);players.forEach(a=>{
   a.onplay=()=>players.forEach(b=>{if(a!==b)b.pause()});a.ontimeupdate=()=>{let t=a.currentTime/a.duration||0;$('.played',a.parentElement).style.clipPath='inset(0 '+(100-100*t)+'% 0 0)'};
  });
 } else {
  const names=['Front','Back','Backlit'];
  m.innerHTML='<button class="the-image"><img alt=""></button><div class="media-caption">'+(q.files.length>1?q.files.map((_,i)=>'<button class="viewbtn" data-idx="'+i+'">'+names[i]+'</button>').join(''):'')+'<button class="viewbtn expand"></button></div>';
  function changePic(i){$('img',m).src=asset(base+q.files[i]);$('img',m).alt=visualNames[id][0]+(q.files.length>1?' · '+names[i]:'');all('[data-idx]',m).forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)))}
  all('[data-idx]',m).forEach(b=>b.onclick=()=>changePic(+b.dataset.idx));changePic(0);
  const zoom=()=>{let l=panel.classList.contains('zoomed')?'Fit to panel':'Enlarge';$('.the-image',m).title=l;$('.expand',m).textContent=l};
  $('.expand',m).onclick=$('.the-image',m).onclick=()=>{panel.classList.toggle('zoomed');$('.pop-body').scrollTop=0;zoom()};zoom();
  if(id==='Q031')m.insertAdjacentHTML('beforeend','<p class="media-note">'+'Cropped and annotated from Fig. 4F, '+'<a target="_blank" rel="noopener" href="https://doi.org/10.3389/feart.2022.915478">Jiang et al. (2022)</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a></p>');
 }
 const order=samples.filter(s=>fromIndex||filter===-1||family(s.id)[0]===filter||family(id)[0]!==filter);
 const pos=order.indexOf(q);
 $('.indexcount',content).textContent=(pos+1)+' / '+order.length;
 if(id==='Q057')m.insertAdjacentHTML('beforeend','<p class="media-note">Trajectory adapted from Little &amp; Gureckis (2024).</p>');
 if(id==='Q065')m.insertAdjacentHTML('beforeend','<p class="media-note">Full-length silent clip, resized for the web.</p>');
 if(id==='Q055')m.insertAdjacentHTML('beforeend','<p class="media-note">Directions are written in English for this example.</p>');
 const prev=$('.previous',content);
 prev.textContent=fromIndex?'Task index':'Previous example';
 prev.onclick=()=>fromIndex?openIndex(fromIndex):openTask(order[(pos+order.length-1)%order.length].id);
 $('.next',content).onclick=()=>openTask(order[(pos+1)%order.length].id);
}
function openIndex(state){
 activeSample='';openDialog('index','Task families');
 content.innerHTML='<div class="indexbar"><label class="searchbox">'+icon('search')+'<input type="search" placeholder="'+'Find a family or question ID'+'" aria-label="'+'Search tasks'+'"></label><span class="indexcount" role="status"></span></div><div class="filters" role="group" aria-label="'+'Target categories'+'"></div><div class="families"></div>';
 let input=$('input',content);indexFilter=state?.filter??-1;input.value=state?.query??'';
 function list(){
  const query=input.value.trim().toLowerCase(),ids=query.match(/^q?(\d{1,3})$/);
  const found=families.filter(([k,n,t,qs])=>(indexFilter<0||k===indexFilter)&&(!query||(ids?qs.includes(+ids[1]):[...n,...t,...groups[k]].join(' ').toLowerCase().includes(query))));
  const count=found.reduce((sum,f)=>sum+f[3].length,0);
  $('.indexbar .indexcount',content).textContent=found.length+(found.length===1?' family':' families')+' · '+count+(count===1?' question':' questions');
  $('.families',content).innerHTML=found.map(([k,name,desc,nums])=>'<details data-first="'+nums[0]+'" '+((found.length===1||state?.first===nums[0])?'open':'')+'><summary><span class="indextag">'+groups[k][0]+'</span><span class="family-name">'+name[0]+'</span><span class="indexcount">'+nums.length+(nums.length===1?' question':' questions')+'</span></summary><div class="family-body"><p>'+desc[0]+'</p><div class="family-ids">'+nums.map(n=>{const id=tag(n);return cases[id]?'<button data-sample="'+id+'">'+id+' · '+'View task'+'</button>':'<span>'+id+'</span>'}).join('')+'</div></div></details>').join('')||'<p class="empty">'+'No matching tasks. Try another family name or ID.'+'</p>';
 }
 function drawFilters(){chooseFilters($('.filters',content),indexFilter,i=>{indexFilter=i;drawFilters();list()})}
 drawFilters();list();input.oninput=list;
 if(state){$('.pop-body').scrollTop=state.scroll;fromIndex=null}
}
all('.index-launch').forEach(b=>b.onclick=()=>openIndex());
document.addEventListener('click',e=>{
 const btn=e.target.closest('[data-sample]');if(!btn)return;
 fromIndex=btn.closest('.families')?{first:+btn.closest('details').dataset.first,query:$('input',content).value,scroll:$('.pop-body').scrollTop,filter:indexFilter}:null;openTask(btn.dataset.sample)
});
init();
})();
