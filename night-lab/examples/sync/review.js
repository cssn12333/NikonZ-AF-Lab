"use strict";
const get = id=>document.getElementById(id);
const names={G:"附近全绿",R:"附近均非绿",U:"未知"}, quality={S:"清晰",B:"发软",U:"未知"};
let report=null,synthetic=false;
function clearResult(){
  report=null;get("sensitivity").hidden=true;get("save").disabled=true;get("results").hidden=true;
}
function edited(){
  clearResult();get("ok").checked=false;get("notice").textContent="记录已变动，请重新核实保护段。";
}
function table(where,heading,lines){
  const item=document.createElement("table");
  for (const row of [heading,...lines]){
    const tr=document.createElement("tr");item.append(tr);
    for(const text of row){let x=document.createElement(row===heading?"th":"td");x.textContent=text;tr.append(x)}
  }
  get(where).replaceChildren(item);
}
function showRange(){
  const data=AFOverlap.solve(get("phone").value,get("photos").value,get("ok").checked);
  if(!data)return;
  const fmt=pair=>pair[0]+"/"+pair[1]+"（"+(100*pair[0]/pair[1]).toFixed(2)+"%）";
  function range(x){
    if(!x.lo)return "没有任何分母大于零的情形。发软比例无定义。";
    return "全绿照片中的发软比例可从 "+fmt(x.lo)+" 到 "+fmt(x.hi)+"。"+
      (x.empty?"另有全绿照片数为零的情形，此时比例无定义。":"");
  }
  get("coverage").textContent="保护段完整 "+data.complete+" 张。已观察全绿 "+data.definite+
     " 张，至少有一帧非绿 "+data.blocked+" 张，剩余 "+data.uncertain+" 张取决于如何补判。缺号等未配对 "+
     (report.rows.length-data.complete)+" 张。";
  get("inner").textContent=range(data.core);
  get("outer").textContent=range(data.wide)+" 缺号不要求共享帧一致，这个范围可能偏宽。";
  table("ranges",["完整段内全绿张数","最少发软","最多发软"],data.rows);
  get("sensitivity").hidden=false;
}
function analyze(){
  clearResult();
  try{
    report=AFBoard.analyze(get("phone").value,get("photos").value,get("ok").checked);
  }catch(e){get("notice").textContent=e.message;return}
  const data=report.tally;
  let text=(synthetic?"合成示例 · ":"")+"共 "+report.rows.length+" 张。";
  const sum=k=>data[k].S+data[k].B+data[k].U;
  text+="附近全绿 "+sum("G")+" 张，其中发软 "+data.G.B+" 张。配对未知 "+sum("U")+" 张。";
  if(!get("ok").checked)text+=" 未核对拍摄条件，全部保留未知。";
  get("notice").textContent=text;
  get("title").textContent=synthetic?"合成示例 · 无真实照片":"逐张配对";
  table("total",["观察","清晰","发软","无法判图","总计"],["G","R","U"].map(k=>[names[k],data[k].S,data[k].B,data[k].U,sum(k)]));
  table("table",["代号","照片号码","独立盲评","附近框色","保护段","说明"],
        report.rows.map(x=>[x.label,x.code,quality[x.verdict],names[x.match],x.seen||"—",x.reason]));
  get("results").hidden=false;get("save").disabled=false;
  try{showRange()}catch(e){get("notice").textContent+=" 补判复核未完成。"+e.message}
}
function download(){
  if(!report)return;
  const rows=[["source","label","number","quality","match","guard_samples","same_number_frames","reason","conditions_checked"]];
  const byNumber=new Map(AFBoard.timeline(get("phone").value).records.map(q=>[q.n,q.states.length]));
  for(const q of report.rows)
    rows.push([synthetic?"synthetic":"manual",q.label,"id_"+q.code,q.verdict,q.match,q.seen,byNumber.get(q.n)??0,q.reason,+get("ok").checked]);
  const url=URL.createObjectURL(new Blob(["\uFEFF"+rows.map(line=>line.join(",")).join("\r\n")+"\r\n"],{type:"text/csv;charset=utf-8"}));
  const a=document.createElement("a");a.href=url;a.download="visible-frame-"+(synthetic?"demo-":"")+(report.run||"unknown")+".csv";a.click();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
}
function canReplace(){
  return !(get("photos").value||get("phone").value)||confirm("当前两栏将被替换，请确认已导出需要的记录。");
}
get("draft").onclick=()=>{
  const item={type:"af-lab/visible-v1",source:synthetic?"synthetic":"manual",
     photos:get("photos").value,phone:get("phone").value};
  if(!item.photos&&!item.phone){get("notice").textContent="当前两栏为空。";return}
  const blob=new Blob([JSON.stringify(item,null,2)+"\n"],{type:"application/json"});
  const url=URL.createObjectURL(blob), link=document.createElement("a");
  link.href=url;link.download="sync-"+(synthetic?"demo-":"")+"text-"+Date.now()+".json";link.click();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
};
get("resume").onclick=()=>get("backup").click();
get("backup").onchange=async event=>{
  const input=event.target,file=input.files?.[0];input.value="";
  if(!file)return;
  try{
    const x=JSON.parse(await file.text());
    if(!x||x.type!=="af-lab/visible-v1"||!["manual","synthetic"].includes(x.source)||
       typeof x.photos!=="string"||typeof x.phone!=="string"||(!x.photos&&!x.phone))throw Error("格式无效");
    if(!canReplace())return;
    synthetic=x.source==="synthetic";
    get("phone").value=x.phone;get("photos").value=x.photos;edited();
    get("notice").textContent=(synthetic?"已恢复合成示例。":"已载入两栏原文。")+"请重新核对本段条件，再计算。";
  }catch(e){get("notice").textContent="原文未载入，请选择本页保存的 JSON。已有记录未替换。"}
};
get("clear").onclick=()=>{
  if(!canReplace())return;
  synthetic=false;get("photos").value=get("phone").value="";edited();
  get("notice").textContent="已清空。请录入同一趟连续片段。";
};
get("sample").onclick=()=>{
  if(!canReplace())return;
  const id=i=>AFBoard.number("16",i);
  get("photos").value=["T01 "+id(1)+" B","T02 "+id(2)+" S","T03 "+id(4)+" S",
                      "T04 "+id(6)+" B","T05 "+id(8)+" U","T06 ? U"].join("\n");
  get("phone").value=["GG","GGG","GGR","RRR","RR","RG","UGG","GG","GG"].map((t,i)=>id(i)+" "+t).join("\n");
  synthetic=true;get("ok").checked=true;analyze();
};
get("shared").onclick=()=>{
  if(!canReplace())return;
  const id=i=>AFBoard.number("17",i);
  get("photos").value=["T01 "+id(1)+" S","T02 "+id(2)+" B","T03 "+id(5)+" S",
                       "T04 "+id(6)+" B","T05 "+id(9)+" B","T06 ? U"].join("\n");
  get("phone").value=["G","G","U","G","G","G","G","G","G","R","G"].map((t,i)=>id(i)+" "+t).join("\n");
  synthetic=true;get("ok").checked=true;analyze();
};
get("ok").onchange=()=>{clearResult();get("notice").textContent="请重新核对前后号码。"};
get("photos").oninput=get("phone").oninput=edited;
get("calc").onclick=analyze;get("save").onclick=download;
