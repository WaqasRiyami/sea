/* The engine: gets every model, tests it, and works out the numbers. Nothing in this file draws. */
const $=i=>document.getElementById(i);
/* ---------- areas and the exact sea point used for each model ----------
   Points were chosen one by one: the closest grid point where that model really has sea.
   A model missing from the list has no sea point near that area and is not used there.
   late and by: how many minutes after Qurayyat the tide turns there, and how large it is against Qurayyat. */
const AREAS={
  sifah:{name:'Al Sifah',lat:23.43,lon:58.825,spot:'about 4 km off the Sifah marina',late:4,by:1.03,
    fill:['ncep_gfswave025'],w:{ecmwf_wam:[23.4446,58.8644],ecmwf_wam025:[23.5,58.75],ncep_gfswave016:[23.5,58.8333],ncep_gfswave025:[23.5,58.75],gwam:[23.5,58.75],meteofrance_wave:[23.4583,58.875]},
    x:{ecmwf_ifs:[23.4446,58.8644],gfs_global:[23.4884,58.8281],icon_global:[23.4919,58.7863],meteofrance_arpege_world:[23.5,58.75],ukmo_global_deterministic_10km:[23.4375,58.7812],gem_global:[23.4,58.8]}},
  fahl:{name:'Al Fahl',lat:23.69,lon:58.51,spot:'beside Al Fahl Island, off Mina Al Fahl',late:9,by:1.06,
    w:{ecmwf_wam:[23.6555,58.481],ecmwf_wam025:[23.75,58.5],ncep_gfswave016:[23.6667,58.5],ncep_gfswave025:[23.75,58.5],gwam:[23.75,58.5],meteofrance_wave:[23.7917,58.5417]},
    x:{ecmwf_ifs:[23.6555,58.481],gfs_global:[23.7227,58.4766],icon_global:[23.6823,58.5931],meteofrance_arpege_world:[23.75,58.5],ukmo_global_deterministic_10km:[23.625,58.5],gem_global:[23.7,58.5]}},
  qurayyat:{name:'Qurayyat',lat:23.29,lon:58.96,spot:'just off the Qurayyat coast',late:0,by:1,
    w:{ecmwf_wam:[23.304,58.9297],ecmwf_wam025:[23.25,59],ncep_gfswave016:[23.3333,59],gwam:[23.25,59],meteofrance_wave:[23.375,58.9583]},
    x:{ecmwf_ifs:[23.304,58.9297],gfs_global:[23.2541,58.9453],icon_global:[23.3381,58.8894],meteofrance_arpege_world:[23.25,59],ukmo_global_deterministic_10km:[23.25,58.9219],gem_global:[23.25,58.95]}}};
const V3='wave_height,wave_direction,wave_period',SW='swell_wave_height,swell_wave_direction,swell_wave_period',SW2='secondary_swell_wave_height,secondary_swell_wave_direction,secondary_swell_wave_period';
const WW='wind_wave_height,wind_wave_period',SW3='tertiary_swell_wave_height,tertiary_swell_wave_direction,tertiary_swell_wave_period';
/* len = hours a full run covers. old = hours after which that run is too old to use.
   peak = publishes peak periods, which are converted to average periods so models can be compared.
   six = after this many hours the owner gives a value only every 6 hours; the hours between are filled in by the service. */
const WAVE=[
  {id:'ecmwf_wam',name:'ECMWF 9\u00a0km',short:'ECMWF 9\u00a0km',own:'ECMWF\u2019s',file:'ecmwf_wam',len:360,old:34,six:144,v:V3,twin:'ecmwf_wam025',pair:'ecmwf_ifs'},
  {id:'ecmwf_wam025',name:'ECMWF 25\u00a0km',short:'ECMWF 25\u00a0km',own:'ECMWF\u2019s',file:'ecmwf_wam025',len:360,old:34,six:144,v:V3,twin:'ecmwf_wam',pair:'ecmwf_ifs'},
  {id:'ncep_gfswave016',name:'GFS Wave 16\u00a0km',short:'GFS 16\u00a0km',own:'NOAA\u2019s',file:'ncep_gfswave016',len:384,old:26,peak:1,v:[V3,WW,SW,SW2,SW3],twin:'ncep_gfswave025',pair:'gfs_global'},
  {id:'ncep_gfswave025',name:'GFS Wave 25\u00a0km',short:'GFS 25\u00a0km',own:'NOAA\u2019s',file:'ncep_gfswave025',len:384,old:26,peak:1,v:[V3,WW,SW,SW2,SW3],twin:'ncep_gfswave016',pair:'gfs_global'},
  {id:'gwam',name:'DWD GWAM 25\u00a0km',short:'GWAM 25\u00a0km',own:'DWD\u2019s',file:'dwd_gwam',len:174,old:31,v:[V3,SW],pair:'icon_global'},
  {id:'meteofrance_wave',name:'MFWAM 8\u00a0km',short:'MFWAM 8\u00a0km',own:'M\u00e9t\u00e9o-France\u2019s',file:'meteofrance_wave',len:240,old:39,v:[V3,SW,SW2],pair:'meteofrance_arpege_world'}];
