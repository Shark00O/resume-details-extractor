"""Runs the language model through llama.cpp. Text in, values out: it has no tools, no files and no commands.

The JSON structure is written by this code; the model only fills in the values. So the output always has the right shape,
and the fixed parts cost almost no time. Several resumes run side by side in one model.
"""
from __future__ import annotations

import ctypes
import math
import os
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .prompt import EDU, JOB, LISTS, SCHEMA, SYSTEM, USER, check

CTX = 7168          # tokens per resume, prompt and answer together
MAX_OUT = 2000
MAX_VALUE = 48      # tokens in one value


def sha256(path: Path, on_block: Callable[[], None] | None = None) -> str:
    from cryptography.hazmat.primitives import hashes  # several times faster than Python's own here
    h = hashes.Hash(hashes.SHA256())
    with open(path, "rb") as f:
        while b := f.read(8 << 20):
            h.update(b)
            if on_block:
                on_block()
    return h.finalize().hex()


class EngineError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class Job:
    text: str
    tag: object = None
    attempt: int = 0
    data: dict | None = None
    sure: dict = field(default_factory=dict)   # path of a value -> probability of its least certain token
    why: str = ""
    n_in: int = 0
    n_out: int = 0
    seconds: float = 0.0


class Model:
    def __init__(self, path: Path, gpu: bool, slots: int = 1, threads: int | None = None, template: tuple[str, str] | None = None):
        import llama_cpp.llama_cpp as L
        self.L = L
        self._log = L.llama_log_callback(lambda *_: None)  # llama.cpp prints a lot; none of it is wanted
        L.llama_log_set(self._log, ctypes.c_void_p(0))
        L.llama_backend_init()
        mp = L.llama_model_default_params()
        mp.n_gpu_layers = 999 if gpu else 0
        self.model = L.llama_model_load_from_file(str(path).encode("utf-8"), mp)
        if not self.model:
            raise EngineError("model_load")
        self.vocab = L.llama_model_get_vocab(self.model)
        cp = L.llama_context_default_params()
        cp.n_ctx = CTX * slots + 1024  # the extra room holds the shared instructions
        cp.n_seq_max = slots + 1
        cp.kv_unified = True
        cp.n_batch, cp.n_ubatch = 1024, 512
        cp.n_threads = cp.n_threads_batch = threads or max(2, _physical_cores())
        cp.flash_attn_type = 1
        cp.offload_kqv = cp.op_offload = gpu
        cp.no_perf = True
        self.ctx = L.llama_init_from_model(self.model, cp)
        if not self.ctx:
            raise EngineError("model_memory")
        self.mem = L.llama_get_memory(self.ctx)
        self.slots, self.n_vocab = slots, L.llama_vocab_n_tokens(self.vocab)
        self.batch = L.llama_batch_init(cp.n_batch, 0, 1)
        self.n_batch = cp.n_batch
        self.pieces = [self._piece(i) for i in range(self.n_vocab)]
        eog = {i for i in range(self.n_vocab) if L.llama_vocab_is_eog(self.vocab, i)}
        self.bad = np.array(sorted(eog | {i for i, p in enumerate(self.pieces) if not p or b"\n" in p or b"\r" in p or b"\t" in p}), dtype=np.int64)
        self.opens = np.array([i for i, p in enumerate(self.pieces) if p.lstrip(b" ").startswith(b'"')], dtype=np.int64)
        self.nulls = np.array([i for i, p in enumerate(self.pieces) if p.strip() in (b"null", b"nul", b"n")], dtype=np.int64)
        # Tokens made only of JSON punctuation, with that punctuation. Used to choose between "one more" and "end of list".
        marks = {i: p.decode("ascii", "ignore") for i, p in enumerate(self.pieces) if p.strip() and not p.strip(b' \n\r\t",{}[]')}
        self.marks = {i: "".join(m.split()) for i, m in marks.items()}
        head, self.tail = template or self.template()
        self.prefix = self.tokens(head, special=True)
        self._share_prefix()

    # -- set-up ---------------------------------------------------------------------------------
    def _piece(self, i: int) -> bytes:
        buf = ctypes.create_string_buffer(256)
        n = self.L.llama_token_to_piece(self.vocab, i, buf, 256, 0, False)
        return buf.raw[:n] if n > 0 else b""

    def meta(self, key: str) -> str:
        buf = ctypes.create_string_buffer(1 << 17)
        n = self.L.llama_model_meta_val_str(self.model, key.encode(), buf, len(buf))
        return buf.value.decode("utf-8", "replace") if n > 0 else ""

    def template(self) -> tuple[str, str]:
        """Development only: works out the chat format from the model file. The shipped model's format is stored in config."""
        from jinja2.sandbox import ImmutableSandboxedEnvironment

        def tok(t: int) -> str:
            return ctypes.string_at(self.L.llama_vocab_get_text(self.vocab, t)).decode() if t >= 0 else ""

        def stop(m):
            raise ValueError(m)
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
        env.globals["raise_exception"] = stop
        env.globals["strftime_now"] = lambda f: "1 January 2026"
        bos = tok(self.L.llama_vocab_bos(self.vocab))
        s = env.from_string(self.meta("tokenizer.chat_template")).render(
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": USER.format(text="\x01")}], add_generation_prompt=True, enable_thinking=False,
            bos_token=bos, eos_token=tok(self.L.llama_vocab_eos(self.vocab)))
        head, tail = s.split("\x01")
        return head, tail

    def tokens(self, text: str, special: bool = False) -> list[int]:
        raw = text.encode("utf-8", "replace")
        n = len(raw) + 16
        buf = (self.L.llama_token * n)()
        k = self.L.llama_tokenize(self.vocab, raw, len(raw), buf, n, False, special)
        if k < 0:
            raise EngineError("tokenize")
        return list(buf[:k])

    def _share_prefix(self) -> None:
        """The instructions are the same for every resume, so they are worked through once and copied."""
        for i in range(0, len(self.prefix), self.n_batch):
            self._fill([(self.slots, i, self.prefix[i:i + self.n_batch], False)])
            if self.L.llama_decode(self.ctx, self.batch):
                raise EngineError("model_memory")

    def _fill(self, parts: list[tuple[int, int, list[int], bool]]) -> list[int]:
        """Queue (slot, position, tokens, wants_logits); returns the batch index of each part's last token."""
        b, n, last = self.batch, 0, []
        for slot, pos, toks, want in parts:
            for k, t in enumerate(toks):
                b.token[n], b.pos[n], b.n_seq_id[n], b.logits[n] = t, pos + k, 1, 0
                b.seq_id[n][0] = slot
                n += 1
            if want:
                b.logits[n - 1] = 1
            last.append(n - 1)
        b.n_tokens = n
        return last

    # -- one resume -----------------------------------------------------------------------------
    def _script(self, job: Job) -> Generator[list[int], np.ndarray, None]:
        """Yields tokens to feed and receives the model's scores for the next token."""
        hot = job.attempt > 0
        rng = np.random.default_rng(11 + job.attempt)
        out: dict = {}
        carry = ""   # structure text waiting to be fed

        def pick(lg: np.ndarray) -> tuple[int, float]:
            lg = lg.copy()
            lg[self.bad] = -np.inf
            if hot:  # the second try samples a little, so it can leave a rut
                top = np.argpartition(lg, -8)[-8:]
                p = np.exp((lg[top] - lg[top].max()) / 0.4)
                k = int(rng.choice(top, p=p / p.sum()))
            else:
                k = int(lg.argmax())
            m = lg.max()
            return k, float(np.exp(lg[k] - m) / np.exp(lg - m).sum())

        def string(key: tuple, first: list[int]) -> Generator[list[int], np.ndarray, tuple[str, str]]:
            """Generate up to the closing quote. Returns the value and whatever the model wrote after the quote."""
            buf, low, lg = b"", 1.0, (yield first)
            for _ in range(MAX_VALUE):
                k, p = pick(lg)
                piece = self.pieces[k]
                job.n_out += 1
                low = min(low, p)
                q = piece.find(b'"')
                if q >= 0 and not (buf + piece[:q]).endswith(b"\\"):
                    buf += piece[:q]
                    job.sure[key] = low
                    return buf.decode("utf-8", "ignore").replace("\\/", "/").replace('\\"', '"').replace("\\\\", "\\").strip(), piece[q + 1:].decode("utf-8", "ignore")
                buf += piece
                lg = yield [k]
            job.sure[key] = 0.0
            return buf.decode("utf-8", "ignore").strip(), ""

        def scalar(key: tuple) -> Generator[list[int], np.ndarray, tuple[str | None, str]]:
            """Returns the value and any punctuation the model wrote straight after it."""
            nonlocal carry
            lg = yield self.tokens(carry)
            null, text = lg[self.nulls].max(), lg[self.opens].max()
            job.n_out += 1
            if null > text:
                carry = " null"
                job.sure[key] = float(1 / (1 + np.exp(min(50.0, text - null))))
                return None, ""
            v, rest = yield from string(key, self.tokens(' "'))
            carry = '"'
            return v or None, rest

        def choose(said: str, more: str, end: str) -> Generator[list[int], np.ndarray, bool]:
            """True for "more". Looks at the punctuation the model would naturally write next; feeds only what is still open."""
            nonlocal carry
            s = "".join(said.split())
            fed = ""
            for _ in range(4):
                a, b = _fits(s, more), _fits(s, end)
                if a != b or not a:
                    # Nothing decided was fed to the model yet, so the caller's own text continues from here.
                    carry = carry if not fed else ""
                    choose.fed = fed
                    return a
                lg = yield self.tokens(carry + s[len(fed):])
                carry, fed = "", s
                job.n_out += 1
                cand = [i for i, m in self.marks.items() if (_fits(s + m, more) or _fits(s + m, end))]
                s += self.marks[cand[int(np.argmax(lg[cand]))]]
            choose.fed = fed
            return False

        def strings(key: str) -> Generator[list[int], np.ndarray, list[str]]:
            nonlocal carry
            items: list[str] = []
            more = yield from choose("", '["', "[]")
            if not more:
                carry += "[]"[len(choose.fed):] if choose.fed else " []"
                return items
            feed = carry + ('["'[len(choose.fed):] if choose.fed else ' ["')
            while True:
                v, rest = yield from string((key, len(items)), self.tokens(feed))
                if v:
                    items.append(v)
                stuck = len(items) > 3 and items[-1] in items[:-1] and items[-2] in items[:-2]
                if len(items) >= SCHEMA["properties"][key]["maxItems"] or stuck:
                    carry = '"]'
                    return items
                carry = '"'
                more = yield from choose(rest, ',"', "]")
                if not more:
                    carry += "]"[len(choose.fed):]
                    return items
                feed = carry + ', "' if not choose.fed else ' "'

        def objects(key: str, names: tuple) -> Generator[list[int], np.ndarray, list[dict]]:
            nonlocal carry
            items: list[dict] = []
            more = yield from choose("", "[{", "[]")
            if not more:
                carry += "[]"[len(choose.fed):] if choose.fed else " []"
                return items
            carry += "[{"[len(choose.fed):] if choose.fed else " [{"
            while True:
                row, rest = {}, ""
                for i, n in enumerate(names):
                    carry += f'"{n}":' if i == 0 else f', "{n}":'
                    row[n], rest = yield from scalar((key, len(items), n))
                items.append(row)
                if len(items) >= SCHEMA["properties"][key]["maxItems"] or items.count(row) > 1:
                    carry += "}]"
                    return items
                more = yield from choose(rest, "},{", "}]")
                if not more:
                    carry += "}]"[len(choose.fed):]
                    return items
                left = "},{"[len(choose.fed):]
                carry += {"},{": "}, {", ",{": ", {", "{": " {"}.get(left, left)

        for i, key in enumerate(SCHEMA["properties"]):
            carry += f'{{"{key}":' if i == 0 else f', "{key}":'
            if key in LISTS:
                out[key] = yield from strings(key)
            elif key in ("jobs", "education"):
                out[key] = yield from objects(key, JOB if key == "jobs" else EDU)
            else:
                out[key], _ = yield from scalar((key,))
        job.data = out

    def count(self, text: str) -> int:
        return len(self.tokens(text))

    @property
    def room(self) -> int:
        """Longest resume text, in tokens, that leaves space for the answer."""
        return CTX - len(self.prefix) - MAX_OUT - 80

    # -- many resumes ---------------------------------------------------------------------------
    def run(self, next_job: Callable[[], Job | None], done: Callable[[Job], None], stop: Callable[[], bool] = lambda: False) -> None:
        """Keep every slot busy; return once next_job has nothing more and all work is finished. next_job must not block."""
        L = self.L
        live: dict[int, dict] = {}
        while not stop():
            empty = False
            for slot in range(self.slots):
                if slot in live or empty:
                    continue
                job = next_job()
                if job is None:
                    empty = True
                    break
                feed = self.tokens(job.text) + self.tokens(self.tail, special=True)
                job.n_in = len(feed)
                if len(feed) > CTX - len(self.prefix) - 300:
                    job.why = "too_long"
                    done(job)
                    continue
                L.llama_memory_seq_rm(self.mem, slot, -1, -1)
                L.llama_memory_seq_cp(self.mem, self.slots, slot, -1, -1)
                gen = self._script(job)
                live[slot] = {"job": job, "gen": gen, "feed": feed + next(gen), "pos": len(self.prefix), "t": time.perf_counter()}
            if not live:
                if empty:
                    return
                continue
            parts, room = [], self.n_batch
            for slot, s in sorted(live.items(), key=lambda kv: len(kv[1]["feed"])):  # short feeds first, so long prompts never hold others up
                take = s["feed"][:room]
                if take:
                    parts.append((slot, s["pos"], take, len(take) == len(s["feed"])))
                    room -= len(take)
            last = self._fill(parts)
            if L.llama_decode(self.ctx, self.batch):
                raise EngineError("model_run")
            for (slot, _, take, whole), at in zip(parts, last):
                s = live[slot]
                s["pos"] += len(take)
                s["feed"] = s["feed"][len(take):]
                if not whole:
                    continue
                lg = np.ctypeslib.as_array(L.llama_get_logits_ith(self.ctx, at), shape=(self.n_vocab,))
                job = s["job"]
                try:
                    if s["pos"] >= CTX - 60 or job.n_out > MAX_OUT:
                        raise StopIteration
                    s["feed"] = s["gen"].send(lg)
                except StopIteration:
                    job.seconds = time.perf_counter() - s["t"]
                    if job.data is None:
                        job.why = "cut_off"
                    elif not check(job.data):
                        job.data, job.why = None, "schema"
                    del live[slot]
                    done(job)

    def close(self) -> None:
        if self.ctx:
            self.L.llama_free(self.ctx)
            self.L.llama_model_free(self.model)
            self.ctx = self.model = None


def _fits(s: str, want: str) -> bool:
    return want.startswith(s) or s.startswith(want)


def _physical_cores() -> int:
    """Performance matters more than count: hyper-threads do not help a language model."""
    n = os.cpu_count() or 4
    return max(2, math.ceil(n / 2))
