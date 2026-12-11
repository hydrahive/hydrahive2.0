"""Registry der GUI-editierbaren Settings.

SSOT dafür, WELCHE Settings über die Web-Konsole änderbar sind (nicht die
Bootstrap-Infra wie Pfade/Secret-Key/Port — die bleiben Env-only). Jeder Eintrag
nennt Env-Var + Default exakt wie das jeweilige Settings-Mixin → der Override
darf nie das Verhalten ändern, wenn nichts gesetzt ist.

Neues GUI-Setting = ein Eintrag hier + Consumer liest über `overrides.resolve`/
`env_or_override`. Taucht automatisch in der Settings-Seite auf.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Muster für instance_name (docs/specs/instance-identity.md). Eigenständig hier definiert (nicht aus
#: settings._services importiert), um den Zirkelimport editable → _services → overrides → editable zu vermeiden;
#: `settings._services.INSTANCE_NAME_PATTERN` muss mit diesem String identisch bleiben.
_INSTANCE_NAME_PATTERN = "[a-z0-9-]{1,32}"


@dataclass(frozen=True)
class EditableSetting:
    key: str
    env_var: str
    type: str          # "string" | "bool" | "int" | "secret"
    group: str
    label: str
    default: str = ""
    help: str = ""
    pattern: str = ""   # optional: regex (re.fullmatch), vom PUT-Endpoint geprüft (leer = keine Prüfung)


EDITABLE_SETTINGS: list[EditableSetting] = [
    EditableSetting("searxng_url", "HH_SEARXNG_URL", "string", "Websuche", "SearXNG-URL",
                    help="Basis-URL deiner SearXNG-Instanz für das web_search-Tool, z.B. https://searx.example"),
    EditableSetting("tavily_api_key", "HH_TAVILY_API_KEY", "secret", "Websuche", "Tavily API-Key",
                    help="Optional, kostenlos bei app.tavily.com (1.000 Suchen/Monat, ohne Kreditkarte). "
                         "Wird nur genutzt, wenn SearXNG ausfällt oder alle Suchanbieter sperren; "
                         "HydraHive stoppt selbst bei 950 Aufrufen im Monat."),
    EditableSetting("mail_enabled", "HH_MAIL_ENABLED", "bool", "Mail", "Mail aktiv", "0"),
    EditableSetting("mail_smtp_host", "HH_MAIL_SMTP_HOST", "string", "Mail", "SMTP-Host"),
    EditableSetting("mail_smtp_port", "HH_MAIL_SMTP_PORT", "int", "Mail", "SMTP-Port", "587"),
    EditableSetting("mail_smtp_user", "HH_MAIL_SMTP_USER", "string", "Mail", "SMTP-User"),
    EditableSetting("mail_smtp_password", "HH_MAIL_SMTP_PASSWORD", "secret", "Mail", "SMTP-Passwort"),
    EditableSetting("mail_from", "HH_MAIL_FROM", "string", "Mail", "Absender (From)"),
    EditableSetting("mail_imap_host", "HH_MAIL_IMAP_HOST", "string", "Mail", "IMAP-Host",
                    help="Server zum Empfangen. Leer = derselbe Host wie SMTP (üblich). Login = SMTP-User/-Passwort."),
    EditableSetting("mail_imap_port", "HH_MAIL_IMAP_PORT", "int", "Mail", "IMAP-Port", "993"),
    EditableSetting("mail_tls_insecure", "HH_MAIL_TLS_INSECURE", "bool", "Mail",
                    "Zertifikat des Mailservers nicht prüfen (unsicher)", "0",
                    help="Nur für einen eigenen Mailserver im Heimnetz mit selbstsigniertem Zertifikat einschalten. "
                    "Dann prüft HydraHive nicht, ob es wirklich mit deinem Server spricht – im Netz könnte jemand das "
                    "Mail-Passwort mitlesen. Verschlüsselt wird trotzdem."),
    EditableSetting("discord_enabled", "HH_DISCORD_ENABLED", "bool", "Discord", "Discord aktiv", "1"),
    EditableSetting("agentlink_url", "HH_AGENTLINK_URL", "string", "AgentLink", "AgentLink-URL"),
    EditableSetting("agentlink_token", "HH_AGENTLINK_TOKEN", "secret", "AgentLink", "AgentLink-Token"),
    EditableSetting("health_api_key", "HH_HEALTH_API_KEY", "secret", "Health", "Health-Ingest-API-Key"),
    EditableSetting("health_ingest_user", "HH_HEALTH_INGEST_USER", "string", "Health", "Health-Daten gehören Nutzer",
                    help="Benutzername, unter dem eingehende Gesundheitsdaten (Health Auto Export) abgelegt werden. "
                    "Ohne Eintrag nimmt der Server keine Daten an."),
    EditableSetting("coingecko_api_key", "HH_COINGECKO_API_KEY", "secret", "Krypto", "CoinGecko API-Key",
                    help="Optionaler Demo-API-Key von CoinGecko (kostenlos, 10k Anfragen/Monat). Ohne Key läuft das Cryptoboard ebenfalls, aber mit niedrigerem Rate-Limit."),
    EditableSetting("cryptocompare_api_key", "HH_CRYPTOCOMPARE_API_KEY", "secret", "Krypto", "CryptoCompare API-Key",
                    help="Optionaler Key für Krypto-News via CryptoCompare. Ohne Key werden News übersprungen."),
    EditableSetting("homeassistant_url", "HH_HOMEASSISTANT_URL", "string", "Home Assistant", "Home-Assistant-URL",
                    help="Basis-URL deiner Home-Assistant-Instanz, z.B. http://192.168.178.x:8123 (ohne /api). Lokal oder Nabu-Casa-Cloud-URL."),
    EditableSetting("homeassistant_token", "HH_HOMEASSISTANT_TOKEN", "secret", "Home Assistant", "Long-Lived Access Token",
                    help="In Home Assistant unter Profil → Sicherheit → 'Long-Lived Access Tokens' erstellen. Wird nur serverseitig genutzt und nie an den Browser ausgeliefert."),
    EditableSetting("help_error_report_enabled", "HH_HELP_ERROR_REPORT", "bool", "Hilfe", "Fehlerberichte erlauben",
                    "true", help="Der Hilfe-Assistent kann Fehler mit den echten Fehlerdaten an issue@hydrahive.org "
                    "melden – immer erst nach Vorschau und Klick des Nutzers, über das Mailkonto oben."),
    EditableSetting("update_check_enabled", "HH_UPDATE_CHECK_ENABLED", "bool", "System", "Update-Check aktiv", "true"),
    EditableSetting("instance_name", "HH_INSTANCE_NAME", "string", "System", "Instanzname",
                    help="Name dieses Servers (nur a-z0-9-, bis 32 Zeichen). Erscheint im Systemprompt jedes "
                    "Agenten, als Vorschlag im Kopplungscode für die Server-Kopplung und im Commit-Autor von "
                    "shell_exec. Leer = Hostname, automatisch passend normalisiert.", pattern=_INSTANCE_NAME_PATTERN),
    EditableSetting("agent_goal_required", "HH_AGENT_GOAL_REQUIRED", "bool", "Agenten",
                    "Projektarbeit nur mit Zieldokument", "0",
                    help="Wenn an: Ein Agent darf einen Projekt-Agenten nur dann mit Bauen, Reparieren oder Umbauen "
                    "beauftragen, wenn er ein Zieldokument (Zielbild + Abnahme-Punkte) mitgibt. Fragen und Prüfungen "
                    "gehen immer. Aus (Standard): Ein Zieldokument ist möglich, aber keine Pflicht."),
    EditableSetting("module_hub_extra_git_urls", "HH_MODULE_HUB_GIT_URLS", "string", "Module", "Zusätzliche Modul-Hubs",
                    help="Komma-separierte Git-URLs interner Hubs (z.B. Gitea), zusätzlich zum öffentlichen GitHub-Hub. Deren Module erscheinen mit unter den verfügbaren. Greift nach Backend-Neustart."),
    EditableSetting("preview_public", "HH_PREVIEW_PUBLIC", "bool", "Testseite",
                    "Testseite öffentlich zugänglich", "0",
                    help="Aus (Standard, „privat“): Zugang nur aus Heimnetz/Tailscale/diesem Rechner. An "
                    "(„öffentlich“): von jeder Adresse – weiterhin nur mit Ticket + Cookie aus dem Projekt. Wirkt "
                    "nach Speichern sofort (nginx wird neu erzeugt); vorher mit dem Security-Review abstimmen."),
    EditableSetting("preview_proxy_port", "HH_PREVIEW_PROXY_PORT", "int", "Testseite", "Port der Testseite-Durchreiche",
                    "8445", help="Standard 8445. Hinter Cloudflare werden nur bestimmte HTTPS-Ports durchgereicht "
                    "(443, 2053, 2083, 2087, 2096, 8443) – 8445 nicht. Bei Cloudflare-Proxy einen dieser Ports "
                    "eintragen. Wirkt nach Speichern sofort (nginx wird neu erzeugt)."),
]

BY_KEY: dict[str, EditableSetting] = {s.key: s for s in EDITABLE_SETTINGS}
