import { beforeEach, describe, expect, it, vi } from "vitest"
import { DEFAULT_COCKPIT, LAST_COCKPIT_KEY, lastCockpit, rememberCockpit } from "./lastCockpit"

const store = new Map<string, string>()
vi.stubGlobal("sessionStorage", {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => { store.set(k, v) },
  removeItem: (k: string) => { store.delete(k) },
})

describe("lastCockpit (Welle 2, E1 B)", () => {
  beforeEach(() => store.clear())
  it("ohne Merker → /dashboard", () => { expect(lastCockpit()).toBe(DEFAULT_COCKPIT) })
  it("merkt sich die Cockpit-Route unter hh.lastCockpit", () => {
    rememberCockpit("/projects")
    expect(store.get(LAST_COCKPIT_KEY)).toBe("/projects")
    expect(lastCockpit()).toBe("/projects")
  })
  it("unsichere Werte fallen auf /dashboard zurück", () => {
    for (const v of ["//evil.example", "https://x", "projects", "/a?x=1", "/a#b", "/a\\\\b"]) {
      store.set(LAST_COCKPIT_KEY, v)
      expect(lastCockpit(), v).toBe(DEFAULT_COCKPIT)
    }
  })
})