const XV='wind_speed_10m,wind_gusts_10m,wind_direction_10m,pressure_msl,precipitation,visibility';
const WIND=[
  {id:'ecmwf_ifs',name:'ECMWF',own:'ECMWF\u2019s',file:'ecmwf_ifs',len:360,old:34,six:144},
  {id:'gfs_global',name:'GFS',own:'NOAA\u2019s',file:'ncep_gfs013',len:384,old:26},
  {id:'icon_global',name:'ICON',own:'DWD\u2019s',file:'dwd_icon_global_native',len:180,old:31},
  {id:'meteofrance_arpege_world',name:'ARPEGE',own:'M\u00e9t\u00e9o-France\u2019s',file:'meteofrance_arpege_world025',len:102,old:31},
  {id:'ukmo_global_deterministic_10km',name:'UK Met Office',own:'the UK\u2019s',file:'ukmo_global_deterministic_10km',len:168,old:34,six:144},
  {id:'gem_global',name:'GEM Canada',own:'Canada\u2019s',file:'cmc_gem_gdps_15km',len:240,old:33}];
const MODEL=Object.fromEntries([...WAVE,...WIND].map(m=>[m.id,m]));
const DAYS=16,FULL=[1,4,7,10,13,16,19,22],SHORT=[4,7,10,13],H=36e5;
// step = lower edges of the seven shades; wide = the corner shows when lowest and highest are at least this far apart
const M={
  h:{dp:2,step:[0,.5,.75,1,1.25,1.5,2],wide:.5},
  sh:{dp:2,step:[0,.25,.5,.75,1,1.25,1.5],wide:.5},
  sp:{dp:1,step:[0,4,5,6,7,9,11],wide:3},
  pw:{dp:1,step:[0,1,2,4,7,11,16],wide:3},
  ws:{dp:0,step:[0,10,15,20,25,30,40],wide:12},
  wg:{dp:0,step:[0,10,15,20,25,30,40],wide:20}};
const S={area:'sifah',data:{},meta:null,side:null,G:null,tok:0,busy:false,slow:false,began:0,all:null,shift:0,step:''};

/* ---------- time, always Muscat (UTC+4) ---------- */
const WD=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'],MO=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const p2=n=>String(n).padStart(2,'0');
const mct=ms=>new Date(ms+4*H);
const iso=d=>d.toISOString().slice(0,10);
const addDay=(s,n)=>iso(new Date(Date.parse(s+'T00:00Z')+n*24*H));
const now=()=>Date.now()+S.shift*24*H;
const today=()=>addDay(iso(mct(Date.now())),S.shift);
const parts=s=>{const d=new Date(s+'T00:00Z');return{w:WD[d.getUTCDay()],n:d.getUTCDate(),m:MO[d.getUTCMonth()],mi:d.getUTCMonth(),k:d.getUTCDay()}};
const nice=s=>{const p=parts(s);return`${p.w} ${p.n} ${p.m}`};
const hm=ms=>{const d=mct(ms);return p2(d.getUTCHours())+':'+p2(d.getUTCMinutes())};
const stamp=ms=>`${nice(iso(mct(ms)))}, ${hm(ms)}`;
const key=(d,h)=>`${d}T${p2(h)}:00`;
const keyMs=k=>Date.parse(k+'Z')-4*H;
const slotMs=(d,h)=>keyMs(key(d,h));
const keyOf=ms=>{const d=mct(ms);return`${iso(d)}T${p2(d.getUTCHours())}:00`};
const days=()=>Array.from({length:DAYS},(_,i)=>addDay(today(),i));

