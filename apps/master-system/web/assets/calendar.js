(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state = {people:[], calendar:null, personId:''};
  const pendingReviews = new Set();
  const pendingManual = new Set();
  const timelinePageSize=25, timelineStatuses=['all','confirmed','tentative','completed','cancelled','superseded'];
  let timelinePage=0, timelineFilter='all';

  class CalendarRequestError extends Error {
    constructor(status){super('Calendar request unavailable');this.status=status;}
  }
  async function req(url, options={}) {
    const response = await fetch(url, {cache:'no-store', ...options});
    let payload={}; try { payload=await response.json(); } catch(_){}
    if(!response.ok) throw new CalendarRequestError(response.status);
    return payload;
  }
  const post = (url, body) => req(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  function setMode(text,tone='good'){ $('mode').textContent=text; $('mode').className='pill '+tone; }
  function personName(id){ return state.people.find(x=>x.person_id===id)?.display_name || id || 'unassigned'; }
  function timeText(item){ const end=item.end_at ? ' → '+item.end_at : ''; return item.all_day ? item.start_at+' · all day' : (item.start_at||'—')+end; }

  function renderPeople(){
    const opts=state.people.map(p=>'<option value="'+esc(p.person_id)+'">'+esc(p.display_name||p.person_id)+'</option>').join('');
    $('person').innerHTML='<option value="">All people</option>'+opts;
    $('person').value=state.personId;
    $('calendar-person').innerHTML='<option value="">Choose person…</option>'+opts;
  }

  const nonempty=value=>typeof value==='string' && value.trim().length>0;
  const count=value=>Number.isSafeInteger(value) && value>=0;
  function validRows(rows,idKey){
    if(!Array.isArray(rows))return false;
    const seen=new Set();
    return rows.every(row=>{
      if(!row || typeof row!=='object' || Array.isArray(row) || !nonempty(row[idKey]) || seen.has(row[idKey]))return false;
      seen.add(row[idKey]);return true;
    });
  }
  function validatePeople(data){
    if(data?.ok!==true || !validRows(data.people,'person_id'))throw Error('Incomplete identity state');
  }
  function validateCalendar(data,personId){
    const summary=data?.summary;
    if(data?.ok!==true || data.person_id!==(personId||null) ||
        !summary || !['calendars','events','pending_candidates'].every(key=>count(summary[key])) ||
        !validRows(data.calendars,'calendar_id') || !validRows(data.events,'event_id') ||
        !validRows(data.candidates,'candidate_id') ||
        [data.calendars,data.events,data.candidates].some(rows=>rows.length>200) ||
        data.events.some(row=>!nonempty(row.status)) || data.candidates.some(row=>!nonempty(row.status)) ||
        summary.calendars!==data.calendars.length || summary.events<data.events.length ||
        summary.pending_candidates<data.candidates.filter(row=>row.status==='pending').length ||
        (!personId && data.events.length!==0) ||
        (personId && [data.calendars,data.events,data.candidates].some(rows=>rows.some(row=>row.person_id!==personId)))) {
      throw Error('Incomplete or mismatched calendar state');
    }
  }

  const LOCAL_CALENDAR_WRITES = ['create_calendar','create_event','register_candidate',
    'review_candidate','review_ingest_candidate','record_reminder','record_dependency'];
  const CALENDAR_READS = ['view_calendar_state','view_person_timeline'];
  const UNAVAILABLE_CALENDAR = ['external_calendar_sync','send_invitations','deliver_external_reminders'];
  function currentCapabilities(data){
    const inventory=data?.capability_inventory;
    if(inventory?.schema!=='MSC-CALENDAR-CAPABILITIES-1.0' ||
        inventory.grant_verified!==false || inventory.automatic_external_actions!==false ||
        !Array.isArray(inventory.operations) ||
        inventory.operations.length!==LOCAL_CALENDAR_WRITES.length+CALENDAR_READS.length+UNAVAILABLE_CALENDAR.length)return null;
    const rows=new Map();
    for(const row of inventory.operations){
      if(!row || rows.has(row.id))return null;
      const expected=LOCAL_CALENDAR_WRITES.includes(row.id)?['implemented','existing_owner_review_boundary']:
        CALENDAR_READS.includes(row.id)?['implemented','existing_read_boundary']:
        UNAVAILABLE_CALENDAR.includes(row.id)?['unavailable','none']:null;
      if(!expected || row.status!==expected[0] || row.authority!==expected[1])return null;
      rows.set(row.id,row);
    }
    return rows;
  }
  function canRequestCalendarWrite(id){
    return LOCAL_CALENDAR_WRITES.includes(id) && currentCapabilities(state.calendar)?.get(id)?.status==='implemented';
  }
  function renderCapabilities(){
    const known=currentCapabilities(state.calendar);
    $('calendar-capabilities').textContent=known ?
      'Local: calendar and timeline views; owner-reviewed calendar creation, events, candidate review, reminder records and dependencies. Unavailable: external calendar sync, invitations and external reminder delivery.' :
      'Calendar capabilities unavailable or incompatible. Local calendar write requests are held.';
    $('calendar-add').disabled=!canRequestCalendarWrite('create_calendar')||pendingManual.has('calendar');
    $('event-add').disabled=!canRequestCalendarWrite('create_event')||pendingManual.has('event');
    for(const selector of ['[data-candidate-action]','[data-candidate-target]']){
      document.querySelectorAll(selector).forEach(b=>b.disabled=!canRequestCalendarWrite('review_candidate') || pendingReviews.has(b.dataset.id));
    }
  }

  function renderTimeline(){
    const data=state.calendar;
    const enabled=!!data && !!state.personId;
    $('timeline-filter').disabled=!enabled;
    $('timeline-filter').value=timelineFilter;
    if(!enabled){
      $('timeline-prev').disabled=true; $('timeline-next').disabled=true;
      $('timeline-page-note').textContent='Select a person to page returned timeline events.';
      if(data){
        $('events').innerHTML='<div class="notice">Select a person to view their calendar timeline; the all-people view contains totals only.</div>';
        $('m-upcoming').textContent='—';
      }
      return;
    }
    const rows=data.events, matching=timelineFilter==='all'?rows:rows.filter(e=>e.status===timelineFilter);
    const pages=Math.max(1,Math.ceil(matching.length/timelinePageSize));
    timelinePage=Math.min(Math.max(timelinePage,0),pages-1);
    const offset=timelinePage*timelinePageSize, shown=matching.slice(offset,offset+timelinePageSize);
    $('m-upcoming').textContent=shown.filter(x=>x.status==='confirmed'||x.status==='tentative').length;
    $('events').innerHTML=shown.length ? shown.map(e=>
      '<div class="cal-item"><strong>'+esc(e.title)+' · '+esc(e.event_kind)+'</strong><span class="cal-time">'+esc(timeText(e))+'</span><small>'+esc(e.location||'no location')+' · '+esc(e.status)+' · '+esc(personName(e.person_id))+'</small><small class="source">'+esc(e.source_kind)+' · '+esc(e.source_ref)+'</small></div>'
    ).join('') : '<div class="notice">'+(timelineFilter==='all'?'No events returned for this person.':'No matching events in the returned sample.')+'</div>';
    const total=data.summary.events;
    $('timeline-page-note').textContent='Showing '+(shown.length?offset+1:0)+'–'+(offset+shown.length)+' of '+matching.length+' matching; '+rows.length+' returned of '+total+' total. '+(total>rows.length?'Additional events not loaded.':'');
    $('timeline-prev').disabled=timelinePage===0;
    $('timeline-next').disabled=timelinePage>=pages-1;
  }

  function render(){
    const data=state.calendar, summary=data.summary;
    $('m-calendars').textContent=summary.calendars;
    $('m-events').textContent=summary.events;
    $('m-pending').textContent=summary.pending_candidates;


    $('candidates').innerHTML=(data.candidates||[]).length ? (data.candidates||[]).map(c=>{
      const eligible=(data.calendars||[]).filter(cal=>!c.person_id||cal.person_id===c.person_id);
      const choices=eligible.map(cal=>'<option value="'+esc(cal.calendar_id)+'">'+esc(cal.name)+' · '+esc(personName(cal.person_id))+'</option>').join('');
      const actions=c.status==='pending'
        ? '<label>Choose calendar for approval <select data-candidate-target data-id="'+esc(c.candidate_id)+'"><option value="">Choose calendar…</option>'+choices+'</select></label><div class="actions"><button class="btn primary" data-candidate-action="approved" data-id="'+esc(c.candidate_id)+'">Approve</button><button class="btn" data-candidate-action="rejected" data-id="'+esc(c.candidate_id)+'">Reject</button><button class="btn" data-candidate-action="outdated" data-id="'+esc(c.candidate_id)+'">Outdated</button></div>'
        : '';
      return '<div class="cal-item candidate '+esc(c.status)+'"><strong>'+esc(c.title)+' · '+esc(c.event_kind)+'</strong><span class="cal-time">'+esc(timeText(c))+'</span><small>'+esc(c.location||'no location')+' · confidence '+esc(c.confidence)+' · '+esc(c.status)+'</small><small class="source">'+esc(c.source_kind)+' · '+esc(c.source_ref)+'</small>'+actions+'</div>';
    }).join('') : '<div class="notice">No extracted calendar candidates in this scope.</div>';

    renderTimeline();

    $('event-calendar').innerHTML=(data.calendars||[]).map(c=>
      '<option value="'+esc(c.calendar_id)+'" data-person="'+esc(c.person_id)+'" data-timezone="'+esc(c.timezone)+'">'+esc(c.name)+' · '+esc(personName(c.person_id))+'</option>'
    ).join('');
    const first=$('event-calendar').selectedOptions?.[0];
    if(first?.dataset.timezone) $('event-timezone').value=first.dataset.timezone;
    document.querySelectorAll('[data-candidate-action]').forEach(b=>b.onclick=()=>reviewCandidate(b.dataset.id,b.dataset.candidateAction));
    renderCapabilities();
  }

  let refreshRevision=0;
  function clearCalendarView(message){
    state.calendar=null;
    timelinePage=0;timelineFilter='all';
    renderTimeline();
    for(const id of ['m-calendars','m-events','m-pending','m-upcoming']) $(id).textContent='—';
    $('candidates').innerHTML='<div class="notice">'+esc(message)+'</div>';
    $('events').innerHTML='<div class="notice">'+esc(message)+'</div>';
    $('event-calendar').innerHTML='';
    renderCapabilities();
  }

  async function refresh(){
    const personId=state.personId;
    const revision=++refreshRevision;
    const current=()=>revision===refreshRevision && personId===state.personId;
    clearCalendarView('Loading the selected calendar scope…');
    setMode('LOADING','warn'); $('message').textContent='Refreshing Calendar Node…';
    try {
      const identity=await req('/api/identity/state');
      if(!current()) return;
      validatePeople(identity);
      state.people=identity.people; renderPeople();
      const q=personId ? '?person_id='+encodeURIComponent(personId)+'&limit=200' : '?limit=200';
      const calendar=await req('/api/calendar/state'+q);
      if(!current()) return;
      validateCalendar(calendar,personId);
      state.calendar=calendar; render();
      setMode('LIVE','good');
      $('message').textContent='Calendar Node live. Extracted dates remain owner-review candidates until confirmed.';
    } catch(error) {
      if(!current()) return;
      clearCalendarView('Selected calendar scope unavailable.');
      state.people=[];renderPeople();
      const status=error instanceof CalendarRequestError ? error.status : null;
      if(status===401){
        setMode('SESSION REQUIRED','warn');
        $('message').textContent='Calendar session unavailable. Sign in again, then refresh.';
      } else if(status===403){
        setMode('ACCESS HELD','warn');
        $('message').textContent='Calendar access unavailable for the selected scope. Review access, then refresh.';
      } else {
        setMode('ERROR','bad');
        $('message').textContent='Calendar Node unavailable. Refresh to retry.';
      }
    }
  }

  function knownZone(value){
    if(typeof value!=='string'||!value||value.length>120||!/^[A-Za-z][-+A-Za-z0-9_]*(?:\/[-+A-Za-z0-9_]+)*$/.test(value))return false;
    try{new Intl.DateTimeFormat('en-US',{timeZone:value}).format(0);return true;}catch(_){return false;}
  }
  function validLocalDate(value,allDay){
    if(typeof value!=='string')return false;
    const match=/^(\d{4}-\d{2}-\d{2})(?:T([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d)(?:\.\d{1,6})?)?)?$/.exec(value);
    if(!match||match[0]!==value||match[1].startsWith('0000')||(allDay?!!match[2]:!match[2]))return false;
    const date=new Date(match[1]+'T00:00:00Z');
    return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===match[1];
  }
  function wallKey(value,allDay){
    if(allDay)return value;
    const [base,fraction='']=value.split('.');
    return (base.length===16?base+':00':base)+'.'+fraction.padEnd(6,'0');
  }
  function currentFormScope(){
    return state.calendar?.person_id===(state.personId||null);
  }
  function uncertainManual(id,message){
    clearCalendarView('Write outcome unavailable. Refresh before retrying.');
    setMode('ERROR','bad');$(id).textContent=message;
  }
  async function addCalendar(){
    if(pendingManual.has('calendar'))return;
    if(!canRequestCalendarWrite('create_calendar')||!currentFormScope()){ $('calendar-result').textContent='Calendar capability unavailable; no request sent.'; return; }
    const person=$('calendar-person').value, name=$('calendar-name').value.trim(), timezone=$('calendar-timezone').value.trim();
    if(!name||name.length>300||!knownZone(timezone)||!state.people.some(p=>p.person_id===person)||(state.personId&&person!==state.personId)){
      $('calendar-result').textContent='Choose a current person, calendar name and valid named timezone. No request sent.'; return;
    }
    const before=refreshRevision,scope=state.personId,current=()=>before===refreshRevision&&scope===state.personId;
    pendingManual.add('calendar');renderCapabilities();
    try {
      const x=await post('/api/calendar/calendars',{person_id:person,name,timezone,metadata:{entry_mode:'owner_manual'}});
      if(!current())return;
      if(x?.ok!==true||x.calendar?.person_id!==person||!nonempty(x.calendar?.calendar_id)||
         x.calendar?.name!==name||x.calendar?.timezone!==timezone){
        uncertainManual('calendar-result','Calendar creation not confirmed. Refresh before retrying.');return;
      }
      $('calendar-result').textContent='Created '+x.calendar.name+' · '+x.calendar.calendar_id;
      $('calendar-name').value=''; await refresh();
    } catch(error){if(current())uncertainManual('calendar-result','Calendar creation not confirmed. Refresh before retrying.');}
    finally{pendingManual.delete('calendar');renderCapabilities();}
  }

  async function addEvent(){
    if(pendingManual.has('event'))return;
    if(!canRequestCalendarWrite('create_event')||!currentFormScope()){ $('event-result').textContent='Calendar capability unavailable; no request sent.'; return; }
    const calendarId=$('event-calendar').value,option=$('event-calendar').selectedOptions?.[0];
    const chosen=(state.calendar.calendars||[]).find(c=>c.calendar_id===calendarId);
    const title=$('event-title').value.trim(),start=$('event-start').value,end=$('event-end').value||null;
    const timezone=$('event-timezone').value.trim(),allDay=$('event-all-day')?.checked===true;
    const kind=$('event-kind').value,location=$('event-location').value.trim()||null;
    if(!chosen||chosen.status!=='active'||chosen.person_id!==option?.dataset.person||
       (state.personId&&chosen.person_id!==state.personId)||!title||title.length>500||
       !['event','appointment','meeting','task','deadline','availability','travel','commitment'].includes(kind)||
       (location!==null&&location.length>1000)||!knownZone(timezone)||
       !validLocalDate(start,allDay)||(end!==null&&(!validLocalDate(end,allDay)||wallKey(end,allDay)<wallKey(start,allDay)||(allDay&&end===start)))){
      $('event-result').textContent='Choose a current active calendar, title, valid dates and named timezone. No request sent.'; return;
    }
    // The service checks timezone folds/gaps and actual instants; this form does not guess an offset.
    const before=refreshRevision,scope=state.personId,current=()=>before===refreshRevision&&scope===state.personId;
    pendingManual.add('event');renderCapabilities();
    try {
      const x=await post('/api/calendar/events',{
        calendar_id:calendarId, person_id:chosen.person_id, event_kind:kind, title,
        start_at:start, end_at:end, all_day:allDay, timezone,
        location, source_kind:'manual', metadata:{entry_mode:'owner_manual'}
      });
      if(!current())return;
      if(x?.ok!==true||x.event?.calendar_id!==calendarId||x.event?.person_id!==chosen.person_id||
          x.event?.status!=='confirmed'||!nonempty(x.event?.event_id)){
        uncertainManual('event-result','Event creation not confirmed. Refresh before retrying.');return;
      }
      $('event-result').textContent='Confirmed '+x.event.event_id+'. No external calendar action was performed.';
      $('event-title').value=''; $('event-location').value=''; await refresh();
    } catch(error){if(current())uncertainManual('event-result','Event creation not confirmed. Refresh before retrying.');}
    finally{pendingManual.delete('event');renderCapabilities();}
  }

  async function reviewCandidate(id,action){
    const candidate=(state.calendar?.candidates||[]).find(x=>x.candidate_id===id);
    if(!canRequestCalendarWrite('review_candidate') || candidate?.status!=='pending' ||
       !['approved','rejected','outdated'].includes(action) || pendingReviews.has(id)){
      return;
    }
    let body={action,note:''};
    if(action==='approved'){
      const select=Array.from(document.querySelectorAll('[data-candidate-target]')).find(x=>x.dataset.id===id);
      const chosen=(state.calendar?.calendars||[]).find(c=>c.calendar_id===select?.value && (!candidate.person_id||c.person_id===candidate.person_id));
      if(!chosen){ $('message').textContent='Choose a calendar for this candidate before approving. No request sent.'; return; }
      body={...body,calendar_id:chosen.calendar_id,person_id:chosen.person_id};
    }
    const before=refreshRevision, scope=state.personId;
    const current=()=>before===refreshRevision && scope===state.personId;
    pendingReviews.add(id);
    renderCapabilities();
    $('message').textContent='Submitting the selected candidate review…';
    try {
      const response=await post('/api/calendar/candidates/'+encodeURIComponent(id)+'/review',body);
      if(!current()) return;
      if(response?.ok!==true||response.candidate?.candidate_id!==id||response.candidate?.status!==action){
        clearCalendarView('Review outcome not confirmed. Refresh before retrying.');
        setMode('ERROR','bad');
        $('message').textContent='Review outcome not confirmed. Refresh before retrying.';
        return;
      }
      const refreshing=refresh();
      const expected=refreshRevision;
      await refreshing;
      if(expected===refreshRevision && scope===state.personId){
        $('message').textContent=state.calendar ? 'Calendar candidate '+action+'.' : 'Calendar candidate '+action+'; refreshed state unavailable.';
      }
    } catch(error){ if(current()){
      clearCalendarView('Review outcome unavailable. Refresh before retrying.');setMode('ERROR','bad');
      $('message').textContent='Candidate review not confirmed. Refresh before retrying.';
    } }
    finally { pendingReviews.delete(id);renderCapabilities(); }
  }

  $('refresh').onclick=refresh;
  $('timeline-prev').onclick=()=>{if(state.calendar && state.personId){timelinePage--;renderTimeline();}};
  $('timeline-next').onclick=()=>{if(state.calendar && state.personId){timelinePage++;renderTimeline();}};
  $('timeline-filter').onchange=e=>{if(state.calendar && state.personId && timelineStatuses.includes(e.target.value)){timelineFilter=e.target.value;timelinePage=0;renderTimeline();}};
  $('person').onchange=e=>{state.personId=e.target.value;refresh();};
  $('calendar-add').onclick=addCalendar;
  $('event-add').onclick=addEvent;
  if($('event-all-day'))$('event-all-day').onchange=e=>{
    const allDay=e.target.checked===true;
    for(const id of ['event-start','event-end']){$(id).value='';$(id).type=allDay?'date':'datetime-local';}
    $('event-result').textContent=allDay?'Enter explicit start and optional exclusive end date.':'Enter local date/time in the selected named timezone.';
  };
  $('event-calendar').onchange=e=>{ const option=e.target.selectedOptions?.[0]; if(option?.dataset.timezone) $('event-timezone').value=option.dataset.timezone; };
  refresh();
})();
