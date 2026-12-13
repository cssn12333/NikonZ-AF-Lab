"use strict";
// Re-read each undecidable phone frame consistently across all overlapping guards.
// No imputation is made in the original ledger. Missing numbers stay out of the core.
const AFOverlap=(()=>{
  const board=typeof module!=="undefined" ? require("./board.js") : AFBoard;
  function masks(s){
    // At tick k, bit 0 vetoes k-1, bit 1 k, bit 2 k+1.
    // The first phone frame also occurs at the end of the previous guard.
    // The last frame also starts the following guard. They can be the same frame.
    let fixed=0, optional=new Set();
    for(let i=0;i<s.length;i++){
      let bit=2+(i===0?1:0)+(i===s.length-1?4:0);
      if(s[i]==="R")fixed|=bit;
      if(s[i]==="U")optional.add(bit);
    }
    let values=new Set([fixed]);
    for(let bit of optional)for(let m of [...values])values.add(m|bit);
    return [...values];
  }
  function change(previous,possible,group){
    let next=[new Map(),new Map(),new Map(),new Map()];
    for(let pending=0;pending<4;pending++){
      for(let m of possible){
        let veto=pending|m;
        let target=next[veto>>1], x=(veto&1)?null:group;
        for(let [total,[a,b]] of previous[pending]){
          let n=total+(x?x.n:0),lo=a+(x?x.B:0),hi=b+(x?x.B+x.U:0);
          let old=target.get(n);
          if(old){old[0]=Math.min(old[0],lo);old[1]=Math.max(old[1],hi)}
          else target.set(n,[lo,hi]);
        }
      }
    }
    return next;
  }
  function extrema(rows,missing){
    // For each attainable denominator the two endpoint blur counts suffice.
    // Optional extensions: treat incomplete rows as unconstrained, independently.
    let lo=null,hi=null;
    for(const [n,a,b] of rows){
      let left=[a,n+missing.S+missing.U],right=[b+missing.B+missing.U,n+missing.B+missing.U];
      if(!left[1]&&missing.B)left=[1,1];
      if(!right[1]&&missing.S)right=[0,1];
      if(left[1]&&(!lo||left[0]*lo[1]<lo[0]*left[1]))lo=left;
      if(right[1]&&(!hi||right[0]*hi[1]>hi[0]*right[1]))hi=right;
    }
    return {lo,hi,empty:rows.some(x=>x[0]===0)};
  }
  function solve(phone,photos,ok){
    const report=board.analyze(phone,photos,ok);
    if(!ok)return null;
    const timeline=board.timeline(phone).records;
    const groups=new Map(),missing={B:0,S:0,U:0},zero={B:0,S:0,U:0};
    let complete=0,blocked=0,uncertain=0,definite=0;
    for(let row of report.rows){
      if(!row.seen){missing[row.verdict]++;continue}
      complete++;
      if(row.seen.includes('R'))blocked++;
      else if(row.seen.includes('U'))uncertain++;
      else definite++;
      let x=groups.get(row.n)||{n:0,B:0,U:0,S:0};
      x.n++;x[row.verdict]++;groups.set(row.n,x);
    }
    let table=[new Map([[0,[0,0]]]),new Map(),new Map(),new Map()],last=-1;
    for(let slot of timeline){
      // No complete photo guard spans a missing tick.
      if(slot.n!==last+1){
        table=change(change(table,[0],null),[0],null)
      }
      table=change(table,masks(slot.states),groups.get(slot.n-1));
      last=slot.n;
    }
    table=change(change(table,[0],null),[0],null);
    const rows=[...table[0]].sort((a,b)=>a[0]-b[0]).map(([n,[lo,hi]])=>[n,lo,hi]);
    if(rows[0][0]!==definite||rows.at(-1)[0]!==definite+uncertain)throw Error("窗口核验失败。");
    return {rows,complete,blocked,definite,uncertain,missing,core:extrema(rows,zero),wide:extrema(rows,missing)};
  }
  return {masks,solve};
})();
if(typeof module!=="undefined")module.exports=AFOverlap;
