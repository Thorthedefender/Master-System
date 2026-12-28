(() => {
  const $=id=>document.getElementById(id);
  const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={people:[],financial:null,personId:''};

  class FinancialRequestError extends Error {
    constructor(status){super("Financial request unavailable");this.status=status;}
  }
  async function req(url,options={}){
    const response=await fetch(url,{cache:'no-store',...options});
    let payload={};try{payload=await response.json()}catch(_){}
    if(!response.ok)throw new FinancialRequestError(response.status);
    return payload;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function setStatus(text,tone='good'){
    $('status-pill').textContent=text;
    $('status-pill').className=`pill ${tone}`;
  }
  function personName(id){
    const p=state.people.find(item=>item.person_id===id);
    return p?.display_name||id||'unassigned';
  }
  function validMinor(value,currency){
    return Number.isSafeInteger(value)&&typeof currency==='string'&&/^[A-Z]{3}$/.test(currency);
  }
  function minor(value,currency){
    if(!validMinor(value,currency))return'—';
    return `${esc(currency)} ${value.toLocaleString()} minor units`;
  }
  function amountClass(value,currency){
    if(!validMinor(value,currency)||value===0)return '';
    return value>0?'positive':'negative';
  }
  function sourceLine(item){
    return `${esc(item.source_kind||'unknown')} · ${esc(item.source_ref||'no source ref')}`;
  }

  function renderPeople(){
    const options=state.people.map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name||p.person_id)}</option>`).join('');
    $('person-filter').innerHTML='<option value="">All people</option>'+options;
    $('person-filter').value=state.personId;
    $('account-person').innerHTML='<option value="">Choose person…</option>'+options;
  }
  function balancePresentation(account){
    const status=account.latest_balance_status,bal=account.latest_balance;
    const reasons={
      held_observation_time:'Balance observation time unavailable; review required',
      held_conflicting_observation:'Conflicting observations; balance held for review',
      held_invalid_observation:'Invalid recorded balance; review required',
      held_observation_limit:'Balance history exceeds review limit'
    };
    if(Object.hasOwn(reasons,status))return {balance:null,message:reasons[status]};
    if(status!==undefined && status!=='recorded_observation' && status!=='not_observed')
      return {balance:null,message:'Balance observation unavailable'};
    if(status==='not_observed' && bal==null)return {balance:null,message:'No balance snapshot yet'};
    if(status===undefined && bal==null)return {balance:null,message:'No balance snapshot yet'};
    if(status==='not_observed'||!bal||bal.currency!==account.currency||!validMinor(bal.balance_minor,bal.currency))
      return {balance:null,message:'Recorded balance unavailable'};
    return {balance:bal,message:minor(bal.balance_minor,bal.currency)};
  }
  const displayCount=value=>Number.isSafeInteger(value)&&value>=0?value:'—';

  function renderObligationSummary(rows){
    const node=$('obligation-summary');
    if(!node)return;
    if(!Array.isArray(rows)||rows.length>200){
      node.textContent='Returned obligation summary unavailable.';return;
    }
    const text=value=>typeof value==='string'&&value.trim()===value&&value.length>0;
    const source=row=>row&&text(row.person_id)&&text(row.source_kind)&&text(row.source_ref)?
      JSON.stringify([row.person_id,row.source_kind,row.source_ref]):null;
    const counts=new Map();
    for(const row of rows){
      const key=source(row);if(key!==null)counts.set(key,(counts.get(key)||0)+1);
    }
    const date=value=>{
      if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith('0000'))return false;
      const parsed=new Date(value+'T00:00:00Z');
      return Number.isFinite(parsed.getTime())&&parsed.toISOString().slice(0,10)===value;
    };
    const totals=new Map();let held=0,known=0;
    for(const row of rows){
      const key=source(row);
      if(!row||row.status!=='active'||key===null||counts.get(key)!==1||
         !validMinor(row.amount_minor,row.currency)||row.amount_minor<0||!date(row.next_due_at)||
         !['bill','subscription','debt_payment','income'].includes(row.obligation_type)){
        held++;continue;
      }
      const sum=totals.get(row.currency)||{income:0n,expense:0n};
      if(row.obligation_type==='income')sum.income+=BigInt(row.amount_minor);
      else sum.expense+=BigInt(row.amount_minor);
      totals.set(row.currency,sum);known++;
    }
    const parts=[...totals.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([currency,sum])=>
        currency+' recorded income '+sum.income.toString()+'; expense '+sum.expense.toString()+' minor units');
    node.textContent=rows.length+' returned obligations: '+known+' known dated amounts, '+held+
      ' held. '+(parts.length?parts.join(' · ')+'. ':'No known dated amounts. ')+
      'Returned sample only, not a complete forecast. No recurring dates or payments inferred.';
  }

  function render(){
    const data=state.financial||{},summary=data.summary||{};
    $('m-accounts').textContent=displayCount(summary.accounts);
    $('m-transactions').textContent=displayCount(summary.transactions);
    $('m-obligations').textContent=displayCount(summary.active_obligations);
    $('m-balances').textContent=Array.isArray(data.accounts)?data.accounts.filter(a=>balancePresentation(a).balance!==null).length:'—';
    renderObligationSummary(data.obligations);

    $('accounts').innerHTML=(data.accounts||[]).length?(data.accounts||[]).map(a=>{
      const presentation=balancePresentation(a),bal=presentation.balance;
      return `<div class="fin-item"><strong>${esc(a.name)} · ${esc(a.account_type)}</strong><span>${esc(personName(a.person_id))} · ${esc(a.currency)} · ${esc(a.status)}</span><span class="fin-money">${presentation.message}</span>${bal?`<small class="source">${sourceLine(bal)} · observed ${esc(bal.observed_at)}</small>`:''}<small class="source">${esc(a.account_id)}</small></div>`;
    }).join(''):'<div class="notice">No financial accounts in this scope.</div>';

    $('obligations').innerHTML=(data.obligations||[]).length?(data.obligations||[]).map(o=>
      `<div class="fin-item"><strong>${esc(o.payee)} · ${esc(o.obligation_type)}</strong><span>${o.amount_minor===null||o.amount_minor===undefined?'amount varies':minor(o.amount_minor,o.currency)} · ${esc(o.cadence||'no cadence')}</span><small>next due ${esc(o.next_due_at||'unknown')} · ${esc(personName(o.person_id))}</small><small class="source">${sourceLine(o)}</small></div>`
    ).join(''):'<div class="notice">No active bills/subscriptions in this scope.</div>';

    $('transactions').innerHTML=(data.transactions||[]).length?(data.transactions||[]).map(t=>{
      const cls=amountClass(t.amount_minor,t.currency);
      return `<div class="fin-item"><strong>${esc(t.description)}</strong><span class="fin-money ${cls}">${minor(t.amount_minor,t.currency)}</span><span>${esc(t.transaction_type)} · ${esc(t.account_name)} · ${esc(t.occurred_at)}</span><small class="source">${sourceLine(t)} · confidence ${esc(t.confidence)}</small></div>`;
    }).join(''):'<div class="notice">No active transactions in this scope.</div>';

    $('txn-account').innerHTML=(data.accounts||[]).map(a=>
      `<option value="${esc(a.account_id)}" data-currency="${esc(a.currency)}">${esc(a.name)} · ${esc(personName(a.person_id))}</option>`
    ).join('');
    if(data.accounts?.length)$('txn-currency').value=data.accounts[0].currency||'USD';
  }

  const nonempty=value=>typeof value==='string'&&value.trim().length>0;
  function validRows(rows,key,limit){
    if(!Array.isArray(rows)||rows.length>limit)return false;
    const ids=new Set();
    for(const row of rows){
      if(!row||typeof row!=='object'||Array.isArray(row)||!nonempty(row[key])||ids.has(row[key]))return false;
      ids.add(row[key]);
    }
    return true;
  }
  function validateIdentity(identity){
    if(identity?.ok!==true||!validRows(identity.people,'person_id',10000))
      throw Error('Incomplete identity response');
  }
  function validateFinancial(data,personId){
    const summary=data?.summary;
    if(data?.ok!==true||data.person_id!==(personId||null)||!summary||
      !['accounts','transactions','active_obligations'].every(key=>displayCount(summary[key])!=='—')||
      !validRows(data.accounts,'account_id',200)||!validRows(data.transactions,'transaction_id',200)||
      !validRows(data.obligations,'obligation_id',200)||
      summary.accounts!==data.accounts.length||summary.active_obligations!==data.obligations.length||
      summary.transactions<data.transactions.length||
      [data.accounts,data.transactions,data.obligations].some(rows=>rows.some(row=>!nonempty(row.person_id)||(personId&&row.person_id!==personId))))
      throw Error('Incomplete or mismatched financial response');
    const accounts=new Map(data.accounts.map(a=>[a.account_id,a]));
    for(const account of data.accounts){
      if(account.latest_balance!=null &&
         (typeof account.latest_balance!=='object'||Array.isArray(account.latest_balance)||
          account.latest_balance.account_id!==account.account_id))
        throw Error('Mismatched balance source');
    }
    for(const txn of data.transactions){
      const account=accounts.get(txn.account_id);
      if(!nonempty(txn.account_id)||(account&&account.person_id!==txn.person_id))
        throw Error('Mismatched transaction scope');
    }
  }

  let refreshRevision=0;
  function clearScopedView(message){
    state.financial=null;
    for(const id of ['m-accounts','m-transactions','m-obligations','m-balances']) $(id).textContent='—';
    for(const id of ['accounts','obligations','transactions']) $(id).innerHTML='<div class="notice">'+esc(message)+'</div>';
    $('txn-account').innerHTML='';
    renderObligationSummary(null);
  }
  async function refresh(){
    const personId=state.personId;
    const revision=++refreshRevision;
    const current=()=>revision===refreshRevision && personId===state.personId;
    clearScopedView('Loading the selected financial scope…');
    setStatus('LOADING','warn');
    $('message').textContent='Refreshing Financial Node…';
    try{
      const identity=await req('/api/identity/state');
      if(!current())return;
      validateIdentity(identity);
      state.people=identity.people;
      renderPeople();
      const q=personId?`?person_id=${encodeURIComponent(personId)}&limit=200`:'?limit=200';
      const financial=await req('/api/financial/state'+q);
      if(!current())return;
      validateFinancial(financial,personId);
      state.financial=financial;
      render();
      setStatus('LIVE','good');
      $('message').textContent='Financial Node live. Recorded facts remain source-linked and no bank action is executed.';
    }catch(error){
      if(!current())return;
      clearScopedView('Selected financial scope unavailable.');
      state.people=[];renderPeople();
      const status=error instanceof FinancialRequestError?error.status:null;
      if(status===401){
        setStatus('SESSION REQUIRED','warn');
        $('message').textContent='Financial session unavailable. Sign in again, then refresh.';
      }else if(status===403){
        setStatus('ACCESS HELD','warn');
        $('message').textContent='Financial access unavailable for the selected scope. Review access, then refresh.';
      }else{
        setStatus('ERROR','bad');
        $('message').textContent='Financial Node unavailable. Refresh to retry.';
      }
    }
  }

  async function addAccount(){
    const person=$('account-person').value;
    const name=$('account-name').value.trim();
    if(!person||!name){$('account-result').textContent='Choose a person and enter an account name.';return}
    $('account-add').disabled=true;
    try{
      const result=await post('/api/financial/accounts',{
        person_id:person,
        name,
        account_type:$('account-type').value,
        currency:$('account-currency').value.trim().toUpperCase(),
        metadata:{entry_mode:'owner_manual'}
      });
      $('account-result').textContent=`Created ${result.account.name} · ${result.account.account_id}`;
      $('account-name').value='';
      await refresh();
    }catch(error){$('account-result').textContent='Account creation failed: '+error.message}
    finally{$('account-add').disabled=false}
  }

  async function addTransaction(){
    if($('txn-add').disabled)return;
    const account=$('txn-account').value;
    const description=$('txn-description').value.trim();
    const occurred=$('txn-date').value;
    const raw=$('txn-amount').value;
    const currency=$('txn-currency').value.trim().toUpperCase();
    const amount=typeof raw==='string'&&raw.trim()===raw&&/^[+-]?[0-9]+$/.test(raw)?Number(raw):NaN;
    if(!account||!description||!occurred||!validMinor(amount,currency)){
      $('txn-result').textContent='Account, description, date/time and an explicit safe integer minor-unit amount are required.';
      return;
    }
    const snapshot=state.financial;
    const selected=snapshot?.person_id===(state.personId||null)?
      snapshot.accounts?.find(a=>a.account_id===account):null;
    if(!selected||selected.status!=='active'||selected.currency!==currency||
       (state.personId&&selected.person_id!==state.personId)){
      $('txn-result').textContent='Selected active account or currency unavailable. Refresh before submitting.';
      return;
    }
    $('txn-add').disabled=true;
    try{
      const result=await post('/api/financial/transactions',{
        account_id:account,
        occurred_at:occurred,
        amount_minor:amount,
        currency,
        description,
        transaction_type:$('txn-type').value,
        source_kind:'manual',
        confidence:1.0,
        metadata:{entry_mode:'owner_manual'}
      });
      $('txn-result').textContent=`Recorded ${result.transaction.transaction_id}. No money movement was performed.`;
      $('txn-description').value='';$('txn-amount').value='';
      await refresh();
    }catch(error){$('txn-result').textContent='Transaction recording not confirmed. Refresh before retrying.'}
    finally{$('txn-add').disabled=false}
  }

  $('person-filter').onchange=event=>{state.personId=event.target.value;refresh()};
  $('txn-account').onchange=event=>{
    const option=event.target.selectedOptions?.[0];
    if(option?.dataset.currency)$('txn-currency').value=option.dataset.currency;
  };
  $('refresh').onclick=refresh;
  $('account-add').onclick=addAccount;
  $('txn-add').onclick=addTransaction;
  refresh();
})();
