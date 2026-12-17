import React,{useState,useEffect,useRef} from 'react'
import { Props,Item,Action,api,money,total,short,windowText,human,time } from './api'
import { Plate,Icon } from './Art'

function Filter({icon,label,options,value,set}:{icon:string,label:string,options:string[],value:string,set:(s:string)=>void}){
  return <label className="filter"><Icon name={icon}/>{value||label}<Icon name="down" size={15}/>
    <select aria-label={label} value={value} onChange={e=>set(e.target.value)}>
      <option value="">{label}</option>{options.map(o=><option key={o}>{o}</option>)}</select>
  </label>
}

function Compare({id,user,act,done}:{id:string,user:string,act:Action,done:()=>void}){
 const [probe,update]=useState<Item>()
 const [error,setError]=useState('')
 useEffect(()=>{api(user,'compare/'+id).then(update).catch(e=>setError(e.message))},[id])
 if(!probe)return <p>{error||'Checking local alternatives…'}</p>
 return <><h2>Which would you choose?</h2>
   <p>{probe.provider} · {probe.status}</p>
   {probe.options.map((o:Item)=><button className="option" key={o.key} onClick={async()=>{
      if(await act('choices',{id,option:o.key,token:probe.token},'Choice recorded'))done()
    }}><span className="avatar">{o.key}</span><span><b>{o.kind} · {o.origin}</b><br/>{o.name}<br/>{o.restaurant}</span>
      <strong>{o.price==null?'Price unknown':money(o.price)}</strong></button>)}
    <button className="secondary" onClick={async()=>{if(await act('choices',{id,option:'NONE',token:probe.token},'Choice recorded'))done()}}>None of these</button>
    <p>Research only. Alternative prices may exclude fees and taxes.</p>
 </>
}

function Sheet({x,user,act,close,go,step,hold,error}:{x:Item,user:string,act:Action,close:()=>void,go:(t:string)=>void,step:string,hold?:Item,error:string}){
 const dialog=useRef<HTMLDialogElement>(null)
 const [stage,setStage]=useState(step)
 const [bill,setBill]=useState<Item>(hold||x)
 const [outcome,setOutcome]=useState('SUCCESS')
 const [now,setNow]=useState(Date.now())
 useEffect(()=>{dialog.current?.showModal();const t=setInterval(()=>setNow(Date.now()),1000);return ()=>clearInterval(t)},[])
 const left=Math.max(0,Math.ceil((Date.parse(bill.expires)-now)/1000))
 async function next(){
   if(stage==='Details'){
     const q=await act('quotes',{id:x.id})
     if(q){setBill(q);setStage('Quote')}
   }else if(stage==='Quote'){
     const h=await act('reservations',{id:bill.id})
     if(h){setBill({...bill,...h});setStage('Payment')}
   }else{
     if(await act('orders',{id:bill.id,outcome})){close();go('My orders')}
   }
 }
 return <dialog ref={dialog} onCancel={close} aria-label={stage}>
   <div className="spread"><span className="simulation">SIMULATION · {stage}</span><button aria-label="Close" onClick={close}><Icon name="close"/></button></div>
   {stage==='Compare'?<Compare id={x.id} user={user} act={act} done={close}/>:<>
     <h2>{x.dish.name}</h2><p>{x.dish.description}</p>
     <p><b>Source</b> · {x.source}<br/><b>Prepared by</b> · {x.host}<br/>{x.dish.portion}<br/>Contains {x.dish.allergens}</p>
     <p>{x.catchment} · {x.occasion}<br/>{windowText(x)} IST</p>
     <div className="bill">{[['Food',bill.food],['Delivery fee',bill.fee],['Tax',bill.tax],['Total',total(bill)]].map(([label,n])=>
       <div className="spread" key={label}><span>{label}</span><b>{money(n)}</b></div>)}</div>
     <p>{stage==='Details'?x.remaining+' portions left':left? (stage==='Quote'?'Quote valid':'Portion reserved')+' for '+left+'s':'Expired. Close to request a new quote.'}</p>
     {stage==='Payment'&&<label>Simulated payment outcome<select value={outcome} onChange={e=>setOutcome(e.target.value)}>
       <option value="SUCCESS">Success</option><option value="FAILURE">Failure</option>
       <option value="DELAYED">Delayed success after expiry</option><option value="UNKNOWN">Unknown outcome</option>
     </select></label>}
     <p>Cancel for a full reversal until the kitchen acknowledges your order.</p>
     <button className="primary" disabled={stage!=='Details'&&!left} onClick={next}>
       {stage==='Details'?'Get quote':stage==='Quote'?'Reserve portion':'Simulate payment'} <Icon name="arrow"/></button>
     {stage==='Details'&&<button className="secondary" onClick={()=>setStage('Compare')}>Compare alternatives</button>}
   </>}
   {error&&<p role="alert">{error}</p>}
 </dialog>
}

