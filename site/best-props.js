/* Compact cross-team Best Props Finder. Uses the same recency weighting and matchup adjustment as the player analyzer. */
(() => {
 "use strict";
 const $=id=>document.getElementById(id);
 const STATS={
  PTS:{label:"Points",keys:["PTS"]},REB:{label:"Rebounds",keys:["REB"]},AST:{label:"Assists",keys:["AST"]},
  "3PM":{label:"Three-pointers",keys:["TPM"]},STL:{label:"Steals",keys:["STL"]},BLK:{label:"Blocks",keys:["BLK"]},TO:{label:"Turnovers",keys:["TO"]},
  PRA:{label:"Points + rebounds + assists",keys:["PTS","REB","AST"]},PR:{label:"Points + rebounds",keys:["PTS","REB"]},
  PA:{label:"Points + assists",keys:["PTS","AST"]},RA:{label:"Rebounds + assists",keys:["REB","AST"]}
 };
 const ALIASES={UTA:"UTAH",NYK:"NY",GSW:"GS",SAS:"SA",NOP:"NO",WAS:"WSH",PHO:"PHX",BRK:"BKN",CHO:"CHA"};
 const norm=s=>ALIASES[String(s||"").toUpperCase()]||String(s||"").toUpperCase();
 const esc=s=>String(s??"").replace(/[&<>"']/g,c=>"&#"+c.charCodeAt(0)+";");
 const metric=(g,stat)=>stat==="3PM"?Number(g.TPM)||0:STATS[stat].keys.reduce((a,k)=>a+(Number(g[k])||0),0);
 const weighted=values=>{let total=0,w=0;values.forEach((v,i)=>{const q=Math.pow(.94,i);total+=v*q;w+=q});return w?total/w:0};
 const avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:0;
 const pct=x=>Math.round(x*100)+"%";
 const positionGroup=value=>{const p=String(value||"").toUpperCase();return p.includes("C")?"C":p.includes("F")?"F":p.includes("G")?"G":""};
 let players=[],roster=[],defense=null,side="Both",ready=false;
 function initFilters(){
  const teams=[...new Set(roster.map(p=>p.teamAbbr).filter(Boolean))].sort();
  $("bpf-teams").innerHTML=teams.map(ab=>{const p=roster.find(x=>x.teamAbbr===ab);return '<label data-team="'+esc(ab.toLowerCase())+'" data-name="'+esc((p.teamName||ab).toLowerCase())+'"><input type="checkbox" value="'+esc(ab)+'" checked> '+esc(p.teamName||ab)+' <small>'+esc(ab)+'</small></label>'}).join("");
  $("bpf-opponent").innerHTML='<option value="">No matchup adjustment</option>'+teams.map(ab=>{const p=roster.find(x=>x.teamAbbr===ab);return '<option value="'+esc(ab)+'">'+esc(p.teamName||ab)+'</option>'}).join("");
  $("bpf-stats").innerHTML=Object.entries(STATS).map(([k,v])=>'<label><input type="checkbox" value="'+k+'" checked> '+esc(k)+'</label>').join("");
  function updateTeamSummary(){const checked=$("bpf-teams").querySelectorAll("input:checked").length;$("bpf-team-summary").textContent=checked===teams.length?"All "+teams.length+" teams":checked===0?"No teams selected":checked+" team"+(checked===1?"":"s")+" selected";}
  function filterTeamOptions(){const query=$("bpf-team-search").value.trim().toLowerCase();$("bpf-teams").querySelectorAll("label").forEach(label=>{label.hidden=!!query&&!((label.dataset.name||"").includes(query)||(label.dataset.team||"").includes(query));});}
  $("bpf-team-summary").textContent="All "+teams.length+" teams";
  $("bpf-team-search").addEventListener("input",filterTeamOptions);
  $("bpf-teams").addEventListener("change",()=>{updateTeamSummary();run();});
  $("bpf-select-visible").onclick=()=>{$("bpf-teams").querySelectorAll("label:not([hidden]) input").forEach(x=>x.checked=true);updateTeamSummary();run();};
  $("bpf-all").onclick=()=>{$("bpf-teams").querySelectorAll("input").forEach(x=>x.checked=true);updateTeamSummary();run();};
  $("bpf-clear").onclick=()=>{$("bpf-teams").querySelectorAll("input").forEach(x=>x.checked=false);updateTeamSummary();run();};
  $("bpf-team-menu").addEventListener("toggle",()=>{if($("bpf-team-menu").open){const close=e=>{if(!e.target.closest("#bpf-team-menu")){$("bpf-team-menu").open=false;document.removeEventListener("click",close)}};setTimeout(()=>document.addEventListener("click",close),0)}});
  $("bpf-segment").querySelectorAll("button").forEach(b=>b.onclick=()=>{side=b.dataset.side;$("bpf-segment").querySelectorAll("button").forEach(x=>x.classList.toggle("active",x===b));run()});
  ["bpf-run","bpf-target","bpf-min","bpf-opponent","bpf-limit"].forEach(id=>$(id).addEventListener(id==="bpf-run"?"click":"change",run));
  $("bpf-stats").addEventListener("change",run);
  $("bpf-teams").addEventListener("change",run);
  ready=true;run();
 }
 function matchupFactor(stat,opp,position){
  if(!opp||!defense?.teams?.[opp]||!defense?.league_average)return {factor:1,label:"No matchup adjustment",detail:"No opponent selected"};
  const team=defense.teams[opp],league=defense.league_average,keys=STATS[stat].keys;
  const sum=(obj,ks)=>ks.reduce((n,k)=>n+(Number(obj[k])||0),0);
  const allowed=sum(team,keys),leagueAllowed=sum(league,keys);
  if(!leagueAllowed)return {factor:1,label:"No matchup adjustment",detail:"League comparison unavailable"};
  const ranked=Object.entries(defense.teams).filter(([,v])=>v.games).sort((a,b)=>sum(b[1],keys)-sum(a[1],keys));
  let rank=ranked.findIndex(([code])=>code===opp)+1,total=ranked.length;
  const seasonRatio=allowed/leagueAllowed,recent=team.recent_10||{},recentLeague=defense.recent_league_average||{};
  const recentAllowed=keys.every(k=>Number.isFinite(recent[k]))?sum(recent,keys):null;
  const recentLeagueAllowed=keys.every(k=>Number.isFinite(recentLeague[k]))?sum(recentLeague,keys):null;
  let ratio=recentAllowed!==null&&recentLeagueAllowed>0?seasonRatio*.65+(recentAllowed/recentLeagueAllowed)*.35:seasonRatio;
  let detail="Season allowed: "+keys.map(k=>Number(team[k]).toFixed(1)+" "+k).join(" / ")+" per game";
  if(recentAllowed!==null) detail+=" · recent "+Number(team.recent_games||0)+" games: "+recentAllowed.toFixed(1)+" per game";
  if(stat==="3PM"&&Number.isFinite(team.TPA)&&league.TPA){
   const attemptsRanked=Object.entries(defense.teams).filter(([,v])=>v.games&&Number.isFinite(v.TPA)).sort((a,b)=>b[1].TPA-a[1].TPA);
   const attemptsRank=attemptsRanked.findIndex(([code])=>code===opp)+1,attemptsTotal=attemptsRanked.length;
   if(attemptsRank&&attemptsTotal)rank=Math.max(1,Math.min(total,Math.round((((rank-.5)/total)+((attemptsRank-.5)/attemptsTotal))/2*total+.5)));
   const seasonThreeRatio=((team.TPM/league.TPM)+(team.TPA/league.TPA))/2;
   const recentThreeRatio=Number.isFinite(recent.TPM)&&Number.isFinite(recent.TPA)&&Number.isFinite(recentLeague.TPM)&&Number.isFinite(recentLeague.TPA)&&recentLeague.TPM>0&&recentLeague.TPA>0?((recent.TPM/recentLeague.TPM)+(recent.TPA/recentLeague.TPA))/2:null;
   ratio=recentThreeRatio===null?seasonThreeRatio:seasonThreeRatio*.65+recentThreeRatio*.35;
   detail="Season: "+team.TPM.toFixed(1)+" threes / "+team.TPA.toFixed(1)+" attempts allowed per game";
   if(recentThreeRatio!==null)detail+=" · recent: "+recent.TPM.toFixed(1)+" / "+recent.TPA.toFixed(1);
  }
  const label=rank<=3?"Very favorable":rank<=8?"Favorable":rank>=28?"Very unfavorable":rank>=23?"Unfavorable":"Neutral";
  const pos=positionGroup(position),posItem=pos&&defense.position_defense?.[opp]?.[pos];
  const positionDetail=posItem?{group:pos,games:posItem.games,allowed:sum(posItem,keys),players:posItem.tracked_players_per_game}:null;
  return {factor:1+.5*(ratio-1),label,detail,rank,total,allowed,league:leagueAllowed,games:team.games,recentGames:team.recent_games||0,position:positionDetail};
 }
 function analyze(player,stat,opponent,target,minGames){
  const raw=Array.isArray(player.G)?player.G:[],games=raw.filter(g=>Number(g.min)>0&&Number.isFinite(metric(g,stat)));
  if(games.length<minGames)return [];
  const values=games.map(g=>metric(g,stat)),factor=matchupFactor(stat,opponent,player.position),minuteAvg=weighted(games.map(g=>Number(g.min)||0));
  const projection=weighted(values)*factor.factor;
  if(!Number.isFinite(projection)||projection<=0)return [];
  const last=values.slice(0,Math.min(10,values.length)),recent=last.length>=5?last:values;
  const candidates=[];
  const max=Math.max(...values)*factor.factor,limit=Math.min(150,Math.ceil(max+5));
  for(const over of [true,false]){
   if(side!=="Both"&&((side==="Over")!==over))continue;
   let best=null;
   const halves=Array.from({length:limit*2},(_,i)=>i+1);if(over)halves.reverse();
   for(const half of halves){
    const line=half/2;
    const weightedHits=values.reduce((sum,v,i)=>sum+(over?(v*factor.factor>line):(v*factor.factor<line))*Math.pow(.94,i),0);
    const weightedDecisions=values.reduce((sum,v,i)=>sum+((v*factor.factor===line)?0:Math.pow(.94,i)),0);
    const probability=weightedDecisions?weightedHits/weightedDecisions:0;
    const recentDecisions=recent.filter(v=>v*factor.factor!==line);
    const recentHits=recentDecisions.filter(v=>over?v*factor.factor>line:v*factor.factor<line).length;
    const recentRate=recentDecisions.length?recentHits/recentDecisions.length:0;
    if(probability>=target&&recentRate>=target) {best={line,probability,recentRate};break;}
   }
   if(!best)continue;
   let streak=0;for(const v of values){if(over?v*factor.factor>best.line:v*factor.factor<best.line)streak++;else break;}
   const seasonDecisions=values.filter(v=>v*factor.factor!==best.line);
   const seasonHits=seasonDecisions.filter(v=>over?v*factor.factor>best.line:v*factor.factor<best.line).length;
   const last5=values.slice(0,5).filter(v=>v*factor.factor!==best.line);
   const last5Hits=last5.filter(v=>over?v*factor.factor>best.line:v*factor.factor<best.line).length;
   const seasonRate=seasonDecisions.length?seasonHits/seasonDecisions.length:0;
   const confidence=games.length>=20&&best.probability>=.78?"High":games.length>=12?"Moderate":"Low";
   candidates.push({player,stat,over,line:best.line,probability:best.probability,recentRate:best.recentRate,seasonRate,streak,projection,seasonAvg:avg(values),last5Avg:avg(values.slice(0,5)),last10Avg:avg(values.slice(0,10)),last5Rate:last5.length?last5Hits/last5.length:0,games:games.length,minutes:minuteAvg,matchup:factor,confidence});
  }
  return candidates;
 }
 function render(list,selectedTeams){
  $("bpf-count").textContent=players.length+" players with game logs";
  $("bpf-result-title").textContent=list.length+" model picks";
  const totalTeams=new Set(roster.map(p=>p.teamAbbr).filter(Boolean)).size;
  $("bpf-result-sub").textContent=(selectedTeams.length===totalTeams?"All teams":selectedTeams.length+" selected teams")+" · highest estimated probabilities first";
  if(!list.length){$("bpf-results").innerHTML='<div class="bpf-empty">No picks meet those filters right now. Try a lower target probability, fewer minimum games, or more teams.</div>';return;}
  $("bpf-results").innerHTML=list.map((r,i)=>{
   const name=esc(r.player.name),team=esc(r.player.teamName||r.player.teamAbbr||"NBA"),dir=r.over?"Over":"Under";
   const matchup=r.matchup.label;
   return '<details class="bpf-pick"><summary><span class="bpf-player"><strong>'+name+'</strong><small>'+team+' · '+r.games+' games</small></span><span class="bpf-line">'+dir+' '+r.line+' '+r.stat+'</span><span class="bpf-prob">'+pct(r.probability)+'</span><span class="bpf-chip">'+r.confidence+' confidence</span></summary><div class="bpf-detail"><span>Projection <b>'+r.projection.toFixed(1)+'</b></span><span>Last 5 avg <b>'+r.last5Avg.toFixed(1)+'</b></span><span>Last 10 avg <b>'+r.last10Avg.toFixed(1)+'</b></span><span>Season hit rate <b>'+pct(r.seasonRate)+'</b></span><span>Last 10 hit rate <b>'+pct(r.recentRate)+'</b></span><span>Streak <b>'+r.streak+'</b></span><span>Avg minutes <b>'+r.minutes.toFixed(1)+'</b></span><span>Matchup <b>'+esc(matchup)+'</b></span><span>'+esc(r.matchup.detail)+'</span><span>'+(r.matchup.position?'Vs '+esc(r.matchup.position.group)+' players <b>'+r.matchup.position.allowed.toFixed(1)+' per game</b> · '+r.matchup.position.games+' games, ~'+r.matchup.position.players+' tracked players/game':'Position split unavailable')+'</span></div></details>';
  }).join("");
 }
 function run(){
  if(!ready)return;
  const selectedTeams=[...$("bpf-teams").querySelectorAll("input:checked")].map(x=>x.value);
  const target=Number($("bpf-target").value),min=Number($("bpf-min").value),opponent=norm($("bpf-opponent").value);
  const stats=[...$("bpf-stats").querySelectorAll("input:checked")].map(x=>x.value);
  if(!selectedTeams.length||!stats.length){render([],selectedTeams);return;}
  const teamSet=new Set(selectedTeams),rosterMap=new Map(roster.map(p=>[String(p.espn_id),p]));
  const eligible=players.map(p=>({...p,...(rosterMap.get(String(p.espn_id||p.id))||{})})).filter(p=>teamSet.has(p.teamAbbr));
  let picks=[];
  eligible.forEach(p=>stats.forEach(stat=>{picks.push(...analyze(p,stat,opponent,target,min));}));
  picks.sort((a,b)=>b.probability-a.probability||b.recentRate-a.recentRate||b.games-a.games||a.player.name.localeCompare(b.player.name));
  render(picks.slice(0,Number($("bpf-limit").value)),selectedTeams);
 }
 async function load(){
  try{
   const [p,r,d]=await Promise.all([
    fetch("data/players.json",{cache:"no-store"}).then(x=>{if(!x.ok)throw Error("Player stats unavailable");return x.json()}),
    fetch("data/league_players.json",{cache:"no-store"}).then(x=>{if(!x.ok)throw Error("NBA rosters unavailable");return x.json()}),
    fetch("data/opponent_defense.json",{cache:"no-store"}).then(x=>x.ok?x.json():null).catch(()=>null)
   ]);
   players=p.filter(x=>Array.isArray(x.G)&&x.G.length>0);
   roster=r;defense=d;
   initFilters();
  }catch(e){$("bpf-count").textContent="Could not load";$("bpf-results").innerHTML='<div class="bpf-empty">'+esc(e.message)+'</div>';}
 }
 load();
})();