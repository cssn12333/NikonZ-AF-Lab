import csv, hashlib, json, unittest
from pathlib import Path
import numpy as np
from afnight.rows import (HERE, blocks, residual, metrics, rotate_test, gate, sources,
                          digest, Z5)
from afnight.raw_dither import states, prediction, stats, tiff
from afnight.row_replica import compare, parse_pgm


class RawRows(unittest.TestCase):
    def test_positions(self):
        raw=np.broadcast_to(np.arange(96)[:,None],(96,144))
        tiles=blocks(raw)
        self.assertEqual(tiles.shape,(2,3,6,384))
        for r in range(6):
            for k in range(2):
                self.assertTrue(np.all(tiles[k,:,r]%6==r))
        with self.assertRaises(ValueError):blocks(raw[:60])

    def test_insert(self):
        rng=np.random.default_rng(90)
        image=rng.integers(700,2500,size=(768,768),dtype=np.uint16)
        flat=residual(image,500,16383)
        self.assertLess(abs(metrics(flat)[0]).max(),.035)
        # Same-color row 4 corresponds to row 9 in the odd-row mosaic plane.
        A=image[4::6]
        A[:,1:-1]=(A[:,:-2]+A[:,2:]+2*A[:,1:-1])//4
        data=residual(image,500,16383)
        m,n,_=metrics(data)
        self.assertEqual(int(np.argmin(m)),4)
        self.assertEqual(data['grid'],(15,15))
        p=rotate_test(data,4,123,True,1024)['tail']
        self.assertTrue(gate(len(data['contrast']),True,100*(1-np.exp(m[4])),n[4],p))
        self.assertFalse(gate(100,True,10,60,.01))
        self.assertTrue(gate(100,True,10,60.01,.01))

    def test_rejections(self):
        for z in [0,1100,16383]:
            data=residual(np.full((190,190),z,np.uint16),500,16383)
            with self.assertRaises(ValueError):metrics(data)
        with self.assertRaises(ValueError):residual(np.zeros((90,90)),100,900)

    def test_outputs(self):
        meta=json.loads((HERE/'result.json').read_text('utf8'))
        self.assertEqual(meta['code'],digest(HERE.parents[1]/'afnight/rows.py'))
        self.assertEqual(meta['plan'],digest(HERE/'protocol.json'))
        self.assertEqual(meta['phase'],9)
        self.assertEqual(set(sources()),{7744,7745,7746,898,3582,4160,6885})
        with (HERE/'primary.csv').open(encoding='utf8') as f:rows=list(csv.DictReader(f))
        with (HERE/'bands.csv').open(encoding='utf8') as f:bands=list(csv.DictReader(f))
        for r in rows:
            parts=[q for q in bands if q['id']==r['id']]
            count=sum(int(q['n']) for q in parts)
            agg=sum(float(q['phase_'+r['tested']]) for q in parts)
            self.assertEqual(count,int(r['retained']))
            self.assertAlmostEqual(100*(1-np.exp(agg/count)),float(r['reduction_pct']),places=5)
            if int(r['id']) in Z5:self.assertEqual(r['passed'],'True')
        with (HERE/'holdout.csv').open(encoding='utf8') as f:hold=list(csv.DictReader(f))
        self.assertEqual([r['file'] for r in hold if r['passed']=='False'],['PB-01.nef'])
        self.assertEqual([r['best'] for r in hold],['9']*4)


class Decoder(unittest.TestCase):
    def test_modular_state(self):
        for seed in (1,2**24-1,0,2057):
            seq=np.concatenate(list(states(seed,67051)))
            s=seed
            for i in range(len(seq)):
                if seq[i]!=s:self.fail(str(i))
                s=15700*(s&65535)+(s>>16)
        with self.assertRaises(ValueError):list(states(2**24,2))

    def test_edges(self):
        a=np.array([[0,1,2,16382,16383]],np.uint16)
        out=prediction(a,0)
        np.testing.assert_array_equal(out,[[0,0,1,16381,16383]])
        self.assertEqual(stats(a,out,0)['remaining'],0)
        self.assertEqual(compare(a,out)['mismatched'],3)
        self.assertFalse(compare(a,a.T)['exact'])
        self.assertEqual(int(prediction(np.array([[8191]],np.uint16),1536)[0,0]),8191)
        self.assertEqual(int(prediction(np.array([[8191]],np.uint16),1535)[0,0]),8190)

    def test_pgm(self):
        np.testing.assert_array_equal(parse_pgm(b'P5 2 1 65535\n\x00\x01\x01\x00'),[[1,256]])
        with self.assertRaises(ValueError):parse_pgm(b'P5 1 1 65535\n\x01')
        with self.assertRaises(ValueError):parse_pgm(b'P6 1 1 255\n\x01')
        with self.assertRaises(ValueError):tiff(b'jpegxxxx')

    def test_decoder_totals(self):
        def read(stem):
            with (HERE/(stem+'.csv')).open(encoding='utf8') as f:return list(csv.DictReader(f))
        compare_rows={r['file']:r for r in read('decoders')}
        self.assertEqual(len(compare_rows),11)
        sample=read('prediction')
        self.assertEqual(len(sample),11)
        for r in sample:
            d=compare_rows[r['file']]
            self.assertEqual(int(r['pixels']),int(r['equal'])+int(r['one_lower'])+int(r['other']))
            self.assertEqual(int(d['mismatched']),int(r['one_lower'])+int(r['other']))
            self.assertEqual(int(r['remaining']),0)
            self.assertGreater(int(r['wrong_seed_errors']),0)


if __name__=='__main__':unittest.main()
