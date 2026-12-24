"""Development only: shows what a test batch of FAKE resumes contains. Usage: look.py DATA_FOLDER [text in name] """
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src")]
from resume_extractor.security.vault import Vault  # noqa: E402
from resume_extractor.store.db import Store  # noqa: E402

d = Path(sys.argv[1]); v = Vault(d); v.unlock(); s = Store(d, v)
for b in s.batches():
    rs = [r for r in s.resumes(b["id"]) if r["result"]]
    print("batch", b["id"], b["state"], b["files"], "files", len(rs), "resumes", Counter(r["state"] for r in rs))
    why = Counter(f for r in rs for f in r["result"]["flags"])
    for r in rs:
        for k, x in r["result"]["fields"].items():
            why[f"{k}: {x['doubt']}"] += bool(x["doubt"])
        for key in ("jobs", "education"):
            for row in r["result"][key]:
                for k, x in row.items():
                    why[f"{key}.{k}: {x['doubt']}"] += bool(x["doubt"])
    print("reasons:", [(k, n) for k, n in why.most_common(20) if n])
    for r in rs:
        n = r["result"]["fields"]["full_name"]["value"]
        if len(sys.argv) > 2 and sys.argv[2].lower() in n.lower():
            print("==", n, {k: (x["value"], x["doubt"]) for k, x in r["result"]["fields"].items() if x["value"]})
            for t in s.page_texts(r["file"], r["first"], r["last"]):
                print("\n".join(("[link] " if ln.get("link") else "") + " ".join(w[0] for w in ln["w"]) for ln in t["lines"][:14]))
s.close()
