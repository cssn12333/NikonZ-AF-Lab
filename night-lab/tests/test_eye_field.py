"""Exercise the self-contained eye worksheet. No browser or photos are needed."""
from base64 import b64encode
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

DIR = Path(__file__).resolve().parents[1] / "examples/eye-field"
HTML = (DIR/"index.html").read_text("utf8")
DEMO = (DIR/"demo.csv").read_text("utf8")
HEADER = (DIR/"record.csv").read_text("utf8")
FIELDS = HEADER.rstrip().split(",")
LINES = DEMO.splitlines()[1:]
NODE = shutil.which("node")


def script(element):
    return re.search(r'<script[^>]*id="'+element+r'">(.*?)</script>', HTML, re.S)[1]


def changed(i=0, **updates):
    record = dict(zip(FIELDS, LINES[i].split(","), strict=True))
    if not set(updates) <= set(record):
        raise AssertionError("unknown test field")
    return ",".join({**record, **updates}.values())


def run_node(payload, action):
    bootstrap = r"""
const vm = require("node:vm");
const fs = require("node:fs");
const request = JSON.parse(fs.readFileSync(0,"utf8"));
const data = request.data;
const logic = request.logic;
const api = vm.runInNewContext(logic + "\nEyeField", {}, {timeout: 4000});
async function main(){
"""
    ending = r"""
}
main().then(out => process.stdout.write(JSON.stringify(out))).catch(err=>{
    process.stderr.write(String(err.stack)); process.exitCode=1;
});
"""
    request = dict(data=payload, logic=script("logic"))
    result = subprocess.run([NODE, "-e", bootstrap+action+ending], text=True,
                            input=json.dumps(request), capture_output=True, timeout=20,
                            encoding="utf8", cwd=DIR)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


class StaticPageTests(unittest.TestCase):
    def test_demo_matches_published_file_and_script_hashes(self):
        self.assertEqual(script("demo"), DEMO)
        self.assertEqual(DEMO.splitlines(keepends=True)[0], HEADER)
        self.assertIn("default-src 'none'", HTML)
        self.assertIn("connect-src 'none'", HTML)
        for name in ("logic", "ui"):
            sha = b64encode(sha256(script(name).encode()).digest()).decode()
            self.assertIn("'sha256-"+sha+"'", HTML)
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "fetch(", "XMLHttpRequest",
                    "sendBeacon", "localStorage", "sessionStorage", "http://", "https://",
                    "document.write", "eval(", "new Function(", "<img ", "<iframe "):
            self.assertNotIn(bad, HTML)


