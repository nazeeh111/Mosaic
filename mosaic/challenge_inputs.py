"""Read syntax, never execute examples from source when proposing positional calls."""

from __future__ import annotations

import ast
import json
import random
import re
import warnings
from calendar import monthrange
from collections import Counter
from itertools import chain, islice, pairwise, product, zip_longest


def key(value):
    # Insertion order of a mapping can change the behavior of a call.
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


def simple(value, depth=0):
    if type(value) is list:
        return depth < 5 and len(value) <= 64 and all(simple(v, depth + 1) for v in value)
    if type(value) is dict:
        return (
            depth < 5
            and len(value) <= 32
            and all(
                type(k) is str and len(k) <= 512 and simple(v, depth + 1) for k, v in value.items()
            )
        )
    if type(value) is str:
        return len(value) <= 512
    if type(value) in (float, int):
        return abs(value) <= 4096
    return value is None or type(value) is bool


def arguments(args):
    if type(args) is not list or len(args) > 12 or not simple(args) or len(key(args)) > 4096:
        raise ValueError("expected a small JSON array of positional arguments")
    return args


def compatible(annotation, value):
    """Only restrict inputs for annotations we recognize without importing a module."""
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except (SyntaxError, ValueError, RecursionError):
            return True
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return compatible(annotation.left, value) or compatible(annotation.right, value)
    if isinstance(annotation, ast.Subscript):
        kind = getattr(annotation.value, "id", None)
        if kind == "Optional":
            return value is None or compatible(annotation.slice, value)
        if kind in ("List", "list"):
            return type(value) is list and all(compatible(annotation.slice, x) for x in value)
        if (
            kind in ("Dict", "dict")
            and isinstance(annotation.slice, ast.Tuple)
            and len(annotation.slice.elts) == 2
        ):
            k, v = annotation.slice.elts
            return type(value) is dict and all(
                compatible(k, a) and compatible(v, b) for a, b in value.items()
            )
    if isinstance(annotation, ast.Constant) and annotation.value is None:
        return value is None
    required = {
        "str": str,
        "int": int,
        "float": float,
        "bool": bool,
        "dict": dict,
        "list": list,
    }.get(getattr(annotation, "id", None))
    return required is None or type(value) is required


def allowed(fn, args):
    params = fn.args.posonlyargs + fn.args.args
    return all(compatible(p.annotation, x) for p, x in zip(params, args))


def parse(text):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(text)
    except (ValueError, SyntaxError, RecursionError):
        return None


def identify(trees, call):
    """Select an unambiguous top-level function present in every version."""
    definitions = []
    for tree in trees:
        entries = {}
        for path, text in tree.items():
            if not path.endswith(".py") or not text:
                continue
            if call and path != call.rpartition(":")[0]:
                continue
            if module := parse(text):
                for node in module.body:
                    if isinstance(node, ast.FunctionDef):
                        entries[path + ":" + node.name] = node
        definitions.append(entries)
    common = set.intersection(*(set(d) for d in definitions))
    if call:
        if call not in common:
            raise ValueError("choose a shared top-level Python function with --call path.py:name")
    else:
        changed = sorted(k for k in common if len({ast.dump(d[k]) for d in definitions}) > 1)
        exposed = [k for k in changed if not k.rsplit(":", 1)[-1].startswith("_")]
        choices = exposed or changed
        if len(choices) != 1:
            hint = ", ".join((choices or sorted(common))[:6]) or "path.py:name"
            raise ValueError(f"choose one shared top-level function with --call from {hint}")
        call = choices[0]
    return call, [d[call] for d in definitions]


def literal(node, name, fn=None):
    if not isinstance(node, ast.Call):
        return
    target = node.func
    if getattr(target, "attr", None) != name and getattr(target, "id", None) != name:
        return
    args = list(node.args)
    if node.keywords:
        if fn is None or len(args) < len(fn.args.posonlyargs):
            return
        # Normalize only a contiguous sequence of known positional parameters.
        names = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        given = {k.arg: k.value for k in node.keywords}
        rest = names[len(args) : len(args) + len(node.keywords)]
        if len(given) != len(node.keywords) or set(rest) != given.keys():
            return
        args.extend(given[n] for n in rest)
    try:
        yield arguments([ast.literal_eval(arg) for arg in args])
    except (ValueError, TypeError, RecursionError, OverflowError):
        return


