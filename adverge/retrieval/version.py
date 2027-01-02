# adverge/retrieval/version.py
"""One version string for the retrieval capability. It MUST equal the version in
`native-gui/window/tauri.conf.json`, which the desktop build reads."""

VERSION = "9.10.118"


def version() -> str:
    """The one accessor, so the CLI reads a function rather than a bare name."""
    return VERSION
