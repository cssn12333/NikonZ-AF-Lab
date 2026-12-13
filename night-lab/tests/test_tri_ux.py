"""复核三卡网页的提示、示例同步和独立摆位页。"""
import csv
from dataclasses import asdict
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from afnight.tri_session import classify_all
from afnight.tri_target import Setup
from afnight.tri_ux import add_planner

BASE = Path(__file__).resolve().parents[1]
DEMO = BASE / "examples/tri-demo"
REPORT = (BASE / "afnight/tri_session.html").read_text("utf8")
NODE = shutil.which("node")


def custom(folder):
    shutil.copyfile(BASE / "examples/tri-target/print.html", folder / "print.html")
    setup = Setup(85, 4, 1.5)
    rows = [{**asdict(setup), **card} for card in setup.cards()]
    with (folder / "distances.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return add_planner(folder)


def execute(page, checks, prelude=""):
    # 只在内存中运行随附网页脚本。记录 DOM 实际接收的字样，不加载外部页面。
    script = page.split("<script>")[-1].split("</script>")[0]
    stub = """
function element(){
  return {style:{setProperty(){}},children:[],textContent:"",
    get valueAsNumber(){return Number(this.value)},checkValidity(){return true},
    append(...items){this.children.push(...items)},replaceChildren(){this.children=[];this.textContent=""},
    insertCell(){let x=element();this.append(x);return x},
    insertRow(){return this.insertCell()},createTHead(){return this.insertCell()},createTBody(){return this.insertCell()}};
}
const nodes={},document={getElementById:id=>nodes[id]??=element(),createElement:element,addEventListener(){}};
"""
    raw = subprocess.run([NODE, "-"], input=stub + prelude + script + "\n" + checks,
                         capture_output=True, encoding="utf8", timeout=10)
    if raw.returncode:
        raise AssertionError(raw.stderr)
    return json.loads(raw.stdout)


class TestPages(unittest.TestCase):
    def test_demo_uses_current_template(self):
        text = (DEMO / "index.html").read_text("utf8")
        before, after = REPORT.split("@@DATA@@")
        self.assertTrue(text.startswith(before) and text.endswith(after))
        data = json.loads(text[len(before):-len(after)])
        for row in data["rows"]:
            row.pop("chips", None)
        self.assertEqual(data, json.loads((DEMO / "readings.json").read_text("utf8")))

    def test_local_planner(self):
        with tempfile.TemporaryDirectory() as folder:
            path = custom(Path(folder))
            page = path.read_text("utf8")
            self.assertNotIn('href="../', page)
            self.assertIn('href="distances.csv"', page)
            self.assertIn('href="print.html"', page)
            self.assertRegex(page, 'id="d"[^>]+value="1.5"')
            self.assertIn("760 px", page)
            with self.assertRaises(FileExistsError):
                add_planner(Path(folder))

    @unittest.skipUnless(NODE, "需要 Node.js 执行摆位页脚本")
    def test_planner_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            page = custom(Path(folder)).read_text("utf8")
        inputs = re.findall('<input [^>]*id="(f|n|d|b|step)"[^>]*value="([^"]+)"', page)
        init = "".join(f'document.getElementById("{k}").value={float(v)};\n' for k,v in inputs)
        answers = execute(page, """
const first=$("error").textContent;
$("d").value=3;render();
console.log(JSON.stringify([first,$("error").textContent,...[720,720.1,760,760.1].map(sizeWarning)]));
""", init)
        self.assertIn("拒判", answers[0])
        self.assertEqual(answers[1:3], ["",""])
        self.assertIn("建议", answers[3])
        self.assertNotIn("拒判", answers[4])
        self.assertIn("拒判", answers[5])

    @unittest.skipUnless(NODE, "需要 Node.js 执行方向页脚本")
    def test_single_frame_and_table(self):
        for flag in (None, "weak_texture", "weak_frame", "weak_match", "undersampled", "noise"):
            with self.subTest(flag=flag):
                rows = json.loads((DEMO / "readings.json").read_text("utf8"))["rows"]
                if flag:
                    rows[0]["flags"] = [flag]
                report = classify_all(rows, synthetic=True)
                idx = next(i for i,r in enumerate(rows) if r["file"] == "SYN_13.png")
                self.assertEqual(rows[idx]["guarded"],"near")
                init = 'document.getElementById("data").textContent=' + json.dumps(json.dumps(report)) + ';'
                data = execute(REPORT, """
view(scope.findIndex(r=>r.file==="SYN_13.png"));
const single=["mainLabel","info","reason","idx"].map(id=>$(id).textContent);
const tableRow=$("all").children[1].children.find(r=>r.children[0].textContent==="SYN_13.png");
console.log(JSON.stringify([single,tableRow.children.map(v=>v.textContent),$("cards").children[0].children[1].textContent]));
""", init)
                single, table, ratio = data
                self.assertEqual([single[0], single[2]], table[3:5])
                if flag in (None, "noise"):
                    self.assertEqual(single[0], "偏向近卡")
                    self.assertNotEqual(table[2], "—")
                else:
                    self.assertEqual(single[0], "未知")
                    self.assertIn("停用", single[2])
                    self.assertNotIn("通过", str(data))
                    self.assertNotIn("偏向", str(data))
                    self.assertEqual((table[2],single[3],ratio), ("—","方向指数　—","比值 —"))


if __name__=="__main__":
    unittest.main()
