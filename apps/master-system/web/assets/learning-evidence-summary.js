/* Read-only quality projection of already returned Learning review data.
 * No fetch, action controls, model operations or authority decisions. */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.MSCLearningEvidence=api;
})(typeof globalThis==='object'?globalThis:this,function(){
  'use strict';
  const UNKNOWN='Unknown';
  const MAX_RETURNED_ROWS=1000;
  const own=(value,key)=>value!==null&&typeof value==='object'&&Object.prototype.hasOwnProperty.call(value,key);
  const count=value=>Number.isSafeInteger(value)&&value>=0?value:null;
  const text=value=>value===null?UNKNOWN:String(value);
  function windowSummary(rows,inventory){
    const total=count(inventory?.total);
    if(!Array.isArray(rows)||!Array.isArray(inventory?.observations)||total===null||
       rows.length>total||rows.length>MAX_RETURNED_ROWS||inventory.observations.length>rows.length){
      return {total:null,returned:null,missingConfidence:null};
    }
    const ids=new Set();
    let missingConfidence=0;
    for(const row of rows){
      if(!row||typeof row!=='object'||Array.isArray(row)||
         typeof row.observation_id!=='string'||!row.observation_id||ids.has(row.observation_id)){
        return {total:null,returned:null,missingConfidence:null};
      }
      ids.add(row.observation_id);
      if(typeof row.confidence!=='number'||!Number.isFinite(row.confidence)||row.confidence<0||row.confidence>1){
        missingConfidence++;
      }
    }
    const pageIds=new Set();
    for(const row of inventory.observations){
      if(!row||typeof row.observation_id!=='string'||!ids.has(row.observation_id)||pageIds.has(row.observation_id)){
        return {total:null,returned:null,missingConfidence:null};
      }
      pageIds.add(row.observation_id);
    }
    return {total,returned:rows.length,missingConfidence};
  }
  function reconcile(summary,key,window){
    // Never substitute a known count for a conflicting or invalid receipt.
    if(!own(summary,key))return window.total;
    const declared=count(summary[key]);
    if(declared===null||window.total===null||declared!==window.total)return null;
    return declared;
  }
  function projection(state){
    const summary=state?.summary;
    const pending=windowSummary(state?.observations,state?.observationInventory);
    const training=windowSummary(state?.trainingObservations,state?.trainingInventory);
    return {
      sources:count(summary?.sources),approved:count(summary?.approved),
      pending:reconcile(summary,'pending',pending),
      training:reconcile(summary,'training_pending',training),
      pendingWindow:pending,trainingWindow:training
    };
  }
  function set(doc,id,value){
    const element=doc.getElementById(id);
    if(element)element.textContent=value;
  }
  function describeWindow(window){
    return window.returned===null?'Returned window unknown':
      String(window.returned)+' returned of '+String(window.total)+' reported';
  }
  function render(doc,state){
    const p=projection(state);
    set(doc,'m-sources',text(p.sources));
    set(doc,'m-approved',text(p.approved));
    set(doc,'m-pending',text(p.pending));
    set(doc,'m-training',text(p.training));
    set(doc,'training-summary',p.training===null?'· count unknown':p.training===0?'':'· '+p.training+' waiting');
    set(doc,'review-window',describeWindow(p.pendingWindow));
    set(doc,'training-window',describeWindow(p.trainingWindow));
    set(doc,'quality-candidate-window',describeWindow(p.pendingWindow));
    set(doc,'quality-training-window',describeWindow(p.trainingWindow));
    set(doc,'quality-missing-confidence',text(p.pendingWindow.missingConfidence));
    set(doc,'quality-training-confidence',text(p.trainingWindow.missingConfidence));
    set(doc,'quality-effects','Unknown — effect receipts not supplied');
    set(doc,'quality-error-bands','Unknown — measured error-band receipts not supplied');
    set(doc,'quality-freshness','Returned review data only; source freshness not verified.');
    return p;
  }
  function hold(doc){
    render(doc,null);
    set(doc,'quality-freshness','No current review evidence available.');
  }
  return Object.freeze({projection,render,hold});
});
