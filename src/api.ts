export const money=(n:number)=>n==null?'Unknown':(n<0?'−':'')+'₹'+(Math.abs(n)/100).toLocaleString('en-IN',{minimumFractionDigits:n%100?2:0})
export const total=(x:any)=>x.food+x.fee+x.tax
export const date=(s:string)=>new Date(s).toLocaleDateString('en-IN',{day:'numeric',month:'short',timeZone:'Asia/Kolkata'})
export const time=(s:string)=>new Date(s).toLocaleTimeString('en-IN',{hour:'numeric',minute:'2-digit',hour12:true,timeZone:'Asia/Kolkata'}).toUpperCase()
export const windowText=(x:any)=>date(x.starts)+' · '+time(x.starts)+' – '+time(x.ends)
export const short=(id:string)=>'#'+id.slice(0,6).toUpperCase()
export const human=(s:string)=>s.replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase())
export type Account={id:string,name:string,role:string}
export type Item=Record<string,any>
export type Action=(path:string,body?:Item,message?:string)=>Promise<any>
export type Props={data:Item,user:Account,act:Action,tab:string,go:(tab:string)=>void,error:string,clearError:()=>void}
const retries=new Map<string,string>()
export async function api(user:string,path:string,body?:Item){
  const payload=JSON.stringify(body)
  const request=user+path+payload
  const key=retries.get(request)??crypto.randomUUID()
  retries.set(request,key)
  const res=await fetch('/api/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Demo-User':user,'Idempotency-Key':key},body:payload})
  if(res.status<500)retries.delete(request)
  if(!res.ok){
    const raw=(await res.json().catch(()=>({}))).detail
    throw Error(Array.isArray(raw)?raw.map(x=>typeof x==='string'?human(x):x.loc.at(-1)+' '+x.msg).join(', '):human(raw||'Request failed'))
  }
  return path.endsWith('.csv')?res.text():res.json()
}
