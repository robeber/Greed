#!/usr/bin/env python3
"""Greed: a small, fast, statically typed language. Compiles to LLVM IR; clang does the rest."""
import difflib, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


class CompileError(Exception):
    def __init__(self, pos, msg, hint=None):
        super().__init__(msg)
        self.pos, self.msg, self.hint = pos, msg, hint


# ---------------------------------------------------------------- lexer
TOKEN = re.compile(r"""
 (?P<ws>[ \t]+)|(?P<comment>\#.*)|(?P<float>\d[\d_]*\.\d+(?:[eE][+-]?\d+)?)|(?P<int>\d[\d_]*)
|(?P<name>[A-Za-z_]\w*)|(?P<str>"(?:\\.|[^"\\])*")
|(?P<op>->|\.\.|==|!=|<=|>=|<<|>>|\+=|-=|\*=|/=|[-+*/%<>=&|^()\[\]:,])""", re.X)

KEYWORDS = {"fn", "let", "if", "elif", "else", "while", "for", "in", "return", "break",
            "continue", "test", "assert", "and", "or", "not", "true", "false"}


class Tok:
    def __init__(self, kind, text, pos):
        self.kind, self.text, self.pos = kind, text, pos


def lex(src):
    toks, indents, depth = [], [0], 0
    for ln, line in enumerate(src.split("\n"), 1):
        line = line.rstrip("\r")
        body = line.lstrip(" ")
        if depth == 0:
            if not body or body.startswith("#"):
                continue
            if body.startswith("\t"):
                raise CompileError((ln, 1), "tabs are not allowed for indentation", "use 4 spaces")
            ind = len(line) - len(body)
            if ind > indents[-1]:
                indents.append(ind)
                toks.append(Tok("indent", "", (ln, 1)))
            while ind < indents[-1]:
                indents.pop()
                toks.append(Tok("dedent", "", (ln, 1)))
            if ind != indents[-1]:
                raise CompileError((ln, 1), "indentation does not match any outer block")
        i = 0
        while i < len(line):
            m = TOKEN.match(line, i)
            if not m:
                raise CompileError((ln, i + 1), f"unexpected character {line[i]!r}")
            kind, text = m.lastgroup, m.group()
            if kind == "str":
                for esc in re.finditer(r"\\(.)", text):
                    if esc[1] not in 'nt\\"':
                        raise CompileError((ln, i + 1), f"unknown escape '\\{esc[1]}' in text", 'use \\n \\t \\\\ or \\"')
            if kind not in ("ws", "comment"):
                if kind == "name" and text in KEYWORDS:
                    kind = text
                elif kind == "op":
                    kind = text
                    depth += text in "([" and 1 or 0
                    depth -= text in ")]" and 1 or 0
                toks.append(Tok(kind, text, (ln, i + 1)))
            i = m.end()
        if depth <= 0:
            depth = 0
            toks.append(Tok("newline", "", (ln, len(line) + 1)))
    end = (len(src.split("\n")) + 1, 1)
    toks += [Tok("dedent", "", end) for _ in indents[1:]]
    toks.append(Tok("eof", "", end))
    return toks


# ---------------------------------------------------------------- parser
class Node:
    def __init__(self, kind, pos, **kw):
        self.kind, self.pos = kind, pos
        self.__dict__.update(kw)


