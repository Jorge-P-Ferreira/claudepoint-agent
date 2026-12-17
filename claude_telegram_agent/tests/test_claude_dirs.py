from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from claude_telegram_agent import claude_dirs, claude_session


@pytest.fixture
def laptop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("Projects/Mine", "Projects/Work/api", "Projects/Workshop", "personal", "other"):
        (tmp_path / name).mkdir(parents=True)
    monkeypatch.setattr(claude_dirs, "rules_path", lambda: tmp_path / "claude_dirs.toml")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return tmp_path


def _write_rules(root: Path, extra: str = "") -> None:
    (root / "claude_dirs.toml").write_text(
        f"default = '{root / 'personal'}'\n[paths]\n'{root / 'Projects/Work'}' = ''\n{extra}",
        encoding="utf-8",
    )


def test_no_rules_file_changes_nothing(laptop: Path) -> None:
    assert claude_dirs.session_env(str(laptop / "Projects/Mine")) == {}


@pytest.mark.parametrize("project", ["Mine", "Workshop"])
def test_default_applies_outside_the_listed_paths(laptop: Path, project: str) -> None:
    _write_rules(laptop)
    env = claude_dirs.session_env(str(laptop / "Projects" / project))
    assert env == {"CLAUDE_CONFIG_DIR": str(laptop / "personal")}


@pytest.mark.parametrize("project", ["Work", "Work/api"])
def test_empty_value_uses_the_standard_location(
    laptop: Path, project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_rules(laptop)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(laptop / "personal"))
    assert claude_dirs.session_env(str(laptop / "Projects" / project)) == {}
    assert "CLAUDE_CONFIG_DIR" not in claude_dirs.os.environ


def test_deepest_path_wins(laptop: Path) -> None:
    _write_rules(laptop, f"'{laptop / 'Projects/Work/api'}' = '{laptop / 'other'}'\n")
    env = claude_dirs.session_env(str(laptop / "Projects/Work/api"))
    assert env == {"CLAUDE_CONFIG_DIR": str(laptop / "other")}


@pytest.mark.parametrize("rules", ["default = ", "default = 3", "default = '/no/such/folder'"])
def test_unusable_rules_raise_instead_of_falling_back(laptop: Path, rules: str) -> None:
    (laptop / "claude_dirs.toml").write_text(rules, encoding="utf-8")
    with pytest.raises(claude_dirs.ClaudeDirError):
        claude_dirs.session_env(str(laptop / "Projects/Mine"))


async def test_connect_passes_the_env_to_the_sdk(
    laptop: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_rules(laptop)
    seen: list[Any] = []

    class _FakeClient:
        def __init__(self, options: Any) -> None:
            seen.append(options)

        async def connect(self) -> None:
            return None

    monkeypatch.setattr(claude_session, "ClaudeSDKClient", _FakeClient)
    await claude_session.ClaudeSession().connect(cwd=str(laptop / "Projects/Mine"), mode="plan")
    assert seen[0].env == {"CLAUDE_CONFIG_DIR": str(laptop / "personal")}
