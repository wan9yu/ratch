"""Command-line adapter: check, list, describe.

list and describe render the installed catalog from entry points.
Only check builds a Workspace and a Runner (and may request nicing).
"""
import argparse
import inspect
import io
import os
import sys
from contextlib import redirect_stdout

from ratch import distribution_version
from ratch.diff import diff_files, render_diff_json, render_diff_text
from ratch.registry import (
    MANIFEST_NAME, discover, load_manifest, resolve_root,
)
from ratch.reporter import (
    render_describe_json,
    render_error_json,
    render_json,
    render_list_json,
    render_text,
)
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
    list_parser = sub.add_parser("list")
    list_parser.add_argument(
        "--format", choices=("text", "json"), default="text",
    )
    describe = sub.add_parser("describe")
    describe.add_argument("id")
    describe.add_argument(
        "--format", choices=("text", "json"), default="text",
    )
    diff = sub.add_parser("diff")
    diff.add_argument("old")
    diff.add_argument("new")
    diff.add_argument(
        "--format", choices=("text", "json"), default="text",
    )
    return parser


def _load_checks(root):
    try:
        return load_manifest(root), None
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        print(f"ratch: manifest load failed: {message}", file=sys.stderr)
        return None, message


def _status(name, cls, enabled):
    if name in enabled:
        return "enabled"
    if getattr(cls, "kind", "gate") == "meta":
        return "meta"
    return "catalog"


def _signature_text(cls):
    params = list(inspect.signature(cls.__init__).parameters.values())[1:]
    return str(inspect.Signature(params))


def _list_json(root, catalog):
    real_stdout = sys.stdout
    captured = io.StringIO()
    with redirect_stdout(captured):
        checks, error = _load_checks(root)
    enabled = set() if checks is None else {check.id for check in checks}
    entries = [
        (
            name,
            getattr(catalog[name], "kind", "gate"),
            _status(name, catalog[name], enabled),
        )
        for name in sorted(catalog)
    ]
    real_stdout.write(render_list_json(entries, manifest_error=error))
    return 3 if error is not None else 0


def cmd_list(root, fmt="text"):
    catalog = discover()
    if fmt == "json":
        return _list_json(root, catalog)
    checks, _error = _load_checks(root)
    if checks is None:
        return 3
    enabled = {check.id for check in checks}
    width = max([24, *(len(name) for name in catalog)]) + 1
    for name in sorted(catalog):
        label = _status(name, catalog[name], enabled)
        print(f"{name:<{width}}{label}")
    return 0


def cmd_describe(check_id, fmt="text"):
    cls = discover().get(check_id)
    if fmt == "json":
        if cls is None:
            message = f"unknown check: {check_id}"
            print(f"ratch: {message}", file=sys.stderr)
            sys.stdout.write(render_error_json(message))
            return 3
        signature = _signature_text(cls)
        sys.stdout.write(render_describe_json(
            check_id, getattr(cls, "kind", "gate"),
            inspect.getdoc(cls) or "", signature,
        ))
        return 0
    if cls is None:
        print(check_id, file=sys.stderr)
        return 3
    print(inspect.getdoc(cls) or "")
    print(_signature_text(cls))
    return 0


def cmd_diff(old_path, new_path, fmt="text"):
    try:
        result = diff_files(old_path, new_path)
    except Exception as exc:
        message = str(exc) or type(exc).__name__
        print(f"ratch: {message}", file=sys.stderr)
        if fmt == "json":
            sys.stdout.write(render_error_json(message))
        return 3
    if fmt == "json":
        sys.stdout.write(render_diff_json(result))
    else:
        sys.stdout.write(render_diff_text(result))
    return 1 if result["regressions"] else 0


def _print_empty(root):
    manifest = root / MANIFEST_NAME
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
        real_stdout.write(render_error_json(error or "no report"))
        return 3
    real_stdout.write(render_json(report))
    return report.exit_code


def main(argv=None):
    args = build_parser().parse_args(argv)

    root = resolve_root()
    if args.command == "list":
        return cmd_list(root, args.format)
    if args.command == "describe":
        return cmd_describe(args.id, args.format)
    if args.command == "diff":
        return cmd_diff(args.old, args.new, args.format)

    if args.compact:
        os.environ["RATCH_COMPACT"] = "1"
    only = set(args.only)
    if args.format == "json":
        return _run_json(args, root, only)
    return _run_text(args, root, only)
