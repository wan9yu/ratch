"""Command-line adapter: check, list, describe.

list and describe render the installed catalog from entry points.
Only check builds a Workspace and a Runner (and may request nicing).
"""
import argparse
import inspect
import os
import sys

from ratch import distribution_version
from ratch.registry import discover, load_manifest, resolve_root
from ratch.reporter import render_text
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
    sub.add_parser("list")
    describe = sub.add_parser("describe")
    describe.add_argument("id")
    return parser


def _load_checks(root):
    try:
        return load_manifest(root)
    except Exception as exc:
        print(
            f"ratch: manifest load failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return None


def cmd_list(root):
    catalog = discover()
    checks = _load_checks(root)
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


def main(argv=None):
    args = build_parser().parse_args(argv)

    root = resolve_root()
    if args.command == "list":
        return cmd_list(root)
    if args.command == "describe":
        return cmd_describe(args.id)

    if args.compact:
        os.environ["RATCH_COMPACT"] = "1"
    view = "index" if args.staged else "worktree"
    ws = Workspace(root, view)
    checks = _load_checks(root)
    if checks is None:
        return 3
    if not checks:
        manifest = root / "ratch_checks.py"
        if manifest.is_file():
            print(f"0 checks enabled: {manifest} defines no checks",
                  file=sys.stderr)
        else:
            print(f"0 checks enabled: no ratch_checks.py at {root}",
                  file=sys.stderr)
    report = Runner(use_nice=True).run(checks, ws)
    print(render_text(report))
    return report.exit_code
