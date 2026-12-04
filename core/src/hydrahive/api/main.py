from __future__ import annotations

import logging
import os

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from hydrahive._version import __version__
from hydrahive.api.lifespan import lifespan
from hydrahive.api.middleware.upload_limit import ChatUploadLimitMiddleware
from hydrahive.api.routes._agentlink_dashboard import router as agentlink_dashboard_router
from hydrahive.api.routes.agentlink import router as agentlink_router
from hydrahive.api.routes.agents import router as agents_router
from hydrahive.api.routes.agent_areas import agent_router as agent_areas_agent_router
from hydrahive.api.routes.agent_areas import audit_router as agent_areas_audit_router
from hydrahive.api.routes.agent_areas import router as agent_areas_router
from hydrahive.api.routes.agent_tool_pools import router as agent_tool_pools_router
from hydrahive.api.routes.admin_tool_categories import router as admin_tool_categories_router
from hydrahive.api.routes.catalog_metrics import router as catalog_metrics_router
from hydrahive.api.routes.agent_activity import router as agent_activity_router
from hydrahive.api.routes.agent_memory import router as agent_memory_router
from hydrahive.api.routes.agent_knowledge import router as agent_knowledge_router
from hydrahive.api.routes.workspace import router as workspace_router
from hydrahive.api.routes.analytics import router as analytics_router
from hydrahive.api.routes.harness_doctor import router as harness_doctor_router
from hydrahive.api.routes.auth import router as auth_router
from hydrahive.api.routes.backup import router as backup_router
from hydrahive.api.routes.browser import router as browser_router
from hydrahive.api.routes.migration import router as migration_router
from hydrahive.api.routes.buddy import router as buddy_router
from hydrahive.api.routes.buddy_sessions import router as buddy_sessions_router
from hydrahive.api.routes.helpdesk import router as helpdesk_router
from hydrahive.api.routes.helpdesk_report import router as helpdesk_report_router
from hydrahive.api.routes.butler import router as butler_router
from hydrahive.api.routes._butler_registry import router as butler_registry_router
from hydrahive.api.routes.files import router as files_router
from hydrahive.api.routes.communication import router as communication_router
from hydrahive.api.routes.communication_whatsapp import router as communication_whatsapp_router
from hydrahive.api.routes.communication_discord import router as communication_discord_router
from hydrahive.api.routes.container_console import router as container_console_router
from hydrahive.api.routes.containers import router as containers_router
from hydrahive.api.routes.compute_agent import router as compute_agent_router
from hydrahive.api.routes.compute_channel import router as compute_channel_router
from hydrahive.api.routes.compute_game_jobs import router as compute_game_jobs_router
from hydrahive.api.routes.compute_game_resources import router as compute_game_resources_router
from hydrahive.api.routes.compute_jobs import router as compute_jobs_router
from hydrahive.api.routes.compute_nodes import router as compute_nodes_router
from hydrahive.api.routes.credentials import router as credentials_router
from hydrahive.api.routes.research_apis import router as research_apis_router
from hydrahive.api.routes.extensions import router as extensions_router
from hydrahive.api.routes.dashboard import router as dashboard_router
from hydrahive.api.routes.datamining import router as datamining_router
from hydrahive.api.routes.datamining_fulltext import router as datamining_fulltext_router
from hydrahive.api.routes.datamining_issues import router as datamining_issues_router
from hydrahive.api.routes.datamining_stats import router as datamining_stats_router
from hydrahive.api.routes.datamining_transfer import router as datamining_transfer_router
from hydrahive.api.routes.external_instances import router as external_instances_router
from hydrahive.api.routes.llm import router as llm_router
from hydrahive.api.routes.agent_templates import router as agent_templates_router
from hydrahive.api.routes.media_backends import router as media_backends_router
from hydrahive.api.routes.llm_catalog import router as llm_catalog_router
from hydrahive.api.routes.llm_catalog_ollama import router as llm_catalog_ollama_router
from hydrahive.api.routes.llm_oauth import router as llm_oauth_router
from hydrahive.api.routes.mcp import router as mcp_router
from hydrahive.api.routes.me_preferences import router as me_preferences_router
from hydrahive.api.routes.setup import router as setup_router
from hydrahive.api.routes.plugins import router as plugins_router
from hydrahive.api.routes.projects import router as projects_router
from hydrahive.api.routes.projects_info import router as projects_info_router
from hydrahive.api.routes.projects_files import router as projects_files_router
from hydrahive.api.routes.projects_files_write import router as projects_files_write_router
from hydrahive.api.routes.media_projects import router as media_projects_router
from hydrahive.api.routes.media_prompts import router as media_prompts_router
from hydrahive.api.routes.media_assets import router as media_assets_router
from hydrahive.api.routes.code_graph import router as code_graph_router
from hydrahive.api.routes.media_workspace import router as media_workspace_router
from hydrahive.api.routes.projects_git import router as projects_git_router
from hydrahive.api.routes.projects_preview import gate_router as projects_preview_gate_router
from hydrahive.api.routes.projects_preview import router as projects_preview_router
from hydrahive.api.routes.projects_samba import router as projects_samba_router
from hydrahive.api.routes.projects_webhook import router as projects_webhook_router
from hydrahive.api.routes.projects_servers import router as projects_servers_router
from hydrahive.api.routes.projects_linked import router as projects_linked_router
from hydrahive.api.routes.projects_mounts import router as projects_mounts_router
from hydrahive.api.routes.smbmounts import router as smbmounts_router
from hydrahive.api.routes.sessions import router as sessions_router
from hydrahive.api.routes.scheduled_tasks import router as scheduled_tasks_router
from hydrahive.api.routes.skills import router as skills_router
from hydrahive.api.routes.stt import router as stt_router
from hydrahive.api.routes.system import router as system_router
from hydrahive.api.routes.system_admin import router as system_admin_router
from hydrahive.api.routes.system_bridge import router as system_bridge_router
from hydrahive.api.routes.system_local_media import router as system_local_media_router
from hydrahive.api.routes.system_blender import router as system_blender_router
from hydrahive.api.routes.system_addons import router as system_addons_router
from hydrahive.api.routes.system_samba import router as system_samba_router
from hydrahive.api.routes.archive import router as archive_router
from hydrahive.api.routes.archive_location import router as archive_location_router
from hydrahive.api.routes.archive_remote import router as archive_remote_router
from hydrahive.api.routes.system_settings import router as system_settings_router
from hydrahive.api.routes.tailscale import router as tailscale_router
from hydrahive.api.routes.tts import router as tts_router
from hydrahive.api.routes.zahnfee import router as zahnfee_router
from hydrahive.api.routes.users import router as users_router
from hydrahive.api.routes.vault import router as vault_router
from hydrahive.vault.gate import require_vault_unlocked
from hydrahive.api.routes.access_groups import router as access_groups_router
from hydrahive.api.routes.access_grants import router as access_grants_router
from hydrahive.api.routes.access_me import router as access_me_router
from hydrahive.access.deps import require_capability
from hydrahive.api.routes.federation import router as federation_router
from hydrahive.api.routes.federation_catalog import router as federation_catalog_router
from hydrahive.api.routes.federation_catalog_view import router as federation_catalog_view_router
from hydrahive.api.routes.federation_peers import router as federation_peers_router
from hydrahive.api.routes.peering import router as peering_router
from hydrahive.api.routes.streaming import router as streaming_router
from hydrahive.api.routes.teamchat import router as teamchat_router
from hydrahive.api.routes.prompt_archive import router as prompt_archive_router
from hydrahive.api.routes.modules import router as modules_admin_router
from hydrahive.api.routes.vms import router as vms_router
from hydrahive.api.version import current_status
from hydrahive import modules as _modules

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_DOCS_ENABLED = os.environ.get("HH_ENABLE_DOCS", "").lower() in ("1", "true", "yes")