/* ---------- fetching: every model on its own, a few at once ---------- */
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function once(u,free){ // free: this site's own small files, not bound to the time limit of the visit
  // no-cache: a browser's old copy of a run record would make a new forecast look different from the owner's file
  const c=new AbortController(),end=()=>c.abort(),t=setTimeout(end,free?1e4:2e4),all=free?null:S.all;
  if(all){if(all.signal.aborted){clearTimeout(t);throw Object.assign(new Error('out of time'),{again:0})}all.signal.addEventListener('abort',end)}
  try{const r=await fetch(u,{signal:c.signal,cache:'no-cache'});let j;try{j=await r.json()}catch{throw Object.assign(new Error('unreadable answer'),{again:1})}
    if(!r.ok||j.error)throw Object.assign(new Error(String(j.reason||'HTTP '+r.status)),{again:r.status>=500||(r.status===429&&!/daily|hourly/i.test(j.reason||''))});return j}
  catch(e){if(e.again===undefined)e.again=1;throw e}finally{clearTimeout(t);if(all)all.signal.removeEventListener('abort',end)}
}
const get=u=>once(u).catch(async e=>{if(!e.again)throw e;await wait(window.FAST||1500);return once(u)});
async function pool(jobs,n,tick){const out=[];let i=0;await Promise.all(Array.from({length:n},async()=>{while(i<jobs.length){const k=i++;try{out[k]={ok:await jobs[k]()}}catch(e){out[k]={err:e.message||'failed'}}tick&&tick()}}));return out}
const q=(p,sel)=>`latitude=${p[0]}&longitude=${p[1]}&cell_selection=${sel}&timezone=Asia%2FMuscat&forecast_days=${DAYS}`;
const SEAS='https://marine-api.open-meteo.com/',AIR='https://api.open-meteo.com/';
const slim=j=>({latitude:j.latitude,longitude:j.longitude,utc_offset_seconds:j.utc_offset_seconds,hourly_units:j.hourly_units,hourly:j.hourly});
const getWave=(a,m)=>get(`${SEAS}v1/marine?${q(a.w[m.id],'nearest')}&models=${m.id}&hourly=${m.v}`).then(slim);
const getWind=(a,m)=>get(`${AIR}v1/forecast?${q(a.x[m.id],'sea')}&models=${m.id}&hourly=${XV}`).then(slim);
const getSea=a=>get(`${SEAS}v1/marine?${q([a.lat,a.lon],'sea')}&hourly=sea_surface_temperature`).then(slim);
const getRun=(host,m)=>once(`${host}data/${m.file}/static/meta.json`).then(j=>({run:j.last_run_initialisation_time*1e3,got:j.last_run_availability_time*1e3,end:j.data_end_time*1e3,every:j.update_interval_seconds*1e3}));
const store={get(k){try{return JSON.parse(localStorage.getItem('sea3:'+k))}catch{return null}},set(k,v){try{localStorage.setItem('sea3:'+k,JSON.stringify(v))}catch{}}};
// files this site keeps for itself: the owners' own numbers, a spare copy of every model, the report card and the last automatic visit
const plain=o=>o&&typeof o==='object'&&!Array.isArray(o)?o:null;
const mine=n=>once(`data/${n}.json`,1).then(plain).catch(()=>null);

async function load(area){
  const tok=++S.tok,a=AREAS[area];
  if(!S.data[area]){const o=plain(store.get(area));S.data[area]=o&&plain(o.m)?o:{m:{}}}
  if(!S.meta)S.meta=plain(store.get('meta'))||{};
  if(!S.side){const o=plain(store.get('side'))||{};S.side={originals:plain(o.originals),score:plain(o.score),status:plain(o.status)}}
  const D=S.data[area],wm=WAVE.filter(m=>a.w[m.id]),xm=WIND.filter(m=>a.x[m.id]),n=wm.length+xm.length+1;let done=0;
  const all=S.all=new AbortController(),clocks=[setTimeout(()=>{if(tok===S.tok){S.slow=true;draw()}},8e3),setTimeout(()=>all.abort(),3e4)]; // after 8 seconds say so, after 30 stop
  S.busy=true;S.slow=false;S.began=Date.now();S.step='';judge();draw();
  const tick=()=>{done++;if(tok===S.tok){S.step=`${done} of ${n}`;progress()}};
  const got=new Set(),put=(k,x,t)=>{const r=D.m[k]||{};if(x.ok)got.add(k);D.m[k]=x.ok?{t,raw:x.ok}:{...r,err:x.err,tried:t}};
  let spare;const fill=async(list,r)=>{ // no answer for some models: use this site's spare copy where it is newer than the phone's
    if(!r.some(x=>!x.ok))return;const B=await(spare=spare||mine('backup'));if(!B||!B.areas||!B.areas[area]||!Array.isArray(B.time))return;
    list.forEach((m,i)=>{const b=B.areas[area][m.id],r0=D.m[m.id]||{};if(!r[i].ok&&b&&B.made>(r0.t||0))D.m[m.id]={t:B.made,raw:{...b,hourly:{time:B.time,...b.hourly}},err:r[i].err,src:1,run:(B.runs||{})[m.file]}})};
  const side=Promise.all(['originals','score','status'].map(mine)).then(([o,s,v])=>{if(o)S.side.originals=o;if(s)S.side.score=s;if(v)S.side.status=v;store.set('side',S.side)});
  const runs=pool([...WAVE.map(m=>()=>getRun(SEAS,m)),...WIND.map(m=>()=>getRun(AIR,m))],4).then(r=>r.forEach((x,i)=>{const m=[...WAVE,...WIND][i];if(x.ok&&x.ok.run>0)S.meta[m.file]=x.ok}));
  const group=async(list,jobs,at)=>{const r=await pool(jobs,at,tick),t=Date.now();list.forEach((m,i)=>put(m.id,r[i],t));await fill(list,r);await runs;return{r,t}};
  const waves=group(wm,wm.map(m=>()=>getWave(a,m)),3).then(async g=>{await side;if(tok===S.tok){judge();draw()}return g});
  const wind=group([...xm,{id:'sea'}],[...xm.map(m=>()=>getWind(a,m)),()=>getSea(a)],3);
  const both=await Promise.all([waves,wind]),t=Math.max(...both.map(g=>g.t));await side;clocks.forEach(clearTimeout);
  for(const k of got)D.m[k].t=t; // one visit, one time
  D.tried=t;if(both.some(g=>g.r.some(x=>x.ok)))D.t=t;
  store.set(area,D);store.set('meta',S.meta);
  if(tok!==S.tok)return;
  S.busy=S.slow=false;S.step='';judge();draw()}

