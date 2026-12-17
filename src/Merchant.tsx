import React,{useState} from 'react'
import { Props,Action,Item,money,date,short,windowText,human } from './api'
import { Economics } from './Economics'

function Fields({values,save,label}:{values:Record<string,number|string>,save:(x:Item)=>void,label:string}){
 return <form onSubmit={e=>{e.preventDefault()
   const data=new FormData(e.currentTarget)
   save(Object.fromEntries(Object.keys(values).map(k=>[k,typeof values[k]==='string'?data.get(k):
     Math.round(Number(data.get(k))*(['days','capacity'].includes(k)?1:100))])))
 }}><div className="fields">{Object.entries(values).map(([k,v])=>{
   const raw=['days','capacity'].includes(k)
   return <label key={k}>{k==='royalty_bps'?'Royalty %':human(k)+(raw||typeof v==='string'?'':' ₹')}
     {typeof v==='string'?<input required name={k} defaultValue={v}/>:<input type="number" required name={k}
       defaultValue={raw?v:v/100} min={k==='days'?1:0} step={raw?1:.01} max={k==='royalty_bps'?100:undefined}/>}</label>
 })}</div><button className="primary">{label}</button></form>
}

function Statements({data,act,user}:Props){
 return <><h2>Royalty statements</h2><p>Earned on delivery. Approval ends the simulation.</p>
 {!data.statements.length&&<p>No fulfilled orders yet.</p>}
 {[...data.statements].reverse().map((s:Item)=><section className="panel" key={s.id}>
   <div className="spread"><h3>{short(s.id)} · {human(s.status)}</h3><strong>{money(s.total)}</strong></div>
   {s.entries.map((e:Item)=><div className="spread entry" key={e.id}>
    <span>{date(e.created)} · {short(e.order_id)} · {e.reason}</span><b>{money(e.amount)}</b></div>)}
   {user.role==='ops'&&s.status!=='APPROVED'&&<button className="secondary" onClick={()=>act('settle',{id:s.id,status:s.status==='DRAFT'?'RECONCILED':'APPROVED'},'Statement updated')}>
     {s.status==='DRAFT'?'Reconcile statement':'Approve statement'}</button>}
 </section>)}</>
}

function RefundForm({r,act}:{r:Item,act:Action}){
 const [event]=useState(()=>crypto.randomUUID())
 return <Fields values={{food:r.food-r.food_refunded,fee:0}} label="Record refund"
   save={body=>act('refunds',{...body,id:r.order_id,event},'Refund recorded')}/>
}

function Finance(props:Props){
 const {data,act}=props
 async function download(){
   const csv=await act('reconcile.csv')
   if(!csv)return
   const a=document.createElement('a')
   a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}))
   a.download='reconciliation.csv';a.click();URL.revokeObjectURL(a.href)
 }
 return <><div className="spread"><h2>Order balances</h2><button className="secondary" onClick={download}>Export CSV</button></div>
 {!data.reconciliation.length&&<p>No delivered orders to reconcile.</p>}
 {data.reconciliation.map((r:Item)=><section className="panel" key={r.order_id}>
   <div className="spread"><b>{short(r.order_id)} · Delivered</b><span className="tag">Difference {money(r.difference)}</span></div>
   <p>Expected royalty {money(r.expected)} · Recorded {money(r.recorded)} · Food refunded {money(r.food_refunded)} · Fees refunded {money(r.fee_refunded)}</p>
   {r.food+r.fee>r.food_refunded+r.fee_refunded&&<details><summary>Simulate refund</summary>
     <RefundForm r={r} act={act} key={r.food_refunded+'-'+r.fee_refunded}/>
     <p>Remaining fee eligible for refund · {money(r.fee-r.fee_refunded)}</p></details>}
 </section>)}
 <Statements {...props}/><h2>Support & feedback</h2>
 {!data.orders.some((o:Item)=>o.tickets.length||o.feedback.length)&&<p>No requests or ratings yet.</p>}
 {data.orders.map((o:Item)=><React.Fragment key={o.id}>
  {o.tickets.map((t:Item)=><p key={t.id}>{short(o.id)} · {t.message}</p>)}
  {o.feedback.map((f:Item)=><p key={o.id}>{short(o.id)} · {Object.entries(f).map(([k,v])=>human(k)+' '+v+'/5').join(' · ')}</p>)}
 </React.Fragment>)}</>
}

