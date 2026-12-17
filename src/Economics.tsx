import React, { useEffect, useState } from 'react'
import { api, money } from './api'

const labels:Record<string,string> = {price:'Food price', fees:'Customer fees',host:'Host cost',
  commission:'Commission',royalty:'Royalty',delivery:'Delivery',payment:'Payment',support:'Support & admin',
  share:'Incremental share',overhead:'Monthly overhead', setup:'One-time setup', volume:'Monthly orders'}

export function Economics({user}:{user:string}){
  const key = 'scenario-' + user
  const [values,setValues] = useState<Record<string,number>>(()=>JSON.parse(localStorage.getItem(key)||'{}'))
  const [result,setResult] = useState<any>()
  const [error,setError] = useState('')
  useEffect(()=>{
    let active=true
    api(user,'economics',values).then(r=>{
      if(active){setResult(r);setError('');localStorage.setItem(key,JSON.stringify(r.inputs))}
    }).catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[values,user])
  if(!result)return <p>{error||'Calculating…'}</p>
  return <section className="panel"><h2>Commercial scenario</h2>
    <p>Explore assumptions separately from launch approvals. All amounts in rupees.</p>
    <div className="fields">{Object.entries(labels).map(([name,label])=>{
      const percent = ['share','commission','royalty'].includes(name)
      const scale = name==='volume'?1:100
      return <label key={name}>{label} {percent?'%':scale===100?'₹':''}
        <input type="number" min={0} step={1/scale} max={percent?100:1000000}
          defaultValue={result.inputs[name]/scale}
          onChange={e=>setValues({...result.inputs,...values,[name]:Math.round(e.target.valueAsNumber*scale)})}/>
      </label>
    })}</div>
    {error?<p role="alert">{error}</p>:<div className="metrics">
      {Object.entries({Source:money(result.source),Host:money(result.host), 'Platform / order':money(result.platform),
        'Effective / order':money(result.effective),'Break-even orders':result.breakeven?.toLocaleString('en-IN')??'Unreachable',
        'Monthly result':money(result.monthly),'Setup payback':result.payback===null?'No payback':result.payback+' months'
      }).map(([label,value])=><div key={label}>{label}<strong>{value}</strong></div>)}</div>}
  </section>
}
