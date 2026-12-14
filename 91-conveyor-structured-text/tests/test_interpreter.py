"""Unit tests for the ST lexer, parser and runtime."""

import pytest

from st_runtime import ParseError, TON, load_st, parse_st, tokenize
from st_runtime.interpreter import _parse_time_literal

MINI = """
FUNCTION_BLOCK Blink
  VAR_INPUT en : BOOL; pt : TIME; END_VAR
  VAR_OUTPUT q : BOOL; END_VAR
  VAR t : TON; END_VAR
  t(IN := en, PT := pt);
  q := t.Q;
END_FUNCTION_BLOCK

PROGRAM Mini
  VAR_INPUT a : BOOL; n : INT; END_VAR
  VAR_OUTPUT y : BOOL; m : INT; END_VAR
  VAR b : Blink; lamp : BOOL; END_VAR
  b(en := a, pt := T#100MS);
  y := b.q OR (NOT a);
  IF n > 2 THEN
    m := n * 2 + 1;
  ELSIF n = 2 THEN
    m := 10;
  ELSE
    m := 0;
  END_IF;
  lamp := a;
END_PROGRAM
"""


def test_tokenize_time_and_comments():
    toks = tokenize("x := T#2.5S; (* c *) // line\ny := T#100MS;")
    times = [v for k, v, _l in toks if k == "time"]
    assert times == ["T#2.5S", "T#100MS"]
    assert not any(k == "comment" for k, _v, _l in toks)


def test_time_literal_units():
    assert _parse_time_literal("T#100MS") == pytest.approx(0.1)
    assert _parse_time_literal("T#2.5S") == pytest.approx(2.5)
    assert _parse_time_literal("T#1M") == pytest.approx(60.0)
    assert _parse_time_literal("T#1H") == pytest.approx(3600.0)
    with pytest.raises(ParseError):
        _parse_time_literal("T#10X")


def test_parse_units_and_vars():
    units = parse_st(MINI)
    assert [u.name for u in units] == ["Blink", "Mini"]
    prog = units[1]
    dirs = {(v.name, v.direction) for v in prog.vars}
    assert ("a", "input") in dirs and ("y", "output") in dirs
    assert ("lamp", "internal") in dirs
    assert [f.fb_type for f in prog.fbs] == ["Blink"]


def test_parse_expression_precedence():
    (unit,) = parse_st(
        "PROGRAM P VAR x : INT; END_VAR x := 1 + 2 * 3 - 4; END_PROGRAM")
    stmt = unit.body[0]
    # ((1 + (2*3)) - 4)
    assert stmt.expr == ("bin", "-", ("bin", "+", ("num", 1),
                                       ("bin", "*", ("num", 2),
                                        ("num", 3))),
                         ("num", 4))


def test_parse_errors_have_line_numbers():
    # an unknown type name parses as a user-FB instance and is rejected
    # at instantiation with the type named
    with pytest.raises(ParseError, match="undefined FB type 'WAT'"):
        load_st("PROGRAM P\nVAR x : WAT; END_VAR\nEND_PROGRAM", dt=0.001)
    with pytest.raises(ParseError, match="line 1"):
        parse_st("PROGRAM P VAR x : INT END_VAR END_PROGRAM")  # missing ;
    with pytest.raises(ParseError, match="line"):
        parse_st("x := 1 @ 2;")          # illegal character
    with pytest.raises(ParseError, match="empty"):
        parse_st("")                     # empty source
    with pytest.raises(ParseError, match="no PROGRAM"):
        load_st("FUNCTION_BLOCK F END_FUNCTION_BLOCK", dt=0.001)


def test_and_or_xor_are_bitwise_on_ints_logical_on_bools():
    src = ("PROGRAM P VAR a : INT; b : BOOL; y1 : INT; y2 : BOOL; END_VAR "
           "y1 := (7 AND 8) + (7 AND 1); "
           "y2 := TRUE OR FALSE; "
           "END_PROGRAM")
    it = load_st(src, dt=0.001)
    it.run_cycle()
    assert it.get_variable("y1") == 1          # (7&8)=0 + (7&1)=1
    assert it.get_variable("y2") is True


def test_ton_semantics():
    ton = TON()
    for _ in range(99):
        ton.call({"IN": True, "PT": 0.1}, 0.001)
        assert ton.q is False
    ton.call({"IN": True, "PT": 0.1}, 0.001)
    assert ton.q is True
    assert ton.et == pytest.approx(0.1)      # clamped at PT
    ton.call({"IN": False, "PT": 0.1}, 0.001)
    assert ton.q is False and ton.et == 0.0


def test_interpreter_runs_mini():
    it = load_st(MINI, dt=0.001)
    it.set_variable("a", True)
    it.set_variable("n", 5)
    for _ in range(200):
        it.run_cycle()
    assert it.get_variable("y") is True      # b.q after 100 ms
    assert it.get_variable("m") == 11        # 5*2+1
    assert it.get_variable("lamp") is True


def test_elsif_else_branches():
    it = load_st(MINI, dt=0.001)
    it.set_variable("a", False)
    it.set_variable("n", 2)
    it.run_cycle()
    assert it.get_variable("m") == 10
    it.set_variable("n", 0)
    it.run_cycle()
    assert it.get_variable("m") == 0
    assert it.get_variable("y") is True       # y = b.q OR (NOT a)


def test_set_variable_type_coercion_and_unknown():
    it = load_st(MINI, dt=0.001)
    it.set_variable("n", 7.9)
    assert it.get_variable("n") == 7 and isinstance(it.get_variable("n"), int)
    it.set_variable("a", 1)
    assert it.get_variable("a") is True
    with pytest.raises(KeyError):
        it.set_variable("nope", 1)


def test_assignment_to_undeclared_rejected():
    with pytest.raises(ParseError, match="undeclared"):
        load_st("PROGRAM P VAR x : INT; END_VAR y := 1; END_PROGRAM",
                dt=0.001).run_cycle()


def test_unknown_fb_type_rejected():
    with pytest.raises(ParseError, match="undefined FB type"):
        load_st("PROGRAM P VAR b : Nope; END_VAR END_PROGRAM", dt=0.001)


def test_call_to_unknown_instance_rejected():
    src = ("PROGRAM P VAR t : TON; END_VAR ghost(IN := TRUE, PT := T#1MS); "
           "END_PROGRAM")
    with pytest.raises(ParseError, match="unknown FB instance"):
        load_st(src, dt=0.001).run_cycle()


def test_fb_output_access():
    it = load_st(MINI, dt=0.001)
    it.set_variable("a", True)
    for _ in range(150):
        it.run_cycle()
    b = it.fb_instances["b"]
    assert b["__vars__"]["q"] is True
