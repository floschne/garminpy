/* ---------- normalize activities & sports (backwards-compatible with legacy runs-only bundles) ---------- */
function niceLabel(k){return String(k||"other").replace(/_/g," ").replace(/\b\w/g,function(c){return c.toUpperCase();});}
var rawActs=Array.isArray(B.activities)?B.activities:(Array.isArray(B.runs)?B.runs:[]);
var allActs=rawActs.map(function(a){
  var o={};for(var k in a)o[k]=a[k];
  if(!o.sport)o.sport="running";
  if(!o.sport_label)o.sport_label=niceLabel(o.sport);
  if(!o.activity_type)o.activity_type=o.sport;
  if(!o.activity_type_label)o.activity_type_label=niceLabel(o.activity_type);
  if(o.speed_kmh==null&&typeof o.distance_km==="number"&&typeof o.duration_s==="number"&&o.distance_km>0&&o.duration_s>0){
    o.speed_kmh=+(o.distance_km/(o.duration_s/3600)).toFixed(1);
  }
  return o;
});
allActs.sort(function(a,b){return String(a.date).localeCompare(String(b.date));});

var health=Array.isArray(B.health)?B.health:[];
var coachReports=(B.coach_reports&&typeof B.coach_reports==="object")?B.coach_reports:{};
var coachHistory=(function(){
  var out={};
  if(B.coach_history&&typeof B.coach_history==="object"){
    Object.keys(B.coach_history).forEach(function(k){
      if(Array.isArray(B.coach_history[k])&&B.coach_history[k].length)out[k]=B.coach_history[k];
    });
  }
  Object.keys(coachReports).forEach(function(k){
    if(!out[k]&&coachReports[k])out[k]=[coachReports[k]];
  });
  return out;
})();
var coachVerMap={};
var dailyBrief=(B.daily_brief&&typeof B.daily_brief==="object")?B.daily_brief:null;
var coachCheckins=Array.isArray(B.coach_checkins)?B.coach_checkins:[];
var coachNotes=Array.isArray(B.coach_notes)?B.coach_notes:[];
var athleteContext=(B.athlete_context&&typeof B.athlete_context==="object")?B.athlete_context:null;
var selCheckinDate=coachCheckins.length?String(coachCheckins[0].date||""):"";
var debriefByActId={};
coachCheckins.forEach(function(ck){
  (Array.isArray(ck.session_debriefs)?ck.session_debriefs:[]).forEach(function(d){
    if(d&&d.activity_id!=null&&!debriefByActId[String(d.activity_id)]){
      debriefByActId[String(d.activity_id)]={debrief:d,date:ck.date,model:ck.model,harness:ck.harness};
    }
  });
});
var noteByActId={};
var notesByDate={};
coachNotes.forEach(function(n){
  if(!n)return;
  if(n.activity_id!=null&&!noteByActId[String(n.activity_id)])noteByActId[String(n.activity_id)]=n;
  if(n.date){(notesByDate[n.date]=notesByDate[n.date]||[]).push(n);}
});
var REF=typeof B.ref_pace_s_per_km==="number"?B.ref_pace_s_per_km:null;

var SPORT_COLORS=["c1","c2","c3","c4","c6","c7","c5","c8","c9","c10","c11","c12","c13","c14"];
var sports=(function(){
  if(Array.isArray(B.sports)&&B.sports.length)return B.sports;
  var counts={},subs={};
  allActs.forEach(function(a){
    counts[a.sport]=(counts[a.sport]||0)+1;
    subs[a.sport]=subs[a.sport]||{};
    subs[a.sport][a.activity_type]=(subs[a.sport][a.activity_type]||0)+1;
  });
  return Object.keys(counts).sort(function(a,b){return counts[b]-counts[a]||a.localeCompare(b);}).map(function(k){
    var sm=subs[k],sl=Object.keys(sm).sort(function(a,b){return sm[b]-sm[a]||a.localeCompare(b);}).map(function(st){
      return {key:st,label:niceLabel(st),count:sm[st]};
    });
    return {key:k,label:niceLabel(k),metric_mode:k==="running"?"pace":(k==="cycling"||k==="skiing"?"speed":"duration"),count:counts[k],subtypes:sl};
  });
})();
var sportMap={},sportColor={};
sports.forEach(function(s,i){sportMap[s.key]=s;sportColor[s.key]=SPORT_COLORS[i%SPORT_COLORS.length];});
function sCol(k){return sportColor[k]||"c1";}
function sMode(k){return (sportMap[k]&&sportMap[k].metric_mode)||"duration";}

