/* ---------- views ---------- */
var views={};

views.overview=function(h){
  var acts=filteredActs();
  var refD=B.generated_at?day(String(B.generated_at).slice(0,10)):null;
  var lastA=allActs.length?day(allActs[allActs.length-1].date):null;
  var today=isn(refD)?refD:lastA;
  function win(days){
    var out={cnt:0,km:0,dur:0,elev:0,load:0};
    if(today===null)return out;
    acts.forEach(function(a){
      var d=day(a.date);
      if(d!==null&&d>today-days&&d<=today){
        out.cnt++;
        if(isn(a.distance_km))out.km+=a.distance_km;
        if(isn(a.duration_s))out.dur+=a.duration_s;
        if(isn(a.elevation_gain_m))out.elev+=a.elevation_gain_m;
        if(isn(a.training_load))out.load+=a.training_load;
      }
    });
    return out;
  }
  var w7=win(7),w28=win(28);
  var mode=selSport==="all"?"all":sMode(selSport);
  var hv=null,rh=null;
  for(var j=health.length-1;j>=0;j--){
    if(!hv&&isn(health[j].hrv_last_night_ms))hv=health[j];
    if(!rh&&isn(health[j].rhr_bpm))rh=health[j];
  }
  function tile(l,v,s,tipBody,tipCat){
    var ta=tipBody?tipAttrs(tipBody,l,tipCat||"Metric"):"";
    return '<div class="card tile"'+ta+'><div class="l">'+esc(l)+'</div><div class="v">'+v+'</div><div class="s">'+s+'</div></div>';
  }

  var v7,s7,v28,s28,t3="";
  if(mode==="pace"||mode==="speed"||mode==="elevation"){
    v7=today===null?"–":fx(w7.km)+" km";
    s7=w7.cnt+" session"+(w7.cnt===1?"":"s")+" · "+hrs(w7.dur)+(w7.elev>0?" · "+fx(w7.elev,0)+" m↑":"");
    v28=today===null?"–":fx(w28.km)+" km";
    s28=fx(w28.km/4)+" km/wk · "+hrs(w28.dur)+" · "+w28.cnt+" sessions";
  }else{
    v7=today===null?"–":hrs(w7.dur);
    s7=w7.cnt+" session"+(w7.cnt===1?"":"s")+(w7.km>0.5?" · "+fx(w7.km)+" km":"")+(w7.load>0?" · load "+fx(w7.load,0):"");
    v28=today===null?"–":hrs(w28.dur);
    s28=w28.cnt+" sessions · "+fx(w28.dur/3600/4,1)+" h/wk"+(w28.km>0.5?" · "+fx(w28.km)+" km":"");
  }

  if(selSport==="running"||(selSport==="all"&&sports.length===1&&sports[0].key==="running")){
    var lr=null;for(var i=acts.length-1;i>=0;i--)if(isn(acts[i].hr_at_ref_bpm)){lr=acts[i];break;}
    var med=null;
    if(lr){var ld=day(lr.date);med=median(acts.filter(function(r){var d=day(r.date);return r!==lr&&d!==null&&d>ld-28&&d<=ld&&isn(r.hr_at_ref_bpm);}).map(function(r){return r.hr_at_ref_bpm;}));}
    t3=tile("HR at "+(REF?pace(REF):"ref")+" /km",lr?fx(lr.hr_at_ref_bpm)+" bpm":"–",
      lr?(med===null?esc(lr.date):"28d median "+fx(med)+" ("+(lr.hr_at_ref_bpm-med>0?"+":"")+fx(lr.hr_at_ref_bpm-med)+")")+" · lower = fitter":"",
      "Steady-state heart rate interpolated at your fixed reference pace. Controls for pace variation — lower bpm means better aerobic fitness.","Running");
  }else if(selSport==="cycling"){
    var sp28=mean(acts.filter(function(a){var d=day(a.date);return today!==null&&d!==null&&d>today-28&&d<=today&&isn(a.speed_kmh);}).map(function(a){return a.speed_kmh;}));
    var pw28=mean(acts.filter(function(a){var d=day(a.date);return today!==null&&d!==null&&d>today-28&&d<=today&&isn(a.avg_power_w);}).map(function(a){return a.avg_power_w;}));
    t3=tile("28-day cycling avg",sp28!==null?fx(sp28,1)+" km/h":"–",
      (w28.elev>0?fx(w28.elev,0)+" m↑":"")+(pw28!==null?(w28.elev>0?" · ":"")+fx(pw28,0)+" W avg":"")+(w28.load>0?" · load "+fx(w28.load,0):""),
      "Rolling 28-day mean riding speed, total climbing, average power, and cumulative load across the selected cycling scope.","Cycling");
  }else if(mode==="elevation"){
    t3=tile("Elevation (28 days)",fx(w28.elev,0)+" m",
      "7d: "+fx(w7.elev,0)+" m · load "+fx(w28.load,0),
      "Total vertical meters climbed over the past 28 days compared with the last 7 days.","Climbing");
  }else{
    t3=tile("Training load (28d)",w28.load>0?fx(w28.load,0):"–",
      "7d: "+fx(w7.load,0)+(w28.elev>0?" · "+fx(w28.elev,0)+" m↑":""),
      "Cumulative Garmin EPOC-based cardiovascular load over the last 28 days (and 7-day acute slice).","Training Load");
  }

  var hrvE=lookupGlossaryTip("HRV","intermediate"),rhrE=lookupGlossaryTip("RHR","intermediate");
  var briefHtml="";
  if(dailyBrief||coachCheckins.length){
    var latestCk=coachCheckins.length?coachCheckins[0]:null;
    var dbRd=(dailyBrief&&dailyBrief.readiness)||{};
    var dbGr=(dailyBrief&&dailyBrief.guardrails)||{};
    var asOfDay=dailyBrief&&dailyBrief.as_of?day(dailyBrief.as_of):today;
    var ckFresh=latestCk&&asOfDay!==null&&day(latestCk.date)!==null&&(asOfDay-day(latestCk.date)<=2);
    var rdStatus=(ckFresh&&latestCk.readiness)?latestCk.readiness:(dbRd.status||"unknown");
    var rdLabels={green:"Ready",yellow:"Caution",red:"Recovery Alert",info:"Note",unknown:"No Signal"};
    var rdHeadline=(ckFresh&&latestCk.headline)?latestCk.headline:(dbRd.headline||"Sync daily metrics to see readiness");
    var ckLvl=latestCk&&latestCk.levels&&latestCk.levels[coachLevel];
    var actionTxt=(ckFresh&&((ckLvl&&ckLvl.today_action)||latestCk.today_action))||"";
    var guardParts=[];
    if(isn(dbGr.long_run_cap_km))guardParts.push("110% long-run cap: "+fx(dbGr.long_run_cap_km,1)+" km");
    if(isn(dbGr.latest_acwr))guardParts.push("ACWR "+fx(dbGr.latest_acwr,2)+(dbGr.acwr_status?" ("+dbGr.acwr_status+")":""));
    if(dbRd.active_flags&&dbRd.active_flags.length)guardParts.push(dbRd.active_flags.length+" health flag"+(dbRd.active_flags.length===1?"":"s"));
    var refreshDue=dailyBrief&&dailyBrief.recommended_coach_mode==="macro";
    briefHtml='<div class="card brief-bar rd-'+esc(rdStatus)+'">'
      +'<div class="row" style="margin-bottom:4px">'
      +'<span class="rd-pill rd-'+esc(rdStatus)+'">'+esc(rdLabels[rdStatus]||rdStatus)+'</span>'
      +'<b>'+esc(rdHeadline)+'</b>'
      +'<span style="flex:1"></span>'
      +(refreshDue?'<span class="st st-caution"'+tipAttrs("Macro coaching report is behind recent data or triggered by a recovery/load event.","Macro Refresh Due","Coaching")+'>Macro refresh due</span>':'')
      +'<button type="button" class="sm" id="goCoach">Open Coach →</button>'
      +'</div>'
      +(actionTxt?'<div class="prose" style="margin:2px 0 4px"><b>Today:</b> '+esc(actionTxt)+'</div>':'')
      +(guardParts.length?'<div class="sub" style="margin:0">'+(ckFresh?'Check-in '+esc(latestCk.date)+' · ':'')+(guardParts.join(" · "))+'</div>':'')
      +'</div>';
  }
  var html=briefHtml+'<div class="tiles">'
    +tile("Last 7 days ("+activeSportLabel()+")",v7,s7,"Acute 7-day volume, sessions, and climbing for "+activeSportLabel()+".","Volume")
    +tile("Last 28 days ("+activeSportLabel()+")",v28,s28,"Rolling 28-day chronic baseline and weekly average for "+activeSportLabel()+".","Volume")
    +t3
    +tile("HRV last night",hv?fx(hv.hrv_last_night_ms,0)+" ms":"–",hv?esc(hv.date)+(isn(hv.hrv_weekly_ms)?" · weekly "+fx(hv.hrv_weekly_ms,0):""):"",
      hrvE?glossaryDef(hrvE,"intermediate"):"Overnight heart rate variability (ms).","Recovery")
    +tile("Resting HR",rh?fx(rh.rhr_bpm,0)+" bpm":"–",rh?esc(rh.date):"",
      rhrE?glossaryDef(rhrE,"intermediate"):"Lowest overnight resting heart rate (bpm).","Recovery")
    +'</div>';

  /* Sport-specific telemetry highlights & zone distributions */
  if(acts.length){
    var chips=[];
    var best20=maxOf(acts.map(function(a){return a.max_20min_power_w;}));
    var avgNP=mean(acts.map(function(a){return a.norm_power_w;}));
    var avgEF=mean(acts.map(function(a){return a.ef_w_per_bpm;}));
    var avgIF=mean(acts.map(function(a){return a.intensity_factor;}));
    var avgVI=mean(acts.map(function(a){return a.variability_index;}));
    var lastVO2=null;for(var vi=acts.length-1;vi>=0;vi--)if(isn(acts[vi].vo2max)){lastVO2=acts[vi];break;}
    var maxAlt=maxOf(acts.map(function(a){return a.max_elevation_m;}));
    var maxSpd=maxOf(acts.map(function(a){return a.max_speed_kmh;}));
    var totDesc=sumOf(acts.map(function(a){return a.elevation_loss_m;}));
    var avgVam=mean(acts.map(function(a){return a.vam_m_per_h;}));
    var avgGrit=mean(acts.map(function(a){return a.grit;}));
    var avgFlow=mean(acts.map(function(a){return a.flow;}));
    var totJumps=sumOf(acts.map(function(a){return a.jump_count;}));
    var avgCad=mean(acts.map(function(a){return a.avg_cadence;}));
    var avgResp=mean(acts.map(function(a){return a.avg_respiration_brpm;}));
    var avgDec=mean(acts.map(function(a){return a.decoupling_pct;}));
    var avgHr=mean(acts.map(function(a){return a.avg_hr_bpm;}));
    var maxHr=maxOf(acts.map(function(a){return a.max_hr_bpm;}));
    var avgAerTe=mean(acts.map(function(a){return a.aerobic_te;}));
    var avgAnaTe=mean(acts.map(function(a){return a.anaerobic_te;}));
    var avgLoad=mean(acts.map(function(a){return a.training_load;}));
    var avgBB=mean(acts.map(function(a){return a.body_battery_delta;}));
    var totCal=sumOf(acts.map(function(a){return a.calories;}));
    var totDur=sumOf(acts.map(function(a){return a.duration_s;}));
    var totDist=sumOf(acts.map(function(a){return a.distance_km;}));
    var totAsc=sumOf(acts.map(function(a){return a.elevation_gain_m;}));
    var avgSpd=mean(acts.map(function(a){return a.speed_kmh;}));
    var avgStride=mean(acts.map(function(a){return a.avg_stride_cm;}));
    var avgGct=mean(acts.map(function(a){return a.avg_gct_ms;}));
    var minTemp=maxOf(acts.map(function(a){return isn(a.temp_min_c)?-a.temp_min_c:null;}));
    if(minTemp!==null)minTemp=-minTemp;
    var maxTemp=maxOf(acts.map(function(a){return a.temp_max_c;}));

    function pushHr(){
      if(avgHr!==null)chips.push(["Avg / Peak HR",fx(avgHr,0)+" bpm",maxHr!==null?"max "+fx(maxHr,0)+" bpm":"","Mean heart rate across "+acts.length+" sessions and peak recorded HR.","Heart Rate"]);
    }
    function pushTe(){
      if(avgAerTe!==null)chips.push(["Avg Training Effect",fx(avgAerTe,1)+(avgAnaTe!==null?" / "+fx(avgAnaTe,1):""),avgAnaTe!==null?"aerobic / anaerobic (0–5)":"aerobic (0–5)","Garmin Firstbeat Aerobic / Anaerobic Training Effect (2–3 maintaining, 3–4 improving, 4+ high stimulus).","Training Effect"]);
    }
    function pushLoadBB(){
      if(avgLoad!==null)chips.push(["Avg Session Load",fx(avgLoad,0),avgBB!==null?"BB Δ "+fx(avgBB,0):"", "Mean Garmin EPOC training load per session and average Body Battery drain.","Training Load"]);
      else if(avgBB!==null)chips.push(["Avg Body Battery Δ",fx(avgBB,0),"per session","Mean Garmin Body Battery energy change per session.","Recovery"]);
    }
    function pushTemp(){
      if(minTemp!==null&&maxTemp!==null)chips.push(["Temp Range",fx(minTemp,0)+"–"+fx(maxTemp,0)+" °C","","Ambient / water temperature range recorded by the Garmin sensor.","Environment"]);
    }
    function pushCal(){
      if(totCal>0)chips.push(["Total Energy",fx(totCal/1000,1)+"k kcal",fx(totCal/acts.length,0)+" kcal/session","Cumulative estimated energy expenditure across selected sessions.","Energy"]);
    }

    if(selSport==="all"){
      chips.push(["Total Time",hrs(totDur),acts.length+" sessions · "+sports.length+" sports","Total recorded training time across all sports in the current dataset.","Volume"]);
      if(totDist>0)chips.push(["Total Distance",fx(totDist,0)+" km",totAsc>0?fx(totAsc,0)+" m↑"+(totDesc>0?" · "+fx(totDesc,0)+" m↓":""):"","Cumulative distance and elevation across all GPS/distance sports.","Volume"]);
      pushHr();
      pushTe();
      pushLoadBB();
      if(lastVO2)chips.push(["Latest VO2max",fx(lastVO2.vo2max,0),"on "+lastVO2.date+" ("+lastVO2.sport_label+")","Most recent Garmin estimated VO2max (mL/kg/min).","Aerobic Fitness"]);
      pushCal();
    }else if(selSport==="cycling"){
      if(best20!==null)chips.push(["Est. FTP (95% 20m)",fx(best20*0.95,0)+" W","20m peak "+fx(best20,0)+" W","Estimated Functional Threshold Power (95% of your best 20-minute power). Anchors cycling power zones and Intensity Factor.","Cycling Power"]);
      if(avgNP!==null)chips.push(["Avg Norm Power",fx(avgNP,0)+" W",avgIF!==null?"IF "+fx(avgIF,2)+(avgVI!==null?" · VI "+fx(avgVI,2):""):"","Average Normalized Power across rides with a power meter. Captures the true metabolic cost of surges and rolling climbs better than raw average watts.","Cycling Power"]);
      if(avgEF!==null)chips.push(["Efficiency (NP/HR)",fx(avgEF,2)+" W/bpm",avgDec!==null?"avg drift "+fx(avgDec,1)+"%":"","Cycling Efficiency Factor (Normalized Power ÷ Avg HR). Higher values over time indicate stronger aerobic fitness; avg drift is Pw:Hr decoupling.","Aerobic Fitness"]);
      if(avgCad!==null)chips.push(["Avg Cadence",fx(avgCad,0)+" rpm",avgResp!==null?"resp "+fx(avgResp,1)+" brpm":"","Mean pedaling revolutions per minute (rpm). Sustained endurance cycling typically sits at 80–95 rpm (70–85 rpm on steep gravel climbs).","Biomechanics"]);
      if(avgGrit!==null)chips.push(["Avg Grit / Flow",fx(avgGrit,1)+" / "+fx(avgFlow,1),totJumps>0?fx(totJumps,0)+" jumps":"","Garmin trail telemetry: higher Grit = rougher/steeper terrain; lower Flow = smoother momentum and cornering.","Off-Road Cycling"]);
      if(lastVO2)chips.push(["Cycling VO2max",fx(lastVO2.vo2max,0),"on "+lastVO2.date,"Latest Garmin estimated maximal oxygen uptake (mL/kg/min) from power-to-HR cycling sessions.","Aerobic Fitness"]);
      if(totAsc>0||totDesc>0)chips.push(["Ascent / Descent",fx(totAsc,0)+" m↑",totDesc>0?fx(totDesc,0)+" m↓"+(avgVam!==null?" · VAM "+fx(avgVam,0):""):"","Total climbing, descending, and average vertical ascent rate.","Climbing"]);
      pushHr();
      pushTe();
      pushTemp();
    }else if(selSport==="running"){
      if(avgEF!==null)chips.push(["Power Efficiency",fx(avgEF,2)+" W/bpm",avgNP!==null?"avg NP "+fx(avgNP,0)+" W":"","Running power-to-HR ratio (NP ÷ Avg HR). Higher values at matched effort reflect better aerobic economy.","Running"]);
      if(avgCad!==null)chips.push(["Avg Cadence",fx(avgCad,0)+" spm",(avgGct!==null?"GCT "+fx(avgGct,0)+" ms":"")+(avgStride!==null?(avgGct!==null?" · ":"")+"stride "+fx(avgStride,0)+" cm":""),"Average running steps per minute (spm), ground contact time (ms), and stride length (cm).","Biomechanics"]);
      if(avgDec!==null)chips.push(["Avg Decoupling",fx(avgDec,1)+"%","lower = more durable","Average first- vs. second-half aerobic drift across steady runs (<5% indicates solid durability).","Durability"]);
      if(lastVO2)chips.push(["Running VO2max",fx(lastVO2.vo2max,0),"on "+lastVO2.date,"Latest Garmin estimated VO2max (mL/kg/min) from running pace-to-HR telemetry.","Aerobic Fitness"]);
      pushHr();
      pushTe();
      pushLoadBB();
      if(totAsc>0)chips.push(["Total Elevation ↑",fx(totAsc,0)+" m",totDesc>0?fx(totDesc,0)+" m↓":"","Cumulative vertical gain and descent across selected runs.","Climbing"]);
    }else if(selSport==="skiing"||selSport==="hiking"){
      if(maxAlt!==null)chips.push(["Peak Altitude",fx(maxAlt,0)+" m","","Highest GPS/barometric elevation reached across the selected sessions.","Alpine"]);
      if(totDesc>0||totAsc>0)chips.push(["Ascent / Descent",fx(totAsc,0)+" m↑",totDesc>0?fx(totDesc,0)+" m↓":"","Cumulative vertical gain and eccentric downhill descent.","Alpine"]);
      if(avgVam!==null)chips.push(["Avg Climb Rate (VAM)",fx(avgVam,0)+" m/h","","Mean vertical ascent velocity (vertical meters climbed per hour).","Climbing"]);
      if(maxSpd!==null&&selSport==="skiing")chips.push(["Top Speed",fx(maxSpd,1)+" km/h","","Peak recorded downhill speed across selected ski sessions.","Skiing"]);
      if(avgCad!==null&&selSport==="hiking")chips.push(["Avg Cadence",fx(avgCad,0)+" spm",avgStride!==null?"stride "+fx(avgStride,0)+" cm":"","Average hiking step cadence and stride length.","Biomechanics"]);
      pushHr();
      pushTe();
      pushLoadBB();
      pushTemp();
    }else if(selSport==="climbing"){
      pushHr();
      pushTe();
      pushLoadBB();
      if(totAsc>0)chips.push(["Vertical Ascent",fx(totAsc,0)+" m",maxAlt!==null?"max alt "+fx(maxAlt,0)+" m"+(avgVam!==null?" · VAM "+fx(avgVam,0):""):"","Cumulative recorded vertical gain across outdoor/tracked climbs.","Climbing"]);
      chips.push(["Avg Session Time",hrs(totDur/acts.length),acts.length+" sessions · "+hrs(totDur)+" total","Average and total recorded climbing duration.","Volume"]);
      pushCal();
    }else if(selSport==="walking"){
      if(totDist>0)chips.push(["Total Distance",fx(totDist,1)+" km",avgSpd!==null?"avg "+fx(avgSpd,1)+" km/h":"","Total walking distance and mean speed.","Volume"]);
      if(totAsc>0)chips.push(["Ascent / Descent",fx(totAsc,0)+" m↑",totDesc>0?fx(totDesc,0)+" m↓":"","Cumulative vertical gain and descent on walks.","Elevation"]);
      if(avgCad!==null)chips.push(["Avg Cadence",fx(avgCad,0)+" spm",avgStride!==null?"stride "+fx(avgStride,0)+" cm":"","Average walking step rate and stride length.","Biomechanics"]);
      if(lastVO2)chips.push(["Estimated VO2max",fx(lastVO2.vo2max,0),"on "+lastVO2.date,"Latest Garmin VO2max estimate from brisk walking HR/pace.","Aerobic Fitness"]);
      pushHr();
      pushTe();
      pushLoadBB();
    }else if(selSport==="diving"){
      pushHr();
      pushTemp();
      chips.push(["Total Dive Time",hrs(totDur),acts.length+" dives · avg "+dur(totDur/acts.length),"Total recorded dive duration across sessions.","Volume"]);
      pushLoadBB();
      pushCal();
    }else if(selSport==="swimming"){
      if(totDist>0)chips.push(["Total Distance",fx(totDist,2)+" km",avgSpd!==null?"avg "+fx(avgSpd,1)+" km/h":"","Total swim distance and mean speed.","Volume"]);
      if(avgCad!==null)chips.push(["Stroke Cadence",fx(avgCad,0)+" spm","","Average swimming stroke rate per minute.","Biomechanics"]);
      pushHr();
      pushTe();
      pushLoadBB();
      pushTemp();
    }else if(selSport==="mindfulness"){
      pushHr();
      if(avgResp!==null)chips.push(["Avg Respiration",fx(avgResp,1)+" brpm","","Average breathing frequency (breaths/min) during mindfulness sessions.","Physiology"]);
      pushLoadBB();
      chips.push(["Total Time",hrs(totDur),acts.length+" sessions · avg "+dur(totDur/acts.length),"Total and average mindfulness duration.","Volume"]);
    }else{
      pushHr();
      pushTe();
      pushLoadBB();
      if(totDist>0)chips.push(["Total Distance",fx(totDist,1)+" km",totAsc>0?fx(totAsc,0)+" m↑":"","Cumulative distance and elevation.","Volume"]);
      chips.push(["Avg Session Time",hrs(totDur/acts.length),acts.length+" sessions · "+hrs(totDur)+" total","Average and total session duration.","Volume"]);
      pushCal();
    }

    /* Peak power curve for cycling */
    var pCurve=[];
    if(selSport==="cycling"){
      [
        ["5s","peak_power_5s_w","Peak 5-second neuromuscular sprint power."],
        ["1m","peak_power_1m_w","Peak 1-minute anaerobic capacity power."],
        ["5m","peak_power_5m_w","Peak 5-minute VO2max aerobic power."],
        ["20m","max_20min_power_w","Best 20-minute sustained power (95% ≈ estimated FTP)."],
        ["60m","peak_power_60m_w","Best 1-hour sustained threshold/endurance power."]
      ].forEach(function(pk){
        var mv=maxOf(acts.map(function(a){return a[pk[1]];}));
        if(mv!==null)pCurve.push([pk[0],fx(mv,0)+" W",pk[2]]);
      });
    }

    var hrZ=[0,0,0,0,0],pwZ=[0,0,0,0,0,0,0];
    acts.forEach(function(a){
      if(Array.isArray(a.hr_zones_s))for(var z=0;z<5;z++)if(isn(a.hr_zones_s[z]))hrZ[z]+=a.hr_zones_s[z];
      if(Array.isArray(a.power_zones_s))for(var pz=0;pz<7;pz++)if(isn(a.power_zones_s[pz]))pwZ[pz]+=a.power_zones_s[pz];
    });
    var hrLabels=["Z1 Easy","Z2 Aerobic","Z3 Tempo","Z4 Threshold","Z5 VO2max"];
    var hrCols=["bar","c3","c7","c2","c5"];
    var hrBar=zoneBarHtml("Heart rate zones ("+activeSportLabel()+")",hrZ,hrLabels,hrCols);
    var pwBar=selSport==="cycling"?zoneBarHtml("Power zones ("+activeSportLabel()+")",pwZ,["Z1 Rec","Z2 End","Z3 Tempo","Z4 Thr","Z5 VO2","Z6 Ana","Z7 Neuro"],["bar","c3","c6","c7","c2","c5","c4"]):"";

    /* Per-sport (when viewing All sports) or per-subtype (when viewing a sport with >1 subtypes) HR zone breakdown */
    var hrBreakdownHtml="";
    var grpMode=selSport==="all"?"sport":(selSub==="all"?"subtype":null);
    if(grpMode){
      var zGroups={};
      acts.forEach(function(a){
        if(!Array.isArray(a.hr_zones_s))return;
        var sTot=sumOf(a.hr_zones_s);
        if(sTot<=0)return;
        var gk=grpMode==="sport"?a.sport:a.activity_type;
        var gl=grpMode==="sport"?a.sport_label:a.activity_type_label;
        var g=zGroups[gk]||(zGroups[gk]={key:gk,sport:a.sport,label:gl,zones:[0,0,0,0,0],tot:0,cnt:0});
        for(var zi=0;zi<5;zi++)if(isn(a.hr_zones_s[zi]))g.zones[zi]+=a.hr_zones_s[zi];
        g.tot+=sTot;
        g.cnt++;
      });
      var zList=Object.keys(zGroups).map(function(k){return zGroups[k];}).sort(function(a,b){return b.tot-a.tot;});
      if(zList.length>1){
        hrBreakdownHtml='<div style="margin-top:10px"><div class="sub" style="margin:0 0 4px"><b>Heart rate zones by '+(grpMode==="sport"?'sport':'subtype')+'</b> · click any row to focus</div><div class="zrows">'
          +zList.map(function(g){
            var easyPct=(g.zones[0]+g.zones[1])/g.tot*100;
            var segs=g.zones.map(function(v,zi){
              var pct=v/g.tot*100;
              if(pct<0.5)return "";
              return '<div class="zseg" style="width:'+pct.toFixed(1)+'%;background:var(--'+hrCols[zi]+')"'+tipAttrs(g.label+": "+fx(pct,1)+"% ("+hrs(v)+") in "+hrLabels[zi]+".",g.label+" · "+hrLabels[zi],"HR Zone")+'></div>';
            }).join("");
            var attr=grpMode==="sport"?('data-sp="'+esc(g.key)+'"'):('data-sub-go="'+esc(g.key)+'"');
            return '<div class="zrow" '+attr+tipAttrs(g.cnt+" sessions · "+hrs(g.tot)+" in HR zones · "+fx(easyPct,0)+"% in Z1–Z2.",g.label,"HR Zones","Click to focus on "+g.label)+'>'
              +'<div class="blab"><i style="background:var(--'+sCol(g.sport)+')"></i>'+esc(g.label)+'</div>'
              +'<div class="zbar">'+segs+'</div>'
              +'<div class="bval">'+hrs(g.tot)+' · '+fx(easyPct,0)+'% Z1–2</div></div>';
          }).join("")+'</div></div>';
      }
    }

    if(chips.length||pCurve.length||hrBar||pwBar||hrBreakdownHtml){
      html+='<div class="card"><b>'+esc(activeSportLabel())+' telemetry & intensity zones</b>';
      if(chips.length){
        html+='<div class="kmetrics">'+chips.map(function(c){
          return '<div class="km"'+tipAttrs(c[3],c[0],c[4]||"Telemetry")+'><div class="l">'+esc(c[0])+'</div><div class="v">'+esc(c[1])+'</div>'+(c[2]?'<div class="d">'+esc(c[2])+'</div>':'')+'</div>';
        }).join("")+'</div>';
      }
      if(pCurve.length){
        html+='<div class="sub" style="margin:4px 0 2px"><b>Peak power curve (best efforts across '+acts.length+' rides)</b></div>'
          +'<div class="kmetrics">'+pCurve.map(function(p){
            return '<div class="km" style="min-width:95px"'+tipAttrs(p[2],p[0]+" Peak Power","Power Profile")+'><div class="l">'+esc(p[0])+' peak</div><div class="v">'+esc(p[1])+'</div></div>';
          }).join("")+'</div>';
      }
      html+=hrBar+hrBreakdownHtml+pwBar+'</div>';
    }
  }

  /* Sport breakdown card when viewing All sports across >1 sport */
  if(selSport==="all"&&sports.length>1){
    var agg={};
    allActs.forEach(function(a){
      var g=agg[a.sport]||(agg[a.sport]={key:a.sport,label:a.sport_label,cnt:0,hours:0,load:0,km:0,elev:0});
      g.cnt++;
      if(isn(a.duration_s))g.hours+=a.duration_s/3600;
      if(isn(a.training_load))g.load+=a.training_load;
      if(isn(a.distance_km))g.km+=a.distance_km;
      if(isn(a.elevation_gain_m))g.elev+=a.elevation_gain_m;
    });
    var bOpts=[["hours","Hours",function(g){return fx(g.hours,1)+" h";},"Compare sports by total moving/recorded hours."],
               ["load","Load",function(g){return fx(g.load,0);},"Compare sports by cumulative Garmin EPOC training load."],
               ["cnt","Sessions",function(g){return g.cnt+"x";},"Compare sports by total number of logged activities."],
               ["km","Distance",function(g){return fx(g.km,0)+" km";},"Compare sports by cumulative distance covered (km)."],
               ["elev","Elevation",function(g){return fx(g.elev,0)+" m";},"Compare sports by cumulative vertical ascent (meters)."]];
    var bo=bOpts.filter(function(x){return x[0]===ovBarMetric;})[0]||bOpts[0];
    var rows=Object.keys(agg).map(function(k){return agg[k];}).sort(function(a,b){return b[bo[0]]-a[bo[0]];});
    var mx=rows.length?Math.max(rows[0][bo[0]],1e-6):1;
    html+='<div class="card"><div class="row"><b>Sports breakdown</b><span style="flex:1"></span>'
      +bOpts.map(function(o){return '<button class="sm'+(o[0]===bo[0]?' on':'')+'" data-bm="'+o[0]+'"'+tipAttrs(o[3],"Rank by "+o[1],"Breakdown")+'>'+o[1]+'</button>';}).join("")
      +'</div><div class="bars">'
      +rows.map(function(g){
        var pct=Math.max(2,Math.round(g[bo[0]]/mx*100));
        return '<div class="brow" data-sp="'+esc(g.key)+'"'+tipAttrs(g.cnt+" sessions · "+fx(g.hours,1)+" h · "+fx(g.km,0)+" km · "+fx(g.elev,0)+" m↑",g.label,"Sport Breakdown","Click to focus dashboard on "+g.label)+'>'
          +'<div class="blab"><i style="background:var(--'+sCol(g.key)+')"></i>'+esc(g.label)+'</div>'
          +'<div class="btrack"><div class="bfill" style="width:'+pct+'%;background:var(--'+sCol(g.key)+')"></div></div>'
          +'<div class="bval">'+bo[2](g)+' · '+g.cnt+'x</div></div>';
      }).join("")
      +'</div></div>';
  }

  /* Recent activities quick list */
  if(acts.length){
    var rec=acts.slice(-6).reverse();
    html+='<div class="card"><b>Recent '+esc(activeSportLabel().toLowerCase())+'</b><div class="scroll" style="margin-top:6px"><table><thead><tr>'
      +'<th class="l">Date</th><th class="l">Sport</th><th class="l">Name</th><th>Duration</th><th>km</th><th>Pace/Speed</th><th>HR</th><th>Load</th>'
      +'</tr></thead><tbody>'
      +rec.map(function(a){
        return '<tr class="act" data-id="'+esc(a.id)+'"><td class="l">'+esc(a.date)+'</td>'
          +'<td class="l">'+badge(a.sport,a.activity_type_label)+'</td>'
          +'<td class="l">'+esc(a.name||"–")+'</td>'
          +'<td>'+dur(a.duration_s)+'</td>'
          +'<td>'+(isn(a.distance_km)&&a.distance_km>0?fx(a.distance_km,2):"–")+'</td>'
          +'<td>'+paceOrSpeed(a)+'</td>'
          +'<td>'+fx(a.avg_hr_bpm,0)+'</td>'
          +'<td>'+fx(a.training_load,0)+'</td></tr>';
      }).join("")
      +'</tbody></table></div></div>';
  }

  h.innerHTML=html;
  var goCoachBtn=document.getElementById("goCoach");
  if(goCoachBtn)goCoachBtn.onclick=function(){curTab="coach";openId=null;syncHash();render();window.scrollTo(0,0);};
  [].forEach.call(h.querySelectorAll("[data-bm]"),function(b){b.onclick=function(){ovBarMetric=b.getAttribute("data-bm");render();};});
  [].forEach.call(h.querySelectorAll("[data-sp]"),function(r){r.onclick=function(){selectSport(r.getAttribute("data-sp"),"all");};});
  [].forEach.call(h.querySelectorAll("[data-sub-go]"),function(r){r.onclick=function(){selectSport(selSport,r.getAttribute("data-sub-go"));};});
  [].forEach.call(h.querySelectorAll("tr.act"),function(tr){tr.onclick=function(){curTab="activities";openId=tr.getAttribute("data-id");syncHash();render();window.scrollTo(0,0);};});
};

