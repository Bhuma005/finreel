import React from 'react';
import {AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {SyncedReelProps} from './SyncedReel';
import {planScene, type SceneKind, type ScenePlan} from './scenePlanner';

const clamp=(n:number,a:number,b:number)=>interpolate(n,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
const palettes=[['#f8f6ef','#dcefe7','#4baea0'],['#f1f8fb','#dbeaf1','#638fc3'],['#fff7ed','#f6e7d1','#df9473'],['#f6f3fb','#e9e2f3','#a787c0'],['#eff9f3','#dceee2','#73ad81']];

const Character:React.FC<{x:number;y:number;frame:number;variant?:number;mood?:boolean;scale?:number}>=({x,y,frame,variant=0,mood=false,scale=1})=>{
 const wave=Math.sin(frame/7)*11,blink=frame%97<4;
 const shirts=['#43b4a6','#e39173','#777eb7','#d5ad54'];
 return <g transform={`translate(${x} ${y+Math.sin(frame/12)*3}) scale(${scale})`} stroke="#2b414b" strokeLinecap="round" strokeLinejoin="round">
  <ellipse cy="180" rx="55" ry="9" fill="#53746b" opacity=".12" stroke="none"/>
  <path d={`M-21 100 L${-31+wave*.22} 164 M21 100 L${31-wave*.22} 164`} strokeWidth="15"/><path d="M-31 19 Q0 5 31 19 L35 108 Q0 118 -35 108Z" fill={shirts[variant%shirts.length]} strokeWidth="4"/>
  <path d="M-22 26 Q-9 19 0 21 V105 Q-15 104 -26 99Z" fill="#fff" opacity=".13" stroke="none"/>
  <path d={`M-30 39 Q-42 ${38+wave*.4} -59 ${65+wave} M30 39 Q45 ${35-wave*.4} 61 ${47-wave}`} fill="none" stroke="#d49370" strokeWidth="13"/>
  <g transform={`rotate(${Math.sin(frame/23)*3} 0 -20)`}>
   <circle cy="-20" r="38" fill={variant%2?'#dfa47f':'#f4c3a4'} strokeWidth="4"/>
   <path d={variant%2?'M-38 -23 Q-43 -70 0 -64 Q43 -61 38 -23 Q24 -42 -2 -38 Q-25 -47 -38 -23':'M-38 -23 Q-38 -68 0 -63 Q38 -62 38 -23 Q15 -44 0 -43 Q-20 -31 -38 -23'} fill="#293f49" strokeWidth="3"/>
   <ellipse cx="-12" cy="-20" rx="3" ry={blink?.5:3} fill="#24394b"/><ellipse cx="12" cy="-20" rx="3" ry={blink?.5:3} fill="#24394b"/>
   {mood?<path d="M-9 1 Q0 -7 9 1" fill="none" strokeWidth="2"/>:frame%18<8?<ellipse cy="-1" rx="5" ry="3.8" fill="#713f37" stroke="none"/>:<path d="M-10 -4 Q0 5 10 -4" fill="none" strokeWidth="2"/>}
  </g>
 </g>;
};
const Coin:React.FC<{x:number;y:number;scale?:number;currency?:string}>=({x,y,scale=1,currency=''})=><g transform={`translate(${x} ${y}) scale(${scale})`}><circle cy="7" r="29" fill="#b67b26"/><circle r="29" fill="url(#coinGold)" stroke="#ae7b2d" strokeWidth="4"/>{currency?<text y="9" textAnchor="middle" fontSize="27" fontWeight="bold" fill="#805b21" stroke="none">{currency}</text>:<circle r="12" fill="none" stroke="#c49440" strokeWidth="3"/>}<path d="M-15 -19 Q-5 -27 5 -25" fill="none" stroke="#fff1ac" strokeWidth="4"/></g>;

const Prop:React.FC<{kind:SceneKind;frame:number;action:ScenePlan['action'];currency:string}>=({kind,frame,action,currency})=>{
 const move=clamp(frame,5,60),coinY=action==='add'?-165+move*110:action==='take'?-55-move*110:-140+Math.sin(frame/12)*8;
 return <g stroke="#34535b" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
 {kind==='bank'&&<><ellipse cx="15" cy="139" rx="145" ry="18" fill="#3e6a60" opacity=".13" stroke="none"/><path d="M106 -35 L130 -20 V126 L106 115Z" fill="#6faba0"/><path d="M-120 -35 L0 -135 L120 -35Z" fill="url(#bankRoof)"/><rect x="-106" y="-35" width="212" height="150" fill="url(#bankFront)"/><path d="M-68 -15 V90 M0 -15 V90 M68 -15 V90 M-120 115 H120" strokeWidth="11"/><path d="M-112 128 H128" stroke="#80b7a8" strokeWidth="7"/><text x="0" y="-58" textAnchor="middle" fill="#335e59" fontSize="23" stroke="none" fontWeight="bold">BANK</text></>}
 {kind==='savings'&&<><ellipse cy="132" rx="105" ry="15" fill="#4b7f70" opacity=".13" stroke="none"/><rect x="-84" y="-95" width="168" height="210" rx="28" fill="url(#jarGlass)"/><path d="M-58 -75 Q-70 -20 -58 55" stroke="#fff" strokeWidth="8" opacity=".7" fill="none"/><rect x="-68" y="-112" width="136" height="20" rx="5" fill="#73988c"/>{[-35,35].map(x=><Coin key={x} x={x} y={72} scale={.7} currency={currency}/>)}<Coin x={0} y={coinY} scale={.8} currency={currency}/></>}
 {kind==='budget'&&<><rect x="-105" y="-135" width="210" height="260" rx="20" fill="#fff"/><rect x="-65" y="-150" width="130" height="30" rx="8" fill="#84b8a6"/>{[-65,-5,55].map((y,i)=><g key={y}><rect x="-72" y={y} width="30" height="30" rx="5" fill={['#edc978','#8ccfb8','#a9bde2'][i]} stroke="none"/><path d={`M-20 ${y+15} H70`} stroke="#a7b9b3" strokeWidth="8"/></g>)}</>}
 {kind==='subscription'&&<><rect x="-95" y="-145" width="190" height="290" rx="28" fill="#3e6263"/><rect x="-80" y="-120" width="160" height="235" rx="15" fill="#edf8f2"/><circle cx="0" cy="130" r="7" fill="#9fbdb5"/><rect x="-55" y="-85" width="50" height="50" rx="12" fill="#f2c36b" stroke="none"/><rect x="12" y="-85" width="50" height="50" rx="12" fill="#8fc8b8" stroke="none"/><path d="M-50 10 H55 M-50 40 H30 M-50 70 H40" stroke="#a6c1b7" strokeWidth="7"/></>}
 {kind==='income'&&<><path d="M-125 -85 H125 V100 H-125Z" fill="#e9f5e7"/><path d="M-125 -85 L0 10 L125 -85" fill="none"/><rect x="-73" y="-115" width="146" height="82" rx="8" fill="#8dc69f"/><circle cy="-74" r="21" fill="#dff3df"/><Coin x={0} y={-145} scale={.75} currency={currency}/></>}
 {kind==='debt'&&<><path d="M-95 -135 H95 V120 L60 103 30 120 0 103 -30 120 -60 103 -95 120Z" fill="#fff8e8"/><path d="M-55 -80 H55 M-55 -40 H55 M-55 0 H18" fill="none" stroke="#adc4b9" strokeWidth="7"/><Coin x={40} y={65} scale={.85} currency={currency}/></>}
 {kind==='home'&&<><path d="M-125 -15 L0 -125 L125 -15" fill="#eda881"/><path d="M-90 -42 V120 H90 V-42 L0 -118Z" fill="#fff0dc"/><rect x="-25" y="35" width="50" height="85" fill="#85bca8"/><rect x="-70" y="-10" width="33" height="37" fill="#a8dbe2"/><rect x="37" y="-10" width="33" height="37" fill="#a8dbe2"/></>}
 {(kind==='shopping'||kind==='inflation')&&<><path d="M-110 -90 H-85 L-63 40 H75 L103 -48 H-70" fill="#fff"/><circle cx="-40" cy="92" r="20" fill="#547078"/><circle cx="70" cy="92" r="20" fill="#547078"/><rect x="-58" y="-90" width="45" height="42" rx="6" fill="#e9ae71"/><circle cx="38" cy="-72" r="25" fill="#e78069"/><path d="M40 -97 Q50 -115 62 -105" fill="none" stroke="#72a680" strokeWidth="6"/>{kind==='inflation'&&<><path d="M65 -140 H130 V-75 H65Z" fill="#ffe8a9"/><path d="M80 -115 H115 M80 -100 H105" stroke="#b58b48" strokeWidth="4"/></>}</>}
 {kind==='investment'&&<><rect x="-125" y="-70" width="250" height="185" rx="22" fill="#a6d9c3"/><path d="M-54 -70 V-108 Q-54 -128 -32 -128 H32 Q54 -128 54 -108 V-70" fill="none" strokeWidth="11"/><path d="M-125 5 Q0 65 125 5" fill="none"/><rect x="-20" y="15" width="40" height="30" rx="6" fill="#f3c770"/></>}
 {kind==='risk'&&<><path d="M0 -145 L120 -90 V0 Q110 90 0 145 Q-110 90 -120 0 V-90Z" fill="#ffe7aa"/><text x="0" y="65" textAnchor="middle" fontSize="150" fontWeight="bold" fill="#ad8039" stroke="none">!</text></>}
 {kind==='time'&&<><rect x="-118" y="-125" width="236" height="245" rx="22" fill="#fff"/><path d="M-118 -70 H118" stroke="#e39a80" strokeWidth="18"/><path d="M-66 -147 V-101 M66 -147 V-101" strokeWidth="12"/>{[-50,0,50].map(x=>[-20,35,90].map(y=><circle key={`${x}-${y}`} cx={x} cy={y} r="9" fill="#93baa8" stroke="none"/>))}</>}
 {kind==='discussion'&&<><rect x="-135" y="-110" width="270" height="185" rx="25" fill="#fff"/><path d="M-55 75 L-80 115 L-15 75" fill="#fff"/><text x="0" y="30" textAnchor="middle" fontSize="115" fill="#77aa9a" stroke="none">?</text></>}
 </g>;
};

/** Supporting objects stay symbolic and carry no invented numbers or labels. */
const Detail:React.FC<{kind:SceneKind;frame:number}>=({kind,frame})=>{
 const bob=Math.sin(frame/11)*4;
 return <g transform={`translate(0 ${bob})`} stroke="#698a83" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round">
  {(kind==='shopping'||kind==='inflation')&&<><path d="M-60 -70 H60 V70 H-60Z" fill="#fff8e8"/><path d="M-35 -35 H35 M-35 -5 H25 M-35 25 H15" fill="none"/><circle cx="55" cy="-65" r="8" fill="#e8b967"/></>}
  {(kind==='savings'||kind==='bank'||kind==='income')&&<><rect x="-75" y="-50" width="150" height="105" rx="18" fill="#a7d6b3"/><rect x="15" y="-8" width="60" height="42" rx="10" fill="#e9f2d7"/><circle cx="42" cy="13" r="5" fill="#8aae92"/></>}
  {(kind==='budget'||kind==='debt'||kind==='subscription')&&<><rect x="-75" y="-48" width="150" height="100" rx="14" fill="#a7c9d4"/><path d="M-75 -12 H75" strokeWidth="12"/><path d="M-48 25 H-12" strokeWidth="6"/></>}
  {kind==='investment'&&<><path d="M-60 -75 H45 L75 -45 V75 H-60Z" fill="#fff"/><path d="M45 -75 V-45 H75 M-35 -20 H45 M-35 10 H45 M-35 40 H15" fill="none"/></>}
  {kind==='home'&&<><circle cx="-24" cy="-12" r="27" fill="#f7ce75"/><circle cx="-24" cy="-12" r="8" fill="#fff5d5"/><path d="M-3 8 L55 66 M30 41 L45 26 M44 55 L59 40" fill="none" strokeWidth="12"/></>}
  {kind==='risk'&&<><path d="M-65 -60 H65 V65 H-65Z" fill="#fff8e4"/><path d="M-38 -30 H38 M-38 0 H38 M-38 30 H10" fill="none"/></>}
  {(kind==='time'||kind==='discussion')&&<><circle r="64" fill="#fff"/><path d="M0 -36 V0 L25 20" fill="none" strokeWidth="8"/></>}
 </g>;
};

const Backdrop:React.FC<{kind:SceneKind}> = ({kind}) => <g fill="none" stroke="#6c998e" strokeWidth="3" opacity=".17">
 {(kind==='bank'||kind==='savings'||kind==='income')&&<><rect x="50" y="120" width="135" height="180" rx="12"/><path d="M70 160 H165 M70 190 H165 M70 220 H140"/><circle cx="625" cy="135" r="50"/><path d="M605 135 H645 M625 115 V155"/></>}
 {(kind==='shopping'||kind==='inflation')&&<><path d="M35 170 H185 V300 H35Z M40 200 H180 M40 250 H180"/><rect x="55" y="215" width="27" height="35" rx="5"/><rect x="110" y="215" width="35" height="35" rx="5"/><path d="M575 135 H680 V260 H575Z M590 165 H665 M590 195 H650"/></>}
 {(kind==='budget'||kind==='debt'||kind==='investment'||kind==='subscription')&&<><rect x="38" y="120" width="150" height="170" rx="10"/><path d="M65 155 H160 M65 185 H160 M65 215 H135"/><path d="M565 230 H685 M590 110 V230 M660 110 V230"/></>}
 {(kind==='home'||kind==='risk'||kind==='time'||kind==='discussion')&&<><circle cx="120" cy="170" r="60"/><path d="M90 170 H150 M120 140 V200"/><path d="M565 120 H680 V265 H565Z M585 150 H660 M585 180 H650"/></>}
</g>;

function transition(frame:number,type:string|undefined,index:number):React.CSSProperties {
 const p=index===0?1:.3+.7*clamp(frame,0,9);
 if(type==='wipe'||type==='mask')return {opacity:p,clipPath:`inset(0 ${100*(1-p)}% 0 0)`};
 if(type==='zoom-through'||type==='iris')return {opacity:p,transform:`scale(${.90+.10*p})`};
 if(type==='push'||type==='flip')return {opacity:p,transform:`translateX(${(1-p)*55}px)`};
 return {opacity:p,transform:`translateY(${(1-p)*28}px)`};
}

export const AnimatedExplainer:React.FC<SyncedReelProps>=({audioSrc,beats,disclaimerText,seed=0,subtitleCues})=>{
 const frame=useCurrentFrame();
 let index=beats.findIndex(b=>frame>=b.startFrame&&frame<b.endFrame);
 if(index<0)index=frame<(beats[0]?.startFrame||0)?0:beats.length-1;
 const beat=beats[index];
 if(!beat)return <AbsoluteFill/>;
 // Split beats (s3_a, s3_b, ...) belong to the same spoken sentence.
 // Keep the visual scene until the sentence finishes; captions still follow each beat.
 const groupKey=(id:string)=>id.replace(/_[a-z]$/i,'');
 const keys=Array.from(new Set(beats.map(b=>groupKey(b.sentenceId))));
 const key=groupKey(beat.sentenceId),group=beats.filter(b=>groupKey(b.sentenceId)===key);
 const groupIndex=Math.max(0,keys.indexOf(key)),first=group[0];
 const local=Math.max(0,frame-first.startFrame),beatLocal=Math.max(0,frame-beat.startFrame);
 const duration=Math.max(1,beat.endFrame-beat.startFrame);
 const plan=planScene({...beat,caption:group.map(b=>b.caption).join(' ')},groupIndex,seed);
 const groupText=group.map(b=>b.caption).join(' ');
 const currency=/₹|\brupees?\b/i.test(groupText)?'₹':/\$|\bdollars?\b/i.test(groupText)?'$':'';
 const activeAmounts=planScene(beat,groupIndex,seed).amounts;
 const colors=palettes[plan.palette],words=beat.caption.split(/\s+/).filter(Boolean);
 const frac=Math.min(.999,beatLocal/duration);
 let current=beat.wordTimings?.length===words.length?beat.wordTimings.findIndex(v=>frac<=v):Math.floor(frac*words.length);
 if(current<0)current=words.length-1;
 const estimated=words.slice(Math.floor(current/5)*5,Math.floor(current/5)*5+5).join(' ');
 const caption=subtitleCues?(subtitleCues.find(c=>frame>=c.startFrame&&frame<c.endFrame)?.text||''):estimated;
 const reveal=clamp(local,5,20),layout=plan.layout;
 const solo=layout===0||layout===2,centre=layout===1,closeup=layout===3;
 const bg=colors[0],accent=colors[2];
 return <AbsoluteFill style={{background:bg,fontFamily:'Arial, sans-serif',overflow:'hidden'}}>
  <Audio src={staticFile(audioSrc)}/>
  <svg width="100%" height="100%" viewBox="0 0 720 1280" preserveAspectRatio="xMidYMid meet">
   <circle cx="635" cy="120" r="145" fill="#fff" opacity=".6"/>
   <path d={layout%2?'M0 910 Q180 858 360 908 T720 890 V1280 H0Z':'M0 910 Q220 945 400 895 T720 900 V1280 H0Z'} fill={colors[1]}/>
   <foreignObject x="0" y="230" width="720" height="690"><div style={{width:'100%',height:'100%',...transition(local,first.transitionIn,groupIndex)}}>
    <svg viewBox="0 0 720 690" width="100%" height="100%">
     <defs>
      <linearGradient id="coinGold" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#fff0a8"/><stop offset=".45" stopColor="#f7c75a"/><stop offset="1" stopColor="#d9922f"/></linearGradient>
      <linearGradient id="bankRoof" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#c8f0dc"/><stop offset="1" stopColor="#67ad9f"/></linearGradient>
      <linearGradient id="bankFront" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#ffffff"/><stop offset="1" stopColor="#b6dfd1"/></linearGradient>
      <linearGradient id="jarGlass" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#ffffff" stopOpacity=".9"/><stop offset=".55" stopColor="#c8f0e7" stopOpacity=".8"/><stop offset="1" stopColor="#8fcabb" stopOpacity=".8"/></linearGradient>
     </defs>
     <Backdrop kind={plan.kind}/>
     {solo&&<Character x={layout===0?155:560} y={370} frame={frame} variant={Math.abs(seed)%4} mood={plan.kind==='risk'||plan.kind==='debt'} scale={1.12}/>}
     {centre&&<><Character x={110} y={425} frame={frame} variant={Math.abs(seed)%4} scale={.8}/><Character x={610} y={425} frame={frame+13} variant={(Math.abs(seed)+1)%4} scale={.8}/></>}
     <g transform={`translate(${solo?(layout===0?455:270):closeup?250:360} ${centre?320:365}) scale(${centre?1.12:1.18})`}><Prop kind={plan.kind} frame={local} action={plan.action} currency={currency}/></g>
     {closeup&&<g opacity={clamp(local,12,26)} transform="translate(530 375) scale(1.1)"><Detail kind={plan.kind} frame={local}/></g>}
     {activeAmounts.length>0&&<g opacity={reveal} transform="translate(360 86)"><rect x="-190" y="-42" width="380" height="76" rx="22" fill="#fff" stroke={accent} strokeWidth="4"/><text textAnchor="middle" y="12" fontSize={activeAmounts.join(' · ').length>20?26:35} textLength={activeAmounts.join(' · ').length>22?340:undefined} lengthAdjust="spacingAndGlyphs" fontWeight="bold" fill="#2b5554">{activeAmounts.join(' · ')}</text></g>}
    </svg>
   </div></foreignObject>
  </svg>
  <div style={{position:'absolute',top:'7%',left:'7%',right:'7%',color:accent,fontSize:25,fontWeight:800,letterSpacing:2}}>FINANCE EXPLAINED</div>
  <div style={{position:'absolute',top:'11%',left:'7%',right:'7%',fontSize:58,lineHeight:1.1,fontWeight:800,color:'#253e4d'}}>{plan.title}</div>
  {caption&&<div style={{position:'absolute',bottom:'20%',left:'7%',right:'7%',padding:'18px 24px',borderRadius:16,background:'#203849ef',color:'#fff',textAlign:'center',fontWeight:700,fontSize:42,lineHeight:1.22}}>{caption}</div>}
  <div style={{position:'absolute',bottom:'5%',left:'5%',right:'5%',textAlign:'center',fontSize:29,fontWeight:700,color:'#365c57',textShadow:'0 1px 2px #ffffff'}}>{disclaimerText||'Educational only, not investment advice'}</div>
 </AbsoluteFill>;
};
