"""confined-import check."""
from ratch import rules
import ast

from ratch.astscan import AstScan
from ratch.check import Plant
from ratch.checks import match_globs, sample_path, path_scopes
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace


def _import_hits(tree, names):
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                if mod in names or mod.split(".")[0] in names:
                    hits.append((mod, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if not node.module:
                continue
            mod = node.module
            for alias in node.names:
                dotted = f"{mod}.{alias.name}"
                if dotted in names:
                    hits.append((dotted, node.lineno))
                elif mod in names or mod.split(".")[0] in names:
                    hits.append((mod, node.lineno))
    return hits


def _attr_hits(tree, attr_names, mode):
    scan = AstScan(tree)
    targets = scan.call_targets() if mode == "call" else scan.load_targets()
    return [
        (canonical, lineno)
        for canonical, lineno in targets
        if canonical in attr_names
    ]


class ConfinedImport:
    """Confine listed imports/calls to path scopes.

    Rule:
        names=() and attrs=() is idle: VACUOUS, no scan. When set, tracked
        *.py must not import those modules (aliases count, unused imports
        count, and from pkg import sub matches pkg.sub) or load/call attrs
        such as os.pidfd_open or builtins.open. paths= selects files
        (None = all; empty tuple = select nothing). allow_paths= exempts
        the names= import scan for matching files; attr_allow_paths=
        exempts the attrs= scan and defaults to allow_paths (pass () to
        keep attr bans active inside allowed import paths). match="call"
        (default) checks Call targets resolved to canonical dotted names
        (import os; os.path.realpath(x) resolves to os.path.realpath;
        bare builtin open resolves to builtins.open unless shadowed;
        assignment aliases such as p = os.getenv are not followed).
        match="reference" checks any load of an exact canonical dotted
        name (decorators, annotations, attribute reads/subscripts,
        passed callables, raises) but not import statements. One finding
        per occurrence, with line numbers; examined_n counts in-scope
        files where at least one active scan ran.

    Why:
        A wait primitive copied into a second module reopens a
        single-owner bug; one reviewed file is the seam.

    Proven in:
        Bind-then-blame import scan with negative plants.

    Not this:
        Not injected-clock (Call-only, Clock-armed). Not a default names
        list from a CPython bug. Not a layer-purity engine: paths= and
        the allow lists are mechanical scopes, not module policies. No
        dataflow, getattr/reflection, star imports or relative imports.
        Not a resolver for assignment aliases in call mode.
    """

    id = "confined-import"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, names=(), attrs=(), allow_paths=(),
                 attr_allow_paths=None, paths=None, match="call"):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        if match not in ("call", "reference"):
            raise ValueError("match must be 'call' or 'reference'")
        self.min_surface = min_surface
        self.names = tuple(names)
        self.attrs = tuple(attrs)
        self.allow_paths = tuple(allow_paths)
        self.attr_allow_paths = (
            self.allow_paths if attr_allow_paths is None
            else tuple(attr_allow_paths)
        )
        self._attr_explicit = attr_allow_paths is not None
        self.paths = None if paths is None else tuple(paths)
        self.match = match

    def config(self):
        return {
            "names": rules.superset(self.names),
            "attrs": rules.superset(self.attrs),
            "paths": None if self.paths is None else sorted(self.paths),
            "match": rules.at_least(self.match, order=("call", "reference")),
            "attr_exemption_mode": rules.at_least(
                "explicit" if self._attr_explicit else "inherit",
                order=("inherit", "explicit"),
            ),
        }

    def check(self, ws):
        if not self.names and not self.attrs:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
            )
        names = set(self.names)
        attr_names = set(self.attrs)
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not path.endswith(".py"):
                continue
            if self.paths is not None and not match_globs(path, self.paths):
                continue
            imports_allowed = match_globs(path, self.allow_paths)
            attrs_allowed = match_globs(path, self.attr_allow_paths)
            run_imports = bool(names) and not imports_allowed
            run_attrs = bool(attr_names) and not attrs_allowed
            if not (run_imports or run_attrs):
                continue
            examined_n += 1
            tree = ws.ast(path)
            if tree is None:
                continue
            hits = []
            if run_imports:
                hits.extend(_import_hits(tree, names))
            if run_attrs:
                hits.extend(_attr_hits(tree, attr_names, self.match))
            for anchor, lineno in hits:
                findings.append(
                    Finding(self.id, path, anchor, line=lineno,
                            message=f"confined import: {anchor}")
                )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=ws.unparseable_n, findings=findings,
        )

    def exemptions(self):
        entries = [("allow_paths", glob) for glob in self.allow_paths]
        if self._attr_explicit:
            entries.extend(
                ("attr_allow_paths", glob)
                for glob in self.attr_allow_paths
            )
        return entries

    def scopes(self):
        return path_scopes(self.paths)

    def plants(self, ws):
        if self.names:
            name = self.names[0]
            path = sample_path(self.paths, self.allow_paths, suffix=".py")
            yield Plant(
                label="leak",
                planted_ws=FakeWorkspace(files={path: f"import {name}\n"}),
                expected=(self.id, path, name),
            )
            if "." in name:
                package, _, leaf = name.rpartition(".")
                yield Plant(
                    label="from-leak",
                    planted_ws=FakeWorkspace(
                        files={path: f"from {package} import {leaf}\n"}
                    ),
                    expected=(self.id, path, name),
                )
        if self.attrs:
            spec = self.attrs[0]
            excludes = tuple(self.allow_paths) + tuple(self.attr_allow_paths)
            path = sample_path(self.paths, excludes, suffix=".py")
            if spec == "builtins.open":
                body = "open('x')\n"
            else:
                root = spec.split(".", 1)[0]
                body = f"import {root}\n{spec}()\n"
            yield Plant(
                label="attr-call",
                planted_ws=FakeWorkspace(files={path: body}),
                expected=(self.id, path, spec),
            )

    def fixture(self, kit):
        excludes = set()
        if self.names:
            excludes.update(self.allow_paths)
        if self.attrs:
            excludes.update(self.attr_allow_paths)
        path = sample_path(self.paths, tuple(sorted(excludes)), suffix=".py")
        return FakeWorkspace(files={path: "x = 1\n"})
