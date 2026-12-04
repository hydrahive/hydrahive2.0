from __future__ import annotations
import json, re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from hydrahive.modules._agent_areas import parse_agent_areas
from hydrahive.modules._manifest_caps import CapabilitySpec, parse_capabilities
from hydrahive.modules._manifest_sensitive import parse_sensitive_tools
from hydrahive.modules._manifest_templates import parse_templates

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_CORE_VERSION_RE = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")
# Feste Rückfallanforderung für alte Manifeste, nicht die laufende Core-Version.
_LEGACY_MIN_CORE_VERSION = "2.0.0"


class ManifestError(Exception): ...


def _core_version_segments(value: object) -> tuple[int, int, int]:
    match = _CORE_VERSION_RE.fullmatch(value) if isinstance(value, str) else None
    if match:
        major, minor, patch = match.groups()
        try:
            return int(major), int(minor), int(patch)
        except ValueError:
            pass  # Auch überlange Ziffernfolgen sind Manifestfehler.
    raise ManifestError(
        "manifest.json: ungültiges min_core_version; erwartet: X.Y.Z (drei ganze Zahlen) / "
        "invalid min_core_version; expected X.Y.Z (three integers)"
    )


def _persistent_paths(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ManifestError("manifest.json: 'persistent_paths' muss eine Liste sein")
    patterns: list[str] = []
    for pattern in value:
        if not isinstance(pattern, str) or not pattern:
            raise ManifestError("manifest.json: 'persistent_paths' enthält kein gültiges Glob-Pattern")
        parts = pattern.split("/")
        posix_path = PurePosixPath(pattern)
        windows_path = PureWindowsPath(pattern)
        if (
            "\\" in pattern
            or "\x00" in pattern
            or posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or any(part in ("", ".", "..") for part in parts)
        ):
            raise ManifestError(
                f"manifest.json: ungültiges relatives persistent_paths-Pattern {pattern!r}"
            )
        patterns.append(pattern)
    return tuple(patterns)


@dataclass(frozen=True)
class ModuleManifest:
    id: str
    name: str
    version: str
    description: str = ""
    icon: str = "Boxes"
    nav_group: str = "working"
    permissions: tuple[str, ...] = ()
    has_service: bool = False
    default_agent_tools: bool = False
    min_core_version: str = _LEGACY_MIN_CORE_VERSION
    dependencies: tuple[str, ...] = ()
    persistent_paths: tuple[str, ...] = ()
    capabilities: tuple[CapabilitySpec, ...] = ()
    # Werkzeuge, die eine Sitzung sensibel machen: ((werkzeug, stufe), ...) – knowledge-spaces.md §2.1
    sensitive_tools: tuple[tuple[str, str], ...] = ()
    # Vault-Bereich: Oberflächen-Routen nur nach Vault-PIN (docs/specs/vault.md §4.1)
    vault: bool = False
    # Eigene Agenten-Templates ((id, label, base), …) – Plan E5 agent-templates
    templates: tuple[tuple[str, str, str], ...] = ()
    # Bereiche für den Agenten-Editor (docs/specs/agent-bereiche.md 4.1): Zuordnung oder neuer Bereich
    agent_areas: tuple[dict, ...] = ()

    def requires_newer_core(self, installed: str) -> bool:
        return _core_version_segments(self.min_core_version) > _core_version_segments(installed)

    @classmethod
    def load(cls, path: Path) -> "ModuleManifest":
        try:
            d = json.loads(Path(path).read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise ManifestError(f"manifest.json nicht lesbar: {e}") from e
        for key in ("id", "name", "version"):
            if not d.get(key):
                raise ManifestError(f"manifest.json: Pflichtfeld '{key}' fehlt")
        if not _ID_RE.match(d["id"]):
            raise ManifestError(f"manifest.json: ungültige id {d['id']!r} (nur a-z0-9-)")
        min_core_version = d.get("min_core_version", _LEGACY_MIN_CORE_VERSION)
        _core_version_segments(min_core_version)
        return cls(
            id=d["id"], name=d["name"], version=str(d["version"]),
            description=str(d.get("description", "")),
            icon=d.get("icon", "Boxes"), nav_group=d.get("nav_group", "working"),
            permissions=tuple(d.get("permissions", [])),
            has_service=bool(d.get("has_service", False)),
            default_agent_tools=bool(d.get("default_agent_tools", False)),
            min_core_version=min_core_version,
            dependencies=tuple(d.get("dependencies", [])),
            persistent_paths=_persistent_paths(d.get("persistent_paths", [])),
            capabilities=parse_capabilities(d["id"], d.get("capabilities"), ManifestError),
            sensitive_tools=parse_sensitive_tools(d.get("sensitive_tools"), ManifestError),
            vault=d.get("vault", False) is True,
            templates=parse_templates(d.get("templates"), ManifestError),
            agent_areas=parse_agent_areas(d.get("agent_areas"), ManifestError),
        )