PREC = [["or"], ["and"], None, ["==", "!=", "<", "<=", ">", ">="], ["|"], ["^"], ["&"],
        ["<<", ">>"], ["+", "-"], ["*", "/", "%"]]


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    @property
    def cur(self):
        return self.t[self.i]

    def take(self, kind=None, what=None):
        tok = self.cur
        if kind and tok.kind != kind:
            found = tok.text or tok.kind
            raise CompileError(tok.pos, f"expected {what or repr(kind)}, found {found!r}")
        self.i += 1
        return tok

    def accept(self, kind):
        if self.cur.kind == kind:
            return self.take()

    def program(self):
        items = []
        while self.cur.kind != "eof":
            if self.cur.kind == "fn":
                items.append(self.function())
            elif self.cur.kind == "test":
                pos = self.take().pos
                name = self.take("str", "a test name in quotes").text[1:-1]
                items.append(Node("test", pos, name=name, body=self.block()))
            else:
                raise CompileError(self.cur.pos, "only 'fn' and 'test' can appear at the top level")
        return items

    def type(self):
        if self.accept("["):
            elem = self.take("name", "a type").text
            self.take("]")
            if elem not in ELEM:
                raise CompileError(self.cur.pos, "arrays can hold int, float, bool, byte or i32")
            return "[" + elem + "]"
        tok = self.take("name", "a type")
        if tok.text not in ("int", "float", "bool"):
            raise CompileError(tok.pos, f"unknown type '{tok.text}'", "types are int, float, bool, [int], [float], [bool]")
        return tok.text

    def function(self):
        pos = self.take("fn").pos
        name = self.take("name", "a function name").text
        self.take("(")
        params = []
        while self.cur.kind != ")":
            p = self.take("name", "a parameter name")
            self.take(":", "':' and a type")
            params.append((p.text, self.type(), p.pos))
            if not self.accept(","):
                break
        self.take(")")
        ret = self.type() if self.accept("->") else "void"
        return Node("fn", pos, name=name, params=params, ret=ret, body=self.block())

    def block(self):
        self.take(":")
        self.take("newline", "a new line after ':'")
        self.take("indent", "an indented block")
        stmts = []
        while not self.accept("dedent"):
            stmts.append(self.statement())
        return stmts

    def statement(self):
        tok = self.cur
        k, pos = tok.kind, tok.pos
        if k == "if":
            return self.if_()
        if k == "while":
            self.take()
            return Node("while", pos, cond=self.expr(), body=self.block())
        if k == "for":
            self.take()
            var = self.take("name", "a loop variable").text
            self.take("in")
            lo = self.expr()
            self.take("..", "'..' (for i in 0..n)")
            return Node("for", pos, var=var, lo=lo, hi=self.expr(), body=self.block())
        self.take()
        if k == "let":
            name = self.take("name", "a variable name").text
            typ = self.type() if self.accept(":") else None
            self.take("=", "'=' (every variable needs a starting value)")
            node = Node("let", pos, name=name, typ=typ, value=self.expr())
        elif k == "return":
            node = Node("return", pos, value=None if self.cur.kind == "newline" else self.expr())
        elif k in ("break", "continue"):
            node = Node(k, pos)
        elif k == "assert":
            node = Node("assert", pos, cond=self.expr())
        else:
            self.i -= 1
            left = self.expr()
            if self.cur.kind in ("=", "+=", "-=", "*=", "/="):
                op = self.take().kind
                node = Node("assign", pos, target=left, op=op[:-1], value=self.expr())
            else:
                node = Node("exprstmt", pos, value=left)
        self.take("newline", "end of line")
        return node

    def if_(self):
        pos = self.take().pos  # 'if' or 'elif'
        cond, body, other = self.expr(), self.block(), []
        if self.cur.kind == "elif":
            other = [self.if_()]
        elif self.accept("else"):
            other = self.block()
        return Node("if", pos, cond=cond, body=body, other=other)

    def expr(self, level=0):
        if level == len(PREC):
            return self.unary()
        if PREC[level] is None:  # 'not'
            if self.cur.kind == "not":
                pos = self.take().pos
                return Node("unary", pos, op="not", value=self.expr(level))
            return self.expr(level + 1)
        left = self.expr(level + 1)
        while self.cur.kind in PREC[level]:
            op = self.take()
            left = Node("binary", op.pos, op=op.kind, a=left, b=self.expr(level + 1))
        return left

    def unary(self):
        if self.cur.kind == "-":
            pos = self.take().pos
            return Node("unary", pos, op="-", value=self.unary())
        tok = self.take()
        if tok.kind == "int":
            v = int(tok.text.replace("_", ""))
            if v >= 2 ** 63:
                raise CompileError(tok.pos, "integer is too large for int")
            node = Node("int", tok.pos, value=v)
        elif tok.kind == "float":
            node = Node("float", tok.pos, value=float(tok.text.replace("_", "")))
        elif tok.kind in ("true", "false"):
            node = Node("bool", tok.pos, value=tok.kind == "true")
        elif tok.kind == "str":
            node = Node("str", tok.pos, value=tok.text[1:-1])
        elif tok.kind == "(":
            node = self.expr()
            self.take(")")
        elif tok.kind == "name" and self.accept("("):
            args = []
            while self.cur.kind != ")":
                args.append(self.expr())
                if not self.accept(","):
                    break
            self.take(")")
            node = Node("call", tok.pos, name=tok.text, args=args)
        elif tok.kind == "name":
            node = Node("var", tok.pos, name=tok.text)
        else:
            raise CompileError(tok.pos, f"expected a value, found {tok.text or tok.kind!r}")
        while self.cur.kind == "[":
            pos = self.take().pos
            node = Node("index", pos, base=node, index=self.expr())
            self.take("]")
        return node


# ---------------------------------------------------------------- type checker + code generator
LL = {"int": "i64", "float": "double", "bool": "i1", "void": "void"}
ELEM = {"int": "i64", "float": "double", "bool": "i8", "byte": "i8", "i32": "i32"}
BUILTINS = {"find", "copy", "hash", "same", "print", "array", "len", "sort", "sqrt", "to_float", "to_int", "abs", "min", "max",
            "floor", "sin", "cos", "exp", "log", "pow"}


def is_array(t):
    return t.startswith("[")


def llret(t):
    return "{ptr, i64}" if is_array(t) else LL[t]


class Var:
    def __init__(self, typ, slot, owned):
        self.typ, self.slot, self.owned = typ, slot, owned