function colsForSport(){
  var m=selSport==="all"?"all":sMode(selSport);
  var base=[
    ["date","Date",true,function(a){return a.date;},function(a){return esc(a.date);}],
    ["activity_type_label","Sport",true,function(a){return a.activity_type_label;},function(a){return badge(a.sport,a.activity_type_label);}],
    ["name","Name",true,function(a){return a.name;},function(a){return esc(a.name||"–");}],
    ["duration_s","Duration",false,function(a){return a.duration_s;},function(a){return dur(a.duration_s);}]
  ];
  if(selSport==="running"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["pace_s_per_km","Pace",false,function(a){return a.pace_s_per_km;},function(a){return pace(a.pace_s_per_km);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}],
      ["hr_at_ref_bpm","HR@ref",false,function(a){return a.hr_at_ref_bpm;},function(a){return fx(a.hr_at_ref_bpm);}],
      ["decoupling_pct","Decoup %",false,function(a){return a.decoupling_pct;},function(a){return fx(a.decoupling_pct);}]
    ]);
  }
  if(selSport==="cycling"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["speed_kmh","km/h",false,function(a){return a.speed_kmh;},function(a){return fx(a.speed_kmh,1);}],
      ["elevation_gain_m","Elev ↑",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
      ["norm_power_w","NP (W)",false,function(a){return a.norm_power_w||a.avg_power_w;},function(a){return fx(a.norm_power_w||a.avg_power_w,0);}],
      ["ef_w_per_bpm","EF",false,function(a){return a.ef_w_per_bpm;},function(a){return fx(a.ef_w_per_bpm,2);}],
      ["intensity_factor","IF",false,function(a){return a.intensity_factor;},function(a){return fx(a.intensity_factor,2);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["decoupling_pct","Pw:Hr %",false,function(a){return a.decoupling_pct;},function(a){return fx(a.decoupling_pct,1);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  if(selSport==="skiing"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["max_speed_kmh","Max km/h",false,function(a){return a.max_speed_kmh;},function(a){return fx(a.max_speed_kmh,1);}],
      ["elevation_gain_m","Elev ↑",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
      ["elevation_loss_m","Elev ↓",false,function(a){return a.elevation_loss_m;},function(a){return fx(a.elevation_loss_m,0);}],
      ["max_elevation_m","Max Alt",false,function(a){return a.max_elevation_m;},function(a){return fx(a.max_elevation_m,0);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  if(m==="elevation"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["elevation_gain_m","Elev ↑",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
      ["elevation_loss_m","Elev ↓",false,function(a){return a.elevation_loss_m;},function(a){return fx(a.elevation_loss_m,0);}],
      ["max_elevation_m","Max Alt",false,function(a){return a.max_elevation_m;},function(a){return fx(a.max_elevation_m,0);}],
      ["vam_m_per_h","VAM",false,function(a){return a.vam_m_per_h;},function(a){return fx(a.vam_m_per_h,0);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  if(m==="speed"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["speed_kmh","km/h",false,function(a){return a.speed_kmh;},function(a){return fx(a.speed_kmh,1);}],
      ["elevation_gain_m","Elev m",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["avg_power_w","Power",false,function(a){return a.avg_power_w;},function(a){return fx(a.avg_power_w,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  if(m==="pace"){
    return base.concat([
      ["distance_km","km",false,function(a){return a.distance_km;},function(a){return fx(a.distance_km,2);}],
      ["pace_s_per_km","Pace",false,function(a){return a.pace_s_per_km;},function(a){return pace(a.pace_s_per_km);}],
      ["elevation_gain_m","Elev m",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  if(m==="duration"){
    return base.concat([
      ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
      ["max_hr_bpm","Max HR",false,function(a){return a.max_hr_bpm;},function(a){return fx(a.max_hr_bpm,0);}],
      ["calories","kcal",false,function(a){return a.calories;},function(a){return fx(a.calories,0);}],
      ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
    ]);
  }
  return base.concat([
    ["distance_km","km",false,function(a){return a.distance_km;},function(a){return isn(a.distance_km)&&a.distance_km>0?fx(a.distance_km,2):"–";}],
    ["speed_kmh","Pace/Speed",false,function(a){return a.speed_kmh;},function(a){return paceOrSpeed(a);}],
    ["elevation_gain_m","Elev m",false,function(a){return a.elevation_gain_m;},function(a){return fx(a.elevation_gain_m,0);}],
    ["avg_hr_bpm","Avg HR",false,function(a){return a.avg_hr_bpm;},function(a){return fx(a.avg_hr_bpm,0);}],
    ["training_load","Load",false,function(a){return a.training_load;},function(a){return fx(a.training_load,0);}]
  ]);
}

views.activities=function(h){
  if(openId!==null){
    var found=allActs.filter(function(x){return String(x.id)===openId;})[0];
    if(found)return drill(h,found);
    openId=null;
  }
  var acts=filteredActs();
  if(searchQ){
    var q=searchQ.toLowerCase();
    acts=acts.filter(function(a){
      return String(a.name||"").toLowerCase().indexOf(q)>=0
        ||String(a.activity_type_label||"").toLowerCase().indexOf(q)>=0
        ||String(a.date||"").indexOf(q)>=0;
    });
  }
  var COLS=colsForSport();
  var col=COLS.filter(function(c){return c[0]===sortKey;})[0]||COLS[0];
  var rows=acts.slice().sort(function(a,b){
    var x=col[3](a),y=col[3](b),nx=x==null||x==="",ny=y==null||y==="";
    if(nx&&ny)return 0;if(nx)return 1;if(ny)return -1;
    return (typeof x==="string"?x.localeCompare(y):x-y)*sortDir;
  });
  var colTips={
    date:"Activity start date. Click to sort chronologically.",
    activity_type_label:"Garmin sport subtype.",
    name:"Activity title recorded in Garmin Connect.",
    duration_s:"Total recorded activity duration.",
    distance_km:"Total GPS/sensor distance in kilometers.",
    pace_s_per_km:"Average pace in minutes:seconds per km.",
    speed_kmh:"Average speed in km/h.",
    max_speed_kmh:"Peak recorded speed in km/h.",
    elevation_gain_m:"Total vertical meters climbed (ascent).",
    elevation_loss_m:"Total vertical meters descended.",
    max_elevation_m:"Highest elevation reached during the activity.",
    vam_m_per_h:"Vertical Ascent Rate (meters climbed per hour).",
    avg_hr_bpm:"Mean heart rate in beats per minute.",
    max_hr_bpm:"Peak heart rate recorded during the activity.",
    avg_power_w:"Mean power output in watts.",
    norm_power_w:"Normalized Power (NP) — physiologically weighted watts accounting for surges.",
    ef_w_per_bpm:"Efficiency Factor (NP ÷ Avg HR in W/bpm). Higher = stronger aerobic fitness.",
    intensity_factor:"Intensity Factor (NP ÷ FTP). ~0.60–0.75 easy, 0.75–0.85 tempo, 0.90–1.00 threshold.",
    decoupling_pct:"Aerobic decoupling (first- vs. second-half efficiency drift). <5% = strong durability.",
    hr_at_ref_bpm:"Normalised steady heart rate at your fixed reference running pace (lower = fitter).",
    training_load:"Garmin EPOC-based internal training load.",
    calories:"Estimated total kilocalories burned."
  };
  var t='<div class="card"><div class="row"><input type="search" id="aq" placeholder="Filter by name, type or date..." value="'+esc(searchQ)+'" style="min-width:220px;flex:1">'
    +'<span class="sub" style="margin:0">'+rows.length+' '+esc(activeSportLabel().toLowerCase())+'</span></div>'
    +(rows.length?'<div class="scroll"><table><thead><tr>'
      +COLS.map(function(c){return '<th class="'+(c[2]?'l':'')+'" data-k="'+c[0]+'"'+tipAttrs(colTips[c[0]]||("Sort by "+c[1]),c[1],"Column","Click to sort ascending / descending")+'>'+c[1]+(c[0]===col[0]?(sortDir>0?" ▲":" ▼"):"")+'</th>';}).join("")
      +'</tr></thead><tbody>'
      +rows.map(function(r){return '<tr class="act" data-id="'+esc(r.id)+'">'+COLS.map(function(c){return '<td class="'+(c[2]?'l':'')+'">'+c[4](r)+'</td>';}).join("")+'</tr>';}).join("")
      +'</tbody></table></div>':'<div class="empty">No matching activities</div>')
    +'</div>';
  h.innerHTML=t;
  var inp=document.getElementById("aq");
  inp.oninput=function(){searchQ=inp.value;render();var e2=document.getElementById("aq");if(e2){e2.focus();e2.setSelectionRange(searchQ.length,searchQ.length);}};
  [].forEach.call(h.querySelectorAll("th"),function(th){th.onclick=function(){var k=th.getAttribute("data-k");if(k===sortKey)sortDir=-sortDir;else{sortKey=k;sortDir=-1;}render();};});
  [].forEach.call(h.querySelectorAll("tr.act"),function(tr){tr.onclick=function(){openId=tr.getAttribute("data-id");render();window.scrollTo(0,0);};});
};

function drill(h,r){
  var sp=Array.isArray(r.splits)?r.splits:[];
  var mode=sMode(r.sport);
  var isSpeed=mode==="speed";
  var metaParts=[esc(r.date),dur(r.duration_s)];
  if(isn(r.distance_km)&&r.distance_km>0)metaParts.push(fx(r.distance_km,2)+" km");
  if(isSpeed&&isn(r.speed_kmh))metaParts.push(fx(r.speed_kmh,1)+" km/h");
  else if(isn(r.pace_s_per_km))metaParts.push(pace(r.pace_s_per_km)+" /km");
  if(isn(r.elevation_gain_m)&&r.elevation_gain_m>0)metaParts.push(fx(r.elevation_gain_m,0)+" m↑");
  if(isn(r.elevation_loss_m)&&r.elevation_loss_m>0)metaParts.push(fx(r.elevation_loss_m,0)+" m↓");
  if(isn(r.max_elevation_m)&&r.max_elevation_m>0)metaParts.push("max alt "+fx(r.max_elevation_m,0)+" m");
  if(isn(r.vam_m_per_h))metaParts.push("VAM "+fx(r.vam_m_per_h,0)+" m/h");
  if(isn(r.max_speed_kmh)&&isSpeed)metaParts.push("max "+fx(r.max_speed_kmh,1)+" km/h");
  if(isn(r.avg_hr_bpm))metaParts.push("avg HR "+fx(r.avg_hr_bpm,0)+(isn(r.max_hr_bpm)?" (max "+fx(r.max_hr_bpm,0)+")":""));
  if(isn(r.avg_power_w))metaParts.push("avg "+fx(r.avg_power_w,0)+" W"+(isn(r.norm_power_w)?" · NP "+fx(r.norm_power_w,0)+" W":""));
  if(isn(r.max_20min_power_w))metaParts.push("20m peak "+fx(r.max_20min_power_w,0)+" W");
  if(isn(r.ef_w_per_bpm))metaParts.push("EF "+fx(r.ef_w_per_bpm,2)+" W/bpm");
  if(isn(r.intensity_factor))metaParts.push("IF "+fx(r.intensity_factor,2));
  if(isn(r.variability_index))metaParts.push("VI "+fx(r.variability_index,2));
  if(isn(r.avg_cadence))metaParts.push("cadence "+fx(r.avg_cadence,0));
  if(isn(r.avg_respiration_brpm))metaParts.push("resp "+fx(r.avg_respiration_brpm,1)+" brpm");
  if(isn(r.vo2max))metaParts.push("VO2max "+fx(r.vo2max,0));
  if(isn(r.grit))metaParts.push("Grit "+fx(r.grit,1)+(isn(r.flow)?" · Flow "+fx(r.flow,1):""));
  if(isn(r.jump_count))metaParts.push(fx(r.jump_count,0)+" jumps");
  if(isn(r.aerobic_te))metaParts.push("TE "+fx(r.aerobic_te,1)+"/"+fx(r.anaerobic_te||0,1));
  if(isn(r.training_load))metaParts.push("load "+fx(r.training_load,0));
  if(isn(r.body_battery_delta))metaParts.push("BB "+fx(r.body_battery_delta,0));
  if(isn(r.temp_min_c)&&isn(r.temp_max_c))metaParts.push(fx(r.temp_min_c,0)+"–"+fx(r.temp_max_c,0)+" °C");
  if(isn(r.calories))metaParts.push(fx(r.calories,0)+" kcal");
  if(isn(r.hr_at_ref_bpm))metaParts.push("HR@ref "+fx(r.hr_at_ref_bpm));
  if(isn(r.decoupling_pct))metaParts.push("decoupling "+fx(r.decoupling_pct)+"%");

  function hasField(f){return sp.some(function(s){return isn(s[f]);});}
  var spCols=[["index",r.sport==="running"?"km":"Lap",function(s,i){return isn(s.index)?s.index+1:i+1;}]];
  if(r.sport!=="running"&&hasField("distance_km"))spCols.push(["distance_km","km",function(s){return fx(s.distance_km,2);}]);
  if(hasField("duration_s"))spCols.push(["duration_s","Time",function(s){return dur(s.duration_s);}]);
  if(isSpeed&&hasField("speed_kmh"))spCols.push(["speed_kmh","km/h",function(s){return fx(s.speed_kmh,1);}]);
  else if(hasField("gap_pace_s_per_km"))spCols.push(["gap_pace_s_per_km",r.sport==="running"?"GAP pace":"Pace",function(s){return pace(s.gap_pace_s_per_km);}]);
  if(hasField("hr_bpm"))spCols.push(["hr_bpm","HR",function(s){return fx(s.hr_bpm,0);}]);
  if(hasField("power_w"))spCols.push(["power_w","Power",function(s){return fx(s.power_w,0);}]);
  if(hasField("elevation_gain_m"))spCols.push(["elevation_gain_m","Elev m",function(s){return fx(s.elevation_gain_m,0);}]);
  if(hasField("cadence_spm"))spCols.push(["cadence_spm","Cadence",function(s){return fx(s.cadence_spm,0);}]);
  if(hasField("gct_ms"))spCols.push(["gct_ms","GCT",function(s){return fx(s.gct_ms,0);}]);
  if(hasField("stride_cm"))spCols.push(["stride_cm","Stride",function(s){return fx(s.stride_cm,1);}]);

  var hasPaceOrSpeed=isSpeed?hasField("speed_kmh"):hasField("gap_pace_s_per_km");
  var hasHr=hasField("hr_bpm");
  var hasPwr=hasField("power_w");

  var html='<button class="back" id="back"'+tipAttrs("Return to the "+activeSportLabel().toLowerCase()+" activity list","Back","Navigation")+'>← Back to '+esc(activeSportLabel().toLowerCase())+'</button>'
    +'<div class="card"><div class="row" style="margin-bottom:4px"><b>'+esc(r.name||r.id)+'</b> '+badge(r.sport,r.activity_type_label)+'</div>'
    +'<div class="sub" style="margin:0">'+metaParts.join(" · ")+'</div></div>';

  var dbRec=debriefByActId[String(r.id)];
  var actNote=noteByActId[String(r.id)];
  if(dbRec||actNote){
    html+='<div class="card">';
    if(dbRec){
      var dObj=dbRec.debrief;
      var vst=dObj.verdict||"info";
      html+='<div class="row" style="margin-bottom:4px"><b>Coach Session Debrief</b><span class="st st-'+esc(vst)+'">'+esc(vst)+'</span>'
        +'<span style="flex:1"></span><span class="sub" style="margin:0">'+esc(dbRec.date||"")+(dbRec.model?' · '+esc(dbRec.model):'')+'</span></div>'
        +'<p class="prose" style="margin:2px 0 4px">'+esc(dObj.summary||"")+'</p>'
        +(dObj.takeaway?'<div class="sub" style="margin:0"><b>Takeaway:</b> '+esc(dObj.takeaway)+'</div>':'');
    }
    if(actNote){
      var nMeta=[];
      if(isn(actNote.rpe))nMeta.push("RPE "+actNote.rpe+"/10");
      if(isn(actNote.soreness))nMeta.push("soreness "+actNote.soreness+"/5");
      if(Array.isArray(actNote.tags)&&actNote.tags.length)nMeta.push("#"+actNote.tags.join(" #"));
      html+='<div class="sub" style="margin:'+(dbRec?'8px':'0')+' 0 0"><b>Athlete note'+(nMeta.length?' ('+esc(nMeta.join(" · "))+')':'')+':</b> '+esc(actNote.text||"")+'</div>';
    }
    html+='</div>';
  }

  if(sp.length&&(hasPaceOrSpeed||hasHr||hasPwr)){
    html+='<div class="card">';
    if(hasPaceOrSpeed)html+='<div id="d1"></div>';
    if(hasHr)html+='<div id="d2"></div>';
    if(hasPwr&&r.sport!=="running")html+='<div id="d3"></div>';
    html+='</div>';
  }
  if(sp.length){
    html+='<div class="card scroll"><table><thead><tr>'
      +spCols.map(function(c){return '<th>'+c[1]+'</th>';}).join("")
      +'</tr></thead><tbody>'
      +sp.map(function(s,i){return '<tr>'+spCols.map(function(c){return '<td>'+c[2](s,i)+'</td>';}).join("")+'</tr>';}).join("")
      +'</tbody></table></div>';
  }else{
    html+='<div class="card empty">No lap splits recorded for this activity</div>';
  }

  h.innerHTML=html;
  document.getElementById("back").onclick=function(){openId=null;render();};
  if(sp.length){
    function xs(f){return sp.map(function(s,i){return [(isn(s.index)?s.index:i)+1,s[f]];});}
    var xd=[0.5,Math.max(sp.length,2)+0.5],kf=function(x){return (r.sport==="running"?x+" km":"Lap "+x);},ti=[];
    for(var i=1;i<=sp.length;i++)ti.push(i);
    if(ti.length>12)ti=ti.filter(function(_,k){return k%Math.ceil(ti.length/12)===0;});
    if(hasPaceOrSpeed){
      if(isSpeed)chart(document.getElementById("d1"),{h:170,xDomain:xd,xTicks:ti,xFmt:kf,yFmt:function(v){return fx(v,1);},series:[{name:"Speed",color:sCol(r.sport),kind:"line",dots:true,pts:xs("speed_kmh"),fmt:function(v){return fx(v,1)+" km/h";}}]});
      else chart(document.getElementById("d1"),{h:170,xDomain:xd,xTicks:ti,xFmt:kf,yFmt:pace,series:[{name:r.sport==="running"?"GAP pace":"Pace",color:sCol(r.sport),kind:"line",dots:true,pts:xs("gap_pace_s_per_km"),fmt:function(v){return pace(v)+" /km";}}]});
    }
    if(hasHr)chart(document.getElementById("d2"),{h:170,xDomain:xd,xTicks:ti,xFmt:kf,yFmt:function(v){return fx(v,0);},series:[{name:"HR",color:"c2",kind:"line",dots:true,pts:xs("hr_bpm"),fmt:function(v){return fx(v,0)+" bpm";}}]});
    if(hasPwr&&r.sport!=="running")chart(document.getElementById("d3"),{h:170,xDomain:xd,xTicks:ti,xFmt:kf,yFmt:function(v){return fx(v,0);},series:[{name:"Power",color:"c4",kind:"line",dots:true,pts:xs("power_w"),fmt:function(v){return fx(v,0)+" W";}}]});
  }
}

/* ---------- Trends view (works for all sports) ---------- */
function trendOptionsFor(acts){
  var opts=[];
  var has=function(f){return acts.some(function(a){return isn(a[f])&&a[f]>0;});};
  var hasAny=function(f){return acts.some(function(a){return isn(a[f]);});};
  if(hasAny("hr_at_ref_bpm")){
    opts.push({k:"hr_at_ref_bpm",label:"HR @ ref pace",unit:"bpm",yLabel:"HR at "+(REF?pace(REF)+" /km":"ref pace")+" (bpm) — lower = fitter",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v)+" bpm";}});
  }
  if(selSport==="cycling"&&has("ef_w_per_bpm")){
    opts.push({k:"ef_w_per_bpm",label:"Efficiency (W/bpm)",unit:"W/bpm",yLabel:"Efficiency Factor (NP / HR, W/bpm) — higher = fitter",yFmt:function(v){return fx(v,2);},fmt:function(v){return fx(v,2)+" W/bpm";}});
  }
  if(selSport==="cycling"&&has("norm_power_w")){
    opts.push({k:"norm_power_w",label:"Norm Power (W)",unit:"W",yLabel:"Normalized Power (W)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" W";}});
  }
  if(selSport==="cycling"&&has("max_20min_power_w")){
    opts.push({k:"max_20min_power_w",label:"20-min Peak (W)",unit:"W",yLabel:"Best 20-minute power (W)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" W";}});
  }
  if(sMode(selSport)==="speed"&&has("speed_kmh")){
    opts.push({k:"speed_kmh",label:"Speed (km/h)",unit:"km/h",yLabel:"Average speed (km/h)",yFmt:function(v){return fx(v,1);},fmt:function(v){return fx(v,1)+" km/h";}});
  }
  if(has("ef_w_per_bpm")&&!opts.some(function(o){return o.k==="ef_w_per_bpm";})){
    opts.push({k:"ef_w_per_bpm",label:"Efficiency (W/bpm)",unit:"W/bpm",yLabel:"Efficiency Factor (NP / HR, W/bpm)",yFmt:function(v){return fx(v,2);},fmt:function(v){return fx(v,2)+" W/bpm";}});
  }
  if(has("avg_power_w")){
    opts.push({k:"avg_power_w",label:"Avg Power (W)",unit:"W",yLabel:"Average power (W)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" W";}});
  }
  if(has("intensity_factor")){
    opts.push({k:"intensity_factor",label:"Intensity Factor",unit:"IF",yLabel:"Intensity Factor (IF)",yFmt:function(v){return fx(v,2);},fmt:function(v){return fx(v,2);}});
  }
  if(has("variability_index")){
    opts.push({k:"variability_index",label:"Variability (VI)",unit:"VI",yLabel:"Variability Index (NP / Avg Power)",yFmt:function(v){return fx(v,2);},fmt:function(v){return fx(v,2);}});
  }
  if(hasAny("decoupling_pct")){
    opts.push({k:"decoupling_pct",label:"Decoupling (%)",unit:"%",yLabel:"Aerobic decoupling (%) — lower = more durable",yFmt:function(v){return fx(v,1);},fmt:function(v){return fx(v,1)+"%";}});
  }
  if(sMode(selSport)==="elevation"&&has("elevation_gain_m")){
    opts.push({k:"elevation_gain_m",label:"Elevation ↑ (m)",unit:"m",yLabel:"Elevation gain (m)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" m";}});
  }
  if(selSport==="skiing"&&has("elevation_loss_m")){
    opts.push({k:"elevation_loss_m",label:"Descent ↓ (m)",unit:"m",yLabel:"Elevation descent (m)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" m";}});
  }
  if(has("training_load")){
    opts.push({k:"training_load",label:"Training load",unit:"load",yLabel:"Activity training load",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0);}});
  }
  if((sMode(selSport)==="pace"||selSport==="running")&&has("pace_s_per_km")){
    opts.push({k:"pace_s_per_km",label:"Pace (/km)",unit:"s/km",yLabel:"Average pace (/km) — lower = faster",yFmt:pace,fmt:function(v){return pace(v)+" /km";}});
  }
  if(has("avg_hr_bpm")){
    opts.push({k:"avg_hr_bpm",label:"Avg HR",unit:"bpm",yLabel:"Average heart rate (bpm)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" bpm";}});
  }
  if(has("vo2max")){
    opts.push({k:"vo2max",label:"VO2max",unit:"ml/kg/m",yLabel:"Estimated VO2max",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,1);}});
  }
  if(has("avg_cadence")){
    opts.push({k:"avg_cadence",label:"Cadence",unit:selSport==="cycling"?"rpm":"spm",yLabel:"Average cadence",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0);}});
  }
  if(has("vam_m_per_h")){
    opts.push({k:"vam_m_per_h",label:"VAM (m/h)",unit:"m/h",yLabel:"Vertical ascent rate (m/h)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" m/h";}});
  }
  if(has("grit")){
    opts.push({k:"grit",label:"Grit",unit:"",yLabel:"Trail Grit (difficulty)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,1);}});
  }
  if(has("flow")){
    opts.push({k:"flow",label:"Flow",unit:"",yLabel:"Trail Flow — lower = smoother",yFmt:function(v){return fx(v,1);},fmt:function(v){return fx(v,2);}});
  }
  if(has("avg_respiration_brpm")){
    opts.push({k:"avg_respiration_brpm",label:"Respiration",unit:"brpm",yLabel:"Average respiration (breaths/min)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,1)+" brpm";}});
  }
  if(has("aerobic_te")){
    opts.push({k:"aerobic_te",label:"Aerobic TE",unit:"",yLabel:"Aerobic Training Effect (0–5)",yFmt:function(v){return fx(v,1);},fmt:function(v){return fx(v,1);}});
  }
  if(has("distance_km")){
    opts.push({k:"distance_km",label:"Distance (km)",unit:"km",yLabel:"Distance (km)",yFmt:function(v){return fx(v,1);},fmt:function(v){return fx(v,2)+" km";}});
  }
  if(has("elevation_gain_m")&&!opts.some(function(o){return o.k==="elevation_gain_m";})){
    opts.push({k:"elevation_gain_m",label:"Elevation ↑ (m)",unit:"m",yLabel:"Elevation gain (m)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" m";}});
  }
  if(has("max_elevation_m")){
    opts.push({k:"max_elevation_m",label:"Max Alt (m)",unit:"m",yLabel:"Peak elevation (m)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" m";}});
  }
  if(has("temp_max_c")){
    opts.push({k:"temp_max_c",label:"Max Temp (°C)",unit:"°C",yLabel:"Peak ambient temperature (°C)",yFmt:function(v){return fx(v,0);},fmt:function(v){return fx(v,0)+" °C";}});
  }
  if(has("duration_s")){
    opts.push({k:"duration_min",label:"Duration (min)",unit:"min",yLabel:"Duration (minutes)",yFmt:function(v){return fx(v,0);},fmt:function(v){return dur(v*60);},get:function(a){return isn(a.duration_s)?a.duration_s/60:null;}});
  }
  return opts;
}

function fmtSlope(v,unit){
  if(!isn(v))return "–";
  return (v>=0?"+":"")+fx(v,1)+(unit?" "+unit:"")+" / 30d";
}

views.trends=function(h){
  var acts=filteredActs();
  var opts=trendOptionsFor(acts);
  var opt=opts.filter(function(o){return o.k===trendMetric;})[0]||opts[0];
  if(!opt){h.innerHTML='<div class="card empty">No trend data for '+esc(activeSportLabel())+'</div>';return;}
  trendMetric=opt.k;
  var getVal=opt.get||function(a){return a[opt.k];};
  var rs=acts.filter(function(a){return isn(getVal(a))&&day(a.date)!==null&&(!trendFrom||a.date>=trendFrom)&&(!trendTo||a.date<=trendTo);});
  var pairs=rs.map(function(a){return [day(a.date),getVal(a)];});
  var dots=rs.map(function(a){return [day(a.date),getVal(a),{color:sCol(a.sport),label:(a.name||a.activity_type_label)+" ("+a.activity_type_label+")"}];});
  var rMean=rs.map(function(a,i){return [day(a.date),mean(rs.slice(Math.max(0,i-4),i+1).map(getVal))];});
  var rMed=rs.map(function(a,i){return [day(a.date),median(rs.slice(Math.max(0,i-4),i+1).map(getVal))];});
  var f0=avgLine(pairs);
  var f1=polyFit(pairs,1);
  var f2=polyFit(pairs,2);

  var series=[{key:"pts",name:opt.label,legendName:activeSportLabel(),color:selSport==="all"?"c1":sCol(selSport),kind:"dot",pts:dots,fmt:opt.fmt}];
  if(f0)series.push({key:"avg",name:"Average",legendName:"Avg (deg 0)",color:"mute",kind:"line",dash:true,noSnap:true,hidden:!fitModels.avg,evalAt:f0.evalAt,pts:f0.pts,fmt:opt.fmt,stat:"Avg: "+opt.fmt(f0.avg)});
  series.push({key:"mean",name:"Rolling mean",legendName:"Rolling mean (5)",color:"c2",kind:"line",hidden:!fitModels.mean,pts:rMean,fmt:opt.fmt});
  series.push({key:"median",name:"Rolling median",legendName:"Rolling median (5)",color:"c6",kind:"line",hidden:!fitModels.median,pts:rMed,fmt:opt.fmt});
  if(f1)series.push({key:"deg1",name:"Linear (deg 1)",color:"c3",kind:"line",dash:true,noSnap:true,hidden:!fitModels.deg1,evalAt:f1.evalAt,pts:f1.pts,fmt:opt.fmt,stat:"Linear (deg 1): "+fmtSlope(f1.slope30,opt.unit)+(f1.r2!==null?" (R²="+fx(f1.r2,2)+")":"")});
  if(f2)series.push({key:"deg2",name:"Quadratic (deg 2)",color:"c4",kind:"line",dash:true,noSnap:true,hidden:!fitModels.deg2,evalAt:f2.evalAt,pts:f2.pts,fmt:opt.fmt,stat:"Quadratic (deg 2): recent "+fmtSlope(f2.slope30,opt.unit)+(f2.r2!==null?" (R²="+fx(f2.r2,2)+")":"")});

  var tTips={
    hr_at_ref_bpm:"Normalised steady HR at your fixed reference pace (lower = better aerobic fitness).",
    ef_w_per_bpm:"Efficiency Factor: Normalized Power ÷ Avg HR (W/bpm). Rising trend = stronger aerobic engine.",
    norm_power_w:"Normalized Power (NP) — physiologically weighted watts capturing surges and climbs.",
    max_20min_power_w:"Best 20-minute sustained power per ride (~95% estimates FTP).",
    speed_kmh:"Mean activity speed in km/h.",
    avg_power_w:"Arithmetic average power across the session (watts).",
    intensity_factor:"Intensity Factor (NP ÷ FTP): relative session intensity vs. threshold.",
    variability_index:"Variability Index (NP ÷ Avg Power): ~1.05 steady road, 1.20+ punchy gravel/MTB.",
    decoupling_pct:"Aerobic decoupling (%) comparing 1st vs. 2nd half efficiency. <5% indicates solid durability.",
    elevation_gain_m:"Total vertical meters climbed per session.",
    elevation_loss_m:"Total vertical meters descended per session.",
    training_load:"Garmin EPOC-based internal training load per session.",
    pace_s_per_km:"Average pace per kilometer (lower = faster).",
    avg_hr_bpm:"Mean heart rate across the session (bpm).",
    vo2max:"Garmin estimated maximal oxygen uptake (mL/kg/min).",
    avg_cadence:"Average turnover (rpm on bike, steps/min running).",
    vam_m_per_h:"Vertical Ascent Rate in meters climbed per hour.",
    grit:"Garmin trail difficulty score (gradient, turns, surface roughness — higher = harder).",
    flow:"Garmin trail smoothness score (lower = smoother momentum and fewer braking spikes).",
    avg_respiration_brpm:"Average breathing rate in breaths per minute (brpm).",
    aerobic_te:"Garmin Aerobic Training Effect (0–5 scale; 2–3 maintaining, 3–4 improving, 4+ high).",
    distance_km:"Total session distance in kilometers.",
    max_elevation_m:"Highest altitude reached in the session (meters).",
    temp_max_c:"Peak ambient device temperature during the session (°C).",
    duration_min:"Total recorded activity duration in minutes."
  };
  h.innerHTML='<div class="card"><div class="row">'
    +opts.map(function(o){return '<button class="sm'+(o.k===opt.k?' on':'')+'" data-tm="'+o.k+'"'+tipAttrs(tTips[o.k]||o.yLabel,o.label,"Trend Metric")+'>'+esc(o.label)+'</button>';}).join("")
    +'<span style="flex:1"></span><label'+tipAttrs("Filter trend chart to activities on or after this date","Start Date","Filter")+'>From <input type="date" id="tf" value="'+esc(trendFrom)+'"></label>'
    +'<label'+tipAttrs("Filter trend chart to activities on or before this date","End Date","Filter")+'>To <input type="date" id="tt" value="'+esc(trendTo)+'"></label>'
    +'<button class="sm" id="tr"'+tipAttrs("Clear custom date filters and show the full time range","Reset Range","Filter")+'>Reset</button></div>'
    +'<div id="c"></div></div>';
  [].forEach.call(h.querySelectorAll("[data-tm]"),function(b){b.onclick=function(){trendMetric=b.getAttribute("data-tm");render();};});
  function go(){trendFrom=document.getElementById("tf").value;trendTo=document.getElementById("tt").value;render();}
  document.getElementById("tf").onchange=go;document.getElementById("tt").onchange=go;
  document.getElementById("tr").onclick=function(){trendFrom=trendTo="";render();};

  chart(document.getElementById("c"),{
    id:"trends",
    h:320,xFmt:dateFmt,xTicks:dots.length?dateTicks(dots[0][0],dots[dots.length-1][0],700):[],
    yFmt:opt.yFmt,yLabel:opt.yLabel,
    statsFn:function(vis){return vis.filter(function(s){return s.stat;}).map(function(s){return s.stat;}).join(" · ");},
    series:series
  });
};

/* ---------- Weekly volume (computed dynamically for selected sport) ---------- */
views.weekly=function(h){
  var acts=filteredActs();
  var mode=selSport==="all"?"all":sMode(selSport);
  var wOpts=[
    {k:"hours",label:"Hours",yLabel:"hours per week",fmt:function(v){return fx(v,1)+" h";},yFmt:function(v){return fx(v,1);}},
    {k:"distance_km",label:"Distance (km)",yLabel:"km per week",fmt:function(v){return fx(v,1)+" km";},yFmt:function(v){return fx(v,0);}},
    {k:"elevation_gain_m",label:"Elevation (m)",yLabel:"m elevation per week",fmt:function(v){return fx(v,0)+" m";},yFmt:function(v){return fx(v,0);}},
    {k:"count",label:"Sessions",yLabel:"sessions per week",fmt:function(v){return fx(v,0)+" sessions";},yFmt:function(v){return fx(v,0);}}
  ];
  var defWk=(selSport==="running"||selSport==="cycling")?"distance_km":(mode==="elevation"?"elevation_gain_m":"hours");
  var opt=wOpts.filter(function(o){return o.k===weekMetric;})[0]||wOpts.filter(function(o){return o.k===defWk;})[0]||wOpts[0];
  weekMetric=opt.k;

  var byW={};
  acts.forEach(function(a){
    var wk=isoWeek(a.date);if(!wk)return;
    var g=byW[wk]||(byW[wk]={week:wk,count:0,distance_km:0,hours:0,elevation_gain_m:0,training_load:0});
    g.count++;
    if(isn(a.distance_km))g.distance_km+=a.distance_km;
    if(isn(a.duration_s))g.hours+=a.duration_s/3600;
    if(isn(a.elevation_gain_m))g.elevation_gain_m+=a.elevation_gain_m;
    if(isn(a.training_load))g.training_load+=a.training_load;
  });
  var ws=Object.keys(byW).sort().map(function(k){return byW[k];});
  if(!ws.length&&Array.isArray(B.weekly)&&B.weekly.length&&selSport==="all"){
    ws=B.weekly.slice().sort(function(a,b){return String(a.week).localeCompare(String(b.week));}).map(function(w){
      return {week:w.week,count:w.runs||0,distance_km:w.distance_km||0,hours:(w.duration_s||0)/3600,elevation_gain_m:0,training_load:w.training_load||0};
    });
  }
  var wPts=ws.map(function(w,i){return [i,w[opt.k]];});
  var wAvg=avgLine(wPts);
  var wSeries=[
    {key:"primary",name:opt.label,color:null,kind:"bar",axis:0,pts:wPts,fmt:opt.fmt},
    {key:"load",name:"Training load",color:"c2",kind:"line",dots:true,axis:1,pts:ws.map(function(w,i){return [i,w.training_load];}),fmt:function(v){return fx(v,0);}}
  ];
  if(wAvg){
    wSeries.push({key:"avg",name:"Weekly avg",legendName:"Avg ("+opt.fmt(wAvg.avg)+")",color:"mute",kind:"line",dash:true,noSnap:true,axis:0,evalAt:wAvg.evalAt,pts:wAvg.pts,fmt:opt.fmt});
  }
  var wmTips={
    hours:"Total weekly training hours alongside cumulative training load.",
    distance_km:"Total weekly distance in kilometers alongside training load.",
    elevation_gain_m:"Total weekly vertical meters climbed alongside training load.",
    count:"Number of logged sessions per ISO week alongside training load."
  };
  h.innerHTML='<div class="card"><div class="row">'
    +wOpts.map(function(o){return '<button class="sm'+(o.k===opt.k?' on':'')+'" data-wm="'+o.k+'"'+tipAttrs(wmTips[o.k]||o.yLabel,o.label,"Weekly Metric")+'>'+o.label+'</button>';}).join("")
    +'</div><div id="c"></div></div>';
  [].forEach.call(h.querySelectorAll("[data-wm]"),function(b){b.onclick=function(){weekMetric=b.getAttribute("data-wm");render();};});
  var lab=function(x){var w=ws[Math.round(x)];return w?w.week:"";};
  var step=Math.max(1,Math.ceil(ws.length/8)),ti=[];for(var i=0;i<ws.length;i+=step)ti.push(i);
  chart(document.getElementById("c"),{
    id:"weekly",
    h:320,xFmt:lab,xTicks:ti,yLabel:opt.yLabel,y2Label:"training load",yFmt:opt.yFmt,y2Fmt:function(v){return fx(v,0);},
    series:wSeries
  });
};

/* ---------- Overnight health (with date zoom presets & regression fits) ---------- */
views.health=function(h){
  if(!health.length){h.innerHTML='<div class="card empty">No health data</div>';return;}
  var allH=health.filter(function(d){return day(d.date)!==null;}).sort(function(a,b){return String(a.date).localeCompare(String(b.date));});
  var lastDay=allH.length?day(allH[allH.length-1].date):null;
  var hs=allH.filter(function(d){return (!healthFrom||d.date>=healthFrom)&&(!healthTo||d.date<=healthTo);});
  var presets=[[30,"30d","Zoom health charts to the most recent 30 days."],[90,"90d","Zoom health charts to the most recent 90 days."],[180,"180d","Zoom health charts to the most recent 180 days."],[365,"1y","Zoom health charts to the most recent 12 months."],[0,"All","Show the entire stored overnight health history."]];
  var hfBtns=[
    ["avg","Avg","Toggle the horizontal mean (degree-0) reference line across all 3 health charts."],
    ["mean","7d rolling mean","Toggle the 7-day rolling average curve to separate true trends from single-night noise."],
    ["deg1","Linear (deg 1)","Toggle a straight linear regression fit (degree 1) showing 30-day direction across all 3 health charts."],
    ["deg2","Quadratic (deg 2)","Toggle a curved quadratic regression fit (degree 2) capturing seasonal bends or recovery inflection."]
  ];
  h.innerHTML='<div class="card"><div class="row">'
    +presets.map(function(p){return '<button class="sm" data-hp="'+p[0]+'"'+tipAttrs(p[2],"Range: "+p[1],"Zoom")+'>'+p[1]+'</button>';}).join("")
    +'<label'+tipAttrs("Start date for overnight health charts","Start Date","Filter")+'>From <input type="date" id="hf" value="'+esc(healthFrom)+'"></label>'
    +'<label'+tipAttrs("End date for overnight health charts","End Date","Filter")+'>To <input type="date" id="ht" value="'+esc(healthTo)+'"></label>'
    +'<span style="flex:1"></span><span class="sub" style="margin:0">All charts:</span>'
    +hfBtns.map(function(b){return '<button class="sm'+(healthFits[b[0]]?' on':'')+'" data-hfit="'+b[0]+'"'+tipAttrs(b[2],b[1],"Overlay")+'>'+b[1]+'</button>';}).join("")
    +'</div></div>'
    +'<div class="card"><b'+tipAttrs(glossaryDef(lookupGlossaryTip("HRV","intermediate"),"intermediate"),"Overnight HRV","Recovery")+'>HRV</b><div id="h1"></div></div>'
    +'<div class="card"><b'+tipAttrs(glossaryDef(lookupGlossaryTip("RHR","intermediate"),"intermediate"),"Resting Heart Rate","Recovery")+'>Resting heart rate</b><div id="h2"></div></div>'
    +'<div class="card"><b'+tipAttrs(glossaryDef(lookupGlossaryTip("sleep duration","intermediate"),"intermediate"),"Sleep Duration","Recovery")+'>Sleep</b><div id="h3"></div></div>';
  function go(){healthFrom=document.getElementById("hf").value;healthTo=document.getElementById("ht").value;render();}
  document.getElementById("hf").onchange=go;document.getElementById("ht").onchange=go;
  [].forEach.call(h.querySelectorAll("[data-hfit]"),function(b){b.onclick=function(){
    var k=b.getAttribute("data-hfit");
    healthFits[k]=!healthFits[k];
    ["h1","h2","h3"].forEach(function(cid){hiddenCurves[cid+"::"+k]=!healthFits[k];});
    render();
  };});
  [].forEach.call(h.querySelectorAll("[data-hp]"),function(b){b.onclick=function(){
    var n=Number(b.getAttribute("data-hp"));
    if(!n||lastDay===null){healthFrom="";healthTo="";}else{healthFrom=dayStr(lastDay-n+1);healthTo="";}
    render();
  };});
  if(!hs.length){document.getElementById("h1").innerHTML='<div class="empty">No data in range</div>';return;}
  var xs=hs.map(function(d){return day(d.date);}),xd=[Math.min.apply(null,xs),Math.max.apply(null,xs)];
  var tk=dateTicks(xd[0],xd[1],700);
  function P(f){return hs.map(function(d){return [day(d.date),isn(d[f])?d[f]:null];});}
  function rollMean(pts,win){
    return pts.map(function(p,i){
      var vals=[];
      for(var k=Math.max(0,i-win+1);k<=i;k++)if(isn(pts[k][1]))vals.push(pts[k][1]);
      return [p[0],mean(vals)];
    });
  }
  function renderHealthCard(cid,field,title,unit,color,kind,fmt,extraSeries){
    var pts=P(field);
    var series=[{key:"raw",name:title,color:color,kind:kind,dots:kind==="line"&&hs.length<=90,pts:pts,fmt:fmt}].concat(extraSeries||[]);
    var f0=avgLine(pts);
    if(f0)series.push({key:"avg",name:"Average",legendName:"Avg",color:"mute",kind:"line",dash:true,noSnap:true,hidden:!healthFits.avg,evalAt:f0.evalAt,pts:f0.pts,fmt:fmt,stat:"Avg: "+fmt(f0.avg)});
    series.push({key:"mean",name:"7d rolling mean",legendName:"7d mean",color:"c2",kind:"line",hidden:!healthFits.mean,pts:rollMean(pts,7),fmt:fmt});
    var f1=polyFit(pts,1);
    if(f1)series.push({key:"deg1",name:"Linear (deg 1)",color:"c5",kind:"line",dash:true,noSnap:true,hidden:!healthFits.deg1,evalAt:f1.evalAt,pts:f1.pts,fmt:fmt,stat:"deg 1: "+fmtSlope(f1.slope30,unit)+(f1.r2!==null?" (R²="+fx(f1.r2,2)+")":"")});
    var f2=polyFit(pts,2);
    if(f2)series.push({key:"deg2",name:"Quadratic (deg 2)",color:"c6",kind:"line",dash:true,noSnap:true,hidden:!healthFits.deg2,evalAt:f2.evalAt,pts:f2.pts,fmt:fmt,stat:"deg 2: recent "+fmtSlope(f2.slope30,unit)+(f2.r2!==null?" (R²="+fx(f2.r2,2)+")":"")});
    chart(document.getElementById(cid),{
      id:cid,xDomain:xd,xTicks:tk,xFmt:dateFmt,h:190,yLabel:unit,
      statsFn:function(vis){return vis.filter(function(s){return s.stat;}).map(function(s){return s.stat;}).join(" · ");},
      series:series
    });
  }
  renderHealthCard("h1","hrv_last_night_ms","HRV last night","ms","c1","line",function(v){return fx(v,0)+" ms";},
    [{key:"weekly",name:"Weekly avg",color:"c7",kind:"line",pts:P("hrv_weekly_ms"),fmt:function(v){return fx(v,0)+" ms";}}]);
  renderHealthCard("h2","rhr_bpm","RHR","bpm","c3","line",function(v){return fx(v,0)+" bpm";});
  renderHealthCard("h3","sleep_h","Sleep","h","c4","bar",function(v){return fx(v)+" h";});
};

/* ---------- Peer & Sportiness Benchmarks view (offline normative dataset + over-time trajectory) ---------- */
views.benchmarks=function(h){
  var tiers=Array.isArray(BENCHMARKS.sportiness_tiers)?BENCHMARKS.sportiness_tiers:[];
  var ages=Array.isArray(BENCHMARKS.age_groups)?BENCHMARKS.age_groups:["20-29","30-39","40-49","50-59","60-69","70-79"];
  var mets=BENCHMARKS.metrics||{};
  if(!tiers.length||!Object.keys(mets).length){
    h.innerHTML='<div class="card empty">Normative benchmark dataset not available in this bundle.</div>';
    return;
  }
  if(ages.indexOf(benchAge)<0)benchAge="30-39";
  var peerIdx=1;
  tiers.forEach(function(t,i){if(t.id===benchPeer)peerIdx=i;});
  var peerTier=tiers[peerIdx]||tiers[1];

  var allDates=[];
  allActs.forEach(function(a){var d=day(a.date);if(d!==null)allDates.push(d);});
  health.forEach(function(r){var d=day(r.date);if(d!==null)allDates.push(d);});
  if(!allDates.length){
    h.innerHTML='<div class="card empty">No activity or health data available for benchmarking.</div>';
    return;
  }
  var minDataDay=Math.min.apply(null,allDates);
  var maxDataDay=Math.max.apply(null,allDates);
  var toDay=benchTo&&day(benchTo)!==null?Math.max(minDataDay,Math.min(maxDataDay,day(benchTo))):maxDataDay;
  var fromDay=benchFrom&&day(benchFrom)!==null?Math.max(minDataDay,Math.min(toDay,day(benchFrom))):minDataDay;
  var isPinnedTo=!!(benchTo&&day(benchTo)!==null&&day(benchTo)<maxDataDay);

  var cmpDay=null;
  if(benchCompare==="30")cmpDay=toDay-30;
  else if(benchCompare==="90")cmpDay=toDay-90;
  else if(benchCompare==="180")cmpDay=toDay-180;
  else if(benchCompare==="365")cmpDay=toDay-365;
  else if(benchCompare==="custom"&&benchCompareDate&&day(benchCompareDate)!==null)cmpDay=day(benchCompareDate);
  if(cmpDay!==null){
    cmpDay=Math.max(minDataDay,Math.min(toDay-1,cmpDay));
    if(cmpDay>=toDay)cmpDay=null;
  }

  var actsScope=filteredActs();
  var snapOpts={age:benchAge,sex:benchSex,peerIdx:peerIdx,weight:benchWeight,bm:BENCHMARKS,peakDays:60};
  var curSnap=benchmarkSnapshot(toDay,allActs,actsScope,health,snapOpts);
  var prevSnap=cmpDay!==null?benchmarkSnapshot(cmpDay,allActs,actsScope,health,snapOpts):null;
  var timeline=benchmarkTimeline(fromDay,toDay,allActs,actsScope,health,Object.assign({stepDays:7},snapOpts));

  var ageFactor=(BENCHMARKS.masters_age_factors&&BENCHMARKS.masters_age_factors[benchAge])||1.0;
  var segCols=["bar","c7","c6","c1","c3","c4"];

  var metricSpecs=[
    {k:"vo2max",label:"VO2max",unit:"mL/kg/min",color:"c1",hib:true,fmt:function(v){return fx(v,1)+" mL/kg/min";},yFmt:function(v){return fx(v,0);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,1)+" mL/kg/min";}},
    {k:"rhr",label:"Resting HR",unit:"bpm",color:"c3",hib:false,fmt:function(v){return fx(v,0)+" bpm";},yFmt:function(v){return fx(v,0);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,0)+" bpm";}},
    {k:"hrv",label:"HRV (rMSSD)",unit:"ms",color:"c6",hib:true,fmt:function(v){return fx(v,0)+" ms";},yFmt:function(v){return fx(v,0);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,0)+" ms";}},
    {k:"weekly_hours",label:"Weekly Volume",unit:"h/wk",color:"c2",hib:true,fmt:function(v){return fx(v,1)+" h/wk";},yFmt:function(v){return fx(v,1);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,1)+" h/wk";}},
    {k:"sleep_h",label:"Sleep",unit:"h",color:"c4",hib:true,fmt:function(v){return fx(v,2)+" h";},yFmt:function(v){return fx(v,1);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,2)+" h";}},
    {k:"running_pace_s_per_km",label:"Running Pace",unit:"/km",color:"c8",hib:false,fmt:function(v){return pace(v)+" /km";},yFmt:pace,diffFmt:function(d){var ad=Math.abs(Math.round(d));return (d<=0?"−":"+")+Math.floor(ad/60)+":"+(ad%60<10?"0":"")+(ad%60)+" /km";}},
    {k:"eftp",label:"eFTP (W/kg)",unit:"W/kg",color:"c7",hib:true,fmt:function(v){return fx(v,2)+" W/kg";},yFmt:function(v){return fx(v,1);},diffFmt:function(d){return (d>=0?"+":"")+fx(d,2)+" W/kg";}}
  ];

  var chartOpts=[{k:"composite",label:"Overall (0–100)",tip:"Composite sportiness index averaging all available metrics on a normalized 0–100 tier scale (with toggleable per-metric lines)."}];
  metricSpecs.forEach(function(ms){
    var hasPts=timeline.some(function(pt){return isn(pt.values[ms.k]);});
    if(hasPts)chartOpts.push({k:ms.k,label:ms.label,tip:"Track "+ms.label+" over time across shaded age-group sportiness tiers."});
  });
  if(!chartOpts.some(function(o){return o.k===benchChartMetric;}))benchChartMetric="composite";

  var cards=[];
  metricSpecs.forEach(function(ms){
    if(ms.k==="eftp")return;
    var val=curSnap.values[ms.k],ev=curSnap.evals[ms.k],m=mets[ms.k];
    if(!m||!isn(val)||!ev)return;
    var cuts=benchmarkCuts(ms.k,benchAge,benchSex,BENCHMARKS);
    if(!cuts)return;
    var prevVal=prevSnap?prevSnap.values[ms.k]:null;
    var prevEv=prevSnap?prevSnap.evals[ms.k]:null;
    cards.push({key:ms.k,spec:ms,meta:m,val:val,cuts:cuts,ev:ev,prevVal:prevVal,prevEv:prevEv,extraSub:curSnap.meta[ms.k]||""});
  });

  var cp=BENCHMARKS.cycling_power_profile;
  var cpRows=[];
  if(cp&&cp.by_sex&&cp.by_sex[benchSex]&&benchWeight>0){
    (cp.durations||[]).forEach(function(dk){
      var wkg=curSnap.values[dk],ev=curSnap.evals[dk],w=curSnap.cpWatts[dk];
      if(!isn(wkg)||!ev)return;
      var cuts=benchmarkCuts(dk,benchAge,benchSex,BENCHMARKS);
      var prevWkg=prevSnap?prevSnap.values[dk]:null;
      var prevEv=prevSnap?prevSnap.evals[dk]:null;
      cpRows.push({key:dk,label:(cp.duration_labels&&cp.duration_labels[dk])||dk,watts:w,wkg:wkg,cuts:cuts,ev:ev,prevWkg:prevWkg,prevEv:prevEv});
    });
  }

  /* Controls card */
  var presets=[[30,"30d"],[90,"90d"],[180,"180d"],[365,"1y"],[0,"All"]];
  var cmpOpts=[["off","Off"],["30","30d ago"],["90","90d ago"],["180","6m ago"],["365","1y ago"],["custom","Custom date"]];
  var html='<div class="card">'
    +'<div class="row" style="margin-bottom:6px">'
    +'<b>Peer & Sportiness Benchmarks</b>'
    +'<span style="flex:1"></span>'
    +'<span class="sub" style="margin:0">Snapshot as of <b>'+esc(curSnap.date)+'</b>'+(prevSnap?' · vs <b>'+esc(prevSnap.date)+'</b>':'')+' · offline norms</span>'
    +'</div>'
    +'<div class="row">'
    +'<label'+tipAttrs("Select your age decade for age-adjusted VO2max, HRV, RHR, running pace, and Masters power scaling.","Age Group","Profile")+'>Age '
    +'<select class="sm" id="ba">'+ages.map(function(a){return '<option value="'+a+'"'+(a===benchAge?' selected':'')+'>'+a+'</option>';}).join("")+'</select></label>'
    +'<label'+tipAttrs("Biological sex reference cohort used by FRIEND, Quer, and Coggan normative tables.","Sex Cohort","Profile")+'>Sex '
    +'<select class="sm" id="bs"><option value="male"'+(benchSex==="male"?' selected':'')+'>Male</option><option value="female"'+(benchSex==="female"?' selected':'')+'>Female</option></select></label>'
    +'<label'+tipAttrs("Choose which peer / sportiness group to compare your metrics against directly (from Average Adult up to Elite).","Compare Against","Sportiness Tier")+'>Peer '
    +'<select class="sm" id="bp">'+tiers.slice(1).map(function(t){return '<option value="'+t.id+'"'+(t.id===benchPeer?' selected':'')+'>'+esc(t.label)+' ('+esc(t.mckay_tier)+')</option>';}).join("")+'</select></label>'
    +'<label'+tipAttrs("Body mass in kg used to compute cycling power-to-weight ratios (W/kg) locally — never uploaded or committed.","Weight (kg)","Power Profile")+'>Weight '
    +'<input type="number" class="sm" id="bw" min="35" max="180" step="0.5" value="'+benchWeight+'" style="width:68px"> kg</label>'
    +'</div>'
    +'<div class="row" style="margin-bottom:4px">'
    +presets.map(function(p){return '<button type="button" class="sm" data-brng="'+p[0]+'"'+tipAttrs(p[0]?"Zoom benchmark timeline to the last "+p[0]+" days.":"Show the entire stored history in the benchmark timeline.","Range: "+p[1],"Timeline")+'>'+p[1]+'</button>';}).join("")
    +'<label'+tipAttrs("Start date for the benchmark trajectory chart.","From Date","Range")+'>From <input type="date" id="bf" value="'+esc(benchFrom||dayStr(fromDay))+'"></label>'
    +'<label'+tipAttrs("End / As-Of date for both the trajectory chart and all benchmark snapshot cards below.","As-Of / To Date","Snapshot")+'>As of <input type="date" id="bt" value="'+esc(benchTo||dayStr(toDay))+'"></label>'
    +(isPinnedTo?'<button type="button" class="sm on" id="blatest"'+tipAttrs("Return snapshot date to the most recent day in your data ("+dayStr(maxDataDay)+").","Jump to Latest","Snapshot")+'>Latest</button>':'')
    +'<span style="flex:1"></span>'
    +'<label'+tipAttrs("Overlay a ghost 'Then' marker on every tier bar to see your progress compared to an earlier date.","Then vs Now","Compare Date")+'>Then vs Now '
    +'<select class="sm" id="bcmp">'+cmpOpts.map(function(o){return '<option value="'+o[0]+'"'+(o[0]===benchCompare?' selected':'')+'>'+o[1]+'</option>';}).join("")+'</select></label>'
    +(benchCompare==="custom"?'<input type="date" id="bcmpd" value="'+esc(benchCompareDate||(cmpDay!==null?dayStr(cmpDay):dayStr(Math.max(minDataDay,toDay-90))))+'"'+tipAttrs("Custom historical baseline date to compare against.","Baseline Date","Then vs Now")+'>':'')
    +'</div>'
    +'<div class="sub" style="margin:2px 0 0">Peer target: <b>'+esc(peerTier.label)+'</b> ('+esc(peerTier.mckay_tier)+' · '+esc(peerTier.percentile_label)+') — '+esc(peerTier.description)+'</div>'
    +'</div>';

  /* Benchmark Trajectory Over Time chart card */
  if(timeline.length>=2){
    html+='<div class="card">'
      +'<div class="row" style="margin-bottom:6px">'
      +'<b>Benchmark trajectory over time</b>'
      +'<span style="flex:1"></span>'
      +'<span class="sub" style="margin:0">Click any date on the chart to inspect that day\'s snapshot</span>'
      +'</div>'
      +'<div class="row">'
      +chartOpts.map(function(o){
        return '<button type="button" class="sm'+(o.k===benchChartMetric?' on':'')+'" data-bcm="'+esc(o.k)+'"'+tipAttrs(o.tip,o.label,"Trajectory Metric")+'>'+esc(o.label)+'</button>';
      }).join("")
      +'</div>'
      +'<div id="bchart"></div>'
      +'</div>';
  }

  /* Summary KPI strip */
  if(cards.length||isn(curSnap.composite)){
    var compBadge="";
    if(isn(curSnap.composite)){
      var cTierIdx=Math.min(5,Math.floor(curSnap.composite/(100/6)));
      var cTier=tiers[cTierIdx]||tiers[0];
      var cPrev=prevSnap&&isn(prevSnap.composite)?prevSnap.composite:null;
      var cDiff=cPrev!==null?(curSnap.composite-cPrev):null;
      compBadge='<div class="km"'+tipAttrs("Mean tier placement across all available benchmark metrics (0–100 normalized scale).","Overall Sportiness Index","Composite")+'>'
        +'<div class="l">Overall Index</div>'
        +'<div class="v">'+fx(curSnap.composite,0)+' / 100</div>'
        +'<div class="d">'+(cDiff!==null?'<span class="bdelta '+(cDiff>=0?'pos':'neg')+'">'+(cDiff>=0?'+':'')+fx(cDiff,1)+'</span> · ':'')+esc(cTier.short)+'</div>'
        +'</div>';
    }
    html+='<div class="card"><b>Snapshot on '+esc(curSnap.date)+' vs. '+esc(peerTier.label)+' ('+esc(benchAge)+' '+esc(benchSex)+')</b><div class="kmetrics">'
      +compBadge
      +cards.map(function(c){
        var myT=tiers[c.ev.tierIdx]||tiers[0];
        var dCls=c.ev.isBetter?"pos":"neg";
        return '<div class="km"'+tipAttrs(c.meta.note||c.meta.source,c.meta.label,"Benchmark")+'>'
          +'<div class="l">'+esc(c.meta.label)+'</div>'
          +'<div class="v">'+esc(c.spec.fmt(c.val))+'</div>'
          +'<div class="d"><span class="bdelta '+dCls+'">'+esc(c.spec.diffFmt(c.ev.diff))+'</span> · '+esc(myT.short)+'</div>'
          +'</div>';
      }).join("")+'</div></div>';
  }

  /* Detailed metric tier bars (with optional Then-vs-Now overlay) */
  cards.forEach(function(c){
    var myT=tiers[c.ev.tierIdx]||tiers[0];
    var dCls=c.ev.isBetter?"pos":"neg";
    var segHtml=tiers.map(function(t,i){
      var lo=c.cuts[i],hi=c.cuts[i+1];
      var rng=c.spec.fmt(lo)+" – "+c.spec.fmt(hi);
      var isTgt=(i===peerIdx);
      return '<div class="bseg'+(isTgt?' tgt':'')+'" style="background:var(--'+segCols[i]+')"'+tipAttrs(t.description+" Range for "+benchAge+" "+benchSex+": "+rng+".",t.label+" ("+t.mckay_tier+")",t.percentile_label)+'></div>';
    }).join("");
    var labHtml=tiers.map(function(t,i){
      return '<span class="'+(i===c.ev.tierIdx?'on':'')+'">'+esc(t.short)+'</span>';
    }).join("");

    var prevOverlay="",prevPill="";
    if(c.prevEv&&isn(c.prevVal)){
      var pT=tiers[c.prevEv.tierIdx]||tiers[0];
      var chg=c.val-c.prevVal;
      var chgGood=c.spec.hib?(chg>=0):(chg<=0);
      var pL=Math.min(c.prevEv.posPct,c.ev.posPct),pW=Math.abs(c.ev.posPct-c.prevEv.posPct);
      var tierShift=pT.short!==myT.short?(" · "+pT.short+" → "+myT.short):"";
      prevPill=' <span class="bdelta '+(chgGood?'pos':'neg')+'"'+tipAttrs("Change from "+prevSnap.date+" ("+c.spec.fmt(c.prevVal)+", "+pT.label+") to "+curSnap.date+" ("+c.spec.fmt(c.val)+", "+myT.label+").","Progress vs "+prevSnap.date,"Then vs Now")+'>'+esc(c.spec.diffFmt(chg))+' since '+esc(prevSnap.date)+esc(tierShift)+'</span>';
      if(pW>=0.8){
        prevOverlay+='<div class="bprog" style="left:'+pL.toFixed(1)+'%;width:'+pW.toFixed(1)+'%;background:var(--'+(chgGood?'c3':'c7')+')"></div>';
      }
      prevOverlay+='<div class="bpin-prev" style="left:'+c.prevEv.posPct.toFixed(1)+'%"></div>';
      if(pW>=7){
        prevOverlay+='<div class="bpin-prev-lbl" style="left:'+c.prevEv.posPct.toFixed(1)+'%">Then</div>';
      }
    }

    html+='<div class="card">'
      +'<div class="row" style="margin-bottom:2px">'
      +'<b>'+esc(c.meta.label)+'</b>'
      +'<span class="st st-'+(c.ev.tierIdx>=3?'good':(c.ev.tierIdx>=1?'info':'caution'))+'"'+tipAttrs(myT.description,myT.label+" · "+myT.mckay_tier,"Your Tier")+'>'+esc(myT.label)+'</span>'
      +'<span class="bdelta '+dCls+'"'+tipAttrs("Difference between your value ("+c.spec.fmt(c.val)+") and the "+peerTier.label+" reference ("+c.spec.fmt(c.ev.targetRef)+").","Delta vs "+peerTier.short,"Comparison")+'>'+esc(c.spec.diffFmt(c.ev.diff))+' vs '+esc(peerTier.short)+' ('+esc(c.spec.fmt(c.ev.targetRef))+')</span>'
      +prevPill
      +'<span style="flex:1"></span>'
      +'<span style="font-size:17px;font-weight:700">'+esc(c.spec.fmt(c.val))+'</span>'
      +'</div>'
      +(c.extraSub?'<div class="sub" style="margin:0 0 6px">'+esc(c.extraSub)+'</div>':'')
      +'<div class="bscale">'
      +'<div class="bsegs">'+segHtml+'</div>'
      +'<div class="btgt-mark" style="left:'+c.ev.targetPosPct.toFixed(1)+'%"></div>'
      +prevOverlay
      +'<div class="bpin" style="left:'+c.ev.posPct.toFixed(1)+'%"></div>'
      +'<div class="bpin-lbl" style="left:'+c.ev.posPct.toFixed(1)+'%">You</div>'
      +'<div class="blabs">'+labHtml+'</div>'
      +'</div>'
      +'<div class="sub" style="margin:6px 0 0">'+esc(c.meta.note||"")+'</div>'
      +'</div>';
  });

  /* Cycling Coggan Power Profile W/kg matrix */
  if(cpRows.length){
    var cpTiers=cp.tiers||tiers;
    html+='<div class="card">'
      +'<div class="row" style="margin-bottom:4px"><b>Cycling Power-to-Weight Profile (Coggan · '+fx(benchWeight,1)+' kg · 60d rolling peak as of '+esc(curSnap.date)+(ageFactor<1?' · Masters '+Math.round(ageFactor*100)+'%':'')+')</b></div>'
      +'<div class="bgrid">'
      +cpRows.map(function(r){
        var ct=cpTiers[r.ev.tierIdx]||tiers[r.ev.tierIdx];
        var dCls=r.ev.isBetter?"pos":"neg";
        var pChg="";
        if(isn(r.prevWkg)&&prevSnap){
          var cd=r.wkg-r.prevWkg;
          pChg='<div class="sub" style="margin:3px 0 0"><span class="bdelta '+(cd>=0?'pos':'neg')+'">'+(cd>=0?'+':'')+fx(cd,2)+' W/kg</span> since '+esc(prevSnap.date)+' ('+fx(r.prevWkg,2)+')</div>';
        }
        return '<div class="bmini"'+tipAttrs("Peak "+r.label+": "+fx(r.watts,0)+" W ("+fx(r.wkg,2)+" W/kg). "+peerTier.label+" reference: "+fx(r.ev.targetRef,2)+" W/kg.",r.label,"Coggan Power Profile")+'>'
          +'<div class="row" style="margin-bottom:2px"><b>'+esc(r.label)+'</b><span style="flex:1"></span><span class="st st-'+(r.ev.tierIdx>=3?'good':'info')+'">'+esc(ct.label)+'</span></div>'
          +'<div style="font-size:20px;font-weight:700">'+fx(r.wkg,2)+' W/kg <span class="sub" style="font-weight:400">('+fx(r.watts,0)+' W)</span></div>'
          +'<div class="sub" style="margin:4px 0 0"><span class="bdelta '+dCls+'">'+(r.ev.diff>=0?"+":"")+fx(r.ev.diff,2)+' W/kg</span> vs '+esc(peerTier.short)+' ('+fx(r.ev.targetRef,2)+')</div>'
          +pChg
          +'</div>';
      }).join("")
      +'</div>'
      +'<div class="sub" style="margin:8px 0 0">'+esc(cp.note||"")+'</div>'
      +'</div>';
  }

  /* Offline normative sources */
  var srcItems=[];
  Object.keys(mets).forEach(function(k){if(mets[k].source)srcItems.push([mets[k].label,mets[k].source]);});
  if(cp&&cp.source)srcItems.push(["Cycling Power Profile",cp.source]);
  html+='<div class="card"><details class="refs"><summary'+tipAttrs("Peer-reviewed reference datasets bundled offline in garminpy.","Normative Data Sources","Citations")+'>Reference datasets & methodology ('+srcItems.length+' sources · offline)</summary><ul>'
    +srcItems.map(function(s){return '<li><b>'+esc(s[0])+':</b> '+esc(s[1])+'</li>';}).join("")
    +'</ul></details></div>';

  h.innerHTML=html;

  /* Render Benchmark Trajectory Chart */
  var bcHost=document.getElementById("bchart");
  if(bcHost&&timeline.length>=2){
    var xDom=[fromDay,toDay];
    var xTks=dateTicks(fromDay,toDay,660);
    var onPickDay=function(d){
      benchTo=dayStr(Math.max(minDataDay,Math.min(maxDataDay,d)));
      try{localStorage.setItem("garminpy_bench_to",benchTo);}catch(e){}
      render();
    };
    if(benchChartMetric==="composite"){
      var compBands=tiers.map(function(t,i){return {y0:i*(100/6),y1:(i+1)*(100/6),color:segCols[i],label:t.short};});
      var compPts=timeline.map(function(pt){return [pt.day,pt.composite];});
      var compFit=polyFit(compPts,1);
      var compSeries=[
        {key:"composite",name:"Overall Index",legendName:"Overall (0–100)",color:"fg",kind:"line",dots:timeline.length<=35,pts:compPts,fmt:function(v){var ti=Math.min(5,Math.floor(v/(100/6)));return fx(v,1)+" / 100 ("+(tiers[ti]?tiers[ti].short:"")+")";}}
      ];
      if(compFit){
        compSeries.push({key:"deg1",name:"Linear trend",legendName:"Linear (deg 1)",color:"c5",kind:"line",dash:true,noSnap:true,evalAt:compFit.evalAt,pts:compFit.pts,fmt:function(v){return fx(v,1)+" / 100";},stat:"Linear trend: "+fmtSlope(compFit.slope30,"pts")+(compFit.r2!==null?" (R²="+fx(compFit.r2,2)+")":"")});
      }
      metricSpecs.forEach(function(ms){
        var mPts=timeline.map(function(pt){return [pt.day,pt.evals[ms.k]?pt.evals[ms.k].posPct:null];});
        if(mPts.some(function(p){return isn(p[1]);})){
          compSeries.push({key:ms.k,name:ms.label,color:ms.color,kind:"line",hidden:true,pts:mPts,fmt:function(v){var ti=Math.min(5,Math.floor(v/(100/6)));return fx(v,0)+" / 100 ("+(tiers[ti]?tiers[ti].short:"")+")";}});
        }
      });
      chart(bcHost,{
        id:"bench_composite",
        h:290,xDomain:xDom,xTicks:xTks,xFmt:dateFmt,
        yDomain:[0,100],yLabel:"Normalized sportiness score (0–100 · higher = fitter)",yFmt:function(v){return fx(v,0);},
        bands:compBands,
        refLine:{y:Math.min(96,(peerIdx+1)*(100/6)),color:"c5",label:peerTier.short},
        statsFn:function(vis){return vis.filter(function(s){return s.stat;}).map(function(s){return s.stat;}).join(" · ");},
        onClickX:onPickDay,
        series:compSeries
      });
    }else{
      var ms=metricSpecs.filter(function(m){return m.k===benchChartMetric;})[0];
      var cuts=ms?benchmarkCuts(ms.k,benchAge,benchSex,BENCHMARKS):null;
      if(ms&&cuts){
        var mBands=tiers.map(function(t,i){return {y0:cuts[i],y1:cuts[i+1],color:segCols[i],label:t.short};});
        var mPts=timeline.map(function(pt){return [pt.day,isn(pt.values[ms.k])?pt.values[ms.k]:null];});
        var mFit=polyFit(mPts,1);
        var valsOnly=mPts.map(function(p){return p[1];}).filter(isn);
        var cMin=Math.min.apply(null,cuts),cMax=Math.max.apply(null,cuts);
        var dMin=valsOnly.length?Math.min(cMin,Math.min.apply(null,valsOnly)):cMin;
        var dMax=valsOnly.length?Math.max(cMax,Math.max.apply(null,valsOnly)):cMax;
        var yPad=(dMax-dMin)*0.04||1;
        var mSeries=[
          {key:"val",name:ms.label,color:ms.color,kind:"line",dots:timeline.length<=35,pts:mPts,fmt:function(v){
            var ev=evalBenchmark(v,cuts,ms.hib,peerIdx);
            return ms.fmt(v)+(ev&&tiers[ev.tierIdx]?" ("+tiers[ev.tierIdx].short+")":"");
          }}
        ];
        if(mFit){
          mSeries.push({key:"deg1",name:"Linear trend",legendName:"Linear (deg 1)",color:"c5",kind:"line",dash:true,noSnap:true,evalAt:mFit.evalAt,pts:mFit.pts,fmt:ms.fmt,stat:"Linear trend: "+fmtSlope(mFit.slope30,ms.unit)+(mFit.r2!==null?" (R²="+fx(mFit.r2,2)+")":"")});
        }
        chart(bcHost,{
          id:"bench_"+ms.k,
          h:290,xDomain:xDom,xTicks:xTks,xFmt:dateFmt,
          yDomain:[dMin-yPad,dMax+yPad],invertY:!ms.hib,
          yLabel:ms.label+" ("+ms.unit+")"+(ms.hib?" — higher = fitter":" — top = fitter"),
          yFmt:ms.yFmt,
          bands:mBands,
          refLine:{y:cuts[peerIdx+1],color:"c5",label:peerTier.short},
          statsFn:function(vis){return vis.filter(function(s){return s.stat;}).map(function(s){return s.stat;}).join(" · ");},
          onClickX:onPickDay,
          series:mSeries
        });
      }
    }
  }

  /* Bind controls */
  var ba=document.getElementById("ba"),bs=document.getElementById("bs"),bp=document.getElementById("bp"),bw=document.getElementById("bw");
  var bf=document.getElementById("bf"),bt=document.getElementById("bt"),blatest=document.getElementById("blatest"),bcmp=document.getElementById("bcmp"),bcmpd=document.getElementById("bcmpd");
  if(ba)ba.onchange=function(){benchAge=ba.value;try{localStorage.setItem("garminpy_bench_age",benchAge);}catch(e){}render();};
  if(bs)bs.onchange=function(){benchSex=bs.value;try{localStorage.setItem("garminpy_bench_sex",benchSex);}catch(e){}render();};
  if(bp)bp.onchange=function(){benchPeer=bp.value;try{localStorage.setItem("garminpy_bench_peer",benchPeer);}catch(e){}render();};
  if(bw)bw.onchange=function(){var v=Number(bw.value);if(isn(v)&&v>=35&&v<=180){benchWeight=v;try{localStorage.setItem("garminpy_bench_wt",String(v));}catch(e){}render();}};
  if(bf)bf.onchange=function(){benchFrom=bf.value;try{localStorage.setItem("garminpy_bench_from",benchFrom);}catch(e){}render();};
  if(bt)bt.onchange=function(){benchTo=bt.value;try{localStorage.setItem("garminpy_bench_to",benchTo);}catch(e){}render();};
  if(blatest)blatest.onclick=function(){benchTo="";try{localStorage.setItem("garminpy_bench_to","");}catch(e){}render();};
  if(bcmp)bcmp.onchange=function(){benchCompare=bcmp.value;try{localStorage.setItem("garminpy_bench_cmp",benchCompare);}catch(e){}render();};
  if(bcmpd)bcmpd.onchange=function(){benchCompareDate=bcmpd.value;try{localStorage.setItem("garminpy_bench_cmpd",benchCompareDate);}catch(e){}render();};
  [].forEach.call(h.querySelectorAll("[data-brng]"),function(b){b.onclick=function(){
    var n=Number(b.getAttribute("data-brng"));
    benchTo="";
    benchFrom=n?dayStr(Math.max(minDataDay,maxDataDay-n+1)):"";
    try{localStorage.setItem("garminpy_bench_from",benchFrom);localStorage.setItem("garminpy_bench_to","");}catch(e){}
    render();
  };});
  [].forEach.call(h.querySelectorAll("[data-bcm]"),function(b){b.onclick=function(){
    benchChartMetric=b.getAttribute("data-bcm");
    try{localStorage.setItem("garminpy_bench_cm",benchChartMetric);}catch(e){}
    render();
  };});
};

/* ---------- Coach report view (two-tier: Daily Check-Ins + versioned Macro Reports) ---------- */
views.coach=function(h){
  var repKeys=Object.keys(coachHistory);
  var hasCheckins=coachCheckins.length>0;
  var hasBrief=!!dailyBrief;
  if(!repKeys.length&&!hasCheckins&&!hasBrief){
    h.innerHTML='<div class="card"><b>No coaching report generated yet</b>'
      +'<p class="prose">Use the <code>sports-coach</code> skill with your coding agent to analyze your stored Garmin data and publish a daily check-in or multi-level (Beginner / Intermediate / Expert) coaching review here.</p>'
      +'<p class="sub">Example: run <code>uv run garminpy sync --ui</code> for daily guardrails, or save a daily check-in via <code>uv run garminpy coach checkin save --in checkin.json</code> / macro report via <code>uv run garminpy coach save all --in report.json</code>.</p></div>';
    return;
  }

  var levels=[
    ["beginner","Beginner","Plain-English coaching with everyday analogies and zero unexplained jargon."],
    ["intermediate","Intermediate","Practical coaching language referencing your real numbers, trends, and weekly guardrails."],
    ["expert","Expert","Full exercise-physiology mechanisms, statistical context, thresholds, and peer-reviewed citations."]
  ];

  var targetKey=(selSport!=="all"&&selSub!=="all")?selSub:selSport;
  var resolvedKey=repKeys.length?(coachHistory[targetKey]?targetKey:(coachHistory[selSport]?selSport:(coachHistory.all?"all":repKeys[0]))):null;
  var versions=resolvedKey?(coachHistory[resolvedKey]||[]):[];
  var chosenVid=resolvedKey?(coachVerMap[resolvedKey]||""):"";
  var rep=versions.length?(versions.filter(function(r){return r.version_id===chosenVid;})[0]||versions[0]):null;
  var repIdx=rep?versions.indexOf(rep):-1;
  var prevRep=(repIdx>=0&&repIdx+1<versions.length)?versions[repIdx+1]:null;

  var repGlossary=compileGlossary(rep&&Array.isArray(rep.glossary)?rep.glossary:[]);
  var usedTerms={};
  function fmtText(s){
    return coachHighlight?highlightTerms(s,repGlossary,coachLevel,usedTerms):esc(s);
  }

  var html="";

  /* Top controls bar */
  var verSelectHtml="";
  if(versions.length>1){
    verSelectHtml=' <label'+tipAttrs("Switch between saved coaching versions for "+esc((rep&&rep.sport_label)||resolvedKey)+" across different AI models and generation dates.","Report Version","History")+'>Version <select class="sm" id="cver">'
      +versions.map(function(v,idx){
        var dt=v.generated_at?String(v.generated_at).slice(0,16).replace("T"," "):"unknown date";
        var mdl=v.model||"unknown model";
        var lbl=dt+" · "+mdl+(v.harness?" ("+v.harness+")":"")+(idx===0?" [latest]":"");
        return '<option value="'+esc(v.version_id||"")+'"'+(v===rep?' selected':'')+'>'+esc(lbl)+'</option>';
      }).join("")+'</select></label>';
  }
  html+='<div class="card"><div class="row" style="margin-bottom:4px">'
    +'<span class="sub" style="margin:0">Detail level:</span>'
    +'<div class="seg" role="group" aria-label="Explanation level">'
    +levels.map(function(l){return '<button type="button" data-cl="'+l[0]+'" aria-pressed="'+(coachLevel===l[0])+'"'+tipAttrs(l[2],l[1]+" Level","Audience")+'>'+l[1]+'</button>';}).join("")
    +'</div>'
    +'<button type="button" class="sm'+(coachHighlight?' on':'')+'" id="chl" aria-pressed="'+coachHighlight+'"'+tipAttrs("Highlight sports-science terms and Garmin metrics inside the coaching text with hover/focus definitions tailored to your selected detail level.","Highlight Terms","Glossary","Click to "+(coachHighlight?"disable":"enable")+" keyword highlights")+'>Highlight terms</button>'
    +verSelectHtml
    +'<span style="flex:1"></span>'
    +(rep?('<span class="sub" style="margin:0">Scope: <b>'+esc(rep.sport_label||niceLabel(rep.sport))+'</b>'
      +(rep.period_from||rep.period_to?' · '+esc(rep.period_from||"?")+' → '+esc(rep.period_to||"?"):'')
      +(rep.model?' · <span class="badge"'+tipAttrs("AI model and agent harness that invoked the sports-coach skill to produce this report version.","Report Attribution","Provenance")+'>Model: '+esc(rep.model)+(rep.harness?' ('+esc(rep.harness)+')':'')+'</span>':'')
      +(rep.generated_at?' · '+esc(String(rep.generated_at).slice(0,16).replace("T"," ")):'')
      +'</span>'):'')
    +'</div>';

  if(repKeys.length>1){
    html+='<div class="row" style="margin:8px 0 0"><span class="sub" style="margin:0">Available macro reports:</span>'
      +repKeys.map(function(k){
        var vList=coachHistory[k]||[];
        var r2=vList[0];
        var isCur=(resolvedKey===k);
        var rInfo=(r2.period_from||r2.period_to?(r2.period_from||"?")+" → "+(r2.period_to||"?"):"Stored report")+(r2.model?" · by "+r2.model:"")+(vList.length>1?" · "+vList.length+" versions":"");
        return '<button class="sm'+(isCur?' on':'')+'" data-cr="'+esc(k)+'"'+tipAttrs("Switch dashboard and Coach view to the "+(r2.sport_label||niceLabel(k))+" report ("+rInfo+").",r2.sport_label||niceLabel(k),"Coaching Report")+'>'+esc(r2.sport_label||niceLabel(k))+(vList.length>1?' <span class="cnt">('+vList.length+')</span>':'')+'</button>';
      }).join("")+'</div>';
  }
  html+='</div>';

  /* Athlete goals & context strip */
  if(athleteContext&&((Array.isArray(athleteContext.goals)&&athleteContext.goals.length)||(Array.isArray(athleteContext.watchpoints)&&athleteContext.watchpoints.length))){
    var ctxParts=[];
    (athleteContext.goals||[]).forEach(function(g){
      if(typeof g==="string")ctxParts.push("Goal: "+g);
      else if(g&&g.name)ctxParts.push("Goal: "+g.name+(g.target_date?" ("+g.target_date+")":""));
    });
    (athleteContext.watchpoints||[]).forEach(function(w){ctxParts.push("Watch: "+w);});
    if(ctxParts.length){
      html+='<div class="notice" style="margin-bottom:12px"><b>Athlete context:</b> '+ctxParts.map(esc).join(" · ")+'</div>';
    }
  }

  /* Tier 1: Daily Check-In & Zero-Token Guardrails */
  if(hasCheckins||hasBrief){
    var activeCk=hasCheckins?(coachCheckins.filter(function(c){return String(c.date)===selCheckinDate;})[0]||coachCheckins[0]):null;
    var dbRd=(dailyBrief&&dailyBrief.readiness)||{};
    var dbGr=(dailyBrief&&dailyBrief.guardrails)||{};
    var ckRd=(activeCk&&activeCk.readiness)||dbRd.status||"unknown";
    var rdNames={green:"Ready",yellow:"Caution",red:"Recovery Alert",info:"Info",unknown:"No Signal"};

    html+='<div class="card brief-bar rd-'+esc(ckRd)+'">'
      +'<div class="row" style="margin-bottom:4px">'
      +'<b>Daily Check-In</b>'
      +'<span class="rd-pill rd-'+esc(ckRd)+'">'+esc(rdNames[ckRd]||ckRd)+'</span>';
    if(coachCheckins.length>1){
      html+='<select class="sm" id="ckdate"'+tipAttrs("Browse recent daily coaching check-ins.","Check-In Date","Daily Journal")+'>'
        +coachCheckins.map(function(c,i){return '<option value="'+esc(c.date)+'"'+(c===activeCk?' selected':'')+'>'+esc(c.date)+(i===0?' [latest]':'')+'</option>';}).join("")
        +'</select>';
    }else if(activeCk){
      html+='<span class="sub" style="margin:0">'+esc(activeCk.date)+'</span>';
    }else if(dailyBrief&&dailyBrief.as_of){
      html+='<span class="sub" style="margin:0">Deterministic brief · '+esc(dailyBrief.as_of)+'</span>';
    }
    html+='<span style="flex:1"></span>'
      +(activeCk&&activeCk.model?'<span class="badge">Model: '+esc(activeCk.model)+(activeCk.harness?' ('+esc(activeCk.harness)+')':'')+'</span>':'')
      +'</div>';

    if(activeCk){
      var lvlOv=(activeCk.levels&&activeCk.levels[coachLevel])||{};
      var ckSummary=lvlOv.summary||activeCk.summary||"";
      var ckAction=lvlOv.today_action||activeCk.today_action||"";
      html+='<div style="font-size:15.5px;font-weight:600;margin:2px 0 4px">'+fmtText(activeCk.headline||"")+'</div>'
        +'<p class="prose" style="margin:4px 0 6px">'+fmtText(ckSummary)+'</p>'
        +'<div class="pri" style="margin-top:6px"><h3>Today\'s Action</h3><div class="prose" style="margin:0">'+fmtText(ckAction)+'</div>'
        +(activeCk.priority_alignment?'<div class="sub" style="margin:6px 0 0"><b>Macro priority check:</b> '+fmtText(activeCk.priority_alignment)+'</div>':'')
        +'</div>';

      var debriefs=Array.isArray(activeCk.session_debriefs)?activeCk.session_debriefs:[];
      if(debriefs.length){
        html+='<div class="debrief-list">'+debriefs.map(function(d){
          var vst=d.verdict||"info";
          var hasAct=allActs.some(function(a){return String(a.id)===String(d.activity_id);});
          return '<div class="debrief-item'+(hasAct?' click':'')+'"'+(hasAct?' data-open-act="'+esc(d.activity_id)+'"':'')+'>'
            +'<div class="row" style="margin-bottom:2px"><b>'+esc(d.title||("Activity "+d.activity_id))+'</b>'
            +'<span class="st st-'+esc(vst)+'">'+esc(vst)+'</span>'
            +(hasAct?'<span style="flex:1"></span><span class="sub" style="margin:0">Inspect splits →</span>':'')+'</div>'
            +'<div>'+fmtText(d.summary||"")+'</div>'
            +(d.takeaway?'<div class="sub" style="margin:3px 0 0"><b>Takeaway:</b> '+fmtText(d.takeaway)+'</div>':'')
            +'</div>';
        }).join("")+'</div>';
      }

      var dayNotes=notesByDate[activeCk.date]||[];
      if(dayNotes.length){
        html+='<div class="sub" style="margin:8px 0 0"><b>Your note ('+esc(activeCk.date)+'):</b> '
          +dayNotes.map(function(n){
            var m=[];
            if(isn(n.rpe))m.push("RPE "+n.rpe+"/10");
            if(isn(n.soreness))m.push("soreness "+n.soreness+"/5");
            if(Array.isArray(n.tags)&&n.tags.length)m.push("#"+n.tags.join(" #"));
            return esc(n.text)+(m.length?" ("+esc(m.join(", "))+")":"");
          }).join(" · ")+'</div>';
      }
    }else if(dailyBrief){
      html+='<div style="font-size:15px;font-weight:600;margin:2px 0 4px">'+esc(dbRd.headline||"")+'</div>'
        +'<div class="sub" style="margin:2px 0 0">Zero-token deterministic guardrails. Ask your agent to run a quick daily check-in (<code>garminpy coach context --mode daily</code>) for AI session debriefs.</div>';
    }

    /* Deterministic guardrails strip */
    var gChips=[];
    if(isn(dbRd.hrv_ms))gChips.push(["HRV",fx(dbRd.hrv_ms,0)+" ms",isn(dbRd.hrv_delta_pct)?((dbRd.hrv_delta_pct>=0?"+":"")+fx(dbRd.hrv_delta_pct,0)+"% vs 28d"):""]);
    if(isn(dbRd.rhr_bpm))gChips.push(["RHR",fx(dbRd.rhr_bpm,0)+" bpm",isn(dbRd.rhr_delta_bpm)?((dbRd.rhr_delta_bpm>=0?"+":"")+fx(dbRd.rhr_delta_bpm,1)+" bpm") :""]);
    if(isn(dbRd.sleep_h))gChips.push(["Sleep",fx(dbRd.sleep_h,1)+" h",isn(dbRd.sleep_7d_h)?"7d avg "+fx(dbRd.sleep_7d_h,1)+" h":""]);
    if(isn(dbGr.long_run_cap_km))gChips.push(["110% Long-Run Cap",fx(dbGr.long_run_cap_km,1)+" km",isn(dbGr.longest_run_30d_km)?"30d max "+fx(dbGr.longest_run_30d_km,1)+" km":""]);
    if(isn(dbGr.latest_acwr))gChips.push(["Garmin ACWR",fx(dbGr.latest_acwr,2),dbGr.acwr_status||""]);
    if(isn(dbGr.sessions_7d))gChips.push(["Last 7d",dbGr.sessions_7d+" sessions",isn(dbGr.hours_7d)?fx(dbGr.hours_7d,1)+" h":""]);
    if(gChips.length){
      html+='<div class="kmetrics" style="margin-top:8px">'+gChips.map(function(c){
        return '<div class="km"><div class="l">'+esc(c[0])+'</div><div class="v">'+esc(c[1])+'</div>'+(c[2]?'<div class="d">'+esc(c[2])+'</div>':'')+'</div>';
      }).join("")+'</div>';
    }
    html+='</div>';
  }

  /* Freshness banner for macro report */
  if(dailyBrief&&Array.isArray(dailyBrief.coach_freshness)&&resolvedKey){
    var cf=dailyBrief.coach_freshness.filter(function(f){return f.sport===resolvedKey;})[0]
      ||dailyBrief.coach_freshness.filter(function(f){return f.sport==="all";})[0];
    if(cf&&cf.refresh_recommended){
      var fParts=[];
      if(isn(cf.days_behind))fParts.push(cf.days_behind+" day"+(cf.days_behind===1?"":"s")+" behind");
      if(isn(cf.new_activities_since)&&cf.new_activities_since>0)fParts.push(cf.new_activities_since+" new activit"+(cf.new_activities_since===1?"y":"ies"));
      html+='<div class="stale-banner"><span class="st st-caution">Macro Refresh Recommended</span>'
        +'<span><b>'+esc((rep&&rep.sport_label)||niceLabel(resolvedKey))+'</b> macro report'+(fParts.length?' is '+esc(fParts.join(" · ")):'')
        +(cf.refresh_reasons&&cf.refresh_reasons.length?' — '+esc(cf.refresh_reasons.join("; ")):'')+'.</span></div>';
    }
  }

  if(!rep){
    html+='<div class="card"><b>No macro coaching report stored yet</b>'
      +'<p class="prose">Run the <code>sports-coach</code> skill in macro mode (<code>uv run garminpy coach context --mode macro --json</code>) to add a full 6-dimension × 3-level strategic review.</p></div>';
    h.innerHTML=html;
    bindCoachControls();
    return;
  }

  var fallbackNotice="";
  if(resolvedKey!==targetKey){
    fallbackNotice='No dedicated coaching report for <b>'+esc(activeSportLabel())+'</b> yet — showing the <b>'+esc(rep.sport_label||niceLabel(resolvedKey))+'</b> report. Ask your agent to run the <code>sports-coach</code> skill for <code>'+esc(targetKey)+'</code> to add one.';
  }
  if(fallbackNotice)html+='<div class="notice">'+fallbackNotice+'</div>';

  var ov=(rep.overview&&(rep.overview[coachLevel]||rep.overview.intermediate||rep.overview.beginner))||{};
  var dims=Array.isArray(rep.dimensions)?rep.dimensions:[];
  if(coachDim!=="all"&&!dims.some(function(d){return d.id===coachDim;}))coachDim="all";

  /* Executive summary card */
  html+='<div class="card">'
    +'<div class="row" style="margin-bottom:4px"><h2 style="margin:0">'+fmtText(ov.headline||"Training & Recovery Overview")+'</h2></div>'
    +'<p class="prose">'+fmtText(ov.executive_summary||"")+'</p>';
  if(Array.isArray(ov.top_priorities)&&ov.top_priorities.length){
    html+='<div class="pri"><h3>Top priorities</h3><ol>'
      +ov.top_priorities.map(function(p){return '<li>'+fmtText(p)+'</li>';}).join("")
      +'</ol>'+(ov.next_week_focus?'<div class="prose" style="margin:8px 0 0"><b>Next 7 days:</b> '+fmtText(ov.next_week_focus)+'</div>':'')
      +'</div>';
  }else if(ov.next_week_focus){
    html+='<div class="pri"><h3>Next 7 days</h3><div class="prose" style="margin:0">'+fmtText(ov.next_week_focus)+'</div></div>';
  }
  html+='</div>';

  /* Since Last Report / Continuity card */
  var slr=rep.since_last_report;
  if(slr&&typeof slr==="object"){
    html+='<div class="card"><div class="row" style="margin-bottom:4px"><b>Progress Since Last Report</b>'
      +(slr.previous_period_to?'<span class="sub" style="margin:0">vs '+esc(slr.previous_period_to)+(isn(slr.days_elapsed)?' ('+slr.days_elapsed+'d)':'')+'</span>':'')
      +'</div><p class="prose" style="margin:2px 0 8px">'+fmtText(slr.summary||"")+'</p>';
    if(Array.isArray(slr.priority_adherence)&&slr.priority_adherence.length){
      html+='<div style="margin-bottom:8px"><div class="sub" style="margin:0 0 4px"><b>Prior Priorities Check</b></div>'
        +slr.priority_adherence.map(function(pa){
          var ast=pa.status||"na";
          return '<div class="shift-row"><span class="adh adh-'+esc(ast)+'">'+esc(ast)+'</span><span><b>'+esc(pa.priority||"")+'</b>'+(pa.note?' — '+fmtText(pa.note):'')+'</span></div>';
        }).join("")+'</div>';
    }
    if(Array.isArray(slr.dimension_shifts)&&slr.dimension_shifts.length){
      html+='<div><div class="sub" style="margin:0 0 4px"><b>Dimension Status Shifts</b></div>'
        +slr.dimension_shifts.map(function(ds){
          return '<div class="shift-row"><b>'+esc(niceLabel(ds.id))+'</b>'
            +'<span class="st st-'+esc(ds.from_status||"info")+'">'+esc(ds.from_status||"info")+'</span> → '
            +'<span class="st st-'+esc(ds.to_status||"info")+'">'+esc(ds.to_status||"info")+'</span>'
            +(ds.note?'<span class="sub" style="margin:0">'+fmtText(ds.note)+'</span>':'')+'</div>';
        }).join("")+'</div>';
    }
    html+='</div>';
  }

  /* Automatic version-to-version diff when >1 versions exist */
  if(prevRep){
    var pMap={};
    (prevRep.dimensions||[]).forEach(function(d){pMap[d.id]=d;});
    var diffRows=dims.map(function(d){
      var pd=pMap[d.id];
      var fromSt=pd?(pd.status||"info"):null;
      var toSt=d.status||"info";
      var changed=fromSt&&fromSt!==toSt;
      return {title:d.title,fromSt:fromSt,toSt:toSt,changed:changed};
    });
    var nChanged=diffRows.filter(function(x){return x.changed;}).length;
    html+='<div class="card"><details class="refs"><summary>Compare vs previous version ('
      +esc(String(prevRep.generated_at||prevRep.version_id).slice(0,10))
      +(prevRep.model?' · '+esc(prevRep.model):'')
      +' · '+nChanged+' status change'+(nChanged===1?'':'s')+')</summary><div style="margin-top:8px">'
      +diffRows.map(function(x){
        return '<div class="shift-row"><b>'+esc(x.title)+'</b>'
          +(x.fromSt?'<span class="st st-'+esc(x.fromSt)+'">'+esc(x.fromSt)+'</span> → ':'')
          +'<span class="st st-'+esc(x.toSt)+'">'+esc(x.toSt)+'</span>'
          +(x.changed?'<span class="badge">Changed</span>':'<span class="sub" style="margin:0">Unchanged</span>')
          +'</div>';
      }).join("")+'</div></details></div>';
  }

  /* Dimension filter bar */
  var stTips={
    good:"Positive trajectory, well-controlled risk, and solid baseline.",
    caution:"Mixed signal or emerging imbalance worth adjusting proactively.",
    attention:"Clear limiter, load spike, or multi-day recovery warning needing prompt action.",
    info:"Observational context or measurement-quality note."
  };
  if(dims.length>1){
    html+='<div class="row" style="margin-bottom:10px">'
      +'<button class="sm'+(coachDim==="all"?' on':'')+'" data-cd="all"'+tipAttrs("Show all "+dims.length+" coaching dimensions together.","All Dimensions","Filter")+'>All dimensions ('+dims.length+')</button>'
      +dims.map(function(d){return '<button class="sm'+(coachDim===d.id?' on':'')+'" data-cd="'+esc(d.id)+'"'+tipAttrs("Focus exclusively on "+d.title+" ("+(d.status||"info")+").",d.title,"Dimension")+'>'+esc(d.title)+'</button>';}).join("")
      +'</div>';
  }

  /* Dimension cards */
  var visDims=coachDim==="all"?dims:dims.filter(function(d){return d.id===coachDim;});
  var stLabels={good:"Good",caution:"Caution",attention:"Attention",info:"Info"};
  visDims.forEach(function(d){
    var st=d.status&&stLabels[d.status]?d.status:"info";
    var dl=(d.levels&&(d.levels[coachLevel]||d.levels.intermediate||d.levels.beginner))||{};
    var kms=Array.isArray(d.key_metrics)?d.key_metrics:[];
    var finds=Array.isArray(dl.findings)?dl.findings:[];
    var recs=Array.isArray(dl.recommendations)?dl.recommendations:[];
    html+='<div class="card">'
      +'<div class="row" style="margin-bottom:4px"><b>'+esc(d.title)+'</b><span class="st st-'+st+'"'+tipAttrs(stTips[st],"Status: "+stLabels[st],"Assessment")+'>'+stLabels[st]+'</span></div>'
      +(dl.headline?'<div style="font-size:15.5px;font-weight:600;margin:2px 0 4px">'+fmtText(dl.headline)+'</div>':'');
    if(kms.length){
      html+='<div class="kmetrics">'+kms.map(function(m){
        var ge=lookupGlossaryTip(m.label,coachLevel)||lookupGlossaryTip(m.value,coachLevel);
        var kmTip=ge?tipAttrs(glossaryDef(ge,coachLevel),ge.term,ge.category||"Glossary"):(m.delta?tipAttrs(m.label+": "+m.value+" ("+m.delta+")",m.label,"Key Metric"):"");
        return '<div class="km"'+kmTip+'><div class="l">'+esc(m.label)+'</div><div class="v">'+esc(m.value)+'</div>'
          +(m.delta?'<div class="d">'+esc(m.delta)+'</div>':'')+'</div>';
      }).join("")+'</div>';
    }
    if(dl.summary)html+='<p class="prose">'+fmtText(dl.summary)+'</p>';
    if(finds.length||recs.length){
      html+='<div class="split2">';
      if(finds.length)html+='<div><h3>Key findings</h3><ul>'+finds.map(function(x){return '<li>'+fmtText(x)+'</li>';}).join("")+'</ul></div>';
      if(recs.length)html+='<div><h3>Recommendations</h3><ul>'+recs.map(function(x){return '<li>'+fmtText(x)+'</li>';}).join("")+'</ul></div>';
      html+='</div>';
    }
    html+='</div>';
  });

  /* Glossary of detected terms + References + disclaimer */
  var detected=Object.keys(usedTerms).map(function(k){return usedTerms[k];}).sort(function(a,b){return String(a.term).localeCompare(String(b.term));});
  var refs=Array.isArray(rep.references)?rep.references:[];
  html+='<div class="card">';
  if(detected.length){
    html+='<details class="refs"><summary'+tipAttrs("Expand quick-reference definitions for all highlighted sports-science terms in this view ("+coachLevel+" depth).","Terms Glossary","Reference")+'>Highlighted terms glossary ('+detected.length+' · '+coachLevel+')</summary><div class="glos-grid">'
      +detected.map(function(g){
        return '<div class="glos-item"><b>'+esc(g.term)+'</b>'+(g.category?'<span class="gc">'+esc(g.category)+'</span>':'')+'<div>'+esc(glossaryDef(g,coachLevel))+'</div></div>';
      }).join("")
      +'</div></details>';
  }
  if(refs.length){
    html+='<details class="refs"'+(coachLevel==="expert"?' open':'')+'><summary'+tipAttrs("Peer-reviewed studies and consensus guidelines underpinning this coaching review.","Evidence & References","Citations")+'>Evidence & references ('+refs.length+')</summary><ul>'
      +refs.map(function(r){return '<li><b>'+esc(r.topic||"Reference")+':</b> '+esc(r.citation||"")+'</li>';}).join("")
      +'</ul></details>';
  }
  html+='<div class="sub" style="margin:'+(refs.length||detected.length?'8px 0 0':'0')+'">'+esc(rep.disclaimer||"Educational sports-science coaching interpretation based on wearable data; not medical advice.")+'</div></div>';

  h.innerHTML=html;
  bindCoachControls();

  function bindCoachControls(){
    var cver=document.getElementById("cver");
    if(cver&&resolvedKey)cver.onchange=function(){coachVerMap[resolvedKey]=cver.value;render();};
    var ckdate=document.getElementById("ckdate");
    if(ckdate)ckdate.onchange=function(){selCheckinDate=ckdate.value;render();};
    var chlBtn=document.getElementById("chl");
    if(chlBtn)chlBtn.onclick=function(){
      coachHighlight=!coachHighlight;
      try{localStorage.setItem("garminpy_coach_hl",coachHighlight?"1":"0");}catch(e){}
      render();
    };
    [].forEach.call(h.querySelectorAll("[data-cl]"),function(b){b.onclick=function(){
      coachLevel=b.getAttribute("data-cl");
      try{localStorage.setItem("garminpy_coach_level",coachLevel);}catch(e){}
      syncHash();render();
    };});
    [].forEach.call(h.querySelectorAll("[data-cd]"),function(b){b.onclick=function(){coachDim=b.getAttribute("data-cd");render();};});
    [].forEach.call(h.querySelectorAll("[data-open-act]"),function(el){el.onclick=function(){
      curTab="activities";openId=el.getAttribute("data-open-act");syncHash();render();window.scrollTo(0,0);
    };});
    [].forEach.call(h.querySelectorAll("[data-cr]"),function(b){b.onclick=function(){
      var k=b.getAttribute("data-cr");
      if(k==="all"||sportMap[k]){selectSport(k,"all");return;}
      for(var i=0;i<sports.length;i++){
        var sp=sports[i];
        if(sp.subtypes&&sp.subtypes.some(function(st){return st.key===k;})){
          selectSport(sp.key,k);return;
        }
      }
    };});
  }
};

/* ---------- shell ---------- */
function renderSportBar(){
  var sb=document.getElementById("sportbar");
  var subb=document.getElementById("subbar");
  if(sports.length<=1&&!(sports[0]&&sports[0].subtypes&&sports[0].subtypes.length>1)){
    sb.innerHTML="";subb.innerHTML="";return;
  }
  var pills=['<button class="pill" data-sp="all" aria-pressed="'+(selSport==="all")+'"'+tipAttrs("View combined activities, totals, and holistic coaching across all "+sports.length+" sports ("+allActs.length+" sessions).","All Sports","Scope")+'>All sports <span class="cnt">'+allActs.length+'</span></button>'];
  sports.forEach(function(s){
    var hasRep=!!coachReports[s.key];
    pills.push('<button class="pill" data-sp="'+esc(s.key)+'" aria-pressed="'+(selSport===s.key)+'"'+tipAttrs("Filter charts, activities, zones, and Coach tab to "+s.label+" ("+s.count+" sessions)."+(hasRep?" Dedicated Coach report available.":""),s.label,"Sport Filter")+'>'
      +'<span class="dot" style="background:var(--'+sCol(s.key)+')"></span>'+esc(s.label)+' <span class="cnt">'+s.count+'</span></button>');
  });
  sb.innerHTML=pills.join("");
  [].forEach.call(sb.querySelectorAll("[data-sp]"),function(b){b.onclick=function(){selectSport(b.getAttribute("data-sp"),"all");};});

  var curSp=sportMap[selSport];
  if(curSp&&curSp.subtypes&&curSp.subtypes.length>1){
    var spPills=['<button class="pill" data-sub="all" aria-pressed="'+(selSub==="all")+'"'+tipAttrs("Include all "+curSp.label.toLowerCase()+" subtypes ("+curSp.count+" sessions).","All "+curSp.label,"Subtype Filter")+'>All '+esc(curSp.label)+' <span class="cnt">'+curSp.count+'</span></button>'];
    curSp.subtypes.forEach(function(st){
      var hasSubRep=!!coachReports[st.key];
      spPills.push('<button class="pill" data-sub="'+esc(st.key)+'" aria-pressed="'+(selSub===st.key)+'"'+tipAttrs("Filter strictly to "+st.label+" ("+st.count+" sessions)."+(hasSubRep?" Dedicated Coach report available.":""),st.label,"Subtype Filter")+'>'+esc(st.label)+' <span class="cnt">'+st.count+'</span></button>');
    });
    subb.innerHTML=spPills.join("");
    [].forEach.call(subb.querySelectorAll("[data-sub]"),function(b){b.onclick=function(){selectSport(selSport,b.getAttribute("data-sub"));};});
  }else{
    subb.innerHTML="";
  }
}

var TAB_TIPS={
  overview:"7d/28d summary KPIs, sport-specific telemetry, peak power curve, intensity zones, and recent activities.",
  activities:"Searchable, sortable activity log with per-session lap splits and telemetry drilldown.",
  trends:"Longitudinal metric trends with Avg, Rolling Mean/Median, and Linear/Quadratic regression fits.",
  weekly:"ISO-week volume bars paired with weekly cardiovascular training load.",
  health:"Overnight HRV, resting heart rate, and sleep duration with 7-day rolling mean and trend fits.",
  benchmarks:"Compare your VO2max, RHR, HRV, weekly volume, sleep, running pace, and cycling W/kg against average humans and multiple sportiness tiers in your age group.",
  coach:"Evidence-based AI sports-coaching review with Beginner, Intermediate, and Expert detail levels, version history across models/dates, and highlighted glossary terms."
};

function render(){
  tip.style.display="none";
  hideUTip();
  renderSportBar();
  var acts=filteredActs();
  document.getElementById("meta").textContent=acts.length+" activities ("+activeSportLabel()+")"
    +(sports.length>1?" · "+sports.length+" sports":"")
    +" · "+health.length+" health days"
    +(B.generated_at?" · generated "+B.generated_at:"");
  document.getElementById("nav").innerHTML=TABS.map(function(t){
    var lbl=t[0]==="activities"&&selSport!=="all"?activeSportLabel():t[1];
    return '<button role="tab" data-t="'+t[0]+'" aria-selected="'+(t[0]===curTab)+'"'+tipAttrs(TAB_TIPS[t[0]]||"",lbl,"View")+'>'+esc(lbl)+'</button>';
  }).join("");
  [].forEach.call(document.querySelectorAll("#nav button"),function(b){
    b.onclick=function(){curTab=b.getAttribute("data-t");openId=null;syncHash();render();};
  });
  views[curTab](document.getElementById("view"));
}
render();
