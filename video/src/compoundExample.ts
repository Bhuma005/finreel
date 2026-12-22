export function isSupportedCompoundExample(beats: {sentenceId:string;caption:string}[]):boolean {
 const groups=Array.from({length:10},(_,i)=>beats.filter(b=>b.sentenceId.split('_')[0]===`s${i+1}`).map(b=>b.caption).join(' ').replace(/\s+/g,' ').toLowerCase());
 const required=[['maya puts ₹1,000 into an account','two-year'],['10% interest once a year','no withdrawals or fees'],
   ['first year','she earns ₹100'],['balance becomes ₹1,100'],['second year','₹1,100','₹1,000'],
   ['she earns ₹110','₹1,210'],['extra ₹10','first year'],['compounding','original money'],
   ['illustration','not a guaranteed return'],['rates','taxes','fees']];
 return required.every((terms,i)=>terms.every(part=>groups[i].includes(part)));
}
