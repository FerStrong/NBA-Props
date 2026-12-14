/* Matchup Advantage + local daily prediction report for Prop Lab. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const STORE = "nbaPropsDailyPredictionsV1";
  const ALIASES = { UTA:"UTAH", NYK:"NY", GSW:"GS", SAS:"SA", NOP:"NO", WAS:"WSH", PHO:"PHX", BRK:"BKN", CHO:"CHA" };
  const METRICS = { PTS:["PTS"], REB:["REB"], AST:["AST"], "3PM":["TPM"], STL:["STL"], BLK:["BLK"], TO:["TO"], PRA:["PTS","REB","AST"], PR:["PTS","REB"], PA:["PTS","AST"], RA:["REB","AST"] };
  const STAT_VALUE = { PTS:g=>g.PTS, REB:g=>g.REB, AST:g=>g.AST, "3PM":g=>g.TPM, STL:g=>g.STL, BLK:g=>g.BLK, TO:g=>g.TO, PRA:g=>g.PTS+g.REB+g.AST, PR:g=>g.PTS+g.REB, PA:g=>g.PTS+g.AST, RA:g=>g.REB+g.AST };
  let defense = null;
  let players = [];
  let roster = [];
  let predictions = [];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
  const TEAM_NAMES = {
    "atlanta hawks":"ATL","boston celtics":"BOS","brooklyn nets":"BKN","charlotte hornets":"CHA",
    "chicago bulls":"CHI","cleveland cavaliers":"CLE","dallas mavericks":"DAL","denver nuggets":"DEN",
    "detroit pistons":"DET","golden state warriors":"GS","houston rockets":"HOU","indiana pacers":"IND",
    "los angeles clippers":"LAC","la clippers":"LAC","los angeles lakers":"LAL","la lakers":"LAL",
    "memphis grizzlies":"MEM","miami heat":"MIA","milwaukee bucks":"MIL","minnesota timberwolves":"MIN",
    "new orleans pelicans":"NO","new york knicks":"NY","oklahoma city thunder":"OKC","orlando magic":"ORL",
    "philadelphia 76ers":"PHI","phoenix suns":"PHX","portland trail blazers":"POR","sacramento kings":"SAC",
    "san antonio spurs":"SA","toronto raptors":"TOR","utah jazz":"UTAH","washington wizards":"WSH"
  };
  const teamCode = (v) => {
    const c=String(v||"").replace(/^(vs\.?|@)\s*/i,"").trim().toUpperCase();
    return ALIASES[c] || TEAM_NAMES[c.toLowerCase()] || c;
  };
  const slug = (v) => String(v||"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
  const gameKey = (g) => g ? [g.d,g.o,g.r].join("|") : "";
  const sumMetrics = (obj, keys) => keys.reduce((n,k)=>n+(Number(obj && obj[k])||0),0);
  function positionGroup(value) {
    const p=String(value||"").toUpperCase();
    if(p.includes("C")) return "C";
    if(p.includes("F")) return "F";
    if(p.includes("G")) return "G";
    return "";
  }
  function playerPosition() {
    const name=String($("pl")&&$("pl").value||"").trim().toLowerCase();
    const player=roster.find(p=>String(p.name||"").toLowerCase()===name);
    return player?positionGroup(player.position):"";
  }
  function matchupFor(team, stat, position) {
    const code=teamCode(team), item=defense && defense.teams && defense.teams[code], keys=METRICS[stat];
    if(!item || !item.games || !keys) return null;
    const allowed=sumMetrics(item,keys), league=sumMetrics(defense.league_average,keys);
    if(!league) return null;
    const recentItem=item.recent_10||{}, recentLeague=defense.recent_league_average||{};
    const recentAllowed=keys.every(k=>Number.isFinite(recentItem[k]))?sumMetrics(recentItem,keys):null;
    const recentLeagueAllowed=keys.every(k=>Number.isFinite(recentLeague[k]))?sumMetrics(recentLeague,keys):null;
    const seasonRatio=allowed/league;
    const recentRatio=recentAllowed!==null&&recentLeagueAllowed>0?recentAllowed/recentLeagueAllowed:null;
    let ratio=recentRatio===null?seasonRatio:seasonRatio*.65+recentRatio*.35;
    if(stat==="3PM"&&Number.isFinite(item.TPA)&&Number.isFinite(defense.league_average.TPA)&&defense.league_average.TPA>0){
      const seasonThreeRatio=((item.TPM/defense.league_average.TPM)+(item.TPA/defense.league_average.TPA))/2;
      const recentThreeRatio=Number.isFinite(recentItem.TPM)&&Number.isFinite(recentItem.TPA)&&Number.isFinite(recentLeague.TPM)&&Number.isFinite(recentLeague.TPA)&&recentLeague.TPM>0&&recentLeague.TPA>0?((recentItem.TPM/recentLeague.TPM)+(recentItem.TPA/recentLeague.TPA))/2:null;
      ratio=recentThreeRatio===null?seasonThreeRatio:seasonThreeRatio*.65+recentThreeRatio*.35;
    }
    const positionItem=position&&defense.position_defense&&defense.position_defense[code]&&defense.position_defense[code][position];
    const positionAllowed=positionItem?sumMetrics(positionItem,keys):null;
    const ranked=Object.entries(defense.teams).filter(([,v])=>v.games).sort((a,b)=>sumMetrics(b[1],keys)-sumMetrics(a[1],keys));
    let rank=ranked.findIndex(([k])=>k===code)+1, total=ranked.length, threes=null;
    if(stat==="3PM" && Number.isFinite(item.TPA) && defense.league_average.TPA) {
      const attemptsRanked=Object.entries(defense.teams).filter(([,v])=>v.games && Number.isFinite(v.TPA)).sort((a,b)=>b[1].TPA-a[1].TPA);
      const attemptsRank=attemptsRanked.findIndex(([k])=>k===code)+1, attemptsTotal=attemptsRanked.length;
      threes={attempts:item.TPA,attemptsLeague:defense.league_average.TPA,attemptsRank:attemptsRank,attemptsTotal:attemptsTotal,makes:item.TPM,makesRank:rank};
      if(attemptsRank && attemptsTotal) {
        const blendedPercentile=((rank-.5)/total+(attemptsRank-.5)/attemptsTotal)/2;
        rank=Math.max(1,Math.min(total,Math.round(blendedPercentile*total+.5)));
      }
    }
    const label=rank<=3?"Very favorable":rank<=8?"Favorable":rank>=28?"Very unfavorable":rank>=23?"Unfavorable":"Neutral";
    const trend=recentRatio===null?"Unavailable":recentRatio>seasonRatio*1.04?"More production allowed recently":recentRatio<seasonRatio*.96?"Less production allowed recently":"Similar to season average";
    return {team:code,allowed:allowed,league:league,rank:rank,total:total,label:label,games:item.games,coverage:item.coverage_players_per_game,threes:threes,ratio:ratio,recentAllowed:recentAllowed,recentGames:item.recent_games||0,trend:trend,position:position,positionAllowed:positionAllowed,positionGames:positionItem?positionItem.games:0,positionCoverage:positionItem?positionItem.tracked_players_per_game:0};
  }
  function syncMatchupInputs() {
    if(!defense || !$("op") || !$("st")) return;
    const m=matchupFor($("op").value,$("st").value);
    if(!m) {
      if($("oa").dataset.autoMatchup==="true") $("oa").value="";
      if($("la").dataset.autoMatchup==="true") $("la").value="";
      $("oa").dataset.autoMatchup="false"; $("la").dataset.autoMatchup="false";
      return;
    }
    const ratio=m.ratio;
    $("oa").value=(ratio*m.league).toFixed(2);
    $("la").value=m.league.toFixed(2);
    $("oa").dataset.autoMatchup="true"; $("la").dataset.autoMatchup="true";
  }
  function renderMatchup() {
    const root=$("out"), section=root && root.querySelector(":scope > section");
    if(!section) return;
    const prior=$("matchup-insight"); if(prior) prior.remove();
    const opponent=teamCode($("op").value), stat=$("st").value, position=playerPosition(), m=matchupFor(opponent,stat,position);
    if(!opponent) return;
    const card=document.createElement("div"); card.id="matchup-insight"; card.className="matchup-insight";
    if(!m) {
      card.innerHTML='<h2>Matchup advantage</h2><p class="note">No reliable opponent sample is available for '+esc(opponent)+' yet. The rest of the player analysis is unchanged.</p>';
    } else {
      let html='<h2>Matchup advantage · '+esc(opponent)+'</h2><p class="note">'+esc(m.label)+' environment for '+esc(stat)+'. Rank is based on opponent production allowed per game; #1 allows the most. For threes, the rank blends both attempts and makes allowed.</p><div class="matchup-detail">';
      html+='<div class="matchup-stat"><small>Opponent allowed</small><strong>'+m.allowed.toFixed(1)+' '+esc(stat)+'/game</strong></div>';
      html+='<div class="matchup-stat"><small>League average</small><strong>'+m.league.toFixed(1)+'</strong></div>';
      if(m.recentAllowed!==null) html+='<div class="matchup-stat"><small>Recent allowed · last '+m.recentGames+' games</small><strong>'+m.recentAllowed.toFixed(1)+' '+esc(stat)+'/game</strong><small>'+esc(m.trend)+'</small></div>';
      html+='<div class="matchup-stat"><small>Defensive rank</small><strong class="'+(m.rank<=8?'rating-good':m.rank>=23?'rating-bad':'')+'">#'+m.rank+' of '+m.total+'</strong></div>';
      html+='<div class="matchup-stat"><small>Sample coverage</small><strong>'+m.games+' games</strong><small>~'+m.coverage+' players with minutes per game</small></div>';
      if(m.threes) {
        html+='<div class="matchup-stat"><small>3-point attempts allowed</small><strong>'+m.threes.attempts.toFixed(1)+'/game · #'+m.threes.attemptsRank+' of '+m.threes.attemptsTotal+'</strong><small>League '+m.threes.attemptsLeague.toFixed(1)+'</small></div>';
        html+='<div class="matchup-stat"><small>3-point makes allowed</small><strong>'+m.threes.makes.toFixed(1)+'/game · #'+m.threes.makesRank+' of '+m.total+'</strong></div>';
      } else if(stat==="3PM") {
        html+='<p class="note">3-point attempt data is not available in this sample yet; the current matchup rating uses 3-point makes allowed.</p>';
      }
      if(m.positionAllowed!==null) html+='<div class="matchup-stat"><small>Vs '+esc(position)+' players · tracked sample</small><strong>'+m.positionAllowed.toFixed(1)+' '+esc(stat)+'/game</strong><small>'+m.positionGames+' games · ~'+m.positionCoverage+' tracked players per game</small></div>';
      html+='</div><p class="note">Recent form blends into the matchup adjustment. Position splits are supporting context from tracked player logs only and do not independently change the projection.</p><p class="note">Season and recent team defense use ESPN full game boxscores where available. Defensive rank remains season-based; sample coverage is shown above.</p>';
      card.innerHTML=html;
    }
    const firstGrid=section.querySelector(".grid");
    if(firstGrid) firstGrid.insertAdjacentElement("afterend",card); else section.appendChild(card);
  }
  function readStore() {
    try { const v=JSON.parse(localStorage.getItem(STORE)||"[]"); predictions=Array.isArray(v)?v:[]; }
    catch(e) { predictions=[]; }
  }
  function writeStore() {
    try { localStorage.setItem(STORE,JSON.stringify(predictions)); }
    catch(e) { const note=$("dailyReportNote"); if(note) note.textContent="Browser storage is unavailable; predictions cannot be saved."; }
  }
  function parseGameDate(label, reference) {
    const m=String(label||"").match(/(\d{1,2})\/(\d{1,2})/); if(!m) return null;
    const ref=new Date(reference), month=Number(m[1]), day=Number(m[2]);
    let year=ref.getFullYear();
    if(month>=9 && ref.getMonth()<7) year--;
    if(month<8 && ref.getMonth()>=7) year++;
    return new Date(year,month-1,day);
  }
  function gradePending() {
    let changed=false;
    predictions.forEach(p=>{
      if(p.status!=="pending") return;
      const player=players.find(x=>x.id===p.playerId || slug(x.name)===slug(p.player));
      if(!player || !player.G || !player.G.length) return;
      const base=player.G.findIndex(g=>gameKey(g)===p.lastGameKey);
      let newer=[];
      if(base>=0) newer=player.G.slice(0,base).reverse();
      else newer=player.G.filter(g=>{const d=parseGameDate(g.d,p.createdAt);return d && d>=new Date(new Date(p.createdAt).setHours(0,0,0,0));});
      if(!newer.length) return;
      const next=newer[0], opp=teamCode(next.o), expected=teamCode(p.opponent);
      if(expected && opp!==expected) {
        p.status="void"; p.gameDate=next.d; p.note="Next logged game was "+opp+", not "+expected; changed=true; return;
      }
      if(!Number(next.min)) {
        p.status="void"; p.gameDate=next.d; p.note="Player recorded no minutes in this game"; changed=true; return;
      }
      const fn=STAT_VALUE[p.stat], actual=fn?fn(next):NaN;
      if(!Number.isFinite(actual)) return;
      p.actual=actual; p.gameDate=next.d;
      p.status=actual===Number(p.line)?"push":((actual>Number(p.line))===(p.side==="Over")?"hit":"miss");
      p.gradedAt=Date.now(); changed=true;
    });
    if(changed) writeStore();
  }
  function savePrediction() {
    const root=$("out"), values=root.querySelectorAll(".grid .m .big");
    const projection=values[0] ? Number(values[0].textContent) : NaN;
    const probability=values[1] ? Number(values[1].textContent.replace("%",""))/100 : NaN;
    if(!Number.isFinite(projection) || !Number.isFinite(probability)) return;
    const name=$("pl").value.trim(), player=players.find(x=>slug(x.name)===slug(name));
    const item={
      id:"pred-"+Date.now()+"-"+Math.random().toString(36).slice(2,8),
      player:name,playerId:player?player.id:slug(name),stat:$("st").value,line:Number($("ln").value),
      side:$("sd").value,projection:projection,probability:probability,
      confidence:values[2]?values[2].textContent:"Unknown",opponent:teamCode($("op").value),
      matchup:(()=>{const m=matchupFor($("op").value,$("st").value,playerPosition());return m?{label:m.label,rank:m.rank,total:m.total,allowed:m.allowed,league:m.league,games:m.games,coverage:m.coverage,recentAllowed:m.recentAllowed,recentGames:m.recentGames,trend:m.trend,position:m.position,positionAllowed:m.positionAllowed,positionGames:m.positionGames,threes:m.threes}:null;})(),
      createdAt:Date.now(),date:new Date().toLocaleDateString("en-CA"),
      lastGameKey:gameKey(player && player.G && player.G[0]),status:"pending",actual:null
    };
    predictions.unshift(item); writeStore(); renderReport();
    const button=$("out").querySelector("#sv"); if(button){button.textContent="Saved to daily report";button.disabled=true;}
  }
  function reportMetric(label,value,detail) {
    return '<div class="m"><small>'+esc(label)+'</small><span class="big">'+esc(value)+'</span>'+(detail?'<small>'+esc(detail)+'</small>':'')+'</div>';
  }
  function renderReport() {
    const period=$("reportWindow")?$("reportWindow").value:"30";
    const cutoff=period==="all"?0:Date.now()-Number(period)*86400000;
    const rows=predictions.filter(p=>!cutoff || p.createdAt>=cutoff);
    const graded=rows.filter(p=>["hit","miss","push"].includes(p.status));
    const hits=graded.filter(p=>p.status==="hit").length, misses=graded.filter(p=>p.status==="miss").length, pushes=graded.filter(p=>p.status==="push").length;
    const decisions=hits+misses, accuracy=decisions?Math.round(hits/decisions*100)+"%":"—";
    $("dailySummary").innerHTML=reportMetric("Predictions",rows.length,"saved")+
      reportMetric("Graded",graded.length,rows.filter(p=>p.status==="pending").length+" pending")+
      reportMetric("Record",hits+"–"+misses,pushes+" pushes")+
      reportMetric("Accuracy",accuracy,decisions+" decisions");
    const stats=[...new Set(rows.map(p=>p.stat))].sort();
    $("dailyStats").innerHTML=stats.length?stats.map(stat=>{
      const g=rows.filter(p=>p.stat===stat && (p.status==="hit"||p.status==="miss")),h=g.filter(p=>p.status==="hit").length;
      return reportMetric(stat,g.length?Math.round(h/g.length*100)+"%":"—",g.length?h+"/"+g.length+" hits":"No graded picks");
    }).join(""):'<p class="report-empty">Save predictions to build accuracy by stat.</p>';
    const confidenceLevels=["Low","Moderate","High"];
    $("dailyConfidence").innerHTML=confidenceLevels.map(level=>{
      const g=rows.filter(p=>p.confidence===level&&(p.status==="hit"||p.status==="miss")),h=g.filter(p=>p.status==="hit").length;
      return reportMetric(level,g.length?Math.round(h/g.length*100)+"%":"—",g.length?h+"/"+g.length+" hits":"No graded picks");
    }).join("");
    const matchupLevels=["Very favorable","Favorable","Neutral","Unfavorable","Very unfavorable","No matchup data"];
    $("dailyMatchups").innerHTML=matchupLevels.map(level=>{
      const g=rows.filter(p=>(p.matchup&&p.matchup.label||"No matchup data")===level&&(p.status==="hit"||p.status==="miss"));
      const h=g.filter(p=>p.status==="hit").length;
      return reportMetric(level,g.length?Math.round(h/g.length*100)+"%":"—",g.length?h+"/"+g.length+" hits":"No graded picks");
    }).join("");
    const playerNames=[...new Set(rows.map(p=>p.player))];
    $("dailyPlayers").innerHTML=playerNames.length?playerNames.map(name=>{
      const g=rows.filter(p=>p.player===name&&(p.status==="hit"||p.status==="miss")),h=g.filter(p=>p.status==="hit").length;
      return reportMetric(name,g.length?Math.round(h/g.length*100)+"%":"—",g.length?h+" hits / "+(g.length-h)+" misses":"Awaiting results");
    }).sort((a,b)=>a.localeCompare(b)).join(""):'<p class="report-empty">Player accuracy appears after predictions are graded.</p>';
    const confidentHits=rows.filter(p=>p.status==="hit").sort((a,b)=>b.probability-a.probability).slice(0,3);
    const confidentMisses=rows.filter(p=>p.status==="miss").sort((a,b)=>b.probability-a.probability).slice(0,3);
    const highlight=(p)=>'<div class="report-day"><strong>'+esc(p.player)+' · '+esc(p.side+' '+p.line+' '+p.stat)+'</strong><p class="note">Projection '+Number(p.projection).toFixed(1)+' · '+Math.round(p.probability*100)+'% model probability · '+esc(p.status.toUpperCase())+'</p></div>';
    $("dailyHighlights").innerHTML=confidentHits.length||confidentMisses.length?'<div class="matchup-detail"><div><strong>Highest-confidence hits</strong>'+ (confidentHits.map(highlight).join("")||'<p class="note">No graded hits yet.</p>')+'</div><div><strong>Highest-confidence misses</strong>'+ (confidentMisses.map(highlight).join("")||'<p class="note">No graded misses yet.</p>')+'</div></div>':'<p class="report-empty">Highlights appear once predictions are graded.</p>';
    const dates={}; rows.forEach(p=>(dates[p.date]||(dates[p.date]=[])).push(p));
    const keys=Object.keys(dates).sort((a,b)=>new Date(b)-new Date(a));
    $("dailyDays").innerHTML=keys.length?keys.map(day=>{
      const list=dates[day],g=list.filter(p=>["hit","miss","push"].includes(p.status)),h=g.filter(p=>p.status==="hit").length,m=g.filter(p=>p.status==="miss").length,p=g.filter(p=>p.status==="push").length;
      const acc=h+m?Math.round(h/(h+m)*100)+"% accuracy":"Awaiting results";
      return '<div class="report-day"><h3>'+esc(day)+' · '+h+'–'+m+(p?' · '+p+' pushes':'')+' · '+acc+'</h3><p class="note">'+list.length+' predictions · '+list.filter(x=>x.status==="pending").length+' pending</p></div>';
    }).join(""):'<p class="report-empty">No saved predictions in this period yet.</p>';
    $("dailyTable").innerHTML='<tr><th>Player</th><th>Opponent</th><th>Matchup advantage</th><th>Prop</th><th>Projection</th><th>Probability</th><th>Actual</th><th>Result</th></tr>'+rows.map(p=>{
      const result=p.status==="pending"?"Pending":p.status==="void"?"Void":p.status.toUpperCase();
      const actual=p.status==="pending"?'<input type="number" step="0.5" data-prediction="'+esc(p.id)+'" placeholder="Pending" style="width:86px" aria-label="Actual result for '+esc(p.player)+'">':(p.actual??"—");
      return '<tr><td>'+esc(p.player)+'</td><td>'+esc(p.opponent||"—")+'</td><td>'+esc(p.matchup&&p.matchup.label||"Not available")+'</td><td>'+esc(p.side+" "+p.line+" "+p.stat)+'</td><td>'+Number(p.projection).toFixed(1)+'</td><td>'+Math.round(p.probability*100)+'%</td><td>'+actual+'</td><td><span class="report-tag '+esc(p.status)+'">'+result+'</span></td></tr>';
    }).join("")||'<tr><td colspan="8">No predictions saved yet.</td></tr>';
    $("dailyTable").querySelectorAll("input[data-prediction]").forEach(input=>input.addEventListener("change",()=>{
      if(input.value==="")return;const p=predictions.find(x=>x.id===input.dataset.prediction);if(!p)return;
      p.actual=Number(input.value);p.status=p.actual===Number(p.line)?"push":((p.actual>Number(p.line))===(p.side==="Over")?"hit":"miss");p.manual=true;p.gradedAt=Date.now();writeStore();input.blur();renderReport();
    }));
    $("dailyReportNote").textContent="Saved in this browser · "+predictions.length+" total predictions · export a backup to move or preserve your history.";
  }
  function attachSaveButton() {
    const button=$("out") && $("out").querySelector("#sv");
    if(button && button.dataset.localReport!=="true") {
      button.dataset.localReport="true";button.hidden=false;button.disabled=false;
      button.onclick=savePrediction;button.textContent="Save this prediction";
    }
  }
  async function init() {
    readStore();
    try {
      const results=await Promise.all([
        fetch("data/opponent_defense.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null),
        fetch("data/players.json",{cache:"no-store"}).then(r=>r.ok?r.json():[]).catch(()=>[]),
        fetch("data/league_players.json",{cache:"no-store"}).then(r=>r.ok?r.json():[]).catch(()=>[])
      ]);
      defense=results[0];players=results[1]||[];roster=results[2]||[];
      gradePending();renderReport();syncMatchupInputs();
      if($("log") && $("log").value.trim()) $("go").click();
    } catch(e) { renderReport(); }
  }
  if($("op")) $("op").addEventListener("input",syncMatchupInputs);
  ["oa","la"].forEach(id=>{if($(id))$(id).addEventListener("input",()=>{$(id).dataset.autoMatchup="false";});});
  if($("st")) $("st").addEventListener("change",()=>{syncMatchupInputs();setTimeout(()=>{if($("log").value.trim())$("go").click();},0);});
  
  if($("reportWindow")) $("reportWindow").addEventListener("change",renderReport);
  if($("exportPredictions")) $("exportPredictions").addEventListener("click",()=>{
    const blob=new Blob([JSON.stringify({version:1,exportedAt:new Date().toISOString(),predictions},null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob),link=document.createElement("a");
    link.href=url;link.download="nba-props-predictions-backup.json";link.click();URL.revokeObjectURL(url);
  });
  if($("importPredictions")) $("importPredictions").addEventListener("change",async event=>{
    const file=event.target.files&&event.target.files[0];if(!file)return;
    try {
      const imported=JSON.parse(await file.text()),items=Array.isArray(imported)?imported:imported.predictions;
      if(!Array.isArray(items)) throw new Error("This file does not contain a prediction history.");
      const merged=new Map(predictions.map(p=>[p.id,p]));
      items.forEach(p=>{if(p&&p.id&&p.player&&Number.isFinite(Number(p.line)))merged.set(p.id,p);});
      predictions=[...merged.values()].sort((a,b)=>Number(b.createdAt||0)-Number(a.createdAt||0));
      writeStore();renderReport();$("dailyReportNote").textContent="Imported prediction history · "+predictions.length+" total predictions.";
    } catch(error) {$("dailyReportNote").textContent="Could not import predictions: "+error.message;}
    event.target.value="";
  });
  let renderedSection=null;
  const observer=new MutationObserver(()=>{attachSaveButton();const section=$("out")&&$("out").querySelector(":scope > section");if(section&&section!==renderedSection){renderedSection=section;renderMatchup();}});
  if($("out")) observer.observe($("out"),{childList:true,subtree:true});
  init();
})();