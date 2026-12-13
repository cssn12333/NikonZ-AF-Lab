"use strict";
const get = id=>document.getElementById(id);
let active=null, done=null, frame=null;
function preview(){
  const run=get("run").value;
  get("preview").textContent=/^\d{2}$/.test(run)?AFBoard.format(AFBoard.number(run,0)):"-- --- -";
}
function start(){
  if(active)return;
  const run=get("run").value;
  if(!/^[0-9]{2}$/.test(run)){get("status").textContent="请输入两位数字作为趟号。";return}
  const period=Number(get("period").value), side=get("place").value, size=get("size").value;
  active={run,period,side,size,start:null,last:-1,skip:0,max:0,events:[]};
  done=null;get("save").disabled=true;
  get("stage").hidden=false;get("stage").className=side;
  get("display").style.fontSize="min("+size+"vw,16vh)";
  get("display").textContent="-- --- -";get("stop").focus({preventScroll:true});
  frame=requestAnimationFrame(step);
}
function step(t){
  if(!active)return;
  if(active.start===null)active.start=t;
  const elapsed=t-active.start;
  if(elapsed>=20000){finish("完成",t);return}
  const index=Math.floor(elapsed/active.period);
  if(index!==active.last){
    const code=AFBoard.number(active.run,index);
    const list=active.events;
    const skip=index-active.last-1;
    const gap=list.length?elapsed-list[list.length-1].time_ms:0;
    active.max=Math.max(active.max,gap);active.skip+=skip;
    list.push({code,time_ms:+elapsed.toFixed(3),gap_ms:+gap.toFixed(3),skipped:skip});
    active.last=index;
    get("display").textContent=AFBoard.format(code);
  }
  frame=requestAnimationFrame(step);
}
function finish(reason,now=performance.now()){
  if(!active)return;
  cancelAnimationFrame(frame);
  const {run,period,size,side,events,skip,max}=active;
  const elapsed=active.start===null?0:Math.max(0,now-active.start);
  const gap=events.length?Math.max(0,elapsed-events.at(-1).time_ms):0;
  const expected=Math.ceil(Math.min(elapsed,20000)/period);
  const tail=Math.max(0,expected-(active.last+1));
  active=null;
  done={format:"visible-number/2",run,period_ms:period,placement:side,size,events,skipped:skip,
        longest_ms:+max.toFixed(3),end:reason,end_ms:+elapsed.toFixed(3),
        tail_gap_ms:+gap.toFixed(3),tail_missing:tail,total_missing:skip+tail};
  get("stage").hidden=true; get("save").disabled=!events.length;
  const n=Number(run)+1;
  get("run").value=n>99?"":AFBoard.two(n);preview();
  const flag=skip||tail||gap>period*1.75||max>period*1.75||!["完成","手动停止"].includes(reason);
  get("status").className=flag?"note2":"note";
  get("status").textContent="第 "+run+" 趟 · "+reason+"。显示请求 "+events.length+" 个号码，中间跳过 "+skip+" 个，结尾缺 "+tail+" 个。最长相邻请求间隔 "+max.toFixed(1)+" ms，末次请求距结束 "+gap.toFixed(1)+" ms。"+
    (flag?"这趟有时间异常，受影响的区间请留作未知。":"请检查录像中的实际显示。")+
    " 日志在下一趟开始时清空。"+(n>99?"请另设未使用的趟号。":"");
  get("go").focus({preventScroll:true});
}
function download(){
  if(!done)return;
  const url=URL.createObjectURL(new Blob([JSON.stringify(done,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.download="af-board-"+done.run+".json";a.href=url;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
}
get("go").onclick=start;
get("stop").onclick=()=>finish("手动停止");
get("save").onclick=download;
get("run").oninput=preview;
document.addEventListener("keydown",e=>{
  if(active&&["Escape"," "].includes(e.key)){e.preventDefault();finish("手动停止")}
});
document.addEventListener("visibilitychange",()=>{if(document.hidden)finish("窗口隐藏")});
window.addEventListener("blur",()=>finish("窗口失焦"));
window.addEventListener("resize",()=>finish("尺寸改变"));
preview();
