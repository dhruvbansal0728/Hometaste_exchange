import React from 'react'

// Deterministic vector illustrations shared by the menu and order history.
function illustration(roll:boolean) {
  let seed=4182
  const rand=()=> (seed=seed*16807%2147483647)/2147483647
  const many=(n:number,fn:(i:number)=>string)=>Array.from({length:n},(_,i)=>fn(i)).join('')
  const circle=(x:number,y:number,r:number,c:string)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`
  const group=(x:number,y:number,a:number,s:number,inside:string)=>`<g transform="translate(${x} ${y}) rotate(${a}) scale(${s})">${inside}</g>`
  const scatter=(n:number,r:number,fn:(i:number)=>string)=>many(n,i=>{
    const a=rand()*Math.PI*2, d=Math.sqrt(rand())*r
    return group(Math.round(Math.cos(a)*d),Math.round(Math.sin(a)*d),Math.round(rand()*360),1,fn(i))
  })
  const leaf='<path fill="#296643" d="M0 0Q-3-23 37-19Q29 10 0 0"/><path fill="#619738" d="M0 0Q-3-23 37-19Z"/><path fill="none" stroke="#9bb847" stroke-width="1.5" d="M0 0L30-16M11-6L15-14M15-8L24-6"/>'
  const mint=many(5,i=>group(0,0,i*72,.78,leaf))
  const lemon=circle(0,0,33,'#6b4528')+circle(0,-3,32,'#faba18')+circle(0,-3,28,'#fff4c4')+
    many(9,i=>group(0,-3,i*40,1,'<path d="M4 0L24 0Q26 8 20 14Z" fill="#ffd943"/><path stroke="#fff3a5" stroke-width="2" d="M9 3l10 3"/>'))
  const rice=scatter(1120,151,()=>`<path d="M-7 1 Q-3 -5 8 0 Q2 5 -7 1" fill="${['#ffe68d','#fff7cd','#e37d19','#ef9120','#ffbf30','#fff2ac'][Math.floor(rand()*6)]}"/>`)
  const onion='<ellipse rx="37" ry="30" fill="none" stroke="#ae355c" stroke-width="8"/><ellipse rx="37" ry="30" fill="none" stroke="#ffb3bc" stroke-width="4"/>'
  const chicken='<path d="M-66 0L-90-1C-104 14-114-3-103-8C-110-27-90-26-89-13L-59-15" fill="#fff0c8" stroke="#883321" stroke-width="3"/>'+
    '<path d="M-77-17Q-63-23-47-20C-13-17-3-56 34-43C87-33 78 44 33 45C2 55-17 18-47 14Q-76 15-77-17" fill="#822813"/>'+
    '<path d="M-74-15C-30-6-8-53 29-43C58-38 68-10 56 8C30 48 11 29-21 10L-69 3Z" fill="#dc5119"/>'+
    '<path fill="#ff902e" d="M-62-11C-24-11-5-51 25-37Q-2-34-13-16L-30-10L-38-5Z"/>'+
    '<path d="M9-35q-15 23 10 47Q6-17 9-35M31-29Q17-5 41 15Q31-2 31-29" fill="#812511"/>'+
    group(19,-4,0,1,scatter(45,36,i=>circle(0,0,rand()*2.8,i%2?'#952613':'#f79227')))
  const egg='<ellipse cy="5" rx="30" ry="43" fill="#c77021"/><ellipse rx="30" ry="43" fill="#fff6d7"/>'+circle(0,7,20,'#ffb70b')+circle(2,10,15,'#ff9216')
  const paneer='<rect x="-20" y="-20" width="40" height="40" rx="6" fill="#b4360f"/><rect x="-18" y="-19" width="34" height="30" rx="6" fill="#ff922e"/><path fill="#ffe598" d="M-18-12L-9-18H15L6-10Z"/>'
  const wrap='<path d="M-121-44Q-104-70 76-64Q166-55 112 56L-114 51Z" fill="#ac5b1d"/>'+
    group(88,0,60,1,scatter(20,44,i=>i%2?leaf:paneer))+group(120,0,90,.8,onion)+
    '<path d="M-136-45Q-79-74 94-59Q47-15 93 62Q-15 77-124 48Q-149 22-136-45" fill="#ffc669" stroke="#aa5212" stroke-width="4"/>'+
    many(80,()=>group(-125+rand()*184,-44+rand()*91,rand()*180,rand(),'<ellipse rx="10" ry="5" fill="#ce7323"/>'))+
    '<path d="M-136-45Q-116-65-34-63L-32 59L-124 48Q-149 22-136-45" fill="#ffefc8"/><path stroke="#de5d29" stroke-width="6" d="M-53-62L-50 58M-67-61L-64 56"/>'
  const meal=roll?group(7,-57,-22,1,wrap)+group(11,64,-22,1,wrap)+group(-103,-92,-45,1,lemon)+group(-52,-115,0,.8,mint):
    circle(0,0,159,'#e78a19')+rice+scatter(48,143,()=>'<path d="M0 0Q5-16 21-6Q6-12 3 2" fill="#933718"/>')+
    group(43,-62,155,.97,chicken)+group(-33,40,31,1.08,chicken)+group(-91,-71,34,.86,egg)+group(100,24,21,.86,egg)+
    group(48,94,40,.98,onion)+group(73,78,15,.75,onion)+group(-80,82,20,.88,lemon)+
    scatter(28,139,()=>'<path fill="#397735" d="M0 0L2-7L8-3L14-7L9 3Z"/>')+
    group(-19,-13,122,1,mint)+group(77,-110,40,.83,mint)+group(-7,110,50,.7,mint)
  return circle(4,14,200,'#6d35252b')+circle(0,5,197,'#732e21')+circle(0,0,196,'#fff1cc')+
    circle(0,0,184,'#1e6660')+circle(0,0,177,'#154b4b')+
    many(64,i=>group(0,0,i*360/64,1,'<path d="M-5-179L0-172L5-179Z" fill="#fbd994"/>'))+
    circle(0,0,166,'#fff0c9')+meal
}
const meals=[illustration(false),illustration(true)]
export function Plate({art}:{art:string}){
  return <svg aria-hidden="true" className="plate" viewBox="-211 -210 422 430" dangerouslySetInnerHTML={{__html:meals[art==='roll'?1:0]}}/>
}

const paths:Record<string,string>={
  pin:'M19 10c0 5-7 12-7 12S5 15 5 10a7 7 0 1114 0M9.5 10a2.5 2.5 0 105 0 2.5 2.5 0 10-5 0',
  clock:'M21 12a9 9 0 11-18 0 9 9 0 0118 0M12 7v5l3 2',
  arrow:'M4 12h15m-6-6 6 6-6 6',down:'M6 9l6 6 6-6',close:'M5 5l14 14M5 19L19 5',
  heart:'M12 21S2 15 2 8a5.5 5.5 0 0110-3 5.5 5.5 0 0110 3c0 7-10 13-10 13Z',
  bag:'M5 7h14l2 14H3ZM9 9V6a3 3 0 016 0v3',
  bowl:'M2 11h20c0 12-20 12-20 0ZM9 21h6M7 7c-2-2 2-3 0-5m5 5c-2-2 2-3 0-5m5 5c-2-2 2-3 0-5',
  tune:'M3 7h10m4 0h4M3 17h4m4 0h10M13 5h4v4h-4zM7 15h4v4H7z',
  check:'M4 13l5 5L20 6',people:'M15 7a3 3 0 11-6 0 3 3 0 016 0M5 20a7 7 0 0114 0',
  compare:'M4 7h16l-4-4m4 14H4l4 4',sun:'M17 12a5 5 0 11-10 0 5 5 0 0110 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1m0-14-1 1M6 18l-1 1',
  flask:'M9 3h6m-5 0v6l-6 10q-1 2 2 2h12q3 0 2-2L14 9V3M8 14h8'
}
export function Icon({name,size=18}:{name:string,size?:number}){
 return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
export function Logo(){
 return <svg width="45" height="45" viewBox="0 0 48 48" aria-hidden="true"><rect width="48" height="48" fill="#e74c20" rx="15"/>
 <path fill="#fff8e7" d="M7 24h34q-2 15-17 15T7 24M10 21L24 9l14 12H27v-6h-6v6Z"/>
 <path fill="none" stroke="#e74c20" strokeWidth="2.6" strokeLinecap="round" d="M17 28q7 9 14 0"/></svg>
}
