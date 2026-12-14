"""A Structured Text (IEC 61131-3) interpreter for the sorter project.

Executes the subset of ST the sorter program uses:

    FUNCTION_BLOCK / END_FUNCTION_BLOCK, PROGRAM / END_PROGRAM
    VAR_INPUT / VAR_OUTPUT / VAR / END_VAR declarations
    BOOL, INT, TIME types; T#100MS time literals; TRUE/FALSE
    assignments, IF / ELSIF / ELSE / END_IF
    AND OR NOT XOR, = <> < > <= >=, + - * , parentheses
    FB instances declared in VAR and called as  name(IN := x, PT := t);
    FB output access as  name.Q, name.ET
    (* block comments *) and // line comments

The evaluator runs one CYCLE per call with a fixed dt; TON timers are
provided natively by the runtime (IEC 61131-3 standard function block:
Q rises when IN has been TRUE for PT, ET accumulates while IN).

Anything outside the subset raises ParseError with a line number - the
interpreter refuses to guess, which is the check E02 relies on.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .errors import ParseError


# --------------------------------------------------------------------------
# lexer
# --------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"""
      (?P<ws>\s+)
    | (?P<comment>\(\*.*?\*\)|//[^\n]*)
    | (?P<time>T\#[0-9]+(?:\.[0-9]+)?(?:MS|S|M|H))
    | (?P<num>\d+\.\d+|\d+)
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<op>:=|<=|>=|<>|[-+*/()<>=;:,.])
""", re.VERBOSE | re.IGNORECASE | re.DOTALL)

_KEYWORDS = {"program", "end_program", "function_block", "end_function_block",
             "var_input", "var_output", "var", "end_var", "if", "then",
             "elsif", "else", "end_if", "and", "or", "not", "xor", "mod",
             "true", "false", "bool", "int", "time", "real"}


def tokenize(src: str):
    """(kind, value, line) tuples; kinds: time num name op."""
    tokens = []
    pos = 0
    line = 1
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m:
            raise ParseError(f"line {line}: unexpected character {src[pos]!r}")
        text = m.group(0)
        kind = m.lastgroup
        if kind in ("ws", "comment"):
            line += text.count("\n")
        else:
            if kind == "name" and text.lower() in _KEYWORDS:
                tokens.append(("kw", text.lower(), line))
            else:
                tokens.append((kind, text, line))
        pos = m.end()
    tokens.append(("eof", "", line))
    return tokens


# --------------------------------------------------------------------------
# parser (statements + expressions)
# --------------------------------------------------------------------------
@dataclass
class VarDecl:
    name: str
    type: str
    direction: str                    # input / output / internal


@dataclass
class FBCall:
    instance: str
    args: dict                        # param name -> expression AST


@dataclass
class Assign:
    target: str
    expr: object


@dataclass
class If:
    branches: list                    # [(cond_ast, [stmts]), ...]
    else_body: list


@dataclass
class FBDecl:
    name: str
    fb_type: str


@dataclass
class ParsedUnit:
    kind: str                         # "program" | "function_block"
    name: str
    vars: list
    fbs: list
    body: list


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def expect(self, kind, value=None):
        k, v, line = self.peek()
        if k != kind or (value is not None and v.lower() != value.lower()):
            raise ParseError(f"line {line}: expected {value or kind}, "
                             f"got {v!r}")
        return self.next()

    def accept(self, kind, value):
        k, v, _line = self.peek()
        if k == kind and v.lower() == value.lower():
            self.next()
            return True
        return False

    # -- units ---------------------------------------------------------
    def parse_unit(self):
        k, v, _line = self.peek()
        if k == "kw" and v == "function_block":
            return self._parse_fb()
        if k == "kw" and v == "program":
            return self._parse_program()
        raise ParseError(f"line {self.peek()[2]}: expected FUNCTION_BLOCK "
                         f"or PROGRAM, got {v!r}")

    def _parse_fb(self):
        self.expect("kw", "function_block")
        _k, name, _l = self.expect("name")
        vars_, fbs = self._parse_var_sections()
        body = self._parse_body(stop="end_function_block")
        self.expect("kw", "end_function_block")
        return ParsedUnit("function_block", name, vars_, fbs, body)

    def _parse_program(self):
        self.expect("kw", "program")
        _k, name, _l = self.expect("name")
        vars_, fbs = self._parse_var_sections()
        body = self._parse_body(stop="end_program")
        self.expect("kw", "end_program")
        return ParsedUnit("program", name, vars_, fbs, body)

    def _parse_var_sections(self):
        vars_, fbs = [], []
        while True:
            k, v, _line = self.peek()
            if k != "kw" or v not in ("var_input", "var_output", "var"):
                break
            direction = {"var_input": "input", "var_output": "output",
                         "var": "internal"}[v]
            self.next()
            while True:
                k, v, _l = self.peek()
                if k == "kw" and v == "end_var":
                    self.next()
                    break
                _k, name, line = self.expect("name")
                self.expect("op", ":")
                k, typ, tline = self.peek()
                if k not in ("name", "kw"):
                    raise ParseError(f"line {tline}: expected a type, got "
                                     f"{typ!r}")
                self.next()
                if typ.upper() in ("TON", "TOF", "CTU"):
                    if direction != "internal":
                        raise ParseError(f"line {tline}: FB instance "
                                         f"{name} must be declared in VAR")
                    fbs.append(FBDecl(name, typ.upper()))
                elif typ.lower() in ("bool", "int", "time", "real"):
                    vars_.append(VarDecl(name, typ.lower(), direction))
                else:
                    # user-defined FB instance; resolved at instantiation
                    # (ParseError there if the FB type is never defined)
                    if direction != "internal":
                        raise ParseError(f"line {tline}: FB instance "
                                         f"{name} must be declared in VAR")
                    fbs.append(FBDecl(name, typ))
                if not self.accept("op", ";"):
                    raise ParseError(f"line {self.peek()[2]}: expected ; "
                                     f"after declaration of {name}")
        return vars_, fbs

    def _parse_body(self, stop):
        body = []
        while True:
            k, v, line = self.peek()
            if k == "kw" and v == stop:
                return body
            if k == "eof":
                raise ParseError(f"line {line}: unexpected end of file, "
                                 f"missing {stop}")
            body.append(self._parse_statement())

    def _parse_statement(self):
        k, v, line = self.peek()
        if k == "kw" and v == "if":
            return self._parse_if()
        if k == "name":
            # assignment or FB call
            name = self.next()[1]
            if self.accept("op", ":="):
                expr = self._parse_expr()
                self.expect("op", ";")
                return Assign(name, expr)
            if self.accept("op", "("):
                args = {}
                while True:
                    _k, pname, pl = self.expect("name")
                    self.expect("op", ":=")
                    args[pname] = self._parse_expr()
                    if self.accept("op", ")"):
                        break
                    self.expect("op", ",")
                self.expect("op", ";")
                return FBCall(name, args)
        raise ParseError(f"line {line}: expected assignment or FB call, "
                         f"got {v!r}")

    def _parse_if(self):
        self.expect("kw", "if")
        branches = []
        cond = self._parse_expr()
        self.expect("kw", "then")
        branches.append((cond, self._parse_body(stop=None) if False else
                         self._parse_stmts_until(("elsif", "else",
                                                  "end_if"))))
        while True:
            k, v, _line = self.peek()
            if k == "kw" and v == "elsif":
                self.next()
                c = self._parse_expr()
                self.expect("kw", "then")
                branches.append((c, self._parse_stmts_until(
                    ("elsif", "else", "end_if"))))
            elif k == "kw" and v == "else":
                self.next()
                else_body = self._parse_stmts_until(("end_if",))
                self.expect("kw", "end_if")
                self.accept("op", ";")
                return If(branches, else_body)
            elif k == "kw" and v == "end_if":
                self.next()
                self.accept("op", ";")
                return If(branches, [])
            else:
                raise ParseError(f"line {self.peek()[2]}: expected ELSIF, "
                                 f"ELSE or END_IF, got {v!r}")

    def _parse_stmts_until(self, stop_words):
        stmts = []
        while True:
            k, v, line = self.peek()
            if k == "kw" and v in stop_words:
                return stmts
            if k == "eof":
                raise ParseError(f"line {line}: unexpected EOF, expected "
                                 f"one of {stop_words}")
            stmts.append(self._parse_statement())

    # -- expressions (precedence climbing) ------------------------------
    def _parse_expr(self):
        return self._parse_or()

    def _parse_or(self):
        left = self._parse_xor()
        while True:
            k, v, _l = self.peek()
            if k == "kw" and v == "or":
                self.next()
                right = self._parse_xor()
                left = ("or", left, right)
            else:
                return left

    def _parse_xor(self):
        left = self._parse_and()
        while True:
            k, v, _l = self.peek()
            if k == "kw" and v == "xor":
                self.next()
                right = self._parse_and()
                left = ("xor", left, right)
            else:
                return left

    def _parse_and(self):
        left = self._parse_not()
        while True:
            k, v, _l = self.peek()
            if k == "kw" and v == "and":
                self.next()
                right = self._parse_not()
                left = ("and", left, right)
            else:
                return left

    def _parse_not(self):
        k, v, _l = self.peek()
        if k == "kw" and v == "not":
            self.next()
            return ("not", self._parse_not())
        return self._parse_cmp()

    def _parse_cmp(self):
        left = self._parse_add()
        k, v, _l = self.peek()
        if k == "op" and v in ("=", "<>", "<", ">", "<=", ">="):
            self.next()
            right = self._parse_add()
            return ("cmp", v, left, right)
        return left

    def _parse_add(self):
        left = self._parse_mul()
        while True:
            k, v, _l = self.peek()
            if k == "op" and v in ("+", "-"):
                self.next()
                right = self._parse_mul()
                left = ("bin", v, left, right)
            else:
                return left

    def _parse_mul(self):
        left = self._parse_unary()
        while True:
            k, v, _l = self.peek()
            if k == "op" and v in ("*", "/"):
                self.next()
                right = self._parse_unary()
                left = ("bin", v, left, right)
            else:
                return left

    def _parse_unary(self):
        k, v, _l = self.peek()
        if k == "op" and v == "-":
            self.next()
            return ("neg", self._parse_unary())
        if k == "op" and v == "(":
            self.next()
            e = self._parse_expr()
            self.expect("op", ")")
            return e
        k, v, line = self.next()
        if k == "time":
            return ("time", _parse_time_literal(v))
        if k == "num":
            return ("num", float(v) if "." in v else int(v))
        if k == "kw" and v == "true":
            return ("num", True)
        if k == "kw" and v == "false":
            return ("num", False)
        if k == "name":
            if self.accept("op", "."):
                _k, attr, _l = self.expect("name")
                return ("fb_out", v, attr)
            return ("var", v)
        raise ParseError(f"line {line}: unexpected token {v!r} in expression")


def _parse_time_literal(text: str) -> float:
    """T#100MS / T#2.5S / T#1M -> seconds."""
    m = re.fullmatch(r"T#([0-9]+(?:\.[0-9]+)?)(MS|S|M|H)",
                     text, re.IGNORECASE)
    if not m:
        raise ParseError(f"bad time literal {text!r}")
    val = float(m.group(1))
    unit = m.group(2).upper()
    return val * {"MS": 1e-3, "S": 1.0, "M": 60.0, "H": 3600.0}[unit]


def parse_st(src: str):
    """Parse an ST source file into a list of ParsedUnit."""
    units = []
    parser = _Parser(tokenize(src))
    while parser.peek()[0] != "eof":
        units.append(parser.parse_unit())
    if not units:
        raise ParseError("empty ST source")
    return units


# --------------------------------------------------------------------------
# runtime: TON + evaluator
# --------------------------------------------------------------------------
class TON:
    """IEC 61131-3 on-delay timer (runtime-provided standard FB)."""

    def __init__(self):
        self.in_r = False
        self.pt = 0.0
        self.et = 0.0
        self.q = False

    def call(self, args, dt: float):
        self.in_r = bool(self._val(args.get("IN", False)))
        self.pt = float(self._val(args.get("PT", 0.0)))
        if self.in_r:
            self.et = min(self.et + dt, self.pt)
            self.q = self.et >= self.pt - 1e-12
        else:
            self.et = 0.0
            self.q = False
        return self

    @staticmethod
    def _val(v):
        return v


class Interpreter:
    """Executes parsed ST units cycle by cycle."""

    def __init__(self, units: list, dt: float):
        self.dt = float(dt)
        self.program = None
        self.fb_defs = {}
        for u in units:
            if u.kind == "program":
                self.program = u
            else:
                self.fb_defs[u.name] = u
        if self.program is None:
            raise ParseError("no PROGRAM unit found")
        self.globals = {}                     # flat variable space
        self.fb_instances = {}                # name -> runtime object
        self.fb_inst_types = {}               # name -> FB type name
        self._instantiate(self.program)

    def _instantiate(self, unit, prefix=""):
        for v in unit.vars:
            init = False if v.type == "bool" else (
                0.0 if v.type == "time" else 0)
            self.globals[prefix + v.name] = init
        for fb in unit.fbs:
            key = prefix + fb.name
            self.fb_inst_types[key] = fb.fb_type
            if fb.fb_type == "TON":
                self.fb_instances[key] = TON()
            elif fb.fb_type in self.fb_defs:
                self.fb_instances[key] = self._new_fb_scope(
                    self.fb_defs[fb.fb_type])
            else:
                raise ParseError(f"instance {fb.name!r} has undefined FB "
                                 f"type {fb.fb_type!r}")
        # function-block bodies are only executed when called; their VARs
        # are per-instance and created at instantiation

    # ------------------------------------------------------------------
    def set_variable(self, name, value):
        """External (SCADA-style) write into a program variable."""
        if name not in self.globals:
            raise KeyError(f"unknown variable {name!r}")
        cur = self.globals[name]
        self.globals[name] = type(cur)(value) if isinstance(cur, bool) \
            else float(value) if isinstance(cur, float) else int(value)

    def get_variable(self, name):
        return self.globals[name]

    def run_cycle(self):
        """Execute one program cycle (dt as configured)."""
        self._exec_body(self.program.body, prefix="")

    # ------------------------------------------------------------------
    def _exec_body(self, body, prefix, locals_=None, fb_state=None):
        for stmt in body:
            self._exec_stmt(stmt, prefix, locals_, fb_state)

    def _exec_stmt(self, stmt, prefix, locals_, fb_state):
        if isinstance(stmt, Assign):
            value = self._eval(stmt.expr, prefix, locals_, fb_state)
            self._assign(stmt.target, value, prefix, locals_, fb_state)
        elif isinstance(stmt, FBCall):
            self._call_fb(stmt, prefix, locals_, fb_state)
        elif isinstance(stmt, If):
            for cond, body in stmt.branches:
                if self._truthy(self._eval(cond, prefix, locals_, fb_state)):
                    self._exec_body(body, prefix, locals_, fb_state)
                    return
            self._exec_body(stmt.else_body, prefix, locals_, fb_state)
        else:
            raise ParseError(f"unsupported statement {type(stmt).__name__}")

    def _assign(self, target, value, prefix, locals_, fb_state):
        if locals_ is not None and target in locals_:
            locals_[target] = value
            return
        key = prefix + target
        if key not in self.globals:
            raise ParseError(f"assignment to undeclared variable {target!r}")
        cur = self.globals[key]
        if isinstance(cur, bool):
            self.globals[key] = bool(value)
        elif isinstance(cur, float):
            self.globals[key] = float(value)
        else:
            self.globals[key] = int(value)

    def _call_fb(self, stmt: FBCall, prefix, locals_, fb_state):
        inst_key = prefix + stmt.instance
        ftype = self._fb_type(inst_key, fb_state)
        if ftype is None:
            raise ParseError(f"call to unknown FB instance {stmt.instance!r}")
        args = {k: self._eval(e, prefix, locals_, fb_state)
                for k, e in stmt.args.items()}
        if ftype == "TON":
            self._fb_obj(inst_key, fb_state).call(args, self.dt)
            return
        state = self._fb_obj(inst_key, fb_state)
        self._run_user_fb(self.fb_defs[ftype], state, args)

    def _fb_type(self, inst_key, fb_state):
        if fb_state is not None and inst_key in fb_state["__fbtypes__"]:
            return fb_state["__fbtypes__"][inst_key]
        return self.fb_inst_types.get(inst_key)

    def _fb_obj(self, inst_key, fb_state):
        if fb_state is not None and inst_key in fb_state["__fbs__"]:
            return fb_state["__fbs__"][inst_key]
        return self.fb_instances[inst_key]

    def _new_fb_scope(self, unit: ParsedUnit) -> dict:
        state = {"__vars__": {}, "__fbs__": {}, "__fbtypes__": {}}
        for v in unit.vars:
            state["__vars__"][v.name] = False if v.type == "bool" else (
                0.0 if v.type == "time" else 0)
        for fb in unit.fbs:
            state["__fbtypes__"][fb.name] = fb.fb_type
            if fb.fb_type == "TON":
                state["__fbs__"][fb.name] = TON()
            elif fb.fb_type in self.fb_defs:
                state["__fbs__"][fb.name] = self._new_fb_scope(
                    self.fb_defs[fb.fb_type])
            else:
                raise ParseError(f"instance {fb.name!r} has undefined FB "
                                 f"type {fb.fb_type!r}")
        return state

    def _run_user_fb(self, unit: ParsedUnit, state: dict, args: dict):
        varspace = state["__vars__"]
        for v in unit.vars:
            if v.direction == "input" and v.name in args:
                varspace[v.name] = args[v.name]
        self._exec_body(unit.body, prefix="", locals_=varspace,
                        fb_state=state)

    # ------------------------------------------------------------------
    def _truthy(self, v):
        return bool(v)

    def _eval(self, node, prefix, locals_, fb_state):
        kind = node[0]
        if kind == "num":
            return node[1]
        if kind == "time":
            return node[1]
        if kind == "var":
            name = node[1]
            if locals_ is not None and name in locals_:
                return locals_[name]
            key = prefix + name
            if key in self.globals:
                return self.globals[key]
            if name in self.globals:
                return self.globals[name]
            raise ParseError(f"undefined variable {name!r}")
        if kind == "fb_out":
            inst, attr = node[1], node[2]
            inst_key = prefix + inst
            ftype = self._fb_type(inst_key, fb_state)
            if ftype is None:
                raise ParseError(f"undefined FB instance {inst!r}")
            obj = self._fb_obj(inst_key, fb_state)
            if ftype == "TON":
                if attr.upper() == "Q":
                    return obj.q
                if attr.upper() == "ET":
                    return obj.et
                raise ParseError(f"unknown TON output .{attr}")
            # user FB: read the output variable from the instance scope
            varspace = obj["__vars__"]
            if attr not in varspace:
                raise ParseError(f"FB {inst!r} has no output .{attr}")
            return varspace[attr]
        if kind == "not":
            return not self._truthy(self._eval(node[1], prefix, locals_,
                                               fb_state))
        if kind in ("or", "and", "xor"):
            a = self._eval(node[1], prefix, locals_, fb_state)
            b = self._eval(node[2], prefix, locals_, fb_state)
            if isinstance(a, bool) and isinstance(b, bool):
                # BOOL operands: logical operators (IEC 61131-3)
                if kind == "or":
                    return a or b
                if kind == "and":
                    return a and b
                return a != b
            # INT operands: bitwise operators (IEC 61131-3)
            ai, bi = int(a), int(b)
            if kind == "or":
                return ai | bi
            if kind == "and":
                return ai & bi
            return ai ^ bi
        if kind == "cmp":
            op = node[1]
            a = self._eval(node[2], prefix, locals_, fb_state)
            b = self._eval(node[3], prefix, locals_, fb_state)
            return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b,
                    "<=": a <= b, ">=": a >= b}[op]
        if kind == "bin":
            op = node[1]
            a = self._eval(node[2], prefix, locals_, fb_state)
            b = self._eval(node[3], prefix, locals_, fb_state)
            return a + b if op == "+" else a - b if op == "-" \
                else a * b if op == "*" else a / b
        if kind == "neg":
            return -self._eval(node[1], prefix, locals_, fb_state)
        raise ParseError(f"unknown expression node {kind}")


def load_st(src: str, dt: float) -> Interpreter:
    """Parse + instantiate an ST source string."""
    return Interpreter(parse_st(src), dt)
