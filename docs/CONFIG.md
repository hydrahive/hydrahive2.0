# Umgebungsvariablen des Kerns

<!-- Generiert mit python3 core/scripts/gen_config_doc.py — nicht von Hand bearbeiten. -->

Diese deutschsprachige Betriebsreferenz erfasst statisch erkennbare Zugriffe
auf `HH_*` aus `core/src`, einschließlich der Settings-Wrapper. Namen, die
nur in Kommentaren, Installationsskripten oder als Ausgaben an Kindprozesse
vorkommen, sind keine Konfigurationszugriffe des Kerns. Namen aus der
Shell-Sperrliste sind enthalten, weil der Kern sie zur Schwärzung einliest.
Die Erstfassung bleibt auf Deutsch: Sie richtet sich an den deutschsprachigen
Betrieb; eine englische Fassung folgt nach Ausbau der Beschreibungen.

Die Defaults stammen ausschließlich aus Literalen an den Fundstellen. `—`
bedeutet: kein explizites Literal gefunden. Mehrere Literale kommen von
unterschiedlichen Zugriffen oder der GUI-Registratur und sind keine Aussage zur
Reihenfolge. Ist ein GUI-Schlüssel angegeben, hat ein gespeicherter Override
bei der Auflösung über diesen Schlüssel Vorrang vor Umgebung und Default.
**Geheimnis** bedeutet: Weder Wert noch Default werden ausgegeben. Der
Generator liest keine laufende Umgebung und keine lokalen Konfigurationsdateien.

Beschreibungen stehen in `core/scripts/config_doc_data.json`. Neue Variablen
brauchen dort eine Beschreibung. Bestehende Lücken sind als Bestand erfasst;
den Namen beim Nachtragen aus der Bestandsliste entfernen.

