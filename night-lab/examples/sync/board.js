"use strict";
// One phase entry corresponds to a run of consecutive video frames with the same readable direct number.
const AFBoard = (() => {
  const two = n => String(n).padStart(2, "0");
  const three = n => String(n).padStart(3, "0");
  function number(run, tick) {
    if (!/^[0-9]{2}$/.test(run) || !Number.isInteger(tick) || tick < 0 || tick > 999)
      throw Error("趟号应为两位，显示序号应为 000 至 999。");
    const t = three(tick);
    const v = (7*Number(run[0])+8*Number(run[1])+2*Number(t[0])+3*Number(t[1])+5*Number(t[2]))%11;
    return run+t+(v===10?"X":String(v));
  }
  function decode(id) {
    const value = String(id).toUpperCase();
    if (!/^[0-9]{5}[0-9X]$/.test(value)) return null;
    const run=value.slice(0,2), n=Number(value.slice(2,5));
    return number(run,n)===value?{run,n}:null;
  }
  function format(code){return code.slice(0,2)+" "+code.slice(2,5)+" "+code.slice(5)}
  function timeline(text){
    if(/\n\s*\n/.test(text.trim()))throw Error("手机栏中间有空行。断段时请分次计算，每一段单独保存。");
    let records=[],run="",last=-1;
    for (const [idx,line] of text.split(/\r?\n/).entries()) {
      if (!line.trim())continue;
      let [code,states,extra]=line.trim().toUpperCase().split(/\s+/);
      const id=decode(code),where="手机第 "+(idx+1)+" 行";
      if (!id||extra||!states||!/^[GRU?]{1,250}$/.test(states))
        throw Error(where+"的编号校验或状态有误。不能辨认的整段请断开，无法判色用 U。");
      if ((run && id.run!==run)||id.n<=last)throw Error(where+"跨趟、倒序或重复。一个编号内的颜色写在同一行。");
      run=id.run;last=id.n;
      records.push({code,states:states.replaceAll("?","U"),n:id.n});
    }
    return {run,records};
  }
  function readPhotos(text,run){
    const answer=[], labels=new Set();
    for (const [idx,line] of text.split(/\r?\n/).entries()) {
      if (!line.trim())continue;
      const [label,code,verdict,extra]=line.trim().toUpperCase().split(/\s+/);
      const ref=decode(code);
      if (extra || !/^[A-Z0-9][A-Z0-9_-]{0,29}$/.test(label) || labels.has(label) ||
          (code!=="?" && (!ref || (run && ref.run!==run))) || !verdict || !/^[SBU]$/.test(verdict))
        throw Error("照片第 "+(idx+1)+" 行有误。检查代号、校验位、趟号与盲评标签。");
      labels.add(label);answer.push({label,code,verdict,n:ref?.n});
    }
    return answer;
  }
  function assess(line,mat,ok){
    const i=mat.records.findIndex(q=>q.n===line.n);
    const prev=mat.records[i-1],here=mat.records[i],next=mat.records[i+1];
    const result=(match,reason,seen="",count=0)=>({...line,match,reason,seen,count});
    if(!ok)return result("U","条件未核实");
    if(line.n===undefined)return result("U","照片编号不明");
    if(i<0)return result("U","未录到对应号");
    if(!prev||!next||prev.n!==line.n-1||next.n!==line.n+1)
      return result("U","缺少相邻号");
    const s=prev.states.slice(-1)+here.states+next.states[0];
    if(s.includes("U"))return result("U","保护段有遮挡或缺帧",s,here.states.length);
    if(!/^G+$|^R+$/.test(s))return result("U","保护段发生变色",s,here.states.length);
    return result(s[0],"各样本一致",s,here.states.length);
  }
  function analyze(phone,photos,ok){
    const mat=timeline(phone), lines=readPhotos(photos,mat.run);
    if(!lines.length)throw Error("请至少录入一张照片。");
    const rows=lines.map(r=>assess(r,mat,ok));
    const tally={G:{S:0,B:0,U:0},R:{S:0,B:0,U:0},U:{S:0,B:0,U:0}};
    for(const r of rows)tally[r.match][r.verdict]++;
    return {run:mat.run,rows,tally};
  }
  return {two,number,decode,format,timeline,readPhotos,analyze};
})();
if (typeof module!=="undefined") module.exports=AFBoard;