function Orders({data,act}:Props){
 return <><h1>My orders</h1>{!data.orders.length&&<div className="panel">Your simulated orders will appear here after checkout.</div>}
 {data.orders.map((o:Item)=><section className="panel" key={o.id}>
   <div className="spread"><b>{short(o.id)} · {o.dish}</b><span className="tag">{human(o.status)} · {human(o.payment)}</span></div>
   <p>{o.host} · {windowText(o)} · {money(total(o))}</p>
   {o.refunds.map((r:Item)=><p key={r.id}>Refund recorded · {money(r.food+r.fee)}</p>)}
   {o.payment==='UNKNOWN'&&<p>Resolve unknown simulation {['SUCCESS','FAILURE'].map(outcome=>
     <button key={outcome} className="secondary" onClick={()=>act('resolve',{id:o.id,outcome})}>{human(outcome)}</button>)}</p>}
   {o.payment==='DELAYED'&&<p>Checking capacity again after expiry…</p>}
   {o.status==='PAID'&&<button className="secondary" onClick={()=>act('orders/'+o.id+'/cancel',{},'Order cancelled')}>Cancel order</button>}
   {o.status==='DELIVERED'&&(o.feedback.length?<p>Feedback saved · {Object.entries(o.feedback[0]).map(([k,v])=>human(k)+' '+v+'/5').join(' · ')}</p>:
    <form onSubmit={e=>{e.preventDefault();act('orders/'+o.id+'/feedback',Object.fromEntries([...new FormData(e.currentTarget)].map(([k,v])=>[k,Number(v)])),'Feedback saved')}}>
      <h3>Rate your meal</h3><div className="fields">{['taste','portion','value','packaging','fulfilment'].map(k=>
        <label key={k}>{human(k)}<select required name={k} defaultValue=""><option value="">Rate</option>{[1,2,3,4,5].map(n=><option key={n} value={n}>{n} / 5</option>)}</select></label>)}</div>
      <button className="primary">Send feedback</button></form>)}
   {o.tickets.map((r:Item)=><p key={r.id}>Support request · {r.message}</p>)}
   <details><summary>Request support</summary><form onSubmit={async e=>{e.preventDefault();const f=e.currentTarget
    if(await act('orders/'+o.id+'/support',{message:new FormData(f).get('message')},'Request sent to operations'))f.reset()}}>
    <label>How can we help?<input name="message" required maxLength={500}/></label><button className="primary">Submit request</button></form></details>
 </section>)}</>
}

export function Student(props:Props){
 const {user,tab,act,go,data}=props
 const [area,setArea]=useState(''),[meal,setMeal]=useState(''),[price,setPrice]=useState('')
 const [sheet,setSheet]=useState<Item>()
 const open=(item?:Item)=>{props.clearError();setSheet(item)}
 const launches:Item[]=data.launches
 const selected=launches.filter(x=>(!area||x.catchment===area)&&(!meal||x.occasion===meal)&&(!price||total(x)<=Number(price.slice(2))*100))
 const live=selected.filter(x=>x.status==='OPEN')
 const research=tab==='Interests'?launches.filter(x=>x.interested):selected.filter(x=>x.status==='RESEARCH')
 const distinct=(k:string)=>[...new Set<string>(launches.map(x=>x[k]))]
 if(tab==='My orders')return <Orders {...props}/>
 return <>
 {tab==='Discover'?<>
   <div className="heading spread"><h1>Campus menu<span>.</span></h1>
     <div className="filters">
       <Filter label="All areas" icon="pin" options={distinct('catchment')} value={area} set={setArea}/>
       <Filter label="All meals" icon="sun" options={distinct('occasion')} value={meal} set={setMeal}/>
       <Filter label="Price" icon="tune" options={['≤₹120','≤₹145','≤₹160']} value={price} set={setPrice}/>
     </div></div>
   {live.map(x=>{
     const hold=data.holds.find((h:Item)=>h.launch===x.id)
     return <article className={'hero '+x.dish.art} key={x.id}>
       <div className="art"><div className="cloth"/><Plate art={x.dish.art}/><span className="burst">✦</span><span className="burst second">✦</span>
        <span className="stamp"><Icon name="bowl" size={27}/><b>{x.remaining} left</b></span>
       </div>
       <div className="copy">
       <div className="line"><span className="live"><i/> Live now</span><span>{x.catchment} · {x.occasion}</span>{x.launch_kind==='LEARNING_PILOT'&&<b>Learning pilot</b>}</div>
       <h2>{x.dish.name}</h2>
       <div className="by">From <b>{x.source}</b> <Icon name="arrow" size={17}/> Prepared by <b>{x.host}</b></div>
       <p className="window"><Icon name="clock"/>{windowText(x)} · {x.dish.portion}</p>
       <div className="actions">
         <div className="price">{money(total(x))}<small>incl. fees & tax</small></div>
         <button className="primary" disabled={!hold&&!x.remaining} onClick={()=>open({x,step:hold?'Payment':'Details',hold})}>{hold?'Resume payment':x.remaining?'View dish':'Sold out'} <Icon name="arrow"/></button>
         <button className="link" onClick={()=>open({x,step:'Compare'})}><Icon name="compare"/>{x.choice?'Choice · '+x.choice:'Compare'}</button>
       </div></div>
     </article>
   })}
   {!selected.length&&<p>No dishes match these filters. <button className="secondary" onClick={()=>{setMeal('');setArea('');setPrice('')}}>Clear filters</button></p>}
   {research.length>0&&<div className="researchHead"><h2>In the works</h2><p>Help choose what comes next. Registering interest is free and non-binding.</p></div>}
 </>:<><h1>My interests</h1><p>{research.length?'You can withdraw at any time.':'No interests yet. Register for a research dish in Discover.'}</p></>}
 <div className="grid">{research.map((x,i)=><article className="card" key={x.id}>
   <div className={'thumb tone'+i%3}><Plate art={x.dish.art}/><span className="stage">Research stage</span></div>
   <section><div className="spread"><small>{x.catchment} · {x.occasion}</small><b>{money(total(x))}</b></div>
   <h3>{x.dish.name}</h3><p>From {x.source}</p>
   <button className="secondary" onClick={()=>act('interest',{id:x.id,active:!x.interested},x.interested?'Interest withdrawn':'Interest registered')}>
   <Icon name={x.interested?'check':'heart'}/>{x.interested?'Withdraw interest':'Register interest'}</button></section>
 </article>)}</div>
 {sheet&&<Sheet x={sheet.x} user={user.id} step={sheet.step} hold={sheet.hold} error={props.error} act={act} close={()=>open(undefined)} go={go}/>}
 </>
}
