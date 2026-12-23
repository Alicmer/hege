"""Python quality checks based on the standard library AST."""

from __future__ import annotations

import ast
import builtins
import difflib
import importlib.util
import sys
from pathlib import Path

from hege.checks.common import scan_common
from hege.discover import is_test_file
from hege.models import Finding

BUILTINS = set(dir(builtins)) | {
    "__name__",
    "__file__",
    "__doc__",
    "__package__",
    "__spec__",
    "__loader__",
    "__builtins__",
    "__annotations__",
    "__dict__",
    "__class__",
}

IO_CALLS = {
    "open",
    "loads",
    "load",
    "read_text",
    "read_bytes",
    "urlopen",
}

INSECURE_ATTRS = {
    ("pickle", "loads"): ("insecure-pickle", "error", "pickle.loads can execute code from untrusted data."),
    ("pickle", "load"): ("insecure-pickle", "error", "pickle.load can execute code from untrusted data."),
    ("yaml", "load"): ("insecure-yaml", "error", "yaml.load without a safe loader can execute code."),
    ("ssl", "_create_unverified_context"): (
        "insecure-tls",
        "error",
        "TLS verification is disabled.",
    ),
    ("hashlib", "md5"): ("weak-hash", "warning", "MD5 is not suitable for security-sensitive hashing."),
}

SAFE_YAML_LOADERS = {"SafeLoader", "CSafeLoader", "BaseLoader"}


class Scope:
    def __init__(self, parent: Scope | None = None, kind: str = "module") -> None:
        self.parent = parent
        self.kind = kind
        self.defined: set[str] = set()
        self.globals: set[str] = set()
        self.nonlocals: set[str] = set()

    def resolve(self, name: str) -> bool:
        if name in self.defined and name not in self.globals:
            return True
        if name in self.globals:
            module = self
            while module.parent is not None:
                module = module.parent
            return name in module.defined or name in BUILTINS
        if self.parent is not None:
            return self.parent.resolve(name)
        return name in BUILTINS


def _display(path: Path, root: Path | None) -> str:
    if root is None:
        return str(path)
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _finding(
    path: str,
    node: ast.AST | None,
    rule_id: str,
    severity: str,
    message: str,
    category: str,
    line: int | None = None,
) -> Finding:
    lineno = line if line is not None else getattr(node, "lineno", 1) or 1
    column = getattr(node, "col_offset", 0) + 1 if node is not None else 1
    return Finding(
        rule_id=rule_id,
        severity=severity,
        path=path,
        line=lineno,
        message=message,
        category=category,
        column=column,
    )


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _call_name(node.value)
        if base:
            return f"{base}.{node.attr}"
        return node.attr
    return None


def _is_docstring(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _handler_swallows(handler: ast.ExceptHandler) -> bool:
    body = [stmt for stmt in handler.body if not _is_docstring(stmt)]
    if not body:
        return True
    if len(body) == 1 and isinstance(body[0], (ast.Pass, ast.Continue, ast.Break)):
        return True
    if len(body) == 1 and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        return True
    return False


_NESTED_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def _walk_local(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _NESTED_SCOPES) and child is not node:
            continue
        yield from _walk_local(child)


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in _walk_local(node):
        if child is node:
            continue
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.Assert)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
        elif isinstance(child, ast.IfExp):
            score += 1
    return score


def _max_depth(node: ast.AST, depth: int = 0) -> int:
    nested_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.Match)
    current = depth + 1 if isinstance(node, nested_types) else depth
    deepest = current
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _NESTED_SCOPES):
            continue
        # elif is stored as a nested If in orelse; it is not a deeper block.
        if isinstance(node, ast.If) and child in node.orelse and isinstance(child, ast.If):
            deepest = max(deepest, _max_depth(child, depth))
            continue
        deepest = max(deepest, _max_depth(child, current))
    return deepest


class BindingCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.imported: dict[str, str] = {}
        self.star_import = False

    def collect_module(self, tree: ast.Module) -> Scope:
        scope = Scope(kind="module")
        self._collect_block(tree.body, scope, module_level=True)
        return scope

    def _collect_block(self, body: list[ast.stmt], scope: Scope, module_level: bool = False) -> None:
        for stmt in body:
            self._collect_stmt(stmt, scope, module_level)

    def _collect_stmt(self, stmt: ast.stmt, scope: Scope, module_level: bool) -> None:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname:
                    bound = alias.asname
                    origin = alias.name
                else:
                    bound = alias.name.split(".")[0]
                    origin = bound
                scope.defined.add(bound)
                self.imported[bound] = origin
        elif isinstance(stmt, ast.ImportFrom):
            module = stmt.module or ""
            for alias in stmt.names:
                if alias.name == "*":
                    self.star_import = True
                    continue
                bound = alias.asname or alias.name
                scope.defined.add(bound)
                self.imported[bound] = f"{module}.{alias.name}" if module else alias.name
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope.defined.add(stmt.name)
        elif isinstance(stmt, ast.ClassDef):
            scope.defined.add(stmt.name)
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                self._collect_target(target, scope)
        elif isinstance(stmt, ast.AnnAssign):
            self._collect_target(stmt.target, scope)
        elif isinstance(stmt, ast.AugAssign):
            self._collect_target(stmt.target, scope)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            self._collect_target(stmt.target, scope)
            self._collect_block(stmt.body, scope)
            self._collect_block(stmt.orelse, scope)
        elif isinstance(stmt, ast.While):
            self._collect_block(stmt.body, scope)
            self._collect_block(stmt.orelse, scope)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                if item.optional_vars is not None:
                    self._collect_target(item.optional_vars, scope)
            self._collect_block(stmt.body, scope)
        elif isinstance(stmt, ast.Try):
            self._collect_block(stmt.body, scope)
            for handler in stmt.handlers:
                if handler.name:
                    scope.defined.add(handler.name)
                self._collect_block(handler.body, scope)
            self._collect_block(stmt.orelse, scope)
            self._collect_block(stmt.finalbody, scope)
        elif isinstance(stmt, ast.If):
            self._collect_block(stmt.body, scope)
            self._collect_block(stmt.orelse, scope)
        elif isinstance(stmt, ast.Match):
            for case in stmt.cases:
                self._collect_pattern(case.pattern, scope)
                self._collect_block(case.body, scope)
        elif isinstance(stmt, (ast.Global,)):
            scope.globals.update(stmt.names)
            scope.defined.update(stmt.names)
        elif isinstance(stmt, ast.Nonlocal):
            scope.nonlocals.update(stmt.names)
            scope.defined.update(stmt.names)
        elif isinstance(stmt, ast.Delete):
            for target in stmt.targets:
                self._collect_target(target, scope)

    def _collect_target(self, target: ast.AST, scope: Scope) -> None:
        if isinstance(target, ast.Name):
            scope.defined.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._collect_target(elt, scope)
        elif isinstance(target, ast.Starred):
            self._collect_target(target.value, scope)

    def _collect_pattern(self, pattern: ast.pattern, scope: Scope) -> None:
        for child in ast.walk(pattern):
            if isinstance(child, ast.MatchAs) and child.name:
                scope.defined.add(child.name)
            elif isinstance(child, ast.MatchStar) and child.name:
                scope.defined.add(child.name)
            elif isinstance(child, ast.MatchMapping) and child.rest:
                scope.defined.add(child.rest)


def _function_scope(node: ast.FunctionDef | ast.AsyncFunctionDef, parent: Scope) -> Scope:
    scope = Scope(parent=parent, kind="function")
    args = node.args
    for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
        scope.defined.add(arg.arg)
    if args.vararg:
        scope.defined.add(args.vararg.arg)
    if args.kwarg:
        scope.defined.add(args.kwarg.arg)
    collector = BindingCollector()
    collector._collect_block(node.body, scope)
    scope.globals = collector_globals(node)
    return scope


def _bind_target(target: ast.AST, scope: Scope) -> None:
    if isinstance(target, ast.Name):
        scope.defined.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            _bind_target(elt, scope)
    elif isinstance(target, ast.Starred):
        _bind_target(target.value, scope)


def _exported_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == "__all__" for target in stmt.targets):
            continue
        if isinstance(stmt.value, (ast.List, ast.Tuple)):
            for elt in stmt.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    names.add(elt.value)
    return names


def collector_globals(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Global):
            names.update(child.names)
    return names


def _used_names(tree: ast.AST) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            used.add(node.value.id)
    return used


def _in_try(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, ast.Try):
            return True
        current = parents.get(current)
    return False


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    mapping: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            mapping[child] = parent
    return mapping


def _stdlib_attr_missing(module_name: str, attr_chain: list[str]) -> str | None:
    root = module_name.split(".")[0]
    if root not in sys.stdlib_module_names:
        return None
    try:
        module = __import__(module_name, fromlist=["*"])
    except Exception:
        return None
    # __import__("os.path") returns os unless fromlist is set; fromlist=["*"] returns the leaf.
    current: object = module
    walked = module_name
    for attr in attr_chain:
        if not hasattr(current, attr):
            return walked
        current = getattr(current, attr)
        walked = f"{walked}.{attr}"
        if not hasattr(current, "__dict__") and not hasattr(current, attr if attr_chain else ""):
            # Continue walking as long as hasattr succeeded.
            pass
    return None


