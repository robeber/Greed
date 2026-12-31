#!/usr/bin/env python3
"""Rebuild and time the benchmarks. Needs clang; rustc and blood are used if installed."""
import os, shutil, statistics, subprocess, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__))
greed = os.path.join(here, "..", "greed.py")
new = ["calls", "alloc", "mandel", "matrix", "search", "search_loop", "reassemble"]
names = sys.argv[2:] or ["nbody", "path", "lcs", "queens", "sort", "hash"] + new
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3

def sh(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout

with tempfile.TemporaryDirectory() as t:
    sh("clang++", "-O3", "-march=native", "-flto", "-ffp-contract=off", f"{here}/m.cpp", "-o", f"{t}/cpp")
    sh("clang++", "-O3", "-march=native", "-flto", "-ffp-contract=off", f"{here}/m2.cpp", "-o", f"{t}/cpp2")
    if shutil.which("rustc"):
        for src, out in (("m.rs", "rs"), ("m2.rs", "rs2")):
            sh("rustc", "-C", "opt-level=3", "-C", "target-cpu=native", "-C", "lto=fat",
               "-C", "codegen-units=1", "-C", "panic=abort", f"{here}/{src}", "-o", f"{t}/{out}")
    for k in names:
        cmds = {}
        sh(sys.executable, greed, "build", f"{here}/{k}.greed", "-o", f"{t}/fl_{k}")
        cmds["greed"] = [f"{t}/fl_{k}"]
        two = "2" if k in new else ""
        cmds["cpp"] = [f"{t}/cpp{two}", k]
        if os.path.exists(f"{t}/rs{two}"):
            cmds["rust"] = [f"{t}/rs{two}", k]
        if shutil.which("blood") and k not in new:
            pkg = f"{t}/p_{k}"
            sh("blood", "new", pkg)
            for f in os.listdir(pkg):
                if f.endswith("_tests.blood"):
                    os.remove(f"{pkg}/{f}")
            shutil.copy(f"{here}/{k}.blood", f"{pkg}/main.blood")
            sh("blood", "build", "--release", "--opt", "3", "--lto", "full", "-o", f"{t}/bl_{k}",
               cwd=pkg, env=dict(os.environ, BLOOD_CPU="native"))
            cmds["blood"] = [f"{t}/bl_{k}"]
        times, answers = {n: [] for n in cmds}, set()
        for _ in range(runs):
            for n, c in cmds.items():
                start = time.perf_counter()
                answers.add(sh(*c).strip())
                times[n].append(time.perf_counter() - start)
        assert len(answers) == 1, f"{k}: answers differ: {answers}"
        print(f"{k:7}", "  ".join(f"{n} {statistics.median(v):.2f}s" for n, v in times.items()), flush=True)
