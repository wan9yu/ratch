"""Command-line adapter: check, list, describe.

list and describe render the installed catalog from entry points.
Only check builds a Workspace and a Runner (and may request nicing).
"""
import argparse
import inspect
import io
import json
import os
import sys
from contextlib import redirect_stdout

from ratch import distribution_version
from ratch.registry import discover, load_manifest, resolve_root
from ratch.reporter import SCHEMA_VERSION, render_json, render_text
from ratch.runner import Runner
from ratch.workspace import Workspace

__all__ = ["build_parser", "main"]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: error: {message}\n")


def build_parser():
    parser = _Parser(prog="ratch")
    parser.add_argument(
        "--version", action="version",
        version=f"ratch {distribution_version()}",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("--staged", action="store_true")
    check.add_argument("--compact", action="store_true")
    check.add_argument("--format", choices=("text", "json"), default="text")
    check.add_argument("--only", action="append", default=[], metavar="ID")
    sub.add_parser("list")
    describe = sub.add_parser("describe")
    describe.add_argument("id")
    return parser


def _load_checks(root):
    try:
        return load_manifest(root), None
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        print(f"ratch: manifest load failed: {message}", file=sys.stderr)
        return None, message


def cmd_list(root):
    catalog = discover()
    checks, _error = _load_checks(root)
    if checks is None:
        return 3
    enabled = {check.id for check in checks}
    width = max([24, *(len(name) for name in catalog)]) + 1
    for name in sorted(catalog):
        if name in enabled:
            label = "enabled"
        elif getattr(catalog[name], "kind", "gate") == "meta":
            label = "meta"
        else:
            label = "catalog"
        print(f"{name:<{width}}{label}")
    return 0


def cmd_describe(check_id):
    cls = discover().get(check_id)
    if cls is None:
        print(check_id, file=sys.stderr)
        return 3
    print(inspect.getdoc(cls) or "")
    params = list(inspect.signature(cls.__init__).parameters.values())[1:]
    print(inspect.Signature(params))
    return 0


def _print_empty(root):
    manifest = root / "ratch_checks.py"
    if manifest.is_file():
        print(f"0 checks enabled: {manifest} defines no checks",
              file=sys.stderr)
    else:
        print(f"0 checks enabled: no ratch_checks.py at {root}",
              file=sys.stderr)


def _unknown_ids(checks, only):
    enabled = {check.id for check in checks}
    return sorted(only - enabled)


def _run_text(args, root, only):
    view = "index" if args.staged else "worktree"
    checks, _error = _load_checks(root)
    if checks is None:
        return 3
    unknown = _unknown_ids(checks, only)
    if unknown:
        print(f"ratch: unknown check id: {', '.join(unknown)}",
              file=sys.stderr)
        return 3
    if only:
        checks = [check for check in checks if check.id in only]
    if not checks:
        _print_empty(root)
    ws = Workspace(root, view)
    report = Runner(use_nice=True).run(checks, ws)
    print(render_text(report))
    return report.exit_code


def _run_json(args, root, only):
    real_stdout = sys.stdout
    captured = io.StringIO()
    report = None
    error = None
    with redirect_stdout(captured):
        checks, error = _load_checks(root)
        if checks is not None:
            unknown = _unknown_ids(checks, only)
            if unknown:
                error = f"unknown check id: {', '.join(unknown)}"
                print(f"ratch: {error}", file=sys.stderr)
            else:
                if only:
                    checks = [check for check in checks if check.id in only]
                if not checks:
                    _print_empty(root)
                try:
                    view = "index" if args.staged else "worktree"
                    ws = Workspace(root, view)
                    report = Runner(use_nice=True).run(checks, ws)
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
                    print(f"ratch: {error}", file=sys.stderr)
    if error is not None or report is None:
        document = {
            "schema_version": SCHEMA_VERSION,
            "error": error or "no report",
        }
        real_stdout.write(json.dumps(document, default=str) + "\n")
        return 3
    real_stdout.write(render_json(report))
    return report.exit_code


def main(argv=None):
    args = build_parser().parse_args(argv)

    root = resolve_root()
    if args.command == "list":
        return cmd_list(root)
    if args.command == "describe":
        return cmd_describe(args.id)

    if args.compact:
        os.environ["RATCH_COMPACT"] = "1"
    only = set(args.only)
    if args.format == "json":
        return _run_json(args, root, only)
    return _run_text(args, root, only)
