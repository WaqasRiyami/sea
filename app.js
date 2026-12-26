/* The screens. Table first; tap a day for its curve and everything else about that day. */
const TABS=[['h','Height'],['sh','Swell'],['sp','Period'],['pw','Power'],['ws','Wind'],['fish','Fishing']],VIEWS=[['avg','Average'],['rng','Low to high'],['one','One model']];
const SAY={h:['wave height','metres','m'],sh:['swell height','metres','m'],sp:['swell period','seconds','s'],pw:['wave power','kW per metre','kW'],ws:['wind speed','km/h','km/h']};
const BY={ECMWF:'ECMWF, the European weather centre',NOAA:'NOAA, the US weather agency',DWD:'DWD, the German weather service','M\u00e9t\u00e9o-France':'M\u00e9t\u00e9o-France, the French weather service','the UK':'the UK Met Office',Canada:'the Canadian weather service'};
Object.assign(S,{tab:'h',view:'avg',full:false,page:'',day:null,wm:'ecmwf_wam',sm:'ncep_gfswave016',xm:'ecmwf_ifs',y:0,flash:''});
const big=matchMedia('(min-width:940px)');

const svg=(w,h,p,c='')=>`<svg${c&&` class="${c}"`} width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const I={ok:svg(16,16,'<path d="M2.5 8.5l3.6 3.6L13.5 4" stroke-width="2.3"/>'),no:svg(16,16,'<path d="M4 8h8" stroke-width="2.2"/>','no'),bad:svg(16,16,'<path d="M8 2.5v6.5M8 13v.2" stroke-width="2.5"/>','bad'),
  l:svg(11,18,'<path d="M9 2L2 9l7 7" stroke-width="2.2"/>'),r:svg(11,18,'<path d="M2 2l7 7-7 7" stroke-width="2.2"/>'),go:svg(7,12,'<path d="M1.5 1.5L6 6l-4.5 4.5" stroke-width="1.8"/>','go')};
const arrow=d=>`<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path transform="rotate(${Math.round(d+180)%360} 6 6)" d="M6 0l4 11-4-2.5L2 11z" fill="currentColor"/></svg>`;
const KEY='<span class="key"></span>',INFO=`<button class="i" data-do="help" data-k="info" aria-label="What the numbers mean">${svg(18,18,'<circle cx="9" cy="9" r="7.4" stroke-width="1.6"/><path d="M9 8.4v4M9 5.6v.1" stroke-width="2"/>')}</button>`;
const esc=t=>String(t).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'})[c]);
const maker=m=>m.own.replace(/\u2019s$/,'');

/* ---------- which model is on screen in "One model" ----------
   A wave model brings its own agency's wind along. ECMWF gives no swell here, so Swell and Period open on another model. */
const wavey=()=>S.tab!=='ws',swelly=()=>S.tab==='sh'||S.tab==='sp',noSwell=id=>MODEL[id].v===V3,waveNow=()=>swelly()&&noSwell(S.wm)?S.sm:S.wm;
const waveId=()=>wavey()||MODEL[S.wm].pair===S.xm?waveNow():null,windId=()=>wavey()?MODEL[waveNow()].pair:S.xm;
const modelFor=m=>AIRY[m]?windId():waveId(),chosen=()=>wavey()?waveNow():S.xm;
function choose(id){
  if(MODEL[id].pair){S.wm=id;if(!noSwell(id))S.sm=id;S.xm=MODEL[id].pair;return}
  S.xm=id;const w=WAVE.find(m=>m.pair===id&&AREAS[S.area].w[m.id]);if(w&&MODEL[S.wm].pair!==id)S.wm=w.id}

/* ---------- pieces ---------- */
const cols=()=>S.full?FULL:SHORT;
const past=(d,h)=>slotMs(d,h)+3*H<now();
const fmt=(m,x)=>{const dp=M[m].dp;return x.toFixed(x>=99.95?0:x>=9.995&&dp>1?1:dp)};
const dayName=(d,short)=>{const p=parts(d);return d===today()?'Today':`${p.w} ${p.n}${short?'':' '+p.m}`};
const weekend=d=>parts(d).k>4;
const when=ms=>iso(mct(ms))===today()?hm(ms):stamp(ms);
const none='<td class="e">–</td>',APART='<span class="vh">, models far apart</span>';
const range=(lo,hi)=>lo===hi?`<span>${lo}</span>`:`<span>${lo}</span><i>–</i><span>${hi}</span>`;
function cell(m,t,dim){ // the shade follows the number as printed, so equal numbers look equal
  const k=x=>dim?'o':'k'+shade(+x,M[m].step);
  if(S.view==='one'){const id=modelFor(m),v=id&&own(id,m,t);if(v==null)return none;const x=fmt(m,v);return`<td class="${k(x)}">${filled(id,t)?'≈':''}${x}</td>`}
  const a=vals(m,t);if(!a.length)return none;
  const w=isWide(m,a),x=w?' x':'',n=` <small>${a.length}</small>${w?APART:''}`;
  if(S.view==='rng')return`<td class="${dim?'o':'p'}${x}">${range(fmt(m,Math.min(...a)),fmt(m,Math.max(...a)))}${n}</td>`;
  const v=fmt(m,mean(a));return`<td class="${k(v)}${x}">${v}${n}</td>`}
const head=(l,c)=>`<thead><tr><th scope="col">${l}</th>${c.map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead>`;
const rowHead=d=>`<th scope="row"${weekend(d)?' class="w"':''}><button data-do="day:${d}" data-k="d${d}">${dayName(d,S.full&&S.tab!=='fish')}</button></th>`;
const style=()=>(S.full?' f':'')+(S.view==='rng'||(S.full&&S.view==='avg')?' st':'')+(S.full&&S.view==='rng'?' rg':'');
const fullBtn=()=>`<button class="fd" data-do="full" data-k="full">${S.full?'04 to 13':'Full day'}</button>`;

function table(){
  const m=S.tab,dd=days(),c=cols(),one=S.view==='one',id=chosen(),st=S.G.st[id],end=one&&st&&st.use?st.f.end:0;let told=false;
  const says=S.view==='avg'?`Average of all models, ${SAY[m][0]} in ${SAY[m][1]}`:one?`${MODEL[id].name}, ${SAY[m][0]} in ${SAY[m][1]}`:`Lowest to highest model, ${SAY[m][0]} in ${SAY[m][1]}`;
  const mid=one&&dd.some(d=>c.some(h=>own(id,m,key(d,h))!=null&&filled(id,key(d,h))));
  const row=d=>{if(end&&!told&&slotMs(d,c[0])>end){told=true;return`<td class="e" colspan="${c.length}">${MODEL[id].short||MODEL[id].name} ends on ${nice(iso(mct(end)))}</td>`}return c.map(h=>cell(m,key(d,h),past(d,h))).join('')};
  return`<table class="t g${style()}"><caption class="vh">${says}, for each day and hour, Muscat time.${one?'':' The second number is how many models were used.'}</caption>${head(mid?(S.full?'≈ filled':'≈ filled in'):S.full?'Day':'Tap a day',c.map(p2))}<tbody>${dd.map(d=>`<tr data-do="day:${d}">${rowHead(d)}${row(d)}</tr>`).join('')}</tbody></table>`}

const COLS=[['all','All fish'],['tuna','Tuna, mahi'],['king','Kingfish'],['hamm','Hammour']];
const rate=(r,k)=>{const x=k==='all'?r.all:r.g[k];if(x==null)return'<td class="L">Closed</td>';const w=word(x,k==='all'?r.k:k);return`<td class="${w[0]}">${w}</td>`};
function fishTable(){
  return`<table class="t g fi"><caption class="vh">Fishing activity for each day: high, medium or low.</caption>${head('Tap a day',COLS.map(x=>x[1]))}<tbody>${days().map(d=>{const r=fish(d);return`<tr data-do="day:${d}">${rowHead(d)}${r?COLS.map(([k])=>rate(r,k)).join(''):'<td colspan="4" class="e">No wind data for this day</td>'}</tr>`}).join('')}</tbody></table>`}
const moonSays=d=>{const m=moon(slotMs(d,10)),p=phaseOn(d);return p||`${Math.round(m.lit*100)}% lit, ${trend(m.f)}`};
function fishDay(d){
  const r=fish(d);if(!r)return`<h2 class="sec">Fishing activity</h2><p class="txt">The wind forecast is missing for this day, so there is no rating.</p>`;
  return`<h2 class="sec">Fishing activity</h2><table class="t fi one"><thead><tr>${COLS.map(x=>`<th scope="col">${x[1]}</th>`).join('')}</tr></thead><tbody><tr>${COLS.map(([k])=>rate(r,k)).join('')}</tr></tbody></table>
  <p class="txt gap">Wind averages ${r.wind.toFixed(0)} km/h from 04:00 to 13:00; more wind lowers the rating. Moon: ${moonSays(d).toLowerCase()}. Tuna and mahi do best from new moon to the first half moon, kingfish on dark nights, hammour around the half moons.</p>`}

/* the line above a table: what the numbers are, or the model picker with its proof */
function proofLine(id){
  const m=MODEL[id],st=S.G.st[id],p=(st&&st.same)||{state:'none'};
  if(!st||(!st.use&&S.busy&&!st.t))return['no','Loading'];
  if(!st.use)return['bad','Left out now: '+st.why];
  if(p.state==='same')return['ok',S.tab==='pw'?`Made from ${m.own} own height and period`:swelly()?`Main swell, same as ${m.own} own file`:`Same as ${m.own} own file, checked ${when(p.at)}`];
  if(p.state==='bad')return['bad',`Differs from ${m.own} own file, see Models`];
  if(p.state==='newer')return['no','New run, not checked yet'];
  return['no','Not checked against the original']}
function caption(){
  const m=S.tab;if(m==='fish')return`<div class="cap"><p><b>Fishing activity for each day</b>${INFO}<br>A hint from the moon and the wind, not a promise.</p></div>`;
  if(S.view==='one'){const a=AREAS[S.area],L=wavey()?WAVE.filter(x=>a.w[x.id]):WIND.filter(x=>a.x[x.id]),[c,t]=proofLine(chosen());
    return`<div class="cap"><select class="sel" id="one" aria-label="Model" data-k="one">${L.map(x=>{const no=swelly()&&noSwell(x.id);return`<option value="${x.id}"${x.id===chosen()?' selected':''}${no?' disabled':''}>${x.short||x.name}${no?' (no swell)':''}</option>`}).join('')}</select><p class="same ${c}">${I[c]}<span>${t}</span></p>${fullBtn()}</div>`}
  return`<div class="cap"><p><b>${S.view==='avg'?'Average of all models':'Lowest to highest model'}, ${SAY[m][1]}</b>${INFO}<br>Small number: ${m==='ws'?'wind':'wave'} models.${KEY}gap ${M[m].wide}\u00a0${SAY[m][2]} or more.</p>${fullBtn()}</div>`}
function footnote(day){
  const m=S.tab,o=[],id=chosen(),one=S.view==='one'&&m!=='fish';
  if(!day)o.push('Tap a day for its curve, wind, tide, sun, moon and fishing.');
  if(m==='h')o.push('Wave height is the usual measure: the average of the highest third of the waves. One wave can be about twice as high.');
  if(one&&MODEL[id].six)o.push(`≈ means filled in: ${maker(MODEL[id])} gives a value only every 6 hours after day 6.`);
  if(one&&swelly())o.push('This is the model\u2019s main swell, exactly as published. Average and Low to high add up all its swells.');
  if(one&&m==='sp'&&MODEL[id].peak)o.push('GFS publishes peak periods, which are longer. They are multiplied by 0.9 before averaging.');
  if(one&&m==='pw')o.push('No model publishes power here.');
  if(!one&&swelly())o.push('Up to four models: ECMWF gives no swell here.');
  if(m==='fish')o.push('Made from the wind (04:00 to 13:00) and the moon. It has not been checked against catches in Oman.');
  return`<div class="foot"><p>${o.join(' ')}</p><p>${AREAS[S.area].name} is read ${AREAS[S.area].spot}. All times are Muscat time.</p><p><button class="ln" data-do="help" data-k="help">What the numbers mean</button></p></div>`}

/* ---------- a day ---------- */
const DAY1=[['h','Wave height','m'],['sh','Swell','m'],['sp','Swell period','s'],['pw','Power','kW/m'],['ws','Wind','km/h'],['wg','Gusts','km/h'],['wdir','Wind from',''],['wd','Waves from','']];
const DAY2=[['sd','Swell from',''],['wp','Wave period','s'],['tide','Tide level','m'],['sst','Sea temp','°C'],['rain','Rain','mm in 3 h'],['p','Pressure','hPa'],['vis','Visibility','km']];
const DP={wp:1,rain:1,p:0,vis:0};
function dayCell(m,t,dim){
  const c=dim?'o':'p',one=S.view==='one',id=modelFor(m);
  if(M[m])return cell(m,t,dim);
  if(m==='tide'){const v=level(keyMs(t));return v==null?none:`<td class="${c}">${v>=.05?'+':v<=-.05?'−':''}${Math.abs(v).toFixed(1)}</td>`}
  if(m==='sst'){const v=sstAt(t);return v==null?none:`<td class="${c}">${v.toFixed(1)}</td>`}
  const a=one?[id?own(id,m,t):null].filter(x=>x!=null):vals(m,t);if(!a.length)return none;
  const n=one?'':` <small>${a.length}</small>`,ab=one&&filled(id,t)?'≈':'';
  if(m==='wdir'||m==='wd'||m==='sd'){const x=spin(a),w=a.length>1&&x.r<.7;return`<td class="${c} dir${w?' x':''}">${a.length>1&&x.r<.3?'mixed':arrow(x.d)+PT[Math.round(x.d/22.5)%16]}${n}${w?APART:''}</td>`}
  const f=v=>(m==='vis'?v/1e3:v).toFixed(DP[m]);
  return S.view==='rng'?`<td class="${c}${m==='p'?' lg':''}">${range(f(Math.min(...a)),f(Math.max(...a)))}${n}</td>`:`<td class="${c}">${ab}${f(mean(a))}${n}</td>`}
const corner=d=>`<span class="dn">${dayName(d,S.full)}</span>`; // the day's name stays in sight while the page scrolls
function dayTable(d,rows,label){
  if(S.view==='one'&&!waveId())rows=rows.filter(([m])=>AIRY[m]||m==='tide'||m==='sst');
  return`<table class="t d${style()}"><caption class="vh">${label}, ${nice(d)}</caption>${head(corner(d),cols().map(p2))}<tbody>${rows.map(([m,n,u])=>`<tr><th scope="row">${n}${u?` <small>${m==='wp'&&S.view==='one'&&waveId()&&MODEL[waveId()].peak?'s, peak':u}</small>`:''}</th>${cols().map(h=>dayCell(m,key(d,h),past(d,h))).join('')}</tr>`).join('')}</tbody></table>`}
function beside(d){ // One model: the same hours in the agency's own file, right under ours
  const O=plain(((S.side||{}).originals||{}).models)||{},rows=[];
  for(const[m,n,u]of[['h','Wave height','m'],['sh','Swell','m'],['sp','Swell period','s'],['ws','Wind','km/h']]){
    const id=modelFor(m),w=id&&O[id]&&O[id].areas&&O[id].areas[S.area],s=id&&S.G.st[id].same;if(!w||!Array.isArray(w.t)||!w[m]||!s||(s.state!=='same'&&s.state!=='bad'))continue;
    const v=cols().map(h=>{const j=w.t.indexOf(slotMs(d,h)/H);return j<0||!num(w[m][j])||(m==='sp'&&!(w.sh[j]>0))?null:w[m][j]});if(v.some(x=>x!=null))rows.push([n,u,v.map(x=>x==null?none:`<td class="p">${fmt(m,x)}</td>`)])}
  if(!rows.length)return'';const all=rows.map(r=>r[2].join('')).join('');
  return`<h2 class="sec">The same hours in ${MODEL[waveId()||windId()].own} own file</h2><table class="t d bs${S.full?' f':''}"><caption class="vh">From the agency\u2019s own file, ${nice(d)}</caption>${head(corner(d),cols().map(p2))}<tbody>${rows.map(([n,u,v])=>`<tr><th scope="row">${n} <small>${u}</small></th>${v.join('')}</tr>`).join('')}</tbody></table><p class="txt line gap">Gaps of 0.01 m or 1 km/h are rounding.${/>0\.00</.test(all)?' 0.00: no such swell in that hour.':''}${/>–</.test(all)?' A dash: nothing to compare.':''}</p>`}
function facts(d){
  const[r,s]=sun(d,-.833),[l]=sun(d,-6),t=tides(d),j=a=>a&&a.length?a.join(', '):'–';
  return`<dl class="facts">${[['First light',l],['Sunrise, sunset',`${r}, ${s}`],['High tide, about',j(t&&t.hi)],['Low tide, about',j(t&&t.lo)],['Moon',moonSays(d)]].map(([a,b],i)=>`<div${i===4?' class="wide"':''}><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>`}
function strip(d){return`<div class="days">${days().map(x=>{const p=parts(x);return`<button data-do="day:${x}" data-k="s${x}" aria-pressed="${x===d}" aria-label="${p.w[0]} ${p.n}, ${dayName(x)}"${weekend(x)?' class="w"':''}><span>${p.w[0]}</span> <span>${p.n}</span></button>`}).join('')}</div>`}
function dayScreen(d,alone){
  const dd=days(),i=dd.indexOf(d),fishy=S.tab==='fish',one=S.view==='one',w=waveId(),x=windId();
  const lines=one?`Solid: this model${swelly()?'\u2019s main swell':''}. Dashed: average. Blue: all models.`:`Line: average of all models, ${SAY[fishy?'h':S.tab][1]}. Blue area: lowest to highest.`;
  const cap=fishy?'':alone&&one?caption()+`<p class="txt line">${lines}</p>`:`<div class="cap"><p>${lines}</p>${alone?fullBtn():''}</div>`;
  const who=one?`<p class="txt line">${w?`Waves: ${MODEL[w].name}. `:''}Wind and weather: ${MODEL[x].name}.${w?'':' It has no waves here.'}</p>`:'';
  return cap+(fishy?'':'<div class="pic" id="pic"></div>')+strip(d)+
    `<div class="dh"><button data-do="day:${dd[i-1]||''}" data-k="prev" aria-label="Day before"${i?'':' disabled'}>${I.l}</button><h2>${d===today()?'Today, ':''}${nice(d)}</h2><button data-do="day:${dd[i+1]||''}" data-k="next" aria-label="Day after"${i<dd.length-1?'':' disabled'}>${I.r}</button></div>`+
    (fishy?fishDay(d)+facts(d)+`<div class="cap"><p>Waves and wind on this day.</p>${fullBtn()}</div>`:'')+who+dayTable(d,DAY1,'Waves and wind')+(one?beside(d):'')+(fishy?'':facts(d))+dayTable(d,DAY2,'More for this day')+(fishy?'':fishDay(d))+footnote(true)}
const TICK={h:[.5,1,2,3,5,8],sh:[.5,1,2,3,5,8],sp:[3,5,8,10],pw:[2,5,10,20,50,100,200],ws:[10,20,30,50,80,120]};
function curve(){ // 16 days at once: band from lowest to highest, line for the average, and the chosen model on top
  const el=$('pic');if(!el)return;const m=S.tab,one=S.view==='one',id=one&&modelFor(m),dd=days(),W=Math.round(el.clientWidth)||384,ht=big.matches?190:Math.max(132,Math.min(172,innerHeight*.21))|0,T=10,B=ht-3,dw=W/16;
  const P=[];dd.forEach((d,i)=>FULL.forEach((h,j)=>{const a=vals(m,key(d,h));if(a.length)P.push({n:i*8+j,x:(i+h/24)*dw,v:mean(a),lo:Math.min(...a),hi:Math.max(...a),o:one?own(id,m,key(d,h)):null})}));
  if(!P.length){el.innerHTML='<p class="txt line">No numbers yet.</p>';return}
  const top=Math.max(...P.map(p=>Math.max(p.hi,p.o||0))),s=TICK[m].find(s=>3*s>=top)||Math.ceil(top/3),y=v=>(B-(B-T)*Math.min(v/(3*s),1)).toFixed(1),x=p=>p.x.toFixed(1),u=SAY[m][2];
  const runs=[];P.forEach((p,i)=>{if(!i||p.n-P[i-1].n>2)runs.push([]);runs[runs.length-1].push(p)});
  const line=(f,q=P)=>{let d='',last=-9;for(const p of q){const v=f(p);if(v==null)continue;d+=(p.n-last>2?'M':'L')+x(p)+' '+y(v);last=p.n}return d};
  const sel=dd.indexOf(S.day),lx=W-6-(sel===15?dw:0); // the scale steps aside when the last day is framed
  el.innerHTML=`<svg width="${W}" height="${ht}" viewBox="0 0 ${W} ${ht}" role="img" aria-label="${SAY[m][0]} for 16 days. ${one?`Solid line: ${MODEL[id]?MODEL[id].name:'this model'}. Dashed line`:'Line'}: average of all models. Blue area: lowest to highest model. The numbers are in the table below.">
  ${dd.map((d,i)=>weekend(d)?`<rect class="cw" x="${(dw*i).toFixed(1)}" y="${T}" width="${dw.toFixed(1)}" height="${B-T}"/>`:'').join('')}${[1,2,3].map(k=>`<path class="cg" d="M0 ${y(k*s)}H${W}"/>`).join('')}
  ${runs.map(q=>`<path class="cb${one?' lo':''}" d="${line(p=>p.hi,q)}${[...q].reverse().map(p=>`L${x(p)} ${y(p.lo)}`).join('')}Z"/>`).join('')}
  <path class="${one?'cd':'cl'}" d="${line(p=>p.v)}"/>${one?`<path class="cl" d="${line(p=>p.o)}"/>`:''}
  ${sel<0?'':`<rect class="cs" x="${(dw*sel+1).toFixed(1)}" y="1.5" width="${(dw-2).toFixed(1)}" height="${ht-3}"/>`}${[1,2,3].map(k=>`<text x="${lx.toFixed(1)}" y="${(+y(k*s)+(k<3?-4:13)).toFixed(1)}">${+(k*s).toFixed(1)} ${u}</text>`).join('')}</svg>`}

/* ---------- models, and what the numbers mean ---------- */
function versionLine(){ // read from the page that is open, so it names the code really running here
  const meta=n=>{const m=document.querySelector(`meta[name="${n}"]`);return m&&m.content.trim()||''};
  const rel=meta('release'),code=meta('version');
  if(!rel)return'';
  return`<p class="foot ver">Version ${esc(rel)}<span class="vh">, ${code?'code ':''}</span><span aria-hidden="true"> · </span>${code?esc(code):'not built'}</p>`}
function modelsScreen(){
  const G=S.G,side=S.side||{},sc=side.score&&plain(side.score.models)&&num(side.score.avg)?side.score:null,v=side.status&&num(side.status.at)?side.status:null,all=[...WAVE,...WIND].map(m=>G.st[m.id]),can=all.filter(s=>!s.none),use=can.filter(s=>s.use);
  const best=sc&&WAVE.filter(m=>num(sc.models[m.id])).sort((a,b)=>sc.models[a.id]-sc.models[b.id])[0];
  const row=m=>{const s=G.st[m.id],f=s.f,p=s.same||{state:'none'},off=sc&&num(sc.models[m.id])?sc.models[m.id]:0,was=v&&plain(v.models)&&v.models[m.id];
    const ic=!s.use?(s.none||s.wait?I.no:I.bad):p.state==='bad'?I.bad:p.state==='same'?I.ok:I.no;
    const chk=!s.use?`<span class="${s.none||s.wait?'':'bad'}">${s.why}</span>`:p.state==='bad'?`<span class="bad">Differs from ${m.own} file</span>`:p.state==='same'?`<span>Same as ${m.own} file</span>`:p.state==='newer'?'<span>New run, not checked yet</span>':'<span>Not checked against the original</span>';
    const more=[`Made by ${BY[maker(m)]||maker(m)}`];if(s.use){if(p.state==='same')more.push(`${p.n} numbers compared at ${when(p.at)}`);if(p.state==='bad')more.push(p.note?esc(p.note):`${p.off} of ${p.n} numbers differ, compared at ${when(p.at)}`);if(p.state==='newer'||p.state==='older')more.push(was&&was.state==='same'?`At the last check, ${when(was.at)}, they were the same`:`Last file read ${when(p.read)}`)}
    if(f){more.push(`Covers until ${nice(iso(mct(f.end)))}`);if(f.part&&f.long)more.push(`This run reaches ${nice(iso(mct(f.part)))}; later days come from the ${stamp(f.long)} run`)}
    if(s.use)more.push(...s.notes);
    return`<li><details><summary>${ic}<b>${m.name}</b><span class="r">${f?(f.run?stamp(f.run):'Time unknown'):''}</span>${I.go}${chk}<span class="r">${off?`off by ${off.toFixed(2)} m`:''}</span></summary><p>${more.join('. ')}.</p></details></li>`};
  return`<div class="page"><h1>Models: ${use.length} of ${can.length} in use</h1><p class="txt">On the right: when the forecast was made. A tick: its numbers here equal the agency\u2019s own file. A dash: not compared yet, often because the forecast is new. Tap a model for more.</p>
  <h2 class="sec">Waves</h2>${sc?`<p class="txt gapb">\u201cOff by\u201d: how far it usually was from waves measured by satellite off Muscat in the last ${sc.days} days, in the first hours of a forecast. Days ahead are less sure. Closest: ${best.name}. All six averaged: ${sc.avg.toFixed(2)} m.</p>`:''}<ul class="ml">${WAVE.map(row).join('')}</ul>
  <h2 class="sec">Wind and weather</h2><ul class="ml">${WIND.map(row).join('')}</ul>
  <h2 class="sec">How they are checked</h2><p class="txt">At every refresh each model is tested: right place, right time, right units, possible values, and new enough. One that fails is left out, and the reason is shown here. The km after a name is the size of the squares the model works with.</p>
  ${v?`<p class="txt">Several times a day a robot opens this page like a phone. Last visit ${when(v.at)}: ${esc(v.note)}.</p>`:''}
  <button class="big" data-do="help" data-k="help">What the numbers mean</button>${versionLine()}</div>`}
function helpScreen(){
  const m=S.tab==='fish'?'h':S.tab,st=M[m].step,a=AREAS[S.area];
  return`<div class="page"><h1>What the numbers mean</h1>
  <p class="txt">Shades for ${SAY[m][0]}, from this number up, in ${SAY[m][1]}:</p><div class="scale">${st.map((s,i)=>`<span class="k${i}">${s}</span>`).join('')}</div>
  <dl class="hl">${[['Small number','How many models were averaged or compared: up to 6 for waves, 4 for swell, 6 for wind. Models look ahead for different lengths of time, so it gets smaller towards the last days. At Al Sifah the two GFS wave models read the same NOAA point, so they are equal there.'],
  [KEY+'Pink corner','The lowest and the highest model are far apart: 0.5 m for height and swell, 3 s for period, 3 kW for power, 12 km/h for wind and 20 km/h for gusts, or more. On an arrow: the models point different ways.'],
  ['Grey numbers','This hour has passed.'],['≈ and –','≈ means the agency gives a value only every 6 hours that far ahead, and this hour is filled in between. A dash means there is no number. The live service also leaves out each model\u2019s very last hour.'],
  ['Height','The usual measure for waves: the average of the highest third, wind waves and swell together. One wave can be about twice as high.'],
  ['Swell','Waves that have travelled here from farther away. Average and Low to high add up all swells of a model, so the number can be higher than \u201cSwell 1\u201d in other apps. One model shows its main swell exactly as published. ECMWF gives no swell here.'],
  ['Period','Seconds between one swell wave and the next. The same height with a longer period means longer, smoother waves. GFS publishes peak periods, which are longer; they are multiplied by 0.9 before averaging. For wave period and power, all its separate waves are weighed together first.'],
  ['Power','How much energy the waves carry, worked out from height and period (0.49 × height² × period, in kW for each metre). Twice the height means four times the power.'],
  ['Wind and gusts','Wind is the average speed 10 metres above the sea; gusts are the short, stronger blows. GFS gusts come from a coarser NOAA file, at Al Sifah from a point 20 km out, so a GFS gust can be lower than its wind. Arrows point where the wind or sea is heading; the letters say where it comes from.'],
  ['Tide','Worked out in the page from ten months of readings at the Qurayyat tide gauge, so it needs no signal. Against the gauge in December, half the times were within 10 minutes and nine in ten within 20. Heights are above or below the average sea level, and weather can move them.'],
  ['Where it is read',`${a.name}: ${a.spot}. Each model uses its closest real sea point, up to 11 km away.`],
  ['Fishing activity','Each fish group gets its own rating, then the groups are averaged. Wind between 04:00 and 13:00 counts for half and the moon for the other half. High and Low are the best and worst 30% of days in a full year of Al Sifah sea wind and moon. It has not been checked against catches in Oman.'],
  ['What the rating rests on','<a href="https://www.sciencedirect.com/science/article/abs/pii/S0165783607001634">Tuna and mahi</a> were caught best from new moon to first half moon, <a href="https://www.mdpi.com/2410-3888/10/6/257">kingfish</a> on dark nights, and a <a href="https://repository.library.noaa.gov/view/noaa/59593/noaa_59593_DS1.pdf">close relative of hammour</a> around the half moons. <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC2878315/">Calmer water went with better yellowfin catches</a>. These studies come from Australia, Vietnam and the Gulf of Mexico, and the moon effects are small. Not part of the rating, but useful to know: feeding usually peaks around first light and dusk, kingfish catches peaked near 27\u00a0°C in one study, and hammour prefers about 24 to 29\u00a0°C.'],
  ['Where the data comes from','<a href="https://open-meteo.com/">Open-Meteo</a> (CC BY 4.0), which passes on the forecasts of ECMWF, NOAA, DWD, M\u00e9t\u00e9o-France, the UK Met Office and Environment Canada. MFWAM also uses Copernicus Marine Service information. Tide gauge: IOC Sea Level Station Monitoring Facility. Forecasts can be wrong.']].map(([a,b])=>`<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>${versionLine()}</div>`}

/* ---------- putting it on screen ---------- */
function notice(){
  notice.quiet=false;
  const D=S.data[S.area]||{m:{}},G=S.G,L=[...WAVE,...WIND].map(m=>G.st[m.id]),use=L.filter(s=>s.use),out=L.filter(s=>!s.use&&!s.none&&!s.wait),o=[];
  if(S.slow&&S.busy){const t=Math.min(...use.filter(s=>s.t).map(s=>s.t));return'Weak signal. Still trying.'+(use.length&&t<S.began?` This is the copy from ${when(t)}.`:'')}
  if(G.clock)o.push('Your phone\u2019s date looks wrong, so the forecast service\u2019s date is used instead.');
  if(!use.length)return o.concat(D.tried&&!S.busy?'Could not reach the forecast service. Check your connection, then press Refresh.':[]).join(' ');
  const loud=()=>{notice.quiet=false},old=t=>Date.now()-t>18*H?' It is out of date.':'',src=use.some(s=>s.notes.some(x=>/own copy/.test(x)));
  if(!S.busy&&D.tried&&D.t!==D.tried&&!src){const t=Math.min(...use.filter(s=>s.t).map(s=>s.t));return o.concat(`No connection. This is the saved copy from ${stamp(t)}.${old(t)}`).join(' ')}
  notice.quiet=!o.length;
  if(!S.busy)for(const[n,t,s]of G.behind){if(!s||Date.now()-t>9*H)loud();o.push(s?`The live service did not answer for ${n}: this is the site\u2019s own copy from ${when(t)}.${old(t)}`:`Could not refresh ${n}. Showing the saved copy from ${stamp(t)}.${old(t)}`)}
  if(G.oldAll)loud(),o.push('Warning: the forecast service has not updated, so this data is out of date.');
  const bad=use.filter(s=>s.same&&s.same.state==='bad');
  if(bad.length&&!S.busy)loud(),o.push(`${bad.map(s=>s.m.name).join(' and ')} ${bad.length>1?'do':'does'} not match the owner\u2019s own file. See Models.`);
  if(out.length&&!S.busy){loud();const w=out.filter(s=>WAVE.includes(s.m)).length,x=out.length-w,t=(n,k)=>n?`${n} ${k} model${n>1?'s':''}`:'';o.push(`${[t(w,'wave'),t(x,'wind')].filter(Boolean).join(' and ')} left out. See Models for the reason.`)}
  const v=(S.side||{}).status; // the robot's last visit: said only when nothing more important is
  if(!S.busy&&!o.length&&v&&num(v.at)){if(Date.now()-v.at>26*H)o.push(`The automatic checks have not run since ${when(v.at)}.`);else if(v.ok===false)o.push(`The automatic check at ${when(v.at)} found something wrong. See Models.`)}
  return o.join(' ')}
function progress(){ // the small line under the area name: always the time of the last refresh
  const wt=WAVE.map(m=>S.G.st[m.id]).filter(s=>s&&s.use&&s.t).map(s=>s.t);
  $('when').textContent=S.flash||(wt.length?'Refreshed '+stamp(Math.min(...wt)):S.busy?`Loading ${S.step}`:'Not loaded yet')}
function draw(){
  if(!S.G)return;const p=S.page,wide=big.matches,side=p==='models'||p==='help',dd=days(),fishy=S.tab==='fish';
  if(!dd.includes(S.day))S.day=dd[0];
  for(const k of['wm','sm'])if(!AREAS[S.area].w[S[k]])S[k]=MODEL[S[k]].twin||'ncep_gfswave016';
  const a=document.activeElement,k=a&&a.dataset?a.dataset.k||a.dataset.do:'';
  progress();$('area').value=S.area;$('back').hidden=!(side||(p==='day'&&!wide));$('refresh').classList.toggle('on',S.busy);
  const can=[...WAVE,...WIND].map(m=>S.G.st[m.id]).filter(s=>!s.none),use=can.filter(s=>s.use),sure=!S.busy||use.length===can.length;
  // the mark at the top: a tick only when every model is there and equals its owner's own file; a dash while some are not compared yet; ! when one differs or is left out
  const at=x=>use.filter(s=>(s.same||{}).state===x).length,same=at('same'),bad=at('bad'),out=can.length-use.length,all=`${can.length} models<br>`;
  const[ic,says]=!sure||!use.length?[sure?I.bad:I.no,`${use.length} of ${can.length}<br>models`]:bad?[I.bad,`${all}${bad} differ${bad>1?'':'s'}`]:out?[I.bad,`${all}${out} left out`]:same===can.length?[I.ok,all+'all checked']:[I.no,`${all}${same} checked`];
  $('mod').className='mod'+(ic===I.bad?' late':'');$('mod').innerHTML=`${ic}<span>${says}</span>${I.go}`;
  $('tabs').hidden=side;$('tabs').innerHTML=TABS.map(([i,n])=>`<button data-do="tab:${i}" data-k="t${i}"${i===S.tab?' aria-current="true"':''}>${n}</button>`).join('');
  $('views').hidden=side;$('views').innerHTML=fishy&&p!=='day'&&!wide?`<p>${season(today())}</p>`:VIEWS.map(([i,n])=>`<button data-do="view:${i}" data-k="v${i}" aria-pressed="${i===S.view}">${n}</button>`).join('');
  const list=()=>caption()+(fishy?fishTable():table());
  $('main').innerHTML=`<h1 class="vh">Muscat sea forecast, ${AREAS[S.area].name}</h1>`+(p==='models'?modelsScreen():p==='help'?helpScreen():wide?`<div class="duo"><section>${list()}${fishy?`<p class="foot">${season(today())}</p>`:''}</section><section>${dayScreen(S.day,false)}</section></div>`:p==='day'?dayScreen(S.day,true):list()+footnote());
  if(side)$('main').querySelector('h1.vh').remove();
  curve();const say=notice();$('msg').textContent=say;$('msg').className=notice.quiet?'quiet':'';
  document.title=`${p==='models'?'Models':p==='help'?'What the numbers mean':(p==='day'?nice(S.day)+', ':'')+AREAS[S.area].name}: Muscat sea forecast`;
  if(k&&document.activeElement===document.body){const e=[...document.querySelectorAll('[data-k],[data-do]')].find(e=>e.dataset.k===k)||[...document.querySelectorAll('[data-do]')].find(e=>e.dataset.do===k);if(e)e.focus({preventScroll:true})}}

/* ---------- moving around: the phone's own back button works ---------- */
function route(){const h=location.hash.slice(1),d=/^\d{4}-\d\d-\d\d$/.test(h);S.page=d?'day':h==='models'||h==='help'?h:'';if(d)S.day=h}
function go(h,swap){const u=h?'#'+h:location.pathname+location.search,was=S.page;if(!was)S.y=scrollY;history[swap?'replaceState':'pushState']({in:swap?(history.state||{}).in:1},'',u);route();draw();if(S.page!==was){scrollTo(0,0);$('main').focus({preventScroll:true})}}
const back=()=>history.state&&history.state.in?history.back():(go('',true),scrollTo(0,0));
addEventListener('popstate',()=>{route();draw();scrollTo(0,S.page?0:S.y)});
if('scrollRestoration'in history)history.scrollRestoration='manual';
const DO={
  tab:v=>{S.tab=v;draw()},view:v=>{S.view=v;draw()},full:()=>{S.full=!S.full;draw()},
  day:v=>{if(!v)return;S.day=v;if(big.matches&&S.page!=='day')draw();else go(v,S.page==='day')},
  models:()=>go('models',S.page==='models'||S.page==='help'),help:()=>go('help',S.page==='models'||S.page==='help'),back};
document.addEventListener('click',e=>{const b=e.target.closest('[data-do]');if(b&&!b.disabled){const i=b.dataset.do.indexOf(':'),f=i<0?b.dataset.do:b.dataset.do.slice(0,i);DO[f](i<0?'':b.dataset.do.slice(i+1));return}
  const p=e.target.closest('#pic');if(p){const r=p.getBoundingClientRect(),d=days()[Math.min(15,Math.max(0,Math.floor((e.clientX-r.left)/r.width*16)))];if(d)DO.day(d)}});
document.addEventListener('change',e=>{if(e.target.id==='one'){choose(e.target.value);draw()}});
$('area').onchange=e=>{S.area=e.target.value;load(S.area)};
const flash=t=>{S.flash=t;progress();setTimeout(()=>{S.flash='';progress()},2e3)};
$('refresh').onclick=()=>{if(S.busy)return;const D=S.data[S.area]||{};if(!window.FAST&&D.t&&D.t===D.tried&&Date.now()-D.t<6e4&&Date.now()>=D.t)return flash('Already up to date');load(S.area)};
let dayShown=today(),slot=0;
const stale=()=>{if(document.hidden||S.busy)return;const t=(S.data[S.area]||{}).tried||0,h=Math.floor(Date.now()/H);if(Date.now()-t>18e5||Date.now()<t)load(S.area);else if(dayShown!==today()||h!==slot){dayShown=today();slot=h;draw()}};
document.addEventListener('visibilitychange',stale);addEventListener('online',()=>{if(!S.busy)load(S.area)});setInterval(stale,6e4);
big.addEventListener('change',draw);let rs;addEventListener('resize',()=>{clearTimeout(rs);rs=setTimeout(curve,120)});
route();load(S.area);
if('serviceWorker'in navigator&&isSecureContext&&/^http/.test(location.protocol))navigator.serviceWorker.register('sw.js').catch(()=>{});
window.SEA={S,vals,own,filled,level,sstAt,fish,season,moon,sun,tides,mean,spin,days,key,keyMs,load,judge,draw,WAVE,WIND,AREAS,MODEL}; // for checking numbers in the browser console
