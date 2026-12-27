"""No-external-font-cdn check."""
from __future__ import annotations

from ratch import rules

from ratch.check import Plant
from ratch.result import Finding, Result, verdict
from ratch.testing import FakeWorkspace

_CDNS = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "typekit.net",
)
_WEB = (".html", ".css", ".js")


class NoExternalFontCdn:
    """Forbid hosted webfont CDNs in shipped HTML/CSS/JS.

    Rule:
        Tracked .html/.css/.js files must not contain known font-CDN
        host substrings.

    Why:
        A remote font fetch is a privacy and availability leak; fonts
        must be served from the same origin.

    Proven in:
        Shipped HTML/CSS/JS serves fonts locally, not from a webfont
        CDN.

    Not this:
        Not a ban on local @font-face. Not a scan of markdown prose.
    """

    id = "no-external-font-cdn"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface

    def _state(self, findings, examined_n):
        return verdict(
            findings, examined_n, self.min_surface, not_applicable=True,
        )

    def config(self):
        return {}

    def check(self, ws):
        findings = []
        examined_n = 0
        for path in ws.tracked_files():
            if not path.endswith(_WEB):
                continue
            examined_n += 1
            lines = ws.read(path).splitlines()
            for cdn in _CDNS:
                lineno = next(
                    (i for i, line in enumerate(lines, start=1)
                     if cdn in line),
                    None,
                )
                if lineno is not None:
                    findings.append(
                        Finding(self.id, path, cdn, line=lineno,
                                message=f"font cdn: {cdn}")
                    )
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n, findings=findings,
        )

    def plants(self, ws):
        host = "fonts.googleapis.com"
        yield Plant(
            label="google-fonts",
            planted_ws=FakeWorkspace(
                files={"static/x.css": f"@import url(https://{host}/css);\n"}
            ),
            expected=(self.id, "static/x.css", host),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={"static/x.css": "body { font-family: sans-serif; }\n"})
