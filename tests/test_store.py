import threading
import time

import pytest
from resume_extractor.security.vault import Vault, VaultError
from resume_extractor.store.db import Store, erase

SECRET = "Zebulon Quixworth zebulon.q@example.com +91 98765 00000"


def test_many_threads_never_lose_a_file(store):
    """Regression: rows were fetched outside the lock, so a reader could get None for a file that was there."""
    bid = store.new_batch("b")
    ids = [store.add_file(bid, "pdf", {"name": f"f{i}.pdf"}, b"x" * 40_000) for i in range(80)]
    bad = []

    def work(part):
        try:
            for _ in range(12):
                for f in part:
                    if store.file_data(f) is None:
                        bad.append(f)
                    store.add_page(f, 0, {"lines": []}, b"y" * 5000)
                    store.file_state(f, "read", pages=1)
                    if len(store.page_texts(f)) != 1:
                        bad.append(f)
        except Exception as e:
            bad.append(repr(e))
    ts = [threading.Thread(target=work, args=(ids[i::8],)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert bad == []


def test_nothing_readable_on_disk(tmp_path, store):
    bid = store.new_batch(SECRET)
    fid = store.add_file(bid, "pdf", {"name": SECRET + ".pdf"}, SECRET.encode() * 50)
    store.add_page(fid, 0, {"lines": [{"w": [[SECRET]]}]}, SECRET.encode() * 50)
    store.set_resumes(bid, fid, [(0, 0)])
    store.save_result(store.resumes(bid)[0]["id"], {"fields": {"full_name": SECRET}}, "done")
    for p in tmp_path.iterdir():
        raw = p.read_bytes()
        for part in ("Zebulon", "Quixworth", "zebulon.q", "98765"):
            assert part.encode() not in raw and part.encode("utf-16-le") not in raw, p.name
    assert store.resumes(bid)[0]["result"]["fields"]["full_name"] == SECRET


def test_records_cannot_be_swapped(store):
    bid = store.new_batch("b")
    a, b = (store.add_file(bid, "pdf", {"name": n}, n.encode()) for n in ("a", "b"))
    store._run("UPDATE files SET data=(SELECT data FROM files WHERE id=?) WHERE id=?", (a, b))
    with pytest.raises(VaultError):
        store.file_data(b)


def test_tampering_is_noticed(store):
    bid = store.new_batch("b")
    fid = store.add_file(bid, "pdf", {"name": "a"}, b"hello")
    blob = bytearray(store._one("SELECT data FROM files WHERE id=?", (fid,))["data"])
    blob[-1] ^= 1
    store._run("UPDATE files SET data=? WHERE id=?", (bytes(blob), fid))
    with pytest.raises(VaultError):
        store.file_data(fid)


def test_delete_and_auto_delete(store):
    old, new = store.new_batch("old"), store.new_batch("new")
    for b in (old, new):
        store.add_page(store.add_file(b, "pdf", {"name": "x"}, b"x"), 0, {"lines": []}, b"i")
    store._run("UPDATE batches SET created=? WHERE id=?", (time.time() - 40 * 86400, old))
    assert store.delete_older_than(30) == 1
    assert [b["id"] for b in store.batches()] == [new]
    assert store._one("SELECT COUNT(*) c FROM files")["c"] == 1 and store._one("SELECT COUNT(*) c FROM pages")["c"] == 1


def test_erase_removes_data_and_key(tmp_path, store):
    store.new_batch("b")
    store.close()
    erase(tmp_path, store.vault)
    assert list(tmp_path.iterdir()) == []
    store._open = lambda: None


def test_splitting_again_keeps_finished_resumes(store):
    bid = store.new_batch("b")
    fid = store.add_file(bid, "pdf", {"name": "x"}, b"x")
    store.set_resumes(bid, fid, [(0, 1), (2, 3)])
    first = store.resumes(bid)[0]
    store.save_result(first["id"], {"fields": {}}, "done")
    store.set_resumes(bid, fid, [(0, 1), (2, 2), (3, 3)])
    rows = store.resumes(bid)
    assert [(r["first"], r["last"], r["state"]) for r in rows] == [(0, 1, "done"), (2, 2, "new"), (3, 3, "new")]


def test_passcode(tmp_path):
    v = Vault(tmp_path)
    v.create()
    sealed = v.seal(b"data", "x")
    v.set_passcode("correct horse")
    v.lock()
    with pytest.raises(VaultError):
        v.open(sealed, "x")
    assert v.has_passcode() and not v.unlock("wrong one") and not v.unlock(None) and not v.unlocked
    assert v.unlock("correct horse") and v.open(sealed, "x") == b"data"
    with pytest.raises(VaultError):
        v.set_passcode("123")
    v.remove_passcode()
    v.lock()
    assert v.unlock() and v.open(sealed, "x") == b"data"


def test_key_file_is_useless_without_windows(tmp_path):
    """The key on disk is only the DPAPI-wrapped form; the raw key must not appear."""
    v = Vault(tmp_path)
    v.create()
    raw = bytes(v._key)
    import base64
    assert raw not in v.path.read_bytes() and base64.b64encode(raw) not in v.path.read_bytes()


def test_store_opens_again(tmp_path, vault):
    s = Store(tmp_path, vault)
    b = s.new_batch("keep me")
    s.close()
    v2 = Vault(tmp_path)
    v2.unlock()
    s2 = Store(tmp_path, v2)
    assert s2.batches()[0]["info"]["name"] == "keep me" and s2.batches()[0]["id"] == b
    s2.close()


def test_no_copy_of_the_old_key_file(tmp_path, monkeypatch):
    """Regression: after setting a passcode, the older key file without one could still have been recovered from the disk."""
    from resume_extractor.security import vault as V
    v = Vault(tmp_path)
    v.create()
    before, seen = v.path.read_bytes(), []
    real = V._shred
    monkeypatch.setattr(V, "_shred", lambda p: (seen.append(p.read_bytes()) if p.exists() else None, real(p))[1])
    v.set_passcode("correct horse")
    assert before in seen and [p.name for p in tmp_path.iterdir()] == ["key.bin"]


def test_power_loss_while_changing_the_passcode(tmp_path):
    v = Vault(tmp_path)
    v.create()
    sealed = v.seal(b"x", "w")
    v.path.rename(v.path.with_suffix(".old"))
    again = Vault(tmp_path)
    assert again.exists() and again.unlock() and again.open(sealed, "w") == b"x"
