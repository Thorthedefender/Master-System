(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={people:[],data:null,relationId:''};

  async function req(url,options={}){
    const r=await fetch(url,{cache:'no-store',...options}); let p={}; try{p=await r.json()}catch(_){}
    if(!r.ok) throw new Error(p.detail||p.error||(r.status+' '+r.statusText)); return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function setMode(t,tone='good'){$('mode').textContent=t;$('mode').className='pill '+tone}
  function personName(id){return state.people.find(p=>p.person_id===id)?.display_name||id||'—'}

  function renderPeople(){
    const opts=state.people.map(p=>'<option value="'+esc(p.person_id)+'">'+esc(p.display_name||p.person_id)+'</option>').join('');
    $('person-a').innerHTML='<option value="">Choose…</option>'+opts;
    $('person-b').innerHTML='<option value="">Choose…</option>'+opts;
  }

  function renderRelations(data){
    const relations=data.relations||[];
    $('relation').innerHTML='<option value="">All relations</option>'+relations.map(r=>
      '<option value="'+esc(r.relation_id)+'">'+esc(r.label||personName(r.person_a_id)+' ↔ '+personName(r.person_b_id))+'</option>'
    ).join('');
    $('relation').value=state.relationId;
  }

  function render(){
    const d=state.data||{}, s=d.summary||{};
    $('m-relations').textContent=s.relations??0;
    $('m-events').textContent=s.events??0;
    $('m-gates').textContent=s.gates??0;
    $('m-eod').textContent=s.eod_closes??0;

    const candidates=d.ingest_candidates||[];
    $('candidate-count').textContent=candidates.length+' PENDING';
    $('ingest-candidates').innerHTML=candidates.length?candidates.map(c=>{
      const p=c.payload||{};
      const replay=p.schema==='MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0';
      const role=replay?(p.replay_role||p.artifact_class||'Learning Thor replay'):(p.domain||'relational candidate');
      const date=replay?(p.event_date_from_path||'source date unavailable'):'';
      const binding=replay?(p.project_role_binding||{}):{};
      return '<div class="rel-item"><strong>'+esc(c.source_project||'Ingest')+' · '+esc(role)+'</strong>'+
        '<span>'+esc(c.relative_path||c.artifact_id)+'</span>'+
        '<small>'+esc(c.confidence)+' confidence · '+esc(date)+(replay?' · project '+(binding.bound?'bound':'not yet bound'):'')+'</small>'+
        '<small class="mono">'+esc(c.candidate_id)+' · '+esc(c.artifact_id)+'</small>'+
        '<div class="actions"><button class="btn primary" data-candidate-approve="'+esc(c.candidate_id)+'">Approve</button><button class="btn" data-candidate-reject="'+esc(c.candidate_id)+'">Reject</button></div></div>';
    }).join(''):'<div class="notice">No pending relational ingest candidates.</div>';
    document.querySelectorAll('[data-candidate-approve]').forEach(b=>b.onclick=()=>reviewCandidate(b.dataset.candidateApprove,'approve'));
    document.querySelectorAll('[data-candidate-reject]').forEach(b=>b.onclick=()=>reviewCandidate(b.dataset.candidateReject,'reject'));

    $('events').innerHTML=(d.events||[]).length?(d.events||[]).map(e=>
      '<div class="rel-item"><strong>'+esc(e.event_time)+' · '+esc(e.modality)+'</strong><span>'+esc(e.summary||'No summary')+'</span><small>'+esc(e.source_tier)+' · '+esc(e.channel||'no channel')+' · available '+esc(e.available_to_engine_at)+'</small><small class="mono">'+esc(e.source_kind)+' · '+esc(e.source_ref)+' · '+esc(e.evidence_unit_id)+'</small></div>'
    ).join(''):'<div class="notice">No relational evidence events in this scope.</div>';

    $('gates').innerHTML=(d.active_gates||[]).length?(d.active_gates||[]).map(g=>
      '<div class="rel-item '+esc(g.state)+'"><strong>'+esc(g.gate_key)+' · '+esc(g.state)+'</strong><span>'+esc(g.note||'No note')+'</span><small>'+esc(g.gate_type)+' · '+esc(g.direction)+' · consent required '+(g.consent_required?'yes':'no')+' · v'+esc(g.version)+'</small></div>'
    ).join(''):'<div class="notice">No active gates in this scope.</div>';

    $('process-states').innerHTML=(d.process_states||[]).length?(d.process_states||[]).map(p=>
      '<div class="rel-item"><strong>'+esc(p.state_key)+' · '+esc(p.state_value)+'</strong><span>'+esc(p.note||'')+'</span><small>'+esc(p.observability)+' · confidence '+esc(p.confidence)+' · v'+esc(p.version)+'</small></div>'
    ).join(''):'<div class="notice">No active process-state classifications in this scope.</div>';

    $('formal-states').innerHTML=(d.formal_states||[]).length?(d.formal_states||[]).map(f=>
      '<div class="rel-item"><strong>'+esc(f.domain)+' · '+esc(f.state_kind)+' · '+esc(f.state_value)+'</strong><span>'+esc(f.subject_scope)+'</span><small>'+esc(f.evidence_status)+' · confidence '+esc(f.confidence)+' · v'+esc(f.version)+'</small></div>'
    ).join(''):'<div class="notice">No formal/enactment state recorded in this scope.</div>';

    $('cutovers').innerHTML=(d.measurement_cutovers||[]).length?(d.measurement_cutovers||[]).map(x=>
      '<div class="rel-item"><strong>'+esc(x.from_architecture)+' → '+esc(x.to_architecture)+'</strong><span>'+esc(x.reason||'')+'</span><small>effective '+esc(x.effective_at)+' · source horizon '+esc(x.source_horizon)+' · frozen history rewritten '+(x.historical_snapshots_rewritten?'yes':'no')+'</small></div>'
    ).join(''):'<div class="notice">No measurement-architecture cutovers recorded in this scope.</div>';

    $('snapshots').innerHTML=(d.snapshots||[]).length?(d.snapshots||[]).map(x=>
      '<div class="rel-item"><strong>'+esc(x.snapshot_kind)+' · '+esc(x.as_of_time)+'</strong><span>'+esc(x.note||'')+'</span><small>'+esc(x.snapshot_id)+' · '+(x.immutable?'immutable':'mutable working snapshot')+'</small></div>'
    ).join(''):'<div class="notice">No state snapshots yet.</div>';

    $('forecasts').innerHTML=(d.forecasts||[]).length?(d.forecasts||[]).map(f=>
      '<div class="rel-item"><strong>'+esc(f.status)+' · cutoff '+esc(f.evidence_cutoff)+'</strong><span class="mono">'+esc(JSON.stringify(f.claims||{}))+'</span><small>confidence '+esc(f.confidence)+' · error '+esc(f.error_score??'unresolved')+' · frozen '+(f.frozen?'yes':'no')+'</small></div>'
    ).join(''):'<div class="notice">No frozen forecasts yet.</div>';

    const coords=d.coordinate_schema||{};
    $('coordinates').innerHTML=Object.entries(coords).map(([key,v])=>
      '<div class="coord"><strong>'+esc(key)+' · '+esc(v.label)+'</strong><span>'+esc(v.scale)+'</span><small>'+esc((v.coordinates||[]).join(' · '))+'</small></div>'
    ).join('');
  }

  async function refresh(){
    setMode('LOADING','warn'); $('message').textContent='Refreshing Relational Calibration Node…';
    try{
      const identity=await req('/api/identity/state'); state.people=identity.people||[]; renderPeople();
      const q=state.relationId?'?relation_id='+encodeURIComponent(state.relationId)+'&limit=200':'?limit=200';
      const data=await req('/api/relational/state'+q);
      if(!state.relationId) renderRelations(data);
      state.data=data; render();
      setMode('LIVE','good');
      $('message').textContent='RC7/V2.2 + MUAC R6 relational state live. Process, formal selection, enactment, consent, calibration, and evidence remain separately attributable.';
    }catch(e){setMode('ERROR','bad');$('message').textContent='Relational node unavailable: '+e.message}
  }

  async function reviewCandidate(candidateId,action){
    if(!candidateId)return;
    if(action==='approve'&&!window.confirm('Approve this relational ingest candidate? Learning Thor replay approval may create immutable evidence in the bound relation, but will not install wall/calibration values.'))return;
    try{
      const x=await post('/api/relational/ingest-candidates/'+encodeURIComponent(candidateId)+'/review',{
        action,
        note: action==='approve'?'Approved from Relational Calibration review':'Rejected from Relational Calibration review'
      });
      const c=x.candidate||{};
      const m=c.materialization||{};
      if(m.status){
        $('candidate-result').textContent='Candidate '+action+'d · materialization '+m.status+(m.event_id?' · event '+m.event_id:'')+(m.reason?' · '+m.reason:'');
      }else{
        $('candidate-result').textContent='Candidate '+action+'d.';
      }
      await refresh();
    }catch(e){$('candidate-result').textContent='Candidate review failed: '+e.message}
  }

  async function addRelation(){
    const a=$('person-a').value,b=$('person-b').value;
    if(!a||!b||a===b){$('relation-result').textContent='Choose two different canonical people.';return}
    try{
      const x=await post('/api/relational/relations',{person_a_id:a,person_b_id:b,label:$('relation-label').value.trim(),model_epoch:'epoch-1'});
      state.relationId=x.relation.relation_id;
      $('relation-result').textContent='Relation ready · '+x.relation.relation_id;
      await refresh();
    }catch(e){$('relation-result').textContent='Relation creation failed: '+e.message}
  }

  async function addGate(){
    if(!state.relationId){$('gate-result').textContent='Choose a relation first.';return}
    const key=$('gate-key').value.trim();
    if(!key){$('gate-result').textContent='Gate key is required.';return}
    try{
      const x=await post('/api/relational/gates',{
        relation_id:state.relationId,gate_key:key,direction:$('gate-direction').value.trim()||'mutual',
        gate_type:$('gate-type').value,state:$('gate-state').value,
        consent_required:true,confidence:Number($('gate-confidence').value||1),note:$('gate-note').value.trim()
      });
      $('gate-result').textContent='Gate versioned · '+x.gate.gate_id+' · v'+x.gate.version;
      await refresh();
    }catch(e){$('gate-result').textContent='Gate update failed: '+e.message}
  }

  $('refresh').onclick=refresh;
  $('relation').onchange=e=>{state.relationId=e.target.value;refresh()};
  $('relation-add').onclick=addRelation;
  $('gate-add').onclick=addGate;
  refresh();
})();