/* ---------- helpers ---------- */
function isn(v){return typeof v==="number"&&isFinite(v);}
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function fx(v,d){return isn(v)?v.toFixed(d==null?1:d):"–";}
function pace(v){if(!isn(v)||v<=0)return "–";var s=Math.round(v),m=Math.floor(s/60),r=s%60;return m+":"+(r<10?"0":"")+r;}
function dur(v){if(!isn(v)||v<0)return "–";var s=Math.round(v),h=Math.floor(s/3600),m=Math.floor(s%3600/60),r=s%60;return (h?h+":"+(m<10?"0":""):"")+m+":"+(r<10?"0":"")+r;}
function hrs(v){if(!isn(v)||v<0)return "–";var h=Math.floor(v/3600),m=Math.round((v%3600)/60);if(m===60){h++;m=0;}return h+"h "+(m<10?"0":"")+m+"m";}
function day(d){var t=Date.parse(d+"T00:00:00Z");return isNaN(t)?null:t/864e5;}
function dayStr(x){return new Date(Math.round(x)*864e5).toISOString().slice(0,10);}
function median(a){a=a.filter(isn).sort(function(x,y){return x-y;});if(!a.length)return null;var m=a.length>>1;return a.length%2?a[m]:(a[m-1]+a[m])/2;}
function mean(a){a=a.filter(isn);if(!a.length)return null;return a.reduce(function(x,y){return x+y;},0)/a.length;}
function maxOf(a){a=a.filter(isn);if(!a.length)return null;return Math.max.apply(null,a);}
function sumOf(a){a=a.filter(isn);if(!a.length)return 0;return a.reduce(function(x,y){return x+y;},0);}
/* ---------- styled tooltip engine + sports-science glossary ---------- */
var ut=(typeof document!=="undefined")?document.getElementById("ut"):null,utAnchor=null;
function tipAttrs(body,title,cat,sub){
  if(!body)return "";
  return ' data-tip="'+esc(body)+'"'
    +(title?' data-tip-title="'+esc(title)+'"':'')
    +(cat?' data-tip-cat="'+esc(cat)+'"':'')
    +(sub?' data-tip-sub="'+esc(sub)+'"':'');
}
function hideUTip(){
  utAnchor=null;
  if(!ut)return;
  ut.classList.remove("show");
  ut.style.display="none";
  ut.setAttribute("aria-hidden","true");
}
function posUTip(el){
  if(!ut||!el)return;
  var r=el.getBoundingClientRect();
  var tw=ut.offsetWidth||260,th=ut.offsetHeight||60;
  var left=r.left+(r.width-tw)/2;
  left=Math.max(8,Math.min(window.innerWidth-tw-8,left));
  var top=r.top-th-10;
  if(top<8)top=r.bottom+10;
  if(top+th>window.innerHeight-8)top=Math.max(8,window.innerHeight-th-8);
  ut.style.left=Math.round(left)+"px";
  ut.style.top=Math.round(top)+"px";
}
function showUTip(el){
  if(!ut||!el)return;
  var body=el.getAttribute("data-tip");
  if(!body){hideUTip();return;}
  utAnchor=el;
  var title=el.getAttribute("data-tip-title")||"";
  var cat=el.getAttribute("data-tip-cat")||"";
  var sub=el.getAttribute("data-tip-sub")||"";
  var h="";
  if(title||cat){
    h+='<div class="ut-h">'+(title?'<span class="ut-t">'+esc(title)+'</span>':'<span></span>')+(cat?'<span class="ut-c">'+esc(cat)+'</span>':'')+'</div>';
  }
  h+='<div class="ut-b">'+esc(body)+'</div>';
  if(sub)h+='<div class="ut-s">'+esc(sub)+'</div>';
  ut.innerHTML=h;
  ut.style.display="block";
  ut.setAttribute("aria-hidden","false");
  posUTip(el);
  ut.classList.add("show");
}
if(typeof document!=="undefined"&&ut){
  document.addEventListener("mouseover",function(ev){
    var el=ev.target&&ev.target.closest?ev.target.closest("[data-tip]"):null;
    if(el&&el!==utAnchor)showUTip(el);
  });
  document.addEventListener("mouseout",function(ev){
    if(!utAnchor)return;
    var rel=ev.relatedTarget;
    if(rel&&utAnchor.contains&&utAnchor.contains(rel))return;
    var next=rel&&rel.closest?rel.closest("[data-tip]"):null;
    if(next&&next!==utAnchor){showUTip(next);return;}
    hideUTip();
  });
  document.addEventListener("focusin",function(ev){
    var el=ev.target&&ev.target.closest?ev.target.closest("[data-tip]"):null;
    if(el)showUTip(el);
  });
  document.addEventListener("focusout",function(){hideUTip();});
  document.addEventListener("keydown",function(ev){if(ev.key==="Escape")hideUTip();});
  window.addEventListener("scroll",hideUTip,{passive:true});
}

function escapeRe(s){return String(s).replace(/[.*+?^${}()|[\]\\]/g,"\\$&");}
function glossaryDef(entry,lvl){
  if(!entry)return "";
  return entry[lvl]||entry.intermediate||entry.short||entry.beginner||entry.expert||"";
}
function compileGlossary(extraEntries){
  var merged=[],byKey={};
  var all=BUILTIN_GLOSSARY.concat(Array.isArray(B.glossary)?B.glossary:[]).concat(Array.isArray(extraEntries)?extraEntries:[]);
  all.forEach(function(e){
    if(!e||typeof e.term!=="string"||!e.term.trim())return;
    var k=String(e.id||e.term).toLowerCase();
    if(byKey[k]){merged[byKey[k]-1]=e;}
    else{merged.push(e);byKey[k]=merged.length;}
  });
  var phraseMap={},phrases=[];
  function addPhrase(p,entry,cs){
    if(typeof p!=="string")return;
    p=p.trim();if(!p)return;
    var lk=p.toLowerCase();
    var autoCs=p.length<=3&&p===p.toUpperCase()&&/[A-Z]/.test(p);
    var isCs=!!(cs||autoCs);
    if(!phraseMap[lk]){phrases.push(p);}
    phraseMap[lk]={exact:p,cs:isCs,entry:entry};
  }
  merged.forEach(function(entry){
    var csSet={};
    (entry.case_sensitive_aliases||[]).forEach(function(a){csSet[String(a).toLowerCase()]=true;});
    addPhrase(entry.term,entry,!!csSet[entry.term.toLowerCase()]);
    (entry.aliases||[]).forEach(function(a){addPhrase(a,entry,!!csSet[String(a).toLowerCase()]);});
    (entry.case_sensitive_aliases||[]).forEach(function(a){addPhrase(a,entry,true);});
  });
  phrases.sort(function(a,b){return b.length-a.length||a.localeCompare(b);});
  var re=phrases.length?new RegExp("("+phrases.map(escapeRe).join("|")+")","gi"):null;
  return {entries:merged,map:phraseMap,re:re};
}
function highlightTerms(text,glos,lvl,foundMap){
  var s=String(text==null?"":text);
  if(!s||!glos||!glos.re)return esc(s);
  var re=new RegExp(glos.re.source,"gi"),out="",last=0,m;
  while((m=re.exec(s))!==null){
    var raw=m[0],start=m.index,end=start+raw.length;
    var spec=glos.map[raw.toLowerCase()];
    var ok=!!spec;
    if(ok&&spec.cs&&raw!==spec.exact)ok=false;
    if(ok&&/[A-Za-z0-9]/.test(raw[0])&&start>0&&/[A-Za-z0-9_]/.test(s[start-1]))ok=false;
    if(ok&&/[A-Za-z0-9]/.test(raw[raw.length-1])&&end<s.length&&/[A-Za-z0-9_]/.test(s[end]))ok=false;
    if(!ok){re.lastIndex=start+1;continue;}
    var def=glossaryDef(spec.entry,lvl);
    if(!def){re.lastIndex=end;continue;}
    out+=esc(s.slice(last,start));
    var sub=lvl==="beginner"?"Beginner explanation · switch level above for deeper detail":(lvl==="expert"?"Expert physiology note":"Coaching definition · switch level above to adjust depth");
    out+='<span class="term" tabindex="0"'+tipAttrs(def,spec.entry.term,spec.entry.category||"Glossary",sub)+'>'+esc(raw)+'</span>';
    if(foundMap){var ek=spec.entry.id||spec.entry.term;foundMap[ek]=spec.entry;}
    last=end;
  }
  out+=esc(s.slice(last));
  return out;
}
var BASE_GLOSSARY=compileGlossary([]);
function lookupGlossaryTip(label,lvl){
  var s=String(label||"");
  if(!s||!BASE_GLOSSARY.re)return null;
  var re=new RegExp(BASE_GLOSSARY.re.source,"gi"),m;
  while((m=re.exec(s))!==null){
    var raw=m[0],start=m.index,end=start+raw.length;
    var spec=BASE_GLOSSARY.map[raw.toLowerCase()];
    if(!spec)continue;
    if(spec.cs&&raw!==spec.exact)continue;
    if(/[A-Za-z0-9]/.test(raw[0])&&start>0&&/[A-Za-z0-9_]/.test(s[start-1]))continue;
    if(/[A-Za-z0-9]/.test(raw[raw.length-1])&&end<s.length&&/[A-Za-z0-9_]/.test(s[end]))continue;
    return spec.entry;
  }
  return null;
}