def _suggest(name: str, options: list[str]) -> str:
    matches = difflib.get_close_matches(name, options, n=1, cutoff=0.7)
    if matches:
        return f" Did you mean {matches[0]}?"
    return ""


def check_python(path: Path, root: Path | None = None) -> list[Finding]:
    display = _display(path, root)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [
            Finding(
                rule_id="decode-error",
                severity="error",
                path=display,
                line=1,
                message="File is not valid UTF-8 text.",
                category="syntax",
            )
        ]

    findings = scan_common(path, text, display)
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        findings.append(
            Finding(
                rule_id="syntax-error",
                severity="critical",
                path=display,
                line=exc.lineno or 1,
                message=f"Python syntax error: {exc.msg}",
                category="syntax",
                column=exc.offset or 1,
            )
        )
        return findings

    try:
        compile(text, str(path), "exec")
    except SyntaxError as exc:
        findings.append(
            Finding(
                rule_id="syntax-error",
                severity="critical",
                path=display,
                line=exc.lineno or 1,
                message=f"Python compile error: {exc.msg}",
                category="syntax",
            )
        )
        return findings

    collector = BindingCollector()
    module_scope = collector.collect_module(tree)
    used = _used_names(tree) | _exported_names(tree)
    test_file = is_test_file(path)
    parents = _parents(tree)

    if collector.star_import:
        findings.append(
            _finding(
                display,
                tree,
                "wildcard-import",
                "warning",
                "Wildcard import hides names and makes invented APIs harder to see.",
                "maintainability",
                line=1,
            )
        )

    for bound, origin in collector.imported.items():
        if bound not in used and not origin.startswith("__future__"):
            # Find the import line.
            line = 1
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        name = alias.asname or alias.name.split(".")[0]
                        if name == bound:
                            line = node.lineno
            findings.append(
                Finding(
                    rule_id="unused-import",
                    severity="warning",
                    path=display,
                    line=line,
                    message=f"Imported name {bound!r} is unused.",
                    category="maintainability",
                )
            )
        top = origin.split(".")[0]
        if top and top not in sys.stdlib_module_names and top != "__future__":
            spec = importlib.util.find_spec(top)
            if spec is None:
                line = 1
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        if any((alias.asname or alias.name.split(".")[0]) == bound for alias in node.names):
                            line = node.lineno
                    elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == top:
                        line = node.lineno
                findings.append(
                    Finding(
                        rule_id="unresolved-import",
                        severity="warning",
                        path=display,
                        line=line,
                        message=(
                            f"Import {top!r} is not installed in this environment. "
                            "If the package name was invented, the code will fail at runtime."
                        ),
                        category="correctness",
                    )
                )

    # Undefined names and hallucinated attributes.
    scopes: dict[ast.AST, Scope] = {tree: module_scope}

    def analyze(node: ast.AST, scope: Scope) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_scope = _function_scope(node, scope)
            scopes[node] = fn_scope
            for child in ast.iter_child_nodes(node):
                if child is node.args:
                    continue
                analyze(child, fn_scope)
            return
        if isinstance(node, ast.ClassDef):
            class_scope = Scope(parent=scope, kind="class")
            collector_local = BindingCollector()
            collector_local._collect_block(node.body, class_scope)
            scopes[node] = class_scope
            for child in node.body:
                analyze(child, class_scope)
            return
        if isinstance(node, ast.Lambda):
            lambda_scope = Scope(parent=scope, kind="function")
            args = node.args
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
                lambda_scope.defined.add(arg.arg)
            if args.vararg:
                lambda_scope.defined.add(args.vararg.arg)
            if args.kwarg:
                lambda_scope.defined.add(args.kwarg.arg)
            analyze(node.body, lambda_scope)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            comp_scope = Scope(parent=scope, kind="function")
            for index, generator in enumerate(node.generators):
                analyze(generator.iter, scope if index == 0 else comp_scope)
                _bind_target(generator.target, comp_scope)
                for condition in generator.ifs:
                    analyze(condition, comp_scope)
            if isinstance(node, ast.DictComp):
                analyze(node.key, comp_scope)
                analyze(node.value, comp_scope)
            else:
                analyze(node.elt, comp_scope)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if not collector.star_import and not scope.resolve(node.id):
                findings.append(
                    _finding(
                        display,
                        node,
                        "undefined-name",
                        "error",
                        f"Name {node.id!r} is used but never defined or imported."
                        + _suggest(node.id, sorted(scope.defined | BUILTINS)),
                        "correctness",
                    )
                )
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            parent = parents.get(node)
            outermost = not (isinstance(parent, ast.Attribute) and parent.value is node)
            if outermost:
                chain: list[str] = []
                current: ast.AST = node
                while isinstance(current, ast.Attribute):
                    chain.append(current.attr)
                    current = current.value
                chain.reverse()
                if isinstance(current, ast.Name) and current.id in collector.imported:
                    origin = collector.imported[current.id]
                    missing_at = _stdlib_attr_missing(origin, chain)
                    if missing_at is not None:
                        findings.append(
                            _finding(
                                display,
                                node,
                                "hallucinated-api",
                                "error",
                                f"{origin}.{'.'.join(chain)} does not exist on the imported module.",
                                "correctness",
                            )
                        )
        for child in ast.iter_child_nodes(node):
            analyze(child, scope)

    analyze(tree, module_scope)
    findings.extend(_check_structure(tree, display, test_file, parents, collector, module_scope))
    return _dedupe(findings)


