// Client-side RFC 9162 verification (WebCrypto). Shared by Ledger and PET-Mirror pages.
const enc=new TextEncoder(),hex=b=>[...b].map(x=>x.toString(16).padStart(2,'0')).join(''),unhex=h=>Uint8Array.from(h.match(/../g)||[],x=>parseInt(x,16));
const cat=(...a)=>{const o=new Uint8Array(a.reduce((n,x)=>n+x.length,0));let p=0;for(const x of a){o.set(x,p);p+=x.length}return o};
const sha=async b=>new Uint8Array(await crypto.subtle.digest('SHA-256',b));
const leaf=d=>sha(cat(Uint8Array.of(0),d)), node=(l,r)=>sha(cat(Uint8Array.of(1),l,r));
const eq=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
async function verifyInclusion(data,index,size,proof,root){
  if(index<0||index>=size)return false;let fn=index,sn=size-1,r=await leaf(data);
  for(const p of proof){if(sn===0)return false;
    if((fn&1)||fn===sn){r=await node(p,r);if(!(fn&1)){while(!(fn&1)&&fn!==0){fn>>=1;sn>>=1}}}else r=await node(r,p);
    fn>>=1;sn>>=1}
  return sn===0&&eq(r,root)}
async function verifyConsistency(first,second,fr0,sr0,proof){
  if(first<=0||first>second)return false;if(first===second)return proof.length===0&&eq(fr0,sr0);if(!proof.length)return false;
  proof=[...proof];if((first&(first-1))===0)proof.unshift(fr0);
  let fn=first-1,sn=second-1;while(fn&1){fn>>=1;sn>>=1}
  let fr=proof[0],sr=proof[0];
  for(const c of proof.slice(1)){if(sn===0)return false;
    if((fn&1)||fn===sn){fr=await node(c,fr);sr=await node(c,sr);if(!(fn&1)){while(!(fn&1)&&fn!==0){fn>>=1;sn>>=1}}}else sr=await node(sr,c);
    fn>>=1;sn>>=1}
  return sn===0&&eq(fr,fr0)&&eq(sr,sr0)}
