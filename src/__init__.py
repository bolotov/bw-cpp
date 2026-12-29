"""C++ target language backend for bw.

Defines the `settings()` function that returns a configured LanguageSettings
object used for transpiling Python code to C++.
"""

import functools
import os
import pathlib
import sys
from typing import Mapping

from bw.rewriters import (
    DocStringToCommentRewriter,
    FStringJoinRewriter,
    ComprehensionRewriter, GeneratorRewriter,
    IgnoredAssignRewriter,
    InferredAnnAssignRewriter,
    LoopElseRewriter,
    PrintBoolRewriter,
    PythonMainRewriter,
    StrStrRewriter,
    UnpackScopeRewriter,
    WithToBlockTransformer,
)
from bw.config import Config
from bw.language import LanguageSettings
from bw.utilities.find_executable import find_executable
from .transpiler import CppTranspiler, CppListComparisonRewriter


# Constants for Conan include detection
USER_HOME: str = os.path.expanduser("~")
CONAN_ROOTS = (f"{USER_HOME}/.conan/", f"{USER_HOME}/.conan2/")
REQUIRED_INCLUDE_FILES = (
    "catch2/catch_test_macros.hpp",
    "cppitertools/range.hpp",
)


@functools.lru_cache(maxsize=1)
def _conan_include_dirs() -> tuple[str, ...]:
    """Search Conan cache for known includes and extract their parent dirs."""
    include_dirs = []
    for hpp_filename in REQUIRED_INCLUDE_FILES:
        for root in CONAN_ROOTS:
            for path in pathlib.Path(root).rglob(hpp_filename):
                include_dirs.append(str(path.parent.parent))
    return tuple(include_dirs)


def _conan_include_args() -> tuple[str, ...]:
    """Convert Conan include dirs into -I flags for compiler."""
    return tuple(
        arg for directory in _conan_include_dirs() for arg in ("-I", directory)
    )


def settings(
    config: Config | None = None, env: Mapping[str, str] = os.environ
) -> LanguageSettings:
    """
    Configure C++ backend with formatter, rewriters, linter, etc.

    Args:
        config: Program configuration with transpilation settings.
        If None, uses defaults.
        env: Environment mapping for $CXX, $CLANG_FORMAT_STYLE, $CXXFLAGS

    Returns:
        LanguageSettings configured for C++ code generation.
    """

    # MARK: Selecting compiler
    cxx = env.get("CXX")
    default_cxx = ("clang++", "g++-11", "g++")
    if cxx and not find_executable(cxx):
        print(f"Warning: CXX={cxx} not found")
        cxx = None
    if not cxx:
        for exe in default_cxx:
            if find_executable(exe):
                cxx = exe
                break
        else:
            cxx = default_cxx[0]

    # MARK: Constructing C++ compiler flags
    cxx_flags: tuple[str, ...] = tuple(
        env.get("CXXFLAGS", "-std=c++17 -Wall -Werror").split()
    )
    cxx_flags = _conan_include_args() + cxx_flags
    if cxx.startswith("clang++") and sys.platform != "win32":
        cxx_flags += ("-stdlib=libc++",)

    # MARK: Construct formatter
    clang_style = env.get("CLANG_FORMAT_STYLE")

    clang_format_cmd: tuple[str, ...] = ("clang-format", "-i")

    if clang_style:
        clang_format_cmd += (f"-style={clang_style}",)

    # Extract config fields with defaults
    extension = config.extension if config else False
    no_prologue = config.no_prologue if config else False

    # Build transpiler first to access its properties
    transpiler = CppTranspiler(extension, no_prologue)

    # -------------------------------------------------------------------------
    # 🏗️ REWRITERS (Declarative Pipeline)
    # -------------------------------------------------------------------------

    # 1. Standard structural rewriters (pre-inference)
    rewriters = (
        PythonMainRewriter(transpiler),
        ComprehensionRewriter(transpiler), GeneratorRewriter(transpiler),
        FStringJoinRewriter(transpiler),
        DocStringToCommentRewriter(transpiler),
        WithToBlockTransformer(transpiler),
        IgnoredAssignRewriter(transpiler, unpack=True),
        # Language-specific C++ rewriters
        CppListComparisonRewriter(),
    )

    # 2. Finalization rewriters (post-inference)
    post_rewriters = (
        PrintBoolRewriter(transpiler),
        # C++ supports a.find(b) != string.npos
        StrStrRewriter(
            transpiler, format_string="{right}.find({left}) != std::string::npos"
        ),
        UnpackScopeRewriter(transpiler),
        LoopElseRewriter(transpiler),
        InferredAnnAssignRewriter(transpiler),
    )

    return LanguageSettings(
        transpiler=transpiler,
        ext=".cpp",
        display_name="C++",
        lang_id="cpp",  # ensures consistent key in registry
        formatter=clang_format_cmd,
        rewriters=rewriters,
        transformers=(),  # C++ uses generic type inference from bw.inference
        post_rewriters=post_rewriters,
        linter=(cxx,) + cxx_flags,
        project_subdir="src",
        indent="    ",  # default to 4 spaces
    )
