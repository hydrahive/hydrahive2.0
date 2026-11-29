// Review-Welle 2, W2a: alte Adressen öffnen ihr Fenster über dem zuletzt genutzten Cockpit (E1 B).
import { renderToStaticMarkup } from "react-dom/server"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

const store = new Map<string, string>()
vi.stubGlobal("sessionStorage", {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => { store.set(k, v) },
  removeItem: (k: string) => { store.delete(k) },
})
// <Navigate> springt erst nach dem Zeichnen – beim statischen Rendern Ziel + replace ausgeben.
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  Navigate: ({ to, replace }: { to: string; replace?: boolean }) => <p data-ziel={to} data-replace={String(Boolean(replace))} />,
}))
import { OverlayEntry } from "./OverlayEntry"
import type { OverlayId } from "./registry"

const render = (url: string, id: OverlayId, tab?: string) => renderToStaticMarkup(
  <MemoryRouter initialEntries={[url]}>
    <Routes><Route path="*" element={<OverlayEntry id={id} tab={tab} />} /></Routes>
  </MemoryRouter>,
)
const ziel = (out: string) => out.match(/data-ziel="([^"]*)"/)?.[1]?.replace(/&amp;/g, "&")

describe("OverlayEntry", () => {
  beforeEach(() => store.clear())

  it("/vms?tab=isos → /dashboard?section=vms&tab=isos (replace)", () => {
    const out = render("/vms?tab=isos", "vms")
    expect(ziel(out)).toBe("/dashboard?section=vms&tab=isos")
    expect(out).toContain('data-replace="true"')
  })

  it("mit gemerktem Cockpit (hh.lastCockpit) dorthin statt /dashboard", () => {
    store.set("hh.lastCockpit", "/projects")
    expect(ziel(render("/vms?tab=isos", "vms"))).toBe("/projects?section=vms&tab=isos")
  })

  it("die 6 umgestellten Adressen öffnen ihr Fenster", () => {
    store.set("hh.lastCockpit", "/buddy")
    const faelle: [string, OverlayId, string][] = [
      ["/users", "users", "/buddy?section=users"],
      ["/modules?tab=verfuegbar", "modules", "/buddy?section=modules&tab=verfuegbar"],
      ["/system?tab=network", "system", "/buddy?section=system&tab=network"],
      ["/system/settings", "system-settings", "/buddy?section=system-settings"],
      ["/containers", "containers", "/buddy?section=containers"],
      ["/federation?tab=peers", "federation", "/buddy?section=federation&tab=peers"],
    ]
    for (const [url, id, erwartet] of faelle) expect(ziel(render(url, id)), url).toBe(erwartet)
  })

  it("Standard-Reiter aus der Route, Reiter aus der Adresse gewinnt", () => {
    expect(ziel(render("/zahnfee", "zahnfee", "auswertung"))).toBe("/dashboard?section=zahnfee&tab=auswertung")
    expect(ziel(render("/zahnfee?tab=einstellungen", "zahnfee", "auswertung"))).toBe("/dashboard?section=zahnfee&tab=einstellungen")
  })

  it("andere Werte der alten Adresse bleiben, eine fremde section wird überschrieben", () => {
    expect(ziel(render("/containers?container=abc&section=users", "containers")))
      .toBe("/dashboard?section=containers&container=abc")
  })

  it("unsicherer Merker → /dashboard (kein offener Redirect)", () => {
    store.set("hh.lastCockpit", "//evil.example")
    expect(ziel(render("/users", "users"))).toBe("/dashboard?section=users")
  })
})
