import ast


from bw.clike import CommonTranspiler
from .keywords import KEYWORDS
from .type_maps import TYPE_MAP


class CppTranspilerBase(CommonTranspiler):
    CONTAINER_TYPE_MAP = {
        "List": "std::vector",
        "Dict": "std::map",
        "Set": "std::set",
        "Optional": "std::optional",
    }

    def __init__(self):
        super().__init__()
        self._type_map = TYPE_MAP
        self._container_type_map = self.CONTAINER_TYPE_MAP

    @staticmethod
    def _check_keyword(name: str | None) -> tuple[str | None, bool]:
        if name in KEYWORDS and name is not None:
            return name + "_", True
        return name, False

    def visit_Name(self, node: ast.Name) -> str:
        node_id, changed = self._check_keyword(node.id)
        if changed:
            if node_id is None:
                raise ValueError("Expected node_id to be a string, got None")
            return node_id
        return super().visit_Name(node)

    def visit_BinOp(self, node: ast.BinOp) -> str:
        if isinstance(node.op, ast.Pow):
            self._usings.add("<cmath>")
            left = self.visit(node.left)
            right = self.visit(node.right)
            return f"std::pow({left}, {right})"
        left = self.visit(node.left)
        if not isinstance(node.left, ast.Name) and not isinstance(
            node.left, ast.Constant
        ):
            left = f"({left})"
        right = self.visit(node.right)
        if not isinstance(node.right, ast.Name) and not isinstance(
            node.right, ast.Constant
        ):
            right = f"({right})"
        return " ".join([left, self.visit(node.op), right])

    def visit_In_comparison(self, node: ast.Compare) -> str:
        self._usings.add("<algorithm>")

        left_node = node.left
        comparators = node.comparators

        left_str = self.visit(left_node)
        right = comparators[0]
        right_str = self.visit(right)

        # 3. Handle Dictionary vs Sequence
        _ = self.generic_typename_from_annotation(right)
        if hasattr(right, "generic_container_type"):
            container_type, _ = right.generic_container_type
            if container_type == "Dict":
                return f"({right_str}.find({left_str}) != {right_str}.end())"

        return (
            f"(std::find({right_str}.begin(), "
            f"{right_str}.end(), "
            f"{left_str}) "
            f"!= {right_str}.end())"
        )
