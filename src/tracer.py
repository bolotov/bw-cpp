# Trace object types that are inserted into Python list.
import ast

from bw.ast_utils import get_id
from bw.ast_predicates import is_list
from bw.visitors.value_expression import ValueExpressionVisitor
from bw.visitors.value_type_visitor import ValueTypeVisitor


def decltype(node: ast.AST) -> str:
    """Create C++ decltype statement"""
    if is_list(node):
        return f"std::vector<decltype({value_type(node)})>"
    else:
        return f"decltype({value_type(node)})"


def value_expr(node: ast.AST) -> str:
    """
    Follow all assignments down the rabbit hole in order to find
    the value expression of a name.
    The boundary is set to the current scope.
    """
    return Py14ValueExpressionVisitor().visit(node)


def value_type(node: ast.AST | None = None) -> str:
    """
    Guess the value type of a node based on the manipulations or assignments
    in the current scope.
    Special case: If node is a container like a list the value type inside the
    list is returned not the list type itself.
    """
    return Py14ValueTypeVisitor().visit(
        node if node else ast.Constant(value=None)
    )


class Py14ValueExpressionVisitor(ValueExpressionVisitor):
    def visit_Name(self, node: ast.Name) -> str:
        """Resolve a name into a C++ value expression.

        Attempts to infer the origin of the variable via scope analysis.
        Falls back to the identifier if resolution fails.

        Args:
            node: The ast.Name node.

        Returns:
            A C++ expression representing the value.
        """
        name = get_id(node)
        if not name:
            return ""

        node_meta = self.meta(node)
        scopes = node_meta.scopes
        finder = getattr(scopes, "find", None)

        if not callable(finder):
            return name

        var = finder(name)
        if var is None:
            return name

        assigned = self.meta(var).assigned_from
        if assigned is None:
            return name

        # --- specialized cases ---

        if isinstance(assigned, ast.For):
            iter_expr = self.safe_visit(assigned.iter, "for-iter")
            return (
                f"std::declval<typename decltype({iter_expr})::value_type>()"
            )

        if isinstance(assigned, ast.FunctionDef):
            var_id = get_id(var)
            return f"decltype({var_id}())" if var_id else name

        # --- generic fallback ---

        value_node = getattr(assigned, "value", assigned)
        return self.safe_visit(value_node, "assigned-value")


class Py14ValueTypeVisitor(ValueTypeVisitor):
    def visit_Constant(self, node: ast.Constant) -> str:
        from .transpiler import CppTranspiler

        return CppTranspiler().visit(node)