/* ---------- testing each model before it may count ---------- */
const km=(a,b,c,d)=>Math.hypot((a-c)*111,(b-d)*102);
class Bad extends Error{}
let proven=null; // nearly every answer carries the same list of hours: it is proven once, after that only compared
function hours(T){
  if(proven&&proven.T.length===T.length&&T.every((t,i)=>t===proven.T[i]))return proven.ix;
  if(!/T00:00$/.test(T[0])||T.some((t,i)=>i&&keyMs(t)-keyMs(T[i-1])!==H))throw new Bad('times out of order');
  const ix=Object.fromEntries(T.map((t,i)=>[t,i]));proven={T,ix};return ix}
function frame(j,units){ // is this a complete, correctly timed answer in the right units?
  const h=j&&j.hourly,T=h&&h.time;
  if(!Array.isArray(T)||T.length<24*DAYS)throw new Bad('incomplete answer');
  if(j.utc_offset_seconds!==14400)throw new Bad('wrong time zone');
  const ix=hours(T);
  for(const k in units)if(h[k]&&j.hourly_units&&j.hourly_units[k]!==units[k]&&j.hourly_units[k]!=='undefined')throw new Bad(`unexpected unit for ${k.replace(/_/g,' ')}`);
  return{h,T,ix,n:T.length}}
