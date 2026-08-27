
const $=s=>document.querySelector(s);
async function get(path){const r=await fetch(path,{cache:"no-store"}); if(!r.ok) throw Error(await r.text()); return r.json()}
function esc(x){return String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function refresh(){
 try{
  const [s,a,ai,d]=await Promise.all([get("/api/master/status"),get("/api/master/apps"),get("/api/master/ai"),get("/api/master/dev")]);
  $("#runtime").textContent=s.runtime+" / safe mode";
  $("#slice").textContent=s.current_slice;
  $("#version").textContent=s.current_version;
  $("#routes").textContent=a.count;
  $("#dnt").textContent=s.do_not_touch_count;
  $("#ai-mode").textContent=ai.mode.replace("_"," ");
  $("#flow").textContent=ai.flow||"not configured";
  $("#route-list").innerHTML=a.items.map(x=>`<a href="${x.route}"><b>${esc(x.route)}</b><span>live local route</span></a>`).join("");
  $("#blocked").innerHTML=d.blocked.map(x=>`<div class="item"><strong>${esc(x)}</strong><span>guarded by safe runtime</span></div>`).join("");
  $("#decisions").innerHTML=d.decisions.length?d.decisions.map(x=>`<div class="item"><strong>${esc(x.action)} · ${esc(x.target)}</strong><span>${esc(x.time)}${x.note?" — "+esc(x.note):""}</span></div>`).join(""):`<div class="notice">No local decisions recorded yet.</div>`;
  $("#last").textContent=new Date().toLocaleTimeString();
 }catch(e){$("#error").textContent="Runtime unavailable: "+e.message}
}
async function decision(action){
 const target=prompt("Target for "+action+":","v0.2.x / local runtime");
 if(!target)return;
 const note=prompt("Optional note:","")||"";
 const r=await fetch("/api/master/decisions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,target,note})});
 if(!r.ok){alert("Could not record decision");return} refresh();
}
async function createProposal(){
 const title=$("#ptitle").value.trim(), summary=$("#psummary").value.trim();
 if(!title||!summary){alert("Add a title and summary.");return}
 const r=await fetch("/api/master/proposals",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title,summary})});
 if(!r.ok){alert("Could not save proposal.");return}
 $("#ptitle").value="";$("#psummary").value="";alert("Draft proposal saved locally.");refresh();
}
window.addEventListener("DOMContentLoaded",()=>{refresh();setInterval(refresh,10000);$("#refresh").onclick=refresh;$("#approve").onclick=()=>decision("approve");$("#reject").onclick=()=>decision("reject");$("#defer").onclick=()=>decision("defer");$("#save-proposal").onclick=createProposal})