@unittest.skipUnless(NODE, "Node.js required for offline page logic")
class EyeFieldTests(unittest.TestCase):
    def test_full_demo(self):
        result = run_node(DEMO, "return api.report(data);")
        self.assertEqual(result["kind"], "synthetic")
        self.assertEqual([result[k] for k in ("registered","photos","noShot","unknownShot","missing")],
                         [16, 15, 1, 0, 0])
        s, a, w, d = result["groups"][0]["byMode"]
        self.assertEqual([x["mode"] for x in (s,a,w,d)], ["S","A","W","D"])
        self.assertEqual([(x["g"]["total"],x["g"]["judged"],x["g"]["soft"]) for x in (s,a,w,d)],
                         [(2,2,0),(2,2,0),(4,3,2),(1,1,0)])
        self.assertEqual((w["g"]["mild"],w["g"]["strong"],w["greenBlink"],w["greenLashSharp"]),
                         (1,1,1,2))
        self.assertEqual((w["greenReplay"]["O"],w["replayT"]["soft"],w["replayT"]["judged"]),
                         (1,1,2))
        self.assertEqual((a["point"]["O"],a["point"]["F"],a["otherGreen"],a["all"]["soft"]),
                         (1,1,1,1))
        self.assertEqual((d["noShot"],d["point"]["TO"],d["point"]["B"]), (1,1,1))
        self.assertEqual((s["sync"]["CODE"],s["n"]["soft"],s["all"]["soft"]), (1,1,2))

    def test_blank_schedule_utf8_bom_and_quoted_columns(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerows(csv.reader(io.StringIO(DEMO)))
        result = run_node("\ufeff"+buffer.getvalue(), "return [api.blank(),api.report(data).registered];")
        rows = list(csv.DictReader(io.StringIO(result[0])))
        self.assertEqual(result[1], 16)
        self.assertEqual(len(rows), 16)
        self.assertEqual(list(rows[0]), FIELDS)
        self.assertEqual("".join(row["mode"] for row in rows), "SADWAWSDWDASDSWA")
        self.assertTrue(all(row["kind"]=="real" and not any(row[k] for k in FIELDS[4:]) for row in rows))

    def test_groups_are_not_pooled_or_silently_completed(self):
        source = HEADER+"\n".join([changed(3),changed(3,f_number="1.40"),
                                  changed(3,a1="F"),changed(3,target="R"),changed(3,a1="FR"),
                                  changed(12,shot="U")])
        result = run_node(source, "return api.report(data);")
        self.assertEqual(len(result["groups"]), 5)
        self.assertEqual(result["missing"], 5*16-6)
        self.assertEqual(result["unknownShot"], 1)
        self.assertEqual(result["groups"][0]["f_number"], "1.4")
        for group in result["groups"]:
            self.assertEqual(group["byMode"][2]["g"]["soft"], 1)
            self.assertEqual(group["byMode"][3]["g"]["judged"], 0)

    def test_denominator_partitions(self):
        # Four trials per mode, all users' fields are synthetic.
        updates = [
            dict(view="HIDE",iris="U"),dict(view="SMEAR",iris="U"),
            dict(view="U",iris="U"),dict(color="U"),
            dict(sync="GAP",point="U",color="U"),dict(sync="CODE",point="U",color="U"),
            dict(point="U",color="U"),dict(point="F",color="U"),
            dict(point="O",color="N"),dict(point="O",color="G"),
            dict(point="TO",color="U"),dict(point="B",color="U"),
            dict(view="BLINK",iris="U"),dict(replay="N"),dict(replay="M"),dict(replay="U")]
        rows = []
        for i,update in enumerate(updates):
            values = dict(zip(FIELDS[7:],LINES[0].split(",")[7:]))
            rows.append(changed(i,**{**values,**update}))
        result = run_node(HEADER+"\n".join(rows), "return api.report(data);")
        for mode in result["groups"][0]["byMode"]:
            self.assertEqual(sum(mode["sync"].values()), mode["photos"])
            self.assertEqual(sum(mode["view"].values()), mode["photos"])
            self.assertEqual(sum(mode["point"].values()), mode["sync"]["OK"])
            self.assertEqual(sum(mode["targetColor"].values()), mode["point"]["T"])
            self.assertEqual(sum(mode["greenReplay"].values()), mode["g"]["total"])
            self.assertEqual(mode["g"]["judged"]+mode["g"]["unknown"], mode["g"]["total"])
            self.assertEqual(mode["g"]["sharp"]+mode["g"]["soft"], mode["g"]["judged"])

    def test_invalid_inputs_stop(self):
        rows = ["",HEADER,HEADER.replace("slot","block")+LINES[0],HEADER+LINES[0]+",extra",
                HEADER+LINES[0]+"\n"+changed(f_number="1.80"),HEADER+LINES[0]+"\n"+changed(1,kind="real"),
                HEADER+LINES[0]+"\n\n"+LINES[1],HEADER+"x"*270000]
        for fields in [dict(kind="data"),dict(mode="A"),dict(block="5"),dict(slot="0"),dict(shot="0"),
                       dict(target="left"),dict(iris="U"),dict(view="BLINK"),dict(color="U",sync="CODE"),
                       dict(sync="GAP",point="U"),dict(point="TO"),dict(point="F"),dict(point="B"),
                       dict(point="U"),dict(other="3"),dict(lashes=""),dict(a1="X"),dict(replay="G"),
                       dict(f_number="-1"),dict(f_number="1e4"),dict(f_number="NaN"),dict(f_number="0"),
                       dict(mode="<script>private</script>"),dict(mode="=private"),dict(target="\\x00")]:
            rows.append(HEADER+changed(**fields))
        errors = run_node(rows, r"""
return data.map(value=>{
 try {api.report(value); return false;}
 catch(e){return e instanceof api.Invalid ? e.message : false;}
});
""")
        self.assertTrue(all(errors))
        self.assertFalse(any("private" in msg for msg in errors))
        self.assertIn("第 3 行", errors[4])

    def test_dom_controls_clear_errors_and_slow_reads(self):
        outcome = run_node(dict(ui=script("ui"),demo=DEMO,ids=re.findall(r'\bid="([\w-]+)"',HTML)), r"""
const check = require("node:assert/strict");
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.value="";this.files=[];this.text="";}
 get textContent(){return this.text+this.children.map(c=>c.textContent).join(" ");}
 set textContent(v){this.text=String(v);this.children=[];}
 setAttribute(){}
 append(...children){this.children.push(...children);}
 replaceChildren(...children){this.text="";this.children=children;}
 scrollIntoView(){}
 click(){this.clicked=true;}
 remove(){}
}
const ids=Object.fromEntries(data.ids.map(id=>[id,new Element(id)]));
ids.demo.textContent=data.demo;
const document={getElementById:id=>ids[id],createElement:tag=>new Element(tag),body:new Element("body")};
let download;
const context={document,TextDecoder,URL:{createObjectURL:blob=>{download=blob.text;return "blob:test";}},
 Blob:class{constructor(arr){this.text=arr.join("");}},setTimeout:()=>{}};
vm.runInNewContext(logic+"\n"+data.ui, context, {timeout:4000});
function file(bytes,name="private_filename.csv"){
 ids.file.files=[{name,size:bytes.length,arrayBuffer:async()=>bytes}];
 return ids.file.onchange();
}
check.equal(ids.cards.children.length,4);
check.ok(ids.cards.children[2].textContent.includes("2 / 3"));
check.ok(ids.source.textContent.includes("内置合成"));
ids.template.onclick(); check.equal(download,api.blank());
ids.pick.onclick(); check.ok(ids.file.clicked);
ids.help.onclick(); check.ok(ids.instructions.open);
const [head,line]=data.demo.split("\n");
const real=line.replace("synthetic","real");
await file(Buffer.from([head,real,real.replace("1.8","1.4")].join("\n")));
check.ok(ids.source.textContent.includes("real"));
check.equal(ids.condition.children.length,2);
check.ok(ids.condition.children[0].textContent.includes("1.4"));
ids.condition.value="1"; ids.condition.onchange();
check.ok(ids.condition.children[1].textContent.includes("1.8"));
check.ok(ids.cards.children[1].textContent.includes("不可估"));
check.equal(ids.incomplete.hidden,false);
for(const bytes of [Buffer.from(head+"\nprivate"),Buffer.from([255,255]),Buffer.alloc(262145)]){
 await file(bytes);
 check.ok(ids.result.hidden);
 check.equal(ids.cards.children.length,0);
 check.equal(ids.source.className,"error");
 check.ok(!ids.note.textContent.includes("private"));
}
await file(Buffer.from(data.demo),"not_photo.nef"); check.ok(ids.result.hidden);
await file(Buffer.from(data.demo)); check.ok(ids.source.textContent.includes("本地合成"));
let finish;
ids.file.files=[{name:"delayed.csv",size:100,arrayBuffer:()=>new Promise(done=>{finish=done;})}];
const waiting=ids.file.onchange();
ids.clear.onclick(); finish(Buffer.from(data.demo)); await waiting;
check.ok(ids.result.hidden);
check.equal(ids.cards.children.length,0);
ids.example.onclick();check.equal(ids.result.hidden,false);
check.ok(ids.source.textContent.includes("内置合成"));
return true;
""")
        self.assertTrue(outcome)


if __name__ == "__main__":
    unittest.main()