function zoneBarHtml(title,totals,labels,colors){
  var tot=sumOf(totals);
  if(tot<=0)return "";
  var segs=[],leg=[];
  totals.forEach(function(v,i){
    var pct=v/tot*100;
    var tipBody=fx(pct,1)+"% of total time ("+hrs(v)+") spent in "+labels[i]+".";
    if(pct>=0.5)segs.push('<div class="zseg" style="width:'+pct.toFixed(1)+'%;background:var(--'+colors[i]+')"'+tipAttrs(tipBody,labels[i],"Intensity Zone")+'></div>');
    leg.push('<span'+tipAttrs(tipBody,labels[i],"Intensity Zone")+'><i style="background:var(--'+colors[i]+')"></i>'+esc(labels[i])+' '+fx(pct,0)+'%</span>');
  });
  return '<div style="margin-top:8px"><div class="sub" style="margin:0 0 2px"><b>'+esc(title)+'</b> · '+hrs(tot)+'</div>'
    +'<div class="zbar">'+segs.join("")+'</div><div class="zleg">'+leg.join("")+'</div></div>';
}
function avgLine(pairs){
  var valid=pairs.filter(function(p){return isn(p[0])&&isn(p[1]);});
  if(!valid.length)return null;
  var avg=mean(valid.map(function(p){return p[1];}));
  var xsMap={},xsList=[];
  valid.forEach(function(p){if(!xsMap[p[0]]){xsMap[p[0]]=1;xsList.push(p[0]);}});
  xsList.sort(function(a,b){return a-b;});
  if(xsList.length===1)xsList=[xsList[0]-0.5,xsList[0],xsList[0]+0.5];
  return {avg:avg,evalAt:function(){return avg;},pts:xsList.map(function(x){return [x,avg];})};
}
function polyFit(pairs,deg){
  var valid=pairs.filter(function(p){return isn(p[0])&&isn(p[1]);});
  var m=deg+1;
  if(valid.length<m)return null;
  var uniq={},uc=0,xMin=Infinity,xMax=-Infinity;
  valid.forEach(function(p){
    if(!uniq[p[0]]){uniq[p[0]]=1;uc++;}
    if(p[0]<xMin)xMin=p[0];
    if(p[0]>xMax)xMax=p[0];
  });
  if(uc<m||xMax<=xMin)return null;
  var xMid=(xMin+xMax)/2,xHalf=(xMax-xMin)/2;
  var A=[],b=[],r,c,i,k;
  for(r=0;r<m;r++){A.push([]);b.push(0);for(c=0;c<m;c++)A[r].push(0);}
  valid.forEach(function(p){
    var u=(p[0]-xMid)/xHalf,y=p[1],up=[1];
    for(k=1;k<=2*deg;k++)up.push(up[k-1]*u);
    for(r=0;r<m;r++){
      b[r]+=up[r]*y;
      for(c=0;c<m;c++)A[r][c]+=up[r+c];
    }
  });
  for(i=0;i<m;i++){
    var piv=i;
    for(r=i+1;r<m;r++)if(Math.abs(A[r][i])>Math.abs(A[piv][i]))piv=r;
    if(Math.abs(A[piv][i])<1e-12)return null;
    if(piv!==i){var tmp=A[i];A[i]=A[piv];A[piv]=tmp;var tb=b[i];b[i]=b[piv];b[piv]=tb;}
    for(r=i+1;r<m;r++){
      var f=A[r][i]/A[i][i];
      for(c=i;c<m;c++)A[r][c]-=f*A[i][c];
      b[r]-=f*b[i];
    }
  }
  var coef=new Array(m);
  for(k=m-1;k>=0;k--){
    var s=b[k];
    for(c=k+1;c<m;c++)s-=A[k][c]*coef[c];
    coef[k]=s/A[k][k];
  }
  function evalAt(x){
    var u=(x-xMid)/xHalf,v=0,pw=1;
    for(k=0;k<m;k++){v+=coef[k]*pw;pw*=u;}
    return v;
  }
  var ym=mean(valid.map(function(p){return p[1];})),ssRes=0,ssTot=0;
  valid.forEach(function(p){var yh=evalAt(p[0]);ssRes+=(p[1]-yh)*(p[1]-yh);ssTot+=(p[1]-ym)*(p[1]-ym);});
  var r2=ssTot>1e-12?Math.max(0,1-ssRes/ssTot):null;
  var xsMap={},xsList=[];
  valid.forEach(function(p){if(!xsMap[p[0]]){xsMap[p[0]]=1;xsList.push(p[0]);}});
  var steps=60;
  for(i=0;i<=steps;i++){
    var gx=+(xMin+(xMax-xMin)*i/steps).toFixed(4);
    if(!xsMap[gx]){xsMap[gx]=1;xsList.push(gx);}
  }
  xsList.sort(function(x,y){return x-y;});
  var pts=xsList.map(function(x){return [x,evalAt(x)];});
  var slope30=deg===1?(coef[1]/xHalf)*30:(deg===2?((coef[1]+2*coef[2])/xHalf)*30:null);
  return {deg:deg,coef:coef,evalAt:evalAt,pts:pts,r2:r2,slope30:slope30};
}
function isoWeek(dStr){
  var p=dStr.split("-").map(Number);if(p.length!==3)return "";
  var dt=new Date(Date.UTC(p[0],p[1]-1,p[2]));
  var dn=dt.getUTCDay()||7;dt.setUTCDate(dt.getUTCDate()+4-dn);
  var ys=new Date(Date.UTC(dt.getUTCFullYear(),0,1));
  var wk=Math.ceil((((dt-ys)/864e5)+1)/7);
  return dt.getUTCFullYear()+"-W"+(wk<10?"0":"")+wk;
}
function badge(sport,label){return '<span class="badge"><i style="background:var(--'+sCol(sport)+')"></i>'+esc(label||niceLabel(sport))+'</span>';}
function paceOrSpeed(a){
  var m=sMode(a.sport);
  if(m==="speed")return isn(a.speed_kmh)?fx(a.speed_kmh,1)+" km/h":"–";
  if(m==="pace"||m==="elevation")return isn(a.pace_s_per_km)?pace(a.pace_s_per_km)+" /km":"–";
  return isn(a.speed_kmh)&&isn(a.distance_km)&&a.distance_km>0.2?fx(a.speed_kmh,1)+" km/h":"–";
}