class Function:
    def __init__(self, gen, name, params, ret):
        self.g, self.name, self.ret = gen, name, ret
        self.allocas, self.code, self.n = [], [], 0
        self.scopes, self.loops = [{}], []
        self.terminated = False
        self.params = []
        for pname, typ, pos in params:
            v = self.declare(pos, pname, typ, owned=False)
            if is_array(typ):
                self.params += [f"ptr %{pname}.p", f"i64 %{pname}.n"]
                self.code += [f"store ptr %{pname}.p, ptr {v.slot}", f"store i64 %{pname}.n, ptr {v.slot}.n"]
            else:
                self.params.append(f"{LL[typ]} %{pname}.v")
                self.code.append(f"store {LL[typ]} %{pname}.v, ptr {v.slot}")

    # ----- helpers
    def tmp(self):
        self.n += 1
        return f"%t{self.n}"

    def label(self):
        self.n += 1
        return f"L{self.n}"

    def emit(self, line):
        self.code.append(line)

    def op(self, rhs):
        t = self.tmp()
        self.emit(f"{t} = {rhs}")
        return t

    def place(self, label):
        self.emit(label + ":")
        self.terminated = False

    def jump(self, label):
        if not self.terminated:
            self.emit(f"br label %{label}")
            self.terminated = True

    def branch(self, cond, a, b):
        self.emit(f"br i1 {cond}, label %{a}, label %{b}")
        self.terminated = True

    def trap_if(self, cond, call):
        bad, ok = self.label(), self.label()
        self.branch(cond, bad, ok)
        self.place(bad)
        self.emit(call)
        self.emit("unreachable")
        self.place(ok)

    def lookup(self, pos, name):
        for s in reversed(self.scopes):
            if name in s:
                return s[name]
        names = [n for scope in self.scopes for n in scope]
        near = difflib.get_close_matches(name, names, 1)
        hint = f"did you mean '{near[0]}'?" if near else f"declare it first with: let {name} = ..."
        raise CompileError(pos, f"'{name}' is not defined", hint)

    def declare(self, pos, name, typ, owned):
        if any(name in s for s in self.scopes):
            raise CompileError(pos, f"'{name}' is already defined", "pick another name, or assign with '=' (no 'let')")
        if name in BUILTINS or name in self.g.sigs:
            raise CompileError(pos, f"'{name}' is already a function name")
        self.n += 1
        slot = f"%{name}.{self.n}"
        if is_array(typ):
            self.allocas += [f"{slot} = alloca ptr", f"{slot}.n = alloca i64"]
        else:
            self.allocas.append(f"{slot} = alloca {LL[typ]}")
        v = self.scopes[-1][name] = Var(typ, slot, owned)
        return v

    def free_scopes(self, start, keep=None):
        """Free arrays owned by scopes[start:], except the one being returned."""
        for scope in self.scopes[start:]:
            for v in scope.values():
                if v.owned and is_array(v.typ) and v is not keep:
                    p = self.op(f"load ptr, ptr {v.slot}")
                    self.emit(f"call void @free(ptr {p})")

    # ----- expressions
    def value(self, e, want=None):
        """Return (type, llvm value). Arrays are (type, (ptr, len))."""
        t, v = getattr(self, "e_" + e.kind)(e)
        if want and t != want:
            hint = "convert with to_float(x) or to_int(x)" if {t, want} == {"int", "float"} else None
            raise CompileError(e.pos, f"expected {want}, got {t}", hint)
        return t, v

    def e_int(self, e):
        return "int", str(e.value)

    def e_float(self, e):
        return "float", "0x" + struct.pack(">d", e.value).hex().upper()

    def e_bool(self, e):
        return "bool", "true" if e.value else "false"

    def e_str(self, e):
        raise CompileError(e.pos, "text can only be used inside print(...)")

    def e_var(self, e):
        v = self.lookup(e.pos, e.name)
        if is_array(v.typ):
            return v.typ, (self.op(f"load ptr, ptr {v.slot}"), self.op(f"load i64, ptr {v.slot}.n"))
        return v.typ, self.op(f"load {LL[v.typ]}, ptr {v.slot}")

    def element(self, e):
        if e.base.kind != "var":
            raise CompileError(e.pos, "only a named array can be indexed", "store it first: let a = ...")
        t, val = self.value(e.base)
        if not is_array(t):
            raise CompileError(e.pos, f"cannot index a value of type {t}")
        _, i = self.value(e.index, "int")
        ptr, n = val
        ok = self.op(f"icmp ult i64 {i}, {n}")
        bad = self.op(f"xor i1 {ok}, true")
        self.trap_if(bad, f"call void @gr_bounds(i64 {e.pos[0]}, i64 {i}, i64 {n})")
        elem = t[1:-1]
        return elem, self.op(f"getelementptr inbounds {ELEM[elem]}, ptr {ptr}, i64 {i}")

    def load_elem(self, elem, addr):
        v = self.op(f"load {ELEM[elem]}, ptr {addr}")
        if elem == "bool":
            return self.op(f"trunc i8 {v} to i1")
        if elem == "byte":
            return self.op(f"zext i8 {v} to i64")
        return self.op(f"sext i32 {v} to i64") if elem == "i32" else v

    def store_elem(self, elem, value, addr, pos):
        if elem == "bool":
            value = self.op(f"zext i1 {value} to i8")
        elif elem in ("byte", "i32"):
            small = self.op(f"trunc i64 {value} to {ELEM[elem]}")
            back = self.op(f"{'zext' if elem == 'byte' else 'sext'} {ELEM[elem]} {small} to i64")
            lost = self.op(f"icmp ne i64 {back}, {value}")
            self.trap_if(lost, f"call void @gr_fail(i64 {pos[0]}, ptr {self.g.string('value does not fit in ' + elem)})")
            value = small
        self.emit(f"store {ELEM[elem]} {value}, ptr {addr}")

    def e_index(self, e):
        elem, addr = self.element(e)
        return ("int" if elem in ("byte", "i32") else elem), self.load_elem(elem, addr)

    def e_unary(self, e):
        t, v = self.value(e.value)
        if e.op == "not" and t == "bool":
            return t, self.op(f"xor i1 {v}, true")
        if e.op == "-" and t == "int":
            return t, self.op(f"sub i64 0, {v}")
        if e.op == "-" and t == "float":
            return t, self.op(f"fneg double {v}")
        raise CompileError(e.pos, f"'{e.op}' does not work on {t}")

    def e_binary(self, e):
        if e.op in ("and", "or"):
            self.n += 1
            slot = f"%sc.{self.n}"
            self.allocas.append(f"{slot} = alloca i1")
            _, a = self.value(e.a, "bool")
            self.emit(f"store i1 {a}, ptr {slot}")
            rhs, end = self.label(), self.label()
            self.branch(a, rhs, end) if e.op == "and" else self.branch(a, end, rhs)
            self.place(rhs)
            _, b = self.value(e.b, "bool")
            self.emit(f"store i1 {b}, ptr {slot}")
            self.jump(end)
            self.place(end)
            return "bool", self.op(f"load i1, ptr {slot}")
        t, a = self.value(e.a)
        _, b = self.value(e.b, t)
        return self.arith(e.pos, e.op, t, a, b)

    def arith(self, pos, op, t, a, b):
        compare = {"==": ("eq", "oeq"), "!=": ("ne", "une"), "<": ("slt", "olt"),
                   "<=": ("sle", "ole"), ">": ("sgt", "ogt"), ">=": ("sge", "oge")}
        if op in compare:
            if t == "int" or (t == "bool" and op in ("==", "!=")):
                return "bool", self.op(f"icmp {compare[op][0]} {LL[t]} {a}, {b}")
            if t == "float":
                return "bool", self.op(f"fcmp {compare[op][1]} double {a}, {b}")
        if t == "float" and op in "+-*/":
            name = {"+": "fadd", "-": "fsub", "*": "fmul", "/": "fdiv"}[op]
            return t, self.op(f"{name} double {a}, {b}")
        if t == "int":
            simple = {"+": "add", "-": "sub", "*": "mul", "&": "and", "|": "or", "^": "xor"}
            if op in simple:
                return t, self.op(f"{simple[op]} i64 {a}, {b}")
            if op in ("<<", ">>"):
                s = self.op(f"and i64 {b}, 63")
                return t, self.op(f"{'shl' if op == '<<' else 'ashr'} i64 {a}, {s}")
            if op in ("/", "%"):
                if b.isdigit() and int(b) > 0:
                    return t, self.op(f"{'sdiv' if op == '/' else 'srem'} i64 {a}, {b}")
                zero = self.op(f"icmp eq i64 {b}, 0")
                self.trap_if(zero, f"call void @gr_fail(i64 {pos[0]}, ptr {self.g.string('division by zero')})")
                m1 = self.op(f"icmp eq i64 {b}, -1")
                mn = self.op(f"icmp eq i64 {a}, -9223372036854775808")
                over = self.op(f"and i1 {m1}, {mn}")
                self.trap_if(over, f"call void @gr_fail(i64 {pos[0]}, ptr {self.g.string('division overflow')})")
                return t, self.op(f"{'sdiv' if op == '/' else 'srem'} i64 {a}, {b}")
        raise CompileError(pos, f"'{op}' does not work on {t}")

    def e_call(self, e, statement=False, takes_array=False, want=None):
        name, args = e.name, e.args

        def count(n):
            if len(args) != n:
                raise CompileError(e.pos, f"{name}() takes {n} argument(s), got {len(args)}")

        if name == "print":
            if not statement:
                raise CompileError(e.pos, "print() does not produce a value")
            for k, a in enumerate(args):
                if k:
                    self.emit("call void @gr_print_space()")
                if a.kind == "str":
                    self.emit(f"call void @gr_print_str(ptr {self.g.string(a.value)})")
                    continue
                t, v = self.value(a)
                if t == "void":
                    raise CompileError(a.pos, "that function returns nothing")
                if t == "[byte]":
                    self.emit(f"call void @gr_print_bytes(ptr {v[0]}, i64 {v[1]})")
                    continue
                if is_array(t):
                    raise CompileError(a.pos, "cannot print a whole array yet", "print its items in a loop")
                if t == "bool":
                    v = self.op(f"zext i1 {v} to i64")
                self.emit(f"call void @gr_print_{t}({'i64' if t == 'bool' else LL[t]} {v})")
            self.emit("call void @gr_print_newline()")
            return "void", None
        if name == "array":
            count(2)
            if not takes_array:
                raise CompileError(e.pos, "give the array a name first", "let a = array(10, 0)")
            _, n = self.value(args[0], "int")
            elem = want[1:-1] if want and is_array(want) else None
            t, fill = self.value(args[1], ("int" if elem in ("byte", "i32") else elem))
            t = elem or t
            if t not in ELEM:
                raise CompileError(args[1].pos, "arrays can hold int, float, bool, byte or i32")
            size = {"bool": 1, "byte": 1, "i32": 4}.get(t, 8)
            ptr = self.op(f"call ptr @gr_alloc(i64 {e.pos[0]}, i64 {n}, i64 {size})")
            head, body, end = self.label(), self.label(), self.label()
            self.n += 1
            i_slot = f"%fill.{self.n}"
            self.allocas.append(f"{i_slot} = alloca i64")
            self.emit(f"store i64 0, ptr {i_slot}")
            self.jump(head)
            self.place(head)
            i = self.op(f"load i64, ptr {i_slot}")
            self.branch(self.op(f"icmp slt i64 {i}, {n}"), body, end)
            self.place(body)
            self.store_elem(t, fill, self.op(f"getelementptr inbounds {ELEM[t]}, ptr {ptr}, i64 {i}"), e.pos)
            self.emit(f"store i64 {self.op(f'add i64 {i}, 1')}, ptr {i_slot}")
            self.jump(head)
            self.place(end)
            return f"[{t}]", (ptr, n)
        if name == "len":
            count(1)
            t, v = self.value(args[0])
            if not is_array(t):
                raise CompileError(e.pos, f"len() needs an array, got {t}")
            return "int", v[1]
        if name == "sort":
            count(1)
            t, v = self.value(args[0])
            if t not in ("[int]", "[float]"):
                raise CompileError(e.pos, f"sort() needs [int] or [float], got {t}")
            self.emit(f"call void @gr_sort_{t[1:-1]}(ptr {v[0]}, i64 {v[1]})")
            return "void", None
        if name in ("sqrt", "to_float", "to_int"):
            count(1)
            src = "int" if name == "to_float" else "float"
            _, v = self.value(args[0], src)
            if name == "sqrt":
                return "float", self.op(f"call double @llvm.sqrt.f64(double {v})")
            if name == "to_float":
                return "float", self.op(f"sitofp i64 {v} to double")
            return "int", self.op(f"call i64 @llvm.fptosi.sat.i64.f64(double {v})")
        def byte_range(ptr_size, at, n):
            """Check that at..at+n lies inside a byte array, then return its address."""
            ptr, size = ptr_size
            too_long = self.op(f"icmp ugt i64 {n}, {size}")
            self.trap_if(too_long, f"call void @gr_bounds(i64 {e.pos[0]}, i64 {n}, i64 {size})")
            past = self.op(f"icmp ugt i64 {at}, {self.op(f'sub i64 {size}, {n}')}")
            self.trap_if(past, f"call void @gr_bounds(i64 {e.pos[0]}, i64 {at}, i64 {size})")
            return self.op(f"getelementptr inbounds i8, ptr {ptr}, i64 {at}")

        if name == "hash":  # hash(a, i, n): a number that identifies the bytes a[i..i+n]
            count(3)
            _, a = self.value(args[0], "[byte]")
            _, i = self.value(args[1], "int")
            _, n = self.value(args[2], "int")
            return "int", self.op(f"call i64 @gr_hash(ptr {byte_range(a, i, n)}, i64 {n})")
        if name == "copy":  # copy(dst, i, src, j, n)
            count(5)
            if not statement:
                raise CompileError(e.pos, "copy() does not produce a value")
            _, a = self.value(args[0], "[byte]")
            _, i = self.value(args[1], "int")
            _, b = self.value(args[2], "[byte]")
            _, j = self.value(args[3], "int")
            _, n = self.value(args[4], "int")
            to, frm = byte_range(a, i, n), byte_range(b, j, n)
            self.emit(f"call void @llvm.memmove.p0.p0.i64(ptr {to}, ptr {frm}, i64 {n}, i1 false)")
            return "void", None
        if name == "find":  # find(text, pattern, start): first match at or after start, else -1
            count(3)
            _, a = self.value(args[0], "[byte]")
            _, p = self.value(args[1], "[byte]")
            _, at = self.value(args[2], "int")
            bad = self.op(f"icmp ugt i64 {at}, {a[1]}")
            self.trap_if(bad, f"call void @gr_bounds(i64 {e.pos[0]}, i64 {at}, i64 {a[1]})")
            return "int", self.op(f"call i64 @gr_find(ptr {a[0]}, i64 {a[1]}, ptr {p[0]}, i64 {p[1]}, i64 {at})")
        if name == "same":  # same(a, i, b, j, n): are a[i..i+n] and b[j..j+n] equal?
            count(5)
            _, a = self.value(args[0], "[byte]")
            _, i = self.value(args[1], "int")
            _, b = self.value(args[2], "[byte]")
            _, j = self.value(args[3], "int")
            _, n = self.value(args[4], "int")
            where = [byte_range(a, i, n), byte_range(b, j, n)]
            diff = self.op(f"call i32 @memcmp(ptr {where[0]}, ptr {where[1]}, i64 {n})")
            return "bool", self.op(f"icmp eq i32 {diff}, 0")
        if name in ("abs", "min", "max"):
            count(1 if name == "abs" else 2)
            t, a = self.value(args[0])
            if t not in ("int", "float"):
                raise CompileError(e.pos, f"{name}() needs numbers, got {t}")
            f = t == "float"
            if name == "abs":
                call = f"@llvm.fabs.f64(double {a})" if f else f"@llvm.abs.i64(i64 {a}, i1 false)"
            else:
                _, b = self.value(args[1], t)
                which = {"min": ("smin", "minnum"), "max": ("smax", "maxnum")}[name][f]
                call = f"@llvm.{which}.{'f64' if f else 'i64'}({LL[t]} {a}, {LL[t]} {b})"
            return t, self.op(f"call {LL[t]} {call}")
        if name in ("floor", "sin", "cos", "exp", "log", "pow"):
            count(2 if name == "pow" else 1)
            vals = ", ".join("double " + self.value(a, "float")[1] for a in args)
            return "float", self.op(f"call double @llvm.{name}.f64({vals})")
        if name not in self.g.sigs:
            near = difflib.get_close_matches(name, list(self.g.sigs) + sorted(BUILTINS), 1)
            raise CompileError(e.pos, f"unknown function '{name}'", f"did you mean '{near[0]}'?" if near else None)
        params, ret = self.g.sigs[name]
        count(len(params))
        if is_array(ret) and not takes_array:
            raise CompileError(e.pos, "give the returned array a name first", f"let result = {name}(...)")
        passed = []
        for a, want in zip(args, params):
            _, v = self.value(a, want)  # array arguments are borrowed, never copied
            if is_array(want):
                if a.kind != "var":
                    raise CompileError(a.pos, "pass a named array", "let a = ... first")
                passed += [f"ptr {v[0]}", f"i64 {v[1]}"]
            else:
                passed.append(f"{LL[want]} {v}")
        call = f"call {llret(ret)} @f.{name}({', '.join(passed)})"
        if ret == "void":
            self.emit(call)
            return "void", None
        r = self.op(call)
        if is_array(ret):
            return ret, (self.op(f"extractvalue {{ptr, i64}} {r}, 0"), self.op(f"extractvalue {{ptr, i64}} {r}, 1"))
        return ret, r

    def new_array_or_value(self, e, want=None):
        if e.kind == "str":
            if want and want != "[byte]":
                raise CompileError(e.pos, f"expected {want}, got [byte]")
            name = self.g.string(e.value)
            n = self.g.strings[e.value][1] - 1
            ptr = self.op(f"call ptr @gr_alloc(i64 {e.pos[0]}, i64 {n}, i64 1)")
            self.emit(f"call void @llvm.memcpy.p0.p0.i64(ptr {ptr}, ptr {name}, i64 {n}, i1 false)")
            return "[byte]", (ptr, str(n))
        if e.kind == "call":
            t, v = self.e_call(e, takes_array=True, want=want)
            if want and t != want:
                raise CompileError(e.pos, f"expected {want}, got {t}")
            return t, v
        return self.value(e, want)

    def cond(self, e, yes, no):
        """Jump straight to 'yes' or 'no', so 'and'/'or'/'not' need no temporary value."""
        if e.kind == "binary" and e.op in ("and", "or"):
            mid = self.label()
            self.cond(e.a, mid, no) if e.op == "and" else self.cond(e.a, yes, mid)
            self.place(mid)
            self.cond(e.b, yes, no)
        elif e.kind == "unary" and e.op == "not":
            self.cond(e.value, no, yes)
        else:
            _, c = self.value(e, "bool")
            self.branch(c, yes, no)

    # ----- statements
    def block(self, stmts):
        self.scopes.append({})
        for s in stmts:
            if self.terminated:
                raise CompileError(s.pos, "this line can never run")
            getattr(self, "s_" + s.kind)(s)
        if not self.terminated:
            self.free_scopes(len(self.scopes) - 1)
        self.scopes.pop()

    def s_let(self, s):
        t, v = self.new_array_or_value(s.value, s.typ)
        if t == "void":
            raise CompileError(s.pos, "that function returns nothing")
        if is_array(t):
            if s.value.kind not in ("call", "str"):
                raise CompileError(s.pos, "arrays are not copied implicitly",
                                   "an array has one owner; use the original name")
            var = self.declare(s.pos, s.name, t, owned=True)
            self.emit(f"store ptr {v[0]}, ptr {var.slot}")
            self.emit(f"store i64 {v[1]}, ptr {var.slot}.n")
        else:
            var = self.declare(s.pos, s.name, t, owned=False)
            self.emit(f"store {LL[t]} {v}, ptr {var.slot}")

    def s_assign(self, s):
        target = s.target
        if target.kind == "var":
            var = self.lookup(target.pos, target.name)
            if is_array(var.typ):
                raise CompileError(s.pos, "a whole array cannot be reassigned", "change its items: a[i] = x")
            typ, addr = var.typ, var.slot
        elif target.kind == "index":
            elem, addr = self.element(target)
            typ = "int" if elem in ("byte", "i32") else elem
        else:
            raise CompileError(s.pos, "cannot assign to this")
        _, v = self.value(s.value, typ)
        if s.op:
            old = self.load_elem(elem, addr) if target.kind == "index" else self.op(f"load {LL[typ]}, ptr {addr}")
            _, v = self.arith(s.pos, s.op, typ, old, v)
        if target.kind == "index":
            self.store_elem(elem, v, addr, s.pos)
        else:
            self.emit(f"store {LL[typ]} {v}, ptr {addr}")

    def s_exprstmt(self, s):
        if s.value.kind != "call":
            raise CompileError(s.pos, "this line does nothing")
        self.e_call(s.value, statement=True)

    def s_assert(self, s):
        _, c = self.value(s.cond, "bool")
        bad = self.op(f"xor i1 {c}, true")
        self.trap_if(bad, f"call void @gr_fail(i64 {s.pos[0]}, ptr {self.g.string('assertion failed')})")

    def s_return(self, s):
        keep, v = None, None
        if s.value is None:
            if self.ret != "void":
                raise CompileError(s.pos, f"this function must return {self.ret}")
        elif self.ret == "void":
            raise CompileError(s.pos, "this function has no return type", "add '-> type' after the parameters")
        else:
            _, v = self.new_array_or_value(s.value, self.ret)
            if is_array(self.ret) and s.value.kind == "var":
                keep = self.lookup(s.pos, s.value.name)
                if not keep.owned:
                    raise CompileError(s.pos, "cannot return an array that was passed in",
                                       "the caller still owns it")
        self.free_scopes(0, keep)
        if self.ret == "void":
            self.emit("ret void")
        elif is_array(self.ret):
            a = self.op(f"insertvalue {{ptr, i64}} undef, ptr {v[0]}, 0")
            b = self.op(f"insertvalue {{ptr, i64}} {a}, i64 {v[1]}, 1")
            self.emit(f"ret {{ptr, i64}} {b}")
        else:
            self.emit(f"ret {LL[self.ret]} {v}")
        self.terminated = True

    def s_if(self, s):
        then, other, end = self.label(), self.label(), self.label()
        self.cond(s.cond, then, other)
        reached = False
        for label, body in ((then, s.body), (other, s.other)):
            self.place(label)
            self.block(body)
            if not self.terminated:
                reached = True
                self.jump(end)
        if reached:
            self.place(end)
        else:
            self.terminated = True

    def loop(self, body, cont, end):
        self.loops.append([cont, end, len(self.scopes), False])
        self.block(body)
        return self.loops.pop()[3]

    def s_while(self, s):
        head, body, end = self.label(), self.label(), self.label()
        self.jump(head)
        self.place(head)
        forever = s.cond.kind == "bool" and s.cond.value
        self.cond(s.cond, body, end)
        self.place(body)
        used_break = self.loop(s.body, head, end)
        self.jump(head)
        self.place(end)
        if forever and not used_break:  # 'while true' without 'break' never gets here
            self.emit("unreachable")
            self.terminated = True

    def s_for(self, s):
        _, lo = self.value(s.lo, "int")
        _, hi = self.value(s.hi, "int")
        self.scopes.append({})
        var = self.declare(s.pos, s.var, "int", owned=False)
        self.n += 1
        counter = f"%for.{self.n}"
        self.allocas.append(f"{counter} = alloca i64")
        self.emit(f"store i64 {lo}, ptr {counter}")
        head, body, step, end = (self.label() for _ in range(4))
        self.jump(head)
        self.place(head)
        i = self.op(f"load i64, ptr {counter}")
        self.branch(self.op(f"icmp slt i64 {i}, {hi}"), body, end)
        self.place(body)
        self.emit(f"store i64 {i}, ptr {var.slot}")
        self.loop(s.body, step, end)
        self.jump(step)
        self.place(step)
        j = self.op(f"load i64, ptr {counter}")
        self.emit(f"store i64 {self.op(f'add nsw i64 {j}, 1')}, ptr {counter}")
        self.jump(head)
        self.place(end)
        self.scopes.pop()

    def leave_loop(self, s, which):
        if not self.loops:
            raise CompileError(s.pos, f"'{s.kind}' only works inside a loop")
        if which == 1:
            self.loops[-1][3] = True
        self.free_scopes(self.loops[-1][2])
        self.jump(self.loops[-1][which])

    def s_continue(self, s):
        self.leave_loop(s, 0)

    def s_break(self, s):
        self.leave_loop(s, 1)

    def finish(self, pos, symbol):
        if not self.terminated:
            if self.ret != "void":
                raise CompileError(pos, f"'{self.name}' can reach its end without returning {self.ret}")
            self.free_scopes(0)
            self.emit("ret void")
        body = "\n".join("  " + l if not l.endswith(":") else l for l in self.allocas + self.code)
        return f"define internal {llret(self.ret)} @{symbol}({', '.join(self.params)}) {{\nentry:\n{body}\n}}\n"


