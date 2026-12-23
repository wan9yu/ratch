"""Shared scope-aware AST scanning: bindings, dotted names, nodes."""
import ast
import builtins

_BUILTINS = frozenset(dir(builtins))


def _add_target(node, bound):
    if isinstance(node, ast.Name):
        bound.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            _add_target(elt, bound)
    elif isinstance(node, ast.Starred):
        _add_target(node.value, bound)


def _collect_scope(body):
    imports = []
    bound = set()

    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
            return
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(node)
            return
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _add_target(target, bound)
            visit(node.value)
            return
        if isinstance(node, ast.AnnAssign):
            _add_target(node.target, bound)
            if node.value is not None:
                visit(node.value)
            return
        if isinstance(node, ast.AugAssign):
            _add_target(node.target, bound)
            visit(node.value)
            return
        if isinstance(node, (ast.For, ast.AsyncFor)):
            _add_target(node.target, bound)
            visit(node.iter)
            for child in node.body + node.orelse:
                visit(child)
            return
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                visit(item.context_expr)
                if item.optional_vars is not None:
                    _add_target(item.optional_vars, bound)
            for child in node.body:
                visit(child)
            return
        if isinstance(node, ast.ExceptHandler):
            if node.name:
                bound.add(node.name)
            if node.type is not None:
                visit(node.type)
            for child in node.body:
                visit(child)
            return
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            return
        if isinstance(node, ast.NamedExpr):
            _add_target(node.target, bound)
            visit(node.value)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            for gen in node.generators:
                visit(gen.iter)
                for cond in gen.ifs:
                    visit(cond)
            if isinstance(node, ast.DictComp):
                visit(node.key)
                visit(node.value)
            else:
                visit(node.elt)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in body:
        visit(stmt)
    return imports, bound


def _import_binds(imports):
    binds = {}
    for node in imports:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    local, module = alias.asname, alias.name
                else:
                    local = module = alias.name.split(".")[0]
                binds.setdefault(local, set()).add(("mod", module))
        elif isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                binds.setdefault(local, set()).add(
                    ("from", node.module, alias.name)
                )
    return binds


def _derive_scope(parent, imports, bound):
    if parent is None:
        bindings, shadow = {}, set()
    else:
        parent_bindings, parent_shadow = parent
        bindings = {k: set(v) for k, v in parent_bindings.items()}
        shadow = set(parent_shadow)
    local = _import_binds(imports)
    for name, entries in local.items():
        bindings.setdefault(name, set()).update(entries)
        shadow.discard(name)
    for name in bound:
        if name in local:
            continue
        bindings.pop(name, None)
        shadow.add(name)
    return bindings, shadow


def _target_names(node):
    names = set()
    _add_target(node, names)
    return names


def _arg_names(args):
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    if args.vararg:
        names.append(args.vararg.arg)
    if args.kwarg:
        names.append(args.kwarg.arg)
    return names


class AstScan:
    """Canonical resolution of names and attributes in one module AST."""

    def __init__(self, tree):
        self.tree = tree
        self._names = {}
        imports, bound = _collect_scope(tree.body)
        root = _derive_scope(None, imports, bound)
        for stmt in tree.body:
            self._walk(stmt, root)

    def _walk_function(self, node, decorator_scope, parent_scope):
        for expr in node.decorator_list:
            self._walk(expr, decorator_scope)
        for default in node.args.defaults:
            self._walk(default, decorator_scope)
        for default in node.args.kw_defaults:
            if default is not None:
                self._walk(default, decorator_scope)
        args = node.args
        for arg in args.posonlyargs + args.args + args.kwonlyargs:
            if arg.annotation is not None:
                self._walk(arg.annotation, decorator_scope)
        if args.vararg and args.vararg.annotation is not None:
            self._walk(args.vararg.annotation, decorator_scope)
        if args.kwarg and args.kwarg.annotation is not None:
            self._walk(args.kwarg.annotation, decorator_scope)
        if node.returns is not None:
            self._walk(node.returns, decorator_scope)
        imports, bound = _collect_scope(node.body)
        bound |= set(_arg_names(args))
        child = _derive_scope(parent_scope, imports, bound)
        for stmt in node.body:
            self._walk(stmt, child)

    def _walk(self, node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._walk_function(node, scope, scope)
            return
        if isinstance(node, ast.Lambda):
            for default in node.args.defaults:
                self._walk(default, scope)
            for default in node.args.kw_defaults:
                if default is not None:
                    self._walk(default, scope)
            bound = set(_arg_names(node.args))
            child = _derive_scope(scope, [], bound)
            self._walk(node.body, child)
            return
        if isinstance(node, ast.ClassDef):
            for expr in node.decorator_list:
                self._walk(expr, scope)
            for base in node.bases:
                self._walk(base, scope)
            for keyword in node.keywords:
                self._walk(keyword.value, scope)
            imports, bound = _collect_scope(node.body)
            cscope = _derive_scope(scope, imports, bound)
            for stmt in node.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self._walk_function(stmt, cscope, scope)
                else:
                    self._walk(stmt, cscope)
            return
        if isinstance(
            node,
            (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp),
        ):
            targets = set()
            for gen in node.generators:
                targets |= _target_names(gen.target)
            cscope = _derive_scope(scope, [], targets)
            for index, gen in enumerate(node.generators):
                self._walk(gen.iter, scope if index == 0 else cscope)
                for cond in gen.ifs:
                    self._walk(cond, cscope)
            if isinstance(node, ast.DictComp):
                self._walk(node.key, cscope)
                self._walk(node.value, cscope)
            else:
                self._walk(node.elt, cscope)
            return
        if isinstance(node, ast.Name):
            self._names[id(node)] = scope
            return
        for child in ast.iter_child_nodes(node):
            self._walk(child, scope)

    def canonical(self, node):
        """Return the set of canonical dotted names for a Name/Attribute."""
        if isinstance(node, ast.Name):
            scope = self._names.get(id(node))
            if scope is None:
                return set()
            bindings, shadow = scope
            if node.id in shadow:
                return set()
            entries = bindings.get(node.id)
            if entries:
                out = set()
                for entry in entries:
                    if entry[0] == "mod":
                        out.add(entry[1])
                    else:
                        out.add(entry[1] + "." + entry[2])
                return out
            if node.id in _BUILTINS:
                return {"builtins." + node.id}
            return set()
        if isinstance(node, ast.Attribute):
            bases = self.canonical(node.value)
            return {base + "." + node.attr for base in bases}
        return set()

    def call_targets(self):
        """Yield (canonical_name, line) for each Call target."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                for name in sorted(self.canonical(node.func)):
                    yield name, node.lineno

    def load_targets(self):
        """Yield (canonical_name, line) for each Load Name/Attribute."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                for name in sorted(self.canonical(node)):
                    yield name, node.lineno
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                for name in sorted(self.canonical(node)):
                    yield name, node.lineno


def docstring_expressions(tree):
    """Return Expr nodes holding module/class/function docstrings."""
    found = []

    def visit(node):
        if isinstance(node, ast.Module):
            maybe(node)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            maybe(node)
        for child in ast.iter_child_nodes(node):
            visit(child)

    def maybe(owner):
        body = getattr(owner, "body", None)
        if not body:
            return
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            found.append(first)

    visit(tree)
    return found