def _check_structure(
    tree: ast.AST,
    display: str,
    test_file: bool,
    parents: dict[ast.AST, ast.AST],
    collector: BindingCollector,
    module_scope: Scope,
) -> list[Finding]:
    findings: list[Finding] = []
    for node in ast.walk(tree):
        findings.extend(_check_exception_node(display, node))
        findings.extend(_check_function_node(display, node))
        findings.extend(_check_call_node(display, node, test_file, parents))
        findings.extend(_check_assign_node(display, node))
    findings.extend(_check_insecure_random(tree, display, parents, collector, module_scope))
    return findings


def _check_exception_node(display: str, node: ast.AST) -> list[Finding]:
    findings: list[Finding] = []
    if not isinstance(node, ast.ExceptHandler):
        return findings
    if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.append(
                    _finding(
                        display,
                        node,
                        "bare-except",
                        "error",
                        "Bare except swallows every failure, including KeyboardInterrupt.",
                        "reliability",
                    )
                )
            if _handler_swallows(node):
                findings.append(
                    _finding(
                        display,
                        node,
                        "swallowed-exception",
                        "error",
                        "Exception handler ignores the failure instead of handling or reporting it.",
                        "reliability",
                    )
                )
    return findings


def _check_function_node(display: str, node: ast.AST) -> list[Finding]:
    findings: list[Finding] = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            complexity = _complexity(node)
            if complexity > 40:
                findings.append(
                    _finding(
                        display,
                        node,
                        "high-complexity",
                        "error",
                        f"Function {node.name} has cyclomatic complexity {complexity} (limit 40).",
                        "complexity",
                    )
                )
            elif complexity > 35:
                findings.append(
                    _finding(
                        display,
                        node,
                        "high-complexity",
                        "warning",
                        f"Function {node.name} has cyclomatic complexity {complexity} (soft limit 35).",
                        "complexity",
                    )
                )
            depth = _max_depth(node)
            if depth > 8:
                findings.append(
                    _finding(
                        display,
                        node,
                        "deep-nesting",
                        "warning",
                        f"Function {node.name} nests control flow {depth} levels deep.",
                        "complexity",
                    )
                )
            if node.end_lineno and node.lineno and (node.end_lineno - node.lineno + 1) > 120:
                findings.append(
                    _finding(
                        display,
                        node,
                        "long-function",
                        "warning",
                        f"Function {node.name} is longer than 120 lines.",
                        "complexity",
                    )
                )
            body = [stmt for stmt in node.body if not _is_docstring(stmt)]
            if (
                len(body) == 1
                and isinstance(body[0], ast.Raise)
                and isinstance(body[0].exc, ast.Call)
                and _call_name(body[0].exc.func) in {"NotImplementedError", "Exception"}
            ):
                findings.append(
                    _finding(
                        display,
                        node,
                        "unimplemented-stub",
                        "error",
                        f"Function {node.name} is only a stub that raises.",
                        "correctness",
                    )
                )
            for default in [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        _finding(
                            display,
                            default,
                            "mutable-default",
                            "warning",
                            f"Function {node.name} uses a mutable default argument.",
                            "reliability",
                        )
                    )
    return findings