def examples(files, name, function=None, source=None):
    """Read positional inputs from the older source. Never use expected answers."""
    # Usage examples also occur in module comments and after definitions.
    if source is None and function:
        source = ast.get_docstring(function) or ""
    if isinstance(source, bytes):
        source = source.decode(errors="replace")
    for line in (source or "")[:262144].splitlines():
        line = line.lstrip(" \t#")
        if line.startswith(">>> "):
            expr = parse(line[4:])
            if expr and len(expr.body) == 1 and isinstance(expr.body[0], ast.Expr):
                yield from literal(expr.body[0].value, name, function)
    count = 0
    for path, (data, _) in sorted(files.items()):
        if not path.endswith(".py") or "test" not in path.lower() or len(data) > 262144:
            continue
        count += len(data)
        if count > 2000000:
            break
        module = parse(data)
        if not module:
            continue
        calls = (node for node in ast.walk(module) if isinstance(node, ast.Call))
        for node in sorted(calls, key=lambda c: (c.lineno, c.col_offset)):
            yield from literal(node, name, function)


def distinct(items):
    seen = set()
    for x in items:
        s = key(x)
        if s not in seen:
            seen.add(s)
            yield x


def weave(*streams):
    for group in zip_longest(*streams):
        yield from (item for item in group if item is not None)