const next:Record<string,string>={PAID:'ACKNOWLEDGED',ACKNOWLEDGED:'READY',READY:'DELIVERED'}
function Document({id,act}:{id:string,act:Action}){
 const [doc,set]=useState('')
 return doc?<p>{doc}</p>:<button className="secondary" onClick={async()=>set((await act('recipes/'+id))?.document)}>View recipe</button>
}
function Host({tab,data,act}:Props){
 if(tab==='Production')return <>
 {!data.orders.length&&<p>No confirmed orders in your kitchen.</p>}
 {data.orders.map((o:Item)=><section className="panel" key={o.id}>
   <div className="spread"><h3>{short(o.id)} · {o.dish}</h3><span className="tag">{human(o.status)}</span></div>
   <p>{windowText(o)} · 1 portion</p>
   {next[o.status]&&<button className="primary" onClick={()=>act('production',{id:o.id,status:next[o.status]},'Production updated')}>
     {o.status==='PAID'?'Acknowledge':'Mark '+next[o.status].toLowerCase()}</button>}
 </section>)}
 <h2>Authorised recipes</h2>{data.launches.filter((x:Item)=>x.status==='OPEN').map((x:Item)=>
   <div className="panel" key={x.id}><b>{x.dish.name} · v{x.version}</b> <Document id={x.recipe} act={act}/></div>)}</>
 if(tab==='Capacity')return <>{data.slots.map((s:Item)=><section className="panel" key={s.id}>
   <h3>{windowText(s)}</h3><p>{s.used} held or committed · {s.capacity-s.used} available</p>
   <Fields values={{capacity:s.capacity}} label="Save capacity" save={body=>act('capacity',{id:s.id,...body},'Capacity updated')}/>
 </section>)}</>
 return <>{data.launches.map((x:Item)=>{
   const {ingredients,packaging,labour,wastage,setup}=x.cost
   return <section key={x.id} className="panel"><Title x={x}/>
   <p>Ingredients {money(ingredients)} · Packaging {money(packaging)} · Labour {money(labour)} · Wastage {money(wastage)} · Setup {money(setup)} · Expires {date(x.cost.expires)}</p>
   {editable(x)&&<details><summary>New cost quote</summary><Fields values={{ingredients,packaging,labour,wastage,setup,days:7}} label="Submit quote"
     save={body=>act('cost',{id:x.id,...body},'Cost quote saved')}/></details>}</section>
 })}</>
}

const editable=(x:Item)=>!['CLOSED','OPEN'].includes(x.status)
function Title({x}:{x:Item}){
 return <><div className="spread"><h3>{x.dish.name} · {x.occasion}</h3><span className="tag">{human(x.status)}</span></div>
 <p>{short(x.id)} · {x.catchment} · {windowText(x)} · {human(x.launch_kind)} · {money(x.food)} food</p></>
}
function Source({data,act,tab}:Props){
 const name=(id:string)=>data.launches.find((l:Item)=>l.dish.id===id)?.dish.name
 if(tab==='Recipes')return <>{data.recipes.map((r:Item)=><section key={r.id} className="panel">
   <div className="spread"><h3>{name(r.dish)} · v{r.version}</h3><span className="tag">{human(r.status)}</span></div>
   <p>{r.document}</p>{r.status==='PENDING'&&<div className="line">{['APPROVED','REJECTED'].map(status=>
    <button className="secondary" key={status} onClick={()=>act('decision',{id:r.id,status},'Decision recorded')}>{status==='APPROVED'?'Approve':'Reject'} version</button>)}</div>}
 </section>)}</>
 return <>{data.launches.map((x:Item)=>{
   const p=x.permission
   return <section className="panel" key={x.id}><Title x={x}/>
    <p>{x.host} · Recipe v{x.version} · {p?'Permission v'+p.version+' · '+p.scope+' · '+p.royalty_bps/100+'% · '+(Date.parse(p.ends)<Date.parse(data.server_time)?'Expired':human(p.status))+' through '+date(p.ends):'Missing permission'}</p>
    <div className="line">
    {x.status==='OPEN'&&<button className="secondary" onClick={()=>act('launch',{id:x.id,action:'PAUSED'},'Launch paused')}>Pause launch</button>}
    {p?.status==='ACTIVE'&&<button className="secondary" onClick={()=>act('suspend',{id:x.id},'All launches sharing this version paused')}>Suspend permission v{p.version} everywhere</button>}
    {editable(x)&&!x.used&&data.recipes.filter((r:Item)=>r.dish===x.dish.id&&r.id!==x.recipe&&r.status==='APPROVED').map((r:Item)=>
      <button className="secondary" key={r.id} onClick={()=>act('assign',{id:x.id,recipe:r.id},'Recipe linked')}>Use recipe v{r.version}</button>)}</div>
    {editable(x)&&<details><summary>Create permission version</summary>
    <Fields values={{scope:x.catchment,days:30,royalty_bps:p?.royalty_bps??500}} label="Grant permission"
      save={body=>act('permissions',{...body,id:x.id},'New version granted')}/></details>}
   </section>})}
   <h2>Permission history</h2>{data.permissions.map((p:Item)=><div key={p.id} className="entry">{name(p.dish)} · v{p.version} · {p.scope} · {date(p.starts)} – {date(p.ends)} · {p.royalty_bps/100}% · {human(p.status)}</div>)}</>
}

