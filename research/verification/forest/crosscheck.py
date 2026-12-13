"""Offline audit of the selected eye in public metadata. No images or upstream modules."""
import hashlib
import json
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

import argparse

B = "benchmark/1000/"
REV = "e448bc11ad3d65b71c721482e33cc94fafb5ab5b"
LIMITS = {"eye":600, "head":500, "bird":400}
SLOTS = {0:"bird", 1:"head", 2:"eye", 3:"eye", 4:"bird", 5:"auxiliary"}


def load(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"), parse_float=D)


def index(*names):
    out = {}
    for name in names:
        for line in (ROOT/name).read_text(encoding="utf-8").splitlines():
            row = json.loads(line, parse_float=D)
            assert row["image_id"] not in out
            out[row["image_id"]] = row
    return out


def data():
    # Pin the two manifests and the independent target counts; allow a checkout with CRLF.
    for key,expected in {'benchmark/v1/lock.json': 'ef1f060d27efbc2dad567599dbabd250a47f8d0ba4606ccd181b14bac6aeac89',
                          'benchmark/1000/lock.json': 'bd4c900da27a3da9787793a4ad15bd34889b4b7eabc052e126dac0807d0d9052',
                          'benchmark/1000/firmware-composite-af-v3.json': '579397689c4161c77c7b9ce898fc1049d9f294930e5b4b3e64c5bc53137eef07'}.items():
        assert hashlib.sha256((ROOT/key).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected,key
    hard, ordinary = load("benchmark/v1/lock.json"), load(B+"lock.json")
    hashes = {**hard["source_sha256"], **{B+k:v for k,v in ordinary["sha256"].items()},
              "benchmark/500/cohort.json":ordinary["hard_cohort_sha256"]}
    for name, digest in hashes.items():
        assert hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    selected = load("benchmark/500/cohort.json")["image_ids"]
    labels, diff = index(hard["labels"]), index(hard["first_pass"])
    raw = index(*hard["native_predictions"])
    refs = {}
    for key in selected:
        gt, log, p = labels[key], diff[key], raw[key]
        assert log["confirmed"] and log["review_status"]=="confirmed" and gt["in_queue"]
        assert all(gt[f] == log[f] for f in ("items","revision","presence","annotation_image"))
        assert p["input_sha256"] == gt["annotation_image"]["input_chw_u8_sha256"]
        cand = [(SLOTS[c["class_slot"]], c["native_integer_score"], c["box_input_xyxy"])
                for c in p["candidates"]]  # keep original positions, including auxiliary
        refs[key]=(gt["items"],cand,log["diff"])
    cases = index(B+"ordinary-manifest.jsonl")
    lab, stock = index(B+"ordinary-labels.jsonl"), index(B+"ordinary-firmware.jsonl")
    assert len(refs)==len(cases)==500 and cases.keys()==lab.keys()==stock.keys() and not refs.keys() & cases.keys()
    assert len({raw[k]["input_sha256"] for k in refs} | {v["input_sha256"] for v in cases.values()})==1000
    other = {}
    for key, rec in cases.items():
        assert rec["input_sha256"]==lab[key]["input_sha256"]==stock[key]["input_sha256"]
        assert lab[key]["presence"]=="present"
        cand = [(c["kind"], c["score"]*1000, c["box_xyxy"]) for c in stock[key]["candidates"]]
        other[key]=(lab[key]["items"],cand,None)
    return {"hard":refs, "ordinary":other}


def center(box):
    return (D(box[0]+box[2])/2, D(box[1]+box[3])/2)


def hits(candidate, eyes):
    result=[]
    for item in eyes:
        xy = item["point_xy"] if "point_xy" in item else center(item["box_xyxy"])
        dist2 = sum((u-v)**2 for u,v in zip(xy, center(candidate[2])))
        if dist2<=16:
            result.append((dist2, item["id"], item.get("box_xyxy")==candidate[2],
                           "point" if "point_xy" in item else "box"))
    return sorted(result)


def supported(candidate,items):
    x,y = center(candidate[2])
    return bool(hits(candidate, [e for e in items if e["kind"]=="eye"]) or any(
        a<=x<=b and c<=y<=d for e in items if e["kind"] in ("bird","head")
        for a,c,b,d in [e["box_xyxy"]]))


def evaluate(name, records):
    counts = Counter()
    for key, (items,cand,diff) in records.items():
        eyes = [s for s in items if s["kind"]=="eye"]
        shapes = {"point" if "point_xy" in e else "box" for e in eyes}
        shape_group = "_".join(sorted(shapes)) if shapes else "none"
        counts["frames_"+shape_group] += 1
        counts["eye_labelled_images"] += bool(eyes)
        counts["multiple_eyes_images"] += len(eyes)>1
        if diff is not None:
            counts["empty_unchanged_field"] += not diff["unchanged"]
        for e in eyes:
            tag = e["id"]
            shape = "box" if "box_xyxy" in e else "point"
            counts["labels_"+tag[0]+"_"+shape] += 1
            if shape == "box":
                matches = [i for i,(kind,value,box) in enumerate(cand) if kind=="eye" and box==e["box_xyxy"]]
                counts["label_box_equal_to_any_native_eye"] += bool(matches)
                if tag.startswith("p"):
                    counts["p_box_equal_same_index"] += int(tag[1:]) in matches
                    counts["p_box_index_out_of_export"] += int(tag[1:])>=len(cand)
                if diff is not None and matches:
                    assert matches==[int(tag[1:])] and tag.startswith("p")
                    assert not any(a["id"]==tag for field in ["added","removed","changed"] for a in diff[field])
        eligible=[(i,c) for i,c in enumerate(cand) if c[0] in LIMITS and c[1]>=LIMITS[c[0]]]
        if not eligible:
            counts["selected_none"] += 1
            continue
        ranked = sorted(eligible, key=lambda ic: (list(LIMITS).index(ic[1][0]),-ic[1][1],ic[0]))
        ix, pick = ranked[0]
        kind = pick[0]
        counts["selected_"+kind] += 1
        counts["supported"] += supported(pick,items)
        counts["selected_eye_"+shape_group+"_frames"] += kind=="eye"
        top = [(i,c) for i,c in eligible if c[:2]==pick[:2]]
        if len(top)>1:
            counts["ties_"+kind] += 1
        if kind!="eye":
            continue
        hh = hits(pick,eyes)
        counts["selected_eye_multiple_candidates"] += sum(c[0]=="eye" for _,c in eligible)>1
        counts["selected_eye_multiple_labels"] += len(eyes)>1
        counts["selected_eye_unassessed"] += not eyes
        counts["selected_eye_miss"] += bool(eyes and not hh)
        if not hh and any(hits(c,eyes) for _,c in eligible if c[0]=="eye"):
            counts["any_pass_eye_hits_but_selected_misses"] += 1
        if not hh:
            continue
        counts["hit4"] += 1
        counts["hit_frame_"+shape_group] += 1
        counts["hit_multiple_labels_available"] += len(eyes)>1
        counts["hit_multiple_matches"] += len(hh)>1
        counts["hit_first_label_would_miss"] += not hits(pick,eyes[:1])
        counts["hit_exact_box"] += any(h[2] for h in hh)
        counts["hit_with_zero_distance"] += hh[0][0]==0
        counts["hit_at_4px"] += hh[0][0]==16
        counts["hit_"+hh[0][1][0]+"_"+hh[0][3]] += 1
        if any(h[2] for h in hh):
            counts["hit_exact_box_same_index"] += any(h[2] and h[1]=="p"+str(ix) for h in hh)
            counts["hit_exact_box_id_out_of_export"] += any(h[2] and int(h[1][1:])>=len(cand) for h in hh)
    ref = load(B+"firmware-composite-af-v3.json")["firmware"]["cohorts"][name]["guidance"]
    for k,a in [("supported","supported"),("hit4","labelled_eye_hit_4px"), ("eye_labelled_images","labelled_eye_frames"),
                ("selected_eye_miss","labelled_eye_selected_miss_4px"),
                ("selected_eye_unassessed","eye_selected_unassessed")]:
        assert counts[k]==ref[a]
    return dict(sorted(counts.items()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so verification assertions are active")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,help=f"Forest Bird source directory at {REV}")
    ROOT=parser.parse_args().source
    print(json.dumps({k:evaluate(k,v) for k,v in data().items()}, indent=2))