app = FastAPI(
    title="HydraHive2",
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs" if _DOCS_ENABLED else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if _DOCS_ENABLED else None,
)

_cors_origins_env = os.environ.get("HH_CORS_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_origins_env.split(",") if o.strip()]
    if _cors_origins_env
    else ["http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:5173"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(ChatUploadLimitMiddleware)

app.include_router(agentlink_router)
app.include_router(agentlink_dashboard_router)
app.include_router(auth_router)
app.include_router(backup_router)
app.include_router(browser_router)
app.include_router(archive_router)
app.include_router(archive_location_router)
app.include_router(archive_remote_router)
app.include_router(migration_router)
app.include_router(users_router)
app.include_router(access_groups_router)
app.include_router(access_grants_router)
app.include_router(access_me_router)
app.include_router(agents_router)
app.include_router(agent_tool_pools_router)
app.include_router(agent_areas_router)
app.include_router(agent_areas_agent_router)
app.include_router(agent_areas_audit_router)
app.include_router(admin_tool_categories_router)
app.include_router(catalog_metrics_router)
app.include_router(agent_activity_router)
app.include_router(agent_knowledge_router)
app.include_router(workspace_router)
app.include_router(external_instances_router)
app.include_router(agent_memory_router)
app.include_router(analytics_router)
app.include_router(harness_doctor_router)
app.include_router(communication_router)
app.include_router(communication_whatsapp_router)
app.include_router(communication_discord_router)
app.include_router(llm_router)
app.include_router(agent_templates_router)
app.include_router(media_backends_router)
app.include_router(llm_catalog_router)
app.include_router(llm_catalog_ollama_router)
app.include_router(llm_oauth_router)
app.include_router(mcp_router)
app.include_router(me_preferences_router)
app.include_router(setup_router)
app.include_router(plugins_router)
app.include_router(projects_router)
app.include_router(projects_info_router)
app.include_router(projects_linked_router)
app.include_router(projects_files_router)
app.include_router(projects_files_write_router)
app.include_router(media_projects_router)
app.include_router(media_prompts_router)
app.include_router(media_assets_router)
app.include_router(media_workspace_router)
app.include_router(code_graph_router)
app.include_router(projects_git_router)
app.include_router(projects_samba_router)
app.include_router(projects_preview_router)
app.include_router(projects_preview_gate_router)
app.include_router(projects_webhook_router)
app.include_router(projects_servers_router)
app.include_router(smbmounts_router)
app.include_router(projects_mounts_router)
app.include_router(sessions_router)
app.include_router(scheduled_tasks_router)
app.include_router(skills_router)
app.include_router(stt_router)
app.include_router(tts_router)
app.include_router(vms_router, dependencies=[Depends(require_capability("core.vms"))])
app.include_router(containers_router, dependencies=[Depends(require_capability("core.containers"))])
app.include_router(compute_agent_router)
app.include_router(compute_channel_router)
app.include_router(compute_game_jobs_router)
app.include_router(compute_game_resources_router)
app.include_router(compute_jobs_router)
app.include_router(compute_nodes_router)
app.include_router(credentials_router)
app.include_router(research_apis_router)
app.include_router(extensions_router)
app.include_router(dashboard_router)
app.include_router(datamining_router)
app.include_router(datamining_fulltext_router)
app.include_router(datamining_issues_router)
app.include_router(datamining_stats_router)
app.include_router(datamining_transfer_router)
app.include_router(container_console_router)
app.include_router(butler_router)
app.include_router(butler_registry_router)
app.include_router(buddy_router)
app.include_router(buddy_sessions_router)
app.include_router(helpdesk_router)
app.include_router(helpdesk_report_router)
app.include_router(files_router)
app.include_router(system_router)
app.include_router(system_admin_router)
app.include_router(system_bridge_router)
app.include_router(system_local_media_router)
app.include_router(system_blender_router)
app.include_router(system_addons_router)
app.include_router(system_samba_router)
app.include_router(system_settings_router)
app.include_router(tailscale_router)
app.include_router(zahnfee_router)
app.include_router(federation_router, dependencies=[Depends(require_capability("core.federation"))])
app.include_router(federation_peers_router, dependencies=[Depends(require_capability("core.federation"))])
app.include_router(federation_catalog_router, dependencies=[Depends(require_capability("core.federation"))])
# Katalog lesen: jeder Angemeldete, Sichtbarkeit nach Nutzername (Spec AK 11) — bewusst ohne core.federation
app.include_router(federation_catalog_view_router)
# Server-zu-Server: ohne Login, jede Anfrage Ed25519-signiert (server-peering.md)
app.include_router(peering_router)
app.include_router(streaming_router)
app.include_router(teamchat_router)
app.include_router(prompt_archive_router)
app.include_router(modules_admin_router)
app.include_router(vault_router)


def register_module_capabilities() -> None:
    """Trägt die capabilities aller geladenen Module in den Katalog ein
    (docs/specs/access-groups.md §8). Vor mount_module_routers aufrufen."""
    from hydrahive.access.capabilities import catalog
    for entry in _modules.REGISTRY.values():
        if entry.loaded and entry.manifest:
            catalog().register_module(entry.manifest)


def mount_module_routers(target_app: FastAPI) -> None:
    """Hängt die Router aller erfolgreich geladenen Module ein (Prefix pro Modul).
    Wird im Lifespan nach modules.load_all() aufgerufen (REGISTRY ist beim Import leer).
    Fehler beim Einhängen eines Moduls werden isoliert — sie dürfen den Start nicht abbrechen."""
    for entry in _modules.REGISTRY.values():
        if not (entry.loaded and entry.ctx):
            continue
        for r in entry.ctx.routers:
            try:
                deps = [Depends(require_capability(f"module.{entry.manifest.id}", allow_query_token=True))]
                if entry.manifest.vault:                      # Vault-Bereich: zusätzlich PIN (vault.md §4.1)
                    deps.append(Depends(require_vault_unlocked))
                target_app.include_router(r, prefix=f"/api/modules/{entry.manifest.id}", dependencies=deps)
            except Exception as exc:
                logger.error("Modul '%s': include_router fehlgeschlagen — übersprungen: %s",
                             entry.manifest.id, exc)
    from hydrahive.api.module_devices import mount_device_routers
    mount_device_routers(target_app)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled exception: %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": {"code": "internal_error"}},
    )


@app.get("/api/health")
def health() -> dict:
    commit, behind = current_status()
    return {
        "status": "ok",
        "version": __version__,
        "commit": commit,
        "update_behind": behind,
    }


def run() -> None:
    """Python-Entrypoint (console_script `hydrahive`). Liest Host/Port aus den
    Settings — konsistent mit dem Installer, der dieselben HH_HOST/HH_PORT-Env-
    Vars an die uvicorn-CLI gibt (#198). Der frühere Script zeigte auf das
    ASGI-App-Objekt statt auf ein Callable und war damit nicht startbar."""
    import uvicorn

    from hydrahive.settings import settings
    uvicorn.run("hydrahive.api.main:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