const num=x=>typeof x==='number'&&isFinite(x);
function stuck(a,b){let r=1,m=1;for(let i=1;i<a.length;i++){r=a[i]!=null&&a[i]===a[i-1]&&b[i]===b[i-1]?r+1:1;if(r>m)m=r}return m}
const lastOf=a=>{let i=a.length-1;while(i>=0&&a[i]==null)i--;return i};
function place(j,p,notes){const d=km(j.latitude,j.longitude,p[0],p[1]);if(!(d<=30))throw new Bad('answered for a different place');if(d>4)notes.push(`Point moved ${Math.round(d)} km`)}
function cleanWave(m,j,p){
  const notes=[],f=frame(j,{wave_height:'m',wave_period:'s',swell_wave_height:'m',swell_wave_period:'s'}),{h,n}=f;place(j,p,notes);
  const A=k=>Array.isArray(h[k])&&h[k].length===n?h[k]:new Array(n).fill(null),raw=A('wave_height'),per=A('wave_period'),dir=A('wave_direction');
  const got=raw.filter(num).length;if(!got)throw new Bad('sent no wave data');
  if(raw.filter(x=>x===0).length>got/2)throw new Bad('has no sea at this point');
  const PF=m.peak?.9:1,parts=['wind_wave','swell_wave','secondary_swell_wave','tertiary_swell_wave'].map(k=>[A(k+'_height'),A(k+'_period'),A(k+'_direction')]);
  const hasSwell=parts[1][0].some(num),o={...f,h:[],per:[],dir:[],sh:[],sp:[],sd:[],pw:[],own:{h:[],per:[],dir:[],sh:[],sp:[],sd:[]}};let bad=0;
  const ok=(x,a,b)=>{if(!num(x))return null;if(x<a||x>b){bad++;return null}return x};
  for(let i=0;i<n;i++){
    const H0=raw[i]===0?null:ok(raw[i],.01,20);let P0=null,P1=null,D0=null,sh=null,sp=null,sd=null;const me=[null,null,null];
    if(H0!=null){
      P0=P1=per[i]===0?null:ok(per[i],.5,30);D0=ok(dir[i],0,360);
      if(m.peak&&P0!=null){let e=0,w=0;for(const[a,b]of parts)if(num(a[i])&&a[i]>0&&num(b[i])&&b[i]>0){e+=a[i]**2*b[i];w+=a[i]**2}P0=PF*(w>.5*H0*H0?e/w:P0)}
      if(hasSwell){let e=0,w=0,big=0;for(const[a,b,c]of parts.slice(1)){const x=a[i];if(!num(x)||x<=0)continue;if(x>20){bad++;continue}if(num(b[i])&&b[i]>0&&b[i]<=30){e+=x*x*b[i]}w+=x*x;if(x>big&&num(c[i])){big=x;sd=c[i]}}
        if(num(parts[1][0][i])){sh=Math.sqrt(w);sp=w&&e?PF*e/w:null;if(sh>H0*1.15+.15)bad++;
          const[a,b,c]=parts[1].map(x=>x[i]);if(a>=0&&a<=20){me[0]=a;if(a>0&&num(b)&&b>0&&b<=30)me[1]=b;if(a>0&&num(c)&&c>=0&&c<=360)me[2]=c}}}
    }
    o.h.push(H0);o.per.push(P0);o.dir.push(D0);o.sh.push(sh);o.sp.push(sp);o.sd.push(sd);o.pw.push(H0!=null&&P0!=null?.49*H0*H0*P0:null);
    ['h','per','dir'].forEach((k,z)=>o.own[k].push([H0,P1,D0][z]));['sh','sp','sd'].forEach((k,z)=>o.own[k].push(me[z]))} // own = as the owner publishes it
  if(bad>got*.02)throw new Bad('sent impossible values');if(bad)notes.push(`${bad} odd value${bad>1?'s':''} ignored`);
  if(stuck(o.h,o.per)>=24)throw new Bad('is stuck on the same values');
  const bad0=bad;o.last=lastOf(o.h);const holes=o.h.slice(0,o.last).filter(x=>x==null).length;if(holes>o.last*.1)throw new Bad('has large gaps');if(holes>bad0)notes.push(`${holes-bad0} hour${holes-bad0>1?'s':''} missing`);
  o.swell=hasSwell;o.notes=notes;return o}
function cleanWind(m,j,p){
  const notes=[],f=frame(j,{wind_speed_10m:'km/h',wind_gusts_10m:'km/h',precipitation:'mm'}),{h,n}=f;place(j,p,notes);
  const A=(k,a,b)=>{const x=h[k];if(!Array.isArray(x)||x.length!==n)return new Array(n).fill(null);const g=x.filter(num),b0=g.filter(v=>v<a||v>b).length;
    if(b0>g.length*.02){if(k==='wind_speed_10m')throw new Bad('sent impossible values');if(g.length)notes.push(`${k.split('_')[0]} ignored`);return new Array(n).fill(null)}return x.map(v=>num(v)&&v>=a&&v<=b?v:null)};
  const o={...f,ws:A('wind_speed_10m',0,250),wg:A('wind_gusts_10m',0,350),wdir:A('wind_direction_10m',0,360),p:A('pressure_msl',900,1080),rain:A('precipitation',0,400),vis:A('visibility',0,2e5)};
  const got=o.ws.filter(num).length;if(!got)throw new Bad('sent no wind data');if(o.ws.every(x=>!x))throw new Bad('sent only zeros');
  if(stuck(o.ws,o.wdir)>=24)throw new Bad('is stuck on the same values');
  const bad0=0;o.last=lastOf(o.ws);const holes=o.ws.slice(0,o.last).filter(x=>x==null).length;if(holes>o.last*.1)throw new Bad('has large gaps');if(holes>bad0)notes.push(`${holes-bad0} hour${holes-bad0>1?'s':''} missing`);
  o.notes=notes;return o}
function cleanSea(j){const f=frame(j,{sea_surface_temperature:'°C'});return{...f,sst:(f.h.sea_surface_temperature||[]).map(v=>num(v)&&v>=10&&v<=40?v:null)}}
function freshness(m,o,r0){ // two separate proofs of age: how far the data reaches, and the service's run record
  const at=r0.t,end=keyMs(o.T[o.last]),full=o.last===o.n-1,age=full?0:m.len-(end-at)/H,x=r0.src?r0.run:(S.meta||{})[m.file],r={end,run:x&&x.run||null,got:x&&x.got||null,long:full?null:Math.round((end-m.len*H)/(6*H))*6*H};
  r.old=age>m.old;r.late=!!x&&at>x.got+2*x.every;r.part=x&&x.end<end-6*H&&x.end>at?x.end:null;return r}