def _check_call_node(
    display: str,
    node: ast.AST,
    test_file: bool,
    parents: dict[ast.AST, ast.AST],
) -> list[Finding]:
    findings: list[Finding] = []
    if isinstance(node, ast.Call):
            name = _call_name(node.func) or ""
            short = name.split(".")[-1]
            if short in {"eval", "exec"} and name in {"eval", "exec", "builtins.eval", "builtins.exec"}:
                findings.append(
                    _finding(
                        display,
                        node,
                        "insecure-eval",
                        "critical",
                        f"{name} executes dynamic code and is unsafe for generated snippets.",
                        "security",
                    )
                )
            if name in {"subprocess.call", "subprocess.run", "subprocess.Popen", "os.system", "os.popen"}:
                shell_true = any(
                    kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                    for kw in node.keywords
                )
                if name in {"os.system", "os.popen"} or shell_true:
                    findings.append(
                        _finding(
                            display,
                            node,
                            "shell-injection-risk",
                            "error",
                            "Shell execution with a constructed command is unsafe.",
                            "security",
                        )
                    )
            if name.endswith(".execute") or name == "execute":
                if node.args and isinstance(node.args[0], ast.JoinedStr):
                    findings.append(
                        _finding(
                            display,
                            node,
                            "sql-injection-risk",
                            "error",
                            "SQL statement is built with an f-string.",
                            "security",
                        )
                    )
            for kw in node.keywords:
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                    findings.append(
                        _finding(
                            display,
                            node,
                            "insecure-tls",
                            "error",
                            "TLS certificate verification is disabled.",
                            "security",
                        )
                    )
                if kw.arg == "debug" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append(
                        _finding(
                            display,
                            node,
                            "debug-enabled",
                            "warning",
                            "debug=True is an unsafe default for a shipped service.",
                            "security",
                        )
                    )
            if name in {"yaml.load", "yaml.unsafe_load"}:
                loader_ok = False
                for kw in node.keywords:
                    if kw.arg == "Loader" and isinstance(kw.value, ast.Name) and kw.value.id in SAFE_YAML_LOADERS:
                        loader_ok = True
                    if kw.arg == "Loader" and isinstance(kw.value, ast.Attribute) and kw.value.attr in SAFE_YAML_LOADERS:
                        loader_ok = True
                if name == "yaml.unsafe_load" or not loader_ok:
                    findings.append(
                        _finding(
                            display,
                            node,
                            "insecure-yaml",
                            "error",
                            "YAML is loaded without a safe loader.",
                            "security",
                        )
                    )
            attr_key = tuple(name.split(".")[-2:]) if "." in name else None
            if attr_key in INSECURE_ATTRS and name != "yaml.load":
                rule_id, severity, message = INSECURE_ATTRS[attr_key]
                findings.append(_finding(display, node, rule_id, severity, message, "security"))
            if (
                not test_file
                and short in IO_CALLS
                and not _in_try(node, parents)
            ):
                findings.append(
                    _finding(
                        display,
                        node,
                        "missing-error-handling",
                        "warning",
                        f"Call to {name or short} is not wrapped in error handling.",
                        "reliability",
                    )
                )
    return findings


def _check_assign_node(display: str, node: ast.AST) -> list[Finding]:
    findings: list[Finding] = []
    if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.lower() in {"secret_key", "api_key", "password", "token"}:
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and len(node.value.value) >= 4:
                        findings.append(
                            _finding(
                                display,
                                node,
                                "hardcoded-secret",
                                "critical",
                                f"{target.id} is assigned a hardcoded string.",
                                "security",
                            )
                        )
    return findings


def _check_insecure_random(
    tree: ast.AST,
    display: str,
    parents: dict[ast.AST, ast.AST],
    collector: BindingCollector,
    module_scope: Scope,
) -> list[Finding]:
    findings: list[Finding] = []
    if "random" in collector.imported or "random" in module_scope.defined:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = _call_name(node.func) or ""
                if name.startswith("random."):
                    # Look at nearby assignment targets via parent.
                    parent = parents.get(node)
                    label = ""
                    if isinstance(parent, ast.Assign):
                        label = " ".join(
                            t.id for t in parent.targets if isinstance(t, ast.Name)
                        ).lower()
                    if any(word in label for word in ("token", "secret", "password", "session")):
                        findings.append(
                            _finding(
                                display,
                                node,
                                "insecure-random",
                                "error",
                                "random is not safe for tokens, secrets, or session ids.",
                                "security",
                            )
                        )

    return findings


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, int, str]] = set()
    unique: list[Finding] = []
    for item in findings:
        key = (item.rule_id, item.path, item.line, item.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique
