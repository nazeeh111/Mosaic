"""Collect prepared requests locally. No Session, transport, or network call."""

import itertools
import json
import sys
from pathlib import Path


def grid():
    import requests

    methods = ("GET", "HEAD", "POST", "PUT", "PATCH", "OPTIONS", "DELETE")
    bodies = [None, "", b"", [], {}, "sample", b"abcde", {"q": "a+ b"}, [("k", "1"), ("k", "2")]]
    output = []
    for method, lower, body, explicit in itertools.product(
        methods, (False, True), bodies, (False, True)
    ):
        headers = {"X-Marker": "unchanged"}
        if explicit:
            headers["Content-Length"] = "29"
        request = requests.Request(
            method.lower() if lower else method,
            "http://example.org/offline",
            data=body,
            headers=headers,
        ).prepare()
        value = request.body
        output.append(
            [
                request.method,
                request.headers.get("Content-Length"),
                request.headers.get("X-Marker"),
                type(value).__name__,
                value.hex() if isinstance(value, bytes) else value,
            ]
        )
    return output


if __name__ == "__main__":
    root, deps, *ref = sys.argv[1:]
    sys.path[:0] = [str(Path(root).resolve()), deps]
    result = grid()
    if ref:
        expected = json.loads(Path(ref[0]).read_bytes())
        raise SystemExit(int(result != expected))
    print(json.dumps(result))
