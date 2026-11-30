// Popup: Liste der Server mit Status-Punkt, Version und Knopf "Öffnen".
// Der Schlüssel eines Servers wird hier weder angezeigt noch geloggt.

import { check } from "./src/status.js";
import { createStore } from "./src/servers.js";
import { createChromeStorage } from "./src/storage.js";
import { statusText, errorText, refreshLabel, checkedAtText, CHECK_FAILED_TEXT } from "./src/messages.js";
import { el, clear, permissionPattern } from "./src/dom.js";

const store = createStore(createChromeStorage());
const listNode = document.getElementById("list");
const refreshButton = document.getElementById("refresh");
const checkedNode = document.getElementById("checked");

function row(server) {
  const dot = el("span", { class: "dot dot-checking", title: "Wird geprüft …" });
  const statusLine = el("div", { class: "status", text: "Wird geprüft …" });
  const version = el("span", { class: "version" });

  const open = el("button", {
    type: "button",
    text: "Öffnen",
    onclick: () => {
      chrome.tabs.create({ url: server.origin });
      window.close();
    },
  });

  const node = el(
    "section",
    { class: "server" },
    el("div", { class: "line" }, dot, el("strong", { class: "name", text: server.name }), version, open),
    server.description ? el("div", { class: "description", text: server.description }) : null,
    el("div", { class: "origin", text: server.origin + (server.insecure ? " (unverschlüsselt, privates Netz)" : "") }),
    statusLine,
  );

  return { node, dot, statusLine, version };
}

function apply(parts, result, fallbackText) {
  parts.dot.className = `dot dot-${result.state}`;
  parts.dot.title = statusText(result.state);
  parts.statusLine.textContent = fallbackText ?? statusText(result.state);
  parts.version.textContent = result.version ? `v${result.version}` : "";
}

async function hasPermission(origin) {
  try {
    return await chrome.permissions.contains({ origins: [permissionPattern(origin)] });
  } catch {
    return false;
  }
}

async function render() {
  const servers = await store.list();
  clear(listNode);
  if (servers.length === 0) {
    listNode.append(el("p", { class: "empty", text: "Noch kein Server eingetragen. Unten auf „Server verwalten und koppeln“ klicken." }));
    return;
  }
  const rows = servers.map((s) => ({ server: s, parts: row(s) }));
  rows.forEach((r) => listNode.append(r.parts.node));

  await Promise.all(
    rows.map(async ({ server, parts }) => {
      if (!(await hasPermission(server.origin))) {
        apply(parts, { state: "unreachable" }, errorText("permission_denied"));
        return;
      }
      apply(parts, await check(server));
    }),
  );
}

// „Neu prüfen“: sichtbar arbeiten (Knopf gesperrt, Text „Wird geprüft …“), danach die Uhrzeit zeigen. Läuft schon eine
// Prüfung, tut ein weiterer Klick nichts (kein Stapel von Anfragen).
let busy = false;
async function refresh() {
  if (busy) return;
  busy = true;
  refreshButton.disabled = true;
  refreshButton.textContent = refreshLabel(true);
  checkedNode.textContent = ""; // vor der Prüfung leeren: eine alte Uhrzeit täuscht sonst eine Prüfung vor
  try {
    await render();
    checkedNode.textContent = checkedAtText(new Date());
  } catch {
    checkedNode.textContent = CHECK_FAILED_TEXT;
  } finally {
    busy = false;
    refreshButton.disabled = false;
    refreshButton.textContent = refreshLabel(false);
  }
}

refreshButton.addEventListener("click", () => refresh());
document.getElementById("open-options").addEventListener("click", (event) => {
  event.preventDefault();
  chrome.runtime.openOptionsPage();
  window.close();
});

refresh();
