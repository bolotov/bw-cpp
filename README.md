# C++ Target Backend (`targets/cpp/`)

Transpiles Python AST to modern C++ (C++17 / C++20).

## Entry-Point & Script Strategy
- **Pattern B (Explicit Entry)**: Script targets emitted with `int main()`.
- Executable top-level logic is wrapped inside `int main(int argc, char** argv)`.

## LanguageTraits Configuration
- `static_separator`: `"::"`
- `self_separator`: `"->"`
- `import_separator`: `"::"`
- `list_methods`: `{"append": "push_back"}`

## Build & Tooling
- Compiler: `g++` / `clang++` (C++17+)
- Formatter: `clang-format`
- Linter: `clang-tidy`