/* ---------- benchmark tier evaluation (age & sportiness) ---------- */
function evalBenchmark(val,cuts,higherIsBetter,targetIdx){
  if(!isn(val)||!Array.isArray(cuts)||cuts.length<7)return null;
  var nSeg=6,idx=0,pos=0;
  function betterOrEq(a,b){return higherIsBetter?(a>=b):(a<=b);}
  for(var i=0;i<nSeg;i++){
    var lo=cuts[i],hi=cuts[i+1];
    if(i===0&&!betterOrEq(val,lo)){idx=0;pos=2;break;}
    if(i===nSeg-1){
      idx=betterOrEq(val,lo)?nSeg-1:nSeg-2;
      var fLast=(val-lo)/(hi-lo);
      pos=(i+Math.max(0,Math.min(1,fLast)))/nSeg*100;
      break;
    }
    if(betterOrEq(val,lo)&&!betterOrEq(val,hi)){
      idx=i;
      var frac=(val-lo)/(hi-lo);
      pos=(i+Math.max(0,Math.min(1,frac)))/nSeg*100;
      break;
    }
  }
  if(betterOrEq(val,cuts[nSeg])){idx=nSeg-1;pos=98;}
  else if(betterOrEq(val,cuts[nSeg-1])&&idx<nSeg-1){
    idx=nSeg-1;
    var fTop=(val-cuts[nSeg-1])/(cuts[nSeg]-cuts[nSeg-1]);
    pos=((nSeg-1)+Math.max(0,Math.min(1,fTop)))/nSeg*100;
  }
  pos=Math.max(2,Math.min(98,pos));
  var ti=Math.max(0,Math.min(nSeg-1,targetIdx==null?1:targetIdx));
  var targetRef=cuts[ti+1];
  var targetPos=Math.min(96,(ti+1)/nSeg*100);
  var diff=val-targetRef;
  var isBetter=higherIsBetter?(diff>=0):(diff<=0);
  return {tierIdx:idx,posPct:pos,targetIdx:ti,targetRef:targetRef,targetPosPct:targetPos,diff:diff,isBetter:isBetter};
}
function benchmarkCuts(key,age,sex,bm){
  bm=bm||BENCHMARKS||{};
  var ageFactor=(bm.masters_age_factors&&bm.masters_age_factors[age])||1.0;
  var mets=bm.metrics||{};
  if(mets[key]){
    var m=mets[key];
    if(m.by_sex&&m.by_sex[sex]&&m.by_sex[sex][age])return m.by_sex[sex][age];
    if(Array.isArray(m.universal))return m.universal;
    if(m.base_20_29&&m.base_20_29[sex])return m.base_20_29[sex].map(function(c){return Math.round(c/ageFactor);});
  }
  var cp=bm.cycling_power_profile;
  if(cp&&cp.by_sex&&cp.by_sex[sex]&&cp.by_sex[sex][key]){
    return cp.by_sex[sex][key].map(function(c){return +(c*ageFactor).toFixed(2);});
  }
  return null;
}
function benchmarkSnapshot(asOfDay,actsAll,actsScope,healthRows,opts){
  opts=opts||{};
  var bm=opts.bm||BENCHMARKS||{};
  var age=opts.age||"30-39",sex=opts.sex||"male",peerIdx=opts.peerIdx==null?1:opts.peerIdx,weight=opts.weight||75;
  var peakDays=opts.peakDays||60,healthDays=opts.healthDays||30,volDays=opts.volDays||28;
  var vals={},evals={},meta={};
  function dayOf(r){return isn(r._d)?r._d:day(r.date);}

  var hWin=healthRows.filter(function(r){var d=dayOf(r);return d!==null&&d>asOfDay-healthDays&&d<=asOfDay;});
  var aAllPeak=actsAll.filter(function(a){var d=dayOf(a);return d!==null&&d>asOfDay-peakDays&&d<=asOfDay;});
  var aScopePeak=actsScope.filter(function(a){var d=dayOf(a);return d!==null&&d>asOfDay-peakDays&&d<=asOfDay;});
  var aVol=actsAll.filter(function(a){var d=dayOf(a);return d!==null&&d>asOfDay-volDays&&d<=asOfDay;});

  var vo2List=aScopePeak.filter(function(a){return isn(a.vo2max);});
  if(!vo2List.length)vo2List=aAllPeak.filter(function(a){return isn(a.vo2max);});
  if(vo2List.length){
    var lv=vo2List[vo2List.length-1];
    vals.vo2max=lv.vo2max;
    meta.vo2max="Latest estimate on "+lv.date;
  }

  var rhrArr=hWin.map(function(r){return r.rhr_bpm;}).filter(isn);
  if(rhrArr.length>=3){vals.rhr=median(rhrArr);meta.rhr=rhrArr.length+"-night median";}

  var hrvArr=hWin.map(function(r){return r.hrv_last_night_ms;}).filter(isn);
  if(hrvArr.length>=3){vals.hrv=median(hrvArr);meta.hrv=hrvArr.length+"-night median";}

  var slpArr=hWin.map(function(r){return r.sleep_h;}).filter(isn);
  if(slpArr.length>=3){vals.sleep_h=mean(slpArr);meta.sleep_h=slpArr.length+"-night mean";}

  var hasAnyBefore=actsAll.some(function(a){var d=dayOf(a);return d!==null&&d<=asOfDay;});
  if(hasAnyBefore){
    var firstD=dayOf(actsAll[0]);
    var effDays=Math.min(volDays,Math.max(7,asOfDay-firstD+1));
    vals.weekly_hours=(sumOf(aVol.map(function(a){return a.duration_s;}))/3600)/(effDays/7);
    meta.weekly_hours="Rolling "+Math.round(effDays)+"d average ("+aVol.length+" sessions)";
  }

  var runArr=aAllPeak.filter(function(a){return a.sport==="running"&&isn(a.pace_s_per_km)&&isn(a.distance_km)&&a.distance_km>=3;});
  if(runArr.length){
    vals.running_pace_s_per_km=median(runArr.map(function(a){return a.pace_s_per_km;}));
    meta.running_pace_s_per_km="Median across "+runArr.length+" runs ≥3 km ("+peakDays+"d)";
  }

  var cycArr=aAllPeak.filter(function(a){return a.sport==="cycling";});
  var cpWatts={};
  if(cycArr.length&&weight>0){
    var p5=maxOf(cycArr.map(function(a){return a.peak_power_5s_w;}));
    var p1m=maxOf(cycArr.map(function(a){return a.peak_power_1m_w;}));
    var p5m=maxOf(cycArr.map(function(a){return a.peak_power_5m_w;}));
    var p20=maxOf(cycArr.map(function(a){return a.max_20min_power_w;}));
    if(p5!==null){cpWatts["5s"]=p5;vals["5s"]=p5/weight;}
    if(p1m!==null){cpWatts["1m"]=p1m;vals["1m"]=p1m/weight;}
    if(p5m!==null){cpWatts["5m"]=p5m;vals["5m"]=p5m/weight;}
    if(p20!==null){cpWatts.eftp=p20*0.95;vals.eftp=(p20*0.95)/weight;meta.eftp=fx(p20*0.95,0)+" W @ "+fx(weight,1)+" kg ("+peakDays+"d)";}
  }

  var mets=bm.metrics||{};
  var compKeys=["vo2max","rhr","hrv","weekly_hours","sleep_h","running_pace_s_per_km","eftp"];
  var compScores=[];
  Object.keys(vals).forEach(function(k){
    var cuts=benchmarkCuts(k,age,sex,bm);
    if(!cuts)return;
    var hib=mets[k]?(mets[k].higher_is_better!==false):true;
    var ev=evalBenchmark(vals[k],cuts,hib,peerIdx);
    if(ev){
      evals[k]=ev;
      if(compKeys.indexOf(k)>=0)compScores.push(ev.posPct);
    }
  });
  return {
    day:asOfDay,
    date:dayStr(asOfDay),
    values:vals,
    evals:evals,
    meta:meta,
    cpWatts:cpWatts,
    composite:compScores.length?mean(compScores):null
  };
}
function benchmarkTimeline(fromDay,toDay,actsAll,actsScope,healthRows,opts){
  opts=opts||{};
  var step=opts.stepDays||7;
  if(!isn(fromDay)||!isn(toDay)||fromDay>toDay)return [];
  var aAll=actsAll.map(function(a){return Object.assign({_d:day(a.date)},a);});
  var aScope=actsScope.map(function(a){return Object.assign({_d:day(a.date)},a);});
  var hAll=healthRows.map(function(r){return Object.assign({_d:day(r.date)},r);});
  var out=[],d;
  for(d=fromDay;d<toDay;d+=step)out.push(benchmarkSnapshot(d,aAll,aScope,hAll,opts));
  out.push(benchmarkSnapshot(toDay,aAll,aScope,hAll,opts));
  return out;
}

