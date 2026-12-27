"""Git-backed view over a repository under a single named view.

Reads never mutate the repository; the counters accumulate what a scan
declined to examine so a check can distinguish an empty surface from a
skipped one.

Decision: a synchronous facade is the sole I/O boundary; a check pulls
what it needs from an injected Workspace. Rejected: an async Workspace
(would color every check) and preloading values into the check (would
forbid subprocess/reflective checks). Because: purity lives in the
fixture (the FakeWorkspace twin), not in the check signature —
mirroring the corpus's injected-Clock discipline, so a subprocess/
behavioral check can exist while its self-tests stay deterministic.

Counters skipped_n and unparseable_n are tracked per check view: read,
AST and tracked caches are shared, but one check's parse failure never
becomes another check's count. The tracked listing runs under a lock so
concurrent checks share one sniff and one text fetch per file; read/AST
cache writes are idempotent and stay lock-free.
"""

import ast as _ast
import datetime
import io
import pathlib
import subprocess
import tarfile
import tempfile
import threading

from ratch.checks import match_globs


def glob_match(path, glob):
    """Match a tracked path with the same rules in every view."""
    if match_globs(path, (glob,)):
        return True
    prefix = glob.rstrip("/")
    if not prefix or any(ch in prefix for ch in "*?["):
        return False
    return path.startswith(prefix + "/")


def _extract_archive(archive, dest):
    """Safely extract a tar archive into dest (path and link checks)."""
    try:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            dest_root = dest.resolve()
            for member in tar.getmembers():
                target = (dest / member.name).resolve()
                if (
                    target != dest_root
                    and dest_root not in target.parents
                ):
                    raise RuntimeError(
                        "unsafe archive path " + member.name,
                    )
                if member.issym():
                    link = (target.parent / member.linkname).resolve()
                elif member.islnk():
                    link = (dest / member.linkname).resolve()
                else:
                    link = None
                if (
                    link is not None
                    and link != dest_root
                    and dest_root not in link.parents
                ):
                    raise RuntimeError(
                        "unsafe archive link " + member.linkname,
                    )
                tar.extract(member, dest, filter="tar")
    except (tarfile.TarError, OSError) as exc:
        raise RuntimeError(f"archive read failed: {exc}") from exc