/* Hours where NOAA reports no such wave are blank. At the 25 km point off Al Sifah the service fills those blanks with
   in-between values. The 16 km grid holds the same NOAA cell with its true blanks, so its parts are used for both. */
const PART=['wind_wave','swell_wave','secondary_swell_wave','tertiary_swell_wave'];
function trueParts(j,t,filled){
  if(!filled||!j||!j.hourly)return j;const a=j.hourly,b=(t&&t.hourly)||{},A=k=>Array.isArray(b[k])?b[k]:[],ix=new Map(A('time').map((x,i)=>[x,i])),o={...a};
  const same=(a.time||[]).map((x,i)=>{const n=ix.get(x),h=(a.wave_height||[])[i],g=n===undefined?null:A('wave_height')[n];return num(h)&&num(g)&&Math.abs(h-g)<.015?n:-1});
  for(const k of PART)for(const e of['_height','_period','_direction'])if(a[k+e])o[k+e]=same.map(n=>n<0?null:A(k+e)[n]??null);
  return{...j,hourly:o}}
/* ---------- proof: the owner's own file, read by GitHub, against the numbers this page is about to show ---------- */
const RAW={h:'wave_height',per:'wave_period',dir:'wave_direction',sh:'swell_wave_height',sp:'swell_wave_period',sd:'swell_wave_direction',ws:'wind_speed_10m',wdir:'wind_direction_10m'};
const TOL={h:.0151,sh:.0151,per:.06,sp:.06,dir:1.51,sd:1.51,ws:.6,wdir:3};
function proof(m,raw,f,at,ix){
  const O=((S.side||{}).originals||{}).models,x=O&&O[m.id],w=x&&x.areas&&x.areas[S.area],h=raw.hourly;
  if(x&&x.differs&&x.run===f.run)return{state:'bad',at,read:x.read,n:0,off:0,note:x.differs};
  if(!w||!Array.isArray(w.t))return{state:'none'};
  const r={at,read:x.read,run:x.run,n:0,off:0,worst:0,f:''},tol={...TOL,...x.tol};
  if(f.run&&f.run!==x.run)return{...r,state:f.run>x.run?'newer':'older'};
  w.t.forEach((t,j)=>{const i=ix[keyOf(t*H)];if(i===undefined)return;
    for(const k in RAW){const a=(h[RAW[k]]||[])[i],b=(w[k]||[])[j];if(!num(a)||!num(b))continue;
      if((k==='dir'&&w.h[j]<.1)||(k==='sd'&&w.sh[j]<.1)||(k==='wdir'&&w.ws[j]<6))continue; // the direction of almost nothing means nothing
      const d=/d/.test(k)?Math.abs((a-b+540)%360-180):Math.abs(a-b);r.n++;if(d>tol[k])r.off++;if(d/tol[k]>r.worst){r.worst=d/tol[k];r.f=k;r.d=d}}});
  if(r.n<8)return{...r,state:'none'};
  if(!r.off)return{...r,state:'same'};
  return{...r,state:f.run&&f.got&&at>f.got+2*H/3?'bad':'newer'}} // within 40 minutes of a new run the service may still be handing out the old one
