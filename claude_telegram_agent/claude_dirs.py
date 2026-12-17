"""Which Claude config folder (so: which Claude account) a session runs under.

Optional, for a laptop with more than one login. Rules live in `claude_dirs.toml`, next
to `config.toml` but separate from it because `pair`/`unpair` rewrite or delete that one:

    default = "~/.claude-personal"

    [paths]
    "~/Projects/Work" = ""        # this folder and everything inside it

A value is the `CLAUDE_CONFIG_DIR` to use; `""` means Claude Code's standard location
with the variable unset (not the same as setting it to `~/.claude`, which also moves
where `.claude.json` is read from). The deepest matching path wins. The file is read on
every connect, so edits apply to the next session without a restart.

No file: sessions inherit the agent's own environment. A broken file or a missing config
folder raises instead of falling back, since falling back would silently use (and bill)
the wrong account; `daemon._dispatch_cmd` reports the error to the phone.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from . import config

RULES_FILENAME = "claude_dirs.toml"
ENV_VAR = "CLAUDE_CONFIG_DIR"


class ClaudeDirError(Exception):
    """`claude_dirs.toml` can't be applied; `str(exc)` is shown on the phone."""


def rules_path() -> Path:
    return config.config_path().parent / RULES_FILENAME


def _depth_if_inside(folder: Path, cwd: Path) -> int | None:
    """Depth of `folder` if `cwd` is it or inside it. Compares by file identity, so case
    differences on macOS/Windows and symlinks don't cause a miss."""
    if not folder.exists():
        return None
    for candidate in (cwd, *cwd.parents):
        if candidate.exists() and candidate.samefile(folder):
            return len(candidate.parts)
    return None


def session_env(cwd: str) -> dict[str, str]:
    """Environment overrides for a session in `cwd`."""
    path = rules_path()
    if not path.exists():
        return {}
    try:
        rules = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ClaudeDirError(f"Can't read {path}: {exc}") from exc

    chosen = rules.get("default", "")
    paths = rules.get("paths", {})
    if not isinstance(paths, dict) or not all(
        isinstance(value, str) for value in (chosen, *paths.values())
    ):
        raise ClaudeDirError(f"{path}: `default` and every `[paths]` value must be text.")

    resolved = Path(cwd).expanduser().resolve()
    best = -1
    for folder, config_dir in paths.items():
        depth = _depth_if_inside(Path(folder).expanduser().resolve(), resolved)
        if depth is not None and depth > best:
            best, chosen = depth, config_dir

    if not chosen:
        # The SDK merges overrides onto our own environment and can't unset a variable,
        # so drop an inherited one here (e.g. `run` started from a Claude Code shell).
        os.environ.pop(ENV_VAR, None)
        return {}
    target = Path(chosen).expanduser()
    if not target.is_dir():
        raise ClaudeDirError(f"Claude config folder {target} (from {path}) doesn't exist.")
    return {ENV_VAR: str(target)}
