"""Command-line adapter: check, list, describe.

list and describe render the installed catalog from entry points.
Only check builds a Workspace and a Runner (and may request nicing).
"""
import argparse
import inspect
import io
import os
import pathlib
import sys
from contextlib import redirect_stdout

from ratch import distribution_version
from ratch.diff import diff_files, render_diff_json, render_diff_text
from ratch.result import Result, State, resolve_labels
from ratch.baseline import BaselineError, load_checks_at, validate_rev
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
    check.add_argument("--require-checks", action="store_true")
    check.add_argument("--message-file", default=None, metavar="PATH")
    check.add_argument("--rules-from", default=None, metavar="REV")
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


def _local_entries(checks, catalog):
    if not checks:
        return []
    catalog_classes = set(catalog.values())
    try:
        labels = resolve_labels(checks)
    except ValueError:
        return []
    entries = []
    for label, check in zip(labels, checks):
        if type(check) in catalog_classes:
            continue
        entries.append((
            label, getattr(check, "kind", "gate"), "enabled", "manifest",
        ))
    return entries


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
    if error is None:
        entries.extend(_local_entries(checks, catalog))
        entries.sort(key=lambda item: (
            item[0], item[3] if len(item) > 3 else "",
        ))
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
    rows = [
        (name, _status(name, catalog[name], enabled))
        for name in sorted(catalog)
    ]
    rows.extend(
        (name, "enabled (manifest)")
        for name, _kind, _status_text, _source in _local_entries(checks, catalog)
    )
    rows.sort(key=lambda item: item[0])
    width = max([24, *(len(name) for name, _label in rows)]) + 1
    for name, label in rows:
        print(f"{name:<{width}}{label}")
    return 0


def _find_local(check_id, root):
    if root is None:
        return None
    catalog = discover()
    catalog_classes = set(catalog.values())
    try:
        checks = load_manifest(root)
        labels = resolve_labels(checks)
    except Exception:
        return None
    candidates = []
    for label, check in zip(labels, checks):
        if type(check) in catalog_classes:
            continue
        if label == check_id:
            return check
        if getattr(check, "id", None) == check_id:
            candidates.append(check)
    return candidates[0] if candidates else None


def cmd_describe(check_id, fmt="text", root=None):
    cls = discover().get(check_id)
    local = None
    if cls is None:
        local = _find_local(check_id, root)
    if fmt == "json":
        if cls is None and local is None:
            message = f"unknown check: {check_id}"
            print(f"ratch: {message}", file=sys.stderr)
            sys.stdout.write(render_error_json(message))
            return 3
        if cls is not None:
            signature = _signature_text(cls)
            kind = getattr(cls, "kind", "gate")
            doc = inspect.getdoc(cls) or ""
            source = None
        else:
            cls = type(local)
            signature = _signature_text(cls)
            kind = getattr(local, "kind", getattr(cls, "kind", "gate"))
            doc = inspect.getdoc(cls) or ""
            source = "manifest"
        sys.stdout.write(render_describe_json(
            check_id, kind, doc, signature, source=source,
        ))
        return 0
    if cls is None and local is None:
        print(check_id, file=sys.stderr)
        return 3
    target = cls if cls is not None else type(local)
    print(inspect.getdoc(target) or "")
    print(_signature_text(target))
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


def _select_checks(checks, only):
    if not only:
        return checks, []
    labels = resolve_labels(checks)
    by_label = {}
    by_id = {}
    for label, check in zip(labels, checks):
        by_label.setdefault(label, []).append(check)
        by_id.setdefault(check.id, []).append(check)
    chosen_ids = set()
    unknown = []
    for selector in sorted(only):
        if selector in by_label:
            group = by_label[selector]
        elif selector in by_id:
            group = by_id[selector]
        else:
            unknown.append(selector)
            continue
        for check in group:
            chosen_ids.add(id(check))
    selected = [check for check in checks if id(check) in chosen_ids]
    return selected, unknown


class _ReplayNotApplicable:
    def __init__(self, inner):
        self.inner = inner
        self._snapshot_target = inner
        self.id = inner.id
        self.kind = getattr(inner, "kind", "gate")
        self.min_surface = getattr(inner, "min_surface", 1)
        if hasattr(inner, "label"):
            self.label = inner.label

    def check(self, ws):
        return Result(
            self.id, State.NOT_APPLICABLE,
            diagnostic="meta check not applicable under --rules-from",
        )


