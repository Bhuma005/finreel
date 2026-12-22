import React from 'react';
import {AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame} from 'remotion';
import timing from './inflation_test_timing.json';

const clamp=(t:number,a:number,b:number)=>interpolate(t,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
const Person=({arm}:{arm:number})=><g>
  <ellipse cx="0" cy="210" rx="68" ry="13" fill="#1b3552" opacity=".15"/>
  <path d="M-27 132 L-35 205 M27 132 L35 205" stroke="#263e5a" strokeWidth="20" strokeLinecap="round"/>
  <path d="M-42 44 Q0 26 42 44 L48 138 Q0 152 -48 138Z" fill="#4475a9"/>
  <path d="M-39 61 L-62 105" stroke="#e9ac84" strokeWidth="14" strokeLinecap="round"/>
  <path d={`M39 60 L${65+arm*20} ${100-arm*26}`} stroke="#e9ac84" strokeWidth="14" strokeLinecap="round"/>
  <circle cy="0" r="42" fill="#e9ac84"/><path d="M-41 -5 Q-43 -48 0 -48 Q42 -45 41 -7 Q8 -27 -14 -17Z" fill="#253448"/>
  <circle cx="-14" cy="-2" r="3"/><circle cx="13" cy="-2" r="3"/><path d="M-10 14 Q0 21 12 13" stroke="#925746" strokeWidth="3" fill="none"/>
</g>;
const Basket=()=> <g><path d="M-45 0 H45 L34 47 H-34Z" fill="#d3934e" stroke="#945d32" strokeWidth="4"/><path d="M-34 14 H34 M-30 27 H30" stroke="#f6ce88" strokeWidth="4"/><circle cx="-22" cy="-5" r="17" fill="#ef7559"/><circle cx="6" cy="-11" r="18" fill="#f9c452"/><circle cx="27" cy="-4" r="15" fill="#e86851"/><path d="M4 -26 Q12 -38 20 -32" stroke="#5d9757" strokeWidth="5" fill="none"/></g>;
export const InflationAnimationTest:React.FC=()=>{
 const f=useCurrentFrame(), t=f/24, cues=timing.cues;
 const current=Math.max(0,cues.findIndex((c,i)=>t>=c.start && (i===cues.length-1||t<cues[i+1].start)));
 const c=cues[current], local=t-c.start, phase=clamp(local,0,Math.max(.25,c.end-c.start));
 const opacity=clamp(local,0,.28), bob=Math.sin(f/9)*3;
 const subtitle=timeCaption(t,c.start,c.end,c.text);
 return <AbsoluteFill style={{background:'#dff2ec',fontFamily:'Arial, sans-serif',overflow:'hidden'}}>
  <Audio src={staticFile('inflation_test_audio.wav')}/>
  <svg viewBox="0 0 540 960" width="540" height="960" style={{position:'absolute'}}>
   <rect width="540" height="960" fill="#dff2ec"/><circle cx="460" cy="185" r="75" fill="#fff5d9"/>
   <path d="M0 600 Q160 560 300 600 T540 590 V960 H0Z" fill="#a9d5bd"/>
   <g opacity={opacity}>
    <rect x="258" y="223" width="246" height="329" rx="10" fill="#f1dfbd"/>
    <path d="M242 223 H520 L499 281 H263Z" fill="#dd7359"/>
    <path d="M270 224 L265 278 M323 224 L320 278 M378 224 V278 M435 224 L439 278 M489 224 L498 278" stroke="#fff1d3" strokeWidth="14"/>
    <rect x="285" y="305" width="135" height="145" rx="8" fill="#9dd3dc" stroke="#fff9e8" strokeWidth="8"/>
    <rect x="435" y="314" width="50" height="238" fill="#b98969"/><text x="352" y="202" textAnchor="middle" fontSize="23" fill="#274960" fontWeight="bold">FRUIT SHOP</text>
    <g transform={`translate(${120+(current===0?phase*45:45)} ${423+bob})`}><Person arm={current===1?phase:0}/></g>
    <g transform="translate(349 413)"><Basket/></g>
    <g transform={`translate(${current===1?218+phase*110:240},${current===1?415-phase*20:378})`}><rect x="-48" y="-25" width="96" height="50" rx="8" fill="#71b79a" stroke="#3c866e" strokeWidth="4"/><text y="9" textAnchor="middle" fontSize="24" fontWeight="bold" fill="#fff">₹100</text></g>
    {current>=2 && <g transform={`translate(385 326) scale(${.8+.2*opacity})`}><rect x="-75" y="-67" width="150" height="100" rx="13" fill="#fff" stroke="#325975" strokeWidth="4"/><rect x="-75" y="-67" width="150" height="32" rx="12" fill="#e7795e"/><text textAnchor="middle" y="8" fontSize="29" fontWeight="bold" fill="#244259">{current===2?'1 YEAR':'+10%'}</text></g>}
    {current===3 && <g transform="translate(350 540)"><rect x="-112" y="-15" width="224" height="57" rx="18" fill="#253d5a"/><text y="23" textAnchor="middle" fontSize="30" fill="#ffe093" fontWeight="bold">₹100 → ₹110</text></g>}
   </g>
  </svg>
  <div style={{position:'absolute',top:46,left:34,right:34,fontSize:17,fontWeight:800,letterSpacing:3,color:'#37645b'}}>FINREEL · MONEY EXPLAINED</div>
  <div style={{position:'absolute',top:93,left:34,right:34,fontSize:38,lineHeight:1.08,fontWeight:900,color:'#183a51'}}>{current===0?'Why does ₹100 buy less?':current===1?'Today: ₹100':current===2?'One year later':'The new price'}</div>
  {subtitle && <div style={{position:'absolute',bottom:105,left:30,right:30,padding:'13px 17px',borderRadius:14,background:'#12283be8',color:'#fff',fontSize:25,lineHeight:1.25,fontWeight:700,textAlign:'center'}}>{subtitle}</div>}
  <div style={{position:'absolute',bottom:56,left:20,right:20,textAlign:'center',fontSize:15,color:'#2a514d'}}>Illustrative example · Educational only</div>
  <div style={{position:'absolute',bottom:28,left:30,right:30,height:5,background:'#739e91'}}><div style={{height:5,width:`${t/timing.duration*100}%`,background:'#df7558'}}/></div>
 </AbsoluteFill>;
};
function timeCaption(t:number,start:number,end:number,text:string){return t>=start && t<end?text:'';}
