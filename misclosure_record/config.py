"""The record's settings and its entries.

Every command loads entries through `load_entries`, which refuses an entry
for another owner's repository unless it names the issue or pull request
where that repository's maintainers were told.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent

ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
TRACK = re.compile(r"^(release|main|pinned)$")
REPO = re.compile(r"^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)$")
TOLD = re.compile(r"^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)/(issues|pull)/[0-9]+$")
SHA = re.compile(r"^[0-9a-f]{40}$")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    owner: str
    misclosure_repository: str
    misclosure_commit: str
    python: str
    days: int


@dataclass(frozen=True)
class Track:
    name: str
    package: str | None = None
    install: tuple[str, ...] = ()
    commit: str | None = None
    setup: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    repository: str
    told: str | None
    python: str
    cases: str
    env: dict[str, str]
    versions: tuple[str, ...]
    version_commands: dict[str, tuple[str, ...]]
    tracks: dict[str, Track]
    timeout_minutes: int
    needs: tuple[str, ...] = field(default=())
    held: bool = False


def _require(data: dict[str, Any], key: str, kind: type, where: str) -> Any:
    if key not in data:
        raise ConfigError(f"{where}: `{key}` is missing")
    value = data[key]
    if not isinstance(value, kind):
        raise ConfigError(f"{where}: `{key}` must be a {kind.__name__}")
    return value


def load_settings(root: Path = ROOT) -> Settings:
    data = yaml.safe_load((root / "record.yaml").read_text())
    m = _require(data, "misclosure", dict, "record.yaml")
    repo = _require(m, "repository", str, "record.yaml misclosure")
    commit = _require(m, "commit", str, "record.yaml misclosure")
    if not SHA.match(commit):
        raise ConfigError("record.yaml: misclosure.commit must be a full commit hash")
    return Settings(
        owner=_require(data, "owner", str, "record.yaml"),
        misclosure_repository=repo,
        misclosure_commit=commit,
        python=str(_require(data, "python", str, "record.yaml")),
        days=int(_require(data, "days", int, "record.yaml")),
    )


def check_told(repository: str, told: str | None, owner: str, where: str) -> None:
    """Refuse an entry for another owner's repository that does not say where it was told."""
    repo = REPO.match(repository)
    if not repo:
        raise ConfigError(f"{where}: `repository` must be https://github.com/OWNER/NAME")
    if repo.group(1).lower() == owner.lower():
        return
    if not told:
        raise ConfigError(
            f"{where}: {repository} is not owned by {owner}; `told` must name the issue "
            "or pull request where its maintainers were told"
        )
    t = TOLD.match(told)
    if not t:
        raise ConfigError(f"{where}: `told` must be a GitHub issue or pull request URL")
    if (t.group(1).lower(), t.group(2).lower()) != (repo.group(1).lower(), repo.group(2).lower()):
        raise ConfigError(f"{where}: `told` must be an issue or pull request in {repository}")


def parse_entry(data: dict[str, Any], settings: Settings, where: str) -> Entry:
    eid = _require(data, "id", str, where)
    if not ID.match(eid):
        raise ConfigError(f"{where}: `id` must match {ID.pattern}")
    repository = _require(data, "repository", str, where)
    told = data.get("told")
    check_told(repository, told, settings.owner, where)
    tracks: dict[str, Track] = {}
    for name, t in _require(data, "tracks", dict, where).items():
        if not TRACK.match(name):
            raise ConfigError(f"{where}: track `{name}` must be release, main or pinned")
        t = t or {}
        commit = t.get("commit")
        if name == "pinned" and not (isinstance(commit, str) and SHA.match(commit)):
            raise ConfigError(f"{where}: the pinned track needs a full `commit`")
        if name in ("release", "main") and not isinstance(t.get("package"), str):
            raise ConfigError(f"{where}: track `{name}` needs `package`")
        tracks[name] = Track(
            name=name,
            package=t.get("package"),
            install=tuple(str(x) for x in t.get("install", [])),
            commit=commit,
            setup=tuple(tuple(str(a) for a in step) for step in t.get("setup", [])),
        )
    if not tracks:
        raise ConfigError(f"{where}: no tracks")
    return Entry(
        id=eid,
        name=_require(data, "name", str, where),
        repository=repository,
        told=told,
        python=str(_require(data, "python", str, where)),
        cases=_require(data, "cases", str, where),
        env={str(k): str(v) for k, v in (data.get("env") or {}).items()},
        versions=tuple(str(v) for v in data.get("versions", [])),
        version_commands={
            str(k): tuple(str(a) for a in v)
            for k, v in (data.get("version_commands") or {}).items()
        },
        tracks=tracks,
        timeout_minutes=int(data.get("timeout_minutes", 30)),
        needs=tuple(str(n) for n in data.get("needs", [])),
        held=_held(data, where),
    )


def _held(data: dict[str, Any], where: str) -> bool:
    held = data.get("held", False)
    if not isinstance(held, bool):
        raise ConfigError(f"{where}: `held` must be true or false")
    return held


def load_entries(
    root: Path = ROOT, settings: Settings | None = None, include_held: bool = False
) -> list[Entry]:
    """The entries, checked. A held entry is checked and then left out: no plan, no
    job, no record and no section on the page."""
    settings = settings or load_settings(root)
    entries = []
    for path in sorted((root / "entries").glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        entry = parse_entry(data, settings, path.name)
        if f"{entry.id}.yaml" != path.name:
            raise ConfigError(f"{path.name}: the file name must be the entry id")
        if entry.held and not include_held:
            continue
        entries.append(entry)
    return entries


def expected_tracks(entries: list[Entry]) -> list[tuple[str, str]]:
    return [(e.id, t) for e in entries for t in e.tracks]
