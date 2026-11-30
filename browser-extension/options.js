// Optionen: Server hinzufügen, bearbeiten, sortieren, entfernen, koppeln, Kopplung lösen.
// Der Schlüssel wird nie angezeigt und nie geloggt; es wird nur "gekoppelt: ja/nein" gezeigt.

import { normalize } from "./src/address.js";
import { createStore } from "./src/servers.js";
import { createChromeStorage } from "./src/storage.js";
import { pair } from "./src/api.js";
import { check } from "./src/status.js";
import { errorText, statusText, defaultDeviceName, pairFormVisible, refreshLabel, checkedAtText, CHECK_FAILED_TEXT } from "./src/messages.js";
import { el, clear, permissionPattern } from "./src/dom.js";

const store = createStore(createChromeStorage());
const serversNode = document.getElementById("servers");
const feedbackNode = document.getElementById("feedback");
const addForm = document.getElementById("add-form");

function say(text, kind = "ok") {
  feedbackNode.hidden = !text;
  feedbackNode.textContent = text ?? "";
  feedbackNode.className = `feedback feedback-${kind}`;
}

const codeOf = (e) => (e && typeof e.code === "string" ? e.code : undefined);

// Muss direkt aus dem Klick heraus aufgerufen werden (Chrome verlangt eine Nutzeraktion).
function requestPermission(origin) {
  return chrome.permissions.request({ origins: [permissionPattern(origin)] });
}

async function dropPermission(origin) {
  try {
    await chrome.permissions.remove({ origins: [permissionPattern(origin)] });
  } catch {
    // Berechtigung war schon weg – nichts zu tun.
  }
}

async function run(action) {
  say(null);
  try {
    await action();
  } catch (e) {
    say(errorText(codeOf(e)), "error");
  }
  await refresh({ force: true });
}

addForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(addForm);
  const address = String(data.get("address") ?? "");
  const checked = normalize(address);
  if (!checked.ok) {
    say(errorText(checked.reason), "error");
    return;
  }
  // Erst die Berechtigung (Nutzeraktion läuft noch), dann speichern.
  const granted = requestPermission(checked.origin);
  run(async () => {
    if (!(await granted)) {
      const err = new Error("permission_denied");
      err.code = "permission_denied";
      throw err;
    }
    await store.add({
      name: String(data.get("name") ?? ""),
      description: String(data.get("description") ?? ""),
      address,
    });
    addForm.reset();
    say(checked.insecure ? "Hinzugefügt. Achtung: Die Verbindung ist unverschlüsselt (privates Netz)." : "Hinzugefügt.");
  });
});

function editForm(server) {
  const name = el("input", { type: "text", value: server.name, maxlength: 100 });
  const description = el("input", { type: "text", value: server.description, maxlength: 500 });
  const address = el("input", { type: "text", value: server.origin });
  const form = el(
    "form",
    { class: "edit", autocomplete: "off" },
    el("label", {}, "Name ", name),
    el("label", {}, "Adresse ", address),
    el("label", {}, "Beschreibung ", description),
    el("p", { class: "hint", text: "Bei einer neuen Adresse wird die Kopplung gelöst (der Schlüssel gehört zum alten Server)." }),
    el("button", { type: "submit", text: "Speichern" }),
    el("button", { type: "button", class: "ghost", text: "Abbrechen", onclick: () => render() }),
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const checked = normalize(address.value);
    const changed = checked.ok && checked.origin !== server.origin;
    const granted = changed ? requestPermission(checked.origin) : Promise.resolve(true);
    run(async () => {
      if (!(await granted)) {
        const err = new Error("permission_denied");
        err.code = "permission_denied";
        throw err;
      }
      await store.update(server.id, { name: name.value, description: description.value, address: address.value });
      if (changed) await dropPermission(server.origin);
      say("Gespeichert.");
    });
  });
  return form;
}

function pairForm(server) {
  const code = el("input", { type: "text", placeholder: "Code aus dem Cockpit einfügen", autocomplete: "off", spellcheck: "false" });
  const device = el("input", { type: "text", value: defaultDeviceName(navigator), maxlength: 64 });
  const form = el(
    "form",
    { class: "pair", autocomplete: "off" },
    el("label", {}, "Einmal-Code ", code),
    el("label", {}, "Name dieses Browsers ", device),
    el("button", { type: "submit", text: "Koppeln" }),
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const value = code.value;
    code.value = ""; // Code nicht stehen lassen
    run(async () => {
      const result = await pair(server.origin, value, device.value);
      await store.setKey(server.id, { key: result.key, keyId: result.keyId, origin: server.origin });
      lastStates.delete(server.id); // alter Zustand („widerrufen“) gilt für den neuen Schlüssel nicht mehr
      say(`Gekoppelt als ${result.username || "dein Konto"}.`);
    });
  });
  return form;
}

