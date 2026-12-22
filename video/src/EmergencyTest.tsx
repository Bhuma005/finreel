import React from 'react';
import {AbsoluteFill, Audio, interpolate, staticFile, useCurrentFrame} from 'remotion';
import timing from './emergency_test_timing.json';

const Person=({x=0,y=0,pose=0}:{x?:number,y?:number,pose?:number})=>{const f=useCurrentFrame(), wave=Math.sin(f/7)*12, blink=f%89<4; return <g transform={`translate(${x} ${y})`} stroke="#263d4d" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
 <path d="M-24 100 L-34 170 M24 100 L34 170" strokeWidth="15"/><path d="M-31 19 Q0 4 31 19 L36 108 Q0 119 -36 108Z" fill="#43b9ae"/>
 <path d={`M-31 38 L-60 ${pose?20+wave:75-wave} M31 38 L60 ${pose?18-wave:75+wave}`} fill="none" stroke="#df9e78" strokeWidth="13"/>
 <circle cy="-20" r="37" fill="#f6c3a2"/><path d="M-37 -25 Q-37 -67 0 -62 Q38 -61 38 -24 Q19 -43 0 -43 Q-18 -32 -37 -25" fill="#2e3e4b"/>
 <ellipse cx="-12" cy="-20" rx="2.5" ry={blink?.5:2.5} fill="#263d4d"/><ellipse cx="12" cy="-20" rx="2.5" ry={blink?.5:2.5} fill="#263d4d"/><path d={pose?'M-8 0 Q0 -6 8 0':'M-10 -4 Q0 4 10 -4'} fill="none" strokeWidth="2"/>
</g>};
const Coin=({x,y=0}:{x:number,y?:number})=><g transform={`translate(${x} ${y})`}><circle r="23" fill="#ffc95f" stroke="#b5791e" strokeWidth="4"/><text y="8" textAnchor="middle" fontSize="23" fontWeight="bold" fill="#8d5c11">₹</text></g>;
const Jar=({fill=0}:{fill?:number})=><g><rect x="-60" y="-74" width="120" height="150" rx="24" fill="#dcf5f3" stroke="#336b79" strokeWidth="6"/><rect x="-49" y="-90" width="98" height="20" rx="6" fill="#486e79"/>{Array.from({length:fill},(_,i)=><Coin key={i} x={-29+(i%2)*56} y={47-Math.floor(i/2)*42}/>)}</g>;
const Scooter=()=> <g stroke="#34495e" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round"><circle cx="-75" cy="58" r="27" fill="#37485b"/><circle cx="85" cy="58" r="27" fill="#37485b"/><path d="M-75 40 Q-55 -7 -8 -4 L35 -4 L50 32 L83 34 L85 58 L-2 58 Q-35 58 -45 39Z" fill="#f4aa54"/><path d="M46 33 L32 -30 L51 -30 M-12 -5 L-22 -25 L-54 -25" fill="none"/><path d="M-9 -15 H-58" strokeWidth="10"/></g>;
const ease=(n:number)=>interpolate(n,[0,12],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
export const EmergencyTest=()=>{
 const f=useCurrentFrame(),t=f/24,cues=timing.cues;
 let i=cues.findIndex((c,k)=>t>=c.start&&(k===cues.length-1||t<cues[k+1].start)); if(i<0)i=0;
 const c=cues[i],local=(t-c.start)*24,p=ease(local), bob=Math.sin(f/10)*3;
 const duration=c.end-c.start,part=(t-c.start)/duration;
 const captions=[['Your scooter breaks down tomorrow.','Could you pay for the repair?'],['Meet Maya.','She keeps some money aside for unexpected expenses.'],['That money is called an emergency fund.','Think of it as a safety cushion.'],['If she saves ₹500 each month,','after six months she has ₹3,000.'],['When the repair bill arrives,','Maya can use her fund instead of borrowing.'],['Start with an amount you can afford,','and build your cushion over time.']];
 const caption=t>=c.start&&t<c.end?captions[i][part<([.60,.26,.58,.54,.40,.53][i])?0:1]:'';
 return <AbsoluteFill style={{fontFamily:'Arial, sans-serif',background:'#f7f9f4',overflow:'hidden'}}>
 <Audio src={staticFile('emergency_test_audio.wav')}/>
 <svg viewBox="0 0 720 1280" width="720" height="1280">
 <rect width="720" height="1280" fill={['#fff6e8','#effaf5','#f0f7ff','#fff8e9','#f6f7ff','#effaf5'][i]}/>
 <circle cx="625" cy="130" r="140" fill="#fff" opacity=".6"/><path d="M0 900 Q180 860 360 900 T720 885 V1280 H0Z" fill="#dceee7"/>
 <g opacity={p} transform={`translate(0 ${(1-p)*24})`}>
 {i===0&&<><g transform={`translate(${365+Math.max(0,35-local*2)} ${650+Math.sin(f/3)*Math.max(0,3-local/15)})`}><Scooter/></g><g transform={`translate(167 ${620+bob})`}><Person pose={1}/></g>{local>24&&<><path d="M465 562 l20 -33 18 31 20 -30" fill="none" stroke="#e96654" strokeWidth="9"/><text x="362" y="800" textAnchor="middle" fontSize="35" fill="#ad5041" fontWeight="bold">UNEXPECTED REPAIR</text><text x="375" y="300" textAnchor="middle" fontSize="100">?</text></>}</>}
 {i===1&&<><g transform={`translate(${190+Math.min(35,local*.4)} ${585+bob})`}><Person/></g><g transform="translate(510 665)"><Jar fill={local>60?2:1}/></g><path d="M290 610 Q365 530 440 610" fill="none" stroke="#d1a44f" strokeWidth="7" strokeDasharray="12 10"/>{local>25&&local<85&&<Coin x={270+(local-25)*3.3} y={610-Math.sin((local-25)/60*Math.PI)*100}/>}<text x="510" y="790" textAnchor="middle" fontSize="33" fontWeight="bold" fill="#356873">SAVINGS</text></>}
 {i===2&&<><g transform={`translate(365 580) scale(${local>50?1+.025*Math.sin(f/6):.8+Math.min(local/250,.2)})`}><path d="M0 -170 L145 -110 V15 Q135 125 0 190 Q-135 125 -145 15 V-110Z" fill="#a8dfce" stroke="#328a77" strokeWidth="8"/><Jar fill={4}/></g>{local>45&&<><g transform="translate(110 650) scale(.72)"><Person pose={1}/></g><text x="563" y="530" fontSize="70">✓</text></>}<text x="360" y="840" textAnchor="middle" fontSize="38" fontWeight="bold" fill="#246c62">A SAFETY CUSHION</text></>}
 {i===3&&<><g transform="translate(360 590)"><Jar fill={Math.min(6,Math.floor(Math.max(0,local)/13)+1)}/></g><g transform="translate(0 65)">{[0,1,2,3,4,5].map((n)=><g key={n} opacity={local>n*12?1:.24}><rect x={74+n*96} y="740" width="78" height="64" rx="12" fill="#71bda4"/><text x={113+n*96} y="782" textAnchor="middle" fill="white" fontSize="25" fontWeight="bold">{n+1}</text></g>)}</g><text x="360" y="390" textAnchor="middle" fontSize="54" fontWeight="bold" fill="#30546a">₹500 × 6</text><text x="360" y="465" textAnchor="middle" fontSize="67" fontWeight="bold" fill="#159476">= ₹3,000</text></>}
 {i===4&&<><g transform={`translate(150 ${620+bob})`}><Person pose={1}/></g><g transform="translate(345 660) scale(.7)"><Jar fill={local>50?2:3}/></g><g transform={`translate(${570+Math.max(0,local-60)*.6} 650) scale(.7)`}><Scooter/></g><path d="M405 660 H475" stroke="#399a80" strokeWidth="9"/><path d="M462 645 l17 15 -17 15" fill="none" stroke="#399a80" strokeWidth="9"/>{local>22&&local<65&&<Coin x={405+(local-22)*2} y={625-Math.sin((local-22)/43*Math.PI)*50}/>}<text x="450" y="810" textAnchor="middle" fontSize="30" fontWeight="bold" fill="#306456">{local>55?'REPAIR PAID':'REPAIR BILL'}</text></>}
 {i===5&&<><g transform={`translate(180 ${620+bob})`}><Person pose={1}/></g><g transform="translate(470 670)"><Jar fill={6}/></g><path d="M444 567 Q470 505 470 475 M470 525 Q495 497 518 504 M470 540 Q445 510 424 520" fill="none" stroke="#3d9d72" strokeWidth="9"/><text x="360" y="850" textAnchor="middle" fontSize="36" fontWeight="bold" fill="#236d60">SMALL STEPS ADD UP</text></>}
 </g></svg>
 <div style={{position:'absolute',top:70,left:42,right:42,color:'#187d6c',fontSize:21,fontWeight:800,letterSpacing:3}}>MONEY, MADE SIMPLE</div>
 <div style={{position:'absolute',top:130,left:42,right:42,color:'#253e4d',fontSize:49,fontWeight:900,lineHeight:1.08}}>{['What if life surprises you?','Meet Maya','What is an emergency fund?','Build it month by month','A cushion when needed','Start where you are'][i]}</div>
 {caption&&<div style={{position:'absolute',bottom:115,left:42,right:42,textAlign:'center',fontSize:32,lineHeight:1.25,fontWeight:700,color:'white',background:'#203849ed',borderRadius:18,padding:'18px 22px'}}>{caption}</div>}
 <div style={{position:'absolute',bottom:48,left:42,right:42,fontSize:18,color:'#53716d',textAlign:'center'}}>Illustrative example · No interest included</div>
 </AbsoluteFill>;
};