function judge(){
  const a=AREAS[S.area],D=S.data[S.area]||{m:{}},G={wave:{},wind:{},sea:null,st:{},oldAll:false,behind:[]};
  const one=(list,pts,clean,box)=>{
    const newest=Math.max(0,...list.map(m=>(D.m[m.id]||{}).t||0));if(newest&&newest<D.tried)G.behind.push([list===WAVE?'waves':'wind and weather',newest,list.some(m=>(D.m[m.id]||{}).src)]);
    for(const m of list){
      const st=G.st[m.id]={m,use:false,why:'',notes:[]},p=pts[m.id],r=D.m[m.id];
      if(!p){st.none=true;st.why=`No sea point near ${a.name}`;continue}
      if(!r||!r.raw){st.why=r&&r.err?'No answer from the service':'Not loaded yet';st.wait=!r;continue}
      try{const raw=trueParts(r.raw,m.twin&&(D.m[m.twin]||{}).raw,(a.fill||[]).includes(m.id)),o=clean(m,raw,p);st.f=freshness(m,o,r);st.notes=o.notes;st.t=r.t;st.same=proof(m,raw,st.f,r.t,o.ix);
        if(r.t<newest-12*H){st.why=`No answer since ${stamp(r.t)}`;continue}
        if(st.f.old){st.why='Data is too old';st.aged=true;st.o=o;continue}
        if(st.f.late||!st.f.run)st.notes=[...st.notes,'Run time not confirmed'];
        if(r.src)st.notes=[...st.notes,`This site\u2019s own copy from ${hm(r.t)}`];else if(r.t<newest)st.notes=[...st.notes,`Saved copy from ${hm(r.t)}`];
        st.use=true;box[m.id]=o}
      catch(e){if(!(e instanceof Bad)&&!(e instanceof TypeError))throw e;st.why='Failed its test: '+(e instanceof Bad?e.message:'unreadable data')}}
    if(!Object.keys(box).length)for(const m of list){const st=G.st[m.id];if(st.aged){st.use=true;st.why='';st.notes=['Old data'];box[m.id]=st.o;G.oldAll=true}}};
  one(WAVE,a.w,cleanWave,G.wave);one(WIND,a.x,cleanWind,G.wind);
  try{if(D.m.sea&&D.m.sea.raw)G.sea=cleanSea(D.m.sea.raw)}catch(e){G.seaBad=true}
  for(const m of WAVE){const x=G.wave[m.id],y=G.wave[m.twin];if(!x||!y)continue;let s=0,k=0;for(let i=0;i<120;i++){const j=y.ix[x.T[i]];if(x.h[i]!=null&&j!==undefined&&y.h[j]!=null){s+=Math.abs(x.h[i]-y.h[j]);k++}}if(k&&s/k>.4)G.st[m.id].notes=[...G.st[m.id].notes,'Differs from its twin']}
  // is the phone's clock right? the service's first day must be today in Muscat
  const any=Object.values(D.m).filter(r=>r.raw&&r.raw.hourly&&r.raw.hourly.time).sort((x,y)=>y.t-x.t)[0];S.shift=0;
  if(any){const d=any.t-keyMs(any.raw.hourly.time[0]);if(d<-H/6||d>24.2*H){const n=-Math.floor(d/(24*H));if(Math.abs(n)<4000){S.shift=n;G.clock=true}}}
  S.G=G}

/* ---------- numbers ---------- */
const FIELD={h:'h',sh:'sh',sp:'sp',pw:'pw',wp:'per',wd:'dir',sd:'sd'},AIRY={ws:1,wg:1,wdir:1,p:1,vis:1,rain:1};
const pick=(list,box,f,t,g=x=>x)=>list.map(m=>{const o=box[m.id];if(!o)return null;const i=o.ix[t];return i===undefined?null:g(o[f],i)}).filter(x=>x!=null);
const sum3=(a,i)=>[1,2,3].some(k=>a[i+k]==null)?null:a[i+1]+a[i+2]+a[i+3];
const vals=(m,t)=>!S.G?[]:AIRY[m]?pick(WIND,S.G.wind,m,t,m==='rain'?sum3:(a,i)=>a[i]):pick(WAVE,S.G.wave,FIELD[m],t,(a,i)=>a[i]);
function own(id,m,t){ // one model, exactly as its owner publishes it (power is worked out here: nobody publishes it in this feed)
  const o=S.G&&(S.G.wave[id]||S.G.wind[id]),i=o?o.ix[t]:undefined;if(i===undefined)return null;
  const v=m==='rain'?(o.rain?sum3(o.rain,i):null):m==='pw'?(o.pw||[])[i]:AIRY[m]?(o[m]||[])[i]:o.own?o.own[FIELD[m]][i]:null;return v==null?null:v}
function filled(id,t){ // is this hour filled in between two of the owner's 6-hourly values?
  const m=MODEL[id],f=S.G&&S.G.st[id]&&S.G.st[id].f;if(!m||!m.six||!f)return false;const ms=keyMs(t),run=f.long||f.run;return!!run&&ms>run+m.six*H&&ms>=(f.part||0)&&(ms/H)%6!==0} // part = the first hour a shorter new run no longer covers