class Generator:
    def __init__(self):
        self.strings, self.sigs = {}, {}

    def string(self, text):
        if text not in self.strings:
            raw = text.encode().decode("unicode_escape").encode("latin-1") if "\\" in text else text.encode()
            data = "".join(f"\\{b:02X}" for b in raw + b"\0")
            self.strings[text] = (f"@s{len(self.strings)}", len(raw) + 1, data)
        return self.strings[text][0]

    def compile(self, items, test_mode):
        for f in items:
            if f.kind == "fn":
                if f.name in self.sigs or f.name in BUILTINS:
                    raise CompileError(f.pos, f"function '{f.name}' is already defined")
                self.sigs[f.name] = ([t for _, t, _ in f.params], f.ret)
        out, tests = [], []
        for item in items:
            if item.kind == "fn":
                fn = Function(self, item.name, item.params, item.ret)
                symbol = "f." + item.name
            else:
                fn = Function(self, item.name, [], "void")
                symbol = f"test.{len(tests)}"
                tests.append((symbol, self.string(item.name)))
            fn.block(item.body)
            out.append(fn.finish(item.pos, symbol))
        if test_mode:
            calls = "".join(f"  call void @gr_test(ptr @{s}, ptr {n})\n" for s, n in tests)
            out.append(f"define i32 @main() {{\n  call void @gr_init()\n{calls}  %r = call i32 @gr_test_summary()\n  ret i32 %r\n}}\n")
        else:
            if self.sigs.get("main") != ([], "void"):
                raise CompileError((1, 1), "a program needs 'fn main():' with no parameters")
            out.append("define i32 @main() {\n  call void @gr_init()\n  call void @f.main()\n  ret i32 0\n}\n")
        decls = """declare noalias nonnull ptr @gr_alloc(i64, i64, i64) allocsize(1,2)
declare void @gr_init()
declare i64 @gr_find(ptr, i64, ptr, i64, i64)
declare i64 @gr_hash(ptr, i64)
declare void @llvm.memmove.p0.p0.i64(ptr, ptr, i64, i1)
declare void @llvm.memcpy.p0.p0.i64(ptr, ptr, i64, i1)
declare void @gr_print_bytes(ptr, i64)
declare i32 @memcmp(ptr, ptr, i64)
declare i64 @llvm.abs.i64(i64, i1)
declare i64 @llvm.smin.i64(i64, i64)
declare i64 @llvm.smax.i64(i64, i64)
declare double @llvm.fabs.f64(double)
declare double @llvm.minnum.f64(double, double)
declare double @llvm.maxnum.f64(double, double)
declare double @llvm.floor.f64(double)
declare double @llvm.sin.f64(double)
declare double @llvm.cos.f64(double)
declare double @llvm.exp.f64(double)
declare double @llvm.log.f64(double)
declare double @llvm.pow.f64(double, double)
declare void @free(ptr)
declare void @gr_bounds(i64, i64, i64) cold noreturn
declare void @gr_fail(i64, ptr) cold noreturn
declare void @gr_print_int(i64)
declare void @gr_print_bool(i64)
declare void @gr_print_float(double)
declare void @gr_print_str(ptr)
declare void @gr_print_space()
declare void @gr_print_newline()
declare void @gr_sort_int(ptr, i64)
declare void @gr_sort_float(ptr, i64)
declare void @gr_test(ptr, ptr)
declare i32 @gr_test_summary()
declare double @llvm.sqrt.f64(double)
declare i64 @llvm.fptosi.sat.i64.f64(double)
"""
        strings = "".join(f'{n} = private constant [{l} x i8] c"{d}"\n' for n, l, d in self.strings.values())
        return strings + decls + "".join(out)


