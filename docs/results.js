(()=>{
'use strict';
// One row per system. The metric pairs are ordered overall, easy, medium, hard.
const systems=[
 ['GPT-6.3 Astra','Codex',49.00,58.87,69.70,73.51,53.13,63.10,25.71,41.20],
 ['Claude Opus 5.6','Claude Code',48.00,60.66,60.61,65.01,53.13,65.81,31.43,51.84],
 ['GPT-6.2 Sol','Codex',33.00,42.80,42.42,54.42,34.38,46.83,22.86,28.18],
 ['DeepSeek-V4.1-Flash-1214','DeepSeek Harness',30.00,39.42,36.36,44.76,31.25,44.96,22.86,29.32],
 ['Kimi K3.1 Pro','Kimi Code CLI',29.00,35.51,33.33,38.64,31.25,41.00,22.86,27.54],
 ['MiniMax M4','MiniMax Code',26.00,32.44,36.36,44.99,21.88,27.94,20.00,24.71],
 ['Qwen4-Max','Qwen Code',25.00,30.11,36.36,38.24,21.88,29.71,17.14,22.82],
 ['GLM-5.4','ZCode',23.00,29.08,30.30,34.09,18.75,27.42,20.00,25.86]
];
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const sets=['Overall','Easy','Medium','Hard'],counts=[100,33,32,35];
const fields=['SR','Avg. score'],fullFields=['success rate','average score'];
const ids=systems.map((_,i)=>i), highs=ids.map(j=>Math.max(...systems.map(r=>r[j+2])));
const media=matchMedia('(max-width:1030px)');
const vendors=['openai','claude','openai','deepseek','kimi','minimax','qwen','glm'];
const logo=i=>'<svg class="vendor" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#model-'+vendors[i]+'"/></svg>';
let sortKey=2, desc=true, current=0;
$('#split-picker').innerHTML=sets.map((name,i)=>'<button type="button" data-group="'+i+'">'+name+'</button>').join('');
function table(){
 const groups=media.matches?[current]:[0,1,2,3];
 const keys=groups.flatMap(n=>[2+n*2,3+n*2]);
 const order=ids.slice().sort((a,b)=>(desc?-1:1)*(systems[a][sortKey]-systems[b][sortKey])||a-b);
 const groupLabel=n=>sets[n]+' <span>· '+counts[n]+'</span>';
 const metric=k=>sets[Math.floor(k/2)-1]+' '+fullFields[k%2];
 $('#scores thead').innerHTML='<tr><th scope="col" rowspan="2" class="model-head">Model'+(media.matches?' <span>/ Harness</span>':'')+'</th>'+(media.matches?'':'<th scope="col" rowspan="2" class="harness">Harness</th>')+groups.map(n=>'<th scope="colgroup" colspan="2" class="section-head">'+groupLabel(n)+'</th>').join('')+'</tr><tr>'+keys.map(k=>{
  const active=k===sortKey;
  return '<th scope="col" class="value-head '+(k%2?'':'split')+(active?' current':'')+'"'+(active?' aria-sort="'+(desc?'descending':'ascending')+'"':'')+'><button data-sort="'+k+'" aria-label="Sort by '+metric(k)+'" title="Sort by '+metric(k)+'">'+fields[k%2]+'<span class="sortmark" aria-hidden="true">'+(active?(desc?'↓':'↑'):'↕')+'</span></button></th>';
 }).join('')+'</tr>';
 $('#scores tbody').innerHTML=order.map((i,n)=>{
  const s=systems[i],rank=n&&systems[order[n-1]][sortKey]===s[sortKey]?order.findIndex(id=>systems[id][sortKey]===s[sortKey])+1:n+1;
  return '<tr><th scope="row"><div class="model"><span class="rank">'+String(rank).padStart(2,'0')+'</span>'+logo(i)+'<span class="model-name">'+s[0]+(media.matches?'<small>'+s[1]+'</small>':'')+'</span></div></th>'+(media.matches?'':'<td class="harness">'+s[1]+'</td>')+keys.map(k=>{
    const best=s[k]===highs[k-2], val=s[k].toFixed(2);
    const tint=.038+.336*Math.pow((s[k]-14)/60,1.13);
    return '<td class="number'+(k%2?'':' split')+'" style="--tone:'+tint.toFixed(3)+'">'+(best?'<strong>'+val+'</strong>':val)+'</td>';
  }).join('')+'</tr>';
 }).join('');
 $$('#split-picker button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===current)));
 $('#rank-status').textContent='Sorted by '+metric(sortKey)+', '+(desc?'highest':'lowest')+' first. '+systems[order[0]][0]+' is first.';
}
$('#scores thead').onclick=e=>{
 const b=e.target.closest('[data-sort]');if(!b)return;
 const key=+b.dataset.sort;desc=key===sortKey?!desc:true;sortKey=key;current=Math.floor((key-2)/2);
 table();$('#scores button[data-sort="'+key+'"]').focus({preventScroll:true});
};
$('#split-picker').onclick=e=>{
 const b=e.target.closest('[data-group]');if(!b)return;
 current=+b.dataset.group;sortKey=2+current*2+sortKey%2;table();
};
media.addEventListener('change',table);table();
$('#export').onclick=()=>{
 const header=['Model','Harness',...sets.flatMap(n=>[n+' SR (%)',n+' Avg. score'])];
 const rows=systems.map(s=>s.map((v,k)=>k<2?v:v.toFixed(2)));
 const csv=[header,...rows].map(r=>r.join(',')).join('\r\n')+'\r\n';
 const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.download='InverseWorld-leaderboard.csv';a.href=url;
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
};
// Horizontal coordinates come from the supplied plot. They are positions on
// the source image, NOT a reconstruction of individual runtime/token totals.
const charts=[
 {title:'Total runtime',unit:'hours',start:102,end:617,x:[160,486,222,583,473,559,329,534],
  ticks:[[102,'1'],[178,'2'],[278,'5'],[354,'10'],[430,'20'],[530,'50'],[606,'100']]},
 {title:'Total tokens',unit:'millions',start:705,end:1220,x:[755,944,760,1190,915,1002,889,1032],
  ticks:[[768,'100'],[847,'200'],[952,'500'],[1031,'1,000'],[1111,'2,000'],[1190,'4,000']]}
];
// Each plot keeps the original data coordinates. Position the names separately
// so glyphs never need an SVG stroke or paint-order to mask the grid.
const labelSides=['right','above','right','left','left','left','below','below'];
function plot(ch,index){
 const id='ch'+index, title=ch.title+' ('+ch.unit+')';
 const buttons=ch.x.map((vx,i)=>{
  if(vx===null)return '';
  const s=systems[i],name=i===3?'DeepSeek-V4.1-Flash':s[0];
  const side=index===1&&i===5?'right':labelSides[i];
  return '<button type="button" class="point '+side+'" data-model="'+i+'" aria-pressed="false" aria-label="'+s[0]+', average score '+s[3].toFixed(2)+'">'+logo(i)+'<span class="point-name">'+name+'</span></button>';
 }).join('');
 return '<figure><div class="plot-area" role="group" aria-labelledby="'+id+'"><svg class="axes" aria-hidden="true"></svg>'+buttons+'</div><figcaption id="'+id+'">'+title+'</figcaption></figure>';
}
function layout(area,ch){
 const w=area.clientWidth,h=area.clientHeight;
 if(!w||!h)return;
 const left=Math.round(Math.min(56,Math.max(36,w*.102))),right=w-Math.round(Math.max(14,w*.053)),bottom=h-32;
 const X=v=>left+(v-ch.start)*(right-left)/(ch.end-ch.start),Y=s=>bottom-(s-20)*(bottom-55)/40;
 let axes='<text class="ylabel" transform="translate('+Math.round(left*.26)+' '+((bottom+24)/2)+') rotate(-90)" text-anchor="middle">Average score</text>';
 for(let y=20; y<=60; y+=10){
  axes+='<line x1="'+left+'" x2="'+right+'" y1="'+Y(y)+'" y2="'+Y(y)+'" class="gridline"/><text x="'+(left-7)+'" y="'+Y(y)+'" dy=".34em" text-anchor="end">'+y+'</text>';
 }
 axes+='<path d="M'+left+' 23V'+bottom+'H'+right+'" class="axis"/>';
 ch.ticks.forEach(([vx,txt])=>{const x=X(vx);axes+='<path class="axis" d="M'+x+' '+bottom+'v5"/><text x="'+x+'" y="'+(bottom+23)+'" text-anchor="middle">'+txt+'</text>'});
 area.querySelector('.axes').innerHTML=axes;
 area.querySelectorAll('.point').forEach(p=>{
  const i=+p.dataset.model;
  if(i===0)p.classList.toggle('below-start',w<430);
  p.style.left=X(ch.x[i])+'px';
  p.style.top=Y(systems[i][3])+'px';
 });
}
const plots=$('#plots'),inspector=$('#plot-inspect'),clear=$('#clear-focus'),empty=inspector.textContent;
plots.innerHTML=charts.map(plot).join('');
$$('.plot-area').forEach((area,index)=>{
 const draw=()=>layout(area,charts[index]);
 draw();
 if('ResizeObserver' in window)new ResizeObserver(draw).observe(area);
 else window.addEventListener('resize',draw);
});
let selected=null;
function highlight(i){
 plots.classList.toggle('highlight',i!==null);
 $$('.point').forEach(p=>{p.classList.toggle('selected',+p.dataset.model===i);p.setAttribute('aria-pressed',String(+p.dataset.model===selected))});
 inspector.textContent=i===null?empty:systems[i][0]+'  ·  '+systems[i][3].toFixed(2)+' average score';
 clear.hidden=selected===null;
}
$$('.point').forEach(p=>{
 const i=+p.dataset.model;
 p.onpointerenter=e=>{if(e.pointerType==='mouse'&&selected===null)highlight(i)};
 p.onpointerleave=()=>highlight(selected);
 p.onfocus=()=>{if(p.matches(':focus-visible'))highlight(i)};
 p.onblur=()=>highlight(selected);
 p.onclick=()=>{selected=selected===i?null:i;highlight(selected)};
 p.onkeydown=e=>{if(e.key==='Escape'){selected=null;highlight(null)}};
});
clear.onclick=()=>{selected=null;highlight(null)};
})();