function unpair(server) {
  if (!confirm(
    "Kopplung hier lösen?\n\nDas löscht nur den Schlüssel in diesem Browser. " +
    "Der Browser bleibt im Cockpit unter „Profil → Browser koppeln“ eingetragen – dort bitte zusätzlich entfernen, " +
    "damit der Schlüssel auch auf dem Server gesperrt ist.",
  )) return;
  run(async () => {
    await store.setKey(server.id, null);
    say("Kopplung gelöst. Bitte im Cockpit den Browser ebenfalls entfernen.");
  });
}

function remove(server) {
  const hint = server.key
    ? "\n\nDer Browser bleibt im Cockpit eingetragen – dort bitte zusätzlich entfernen."
    : "";
  if (!confirm(`„${server.name}“ aus der Liste entfernen?${hint}`)) return;
  run(async () => {
    await store.remove(server.id);
    await dropPermission(server.origin);
    say("Entfernt.");
  });
}

function card(server, index, total, editing, paired) {
  const dot = el("span", { class: "dot dot-checking", title: "Wird geprüft …" });
  const pairing = pairForm(server);
  const statusLine = el("span", { class: "status", text: "Wird geprüft …" });

  const node = el(
    "article",
    { class: "card server" },
    el("div", { class: "line" }, dot, el("strong", { class: "name", text: server.name }), statusLine),
    server.description ? el("div", { class: "description", text: server.description }) : null,
    el("div", { class: "origin", text: server.origin + (server.insecure ? " – unverschlüsselt (privates Netz)" : "") }),
    el("div", { class: "pairing", text: server.key ? "Gekoppelt (Schlüssel im Browser gespeichert)" : "Nicht gekoppelt" }),
    el(
      "div",
      { class: "actions" },
      el("button", { type: "button", text: "Öffnen", onclick: () => chrome.tabs.create({ url: server.origin }) }),
      el("button", { type: "button", class: "ghost", text: "▲", title: "Nach oben", disabled: index === 0,
        onclick: () => run(() => store.move(server.id, "up")) }),
      el("button", { type: "button", class: "ghost", text: "▼", title: "Nach unten", disabled: index === total - 1,
        onclick: () => run(() => store.move(server.id, "down")) }),
      el("button", { type: "button", class: "ghost", text: "Bearbeiten", onclick: () => render(server.id) }),
      server.key ? el("button", { type: "button", class: "ghost", text: "Kopplung lösen", onclick: () => unpair(server) }) : null,
      el("button", { type: "button", class: "danger", text: "Entfernen", onclick: () => remove(server) }),
    ),
    editing ? editForm(server) : null,
    pairing,
  );
  pairing.hidden = !pairFormVisible(Boolean(server.key), paired);
  return { node, dot, statusLine, pairing, hasKey: Boolean(server.key) };
}

let lastStates = new Map();

async function render(editingId = null) {
  const servers = await store.list();
  clear(serversNode);
  if (servers.length === 0) {
    serversNode.append(el("p", { class: "empty", text: "Noch kein Server eingetragen." }));
    return;
  }
  const cards = servers.map((s, i) => ({
    server: s,
    parts: card(s, i, servers.length, s.id === editingId, lastStates.get(s.id)),
  }));
  cards.forEach((c) => serversNode.append(c.parts.node));

  await Promise.all(cards.map(async ({ server, parts }) => {
    let granted = false;
    try {
      granted = await chrome.permissions.contains({ origins: [permissionPattern(server.origin)] });
    } catch {
      granted = false;
    }
    if (!granted) {
      parts.dot.className = "dot dot-unreachable";
      parts.statusLine.textContent = errorText("permission_denied");
      return;
    }
    const result = await check(server);
    lastStates.set(server.id, result.state);
    parts.pairing.hidden = !pairFormVisible(parts.hasKey, result.state);
    parts.dot.className = `dot dot-${result.state}`;
    parts.dot.title = statusText(result.state);
    parts.statusLine.textContent = statusText(result.state) + (result.version ? ` · v${result.version}` : "");
  }));
}

// „Neu prüfen“: Knopf gesperrt und „Wird geprüft …“, danach die Uhrzeit der letzten Prüfung (wie im Popup).
const refreshButton = document.getElementById("refresh");
const checkedNode = document.getElementById("checked");
let busy = false;
let again = false;   // eine Aktion (Hinzufügen, Entfernen …) kam während einer Prüfung: danach noch einmal neu aufbauen
async function refresh({ force = false } = {}) {
  if (busy) {
    if (force) again = true;   // „Neu prüfen“ während der Prüfung tut nichts; eine Änderung darf aber nicht verloren gehen
    return;
  }
  busy = true;
  refreshButton.disabled = true;
  refreshButton.textContent = refreshLabel(true);
  checkedNode.textContent = "";
  try {
    await render();
    checkedNode.textContent = checkedAtText(new Date());
  } catch {
    checkedNode.textContent = CHECK_FAILED_TEXT;
  } finally {
    busy = false;
    refreshButton.disabled = false;
    refreshButton.textContent = refreshLabel(false);
    if (again) {
      again = false;
      void refresh();
    }
  }
}
refreshButton.addEventListener("click", () => refresh());
refresh();
