from __future__ import annotations
import logging
import mimetypes
from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from hydrahive.api.middleware.auth import require_auth
from hydrahive.api.middleware.errors import coded
from hydrahive.agents import config as agents_config
from hydrahive.agents._paths import ensure_workspace
from hydrahive.workspace._paths import resolve_in_workspace, WorkspacePathError
from hydrahive.workspace._tree import list_dir, read_file, write_file
from hydrahive.workspace import _git_status as gs

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workspace", tags=["workspace"])


def _root_for(agent_id: str, auth: tuple[str, str]):
    username, role = auth
    agent = agents_config.get(agent_id)
    # 404 (nicht 403) wenn fremd — Existenz fremder Agents nicht leaken
    if not agent or (role != "admin" and agent.get("owner") != username):
        raise coded(status.HTTP_404_NOT_FOUND, "agent_not_found")
    return ensure_workspace(agent)


@router.get("/tree")
def get_tree(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
    path: str = Query(""),
) -> list[dict]:
    root = _root_for(agent_id, auth)
    try:
        abs_path = resolve_in_workspace(root, path)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    try:
        return list_dir(abs_path)
    except NotADirectoryError:
        raise coded(status.HTTP_400_BAD_REQUEST, "not_a_directory")
    except FileNotFoundError:
        raise coded(status.HTTP_404_NOT_FOUND, "path_not_found")


@router.get("/file")
def get_file(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
    path: str = Query(...),
) -> dict:
    root = _root_for(agent_id, auth)
    try:
        abs_path = resolve_in_workspace(root, path)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    try:
        return {"path": path, "content": read_file(abs_path)}
    except FileNotFoundError:
        raise coded(status.HTTP_404_NOT_FOUND, "file_not_found")
    except ValueError:
        raise coded(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file_too_large")


class WriteBody(BaseModel):
    agent_id: str
    path: str
    content: str


@router.put("/file")
def put_file(
    body: WriteBody,
    auth: Annotated[tuple[str, str], Depends(require_auth)],
) -> dict:
    root = _root_for(body.agent_id, auth)
    try:
        abs_path = resolve_in_workspace(root, body.path)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    try:
        write_file(abs_path, body.content)
    except ValueError:
        raise coded(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file_too_large")
    return {"ok": True}


@router.get("/raw")
def get_raw(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
    path: str = Query(...),
) -> FileResponse:
    """Rohe Datei-Bytes (für Bild/Video/Audio-Viewer + Download)."""
    root = _root_for(agent_id, auth)
    try:
        abs_path = resolve_in_workspace(root, path)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    if not abs_path.is_file():
        raise coded(status.HTTP_404_NOT_FOUND, "file_not_found")
    media_type = mimetypes.guess_type(abs_path.name)[0] or "application/octet-stream"
    # Workspace-Inhalt ist untrusted (Agenten schreiben autonom). Stored-XSS-Schutz
    # für aktiv renderbare Typen (SVG/HTML): FileResponse(filename=) setzt bereits
    # Content-Disposition: attachment; zusätzlich sandbox-CSP + nosniff. Direkte
    # Navigation wird damit sandboxed/heruntergeladen statt mit Scripts gerendert;
    # der Viewer holt die Bytes per Blob-Fetch und behält so den echten Content-Type.
    headers = {
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "X-Content-Type-Options": "nosniff",
    }
    return FileResponse(abs_path, media_type=media_type, filename=abs_path.name, headers=headers)


def _repo_path(agent_id: str, auth: tuple[str, str], repo: str):
    """Workspace-Root (owner-checked) → konkretes Repo-Verzeichnis."""
    root = _root_for(agent_id, auth)
    repo_path = gs.resolve_repo(root, repo)
    if repo_path is None:
        raise coded(status.HTTP_404_NOT_FOUND, "repo_not_found")
    return repo_path


@router.get("/git/repos")
def git_repos(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
) -> list[dict]:
    root = _root_for(agent_id, auth)
    return gs.list_repos(root)


@router.get("/git/status")
def git_status(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
    repo: str = Query(gs.ROOT_REPO),
) -> dict:
    return gs.status(_repo_path(agent_id, auth, repo))


@router.get("/git/diff")
def git_diff(
    auth: Annotated[tuple[str, str], Depends(require_auth)],
    agent_id: str = Query(...),
    file: str = Query(...),
    repo: str = Query(gs.ROOT_REPO),
) -> dict:
    repo_path = _repo_path(agent_id, auth, repo)
    try:
        resolve_in_workspace(repo_path, file)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    return {"diff": gs.diff(repo_path, file)}


class StageBody(BaseModel):
    agent_id: str
    file: str
    staged: bool
    repo: str = gs.ROOT_REPO


@router.post("/git/stage")
def git_stage(
    body: StageBody,
    auth: Annotated[tuple[str, str], Depends(require_auth)],
) -> dict:
    repo_path = _repo_path(body.agent_id, auth, body.repo)
    try:
        resolve_in_workspace(repo_path, body.file)
    except WorkspacePathError:
        raise coded(status.HTTP_403_FORBIDDEN, "path_outside_workspace")
    try:
        gs.stage(repo_path, body.file, body.staged)
    except RuntimeError as e:
        logger.warning("git stage fehlgeschlagen (%s): %s", body.file, e)
        raise coded(status.HTTP_400_BAD_REQUEST, "git_stage_failed")
    return {"ok": True}


class CommitBody(BaseModel):
    agent_id: str
    message: str
    repo: str = gs.ROOT_REPO


@router.post("/git/commit")
def git_commit(
    body: CommitBody,
    auth: Annotated[tuple[str, str], Depends(require_auth)],
) -> dict:
    if not body.message.strip():
        raise coded(status.HTTP_400_BAD_REQUEST, "empty_message")
    repo_path = _repo_path(body.agent_id, auth, body.repo)
    try:
        return {"sha": gs.commit(repo_path, body.message)}
    except RuntimeError as e:
        logger.warning("git commit fehlgeschlagen: %s", e)
        raise coded(status.HTTP_400_BAD_REQUEST, "git_commit_failed")
