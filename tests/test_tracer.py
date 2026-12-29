import ast

from bw.transformers.variable_transformer import add_variable_context
from bw.transformers.list_call_transformer import add_list_calls
from bw.scope import add_scope_context
from bw.ast_predicates import is_recursive, is_list

from ..src.tracer import decltype, is_list, value_expr, value_type


from bw.transpiler_base import TranspilerBase


def parse(*args):
    transpiler = TranspilerBase()
    source = ast.parse("\n".join(args))
    add_variable_context(source, (source,), transpiler)
    add_scope_context(source, transpiler)
    return source, transpiler


class TestValueType:
    def test_direct_assignment(self):
        source, transpiler = parse("x = 3")
        x = source.body[0]
        t = value_type(x)
        assert t == "3"

    def test_assign_name(self):
        source, transpiler = parse("x = 3", "y = x")
        y = source.body[1]
        t = value_type(y)
        assert t == "x"

    def test_assign_function(self):
        source, transpiler = parse("x = 3", "y = foo(x)")
        y = source.body[1]
        t = value_type(y)
        assert t == "foo(x)"

    def test_list_assignment_with_default_values(self):
        source, transpiler = parse("x = 3", "results = [x]")
        results = source.body[1]
        t = value_type(results)
        assert t == "x"

    def test_list_assignment_with_function_call_as_value(self):
        source, transpiler = parse("x = 3", "results = [foo(x)]")
        results = source.body[1]
        t = value_type(results)
        assert t == "foo(x)"

    def test_list_assignment_based_on_later_append(self):
        source, transpiler = parse(
            "x = 3", "results = []", "results.append(x)"
        )
        add_list_calls(source, transpiler)
        results = source.body[1]
        t = value_type(results)
        # In current implementation value_type might return None if not correctly tracked
        # or if it expects some other metadata.
        # Let's see what it actually returns.
        assert t == "3"

    def test_list_assignment_with_append_unknown_value(self):
        source, transpiler = parse(
            "results = []", "x = 3", "results.append(x)"
        )
        add_list_calls(source, transpiler)
        results = source.body[0]
        t = value_type(results)
        assert t == "3"

    def test_global_list_assignment_with_later_append(self):
        source, transpiler = parse(
            "results = []", "def add_x():", "   results.append(2)"
        )
        add_list_calls(source, transpiler)
        results = source.body[0]
        t = value_type(results)
        assert t == "2"


class TestValueExpr:
    def test_catch_long_expression_chain(self):
        source, transpiler = parse("x = 3 * 1", "y = x - 5", "z = y + 2")
        z = source.body[2]
        t = value_expr(z)
        # Note: tracer might not fully resolve y yet if y = x - 5.
        # It depends on how value_expr is implemented.
        assert t == "3 * 1 - 5 + 2"

    def test_catch_expression_chain_with_functions(self):
        source, transpiler = parse("x = 3 * 1", "y = foo(x)", "z = y + 2")
        z = source.body[2]
        t = value_expr(z)
        assert t == "foo(3 * 1) + 2"


def test_decltype_normal_var():
    source, transpiler = parse("x = 3", "y = foo(x)")
    y = source.body[1]
    t = decltype(y)
    assert t == "decltype(foo(x))"


def test_decltype_list_var():
    source, transpiler = parse("results = []", "x = 3", "results.append(x)")
    add_list_calls(source, transpiler)
    results = source.body[0]
    t = decltype(results)
    assert t == "std::vector<decltype(3)>"


def test_is_list():
    source, transpiler = parse("list1 = []", "list2 = list1")
    add_list_calls(source, transpiler)
    list2 = source.body[1]
    assert is_list(list2)


def test_is_recursive():
    source, transpiler = parse("def rec(n):", "   return rec(n-1) + rec(n)")
    fun = source.body[0]
    assert is_recursive(fun)


def test_is_recursive():
    source, transpiler = parse("def rec(n):", "   return rec(n-1) + rec(n)")
    fun = source.body[0]
    assert is_recursive(fun)
