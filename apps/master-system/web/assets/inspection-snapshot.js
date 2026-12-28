/* Bounded owner dashboard view of the existing read-only redacted endpoint. */
(() => {
  'use strict';
  const PAGE_SIZE=20, MAX_PAGES=5, MAX_ITEMS=PAGE_SIZE*MAX_PAGES;
  const LANES=Object.freeze({
    issues:{severity:['critical','error','high','warning','info','low'],status:['open','resolved','closed']},
    tasks:{status:['todo','pending','running','done','cancelled','blocked'],priority:['critical','high','normal','low','warning','error']},
    proposals:{status:['draft','approved','rejected','deferred','completed'],risk:['critical','high','medium','low','unknown']},
    health:{status:['healthy','degraded','failed']},
    capabilities:{implementation_status:['implemented','healthy','placeholder','shell','implemented_with_placeholder_contract'],health_status:['unknown','pass','warn','fail','healthy']}
  });
  const attention=new Set(['critical','error','high','warning','blocked','failed','degraded','warn','fail','placeholder','shell','implemented_with_placeholder_contract']);
  function normalize(data,lane) {
    if(!Object.hasOwn(LANES,lane))return null;
    const fields=LANES[lane], integer=n=>Number.isSafeInteger(n)&&n>=0;
    if(!fields||!data||data.ok!==true||data.schema!=='MSC-MASTER-INSPECTION-1.0'||data.lane!==lane||
       data.redacted!==true||data.read_only!==true||data.refresh_performed!==false||data.grants_authority!==false||
       data.cross_page_snapshot!==true||data.cross_request_continuation!==false||data.snapshot_scope!=='single_request'||
       data.limit!==PAGE_SIZE||data.offset!==0||data.next_offset!==null||
       !integer(data.total_count)||!integer(data.count)||data.count>MAX_ITEMS||data.count>data.total_count||
       !Array.isArray(data.snapshot_pages)||data.snapshot_pages.length>MAX_PAGES||
       !Array.isArray(data.items)||data.items.length!==data.count||
       data.has_more!==(data.count<data.total_count)||data.pagination_ceiling_reached!==data.has_more||data.complete_scope_checked!==(data.count===data.total_count))return null;
    const keys=Object.keys(fields), pages=[];
    const validRow=row=>row&&typeof row==='object'&&!Array.isArray(row)&&
      Object.keys(row).length===keys.length&&keys.every(k=>Object.hasOwn(row,k)&&
      (row[k]==='unknown'||fields[k].includes(row[k])));
    let count=0, unknown=0, flagged=0;
    for(const [index,page] of data.snapshot_pages.entries()) {
      if(!page||page.page!==index+1||!Array.isArray(page.items)||!integer(page.count)||
         page.count!==page.items.length||page.count<1||page.count>PAGE_SIZE||
         (index<data.snapshot_pages.length-1&&page.count!==PAGE_SIZE))return null;
      const projected=[];
      for(const row of page.items){
        if(!validRow(row)||!validRow(data.items[count])||keys.some(k=>row[k]!==data.items[count][k]))return null;
        const values=keys.map(k=>row[k]);
        if(values.includes('unknown'))unknown++;
        if(values.some(v=>attention.has(v)))flagged++;
        projected.push(Object.fromEntries(keys.map(k=>[k,row[k]])));
        count++;
      }
      pages.push(projected);
    }
    if(count!==data.count||count!==Math.min(data.total_count,MAX_ITEMS))return null;
    return {lane,pages,count,total:data.total_count,unknown,flagged,complete:data.complete_scope_checked};
  }
  function bind(doc,request){
    const $=id=>doc.getElementById(id);
    if(!$('inspection-snapshot'))return;
    const lane=$('inspection-lane'),load=$('inspection-load'),status=$('inspection-status'),rows=$('inspection-rows'),
      prev=$('inspection-prev'),next=$('inspection-next'),position=$('inspection-position');
    let epoch=0,snapshot=null,page=0;
    function clear(message){
      snapshot=null;page=0;rows.replaceChildren();status.textContent=message;position.textContent='No page';
      prev.disabled=next.disabled=true;
    }
    function paint(){
      rows.replaceChildren();
      if(!snapshot)return;
      const {pages,count,total,unknown,flagged,complete}=snapshot;
      status.textContent=`Observed ${count} of ${total} rows. Unknown fields in ${unknown} observed rows; attention statuses in ${flagged} observed rows. ${complete?'Complete bounded scope.':'Additional rows unobserved; no cross-request continuation.'}`;
      position.textContent=pages.length?`Page ${page+1} of ${pages.length}`:'No rows in snapshot';
      prev.disabled=page===0;
      next.disabled=page+1>=pages.length;
      for(const row of pages[page]||[]){
        const entry=doc.createElement('div');entry.className='item';
        entry.textContent=Object.entries(row).map(([k,v])=>k.replaceAll('_',' ')+': '+v).join(' · ');
        rows.appendChild(entry);
      }
    }
    lane.onchange=()=>{epoch++;load.disabled=false;clear('Selection changed. Load a new snapshot.');};
    load.onclick=async()=>{
      const selected=lane.value, own=++epoch;
      clear('Loading read-only snapshot…');
      if(!Object.hasOwn(LANES,selected)){clear('Invalid lane; status unknown.');return;}
      load.disabled=true;
      try{
        const response=await request('/api/master/inspection?lane='+encodeURIComponent(selected)+'&limit=20&snapshot_pages=5',
          {cache:'no-store',credentials:'same-origin'});
        if(!response.ok)throw Error('unavailable');
        const received=await response.json();
        if(own!==epoch)return;
        const valid=normalize(received,selected);
        if(!valid){clear('Invalid or incomplete evidence; status unknown.');return;}
        snapshot=valid;paint();
      }catch(_){if(own===epoch)clear('Snapshot unavailable; status unknown.');}
      finally{if(own===epoch)load.disabled=false;}
    };
    prev.onclick=()=>{if(snapshot&&page>0){page--;paint();}};
    next.onclick=()=>{if(snapshot&&page+1<snapshot.pages.length){page++;paint();}};
    clear('No snapshot loaded.');
  }
  if(typeof module!=='undefined'&&module.exports){module.exports={normalize,bind};}
  else bind(document,fetch);
})();
