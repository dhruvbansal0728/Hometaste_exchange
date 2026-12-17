import React,{useState,useEffect,useRef} from 'react'
import { createRoot } from 'react-dom/client'
import { Account,api,Item,Action } from './api'
import { Logo, Icon } from './Art'
import { Student } from './Student'
import { Merchant } from './Merchant'
import './style.css'

const tabs:Record<string,string[]>={
  student:['Discover','My orders','Interests'],
  source:['Permissions','Recipes','Royalties'],
  host:['Production','Capacity','Cost quotes'],
  ops:['Launches','Economics','Reconciliation','Audit log']
}
const roles:Record<string,string>={student:'Student',host:'Host kitchen',source:'Source owner',ops:'Operations'}
function App(){
 const [users,setUsers]=useState<Account[]>([])
 const [current,setCurrent]=useState(localStorage.user||'')
 const user=users.find(u=>u.id===current)||users[0]
 const [tab,go]=useState('')
 const [data,setData]=useState<Item>()
 const [error,setError]=useState('')
 const [toast,notify]=useState('')
 const request=useRef(0)
 const busy=useRef(false)
 const [pending,setPending]=useState(false)
 useEffect(()=>{api('','accounts').then(setUsers).catch(e=>setError(e.message))},[])
 useEffect(()=>{const t=setTimeout(()=>notify(''),3400);return ()=>clearTimeout(t)},[toast])
 async function reload(){
   if(!user)return
   const n=++request.current
   const next=await api(user.id,'workspace')
   if(request.current===n)setData(next)
 }
 useEffect(()=>{
   if(!user)return
   const refresh=()=>reload().catch(e=>setError(e.message))
   refresh()
   const interval=setInterval(()=>{if(!busy.current&&!document.hidden)refresh()},5000)
   return ()=>{clearInterval(interval);request.current++}
 },[user?.id])
 const act:Action=async(path,body,message)=>{
   if(busy.current)return
   busy.current=true
   setPending(true)
   setError('')
   try{
     const result=await api(user.id,path,body)
     if(body)await reload()
     if(message)notify(message)
     return result
   }catch(e:any){setError(e.message)}
   finally{busy.current=false;setPending(false)}
 }
 const page=tab||tabs[user?.role]?.[0]
 const props={data:data!,user,act,tab:page,go,error,clearError:()=>setError('')}
 return <>
   <header><div className="top wrap">
     <div className="brand"><Logo/><div>HomeTaste<span> Exchange</span></div></div>
     <nav>{tabs[user?.role]?.map((label,i)=><button key={label} aria-current={label===page?'page':undefined}
       onClick={()=>{go(label);setError('')}}>{user.role==='student'&&<Icon name={['bowl','bag','heart'][i]}/>}{label}</button>)}</nav>
     <div className="account"><span className="simulation"><Icon name="flask" size={15}/> SIMULATION</span>
       {user&&<label className="switch"><span className="avatar">{user.name.split(' ').map(x=>x[0]).join('')}</span>
       <span className="who"><b>{user.name}</b><small>{roles[user.role]}</small></span><Icon name="down" size={16}/>
       <select aria-label="Switch demo user" disabled={pending} value={user.id} onChange={e=>{
         setCurrent(localStorage.user=e.target.value);setData(undefined);go('');setError('');notify('')
       }}>{users.map(u=><option value={u.id} key={u.id}>{roles[u.role]} · {u.name}</option>)}</select></label>}
     </div>
   </div></header>
   <main className="wrap" key={user?.id} aria-busy={pending}>
     {error&&<button className="alert" role="alert" onClick={()=>setError('')}>{error} <Icon name="close"/></button>}
     {data&&user?(user.role==='student'?<Student {...props}/>:<Merchant {...props}/>):<p role="status">Loading your workspace…</p>}
   </main>
   {toast&&<div className="toast" role="status"><Icon name="check"/>{toast}</div>}
   <footer className="wrap">HomeTaste Exchange <span>All programme records are simulated. No real orders or payments.</span></footer>
 </>
}
createRoot(document.getElementById('root')!).render(<App/>)