function LaunchCard({x,act}:{x:Item,act:Action}){
 const c=x.check
 const blocked=c.reasons.length>0
 return <section className="panel"><Title x={x}/>
   <p>Demand {c.demand} / {x.minimum} minimum · {c.capacity} portions available · Host contribution {money(c.host_contribution)}</p>
   {x.cost&&<p>Host setup {money(x.cost.setup)} · Variable cost {money(c.exposure)} · Quote expires {date(x.cost.expires)}</p>}
   {x.launch_kind==='LEARNING_PILOT'&&<>
    <p>Learning budget {x.approved?'approved':'unfunded'} · {money(x.budget)} cap · {money(c.held)} held · {money(c.committed)} committed · {money(c.exposure)} per new portion</p>
    {editable(x)&&<details><summary>Approve budget cap</summary><Fields values={{cap:x.budget||0}} label="Approve cap" save={v=>act('budget',{id:x.id,...v},'Cap approved')}/></details>}</>}
   {x.status!=='CLOSED'&&<>
   <p className={blocked?'blocked':'good'}>{blocked?'Blocked · '+c.reasons.map(human).join(' · '):x.status==='OPEN'?'Checks passed':'Ready to open'}</p>
   <div className="line"><button className="secondary" onClick={()=>act('evaluate',{id:x.id},'Launch checks refreshed')}>Evaluate</button>
   {['OPEN','PAUSED','CLOSED'].filter(a=>a==='CLOSED'||(a==='PAUSED')===(x.status==='OPEN')).map(a=>
      <button className={a==='OPEN'?'primary':'secondary'} disabled={blocked&&a==='OPEN'} key={a}
        onClick={()=>act('launch',{id:x.id,action:a},'Launch updated')}>{{OPEN:'Open',PAUSED:'Pause',CLOSED:'Close'}[a]} launch</button>)}</div></>}
 </section>
}

export function Merchant(props:Props){
 const {user,tab,data,act}=props
 return <><div className="heading spread"><h1>{tab}<span>.</span></h1><span className="tag">Simulated records</span></div>
 {user.role==='host'?<Host {...props}/>:tab==='Royalties'?<Statements {...props}/>:user.role==='source'?<Source {...props}/>:
 tab==='Economics'?<Economics user={user.id}/>:tab==='Reconciliation'?<Finance {...props}/>:tab==='Audit log'?<>
 {data.audit.map((r:Item)=><details key={r.id}><summary>{windowText({...r,starts:r.created,ends:r.created}).split(' –')[0]} · {r.entity} · {short(r.record_id)} · {r.change}</summary>
 <p>Actor {r.actor} · {r.origin}</p><pre>{JSON.stringify(r.details,null,2)}</pre></details>)}</>:<>
 {data.launches.map((x:Item)=><LaunchCard x={x} act={act} key={x.id}/>)}
 <h2>Comparison choices</h2>{data.choices.length?data.choices.map((c:Item)=><p key={c.id}>{short(c.launch)} · {c.option} · {c.origin}</p>):<p>No choices recorded yet.</p>}</>}
 </>
}
