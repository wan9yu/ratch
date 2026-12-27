"""Adopters registry: validate, render badges/docs, optional live check.

Stdlib-only. No ratch import is needed (the adopters validation workflow
installs only pytest). Listed manifests are never executed.
"""
import argparse
import base64
import datetime
import json
import pathlib
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
REGISTRY = "docs/adopters.json"
ADOPTERS_MD = "docs/adopters.md"
BADGE_DIR = "docs/badge"
GATED_BADGE = "docs/badge/gated.json"
ADOPTERS_BADGE = "docs/badge/adopters.json"
START_MARKER = "<!-- ratch:adopters -->"
END_MARKER = "<!-- ratch:adopters:end -->"

KINDS = {"maintainer", "external"}
USAGES = {"gate", "tool", "both"}
ALLOWED_KEYS = {
    "name", "repo", "kind", "usage", "manifest", "workflow",
    "pin_source", "ratch_pin", "link", "verified",
}
_DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REPO_RX = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_COLOR = "2f6f4e"


def load_registry(path: str | pathlib.Path = REGISTRY):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    validate_registry(data)
    return data


def _safe_path(value, label):
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a nonempty relative path")
    if value.startswith("/") or value.startswith("\\") or "\\" in value:
        raise ValueError(f"{label} must be a relative POSIX path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"{label} must not contain empty, . or .. segments")
    return value


def _optional_str(entry, key, name):
    value = entry.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name}: {key} must be a nonempty string")
    return value


def validate_registry(data):
    if not isinstance(data, dict):
        raise ValueError("registry must be an object")
    if data.get("schema_version") != 1:
        raise ValueError("registry schema_version must be 1")
    adopters = data.get("adopters")
    if not isinstance(adopters, list) or not adopters:
        raise ValueError("registry adopters must be a nonempty list")
    names = set()
    repos = set()
    for index, entry in enumerate(adopters):
        if not isinstance(entry, dict):
            raise ValueError(f"adopter {index} must be an object")
        extra = set(entry) - ALLOWED_KEYS
        if extra:
            raise ValueError(
                f"adopter {index}: unknown keys {sorted(extra)}"
            )
        name = entry.get("name")
        repo = entry.get("repo")
        kind = entry.get("kind")
        usage = entry.get("usage")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"adopter {index}: name must be nonempty")
        if not isinstance(repo, str) or not _REPO_RX.fullmatch(repo):
            raise ValueError(f"{name}: repo must be owner/name")
        if kind not in KINDS:
            raise ValueError(f"{name}: kind must be maintainer or external")
        if usage not in USAGES:
            raise ValueError(f"{name}: usage must be gate, tool or both")
        if name in names:
            raise ValueError(f"duplicate adopter name: {name}")
        if repo in repos:
            raise ValueError(f"duplicate adopter repo: {repo}")
        names.add(name)
        repos.add(repo)
        verified = entry.get("verified")
        if not isinstance(verified, str) or not _DATE_RX.fullmatch(verified):
            raise ValueError(f"{name}: verified must be YYYY-MM-DD")
        try:
            datetime.date.fromisoformat(verified)
        except ValueError as exc:
            raise ValueError(
                f"{name}: verified must be a valid date"
            ) from exc
        if usage in ("gate", "both"):
            for key in ("manifest", "workflow", "pin_source"):
                value = entry.get(key)
                if value is None:
                    raise ValueError(f"{name}: {key} is required for {usage}")
                _safe_path(value, f"{name}: {key}")
            pin = entry.get("ratch_pin")
            if not isinstance(pin, str) or not pin:
                raise ValueError(f"{name}: ratch_pin is required for {usage}")
        else:
            for key in ("manifest", "workflow", "pin_source"):
                value = entry.get(key)
                if value is not None:
                    _safe_path(value, f"{name}: {key}")
            pin = entry.get("ratch_pin")
            if pin is not None and not isinstance(pin, str):
                raise ValueError(f"{name}: ratch_pin must be a string")
        if entry.get("link") is not None:
            _safe_path(entry["link"], f"{name}: link")
    return data