/* ---------- state (sport, subtype, tab) ---------- */
var TABS=[["overview","Overview"],["activities","Activities"],["trends","Trends"],["weekly","Weekly volume"],["health","Overnight health"],["benchmarks","Benchmarks"],["coach","Coach"]];
var curTab="overview",selSport="all",selSub="all",openId=null;
var sortKey="date",sortDir=-1,searchQ="";
var trendMetric="",trendFrom="",trendTo="";
var fitModels={avg:true,mean:true,median:false,deg1:true,deg2:true};
var healthFits={avg:true,mean:true,deg1:false,deg2:false};
var weekMetric="",ovBarMetric="hours";
var hiddenCurves={};
var healthFrom="",healthTo="";
var coachLevel=(function(){try{var s=localStorage.getItem("garminpy_coach_level");if(s==="beginner"||s==="intermediate"||s==="expert")return s;}catch(e){}return "intermediate";})();
var coachHighlight=(function(){try{var s=localStorage.getItem("garminpy_coach_hl");if(s==="0")return false;}catch(e){}return true;})();
var coachDim="all";
var benchAge=(function(){try{var s=localStorage.getItem("garminpy_bench_age");if(s)return s;}catch(e){}return "30-39";})();
var benchSex=(function(){try{var s=localStorage.getItem("garminpy_bench_sex");if(s==="male"||s==="female")return s;}catch(e){}return "male";})();
var benchPeer=(function(){try{var s=localStorage.getItem("garminpy_bench_peer");if(s)return s;}catch(e){}return "average";})();
var benchWeight=(function(){try{var s=Number(localStorage.getItem("garminpy_bench_wt"));if(isn(s)&&s>=35&&s<=180)return s;}catch(e){}return 75;})();
var benchFrom=(function(){try{return localStorage.getItem("garminpy_bench_from")||"";}catch(e){return "";}})();
var benchTo=(function(){try{return localStorage.getItem("garminpy_bench_to")||"";}catch(e){return "";}})();
var benchCompare=(function(){try{return localStorage.getItem("garminpy_bench_cmp")||"off";}catch(e){return "off";}})();
var benchCompareDate=(function(){try{return localStorage.getItem("garminpy_bench_cmpd")||"";}catch(e){return "";}})();
var benchChartMetric=(function(){try{return localStorage.getItem("garminpy_bench_cm")||"composite";}catch(e){return "composite";}})();

