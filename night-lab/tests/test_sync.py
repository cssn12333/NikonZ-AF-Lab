"""Offline checks for the direct clock and surrounding-colour ledger."""
import unittest,subprocess,shutil
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]/'examples/sync'


@unittest.skipUnless(shutil.which('node'),'needs local node for JS verification')
class Board(unittest.TestCase):
    def js(self,s):
        cmd="""const b=require('./board.js'),a=require('node:assert/strict'),n=i=>b.number('07',i);"""+s
        r=subprocess.run(['node','-e',cmd],cwd=HERE,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(r.returncode,0,r.stderr)

    def test_check(self):
        self.js("""
        let ids=new Set();
        for(let i=0;i<100;i++)for(let j=0;j<400;j++){
          let t=b.two(i),s=b.number(t,j);
          a.deepEqual(b.decode(s),{run:t,n:j}); ids.add(s);
          for(let k=0;k<s.length;k++)for(const d of '0123456789X')
            if(d!==s[k])a.equal(b.decode(s.slice(0,k)+d+s.slice(k+1)),null);
        }
        a.equal(ids.size,40000); a.equal(b.number('01',0),'010008');
        a.equal(b.number('01',1),'010012');
        a.throws(()=>n(1000));a.throws(()=>n(-1));a.throws(()=>b.number('1',123));
        """)

    def test_edges(self):
        self.js("""
        const seq=(x,y,z)=>[n(1)+' '+x,n(2)+' '+y,n(3)+' '+z].join('\\n');
        let score=(x,y,z)=>b.analyze(seq(x,y,z),'A '+n(2)+' S',true).rows[0].match;
        a.equal(score('RG','GG','GR'),'G');
        a.equal(score('GR','RR','RG'),'R');
        a.equal(score('GG','G','R'),'U');a.equal(score('GG','G','U'),'U');
        a.equal(score('R','GGG','G'),'U');a.equal(score('U','GGG','G'),'U');
        a.equal(score('G','GUG','G'),'U');a.equal(score('G','GRG','G'),'U');
        const board=seq('G','G','G');
        const labels=[n(1),n(2),n(3),'?',n(5)].map((x,i)=>'A'+i+' '+x+' B').join('\\n');
        a.deepEqual(b.analyze(board,labels,true).rows.map(q=>q.match),['U','G','U','U','U']);
        a.equal(b.analyze(board,labels,false).tally.U.B,5);
        a.equal(b.analyze(n(0)+' G\\n'+n(2)+' G\\n'+n(3)+' G',labels,true).tally.U.B,5);
        """)

    def test_bad_sequences(self):
        self.js("""
        a.throws(()=>b.timeline('12345 G'));
        a.throws(()=>b.timeline(n(2)+' G\\n'+n(1)+' R'));
        a.throws(()=>b.timeline(n(2)+' G\\n'+n(2)+' R'));
        a.throws(()=>b.timeline(n(2)+' G\\n'+b.number('08',3)+' G'));
        a.throws(()=>b.readPhotos('A ? B\\nA ? S',''));
        for(const label of ['=SUM()', '+10','@go','-7'])a.throws(()=>b.readPhotos(label+' ? S',''));
        a.throws(()=>b.readPhotos('A '+n(2)+' S','11'));
        a.throws(()=>b.analyze('','',true));
        """)

if __name__=='__main__':unittest.main()
