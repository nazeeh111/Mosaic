"""Read scalar GGUF metadata and tensor shapes from the already installed Qwen weights."""

import ctypes as ct
import hashlib
import itertools
import json
import math
import os
import re
import struct
import sys
import time
from hashlib import sha256

PIN = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"


def read_header(f):
    if hashlib.file_digest(f, "sha256").hexdigest() != PIN:
        raise ValueError("unexpected model hash")
    f.seek(0)

    def read(fmt):
        return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]

    def name():
        return f.read(read("Q")).decode("utf-8", errors="strict")

    def value(k):
        if k == 8:
            return name()
        if k == 9:
            key = read("I")
            return [value(key) for _ in range(read("Q"))]
        return read("BbHhIif?__Qqd"[k])

    if f.read(4) != b"GGUF" or read("I") != 3:
        raise ValueError("expected GGUF v3")
    tensors, count = read("Q"), read("Q")
    meta = {name(): value(read("I")) for _ in range(count)}
    arrays = {}
    for i in range(tensors):
        label = name()
        sizes = tuple(read("Q") for _ in range(read("I")))[::-1]
        arrays[label] = (sizes, read("I"), read("Q"))
    block = meta.get("general.alignment", 32)
    origin = ((f.tell() + block - 1) // block) * block
    return meta, arrays, origin


os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
if sys.flags.optimize:
    raise ValueError("require input validation")
specs = [
    ("attn_norm", (1024,)),
    ("attn_q", (2048, 1024)),
    ("attn_k", (1024, 1024)),
    ("attn_v", (1024, 1024)),
    ("attn_q_norm", (128,)),
    ("attn_k_norm", (128,)),
    ("attn_output", (1024, 2048)),
    ("ffn_norm", (1024,)),
    ("ffn_gate", (3072, 1024)),
    ("ffn_up", (3072, 1024)),
    ("ffn_down", (1024, 3072)),
]


class Matrix(ct.Structure):
    _fields_ = [("offset", ct.c_size_t), ("kind", ct.c_int)]


Float = ct.c_float
Int = ct.c_int
SPECIAL = re.compile("(<\\|im_start\\|>|<\\|im_end\\|>)")
PAT = re.compile(
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\na-zA-Z0-9]?[A-Za-z]+|[0-9]| ?[^\sa-zA-Z0-9]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"
)


def vocab(meta):
    words = meta["tokenizer.ggml.tokens"]
    ids = {w: i for i, w in enumerate(words)}
    merges = {tuple(r.split(" ", 1)): i for i, r in enumerate(meta["tokenizer.ggml.merges"])}
    assert len(words) == 151936 and [ids[c] for c in "ABCD"] == [32, 33, 34, 35]
    assert ids["<|im_start|>"] == 151644 and ids["<|im_end|>"] == 151645

    def tokenize(text):
        assert text.isascii()
        result = []
        for part in SPECIAL.split(text):
            if SPECIAL.fullmatch(part):
                result.append(ids[part])
                continue
            units = PAT.findall(part)
            assert "".join(units) == part
            for unit in units:
                pieces = [c if 33 <= ord(c) < 127 else chr(256 + ord(c)) for c in unit]
                while len(pieces) > 1:
                    best = min(
                        (
                            (merges.get(pair, sys.maxsize), j)
                            for j, pair in enumerate(itertools.pairwise(pieces))
                        )
                    )
                    if best[0] == sys.maxsize:
                        break
                    j = best[1]
                    pieces[j : j + 2] = ["".join(pieces[j : j + 2])]
                result.extend(ids[w] for w in pieces)
        return result

    return tokenize


def prompt(body):
    return (
        "<|im_start|>user\n"
        + body
        + " Reply with the letter only. /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


class Local:
    def __init__(self, model, library):
        self.model = model
        m, arr, base = read_header(model)
        self.tokens = vocab(m)
        fields = [
            ("token_embd", (151936, 1024)),
            ("output_norm", (1024,)),
            ("output", (151936, 1024)),
        ]
        fields.extend((f"blk.{i}." + n, shape) for i in range(28) for n, shape in specs)
        assert len(fields) == len(arr) == 311
        table = []
        for name, shape in fields:
            sizes, kind, pos = arr[name + ".weight"]
            assert sizes == shape and kind in (0, 1, 12, 14)
            table.append(Matrix(base + pos, kind))
        self.weights = (Matrix * len(arr))(*table)
        self.lib = ct.CDLL(str(library.resolve(strict=True)))
        self.lib.evaluate.argtypes = [
            Int,
            ct.POINTER(Matrix),
            Int,
            ct.POINTER(Int),
            Int,
            ct.POINTER(Int),
            Int,
            ct.POINTER(Int),
            ct.POINTER(Float),
        ]
        self.lib.evaluate.restype = Int

    def choose(self, bodies):
        t = time.perf_counter(), time.process_time()
        prompts = [prompt(b) for b in bodies]
        tks = list(map(self.tokens, prompts))
        lengths = list(map(len, tks))
        v = list(itertools.chain.from_iterable(tks))
        assert 0 < len(v) <= 768 and min(lengths) > 0
        tok = (Int * len(v))(*v)
        lens = (Int * len(lengths))(*lengths)
        letters = "ABCD"
        options = (Int * 4)(32, 33, 34, 35)
        outputs = (Float * (4 * len(lengths)))()
        status = self.lib.evaluate(
            self.model.fileno(), self.weights, len(v), tok, len(lengths), lens, 4, options, outputs
        )
        if status or not all(math.isfinite(x) for x in outputs):
            raise ValueError("inference failed")
        result = []
        for i in range(len(bodies)):
            logits = outputs[4 * i : 4 * i + 4]
            result.append(
                {
                    "logits": logits,
                    "choice": letters[max(range(4), key=logits.__getitem__)],
                    "n": lengths[i],
                    "tokens": sha256(encode(tks[i])).hexdigest(),
                    "prompt": sha256(prompts[i].encode()).hexdigest(),
                }
            )
        return {
            "responses": result,
            "tokens": len(v),
            "wall": time.perf_counter() - t[0],
            "cpu": time.process_time() - t[1],
        }
