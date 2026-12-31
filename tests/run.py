#!/usr/bin/env python3
"""Compiler tests: programs that must run, and mistakes that must be rejected."""
import os, subprocess, sys, tempfile
GREED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "greed.py")

def body(code):
    return "fn main():\n" + "".join("    " + l + "\n" for l in code.split("\n"))

RUNS = [  # (name, program, exit code, expected output fragment)
    ("math", body("print(7 / 2, 7 % -2, -9 >> 1, 1.5 * 2.0)"), 0, "3 1 -5 3"),
    ("short circuit", body("let z = 0\nprint(z != 0 and 1 / z > 0, z == 0 or 1 / z > 0)"), 0, "false true"),
    ("break and continue", body("let s = 0\nfor i in 0..10:\n    let a = array(4, i)\n    if i == 2:\n        continue\n    if i == 5:\n        break\n    s += a[3]\nprint(s)"), 0, "8"),
    ("early return", "fn f(n: int) -> int:\n    let a = array(n, 2)\n    while true:\n        return a[0]\n" + body("print(f(3))"), 0, "2"),
    ("bounds", body("let a = array(3, 0)\nlet i = 3\na[i] = 1"), 1, "outside an array"),
    ("negative index", body("let a = array(3, 0)\nprint(a[-1])"), 1, "outside an array"),
    ("divide by zero", body("let z = 0\nprint(1 / z)"), 1, "division by zero"),
    ("negative length", body("let n = -1\nlet a = array(n, 0)"), 1, "negative"),
    ("text", body('let s = "hi\\n"\nprint(len(s), s[0])'), 0, "3 104"),
    ("byte range", body("let a: [byte] = array(1, 0)\na[0] = 300"), 1, "does not fit"),
    ("small ints", body("let a: [i32] = array(2, -5)\na[1] += 2\nprint(a[0], a[1])"), 0, "-5 -3"),
    ("math", body("print(abs(-3), min(2, 9), max(2.5, 1.0), floor(2.7), pow(2.0, 10.0))"), 0, "3 2 2.5 2 1024"),
    ("same", body('let a = "abcabc"\nprint(same(a, 0, a, 3, 3), same(a, 0, a, 1, 3))'), 0, "true false"),
    ("same out of range", body('let a = "abc"\nprint(same(a, 1, a, 0, 3))'), 1, "outside an array"),
    ("same negative", body('let a = "abc"\nprint(same(a, -1, a, 0, 1))'), 1, "outside an array"),
    ("find", body('let t = "abcabc"\nlet p = "ca"\nprint(find(t, p, 0), find(t, p, 3))'), 0, "2 -1"),
    ("copy", body('let t = "abcdef"\ncopy(t, 1, t, 0, 4)\nprint(t)'), 0, "aabcdf"),
    ("copy out of range", body('let t = "abc"\ncopy(t, 2, t, 0, 2)'), 1, "outside an array"),
    ("hash", body('let t = "xyzxyz"\nprint(hash(t, 0, 3) == hash(t, 3, 3), hash(t, 0, 3) == hash(t, 1, 3))'), 0, "true false"),
    ("deep recursion", "fn f(n: int) -> int:\n    let a = array(1, n)\n    let r = f(n + 1)\n    return r + a[0]\n" + body("print(f(0))"), 1, "stack overflow"),
]
REJECTS = [  # (name, program, expected error)
    ("types", body("let x = 1 + 2.0"), "expected int, got float"),
    ("undefined", body("print(y)"), "not defined"),
    ("array copy", body("let a = array(1, 0)\nlet b = a"), "not copied"),
    ("array reassign", body("let a = array(1, 0)\na = a"), "cannot be reassigned"),
    ("return borrowed", "fn f(a: [int]) -> [int]:\n    return a\n" + body("print(1)"), "passed in"),
    ("missing return", "fn f() -> int:\n    print(1)\n" + body("print(1)"), "without returning"),
    ("temporary array", "fn f() -> [int]:\n    return array(1, 0)\n" + body("print(len(f()))"), "name first"),
    ("dead code", body("return\nprint(1)"), "never run"),
    ("math types", body("print(min(1, 2.0))"), "expected int"),
    ("suggestion", body("let count = 1\nprint(cont)"), "did you mean"),
    ("bad escape", body('print("\\q")'), "unknown escape"),
    ("break outside", body("break"), "inside a loop"),
]

bad = 0
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "t.greed")
    for name, src, *want in RUNS + REJECTS:
        open(path, "w").write(src)
        code, text = (want if len(want) == 2 else (1, want[0]))
        r = subprocess.run([sys.executable, GREED, "run", path], capture_output=True, text=True)
        ok = r.returncode == code and text in r.stdout + r.stderr
        bad += not ok
        print("ok  " if ok else "FAIL", name, "" if ok else (r.returncode, r.stdout, r.stderr[:600]))
print(f"{len(RUNS) + len(REJECTS) - bad} passed, {bad} failed")
sys.exit(bad != 0)