const sstAt=t=>{const s=S.G&&S.G.sea,v=s&&s.sst[s.ix[t]];return v==null?null:v};
const mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
const spin=a=>{let x=0,y=0;for(const d of a){x+=Math.sin(d*Math.PI/180);y+=Math.cos(d*Math.PI/180)}return{d:(Math.atan2(x,y)*180/Math.PI+360)%360,r:Math.hypot(x,y)/a.length}};
const PT=['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
const shade=(v,st)=>{let k=0;st.forEach((s,i)=>{if(v>=s)k=i});return k};
const isWide=(m,a)=>a.length>1&&Math.max(...a)-Math.min(...a)>=M[m].wide-1e-9;

/* ---------- moon, sun and tide (worked out here, no feed needed) ---------- */
const R=Math.PI/180,sn=x=>Math.sin(x*R),cs=x=>Math.cos(x*R);
function moon(ms){const d=ms/864e5-10957.5;
  const Ms=357.529+.98560028*d,ls=280.459+.98564736*d+1.915*sn(Ms)+.02*sn(2*Ms);
  const Mm=134.963+13.064993*d,D=297.85+12.190749*d,F=93.272+13.22935*d;
  const lm=218.316+13.176396*d+6.289*sn(Mm)+1.274*sn(2*D-Mm)+.658*sn(2*D)+.214*sn(2*Mm)-.186*sn(Ms)-.114*sn(2*F);
  const e=((lm-ls)%360+360)%360;return{f:e/360,lit:(1-cs(e))/2}}
function phaseOn(d){const a=moon(slotMs(d,0)).f,b=moon(slotMs(d,0)+24*H).f;
  for(const[x,n]of[[.25,'Half moon, growing'],[.5,'Full moon'],[.75,'Half moon, shrinking']])if(a<x&&b>=x)return n;return b<a?'New moon':''}
const trend=f=>f<.5?'growing':'shrinking';
function sun(d,alt){const a=AREAS[S.area],n=Math.round(slotMs(d,12)/864e5-10957.5+.0008);
  const js=n-a.lon/360,Mg=357.5291+.98560028*js,C=1.9148*sn(Mg)+.02*sn(2*Mg),L=Mg+C+282.9372;
  const tr=js+.0053*sn(Mg)-.0069*sn(2*L),dec=Math.asin(sn(L)*sn(23.44))/R;
  const w=Math.acos((sn(alt)-sn(a.lat)*sn(dec))/(cs(a.lat)*cs(dec)))/R;
  return[hm((tr-w/360+10957.5)*864e5),hm((tr+w/360+10957.5)*864e5)]}
function level(ms){ // metres above or below the average sea level
  const a=AREAS[S.area],t=ms-a.late*6e4,y=new Date(t).getUTCFullYear(),r=TIDE.year[y];if(!r)return null;
  const h=(t-Date.UTC(y,0,1))/H;let s=0;TIDE.speed.forEach((w,k)=>{s+=r[2*k]*cs(w*h-r[2*k+1])});return a.by*s/1e3}
function tides(d){ // the day's high and low waters, to 5 minutes
  const t0=slotMs(d,0),f=i=>level(t0+i*3e5),o={hi:[],lo:[]};if(f(0)==null||f(289)==null)return null;
  for(let i=0,a=f(-1),b=f(0);i<288;i++){const c=f(i+1);if((b>a&&b>=c)||(b<a&&b<=c))(b>a?o.hi:o.lo).push(hm(t0+i*3e5));a=b;b=c}
  return o}

/* ---------- fishing rating ---------- */
const clip=x=>Math.min(1,Math.max(0,x));
// 30th and 70th percentile of a full year of Al Sifah sea wind and moon, one pair per column
const CUT={all:[.507,.725],shut:[.512,.694],tuna:[.468,.748],king:[.472,.763],hamm:[.461,.756]};
const word=(x,k)=>x>=CUT[k][1]?'High':x<CUT[k][0]?'Low':'Medium';
const shut=d=>{const md=+d.slice(5).replace('-','');return md>=815&&md<=1015}; // kingfish closure, 15 Aug to 15 Oct
function fish(d){
  const w=SHORT.map(h=>vals('ws',key(d,h))).filter(a=>a.length).map(mean);
  if(w.length<4)return null;
  const wind=mean(w),mo=moon(slotMs(d,10)),calm=1-clip((wind-6)/16);
  const g={tuna:.5+.5*Math.cos(2*Math.PI*(mo.f-.125)),king:1-mo.lit,hamm:.5-.5*Math.cos(4*Math.PI*mo.f)};
  for(const k in g)g[k]=.5*calm+.5*g[k];
  if(shut(d))g.king=null;
  return{wind,mo,g,all:mean(Object.values(g).filter(x=>x!=null)),k:shut(d)?'shut':'all'}}
function season(d){
  const mi=parts(d).mi,has=(...a)=>a.includes(mi),t=has(10,11,0,1,2)?'at its peak':has(8,9,3,4)?'in season':'out of season',
    m=has(7,8,9)?'at its peak':has(4,5,6,10,11,0)?'in season':'out of season',
    k=shut(d)?'closed by law until 15 October':has(9,10,11,0,1,2,3)?'in season':'out of season';
  return`Usual season off Muscat now: yellowfin tuna ${t}, mahi ${m}, kingfish ${k}, hammour all year.`}
