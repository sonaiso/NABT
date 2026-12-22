"""One offline check. No approval, action or gateway output."""
import hashlib
import json
from pathlib import Path
from controls import controls
from evaluate import full,get
from transfer import test
from adjudicate import D

def main():
    if not __debug__:
        raise RuntimeError("Run with asserts enabled")
    for fn in ("seal.sha256","revision.sha256"):
        for line in (D/fn).read_text().splitlines():
            h,file=line.split()
            assert hashlib.sha256((D/file).read_bytes()).hexdigest()==h
    report,records=full()
    assert report==get("results") and records==get("records")
    assert test()==get('transfer')
    assert json.loads(json.dumps(controls()))==get('controls')
    print(json.dumps({"authority":"NONE","primary":report["holdout"]["scope"],
           "fresh_after_revision":get("transfer")["extra"]["revision"],
           "controlled_pairs":len(get("controls")["paired"])},indent=2))
if __name__=='__main__':main()