def build(path, output, test_mode=False, emit_ir=False, check_only=False):
    try:
        src = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        sys.exit(f"error: cannot read {path}: {e}")
    try:
        ir = Generator().compile(Parser(lex(src)).program(), test_mode)
    except RecursionError:
        sys.exit(f"error: {path}: code is nested too deeply")
    except CompileError as e:
        line, col = e.pos
        lines = src.split("\n")
        text = lines[line - 1] if 0 < line <= len(lines) else ""
        print(f"error: {e.msg}\n  --> {path}:{line}:{col}\n   | {text}\n   | {' ' * (col - 1)}^", file=sys.stderr)
        if e.hint:
            print(f"  hint: {e.hint}", file=sys.stderr)
        sys.exit(1)
    if check_only:
        print("ok")
        return
    if emit_ir:
        print(ir)
        return
    with tempfile.TemporaryDirectory() as tmp:
        ll = os.path.join(tmp, "program.ll")
        with open(ll, "w", encoding="utf-8") as f:
            f.write(ir)
        compile_native(ll, output)


def clang_path():
    found = shutil.which(os.environ.get("GREED_CC", "clang"))
    if not found:
        sys.exit("error: clang was not found. Install LLVM/clang and add it to your PATH.")
    return found


def target_triple():
    """GREED_TARGET cross-compiles; otherwise ask clang what it builds for."""
    return os.environ.get("GREED_TARGET") or subprocess.run(
        [clang_path(), "-dumpmachine"], capture_output=True, text=True, check=True).stdout.strip()


