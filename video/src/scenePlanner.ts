/** Select illustrations from the current narration only. No financial values are invented. */
export type SceneKind = 'inflation' | 'debt' | 'savings' | 'budget' | 'subscription' | 'income' | 'investment' | 'bank' | 'home' | 'shopping' | 'risk' | 'time' | 'discussion';
export type ScenePlan = {kind:SceneKind; title:string; layout:number; amounts:string[]; action:'add'|'take'|'none'; palette:number};
type BeatInput = {caption:string;beat?:string;component?:string;transitionIn?:string|null};
const rules: {kind:SceneKind;title:string;test:RegExp}[] = [
 {kind:'risk',title:'Understand the risk',test:/\b(risks?|uncertain|not guaranteed|guarantee|losses|lose money|volatility|fees|taxes)\b/i},
 {kind:'inflation',title:'Prices and purchasing power',test:/\b(inflation|purchasing power|prices? (?:rise|rises|rising|increase|increases|up)|cost of living)\b/i},
 {kind:'debt',title:'Borrowing and repayment',test:/\b(debt|loans?|borrow(?:ing|ed)?|repay(?:ment)?|credit cards?|emi)\b/i},
 {kind:'subscription',title:'Recurring subscriptions',test:/\b(subscriptions?|streaming|music app|monthly services?)\b/i},
 {kind:'savings',title:'Build your savings',test:/\b(sav(?:e|es|ed|ing|ings)|emergency fund|safety cushion|piggy bank)\b/i},
 {kind:'budget',title:'Plan your spending',test:/\b(budget(?:ing)?|expenses?|spending plan|monthly costs|cash flow)\b/i},
 {kind:'income',title:'Money coming in',test:/\b(salary|salaries|paycheque|paycheck|earn(?:s|ed|ing|ings)?|wages?|income)\b/i},
 {kind:'investment',title:'Investing explained',test:/\b(invest(?:ments?|ing|ed|or|ors|s)?|stocks?|shares?|mutual funds?|sip|portfolio|compound(?:ing)?)\b/i},
 {kind:'home',title:'Housing costs',test:/\b(housing|homes?|houses?|rent(?:ing)?|mortgage)\b/i},
 {kind:'shopping',title:'Everyday purchases',test:/\b(shop(?:ping)?|buy(?:ing)?|bought|purchases?|grocer(?:y|ies)|food|basket|coffee|snack)\b/i},
 {kind:'bank',title:'At the bank',test:/\b(bank(?:ing)?|accounts?|deposit(?:s|ed)?|interest)\b/i},
 {kind:'time',title:'Over time',test:/\b(months?|years?|weeks?|days?|timeline|later|future)\b/i},
];

export function planScene(beat:BeatInput,index:number,seed=0):ScenePlan {
 const text=beat.caption || '';
 let found=rules.find(rule=>rule.test.test(text));
 // If narration explicitly mentions a bank as well as savings, show the bank;
 // a piggy bank remains a savings illustration rather than a financial institution.
 if((found?.kind==='savings'||found?.kind==='subscription') && /\bbank\b/i.test(text) && !/\bpiggy bank\b/i.test(text)) {
   found=rules.find(rule=>rule.kind==='bank');
 }
 const kind=found?.kind||'discussion';
 const amounts=Array.from(text.matchAll(/(?:₹|\$)\s*\d(?:[\d,]*\d)?(?:\.\d+)?|\b\d+(?:\.\d+)?\s*%/g),m=>m[0]).slice(0,2);
 const action=/\b(withdraw|withdraws|withdrawal|take out|takes out)\b/i.test(text)?'take':
   /\b(save|saves|saving|deposit|deposits|deposited|put aside)\b/i.test(text)?'add':'none';
 const hash=Math.abs(Math.trunc(seed))%4;
 return {kind,title:found?.title||'Let’s understand',layout:(index+hash)%4,amounts,action,palette:(index+hash)%5};
}
