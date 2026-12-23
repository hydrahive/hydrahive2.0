"""Lifespan-Logik (Startup/Shutdown) der FastAPI-App.

Ausgelagert aus main.py damit main.py reine App-Definition bleibt.
"""
from __future__ import annotations

import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI

from hydrahive._tasks import spawn

from hydrahive.agents import bootstrap as agent_bootstrap
from hydrahive.agentlink import client as agentlink_client
from hydrahive.runner import handoff_receiver
from hydrahive.api.middleware.users import ensure_admin
from hydrahive.api.routes.system import set_start_time
from hydrahive.api.version import update_check_loop
from hydrahive.butler.registry import load_builtins as load_butler_builtins
from hydrahive.communication import register as register_channel
from hydrahive.communication.discord import DiscordAdapter
from hydrahive.communication.whatsapp import (
    BridgeProcess,
    WhatsAppAdapter,
    ensure_secret,
)
from hydrahive.containers import reconciler as container_reconciler
from hydrahive.compute import channel_monitor
from hydrahive.schedules import scheduler as scheduled_tasks_scheduler
from hydrahive.zahnfee import scheduler as zahnfee_scheduler
from hydrahive.db import init_db
from hydrahive.db import mirror as pg_mirror
from hydrahive import plugins as plugin_system
from hydrahive.settings import settings
from hydrahive.vms import reconciler as vm_reconciler

logger = logging.getLogger(__name__)


MCP_SHUTDOWN_TIMEOUT = 10.0