def windows_target():
    triple = target_triple()
    return "windows" in triple or "mingw" in triple


def compile_native(ll, output):
    triple = target_triple()
    windows = windows_target()
    cmd = [clang_path(), "-O3", "-Wno-override-module", ll, os.path.join(HERE, "runtime.c"), "-o", output]
    if os.environ.get("GREED_TARGET"):
        cmd += [f"--target={triple}", "-march=x86-64-v2"]  # the other machine's CPU is unknown
    else:
        cmd += ["-march=native"]
    if windows:  # give programs the same 8 MB stack that Linux does
        cmd += ["-Wl,/STACK:8388608" if "msvc" in triple else "-Wl,--stack,8388608"]
    else:
        cmd += ["-flto", "-lm"]
    if subprocess.run(cmd).returncode:
        sys.exit("error: clang could not build the program (see its message above)")


def main():
    usage = "usage: greed.py run|build|test|check|ir FILE.greed [-o OUT]"
    if len(sys.argv) < 3 or sys.argv[1] not in ("run", "build", "test", "ir", "check"):
        sys.exit(usage)
    cmd, path = sys.argv[1], sys.argv[2]
    if cmd == "check":
        return build(path, None, check_only=True, test_mode=True)
    if cmd == "ir":
        return build(path, None, emit_ir=True)
    if cmd == "build":
        out = sys.argv[4] if sys.argv[3:4] == ["-o"] and len(sys.argv) > 4 else os.path.splitext(path)[0]
        if os.path.abspath(out) == os.path.abspath(path):
            out += ".out"
        if windows_target() and not out.lower().endswith(".exe"):
            out += ".exe"
        return build(path, out)
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "program.exe" if windows_target() else "program")
        build(path, exe, test_mode=cmd == "test")
        runner = os.environ.get("GREED_RUNNER")  # for example: wine
        code = subprocess.run([runner, exe] if runner else [exe]).returncode
        sys.exit(code if code >= 0 else 128 - code)


if __name__ == "__main__":
    main()
