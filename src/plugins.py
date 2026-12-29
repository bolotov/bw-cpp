import ast
import functools
from typing import Any
from collections.abc import Callable

from bw.base_types import DispatchTable


class CppTranspilerPlugins(ast.NodeVisitor):
    _usings: set[str]
    _headers: set[str]
    _aliases: dict[str, str]

    @staticmethod
    def _translate_file(file: str):
        FILE_MAP: dict[object, str] = {
            "sys.stdout": "std::cout",
            "sys.stdin": "std::cin",
            "sys.stderr": "std::cerr",
        }
        return FILE_MAP.get(file, file)

    @staticmethod
    def visit_textio_read(node: ast.AST, vargs: list[str]) -> str | None:
        # TODO: complete implementation would need to handle misc. cases,
        #  and would likely need to use a different approach
        #  (e.g. using std::getline for reading into a string,
        #  and using std::istream::read for reading into a buffer with a specified size).
        return None

    def visit_textio_write(self, node: ast.AST, vargs: list[str]) -> str:
        self._usings.add("<iostream>")
        return f"{CppTranspilerPlugins._translate_file()} << {vargs[0]}"

    def visit_textio_flush(self, node: ast.AST, vargs: list[str]):
        self._usings.add("<iostream>")
        return f"{CppTranspilerPlugins._translate_file()}.flush()"

    def visit_range(self, node: ast.AST, vargs: list[str]) -> str:
        self._usings.add("<cppitertools/range.hpp>")
        args = ", ".join(vargs)
        return f"iter::range({args})"

    def visit_print(self, node: ast.AST, vargs: list[str]) -> str:
        self._usings.add("<iostream>")
        buf: list[str] = []
        for i, n in enumerate(getattr(node, "args")):
            if isinstance(n, (ast.List, ast.Tuple)):
                v_elts = [self.visit(el) for el in n.elts]
                buf.append("std::cout << " + " << ".join(v_elts) + ";")
            else:
                buf.append(f"std::cout << {vargs[i]};")
            buf.append('std::cout << " ";')
        buf.pop()
        return "\n".join(buf) + "\nstd::cout << std::endl;"

    def visit_min_max(
        self, node: ast.AST, vargs: list[str], is_max: bool
    ) -> str:
        min_max = "max" if is_max else "min"
        self._usings.add("<algorithm>")
        if hasattr(getattr(node, "args")[0], "container_type"):
            return f"*std::{min_max}_element({vargs[0]}.begin(), {vargs[0]}.end());"
        else:
            # C++ can't deal with max(1, size_t), but size_t support here has been
            # removed as size_t support here causes other problems
            all_vargs = ", ".join(vargs)
            return f"std::{min_max}({all_vargs})"

    def visit_random(self, node: ast.AST, vargs: list[str]) -> str:
        self._usings.add("<cstdlib>")
        return "(static_cast<float>(rand()) / static_cast<float>(RAND_MAX))"

    @staticmethod
    def visit_cast(node: ast.AST, vargs: list[str], cast_to: str) -> str:
        if not vargs:
            if cast_to == "int":
                return "0"
            if cast_to == "float":
                return "0.0"
            if cast_to == "char":
                return "'\0'"
        return f"static_cast<{cast_to}>({vargs[0]})"

    @staticmethod
    def visit_floor(node: ast.AST, vargs: list[str]) -> str:
        return f"static_cast<int>(floor({vargs[0]}))"

    def emit_argv(self, node: ast.AST, value: str, attr: str) -> str:
        self._usings.add("<string>")
        self._usings.add("<vector>")
        return "std::vector<std::string>(argv, argv + argc)"


# small one-liners are inlined here as lambdas
SMALL_DISPATCH_MAP: DispatchTable = {
    "int": functools.partial(CppTranspilerPlugins.visit_cast, cast_to="int"),
    "chr": functools.partial(CppTranspilerPlugins.visit_cast, cast_to="char"),
    "str": lambda n, vargs: f"std::to_string({vargs[0]})" if vargs else '""',
    "bool": lambda n, vargs: (
        f"static_cast<bool>({vargs[0]})" if vargs else "false"
    ),
    "len": lambda n, vargs: f"static_cast<int>({vargs[0]}.size())",
    "float": functools.partial(
        CppTranspilerPlugins.visit_cast, cast_to="float"
    ),
    "floor": CppTranspilerPlugins.visit_floor,
}

SMALL_USINGS_MAP = {
    "floor": "<math.h>",
}

DISPATCH_MAP: DispatchTable = {
    "max": functools.partial(CppTranspilerPlugins.visit_min_max, is_max=True),
    "min": functools.partial(CppTranspilerPlugins.visit_min_max, is_max=False),
    "range": CppTranspilerPlugins.visit_range,
    "xrange": CppTranspilerPlugins.visit_range,
    "print": CppTranspilerPlugins.visit_print,
}

MODULE_DISPATCH_TABLE = {
    "time": "<chrono>",
    "random": "<cstdlib>",
}

DECORATOR_DISPATCH_TABLE: dict[str, str] = {}
CLASS_DISPATCH_TABLE: dict[Any, Callable[..., Any]] = {}


ATTR_DISPATCH_TABLE: DispatchTable = {
    "sys.argv": CppTranspilerPlugins.emit_argv,
}

CONSTANTS_MAP = {
    True: "true",
    False: "false",
}

FuncType = Callable[..., Any] | str

FUNC_DISPATCH_TABLE: dict[FuncType, tuple[Callable[..., str | None], bool]] = {
    "io.TextIOWrapper.read": (CppTranspilerPlugins.visit_textio_read, True),
    "io.TextIOWrapper.write": (CppTranspilerPlugins.visit_textio_write, True),
    "io.TextIOWrapper.flush": (CppTranspilerPlugins.visit_textio_flush, True),
    "math.asin": (lambda self, node, vargs: f"std::asin({vargs[0]})", False),
    "math.acos": (lambda self, node, vargs: f"std::acos({vargs[0]})", False),
    "math.cos": (lambda self, node, vargs: f"std::cos({vargs[0]})", False),
    "math.atan": (lambda self, node, vargs: f"std::atan({vargs[0]})", False),
    "math.pow": (
        lambda self, node, vargs: f"std::pow({vargs[0]}, {vargs[1]})",
        False,
    ),
    "random.random": (CppTranspilerPlugins.visit_random, False),
    "random.seed": (
        lambda self, node, vargs: f"srand(static_cast<int>({vargs[0]}))",
        False,
    ),
    "os.unlink": (
        lambda self, node, vargs: f"std::fs::remove_file({vargs[0]})",
        True,
    ),
    "sys.exit": (lambda self, node, vargs: f"exit({vargs[0]})", True),
}