| Name | Default (Literal) | Fundstellen | GUI-Override | Beschreibung |
| --- | --- | --- | --- | --- | --- |
| `HH_AGENTLINK_AGENT_ID` | `'hydrahive'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_AGENTLINK_DASHBOARD_URL` | `''` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_AGENTLINK_HANDOFF_TIMEOUT` | `'600'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_AGENTLINK_RUN_TIMEOUT` | `'540'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_AGENTLINK_TOKEN` | Geheimnis | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py`<br>`core/src/hydrahive/tools/shell.py` | `agentlink_token` | Beschreibung fehlt |
| `HH_AGENTLINK_URL` | `''` | `core/src/hydrahive/agentlink/install_state.py`<br>`core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `agentlink_url` | Basis-URL der AgentLink-REST-Schnittstelle für Projekt-Agenten. Der Kern leitet daraus bei Bedarf die WebSocket-URL ab. |
| `HH_AGENTLINK_WS_URL` | `''` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_AGENT_GOAL_REQUIRED` | `'0'` | `core/src/hydrahive/settings/editable.py` | `agent_goal_required` | Beschreibung fehlt |
| `HH_AGENT_SANDBOX` | `''` | `core/src/hydrahive/tools/_sandbox_select.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_AIG_URL` | `'http://127.0.0.1:8088'` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_ENABLED` | `'1'` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_HTTP_TIMEOUT` | `'10'` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_MAX_RESULT_BYTES` | `'2097152'` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_MODEL` | `''` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_MODEL_BASE_URL` | `'http://127.0.0.1:11434/v1'` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_MODEL_TOKEN` | Geheimnis | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_AI_SECURITY_TARGETS` | `''` | `core/src/hydrahive/settings/_ai_security.py` | — | Beschreibung fehlt |
| `HH_ARCHIVE_COMPRESS_LEVEL` | `1` | `core/src/hydrahive/settings/_archive.py` | — | Beschreibung fehlt |
| `HH_ARCHIVE_JOBS_KEEP` | `20` | `core/src/hydrahive/settings/_archive.py` | — | Beschreibung fehlt |
| `HH_ARCHIVE_PREVIEW_BUDGET_S` | `5.0` | `core/src/hydrahive/settings/_archive.py` | — | Beschreibung fehlt |
| `HH_ARCHIVE_SPACE_RESERVE` | `0.05` | `core/src/hydrahive/settings/_archive.py` | — | Beschreibung fehlt |
| `HH_BASE_DIR` | `'/opt/hydrahive2'` | `core/src/hydrahive/settings/_paths.py`<br>`core/src/hydrahive/tools/_protected_paths.py` | — | Beschreibung fehlt |
| `HH_BLENDER_DIR` | — | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_BLENDER_MIN_VRAM_MIB` | — | `core/src/hydrahive/system/blender_status.py` | — | Beschreibung fehlt |
| `HH_BRIDGE_LOG` | `'/var/log/hydrahive2-bridge.log'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_COINGECKO_API_KEY` | Geheimnis | `core/src/hydrahive/settings/editable.py` | `coingecko_api_key` | Beschreibung fehlt |
| `HH_COMPUTE_PKI_DIR` | — | `core/src/hydrahive/settings/_compute.py` | — | Beschreibung fehlt |
| `HH_COMPUTE_PROXY_SECRET` | Geheimnis | `core/src/hydrahive/settings/_compute.py` | — | Beschreibung fehlt |
| `HH_CONFIG_DIR` | `'/etc/hydrahive2'` | `core/src/hydrahive/settings/_paths.py`<br>`core/src/hydrahive/settings/_teamchat.py`<br>`core/src/hydrahive/settings/overrides.py` | — | Verzeichnis der Kernkonfiguration. Darin speichert der Kern unter anderem die in der Oberfläche gesetzten Overrides. |
| `HH_CONTAINER_PORTS_SYNC_INTERVAL` | `'300'` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_CONTEXT7_CREDENTIAL` | Geheimnis | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_CORS_ORIGINS` | `''` | `core/src/hydrahive/api/main.py` | — | Kommagetrennte Liste der Browser-Ursprünge, für die die API CORS-Anfragen zulässt. Ein leerer Eintrag lässt die lokalen Entwicklungsursprünge gelten. |
| `HH_CRYPTOCOMPARE_API_KEY` | Geheimnis | `core/src/hydrahive/settings/editable.py` | `cryptocompare_api_key` | Beschreibung fehlt |
| `HH_DATABASE_URL` | Geheimnis | `core/src/hydrahive/tools/shell.py` | — | Der Kern führt den Namen in der Shell-Sperrliste und liest ihn zur Schwärzung. Ein direkter Zugriff zur Konfiguration der Kern-Datenbank ist nicht vorhanden. |
| `HH_DATA_DIR` | `'/var/lib/hydrahive2'` | `core/src/hydrahive/settings/_paths.py` | — | Basisverzeichnis für persistente Daten des Kerns, unter anderem Projekt-Workspaces und lokale Datenbanken. |
| `HH_DISCORD_ENABLED` | `'1'` | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `discord_enabled` | Beschreibung fehlt |
| `HH_ENABLE_DOCS` | `''` | `core/src/hydrahive/api/main.py` | — | Beschreibung fehlt |
| `HH_ERROR_REPORT_TO` | `''` | `core/src/hydrahive/helpdesk/_report.py` | — | Beschreibung fehlt |
| `HH_HEALTH_API_KEY` | Geheimnis | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `health_api_key` | Beschreibung fehlt |
| `HH_HEALTH_INGEST_USER` | `''` | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `health_ingest_user` | Beschreibung fehlt |
| `HH_HELP_ERROR_REPORT` | `'true'` | `core/src/hydrahive/helpdesk/_report.py`<br>`core/src/hydrahive/settings/editable.py` | `help_error_report_enabled` | Beschreibung fehlt |
| `HH_HOMEASSISTANT_TOKEN` | Geheimnis | `core/src/hydrahive/settings/editable.py` | `homeassistant_token` | Beschreibung fehlt |
| `HH_HOMEASSISTANT_URL` | — | `core/src/hydrahive/settings/editable.py` | `homeassistant_url` | Beschreibung fehlt |
| `HH_HOST` | `'127.0.0.1'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_INITIAL_ADMIN_PASSWORD` | Geheimnis | `core/src/hydrahive/api/lifespan.py` | — | Passwort für das beim ersten Start angelegte Administratorkonto. Es ändert kein bestehendes Konto. |
| `HH_INSTANCE_NAME` | `''` | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `instance_name` | Name dieses HydraHive-Servers (a-z0-9-, bis 32 Zeichen). Erscheint im Systemprompt der Agenten, als Namensvorschlag im Kopplungscode und im Commit-Autor von shell_exec. Leer = normalisierter Hostname. Auch unter Admin → System einstellbar. |
| `HH_INTERNAL_URL` | — | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_JWT_EXPIRE_MINUTES` | `'1440'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_JWT_SECRET` | Geheimnis | `core/src/hydrahive/tools/shell.py` | — | Der Kern führt den Namen in der Shell-Sperrliste und liest ihn zur Schwärzung. Für die JWT-Signatur nutzt der Kern stattdessen `HH_SECRET_KEY`. |
| `HH_LOG_DIR` | `'/var/log'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_MAIL_ENABLED` | `'0'` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_enabled` | Beschreibung fehlt |
| `HH_MAIL_FROM` | `''` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_from` | Beschreibung fehlt |
| `HH_MAIL_IMAP_FOLDER` | `'INBOX'` | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_IMAP_HOST` | `''` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_imap_host` | Beschreibung fehlt |
| `HH_MAIL_IMAP_PASSWORD` | Geheimnis | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_IMAP_PORT` | `'993'` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_imap_port` | Beschreibung fehlt |
| `HH_MAIL_IMAP_USER` | `''` | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_OWNER` | `'admin'` | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_POLL_INTERVAL` | `'60'` | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_SMTP_HOST` | `''` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_smtp_host` | Beschreibung fehlt |
| `HH_MAIL_SMTP_PASSWORD` | Geheimnis | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_smtp_password` | Beschreibung fehlt |
| `HH_MAIL_SMTP_PORT` | `'587'` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_smtp_port` | Beschreibung fehlt |
| `HH_MAIL_SMTP_TLS` | `'1'` | `core/src/hydrahive/settings/_mail.py` | — | Beschreibung fehlt |
| `HH_MAIL_SMTP_USER` | `''` | `core/src/hydrahive/settings/_mail.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_smtp_user` | Beschreibung fehlt |
| `HH_MAIL_TLS_INSECURE` | `'0'`<br>`'false'` | `core/src/hydrahive/communication/mail/_tls.py`<br>`core/src/hydrahive/settings/editable.py` | `mail_tls_insecure` | Beschreibung fehlt |
| `HH_MASTER_KEY` | Geheimnis | `core/src/hydrahive/credentials/_crypto.py` | — | Schlüssel für die Verschlüsselung gespeicherter Zugangsdaten. Die Umgebungsvariable erwartet 32 hexadezimal kodierte Bytes. |
| `HH_MATRIX_HOMESERVER_URL` | `'http://127.0.0.1:6167'` | `core/src/hydrahive/settings/_teamchat.py` | — | Beschreibung fehlt |
| `HH_MATRIX_REGISTRATION_TOKEN` | Geheimnis | `core/src/hydrahive/settings/_teamchat.py` | — | Beschreibung fehlt |
| `HH_MATRIX_SERVER_NAME` | `''` | `core/src/hydrahive/settings/_teamchat.py` | — | Beschreibung fehlt |
| `HH_MEDIA_DIRS` | `''` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_MEDIA_MIN_VRAM_MIB` | — | `core/src/hydrahive/system/local_media_status.py` | — | Beschreibung fehlt |
| `HH_MEDIA_ROOT` | — | `core/src/hydrahive/system/local_media_status.py` | — | Beschreibung fehlt |
| `HH_MIGRATION_LOG` | `'/var/log/hydrahive2-migration.log'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_MODULE_HUB_GIT_URL` | `'https://github.com/hydrahive/hydrahive2-modules.git'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_MODULE_HUB_GIT_URLS` | `''` | `core/src/hydrahive/settings/_paths.py`<br>`core/src/hydrahive/settings/editable.py` | `module_hub_extra_git_urls` | Beschreibung fehlt |
| `HH_NUMBA_CACHE` | — | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_PG_MIRROR_DSN` | Geheimnis | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/tools/shell.py` | — | Verbindungsangabe für den optionalen PostgreSQL-Spiegel. Nur wenn sie gesetzt ist, initialisiert der Kern den Spiegel beim Start. |
| `HH_PLUGIN_HUB_GIT_URL` | `'https://github.com/hydrahive/hydrahive2-plugins.git'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_PORT` | `'8765'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_PREVIEW_PORT_MAX` | — | `core/src/hydrahive/projects/preview_port.py` | — | Beschreibung fehlt |
| `HH_PREVIEW_PORT_MIN` | — | `core/src/hydrahive/projects/preview_port.py` | — | Beschreibung fehlt |
| `HH_PREVIEW_PROXY_PORT` | `'8445'` | `core/src/hydrahive/projects/preview_access.py` | — | Port der nginx-Durchreiche für die Projekt-Testseite (Standard 8445). Installer-Variable: eine Änderung braucht update.sh. |
| `HH_PREVIEW_PUBLIC` | `'0'` | `core/src/hydrahive/settings/editable.py` | `preview_public` | Testseite öffentlich zugänglich (1/0, Standard 0 = nur Heimnetz/Tailscale/dieser Rechner). Auch öffentlich nur mit Ticket + Cookie für Projekt-Mitglieder. Wirkt sofort. |
| `HH_PROTECTED_CONTAINERS` | — | `core/src/hydrahive/tools/_container_exec.py` | — | Beschreibung fehlt |
| `HH_REBOOT_REQUIRED_FILE` | `'/run/reboot-required'` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_SAMBA_INCLUDES_DIR` | `'/etc/samba/hh-projects.d'` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_SAMBA_LOG` | `'/var/log/hydrahive2-samba.log'` | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_SAMBA_PASSWORD_FILE` | Geheimnis | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_SAMBA_USER` | `'hh'` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_SEARXNG_URL` | — | `core/src/hydrahive/settings/editable.py` | `searxng_url` | Beschreibung fehlt |
| `HH_SECRET_KEY` | Geheimnis | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/tools/shell.py` | — | Signaturschlüssel, den die API zum Ausstellen und Prüfen von JWTs nutzt. Die Einstellung ist für die JWT-Authentifizierung erforderlich. |
| `HH_TAVILY_API_KEY` | Geheimnis | `core/src/hydrahive/settings/editable.py` | `tavily_api_key` | Beschreibung fehlt |
| `HH_TEAMCHAT_ENABLED` | `''` | `core/src/hydrahive/settings/_teamchat.py` | — | Beschreibung fehlt |
| `HH_TMP_DIR` | — | `core/src/hydrahive/settings/_paths.py` | — | Beschreibung fehlt |
| `HH_TOOL_CONFIRM_TIMEOUT` | `300` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_TOOL_CONFIRM_TIMEOUT_CHAT` | `0` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_UPDATE_CHECK_ENABLED` | `'true'` | `core/src/hydrahive/settings/_services.py`<br>`core/src/hydrahive/settings/editable.py` | `update_check_enabled` | Beschreibung fehlt |
| `HH_VMS_BRIDGE` | `'br0'` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_VMS_OVMF_CODE` | `''` | `core/src/hydrahive/vms/firmware.py` | — | Pfad zur UEFI-Firmware-Datei (OVMF_CODE) für VMs mit Firmware UEFI. Ohne Angabe sucht der Kern in den üblichen Verzeichnissen der Distributionen. Nur zusammen mit HH_VMS_OVMF_VARS wirksam. |
| `HH_VMS_OVMF_VARS` | `''` | `core/src/hydrahive/vms/firmware.py` | — | Pfad zur Vorlage der UEFI-Variablen (OVMF_VARS) für VMs mit Firmware UEFI. Jede VM bekommt davon beim ersten Start eine eigene Kopie. Nur zusammen mit HH_VMS_OVMF_CODE wirksam. |
| `HH_WA_BRIDGE_PORT` | `'8767'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_WA_ENABLED` | `'1'` | `core/src/hydrahive/settings/_services.py` | — | Beschreibung fehlt |
| `HH_WEBMIN_CREDENTIAL` | Geheimnis | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
| `HH_WEBMIN_URL` | `''` | `core/src/hydrahive/settings/_infra.py` | — | Beschreibung fehlt |
