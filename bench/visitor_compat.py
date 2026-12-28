"""A separate diagnostic for four tests using the old parser's False node (3.9)."""

import ast
import importlib
import json
import sys


def main():
    _, case, source, deps = sys.argv
    if case != "14248":
        raise ValueError("wrong issue")
    sys.path[:0] = [source, deps]
    from sympy.parsing import sympy_parser

    class Constant(ast.NodeTransformer):
        touched = 0

        def visit_Name(self, node):
            if node.id == "False" and isinstance(node.ctx, ast.Load):
                self.touched += 1
                return ast.copy_location(ast.Constant(value=False), node)
            return node

    original = sympy_parser.evaluateFalse
    results = {}
    for module, numbers in [
        ("sympy.printing.pretty.tests.test_pretty", [8292, 8344]),
        ("sympy.printing.tests.test_latex", [8470, 13559]),
    ]:
        tests = importlib.import_module(module)
        for number in numbers:
            label = f"test_issue_{number}"
            fn = getattr(tests, label)
            try:
                fn()
            except ValueError as exc:
                if "Name" not in str(exc) or "False" not in str(exc):
                    raise
            else:
                raise ValueError("expected legacy parser error")
            adapter = Constant()

            def corrected(code, adapter=adapter):
                return adapter.visit(original(code))

            sympy_parser.evaluateFalse = corrected
            try:
                fn()
            finally:
                sympy_parser.evaluateFalse = original
            if adapter.touched < 1:
                raise ValueError("no adaptation needed")
            results[module + "." + label] = adapter.touched
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
