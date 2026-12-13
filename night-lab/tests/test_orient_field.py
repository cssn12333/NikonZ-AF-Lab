"""方向实拍页的纸靶尺寸、配对顺序和观察分母复核。"""
from __future__ import annotations
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest
from xml.etree import ElementTree as xml

from afnight.orient_field import control, printable

ROOT=Path(__file__).resolve().parents[1]/"examples/orient-field"
PAGE=(ROOT/"index.html").read_text("utf8")
NODE=shutil.which("node")


class Paper(unittest.TestCase):
    def test_target(self):
        html=(ROOT/"print.html").read_text("utf8")
        self.assertEqual(html,printable())
        self.assertIn("@page{size:A4 portrait;margin:0}",html)
        svg=xml.fromstring(html[html.index("<svg"):html.index("</svg>")+6])
        self.assertEqual(svg.attrib["viewBox"],"0 0 210 297")
        cards=svg.findall("{*}g")
        self.assertEqual(len(cards),2)
        for card in cards:
            paper=card.find("{*}rect")
            self.assertEqual((paper.get("width"),paper.get("height")),("120","120"))
            ink=card.findall("{*}path")[-1]
            self.assertEqual(ink.get("transform"),"translate(9 9) scale(1.5)")
            segments=re.findall(r"M(\d+) (\d+)h(\d+)v1H(\d+)z",ink.get("d"))
            self.assertEqual(sum(int(w) for _,_,w,_ in segments),68*68//2)
            for x,y,w,end in segments:
                self.assertEqual(x,end)
                self.assertLessEqual(int(x)+int(w),68)
                self.assertLess(int(y),68)
        self.assertEqual(len(re.findall(r"v1H",cards[0].findall("{*}path")[-1].get("d"))),68*17)

    def test_control(self):
        a=control()
        self.assertEqual(len(a),68)
        self.assertEqual(sum(map(sum,a)),68*68//2)
        for matrix in [a,list(zip(*a))]:
            # 两个轴均含大量非周期边缘，不能只是把规则条纹改成另一方向。
            self.assertGreater(sum(x!=y for row in matrix for x,y in zip(row,row[1:])),500)
            for shift in range(1,35):
                self.assertNotEqual(matrix[:-shift],matrix[shift:])

    def test_offline(self):
        self.assertIn("connect-src 'none'",PAGE)
        self.assertNotRegex(PAGE,r"fetch\(|FileReader|XMLHttpRequest|navigator\.mediaDevices|<input|<img|https?://")


@unittest.skipUnless(NODE,"需要 Node.js 检查网页逻辑")
class Page(unittest.TestCase):
    def script(self,code):
        logic=PAGE.split('<script id="logic">')[1].split("</script>")[0]
        proc=subprocess.run([NODE,"-"],input=logic+"\n"+code,encoding="utf8",
                            capture_output=True,timeout=15)
        self.assertEqual(proc.returncode,0,proc.stderr)
        return json.loads(proc.stdout)

    def test_balance(self):
        result=self.script("""
const assert=require('node:assert/strict');
for(let j=0;j<2048;j++){
 const seed=Math.imul(4079837,j)>>>0;
 for(const m of ["pilot","formal"]){
   const v=plan(m,seed);
   assert.deepEqual(v,plan(m,seed));
   assert.equal(v.length,m==="pilot"?4:16);
   assert.equal(new Set(v.map(r=>r.id)).size,v.length);
   for(let i=0;i<v.length;i+=2){
      assert.equal(v[i].pair,v[i+1].pair);
      assert.equal(v[i].angle+v[i+1].angle,90);
      assert.equal(v[i].card,v[i+1].card)
   }
   const first=v.filter((r,k)=>!(k%2));
   assert.equal(first.filter(r=>!r.angle).length,v.length/4);
   if(m==="pilot"){assert.equal(first.filter(r=>r.card==="C").length,1);continue}
   for(const half of [first.slice(0,4),first.slice(4)]){
      assert.equal(half.filter(r=>r.angle===0).length,2);
      assert.equal(half.filter(r=>r.card==="C").length,1)
   }
   for(const angle of [0,90]){
      assert.equal(first.filter(r=>r.angle===angle&&r.card==="C").length,1);
      assert.equal(first.filter(r=>r.angle===angle&&r.card==="T").length,3)
   }
 }
}
console.log(JSON.stringify(true))
""")
        self.assertTrue(result)

    def test_thresholds(self):
        msg=self.script("""
function assess(a,b,issue,mode="formal"){
 const rows=plan(mode,23);let k=0;
 for(let i=0;i<rows.length;i+=2){
   const pair=rows.slice(i,i+2);
   if(pair[0].card==="C"){pair[0].mark=issue||"yes";pair[1].mark="yes";continue}
   for(const r of pair)r.mark=(k<a?r.angle===0:k<a+b?r.angle===90:true)?"yes":"no";
   k++
 }
 return summarize(rows,mode)[0]
}
console.log(JSON.stringify([assess(4,0),assess(0,4),assess(3,0),assess(5,1),assess(0,0),
assess(6,0,"no"),assess(6,0,"unclear"),assess(6,0,"pending"),assess(1,0,null,"pilot")]))
""")
        for fragment,value in zip(["竖纹","横纹","无结论","无结论","全绿","对照","存疑","待完成","试拍"],msg,strict=True):
            self.assertIn(fragment,value)

    def test_csv(self):
        data=self.script('console.log(JSON.stringify(csv(plan("formal",11),"formal","横机",11)))')
        self.assertTrue(data.startswith("\ufeff"))
        lines=data.splitlines()
        self.assertEqual(len(lines),17)
        self.assertEqual(len(set(line.split(",")[5] for line in lines[1:])),16)
        self.assertTrue(all(len(line.split(","))==11 for line in lines))
        self.assertTrue(all(line.endswith("待记") for line in lines[1:]))


if __name__=="__main__":
    unittest.main()