def _counts(adopters):
    maintainer = sum(1 for a in adopters if a["kind"] == "maintainer")
    external = sum(1 for a in adopters if a["kind"] == "external")
    gates = sum(1 for a in adopters if a["usage"] in ("gate", "both"))
    tools = sum(1 for a in adopters if a["usage"] in ("tool", "both"))
    return {
        "total": len(adopters),
        "maintainer": maintainer,
        "external": external,
        "gates": gates,
        "tools": tools,
    }


def render_gated_badge():
    return json.dumps(
        {
            "schemaVersion": 1,
            "label": "ratch",
            "message": "gated",
            "color": _COLOR,
        },
        ensure_ascii=False, indent=2,
    ) + "\n"


def render_adopters_badge(data):
    counts = _counts(data["adopters"])
    message = (
        f"{counts['maintainer']} maintainer · "
        f"{counts['external']} external"
    )
    return json.dumps(
        {
            "schemaVersion": 1,
            "label": "adopters",
            "message": message,
            "color": _COLOR,
        },
        ensure_ascii=False, indent=2,
    ) + "\n"


def _repo_url(repo):
    return f"https://github.com/{repo}"


def _file_link(repo, path):
    return f"{_repo_url(repo)}/blob/main/{urllib.parse.quote(path)}"