(function initFromHash(){
  var raw=(location.hash||"").slice(1);
  if(!raw)return;
  var q=raw.split("?"),tab=q[0];
  if(tab==="runs")tab="activities";
  if(tab==="fitness")tab="trends";
  if(TABS.some(function(t){return t[0]===tab;}))curTab=tab;
  if(q[1]){
    q[1].split("&").forEach(function(kv){
      var p=kv.split("="),k=decodeURIComponent(p[0]||""),v=decodeURIComponent(p[1]||"");
      if(k==="sport"&&(v==="all"||sportMap[v]))selSport=v;
      if(k==="sub"&&v)selSub=v;
      if(k==="level"&&(v==="beginner"||v==="intermediate"||v==="expert"))coachLevel=v;
    });
  }
  if(selSport==="all")selSub="all";
})();
function syncHash(){
  var h="#"+curTab;
  var ps=[];
  if(selSport!=="all")ps.push("sport="+encodeURIComponent(selSport));
  if(selSport!=="all"&&selSub!=="all")ps.push("sub="+encodeURIComponent(selSub));
  if(curTab==="coach")ps.push("level="+encodeURIComponent(coachLevel));
  if(ps.length)h+="?"+ps.join("&");
  try{history.replaceState(null,"",h);}catch(e){}
}
function filteredActs(){
  return allActs.filter(function(a){
    if(selSport!=="all"&&a.sport!==selSport)return false;
    if(selSport!=="all"&&selSub!=="all"&&a.activity_type!==selSub)return false;
    return true;
  });
}
function activeSportLabel(){
  if(selSport==="all")return "All sports";
  var sp=sportMap[selSport];
  if(selSub!=="all")return niceLabel(selSub);
  return sp?sp.label:niceLabel(selSport);
}
function selectSport(sk,sub){
  selSport=sk||"all";
  selSub=sub||"all";
  openId=null;
  trendMetric="";
  weekMetric="";
  syncHash();
  render();
}