def _prepare_replay_checks(checks):
    kept = []
    for check in checks:
        if (
            getattr(check, "kind", "gate") == "meta"
            and getattr(check, "id", None) not in {
                "gate-integrity", "exemption-growth",
            }
        ):
            kept.append(_ReplayNotApplicable(check))
        else:
            kept.append(check)
    return kept


def _load_replay(args, root):
    view = "index" if args.staged else "worktree"
    ws = Workspace(root, view, pending_message=getattr(args, "_pending_message", None))
    try:
        if ws.is_shallow():
            raise BaselineError(
                "shallow clone; history is incomplete; use fetch-depth: 0"
            )
        sha = validate_rev(
            ws, args.rules_from, option="--rules-from",
        )
        checks = _prepare_replay_checks(
            load_checks_at(ws, sha),
        )
    except BaselineError as exc:
        return None, None, str(exc)
    return checks, {"spec": args.rules_from, "rev": sha}, None


def _unknown_message(unknown, rules_from):
    suffix = ""
    if rules_from is not None:
        suffix = (
            f" (not defined in {MANIFEST_NAME} at {rules_from.get('rev')})"
        )
    return f"unknown check id: {', '.join(unknown)}{suffix}"


def _run_text(args, root, only):
    view = "index" if args.staged else "worktree"
    rules_from = None
    if getattr(args, "rules_from", None):
        checks, rules_from, replay_error = _load_replay(args, root)
        if replay_error is not None:
            print(f"ratch: {replay_error}", file=sys.stderr)
            return 3
    else:
        checks, _error = _load_checks(root)
        if checks is None:
            return 3
    if only:
        checks, unknown = _select_checks(checks, only)
    else:
        unknown = []
    if unknown:
        print(f"ratch: {_unknown_message(unknown, rules_from)}",
              file=sys.stderr)
        return 3
    if not checks:
        _print_empty(root)
        if getattr(args, "require_checks", False):
            return 3
    ws = Workspace(
        root, view, pending_message=getattr(args, "_pending_message", None),
        rules_from=rules_from,
    )
    report = Runner(use_nice=True).run(checks, ws)
    print(render_text(report))
    return report.exit_code


def _run_json(args, root, only):
    real_stdout = sys.stdout
    captured = io.StringIO()
    report = None
    error = None
    with redirect_stdout(captured):
        rules_from = None
        if getattr(args, "rules_from", None):
            checks, rules_from, replay_error = _load_replay(args, root)
            if replay_error is not None:
                error = replay_error
                print(f"ratch: {error}", file=sys.stderr)
        else:
            checks, error = _load_checks(root)
        if checks is not None and error is None:
            if only:
                checks, unknown = _select_checks(checks, only)
            else:
                unknown = []
            if unknown:
                error = _unknown_message(unknown, rules_from)
                print(f"ratch: {error}", file=sys.stderr)
            else:
                if not checks:
                    _print_empty(root)
                    if getattr(args, "require_checks", False):
                        error = "0 checks enabled (--require-checks)"
                        print(f"ratch: {error}", file=sys.stderr)
                if error is None:
                    try:
                        view = "index" if args.staged else "worktree"
                        ws = Workspace(
                            root, view,
                            pending_message=getattr(
                                args, "_pending_message", None,
                            ),
                            rules_from=rules_from,
                        )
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
        return cmd_describe(args.id, args.format, root)
    if args.command == "diff":
        return cmd_diff(args.old, args.new, args.format)

    if args.compact:
        os.environ["RATCH_COMPACT"] = "1"
    message = None
    if args.message_file and not args.staged:
        message = "--message-file requires --staged"
    pending_message = None
    if message is None and args.message_file:
        try:
            pending_message = pathlib.Path(
                args.message_file,
            ).read_text(encoding="utf-8")
        except OSError as exc:
            message = f"{type(exc).__name__}: {exc}"
    if message is not None:
        print(f"ratch: {message}", file=sys.stderr)
        if args.format == "json":
            sys.stdout.write(render_error_json(message))
        return 3
    args._pending_message = pending_message
    only = set(args.only)
    if args.format == "json":
        return _run_json(args, root, only)
    return _run_text(args, root, only)
