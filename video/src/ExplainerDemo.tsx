import React from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame, interpolate} from 'remotion';

export const ExplainerDemo: React.FC = () => {
  const f = useCurrentFrame();
  const scene = f < 105 ? 0 : f < 220 ? 1 : f < 320 ? 2 : 3;
  const lines = [
    'What happens when you save ₹100 every day?',
    'In one month of 30 days, that is ₹3,000.',
    'Over one year, it adds up to ₹36,500.',
    'That is your savings, before any interest.'
  ];
  const progress = interpolate(f, [105, 205], [0, 1], {extrapolateLeft:'clamp', extrapolateRight:'clamp'});
  return <AbsoluteFill style={{background:'#101a2b', color:'#f7f5ee', fontFamily:'Arial, sans-serif', padding:'85px 60px'}}>
    <Audio src={staticFile('explainer_demo_voice.wav')} />
    <div style={{fontSize:24, fontWeight:800, color:'#71e4c1', letterSpacing:4}}>MONEY, MADE CLEAR</div>
    <div style={{position:'absolute',top:185,left:60,right:60,fontSize:scene===0?65:49,fontWeight:800,lineHeight:1.12}}>{['Small savings.\nBig picture.','A little, every day','One year adds up','The takeaway'][scene]}</div>
    <div style={{position:'absolute',top:410,left:60,right:60,height:420,borderRadius:38,background:'#1b2b41',display:'flex',alignItems:'center',justifyContent:'center',flexDirection:'column',boxShadow:'0 18px 50px #0004'}}>
      {scene===0 && <><div style={{fontSize:110}}>₹100</div><div style={{fontSize:35,color:'#a6b9cb'}}>saved every day</div></>}
      {scene===1 && <><div style={{fontSize:51}}>₹100 <span style={{color:'#71e4c1'}}>×</span> 30 days</div><div style={{fontSize:94,fontWeight:800,color:'#ffd276',marginTop:30}}>₹{Math.round(3000*progress).toLocaleString('en-IN')}</div><div style={{fontSize:27,color:'#a6b9cb'}}>one 30-day month</div></>}
      {scene===2 && <><div style={{fontSize:45}}>₹100 × 365 days</div><div style={{fontSize:92,fontWeight:800,color:'#71e4c1',marginTop:35}}>₹36,500</div><div style={{fontSize:28,color:'#a6b9cb'}}>one year</div></>}
      {scene===3 && <><div style={{fontSize:76,color:'#ffd276',fontWeight:800}}>₹36,500</div><div style={{fontSize:31,marginTop:25,textAlign:'center'}}>Saved, before interest<br/>or investment returns</div></>}
    </div>
    <div style={{position:'absolute',bottom:215,left:65,right:65,textAlign:'center',fontSize:38,fontWeight:700,lineHeight:1.25,color:'white'}}>{lines[scene]}</div>
    <div style={{position:'absolute',bottom:110,left:60,right:60,fontSize:21,textAlign:'center',color:'#a6b9cb'}}>Illustrative arithmetic • Educational only</div>
    <div style={{position:'absolute',bottom:70,left:60,right:60,height:5,background:'#30435a',borderRadius:5}}><div style={{height:'100%',width:`${Math.min(100,f/4.2)}%`,background:'#71e4c1'}} /></div>
  </AbsoluteFill>;
};