/* ---------- generic SVG chart ---------- */
var tip=document.getElementById("tip");
function ticks(lo,hi,n){
  if(lo===hi){lo-=1;hi+=1;}
  var raw=(hi-lo)/n,p=Math.pow(10,Math.floor(Math.log10(raw))),f=raw/p;
  var st=(f<1.5?1:f<3?2:f<7?5:10)*p,out=[];
  for(var v=Math.ceil(lo/st)*st;v<=hi+1e-9;v+=st)out.push(+v.toFixed(10));
  return out;
}
function domain(vals,zero){
  vals=vals.filter(isn);if(!vals.length)return [0,1];
  var lo=Math.min.apply(null,vals),hi=Math.max.apply(null,vals);
  if(zero){lo=Math.min(lo,0);hi=Math.max(hi,0);}
  var pad=(hi-lo)*0.06||1;return [zero&&lo===0?0:lo-pad,hi+pad];
}
/* pts: [x, y, metaObj?] */
function chart(host,cfg){
  var allWithData=cfg.series.filter(function(s){return s.pts.some(function(p){return isn(p[1]);});});
  if(!allWithData.length){host.innerHTML='<div class="empty">No data</div>';return;}
  var cid=cfg.id||host.id||"chart";
  function sKey(s){return cid+"::"+(s.key||s.name);}
  allWithData.forEach(function(s){
    var k=sKey(s);
    if(hiddenCurves[k]===undefined&&s.hidden)hiddenCurves[k]=true;
  });

  function draw(){
    tip.style.display="none";
    var all=allWithData.filter(function(s){return !hiddenCurves[sKey(s)];});
    var legHtml="";
    if(cfg.legend!==false){
      var curveTips={
        avg:"Horizontal mean across all visible points (degree-0 reference line).",
        mean:"Moving average smoothing short-term day-to-day noise.",
        median:"Moving median — resists single outlier workouts or spikes.",
        deg1:"Straight least-squares trend line (degree 1) showing overall 30-day direction.",
        deg2:"Curved quadratic fit (degree 2) showing acceleration, plateau, or reversal."
      };
      legHtml='<div class="legend">'+allWithData.map(function(s,idx){
        var off=!!hiddenCurves[sKey(s)];
        var col='var(--'+(s.color||(s.kind==="bar"?'bar':'c1'))+')';
        var swCls=s.dash?'dash':(s.kind==="dot"?'dot':'');
        var swStyle=s.dash?('border-color:'+col):('background:'+col);
        var cDesc=curveTips[s.key]||("Plotted series: "+(s.legendName||s.name)+".");
        return '<button type="button" class="'+(off?'off':'')+'" data-ci="'+idx+'" aria-pressed="'+(!off)+'"'+tipAttrs(cDesc,s.legendName||s.name,"Chart Series","Click to "+(off?"show":"hide")+" curve")+'>'
          +'<i class="'+swCls+'" style="'+swStyle+'"></i>'+esc(s.legendName||s.name)+'</button>';
      }).join("")+'</div>';
    }
    if(cfg.statsFn){
      var stText=cfg.statsFn(all);
      if(stText)legHtml+='<div class="sub" style="margin:0 0 6px">'+esc(stText)+'</div>';
    }
    if(!all.length){
      host.innerHTML=legHtml+'<div class="empty">All curves hidden — click a legend item above to show</div>';
      bindLegend();
      return;
    }

    var hasBands=Array.isArray(cfg.bands)&&cfg.bands.length>0;
    var W=800,H=cfg.h||260,L=56,R=(cfg.y2Label&&all.some(function(s){return s.axis===1;}))?56:(hasBands?68:16),T=cfg.yLabel||cfg.y2Label?24:10,Bm=26;
    var pw=W-L-R,ph=H-T-Bm;
    var xs=[];allWithData.forEach(function(s){s.pts.forEach(function(p){if(isn(p[1]))xs.push(p[0]);});});
    var hasBar=allWithData.some(function(s){return s.kind==="bar";});
    var xd=cfg.xDomain||[Math.min.apply(null,xs),Math.max.apply(null,xs)];
    if(hasBar){xd=[xd[0]-0.6,xd[1]+0.6];}else if(xd[0]===xd[1]){xd=[xd[0]-1,xd[1]+1];}
    var yd=[],y2d=[];
    [0,1].forEach(function(a){
      if(a===0&&Array.isArray(cfg.yDomain)&&cfg.yDomain.length===2){yd.push(cfg.yDomain[0],cfg.yDomain[1]);return;}
      var v=[],bar=false;
      all.forEach(function(s){if((s.axis||0)===a){if(s.kind==="bar")bar=true;s.pts.forEach(function(p){v.push(p[1]);});}});
      (a?y2d:yd).push.apply(a?y2d:yd,domain(v,bar));
    });
    var hasAxis0=all.some(function(s){return (s.axis||0)===0;});
    var hasAxis1=all.some(function(s){return s.axis===1;});
    function X(x){return L+(x-xd[0])/(xd[1]-xd[0])*pw;}
    function Y(y,a){
      var d=a?y2d:yd;
      var frac=(y-d[0])/(d[1]-d[0]);
      return (a===0&&cfg.invertY)?(T+frac*ph):(T+ph-frac*ph);
    }
    var o='<svg viewBox="0 0 '+W+' '+H+'" role="img"'+(cfg.onClickX?' style="cursor:crosshair"':'')+'>';
    if(hasBands&&hasAxis0){
      var yMinD=Math.min(yd[0],yd[1]),yMaxD=Math.max(yd[0],yd[1]);
      cfg.bands.forEach(function(b){
        var b0=Math.max(yMinD,Math.min(yMaxD,b.y0)),b1=Math.max(yMinD,Math.min(yMaxD,b.y1));
        if(Math.abs(b1-b0)<1e-9)return;
        var py0=Y(b0,0),py1=Y(b1,0),topY=Math.min(py0,py1),bh=Math.abs(py1-py0);
        if(bh<1)return;
        o+='<rect x="'+L+'" y="'+topY.toFixed(1)+'" width="'+pw+'" height="'+bh.toFixed(1)+'" style="fill:var(--'+(b.color||'bar')+');opacity:.10"/>';
        if(b.label&&bh>=11){
          o+='<text class="band-lbl" x="'+(W-R+5)+'" y="'+(topY+bh/2+3.5).toFixed(1)+'">'+esc(b.label)+'</text>';
        }
      });
    }
    if(hasAxis0){
      ticks(yd[0],yd[1],5).forEach(function(t){
        var y=Y(t,0);o+='<line class="grid" x1="'+L+'" x2="'+(W-R)+'" y1="'+y+'" y2="'+y+'"/><text x="'+(L-6)+'" y="'+(y+4)+'" text-anchor="end">'+esc((cfg.yFmt||fx)(t))+'</text>';
      });
    }else if(hasAxis1){
      ticks(y2d[0],y2d[1],5).forEach(function(t){
        var y=Y(t,1);o+='<line class="grid" x1="'+L+'" x2="'+(W-R)+'" y1="'+y+'" y2="'+y+'"/>';
      });
    }
    if(cfg.refLine&&isn(cfg.refLine.y)&&hasAxis0){
      var ry=Y(cfg.refLine.y,0);
      if(ry>=T-2&&ry<=T+ph+2){
        o+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+ry.toFixed(1)+'" y2="'+ry.toFixed(1)+'" style="stroke:var(--'+(cfg.refLine.color||'c5')+');stroke-width:1.4;stroke-dasharray:4 4;opacity:.85"/>';
      }
    }
    if(cfg.y2Label&&hasAxis1)ticks(y2d[0],y2d[1],5).forEach(function(t){
      var y=Y(t,1);o+='<text x="'+(W-R+6)+'" y="'+(y+4)+'">'+esc((cfg.y2Fmt||fx)(t))+'</text>';
    });
    var xt=cfg.xTicks||(function(){var n=Math.min(6,Math.max(2,Math.floor(pw/110))),r=[];for(var i=0;i<=n;i++)r.push(xd[0]+(xd[1]-xd[0])*i/n);return r;})();
    xt.forEach(function(t){var x=X(t);o+='<text x="'+x+'" y="'+(H-8)+'" text-anchor="middle">'+esc(cfg.xFmt?cfg.xFmt(t):fx(t,0))+'</text>';});
    o+='<line class="axis" x1="'+L+'" x2="'+(W-R)+'" y1="'+(T+ph)+'" y2="'+(T+ph)+'"/>';
    if(cfg.yLabel&&hasAxis0)o+='<text x="'+L+'" y="12">'+esc(cfg.yLabel)+'</text>';
    if(cfg.y2Label&&hasAxis1)o+='<text x="'+(W-R)+'" y="12" text-anchor="end">'+esc(cfg.y2Label)+'</text>';
    all.forEach(function(s){
      var a=s.axis||0,col='var(--'+(s.color||'c1')+')',pts=s.pts;
      if(s.kind==="bar"){
        var bw=Math.max(2,Math.min(36,pw/(xd[1]-xd[0])*0.7)),z=Y(0,a);
        pts.forEach(function(p){if(!isn(p[1]))return;var y=Y(p[1],a);
          o+='<rect x="'+(X(p[0])-bw/2)+'" y="'+Math.min(y,z)+'" width="'+bw+'" height="'+Math.abs(z-y)+'" rx="2" style="fill:'+(s.color?col:'var(--bar)')+';opacity:.85"/>';});
      }else{
        if(s.kind!=="dot"){
          var d="",pen=false;
          pts.forEach(function(p){if(!isn(p[1])){pen=false;return;}d+=(pen?"L":"M")+X(p[0]).toFixed(1)+" "+Y(p[1],a).toFixed(1);pen=true;});
          if(d)o+='<path d="'+d+'" fill="none" style="stroke:'+col+';stroke-width:2;stroke-linejoin:round;'+(s.dash?'stroke-dasharray:5 4':'')+'"/>';
        }
        if(s.kind==="dot"||s.dots)pts.forEach(function(p){
          if(!isn(p[1]))return;
          var pc=(p[2]&&p[2].color)?'var(--'+p[2].color+')':col;
          o+='<circle cx="'+X(p[0]).toFixed(1)+'" cy="'+Y(p[1],a).toFixed(1)+'" r="'+(s.kind==="dot"?3.8:2.5)+'" style="fill:'+pc+';opacity:'+(s.kind==="dot"?.78:1)+'"/>';
        });
      }
    });
    o+='<line id="xh" y1="'+T+'" y2="'+(T+ph)+'" class="axis" style="display:none"/></svg>';
    host.innerHTML=legHtml+o;
    bindLegend();
    var svg=host.querySelector("svg"),xh=svg.querySelector("#xh");xh.removeAttribute("id");
    var xLo=Math.min.apply(null,xs),xHi=Math.max.apply(null,xs);
    var snapLo=cfg.xDomain?Math.ceil(cfg.xDomain[0]):Math.round(xLo);
    var snapHi=cfg.xDomain?Math.floor(cfg.xDomain[1]):Math.round(xHi);
    if(snapLo>snapHi){snapLo=Math.round(xLo);snapHi=Math.round(xHi);}
    function interpLine(pts,x){
      var prev=null;
      for(var i=0;i<pts.length;i++){
        var p=pts[i];
        if(!isn(p[1])){prev=null;continue;}
        if(p[0]===x)return p[1];
        if(p[0]>x){
          if(prev&&prev[0]<x){
            var t=(x-prev[0])/(p[0]-prev[0]);
            return prev[1]+t*(p[1]-prev[1]);
          }
          return null;
        }
        prev=p;
      }
      return null;
    }
    function move(ev){
      var r=svg.getBoundingClientRect(),vx=(ev.clientX-r.left)/r.width*W;
      if(vx<L-6||vx>W-R+6){tip.style.display="none";xh.style.display="none";return;}
      var rawX=xd[0]+(vx-L)/pw*(xd[1]-xd[0]);
      var best=Math.max(snapLo,Math.min(snapHi,Math.round(rawX)));
      var h='<b>'+esc(cfg.xFmt?cfg.xFmt(best):best)+'</b>';
      all.forEach(function(s){
        var matches=s.pts.filter(function(q){return q[0]===best&&isn(q[1]);});
        if(matches.length){
          matches.slice(0,3).forEach(function(p){
            var pc=(p[2]&&p[2].color)?p[2].color:(s.color||(s.kind==="bar"?'bar':'c1'));
            var lbl=(p[2]&&p[2].label)?p[2].label:s.name;
            h+='<br><span style="color:var(--'+pc+')">●</span> '+esc(lbl)+': '+esc((s.fmt||fx)(p[1]));
          });
        }else if(s.evalAt&&best>=xLo&&best<=xHi){
          var evv=s.evalAt(best);
          if(isn(evv))h+='<br><span style="color:var(--'+(s.color||'c1')+')">●</span> '+esc(s.name)+': '+esc((s.fmt||fx)(evv));
        }else if(s.kind==="line"&&!s.dots){
          var iv=interpLine(s.pts,best);
          if(isn(iv))h+='<br><span style="color:var(--'+(s.color||'c1')+')">●</span> '+esc(s.name)+': '+esc((s.fmt||fx)(iv));
        }
      });
      tip.innerHTML=h;tip.style.display="block";
      var tx=ev.clientX+14;if(tx+240>window.innerWidth)tx=ev.clientX-250;
      tip.style.left=Math.max(4,tx)+"px";tip.style.top=(ev.clientY+12)+"px";
      xh.setAttribute("x1",X(best));xh.setAttribute("x2",X(best));xh.style.display="";
    }
    svg.addEventListener("mousemove",move);
    svg.addEventListener("touchmove",function(e){if(e.touches[0])move(e.touches[0]);},{passive:true});
    svg.addEventListener("mouseleave",function(){tip.style.display="none";xh.style.display="none";});
    if(cfg.onClickX){
      svg.addEventListener("click",function(ev){
        var r=svg.getBoundingClientRect(),vx=(ev.clientX-r.left)/r.width*W;
        if(vx<L-6||vx>W-R+6)return;
        var rawX=xd[0]+(vx-L)/pw*(xd[1]-xd[0]);
        var best=Math.max(snapLo,Math.min(snapHi,Math.round(rawX)));
        cfg.onClickX(best);
      });
    }
  }

  function bindLegend(){
    [].forEach.call(host.querySelectorAll(".legend button[data-ci]"),function(b){
      b.onclick=function(){
        var s=allWithData[Number(b.getAttribute("data-ci"))];
        if(!s)return;
        var k=sKey(s);
        hiddenCurves[k]=!hiddenCurves[k];
        if(s.onToggle)s.onToggle(!hiddenCurves[k]);
        draw();
      };
    });
  }

  draw();
}
function legend(items){return '<div class="legend">'+items.map(function(i){return '<span><i style="background:var(--'+i[1]+')"></i>'+esc(i[0])+'</span>';}).join("")+'</div>';}
function dateFmt(x){return dayStr(x);}
function dateTicks(lo,hi,w){var n=Math.min(6,Math.max(2,Math.floor(w/110))),r=[];for(var i=0;i<=n;i++)r.push(Math.round(lo+(hi-lo)*i/n));return r;}

