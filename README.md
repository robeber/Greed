# Greed

A small, fast, statically typed language that compiles to native code through LLVM.
Readable for people, strict enough for AI tools: one way to do things, no hidden conversions.

**Version 0.1: early and experimental.** Built by Bred with help from Claude (AI).

## Speed
Seconds, lower is better. Median of 3 on one single-core x86-64 Linux machine
(clang 18, rustc 1.75, Blood 0.0.28). Small tests, so measure your own workload.

| Test | Greed | C++ | Rust | Blood |
|---|---|---|---|---|
| Function calls | 0.12 | 0.13 | 0.11 | - |
| Sorting | 0.85 | 3.23 | 1.44 | 0.60 |
| Hash table | 1.27 | 1.50 | 1.60 | 1.55 |
| Small allocations | 0.12 | 0.13 | 0.11 | - |
| N-body physics | 0.70 | 0.70 | 0.70 | 1.02 |
| Matrix multiply | 0.53 | 0.53 | 0.53 | - |
| Dynamic programming | 3.23 | 3.15 | 4.23 | 3.29 |
| Shortest path | 0.68 | 1.11 | 1.07 | 1.10 |
| Pattern search (hand-written) | 0.32 | 0.32 | 1.24 | - |
| Reassembly | 0.25 | 0.25 | 0.27 | - |

How to read it: Greed and Blood sort integers with a different method (radix sort)
than the C++ and Rust standard sorts used here. Greed, Rust and Blood check array
indexes; C++ does not. Integer overflow checks are off in all four.
The DP test uses 64-bit numbers in Greed and 32-bit in C++, Rust and Blood.
'-' means not ported.

## Use it
Needs Python 3.10+ and clang 15 or newer. Binaries are tuned to the machine that builds them.

- **Linux:** install `clang` and `python3` from your package manager.
- **Windows:** install Python, [LLVM](https://github.com/llvm/llvm-project/releases) and the
  Visual Studio Build Tools ("Desktop development with C++"). Make sure `clang` is on your PATH,
  then use `python` where the commands below say `python3`.
- **macOS:** not tested.

The speed table and `bench/run.py` are Linux only. Windows speed has not been measured.

    python3 greed.py run   examples/tour.greed
    python3 greed.py build examples/tour.greed -o tour
    python3 greed.py test  examples/tour.greed
    python3 greed.py check examples/tour.greed   # errors only, no build
    python3 tests/run.py          # compiler tests
    python3 greed.py test  tests/sort.greed   # sort stress tests
    python3 bench/run.py          # benchmarks

## The language
    fn total(xs: [int]) -> int:
        let sum = 0
        for i in 0..len(xs):
            sum += xs[i]
        return sum

    fn main():
        let a = array(10, 3)
        print("total:", total(a))

- Types: `int` (64-bit), `float` (64-bit), `bool`, `[int]`, `[float]`, `[bool]`, `[byte]`, `[i32]`.
- `let s = "text"` makes a `[byte]`. See `examples/unscramble.greed`.
- `fn`, `let`, `if`/`elif`/`else`, `while`, `for i in a..b`, `break`, `continue`, `return`.
- `test "name":` blocks with `assert`.
- Built in: `print`, `array(n, value)`, `len`, `sort`, `sqrt`, `to_float`, `to_int`,
  `abs`, `min`, `max`, `floor`, `sin`, `cos`, `exp`, `log`, `pow`, and for bytes `same(a, i, b, j, n)`, `find(text, pattern, start)`,
  `copy(dst, i, src, j, n)` and `hash(a, i, n)`.

## Memory and safety
No garbage collector. The variable that creates an array owns it, and it is freed when
that block ends. Passing an array to a function lends it. `return` hands it to the caller.
Arrays cannot be copied or reassigned. Indexes are checked, as is division by zero.
Integer overflow wraps around. Recursion that is too deep stops with an error.

## Not there yet
Real string operations, structs, maps, files and input, modules, threads.

## Layout
`greed.py` is the lexer, parser, type checker and LLVM code generator.
`runtime.c` handles printing, errors, sorting (radix sort) and tests.

## License
MIT
