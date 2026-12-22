import React from 'react';
import {AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {SyncedReelProps, VisualBeatProps} from './SyncedReel';

const clamp = (v:number,a:number,b:number) => interpolate(v,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
const Character:React.FC<{frame:number; concerned:boolean}> = ({frame,concerned}) => {
  const wave=Math.sin(frame/7)*12, blink=frame%91<4;
  return <g stroke="#25394a" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
    <path d="M-22 102 L-32 170 M22 102 L32 170" strokeWidth="15"/>
    <path d="M-31 20 Q0 6 31 20 L36 108 Q0 117 -36 108Z" fill="#48b8a9"/>
    <path d={`M-30 42 L-58 ${62+wave} M30 42 L60 ${45-wave}`} fill="none" stroke="#d89974" strokeWidth="13"/>
    <circle cy="-20" r="38" fill="#f4c3a4"/><path d="M-38 -23 Q-37 -67 0 -63 Q38 -62 38 -23 Q15 -44 0 -43 Q-20 -31 -38 -23" fill="#283e49"/>
    <ellipse cx="-12" cy="-20" rx="3" ry={blink?0.5:3} fill="#25394a"/><ellipse cx="12" cy="-20" rx="3" ry={blink?0.5:3} fill="#25394a"/>
    <path d={concerned?'M-9 1 Q0 -7 9 1':'M-10 -3 Q0 5 10 -3'} fill="none" strokeWidth="2"/>
  </g>;
};

function pickIllustration(beat:VisualBeatProps):'bank'|'shop'|'home'|'bill'|'jar' {
  const text=`${beat.header} ${beat.caption} ${JSON.stringify(beat.data || {})}`.toLowerCase();
  if (/bank|loan|borrow|credit|interest/.test(text)) return 'bank';
  if (/shop|price|cost|spend|buy|food|purchase/.test(text)) return 'shop';
  if (/house|home|rent|mortgage/.test(text)) return 'home';
  if (/bill|debt|expense|payment/.test(text)) return 'bill';
  return 'jar';
}

const Illustration:React.FC<{kind:ReturnType<typeof pickIllustration>;frame:number}> = ({kind,frame}) => {
 const p=clamp(frame,4,22), coinY=frame%55;
 return <g transform={`scale(${.85+.15*p})`} stroke="#304b59" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round">
  {kind==='bank'&&<><path d="M-100 -20 L0 -100 L100 -20Z" fill="#77bdaf"/><rect x="-90" y="-20" width="180" height="128" fill="#e5f4ed"/><path d="M-57 1 V85 M0 1 V85 M57 1 V85 M-102 108 H102" fill="none" strokeWidth="12"/><text y="-37" textAnchor="middle" fontSize="23" fontWeight="bold" stroke="none" fill="#264d50">BANK</text></>}
  {kind==='shop'&&<><rect x="-93" y="-55" width="186" height="160" fill="#fff2d9"/><path d="M-105 -55 H105 L88 -5 H-88Z" fill="#ed967b"/><path d="M-53 -53 V-8 M0 -53 V-8 M53 -53 V-8" stroke="#fff2d9" strokeWidth="12"/><rect x="-62" y="15" width="72" height="55" fill="#a8dedd"/><rect x="30" y="10" width="40" height="95" fill="#c49a75"/></>}
  {kind==='home'&&<><path d="M-110 -8 L0 -100 L110 -8" fill="#efaa7f"/><path d="M-78 -28 V105 H78 V-28 L0 -95Z" fill="#f9e5c8"/><rect x="-22" y="25" width="44" height="80" fill="#91c9bb"/><rect x="-62" y="5" width="28" height="30" fill="#a7dbe4"/></>}
  {kind==='bill'&&<><path d="M-75 -105 H75 V105 L50 90 25 105 0 90 -25 105 -50 90 -75 105Z" fill="#fff8e9"/><path d="M-44 -58 H44 M-44 -25 H44 M-44 8 H15" fill="none" stroke="#90aaa7"/><text x="0" y="65" fontSize="38" textAnchor="middle" fill="#df805f" stroke="none">₹</text></>}
  {kind==='jar'&&<><rect x="-73" y="-78" width="146" height="180" rx="27" fill="#ddf5f1"/><rect x="-58" y="-96" width="116" height="20" rx="5" fill="#628b87"/>{[0,1,2,3].map((i)=><circle key={i} cx={-31+(i%2)*62} cy={66-Math.floor(i/2)*49} r="21" fill="#f8c65d" stroke="#bd8d37"/>)}</>}
  <g opacity={p} transform={`translate(${150-coinY*2} ${-155+coinY*2.5})`}><circle r="21" fill="#f8c65d" stroke="#bd8d37"/><text y="7" textAnchor="middle" fontSize="20" stroke="none" fill="#765622">₹</text></g>
 </g>;
};

export const AnimatedExplainer:React.FC<SyncedReelProps> = ({audioSrc,beats,disclaimerText}) => {
 const frame=useCurrentFrame(),{width,height}=useVideoConfig();
 const index=Math.max(0,beats.findIndex(b=>frame>=b.startFrame&&frame<b.endFrame));
 const beat=beats[index]||beats[beats.length-1];
 if(!beat)return <AbsoluteFill/>;
 const local=Math.max(0,frame-beat.startFrame),duration=Math.max(1,beat.endFrame-beat.startFrame);
 const enter=clamp(local,0,9), words=beat.caption.split(/\s+/).filter(Boolean);
 const frac=Math.min(.999,local/duration);
 const current=beat.wordTimings?.length===words.length?beat.wordTimings.findIndex(v=>frac<=v):Math.floor(frac*words.length);
 const wordIndex=current<0?words.length-1:current;
 const caption=words.slice(Math.floor(wordIndex/6)*6,Math.floor(wordIndex/6)*6+6).join(' ');
 const kind=pickIllustration(beat), bg=['#f8f5ec','#eff8f4','#eef6fb','#fff5eb'][index%4];
 const title=(beat.header||'Money explained').slice(0,80);
 return <AbsoluteFill style={{background:bg,fontFamily:'Arial, sans-serif',overflow:'hidden'}}>
  <Audio src={staticFile(audioSrc)}/>
  <svg width="100%" height="100%" viewBox="0 0 720 1280" preserveAspectRatio="xMidYMid meet">
   <circle cx="650" cy="100" r="150" fill="#fff" opacity=".65"/><path d="M0 900 Q180 860 360 900 T720 885 V1280 H0Z" fill="#dcefe7"/>
   <g opacity={enter} transform={`translate(0 ${(1-enter)*30})`}>
    <g transform={`translate(${155+Math.min(30,local*.4)} ${600+Math.sin(frame/10)*3})`}><Character frame={frame} concerned={beat.beat==='problem'||beat.beat==='hook'}/></g>
    <g transform={`translate(470 ${615+Math.sin(frame/14)*3})`}><Illustration kind={kind} frame={local}/></g>
    {local>duration*.45&&<g opacity={clamp(local,duration*.45,duration*.45+8)}><path d="M255 580 Q310 510 365 580" fill="none" stroke="#d1a44f" strokeWidth="6" strokeDasharray="11 9"/><circle cx="310" cy="533" r="11" fill="#edbf55"/></g>}
   </g>
  </svg>
  <div style={{position:'absolute',top:'5%',left:'6%',right:'6%',color:'#197b6c',fontSize:Math.max(14,width*.025),fontWeight:800,letterSpacing:2}}>FINANCE EXPLAINED</div>
  <div style={{position:'absolute',top:'10%',left:'6%',right:'6%',fontSize:Math.min(width*.058,height*.045),lineHeight:1.12,fontWeight:800,color:'#253e4d'}}>{title}</div>
  {caption&&<div style={{position:'absolute',bottom:'9%',left:'6%',right:'6%',padding:'1.8% 3%',borderRadius:14,background:'#203849ed',color:'white',textAlign:'center',fontWeight:700,fontSize:Math.min(width*.043,height*.036),lineHeight:1.22}}>{caption}</div>}
  <div style={{position:'absolute',bottom:'3%',left:'5%',right:'5%',textAlign:'center',fontSize:Math.max(11,Math.min(width*.019,height*.018)),color:'#53716d'}}>{disclaimerText||'Educational only, not investment advice'}</div>
 </AbsoluteFill>;
};
