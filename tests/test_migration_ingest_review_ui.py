"""Run the job-scoped reviewer regression checks without a live deployment."""
import shutil
import subprocess
import unittest
from pathlib import Path


class MigrationIngestReviewUITests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js required for UI checks")
    def test_scoped_navigation_and_readback(self):
        root = Path(__file__).resolve().parents[1]
        script = r'''// Run actual updated asset against synthetic job/HTTP/DOM fixtures.
async function runTests(source, migrationSource, Params) {
  let assertions=0;
  const check=(ok,msg)=>{if(!ok)throw new Error(msg);assertions++;};
  const injection="  refresh();\n})();";
  check(source.split(injection).length===2,"startup anchor");
  new Function("window","document","fetch","URLSearchParams",migrationSource);
  const boot=new Function("window","document","fetch","URLSearchParams","return "+source.replace(injection,[
    "  renderQueue=renderJob=renderArtifact=renderHandoff=renderAudit=renderAll=()=>{};",
    "  loadLive=async()=>{state.mode='live';state.jobs=[];state.allJobs=[];};",
    "  loadFixture=async()=>{state.mode='fixture';};",
    "  return {state,refresh,selectJob,selectArtifact,currentPromotion,renderDeliveries,handoff};",
    "})();"].join("\n")));
  const elements=new Map();
  const document={getElementById(id){if(!elements.has(id))elements.set(id,{});return elements.get(id);}};
  const requests=[];
  let failure="", unblock=null, deferredRequest=null;
  const job={id:"old",artifacts:[{id:"a",job_id:"old"},{id:"b",job_id:"old"}]};
  const response=(body,ok=true)=>({ok,json:async()=>body,status:ok?200:404});
  const fetch=async(url,options={})=>{
    requests.push({url,method:options.method||"GET"});
    if(url==="/api/ingest/jobs/old")return response({job});
    if(url==="/api/ingest/jobs/missing")return response({error:"job_not_found"},false);
    if(url.startsWith("/api/ingest/events?"))return response({events:[]});
    if(url.startsWith("/api/ingest/artifacts/")){
      const id=url.split("/").at(-1);
      if(deferredRequest===id){deferredRequest=null;await new Promise(resolve=>{unblock=resolve;});}
      return response({artifact:{id,job_id:"old",status:"APPROVED"}});
    }
    if(url.startsWith("/api/native-ingest/projections?"))return response({projections:[]});
    if(url.startsWith("/api/ingest/promotions/")){
      const id=url.split("/").at(-1);
      if(options.method==="POST")return response({delivery:{status:"DELIVERED",receipt_id:"test"}});
      if(failure==="promotion")return response({error:"unavailable"},false);
      return response({promotion:{artifact_id:id,adapter:{adapter_id:"generic",configured:true}}});
    }
    if(url.startsWith("/api/ingest/deliveries?")){
      if(failure==="history")return response({error:"unavailable"},false);
      const id=new Params(url.split("?")[1]).get("artifact_id");
      return response({deliveries:[{artifact_id:id,status:"FAILED",error:"<bad>"},{artifact_id:"unrelated",status:"DELIVERED",error:"unrelated record"}]});
    }
    throw new Error("Unexpected request "+url);
  };
  const ui=boot({location:{search:"?job_id=old&artifact_id=b"}},document,fetch,Params);
  await ui.refresh();
  check(ui.state.selectedJob.id==="old"&&ui.state.selectedArtifact.id==="b","older linked job and exact artifact");
  check(ui.currentPromotion()?.artifact_id==="b","artifact-scoped approval");
  check(requests.some(x=>x.url.includes("deliveries?artifact_id=b&limit=500")),"scoped history requested");
  check(elements.get("deliveries").innerHTML.includes("&lt;bad&gt;")&&!elements.get("deliveries").innerHTML.includes("unrelated record"),"scoped and escaped history");
  check(requests.every(x=>x.method==="GET"),"navigation must not mutate");
  await ui.selectJob("old","unrelated");
  check(ui.state.selectedArtifact===null,"invalid artifact must not substitute");
  await ui.selectJob("missing");
  check(ui.state.selectedJob===null&&ui.state.selectedArtifact===null,"missing job must not substitute");
  await ui.selectJob("old","a");
  failure="promotion";
  await ui.selectArtifact("b");
  check(ui.currentPromotion()===null,"failed promotion must disable handoff");
  const before=requests.length;
  await ui.handoff("dispatch");
  check(requests.length===before,"missing promotion must not dispatch");
  failure="history";
  await ui.selectArtifact("a");
  check(elements.get("deliveries").innerHTML.includes("history unavailable"),"failed history is not empty history");
  failure="";
  deferredRequest="a";
  const first=ui.selectArtifact("a");
  await Promise.resolve();
  check(typeof unblock==="function","deferred artifact request");
  await ui.selectArtifact("b");
  unblock();
  await first;
  check(ui.state.selectedArtifact.id==="b"&&ui.currentPromotion().artifact_id==="b","late response cannot replace newer selection");
  check(requests.every(x=>x.method==="GET"),"all tests were read-only");
  return assertions;
}
const fs = require("node:fs");
runTests(fs.readFileSync(process.argv[1],"utf8"),fs.readFileSync(process.argv[2],"utf8"),URLSearchParams)
  .then(count=>{console.log(count+" checks passed");})
  .catch(error=>{console.error(error);process.exitCode=1;});
'''
        result = subprocess.run(["node","-e",script,
            str(root/"apps/master-system/web/assets/ingest.js"),
            str(root/"apps/master-system/web/assets/migrations.js")],
            capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn("14 checks passed",result.stdout)


if __name__ == "__main__":
    unittest.main()
