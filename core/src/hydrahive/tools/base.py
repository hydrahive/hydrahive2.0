from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable


@dataclass
class ToolContext:
    """Runtime context every tool gets — caller (Runner) builds this."""
    session_id: str
    agent_id: str
    user_id: str
    workspace: Path
    config: dict = field(default_factory=dict)
    project_id: str | None = None  # Aktives Projekt — Memory-Tools nutzen dies als Default-Filter
    current_user_input: str | None = None  # Vertrauenswürdig: ausschließlich vom Runner gesetzt
    current_user_turn_id: str | None = None  # ID der vom Runner persistierten User-Nachricht
    # Herkunft des Laufs (runner/_run_origin.py): chat | delegation | handoff | other.
    # Nur vom Runner gesetzt; ask_agent entscheidet daran über Hintergrund-Modus.
    origin: str = "other"
    origin_depth: int = 0
    # Kommunikationskanal des Laufs (sessions.channel) oder None für Web/intern. Nur vom Runner gesetzt;
    # Vault-Werkzeuge liefern bei gesetztem Kanal nie Daten (vault/agent_gate.py).
    channel: str | None = None


@dataclass
class ToolResult:
    success: bool
    output: Any = None
    error: str | None = None
    metadata: dict = field(default_factory=dict)
    result_type: str = "text"  # "text" | "image_url" | "audio_url" | "video_url"

    @classmethod
    def ok(cls, output: Any = None, result_type: str = "text", **metadata: Any) -> "ToolResult":
        return cls(success=True, output=output, result_type=result_type, metadata=metadata)

    @classmethod
    def fail(cls, error: str, **metadata: Any) -> "ToolResult":
        return cls(success=False, error=error, metadata=metadata)

    def to_llm(self, max_chars: int = 0) -> str:
        """Render the result as text for the LLM. max_chars nutzt nur shell_exec (Kürzung je Strom, Marken bleiben)."""
        if self.metadata.get("llm_format") == "shell" and isinstance(self.output, dict):
            from hydrahive.tools._shell_output import render  # Klartext statt JSON (shell_exec)
            text = render(self.output, max_chars)
            return text if self.success else f"FEHLER: {self.error}\n{text}"
        if not self.success:
            return f"FEHLER: {self.error}"
        if self.output is None:
            return "OK"
        if isinstance(self.output, str):
            return self.output
        import json
        return json.dumps(self.output, indent=2, ensure_ascii=False)


ExecuteFn = Callable[[dict, ToolContext], Awaitable[ToolResult]]


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    execute: ExecuteFn
    category: str = "other"
    prompt_hint: str = ""
    module_id: str = ""  # gesetzt beim Registrieren von Modul-Tools (access-groups §9)