async def _disconnect_mcp(timeout: float = MCP_SHUTDOWN_TIMEOUT) -> None:
    """Alle MCP-Verbindungen beim Herunterfahren schließen (Review Welle 3, R1).

    Ohne das bleiben stdio-MCP-Server als verwaiste Kindprozesse liegen. Ein hängender oder kaputter Server darf den
    Shutdown nicht blockieren oder abbrechen: begrenzt durch ``timeout``, Fehler werden nur geloggt.
    """
    from hydrahive.mcp import manager as mcp_manager
    try:
        await asyncio.wait_for(mcp_manager.disconnect_all(), timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning("MCP: disconnect_all nach %.0fs abgebrochen (Timeout)", timeout)
    except Exception:
        logger.exception("MCP: disconnect_all beim Herunterfahren fehlgeschlagen")


async def _stop_gpu_browser() -> None:
    """Externes GPU-Chromium (web_browser, HH_BROWSER_GPU) beenden: es überlebt wegen KillMode=process sonst
    jeden Dienst-Neustart – samt offenem Debug-Port und Profil mit den Cookies der Agentensitzungen."""
    from hydrahive.tools import _browser_gpu
    try:
        await asyncio.wait_for(asyncio.to_thread(_browser_gpu.stop_gpu_chromium, _browser_gpu.default_dev_home()), timeout=10.0)
    except Exception:
        logger.exception("GPU-Chromium konnte beim Herunterfahren nicht beendet werden")


async def _stop_orphan_gpu_browser() -> None:
    """Nach SIGKILL/Absturz des Dienstes bleibt ein GPU-Chromium liegen; ist der Modus jetzt off, beenden."""
    from hydrahive.tools import _browser_gpu
    if _browser_gpu.mode() == "off":
        await _stop_gpu_browser()


async def _whatsapp_auto_reconnect(adapter: WhatsAppAdapter) -> None:
    """Reconnect alle User die bereits gepaart waren (auth/creds.json existiert)
    automatisch nach Backend-Restart. Bridge wartet kurz bis sie HTTP-ready ist."""
    await asyncio.sleep(2)
    wa_dir = settings.whatsapp_data_dir
    if not wa_dir.exists():
        return
    for user_dir in wa_dir.iterdir():
        if not user_dir.is_dir():
            continue
        if not (user_dir / "auth" / "creds.json").exists():
            continue
        username = user_dir.name
        try:
            await adapter.connect(username)
            logger.info("WhatsApp: Auto-Reconnect für '%s' getriggert", username)
        except Exception as e:
            logger.warning("WhatsApp Auto-Reconnect für '%s' fehlgeschlagen: %s", username, e)


async def _agentlink_heartbeat_loop(stop: asyncio.Event) -> None:
    """Register all active HydraHive agents with AgentLink and send heartbeats every 60s."""
    from hydrahive.agents._config_utils import list_all as list_all_agents

    while not stop.is_set():
        try:
            for agent in list_all_agents():
                if agent.get("status") != "active":
                    continue
                try:
                    await agentlink_client.register_agent(
                        agent_id=agent["id"],
                        name=agent.get("name", agent["id"]),
                        agent_type=agent.get("type"),
                        owner=agent.get("owner"),
                    )
                except Exception as e:
                    logger.debug("AgentLink register für %s fehlgeschlagen: %s", agent.get("name"), e)
        except Exception as e:
            logger.warning("AgentLink heartbeat-loop Fehler: %s", e)
        try:
            await asyncio.wait_for(stop.wait(), timeout=60.0)
        except asyncio.TimeoutError:
            pass


async def dispatch_agentlink_event(event, get_state=None) -> None:
    """handoff_received → Antwort an wartenden ask_agent oder neuer Auftrag.

    AgentLink schickt die state_id. Wir laden den State: ``reply_to:<id>`` löst
    den wartenden Aufruf, alles andere geht an den handoff_receiver.
    Die ID wird ohne Signatur-Segment gelesen (agentlink/signing.reply_target).
    """
    from hydrahive.agentlink import signing

    if event.type != "handoff_received" or not event.state_id:
        return
    try:
        state = await (get_state or agentlink_client.get_state)(event.state_id)
    except Exception as e:
        logger.warning("AgentLink: get_state(%s) fehlgeschlagen: %s", event.state_id, e)
        return
    if not state or not state.handoff:
        return
    reply_to = signing.reply_target(state.handoff.reason)
    if reply_to:
        if agentlink_client.resolve_pending(reply_to, state):
            logger.info("AgentLink: Antwort-State auf %s eingetroffen", reply_to)
    elif (state.handoff.reason or "").startswith("reply_to:"):
        logger.warning("AgentLink: Antwort-State %s ohne lesbare Ziel-ID verworfen", event.state_id)
    else:
        from hydrahive.runner import handoff_tasks
        task = asyncio.create_task(handoff_receiver.handle(event), name=f"handoff-{event.state_id}")
        handoff_tasks.register(event.state_id, task)


def _setup_background_delegations() -> None:
    """Hintergrund-Aufträge (docs/specs/agent-background-delegation.md):
    Zustell-Starter setzen; was beim letzten Lauf noch 'running' war, hat keinen
    Watcher mehr → 'lost'. Zugestellt wird beim nächsten Lauf-Ende der Session
    oder per Knopf — kein überraschender LLM-Lauf direkt nach dem Start."""
    from hydrahive.api.routes._session_msg_helpers import start_run_task
    from hydrahive.db import delegations as delegations_db
    from hydrahive.runner import delegation_delivery

    delegation_delivery.configure(start_run_task)
    lost = delegations_db.reconcile_on_start()
    if lost:
        logger.warning("Hintergrund-Aufträge: %d beim Start als 'lost' markiert", lost)
    for session_id in delegations_db.sessions_with_undelivered():
        delegation_delivery.pause(session_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    init_db()
    from hydrahive.projects._webhook_migration import ensure_webhook_secrets
    ensure_webhook_secrets()           # Altprojekte ohne Webhook-Secret (Task 44fffa23)
    # Verwaiste Handoffs (durch früheren Worker-Tod auf 'running' hängen
    # geblieben) terminal markieren — sonst bleiben sie ewige in_progress-Zombies.
    handoff_receiver.reconcile_orphaned_handoffs()
    _setup_background_delegations()
    # SMB-Auto-Remount: nach einem Reboot sind die CIFS-Mounts weg; zugewiesene
    # Shares einmalig wieder hochziehen. Im Executor, damit ein träger
    # Fileserver den Start nicht blockiert.
    from hydrahive.smbmounts.reconcile import reconcile_mounts_on_start
    spawn(asyncio.to_thread(reconcile_mounts_on_start))
    # System-Archiv + Samba-Freigabe einrichten – ohne Installer, auf jedem Server (archiv-system.md).
    from hydrahive.archive import jobs as archive_jobs
    async def _archive_start() -> None:
        await archive_jobs.on_start()                # halben Umzug + Lösch-Auftrag nach Neustart (Etappe 1b/2)
        await asyncio.to_thread(archive_jobs.after_start)   # Ordner + Freigabe, dann Kopie aufs NAS (Etappe 1/3)
    spawn(_archive_start())
    if settings.pg_mirror_dsn:
        await pg_mirror.init()
    from hydrahive.skills.loader import install_system_defaults
    install_system_defaults()
    initial_pw = os.environ.get("HH_INITIAL_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
    user_was_new = ensure_admin("admin", initial_pw)
    if user_was_new:
        # Schreibe in Datei damit install.sh es robust auslesen kann (kein
        # journalctl-Race, kein Log-Rotation-Verlust). Datei wird vom Installer
        # gelesen und gelöscht. Mode 0600 — nur root liest.
        try:
            pw_file = settings.config_dir / ".admin_initial_password"
            settings.config_dir.mkdir(parents=True, exist_ok=True)
            pw_file.write_text(initial_pw + "\n")
            os.chmod(pw_file, 0o600)
        except OSError as e:
            logger.warning("Konnte initial password file nicht schreiben: %s", e)
        logger.warning(
            "============================================================\n"
            "  Erster Start — Admin-User angelegt:\n"
            "    Username: admin\n"
            "    Passwort: %s\n"
            "  ↑ Dieses Passwort wird NUR EINMAL angezeigt — bitte sichern.\n"
            "  Bei Bedarf via HH_INITIAL_ADMIN_PASSWORD Env-Var vorgeben.\n"
            "============================================================",
            initial_pw,
        )
    agent_bootstrap.ensure_master("admin")
    agent_bootstrap.migrate_tools()
    plugin_system.load_all()
    from hydrahive import modules as module_system
    from hydrahive.modules.loader import ensure_required_bundled_modules
    ensure_required_bundled_modules()
    module_system.load_all()
    from hydrahive.api.main import mount_module_routers, register_module_capabilities
    register_module_capabilities()
    from hydrahive.access.bootstrap import apply_defaults as access_apply_defaults
    access_apply_defaults()
    mount_module_routers(app)
    from hydrahive.modules.registry import REGISTRY as _module_registry
    from hydrahive.tools import register_module_tools
    import dataclasses
    register_module_tools([
        dataclasses.replace(t, module_id=m.manifest.id)
        for m in _module_registry.values()
        if m.loaded and m.ctx and m.manifest for t in m.ctx.tools
    ])
    agent_bootstrap.migrate_tools(include_module_defaults=True)
    # Tool-Katalog (docs/specs/tool-skill-katalog.md): nach allen Tool-Registrierungen, im Hintergrund.
    from hydrahive.catalog.index import warm_catalog
    spawn(warm_catalog(), name="catalog-warm")
    from hydrahive.llm import registry as llm_registry
    # Hintergrund-Warm: blockiert den Start nicht (Provider-Fetch-Timeouts);
    # validate ist failopen während des kurzen kalten Fensters.
    spawn(llm_registry.awarm())
    load_butler_builtins()
    from hydrahive.modules.butler_bridge import register_module_butler_subtypes
    register_module_butler_subtypes()
    from hydrahive.federation.catalog_changes import refresh_gate as refresh_catalog_gate
    from hydrahive.modules.catalog_sources import collect_catalog_sources
    collect_catalog_sources()
    refresh_catalog_gate()
    set_start_time()

    if settings.update_check_enabled:
        update_task: asyncio.Task[None] | None = asyncio.create_task(update_check_loop())
    else:
        update_task = None
        logger.info("Update-Check deaktiviert (HH_UPDATE_CHECK_ENABLED=false)")
    zahnfee_stop = asyncio.Event()
    zahnfee_task = asyncio.create_task(zahnfee_scheduler.run_loop(zahnfee_stop))
    from hydrahive.butler import scheduler as butler_scheduler
    butler_cron_stop = asyncio.Event()
    butler_cron_task = asyncio.create_task(butler_scheduler.run_loop(butler_cron_stop))
    vm_reconciler_stop = asyncio.Event()
    vm_reconciler_task = asyncio.create_task(vm_reconciler.run_loop(vm_reconciler_stop))
    container_reconciler_stop = asyncio.Event()
    container_reconciler_task = asyncio.create_task(
        container_reconciler.run_loop(container_reconciler_stop)
    )
    compute_monitor_stop = asyncio.Event()
    compute_monitor_task = asyncio.create_task(channel_monitor.run_loop(compute_monitor_stop))
    scheduled_tasks_stop = asyncio.Event()
    scheduled_tasks_task = asyncio.create_task(scheduled_tasks_scheduler.run_loop(scheduled_tasks_stop))
    from hydrahive.modules import jobs as module_jobs
    module_jobs_stop = asyncio.Event()
    module_job_tasks = module_jobs.start_all(module_jobs_stop)
    from hydrahive.federation import catalog_runner  # Föderations-Katalog: Timer + Event-Push
    catalog_stop = asyncio.Event()
    catalog_tasks = catalog_runner.start(catalog_stop)

    mail_stop: asyncio.Event | None = None
    mail_task: asyncio.Task[None] | None = None
    if settings.mail_enabled:
        from hydrahive.communication.mail import watcher as mail_watcher
        mail_stop = asyncio.Event()
        mail_task = asyncio.create_task(mail_watcher.run_loop(mail_stop))

    # AgentLink-WS-Listener: persistent connection, subscribed auf agent:{my_id},
    # routet handoff_received-Events via Future-Map an wartende ask_agent-Calls.
    if settings.agentlink_url:
        async def _on_event(event):
            await dispatch_agentlink_event(event)

        agentlink_client.start_listener(_on_event)
        agentlink_stop = asyncio.Event()
        agentlink_heartbeat_task: asyncio.Task[None] | None = asyncio.create_task(
            _agentlink_heartbeat_loop(agentlink_stop)
        )
    else:
        agentlink_stop = None
        agentlink_heartbeat_task = None

    discord_adapter: DiscordAdapter | None = None
    if settings.discord_enabled:
        discord_adapter = DiscordAdapter()
        register_channel(discord_adapter)
        spawn(discord_adapter.auto_reconnect_all())

    wa_bridge: BridgeProcess | None = None
    wa_adapter: WhatsAppAdapter | None = None
    if settings.whatsapp_enabled:
        wa_secret = ensure_secret(settings.whatsapp_bridge_secret_file)
        wa_bridge = BridgeProcess(
            port=settings.whatsapp_bridge_port,
            data_dir=settings.whatsapp_data_dir,
            backend_url=settings.backend_internal_url,
            secret=wa_secret,
        )
        if await wa_bridge.start():
            wa_adapter = WhatsAppAdapter(settings.whatsapp_bridge_url, wa_secret)
            register_channel(wa_adapter)
            spawn(_whatsapp_auto_reconnect(wa_adapter))
        else:
            wa_bridge = None

    logger.info("HydraHive2 gestartet — Port %s", settings.port)
    await _stop_orphan_gpu_browser()
    yield

    await pg_mirror.close()
    if discord_adapter:
        await discord_adapter.aclose()
    if wa_adapter:
        await wa_adapter.aclose()
    if wa_bridge:
        await wa_bridge.stop()
    if update_task is not None:
        update_task.cancel()
    if agentlink_stop is not None:
        agentlink_stop.set()
    if agentlink_heartbeat_task is not None:
        try:
            await asyncio.wait_for(agentlink_heartbeat_task, timeout=3.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            agentlink_heartbeat_task.cancel()
    zahnfee_stop.set()
    butler_cron_stop.set()
    vm_reconciler_stop.set()
    container_reconciler_stop.set()
    compute_monitor_stop.set()
    scheduled_tasks_stop.set()
    module_jobs_stop.set()
    catalog_stop.set()
    if mail_stop is not None:
        mail_stop.set()
    # Laufenden eingehenden Handoffs kurz Zeit geben, einen Checkpoint zu posten
    # statt die Arbeit komplett zu verwerfen (Spec delegation-reliability.md 3.1+3.2).
    from hydrahive.runner import handoff_tasks
    await handoff_tasks.shutdown(timeout=10.0)
    await agentlink_client.stop_listener()
    shutdown_tasks = [
        zahnfee_task,
        butler_cron_task,
        vm_reconciler_task,
        container_reconciler_task,
        compute_monitor_task,
        scheduled_tasks_task,
        *module_job_tasks,
        *catalog_tasks,
    ]
    if mail_task is not None:
        shutdown_tasks.append(mail_task)
    for task in shutdown_tasks:
        try:
            await asyncio.wait_for(task, timeout=5.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            task.cancel()
    # Fire-and-forget-Tasks aus spawn() (z. B. Lehren-Auswertung): gemeinsames Zeitlimit, Rest abbrechen.
    from hydrahive._tasks import drain
    await drain(timeout=10.0)
    # Erst nach Handoffs und Hintergrund-Tasks: die können bis eben noch MCP-Werkzeuge benutzt haben.
    await _disconnect_mcp()
    await _stop_gpu_browser()
    logger.info("HydraHive2 beendet")