class Workspace:
    def __init__(self, repo_root, view="worktree", *, pending_message=None,
                 rules_from=None):
        self.repo_root = pathlib.Path(repo_root)
        self.view = view
        self.pending_message = pending_message
        self.rules_from = rules_from
        self.skipped_n = 0
        self.unparseable_n = 0
        self._read_cache = {}
        self._ast_cache = {}
        self._tracked_cache = {}
        self._lock = threading.Lock()

    def _run_git(self, args, text=True, input=None):
        return subprocess.run(
            ["git", "-C", str(self.repo_root)] + args,
            capture_output=True,
            text=text,
            input=input,
        )

    def read(self, path):
        key = (self.view, path)
        if key in self._read_cache:
            return self._read_cache[key]
        text = self._fetch_bytes(path).decode("utf-8", errors="replace")
        self._read_cache[key] = text
        return text

    def read_at(self, rev, path):
        """Read a file blob at a revision, independent of view."""
        proc = self._run_git(["show", f"{rev}:{path}"])
        if proc.returncode != 0:
            raise RuntimeError(
                proc.stderr.strip() or f"git show failed for {rev}:{path}"
            )
        return proc.stdout

    def _fetch_bytes(self, path):
        if self.view == "worktree":
            return (self.repo_root / path).read_bytes()
        spec = f":{path}" if self.view == "index" else f"HEAD:{path}"
        proc = self._run_git(["show", spec], text=False)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(err or f"git show failed for {spec}")
        return proc.stdout

    def tracked_files(self, glob=None):
        kept, _skipped = self._tracked_entries(glob)
        return list(kept)

    def _tracked_entries(self, glob=None):
        key = (self.view, glob)
        with self._lock:
            cached = self._tracked_cache.get(key)
            if cached is not None:
                kept, skipped = cached
                return list(kept), list(skipped)
            if self.view == "HEAD":
                args = ["ls-tree", "-r", "-z", "HEAD"]
            else:
                args = ["ls-files", "-s", "-z"]
            proc = self._run_git(args)
            if proc.returncode != 0:
                raise RuntimeError(
                    proc.stderr.strip() or f"git {args[0]} failed",
                )
            parsed = []
            seen_paths = set()
            for entry in proc.stdout.split("\x00"):
                if not entry:
                    continue
                meta, _, path = entry.partition("\t")
                if not path or path in seen_paths:
                    continue
                if glob is not None and not glob_match(path, glob):
                    continue
                parts = meta.split()
                mode = parts[0] if parts else ""
                if self.view == "HEAD":
                    kind = parts[1] if len(parts) > 1 else ""
                    sha = parts[2] if len(parts) > 2 else ""
                    stage = "0"
                else:
                    kind = "blob"
                    sha = parts[1] if len(parts) > 1 else ""
                    stage = parts[2] if len(parts) > 2 else "0"
                if self.view == "index" and stage != "0":
                    raise RuntimeError("unmerged index path: " + path)
                seen_paths.add(path)
                parsed.append((path, mode, kind, sha))
            shas = []
            if self.view != "worktree":
                for path, mode, kind, sha in parsed:
                    if mode in ("120000", "160000") or kind == "commit":
                        continue
                    if (self.view, path) in self._read_cache:
                        continue
                    shas.append(sha)
                shas = list(dict.fromkeys(shas))
            blobs = self._cat_file_batch(shas) if shas else {}
            kept = []
            skipped = []
            for path, mode, kind, sha in parsed:
                if mode in ("120000", "160000") or kind == "commit":
                    skipped.append(path)
                    continue
                if (self.view, path) in self._read_cache:
                    kept.append(path)
                    continue
                if self.view == "worktree":
                    try:
                        raw = self._fetch_bytes(path)
                    except (FileNotFoundError, IsADirectoryError):
                        skipped.append(path)
                        continue
                else:
                    raw = blobs[sha]
                if b"\x00" in raw:
                    skipped.append(path)
                    continue
                self._read_cache[(self.view, path)] = raw.decode(
                    "utf-8", errors="replace",
                )
                kept.append(path)
            self._tracked_cache[key] = (list(kept), list(skipped))
            self.skipped_n += len(skipped)
            return kept, list(skipped)

    def _cat_file_batch(self, shas):
        if not shas:
            return {}
        payload = "".join(sha + "\n" for sha in shas).encode("ascii")
        proc = self._run_git(["cat-file", "--batch"], text=False, input=payload)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(err or "git cat-file failed")
        out = proc.stdout
        pos = 0
        result = {}
        for sha in shas:
            nl = out.find(b"\n", pos)
            if nl < 0:
                raise RuntimeError("truncated cat-file header")
            header = out[pos:nl].decode("ascii", errors="replace")
            pos = nl + 1
            parts = header.split()
            if len(parts) == 2 and parts[1] == "missing":
                raise RuntimeError(f"missing blob {parts[0]}")
            if len(parts) != 3:
                raise RuntimeError(f"unexpected cat-file header: {header!r}")
            got_sha, kind, size_text = parts
            if got_sha != sha:
                raise RuntimeError(f"cat-file sha mismatch: {got_sha}")
            if kind != "blob":
                raise RuntimeError(f"unexpected cat-file type: {kind}")
            try:
                size = int(size_text)
            except ValueError as exc:
                raise RuntimeError(f"bad cat-file size: {size_text!r}") from exc
            data = out[pos:pos + size]
            if len(data) != size:
                raise RuntimeError("truncated cat-file content")
            pos += size
            if out[pos:pos + 1] != b"\n":
                raise RuntimeError("missing newline after cat-file content")
            pos += 1
            result[sha] = data
        if pos != len(out):
            raise RuntimeError("trailing bytes after cat-file batch")
        return result

    def counter_view(self):
        return WorkspaceView(self)

    def ast(self, path):
        key = (self.view, path)
        if key in self._ast_cache:
            return self._ast_cache[key]
        try:
            tree = _ast.parse(self.read(path))
        except SyntaxError:
            self.unparseable_n += 1
            tree = None
        self._ast_cache[key] = tree
        return tree

    def git_grep(self, pattern, cached=False, head=False):
        args = ["grep", "-n", "-z", "-I", "-E"]
        if cached:
            args.append("--cached")
        args += ["-e", pattern]
        if head:
            args.append("HEAD")
        proc = self._run_git(args)
        if proc.returncode not in (0, 1):
            raise RuntimeError(proc.stderr.strip() or "git grep failed")
        hits = []
        for record in proc.stdout.split("\n"):
            if not record:
                continue
            # `git grep -n -z` emits `path\x00lineno\x00text` (both separators
            # are NUL), not `path\x00lineno:text`. Split on NUL, not ":".
            parts = record.split("\x00", 2)
            if len(parts) != 3:
                continue
            path, lineno, text = parts
            if head and path.startswith("HEAD:"):
                path = path[len("HEAD:"):]
            try:
                lineno_n = int(lineno)
            except ValueError:
                continue
            hits.append((path, lineno_n, text))
        return hits

    def commit_identity(self):
        if self.view == "HEAD":
            fmt = "%an%x00%ae%x00%cn%x00%ce%x00%s%x00%b"
            proc = self._run_git(["show", "-s", "--format=" + fmt, "HEAD"])
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or "git show failed")
            out = proc.stdout
            name, email, committer_name, committer_email, subject, body = out.split("\x00", 5)
            return {
                "name": name,
                "email": email,
                "committer_name": committer_name,
                "committer_email": committer_email,
                "subject": subject,
                "body": body,
            }
        name_proc = self._run_git(["config", "user.name"])
        if name_proc.returncode not in (0, 1):
            raise RuntimeError(name_proc.stderr.strip() or "git config failed")
        email_proc = self._run_git(["config", "user.email"])
        if email_proc.returncode not in (0, 1):
            raise RuntimeError(email_proc.stderr.strip() or "git config failed")
        return {
            "name": name_proc.stdout.strip(),
            "email": email_proc.stdout.strip(),
        }

    def git_log(self, rng=None, fmt="%H", extra=None):
        args = ["log", "--format=" + fmt, *(extra or ())]
        if rng is not None:
            args.append(rng)
        proc = self._run_git(args)
        if proc.returncode != 0:
            if rng is not None:
                raise RuntimeError(proc.stderr.strip() or "git log failed")
            # Unborn HEAD: verify fails with 1 and symbolic-ref resolves;
            # a corrupt ref fails symbolic-ref too, so it still raises.
            verify = self._run_git(["rev-parse", "--verify", "-q", "HEAD"])
            symref = self._run_git(["symbolic-ref", "-q", "HEAD"])
            if verify.returncode == 1 and symref.returncode == 0:
                return ""
            raise RuntimeError(proc.stderr.strip() or "git log failed")
        return proc.stdout

    def git_is_ancestor(self, rev):
        proc = self._run_git(["merge-base", "--is-ancestor", rev, "HEAD"])
        if proc.returncode == 0:
            return True
        if proc.returncode == 1:
            return False
        raise RuntimeError(proc.stderr.strip() or "git merge-base failed")

    def is_shallow(self):
        proc = self._run_git(["rev-parse", "--is-shallow-repository"])
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "git rev-parse failed")
        return proc.stdout.strip() == "true"

    def run(self, argv, cwd=None, env=None):
        return subprocess.run(
            argv,
            cwd=str(cwd) if cwd is not None else str(self.repo_root),
            env=env,
            capture_output=True,
            text=True,
        )

    def plugin_classes(self):
        """Installed ratch.checks entry points as a name-to-class mapping."""
        cached = getattr(self, "_plugin_classes_cache", None)
        if cached is None:
            from ratch.registry import discover
            cached = discover()
            self._plugin_classes_cache = cached
        return dict(cached)

    def now(self):
        return datetime.date.today()

    def _extract_rev_into(self, rev, dest):
        proc = self._run_git(["archive", rev], text=False)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(err or f"git archive failed for {rev}")
        _extract_archive(proc.stdout, dest)

    def tmp_tree_at(self, rev):
        """Extract a revision's tree into a fresh temp directory."""
        dest = pathlib.Path(tempfile.mkdtemp(prefix="ratch-tree-"))
        self._extract_rev_into(rev, dest)
        return dest

    def tmp_tree(self):
        dest = pathlib.Path(tempfile.mkdtemp(prefix="ratch-tree-"))
        if self.view == "worktree":
            proc = self._run_git(["ls-files", "-z"])
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or "git ls-files failed")
            for path in proc.stdout.split("\x00"):
                if not path:
                    continue
                try:
                    data = (self.repo_root / path).read_bytes()
                except (FileNotFoundError, IsADirectoryError):
                    continue
                target = dest / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        elif self.view == "index":
            proc = self._run_git(
                ["checkout-index", "-a", "--prefix=" + str(dest) + "/"],
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    proc.stderr.strip() or "git checkout-index failed",
                )
        else:
            self._extract_rev_into("HEAD", dest)
        return dest


class WorkspaceView:
    """One check's counter view over a shared Workspace cache.

    Reads, git calls and caches delegate to the parent; skipped and
    unparseable paths belong to this view, so one check's evidence never
    becomes another check's count.
    """

    def __init__(self, parent):
        self._parent = parent
        self._skipped = set()
        self._unparseable = set()

    def __getattr__(self, name):
        return getattr(self._parent, name)

    @property
    def skipped_n(self):
        return len(self._skipped)

    @property
    def unparseable_n(self):
        return len(self._unparseable)

    @property
    def unparseable_paths(self):
        return tuple(sorted(self._unparseable))

    def tracked_files(self, glob=None):
        kept, skipped = self._parent._tracked_entries(glob)
        self._skipped.update(skipped)
        return list(kept)

    def ast(self, path):
        tree = self._parent.ast(path)
        if tree is None:
            self._unparseable.add(path)
        return tree