def render_table(data):
    lines = [
        "| Name | Kind | Usage | Manifest | Workflow | Pin | Verified |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for entry in sorted(data["adopters"], key=lambda item: item["name"]):
        repo = entry["repo"]
        name = f"[{entry['name']}]({_repo_url(repo)})"
        if entry["usage"] in ("gate", "both"):
            manifest_cell = f"[{entry['manifest']}]({_file_link(repo, entry['manifest'])})"
            workflow_cell = f"[{entry['workflow']}]({_file_link(repo, entry['workflow'])})"
            pin_cell = (
                f"[{entry['ratch_pin']}]"
                f"({_file_link(repo, entry['pin_source'])})"
            )
        else:
            target = entry.get("link") or entry.get("manifest")
            manifest_cell = (
                f"[{target}]({_file_link(repo, target)})" if target else "—"
            )
            workflow_cell = "—"
            pin_cell = "—"
        lines.append(
            f"| {name} | {entry['kind']} | {entry['usage']} | "
            f"{manifest_cell} | {workflow_cell} | {pin_cell} | "
            f"{entry['verified']} |"
        )
    counts = _counts(data["adopters"])
    lines.extend([
        "",
        (
            f"Listed: {counts['total']} · maintainer {counts['maintainer']} · "
            f"external {counts['external']} · gate {counts['gates']} · "
            f"tool {counts['tools']}"
        ),
    ])
    return "\n".join(lines) + "\n"


def render_markdown(data, template):
    if START_MARKER not in template or END_MARKER not in template:
        raise ValueError("adopters markdown template missing markers")
    start = template.index(START_MARKER) + len(START_MARKER)
    end = template.index(END_MARKER, start)
    return (
        template[:start] + "\n" + render_table(data) + template[end:]
    )


def _expected_files(root):
    root = pathlib.Path(root)
    data = load_registry(root / REGISTRY)
    template = (root / ADOPTERS_MD).read_text(encoding="utf-8")
    markdown = render_markdown(data, template)
    return {
        ADOPTERS_MD: markdown,
        GATED_BADGE: render_gated_badge(),
        ADOPTERS_BADGE: render_adopters_badge(data),
        "counts": _counts(data["adopters"]),
        "registry": data,
    }


def check_pin(markdown, pyproject_path):
    version = tomllib.loads(
        pathlib.Path(pyproject_path).read_text(encoding="utf-8")
    )["project"]["version"]
    needle = f"pip install ratch=={version}"
    if needle not in markdown:
        return f"CI snippet pin must contain {needle}"
    rev = f"rev: v{version}"
    if rev not in markdown:
        return f"pre-commit snippet pin must contain {rev}"
    return None


def check(root=ROOT):
    root = pathlib.Path(root)
    errors = []
    try:
        expected = _expected_files(root)
    except Exception as exc:
        return [str(exc)]
    for rel in (ADOPTERS_MD, GATED_BADGE, ADOPTERS_BADGE):
        path = root / rel
        try:
            current = path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{rel}: cannot read: {exc}")
            continue
        if current != expected[rel]:
            errors.append(
                f"{rel}: stale; run python tools/adopters.py --write"
            )
    pin_error = check_pin(
        expected[ADOPTERS_MD], root / "pyproject.toml",
    )
    if pin_error:
        errors.append(pin_error)
    return errors


def write(root=ROOT):
    root = pathlib.Path(root)
    expected = _expected_files(root)
    for rel in (ADOPTERS_MD, GATED_BADGE, ADOPTERS_BADGE):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(expected[rel], encoding="utf-8")
    return expected["counts"]


def _http_json(url, token=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ratch-adopters",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ValueError(f"request failed for {url}: {exc}") from exc


def _contents_url(repo, path, ref):
    quoted = urllib.parse.quote(path, safe="/")
    query = urllib.parse.urlencode({"ref": ref})
    return f"https://api.github.com/repos/{repo}/contents/{quoted}?{query}"


def _check_contents(repo, path, ref, fetch):
    payload = fetch(_contents_url(repo, path, ref))
    if not isinstance(payload, dict):
        raise ValueError(f"{repo}:{path}: contents response is not an object")
    if payload.get("type") not in (None, "file"):
        raise ValueError(f"{repo}:{path}: not a file")
    content = payload.get("content")
    if not isinstance(content, str):
        raise ValueError(
            f"{repo}:{path}: content unavailable (missing or too large)"
        )
    try:
        return base64.b64decode(content).decode("utf-8", errors="replace")
    except Exception as exc:
        raise ValueError(f"{repo}:{path}: cannot decode content") from exc


def _verify_entry(entry, fetch, warnings=None):
    name = entry["name"]
    repo = entry["repo"]
    info = fetch(f"https://api.github.com/repos/{repo}")
    if not isinstance(info, dict):
        raise ValueError(f"{name}: repo response is not an object")
    if info.get("private") is not False:
        raise ValueError(f"{name}: repository is not public")
    if info.get("archived"):
        raise ValueError(f"{name}: repository is archived")
    ref = info.get("default_branch") or "main"
    if entry["usage"] in ("gate", "both"):
        for field in ("manifest", "workflow"):
            _check_contents(repo, entry[field], ref, fetch)
        pin_text = _check_contents(
            repo, entry["pin_source"], ref, fetch,
        )
        versions = sorted(set(re.findall(
            r"ratch==([0-9][0-9A-Za-z.+!_-]*)", pin_text,
        )))
        if not versions:
            raise ValueError(
                f"{name}: ratch pin not found in {entry['pin_source']}"
            )
        if entry["ratch_pin"] not in {f"ratch=={v}" for v in versions}:
            if warnings is not None:
                warnings.append(
                    f"{name}: stale registry pin {entry['ratch_pin']} "
                    f"(pin_source has "
                    f"{', '.join('ratch==' + v for v in versions)})"
                )
    elif entry.get("link"):
        _check_contents(repo, entry["link"], ref, fetch)


def verify_live(data, fetch=_http_json, token=None, warnings=None):
    def call(url):
        return fetch(url, token) if token else fetch(url)

    failures = []
    for entry in data["adopters"]:
        try:
            _verify_entry(entry, call, warnings=warnings)
        except Exception as exc:
            failures.append(f"{entry['name']}: {exc}")
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(prog="adopters.py")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--write", action="store_true")
    group.add_argument("--verify-live", action="store_true")
    args = parser.parse_args(argv)
    if args.write:
        counts = write()
        print(
            f"wrote adopters outputs: {counts['total']} listed "
            f"({counts['maintainer']} maintainer, "
            f"{counts['external']} external)"
        )
        return 0
    if args.check:
        errors = check()
        for error in errors:
            print(f"adopters: {error}", file=sys.stderr)
        return 1 if errors else 0
    token = __import__("os").environ.get("GITHUB_TOKEN")
    try:
        data = load_registry()
    except Exception as exc:
        print(f"adopters: {exc}", file=sys.stderr)
        return 1
    warnings = []
    failures = verify_live(data, token=token, warnings=warnings)
    for warning in warnings:
        print(f"adopters: warning: {warning}", file=sys.stderr)
    for failure in failures:
        print(f"adopters: {failure}", file=sys.stderr)
    if failures:
        print(
            "adopters: live verification failed for "
            f"{len(failures)} entr{'y' if len(failures) == 1 else 'ies'}",
            file=sys.stderr,
        )
        return 1
    print("adopters: live verification ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
