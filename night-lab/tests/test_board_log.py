"""Check the recorder with a deterministic callback clock, no physical display assumed."""
import json,shutil,subprocess,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"examples/sync"

@unittest.skipUnless(shutil.which("node"),"Node for page timing tests")
class BoardLog(unittest.TestCase):
    def test_timing(self):
        script=r"""
        const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
        const nodes={run:{value:"01"},period:{value:"50"},place:{value:"left"},size:{value:"9"}};
        const noop=()=>{};
        const context=vm.createContext({AFBoard:require('./board.js'),document:{
          getElementById(x){return nodes[x]??={style:{},focus:noop}},addEventListener:noop},
          window:{addEventListener:noop},requestAnimationFrame:noop,cancelAnimationFrame:noop});
        vm.runInContext(fs.readFileSync("show.js","utf8"),context);
        function replay(until,end,period=50,manual=false){
           nodes.period.value=String(period);
           vm.runInContext("start()",context);
           for(let i=0;i<=until;i+=period)context.step(i);
           if(manual)context.finish("手动停止",end);
           else context.step(end);
           return vm.runInContext("done",context);
        }
        let a=replay(19000,20000);
        assert.equal(a.events.length,381);assert.equal(a.skipped,0);assert.equal(a.tail_missing,19);
        assert.equal(a.longest_ms,50);assert.equal(a.tail_gap_ms,1000);assert.equal(nodes.status.className,"note2");
        for(let p of [50,80,100]){
          a=replay(20000-p,20000,p);
          assert.equal(a.events.length,20000/p);assert.equal(a.total_missing,0);
          assert.equal(a.tail_gap_ms,p);assert.equal(nodes.status.className,"note");
        }
        a=replay(50,90,50,true);assert.equal(a.total_missing,0);assert.equal(a.end_ms,90);
        a=replay(50,130,50,true);assert.equal(a.total_missing,1);
        a=replay(19950,20100);assert.equal(a.total_missing,0);assert.equal(a.tail_gap_ms,150);
        assert.equal(nodes.status.className,"note2");
        context.start();context.step(0);context.step(150);context.step(20000);
        a=vm.runInContext("done",context);assert.equal(a.skipped,2);
        assert.equal(a.tail_missing,396);assert.equal(a.total_missing,398);
        const b=context.AFBoard;
        assert.throws(()=>b.timeline("010008 G\n  \n010012 GGG\n010027 G"));
        assert.throws(()=>b.timeline("010008 G\r\n\r\n010012 GGG\r\n010027 G"));
        assert.equal(b.timeline("\n010008 G\n010012 GGG\n010027 G\n\n").records.length,3);
        """
        r=subprocess.run(["node","-e",script],cwd=ROOT,text=True,capture_output=True,encoding="utf8")
        self.assertEqual(r.returncode,0,r.stderr)


if __name__=="__main__":unittest.main()
