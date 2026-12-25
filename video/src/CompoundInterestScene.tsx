import React from 'react';
import {AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {SyncedReelProps} from './SyncedReel';

// This hand-directed scene is selected only for the verified example below.
// Never apply its numbers to a different script.
const progress=(n:number,a:number,b:number)=>interpolate(n,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
const ease=(n:number)=>progress(n,0,12);
const Money:React.FC<{x:number;y:number;scale?:number}> = ({x,y,scale=1})=><g transform={`translate(${x} ${y}) scale(${scale})`}><circle r="34" fill="#f9c85d" stroke="#b17b23" strokeWidth="5"/><text y="10" textAnchor="middle" fontSize="31" fontWeight="bold" fill="#795317">₹</text></g>;
const Person:React.FC<{x:number;y:number;frame:number}> = ({x,y,frame})=><g transform={`translate(${x} ${y+Math.sin(frame/12)*3})`} stroke="#243e4b" strokeLinecap="round" strokeLinejoin="round">
 <path d="M-27 114 L-33 185 M27 114 L33 185" strokeWidth="16"/><path d="M-40 25 Q0 3 40 25 L43 120 Q0 134 -43 120Z" fill="#42b4a7" strokeWidth="4"/>
 <path d={`M-37 44 L-69 ${70+Math.sin(frame/7)*13} M37 44 L71 ${48-Math.sin(frame/7)*17}`} stroke="#d89573" strokeWidth="14" fill="none"/>
 <circle cy="-18" r="42" fill="#f3c2a2" strokeWidth="4"/><path d="M-41 -22 Q-40 -70 0 -67 Q42 -64 41 -20 Q20 -40 1 -41 Q-18 -31 -41 -22" fill="#293f49" strokeWidth="3"/>
 <circle cx="-14" cy="-18" r="3" fill="#243e4b"/><circle cx="14" cy="-18" r="3" fill="#243e4b"/><path d="M-10 -1 Q0 8 10 -1" fill="none" strokeWidth="3"/>
</g>;
const Bank=()=> <g stroke="#31535d" strokeWidth="6" strokeLinejoin="round"><path d="M-125 -55 L0 -150 L125 -55Z" fill="#8bcaba"/><rect x="-110" y="-55" width="220" height="160" fill="#e0f3ed"/><path d="M-72 -30 V80 M0 -30 V80 M72 -30 V80 M-125 105 H125" strokeWidth="14"/><text x="0" y="-75" fontSize="25" stroke="none" fill="#2d625d" textAnchor="middle" fontWeight="bold">ACCOUNT</text></g>;
const Box:React.FC<{x:number;y:number;label:string;value:string;color?:string}> = ({x,y,label,value,color='#e4f3ed'})=><g transform={`translate(${x} ${y})`}><rect x="-125" y="-65" width="250" height="130" rx="22" fill={color} stroke="#739e92" strokeWidth="4"/><text textAnchor="middle" y="-17" fontSize="24" fill="#436b68" fontWeight="bold">{label}</text><text textAnchor="middle" y="35" fontSize="45" fill="#193f45" fontWeight="bold">{value}</text></g>;
const Arrow:React.FC<{x1:number;y1:number;x2:number;y2:number}> = ({x1,y1,x2,y2})=><g stroke="#d99449" strokeWidth="8" strokeLinecap="round"><path d={`M${x1} ${y1} L${x2} ${y2}`} fill="none"/><path d={`M${x2-16} ${y2-14} L${x2} ${y2} L${x2-16} ${y2+14}`} fill="none"/></g>;

export const CompoundInterestScene:React.FC<SyncedReelProps>=({audioSrc,beats,disclaimerText,subtitleCues})=>{
 const frame=useCurrentFrame();
 const active=beats.find(b=>frame>=b.startFrame&&frame<b.endFrame)||beats[beats.length-1];
 const key=active.sentenceId.split('_')[0];
 const groups=beats.filter(b=>b.sentenceId.split('_')[0]===key);
 const start=groups[0]?.startFrame||0,end=groups[groups.length-1]?.endFrame||start+1;
 const local=frame-start,duration=Math.max(1,end-start),p=progress(local,0,duration),enter=ease(local);
 const n=Math.max(1,Math.min(10,Number(key.slice(1))||1));
 const titles=['Start with savings','One year at 10%','First year: interest','The balance after year 1','Year 2 uses the full balance','Interest in year 2','Where the extra ₹10 comes from','How compounding works','An illustration','Results can vary'];
 const words=active.caption.split(/\s+/).filter(Boolean),f=(frame-active.startFrame)/Math.max(1,active.endFrame-active.startFrame);
 let w=active.wordTimings?.length===words.length?active.wordTimings.findIndex(t=>f<=t):Math.floor(f*words.length);
 if(w<0)w=words.length-1;
 const estimatedCaption=words.slice(Math.floor(w/5)*5,Math.floor(w/5)*5+5).join(' ');
 const caption=subtitleCues ? (subtitleCues.find(c=>frame>=c.startFrame&&frame<c.endFrame)?.text||'') : estimatedCaption;
 const backgrounds=['#fff7e9','#eff9f3','#eff7ff','#f6f5ff','#fff8ed','#edf9f4','#fff4ee','#eef7ff','#fff8eb','#f0f8f4'];
 return <AbsoluteFill style={{background:backgrounds[n-1],fontFamily:'Arial, sans-serif',overflow:'hidden'}}>
  <Audio src={staticFile(audioSrc)}/>
  <svg viewBox="0 0 720 1280" width="100%" height="100%">
   <circle cx="655" cy="80" r="150" fill="#fff" opacity=".55"/>
   <path d="M0 920 Q180 880 360 920 T720 900 V1280 H0Z" fill="#dcefe7"/>
   <g opacity={enter} transform={`translate(0 ${(1-enter)*25})`}>
   {n===1&&<><g transform="translate(475 640)"><Bank/></g><Person x={160} y={610} frame={frame}/><g transform={`translate(${260+Math.min(150,local*2)} ${575-Math.sin(Math.min(1,p*1.8)*Math.PI)*65})`}><Money x={0} y={0}/></g><text x="365" y="850" textAnchor="middle" fontSize="40" fontWeight="bold" fill="#215a51">₹1,000 deposited</text></>}
   {n===2&&<><g transform="translate(190 610)"><Bank/></g><g transform="translate(490 605)"><rect x="-116" y="-140" width="232" height="240" rx="24" fill="#fff" stroke="#7ba99a" strokeWidth="5"/><rect x="-116" y="-140" width="232" height="58" rx="18" fill="#e68b70"/><text textAnchor="middle" y="-101" fontSize="28" fill="white" fontWeight="bold">1 YEAR</text><text textAnchor="middle" y="16" fontSize="70" fill="#218b70" fontWeight="bold">10%</text></g><Arrow x1={325} y1={610} x2={360} y2={610}/><text x="365" y="850" textAnchor="middle" fontSize="27" fill="#486c6b">Assumed annual rate · no fees</text></>}
   {n===3&&<><Box x={215} y={555} label="START" value="₹1,000"/><g opacity={progress(p,.35,.5)}><text x="375" y="570" fontSize="62" fill="#cc8e3d">+</text><Box x={520} y={555} label="INTEREST" value="₹100" color="#fff0c9"/><g transform={`translate(360 ${750-Math.min(60,local*2)})`}><Money x={0} y={0}/></g><text x="360" y="845" textAnchor="middle" fontSize="30" fill="#3a6d66">10% of ₹1,000 = ₹100</text></g></>}
   {n===4&&<><g transform="translate(360 590)"><rect x="-200" y="-145" width="400" height="270" rx="30" fill="#fff" stroke="#87b5a7" strokeWidth="5"/><text textAnchor="middle" y="-75" fontSize="27" fontWeight="bold" fill="#58837b">END OF YEAR 1</text><text textAnchor="middle" y="20" fontSize="72" fontWeight="bold" fill="#18886e">₹1,100</text><path d="M-130 65 H130" stroke="#d6e9df" strokeWidth="6"/></g><Money x={255} y={770}/><Money x={360} y={770}/><Money x={465} y={770}/></>}
   {n===5&&<><text x="360" y="355" textAnchor="middle" fontSize="32" fill="#31565c" fontWeight="bold">YEAR 2 STARTS WITH</text><Box x={360} y={475} label="FULL BALANCE" value="₹1,100"/><path d="M360 550 V625 M360 625 H200 M360 625 H520" stroke="#7ca99a" strokeWidth="7" fill="none"/><Box x={205} y={735} label="ORIGINAL" value="₹1,000"/><Box x={515} y={735} label="YEAR 1 INTEREST" value="₹100" color="#fff0c9"/></>}
   {n===6&&<><Box x={200} y={545} label="START OF YEAR 2" value="₹1,100"/><g opacity={progress(p,.12,.25)}><text x="360" y="562" textAnchor="middle" fontSize="56" fill="#cd9143">+</text><Box x={520} y={545} label="INTEREST" value="₹110" color="#fff0c9"/></g><g opacity={progress(p,.55,.7)}><path d="M360 635 V690" stroke="#719c8f" strokeWidth="7"/><Box x={360} y={775} label="END OF YEAR 2" value="₹1,210" color="#dbf3e2"/></g></>}
   {n===7&&<><Box x={185} y={530} label="YEAR 1 INTEREST" value="₹100" color="#fff0c9"/><Arrow x1={320} y1={530} x2={387} y2={530}/><Box x={525} y={530} label="10% OF ₹100" value="₹10" color="#e0f4e8"/><text x="360" y="755" textAnchor="middle" fontSize="35" fontWeight="bold" fill="#376d65">Interest on interest</text><Money x={360} y={835} scale={.8}/></>}
   {n===8&&<><g transform="translate(360 620)"><path d="M-160 0 A160 160 0 1 1 155 40" stroke="#78bd9d" strokeWidth="18" fill="none"/><path d="M148 5 L157 48 118 30" fill="none" stroke="#78bd9d" strokeWidth="18"/><rect x="-90" y="-75" width="180" height="150" rx="24" fill="#fff" stroke="#76ab9b" strokeWidth="6"/><text textAnchor="middle" y="-12" fontSize="28" fill="#4e7168">SAVINGS</text><text textAnchor="middle" y="38" fontSize="41" fontWeight="bold" fill="#198b72">+ INTEREST</text></g><Person x={120} y={675} frame={frame}/></>}
   {n===9&&<><g transform="translate(360 600)"><path d="M0 -190 L180 125 H-180Z" fill="#ffe4a4" stroke="#c89742" strokeWidth="8"/><text textAnchor="middle" y="55" fontSize="150" fontWeight="bold" fill="#a76b28">!</text></g><text x="360" y="850" textAnchor="middle" fontSize="34" fontWeight="bold" fill="#795922">Returns are not guaranteed</text></>}
   {n===10&&<><g transform="translate(360 585)"><rect x="-210" y="-170" width="420" height="360" rx="30" fill="#fff" stroke="#a1c4b6" strokeWidth="5"/>{['Interest rate','Compounding frequency','Taxes and fees'].map((s,i)=><g key={s} opacity={progress(local,i*12,i*12+10)}><circle cx="-155" cy={-90+i*95} r="16" fill="#76bca1"/><path d={`M-163 ${-90+i*95} l6 7 12 -15`} stroke="#fff" strokeWidth="4" fill="none"/><text x="-115" y={-80+i*95} fontSize="31" fill="#355d59">{s}</text></g>)}</g></>}
   </g>
  </svg>
  <div style={{position:'absolute',top:'7%',left:'7%',color:'#197b6c',fontSize:26,fontWeight:800,letterSpacing:2}}>COMPOUND INTEREST · EXAMPLE</div>
  <div style={{position:'absolute',top:'11%',left:'7%',right:'7%',fontSize:61,lineHeight:1.08,fontWeight:800,color:'#233f4c'}}>{titles[n-1]}</div>
  {caption&&<div style={{position:'absolute',bottom:'20%',left:'7%',right:'7%',padding:'18px 24px',borderRadius:16,background:'#203849ef',color:'#fff',textAlign:'center',fontWeight:700,fontSize:42,lineHeight:1.2}}>{caption}</div>}
  <div style={{position:'absolute',bottom:'5%',left:'5%',right:'5%',textAlign:'center',fontSize:29,fontWeight:700,color:'#365c57',textShadow:'0 1px 2px #ffffff'}}>{disclaimerText||'Educational only, not investment advice'}</div>
 </AbsoluteFill>;
};