def smaller(x):
    """Try small fragments first, then halve and remove one component."""
    if type(x) in (int, float) and x:
        yield from (0, 1 if x > 0 else -1, int(x / 2))
    if isinstance(x, (list, str)) and x:
        yield x[:0]
        for n in sorted({1, len(x) // 2, len(x) - 1}):
            yield x[:n]
            yield x[-n:]
        for i in range(min(len(x), 24)):
            yield x[:i] + x[i + 1 :]
            if isinstance(x, list):
                for y in smaller(x[i]):
                    yield [*x[:i], y, *x[i + 1 :]]
    if isinstance(x, dict):
        yield {}
        for k in x:
            yield {a: b for a, b in x.items() if a != k}


def edits(args, choices):
    streams = []

    def replace(i, values):
        for v in values:
            yield [*args[:i], v, *args[i + 1 :]]

    for i, values in enumerate(choices):
        if i < len(args):
            streams.append(replace(i, values))
    return weave(*streams)


def reduce_calls(args):
    return (case for case in edits(args, map(smaller, args)) if complexity(case) < complexity(args))


def complexity(args):
    s = key(args)
    # Break equal-size ties with readable examples before whitespace.
    return len(s), sum(x.isspace() for x in s), s


_NUMBERS = [0, 1, -1, 2, 3, 4, 5, -2, 7, 8, 10, 11, 16, 31, 32, 100]
_TEXT = ["", "a", " ", "0", "A", "ab", "aa", "a b", "a/b", "1", "\n", "-", "_", "é", "123", "a.a"]
_LISTS = [
    [],
    [0],
    [1],
    [0, 1],
    [1, 0],
    [1, 1],
    [1, 2, 3],
    [2, 1, 3],
    [0, 0, 0],
    [-1, 1],
    [2, 1, 2],
    [3, 2, 1],
    ["a"],
    ["a", "b"],
    [[]],
    [[0, 1], [1, 0]],
]
_MAPS = [{}, {"a": 1}, {"a": 0, "b": 1}]
_DOMAINS = {
    "number": _NUMBERS,
    "text": _TEXT,
    "list": _LISTS,
    "mapping": _MAPS,
    "flag": [False, True],
    "float": [0.0, 1.0, -1.0, 0.5, 1.5],
}
_ATTRS = {
    "text": {
        "strip",
        "rstrip",
        "lstrip",
        "split",
        "rsplit",
        "endswith",
        "startswith",
        "join",
        "lower",
        "upper",
        "replace",
        "isdigit",
        "isalpha",
        "encode",
        "format",
    },
    "list": {"append", "pop", "reverse", "sort", "extend", "insert"},
    "mapping": {"get", "items", "keys", "values", "setdefault"},
}


def domain(param, nodes, seeds):
    name = param.arg
    annotation = ast.unparse(param.annotation) if param.annotation else ""
    kind = {
        "str": "text",
        "int": "number",
        "float": "float",
        "dict": "mapping",
        "bool": "flag",
        "list": "list",
    }.get(annotation.split("[")[0].lower())
    for seed in seeds:
        if seed is not None:
            kind = {
                str: "text",
                int: "number",
                float: "float",
                bool: "flag",
                list: "list",
                dict: "mapping",
            }[type(seed)]
            break
    hints = []
    for node in nodes:
        base = getattr(node, "value", None)
        if isinstance(node, ast.Attribute) and getattr(base, "id", None) == name:
            kind = kind or next((k for k, v in _ATTRS.items() if node.attr in v), None)
        elif isinstance(node, ast.Constant):
            if type(base) is int and abs(base) <= 4096:
                hints.extend([base, base - 1, base + 1])
            elif type(base) is str and len(base) <= 32 and base:
                hints.extend([base, "a" + base, base + "a"])
    if not kind:
        containers = any(
            (isinstance(n, ast.Subscript) and getattr(n.value, "id", None) == name)
            or (isinstance(n, (ast.For, ast.comprehension)) and getattr(n.iter, "id", None) == name)
            or (
                isinstance(n, ast.Call)
                and getattr(n.func, "id", None) in ("len", "sorted", "sum", "min", "max")
                and n.args
                and getattr(n.args[0], "id", None) == name
            )
            for n in nodes
        )
        if name in ("s", "text", "string", "word", "url", "path", "filename", "prefix", "suffix"):
            kind = "text"
        elif containers or name in ("arr", "seq", "numbers", "items", "lst", "xs", "values"):
            kind = "list"
        else:
            kind = "number"
    default = _DOMAINS[kind]
    direct = (x for x in hints if type(x) is type(default[0]))
    nearby = list(distinct(direct))[:12]
    # Keep other shapes reachable when syntax, conventions or annotations mislead.
    others = weave(*(values[:6] for k, values in _DOMAINS.items() if k != kind))
    head = list(distinct(chain(seeds[:5], default[:4], nearby[:6])))
    tail = weave(default[4:], others, nearby[6:])
    return list(distinct(chain(head, tail, [None])))


def boundaries(params, nodes, domains):
    """Cross a length or value boundary with the other arguments kept plausible."""
    anchor = [d[0] for d in domains]
    positions = {p.arg: i for i, p in enumerate(params)}
    delimiters = []
    for node in nodes:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            name = getattr(node.func.value, "id", None)
            if name in positions and node.args and isinstance(node.args[0], ast.Constant):
                token = node.args[0].value
                if type(token) is str and 0 < len(token) <= 24:
                    delimiters.append((name, token))

    def at(name, value):
        sample = anchor.copy()
        sample[positions[name]] = value
        return sample

    for node in nodes:
        if not isinstance(node, ast.Compare):
            continue
        parts = [node.left, *node.comparators]
        for left, right in pairwise(parts):
            if isinstance(left, ast.Constant):
                left, right = right, left
            name = getattr(left, "id", None)
            bound = getattr(right, "id", None)
            if name in positions and bound in positions:
                # Meet a second parameter exactly, then straddle it.
                for item in domains[positions[bound]][:3]:
                    yield at(name, item)
            length = (
                isinstance(left, ast.Call)
                and getattr(left.func, "id", None) == "len"
                and len(left.args) == 1
            )
            if length:
                name = getattr(left.args[0], "id", None)
            if name not in positions:
                continue
            values = (
                domains[positions[bound]][:4]
                if bound in positions
                else [getattr(right, "value", None)]
            )
            for x in values:
                if type(x) is not int:
                    continue
                for n in (x, x - 1, x + 1):
                    if not length and abs(n) <= 4096:
                        yield at(name, n)
                    if length and 0 <= n <= 256:
                        for example in ["a" * n, [0] * n] if n <= 32 else ["a" * n]:
                            sample = at(name, example)
                            if bound in positions:
                                sample[positions[bound]] = x
                            yield sample
                        for source, token in delimiters[:6]:
                            if source == name and n >= len(token):
                                yield at(name, "a" * (n - len(token)) + token)
                                yield at(name, token + "a" * (n - len(token)))


def edit_tokens(trees):
    """Words, separators and numbers introduced or removed in implementation changes."""

    def literals(module):
        if not module:
            return
        for node in ast.walk(module):
            if not isinstance(node, ast.Constant):
                continue
            value = node.value
            if type(value) is int and abs(value) <= 4096:
                yield str(value)
            if type(value) is str and 1 <= len(value) <= 256:
                if len(value) <= 16:
                    yield value
                # Look inside format strings and patterns without evaluating them.
                yield from re.findall(r"\w+|[^\w]", value)

    for path, text in sorted(trees[0].items()):
        if not path.endswith(".py") or any(t.startswith("test") for t in path.split("/")):
            continue
        if all(t[path] == text for t in trees):
            continue
        counts = [Counter(islice(literals(parse(t[path] or "")), 4096)) for t in trees]
        for version in counts[::-1]:
            for token in version:
                if len(token) <= 16 and len({c[token] for c in counts}) > 1:
                    yield token


def variations(args, tokens, other, rng):
    """Change one piece at a time, preserving the surrounding call."""

    def vary(x, y):
        if isinstance(x, list):
            for index, item in enumerate(x[:8]):
                yield x[:index] + [item, item] + x[index + 1 :]
                yield x[:index] + [item, item, item] + x[index + 1 :]
                for value in islice(vary(item, None), 6):
                    yield x[:index] + [value] + x[index + 1 :]
        elif isinstance(x, str):
            cuts = [i for i in range(1, len(x)) if not (x[i - 1].isalnum() and x[i].isalnum())]
            rng.shuffle(cuts)

            def insertions():
                for token in tokens:
                    yield x + token
                    yield token + x
                    for i in cuts[:3]:
                        yield x[:i] + token + x[i:]

            def neighbors():
                positions = list(range(len(x)))
                rng.shuffle(positions)
                for i in chain(cuts[:3], positions):
                    yield x[:i] + x[i + 1 :]
                    yield x[:i] + x[i] + x[i:]
                    yield x[:i]
                    yield x[i:]

            def cross():
                if type(y) is str:
                    yield x + y
                    for i in cuts[:3]:
                        yield x[:i] + y + x[i:]
                        yield x[:i] + y[i:]

            yield from weave(insertions(), neighbors(), cross())
        elif type(x) is int:
            yield x - 1
            yield x + 1
        elif type(x) is bool:
            yield not x

    return edits(args, [vary(x, other[i] if i < len(other) else None) for i, x in enumerate(args)])


def structured(texts):
    """Perturb linked fields and delimiters while preserving the surrounding syntax."""

    def repeated():
        seen = set()
        for text in texts:
            # If two fields share a name, update the definition and its use together.
            for word, count in Counter(re.findall(r"\b\w+\b", text)).items():
                if count < 2 or word in seen:
                    continue
                seen.add(word)
                for delimiter in ("'", '"', "*", "_", "~", "|", chr(96), "\\"):
                    framed = delimiter + word + delimiter
                    yield text, re.sub(r"\b" + re.escape(word) + r"\b", lambda _, s=framed: s, text)
                break

    def numbers():
        for text in texts:
            for match in re.finditer(r"(?<!\d)(\d{4})([-/.])(\d{2})\2(\d{2})(?!\d)", text):
                year, sep, month, _ = match.groups()
                if 1 <= int(month) <= 12:
                    # Keep field widths and cross a real calendar boundary.
                    # Truncating the time can isolate a malformed date.
                    lengths = {i: monthrange(int(year), i)[1] for i in range(1, 13)}
                    for m in dict.fromkeys((int(month), min(lengths, key=lengths.get))):
                        for day in (lengths[m] + 1, lengths[m]):
                            head = text[: match.start()] + f"{year}{sep}{m:02}{sep}{day:02}"
                            yield text, head
                            yield text, head + text[match.end() :]
        for text in texts:
            for match in re.finditer(r"\d{1,8}", text):
                n = int(match[0])
                for neighbor in (n - 1, n + 1):
                    yield text, text[: match.start()] + str(neighbor) + text[match.end() :]

    def delimiters():
        # Signs, escapes, quoting, trailing separators and their doubled forms.
        for text in texts:
            for i in dict.fromkeys((0, len(text) - 1)):
                if text and not text[i].isalnum():
                    yield text, text[:i] + text[i] + text[i:]
                    yield text, text[:i] + text[i + 1 :]

    def lines():
        for text in texts:
            if "\n" in text.strip():
                start = text.strip().splitlines()[0]
                for mark in ("-", "*", ">", "+", "1.", "#"):
                    tail = text.strip().splitlines()[-1]
                    bullet = mark + " " + tail
                    yield text, f"{start}\n{bullet}\n\n{tail}"
                    yield text, bullet + "\n\n" + text

    return weave(delimiters(), repeated(), numbers(), lines())


def around_examples(seeds, tokens):
    rng = random.Random(0)
    corpus = sorted(seeds, key=complexity)
    # Mix short strings and structurally distinct longer examples.
    pool = list(distinct(weave(corpus[:6], seeds[:6], corpus[:: max(1, len(corpus) // 6)])))[:16]
    alphabet = sorted({c for args in corpus for x in args if type(x) is str for c in x})
    tokens = list(
        distinct(
            weave(
                tokens,
                (c for c in alphabet if not c.isalnum()),
                [" ", "\n", ".", "0", "-", "\t", "a", "_", "é"],
                alphabet,
            )
        )
    )

    examples = {}
    for args in corpus:
        for i, arg in enumerate(args):
            if type(arg) is str:
                examples.setdefault(arg, (args, i))

    def nearby():
        for old, new in structured(examples):
            args, i = examples[old]
            yield [*args[:i], new, *args[i + 1 :]]

    return weave(
        nearby(),
        weave(*(variations(a, tokens, pool[i - 1], rng) for i, a in enumerate(pool))),
    )


def order_hints(examples):
    """Infer monotone columns from the real inputs. A ranking hint, never a contract."""

    def direction(seq):
        if not (type(seq) is list and all(type(n) in (int, float, str) for n in seq)):
            return 0
        if len({type(n) for n in seq}) != 1 or len(set(seq)) < 2 or len(seq) < 3:
            return 0
        return 1 if seq == sorted(seq) else -1 if seq == sorted(seq, reverse=True) else 0

    columns = {}
    for example in examples:
        for i, item in enumerate(example):
            if type(item) is list and len(item) >= 3:
                columns.setdefault(i, set()).add(direction(item))
    return {i: 1 in dirs for i, dirs in columns.items() if len(dirs) == 1 and 0 not in dirs}


def conforms(args, hints):
    for pos, ascending in hints.items():
        if pos >= len(args) or type(args[pos]) is not list:
            return False
        try:
            if args[pos] != sorted(args[pos], reverse=not ascending):
                return False
        except TypeError:
            return False
    return True


def numeric_calls(seeds, source):
    """Move coordinates together, then cross module constants with other inputs fixed."""
    examples = [s for s in seeds if any(type(x) in (int, float) for x in s)]
    if not examples:
        return
    constants = [0, 1, -1]
    module = parse(source) if source else None
    for n in ast.walk(module) if module else ():
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and abs(n.value) <= 4096:
            constants.extend([n.value, -n.value])
    for value in islice(distinct(constants), 32):
        for example in examples[:4]:
            convert = [type(x) for x in example]
            for i, kind in enumerate(convert):
                if kind in (int, float):
                    yield example[:i] + [kind(value)] + example[i + 1 :]
            if all(k in (int, float) for k in convert):
                yield [kind(value) for kind in convert]


def generate(functions, seeds, tokens=(), source=None):
    """Interleave observed calls, boundary changes and combinations of arguments."""
    fn = functions[0]
    parameters = fn.args.posonlyargs + fn.args.args
    low = len(parameters) - len(fn.args.defaults)
    if len(parameters) > 12 or any(d is None for d in fn.args.kw_defaults):
        raise ValueError("automatic calls require at most twelve positional arguments")
    nodes = list(chain.from_iterable(ast.walk(f) for f in functions))
    params = [
        domain(a, nodes, [s[i] for s in seeds if len(s) > i]) for i, a in enumerate(parameters)
    ]
    rng = random.Random(0)

    def combine(size):
        lists = params[:size]
        anchor = [x[0] for x in lists]
        yield anchor
        if not lists:
            return
        yield from weave(
            edits(anchor, lists),
            (list(a) for a in zip(*lists)),
            (list(a) for a in product(*(d[:3] for d in lists))),
            ([rng.choice(d[:12]) for d in lists] for _ in range(32)),
        )

    def around(seed):
        yield seed
        yield from weave(reduce_calls(seed), edits(seed, params))

    initial = weave(
        seeds,
        boundaries(parameters, nodes, params),
        weave(*(around(s) for s in seeds[:6])),
        weave(*(combine(i) for i in range(low, len(params) + 1))),
    )
    if not seeds:
        return distinct(initial)
    variants = iter(around_examples(seeds, tokens))
    return distinct(
        chain(seeds[:1], weave(variants, variants, variants, initial, numeric_calls(seeds, source)))
    )
