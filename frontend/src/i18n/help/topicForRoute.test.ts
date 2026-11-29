// Review-Welle 2, E6: Die Topbar-Hilfe ist die einzige Hilfe der Seite – das Thema folgt Fenster bzw. Seite.
import { describe, expect, it } from "vitest"
import { readdirSync } from "node:fs"
import { join } from "node:path"
import { helpTopicFor } from "./topicForRoute"

const CORE = new Set(readdirSync(join(__dirname, "de")).filter((f) => f.endsWith(".md")).map((f) => f.slice(0, -3)))

describe("helpTopicFor", () => {
  it.each([
    ["vms"], ["mcp"], ["llm"], ["plugins"], ["extensions"], ["credentials"], ["zahnfee"], ["containers"], ["federation"], ["system"],
  ])("offenes Fenster ?section=%s → gleichnamiges Thema", (section) => {
    expect(helpTopicFor("/projects", section)).toBe(section)
  })

  it("weitere Fenster: users, modules, nodes, jobs, access, archive, Einstellungen", () => {
    expect(helpTopicFor("/admin", "users")).toBe("users")
    expect(helpTopicFor("/admin", "modules")).toBe("extensions")       // Artikel erklärt Modul vs. Extension
    expect(helpTopicFor("/admin", "system-settings")).toBe("admin")     // Abschnitt „Einstellungen“
    expect(helpTopicFor("/admin", "agent-rights")).toBe("access")
    expect(helpTopicFor("/admin", "scheduled-tasks")).toBe("butler")
  })

  it.each([
    ["/butler", "butler"], ["/skills", "skills"], ["/memory", "memory"], ["/datamining", "datamining"],
    ["/streaming", "streaming"], ["/teamchat", "teamchat"], ["/communication", "communication"],
    ["/dashboard", "dashboard"], ["/werkstatt/abc", "chat"], ["/buddy", "buddy"],
    ["/settings/agents", "agents"], ["/settings/projects", "projects"], ["/settings", "onboarding"],
    ["/admin", "system"], ["/vault", "vault"],
  ])("Seite %s → %s", (path, topic) => {
    expect(helpTopicFor(path, null)).toBe(topic)
  })

  it("alte Fenster-Adressen ohne section treffen ihr Thema", () => {
    for (const p of ["/vms", "/mcp", "/llm", "/plugins", "/extensions", "/credentials", "/zahnfee", "/federation", "/system", "/containers"]) {
      expect(helpTopicFor(p, null), p).toBe(p.slice(1))
    }
  })

  it("Fenster gewinnt vor der Seite", () => {
    expect(helpTopicFor("/butler", "vms")).toBe("vms")
  })

  it("Modul-Seite → gleichnamiges Modul-Thema, wenn es das Modul gibt; sonst Vorgabe", () => {
    const known = (id: string) => id === "haushaltsbuch"
    expect(helpTopicFor("/haushaltsbuch/konten", null, "onboarding", known)).toBe("haushaltsbuch")
    expect(helpTopicFor("/unbekannt", null, "projects", known)).toBe("projects")
    expect(helpTopicFor("/unbekannt", null)).toBe("onboarding")
  })

  it("unbekannte section fällt auf die Seite zurück", () => {
    expect(helpTopicFor("/memory", "gibtsnicht")).toBe("memory")
  })

  it("jedes zugeordnete Kern-Thema hat einen Artikel (de)", () => {
    const sections = ["users", "modules", "plugins", "credentials", "mcp", "llm", "extensions", "system", "system-settings",
      "containers", "vms", "nodes", "jobs", "scheduled-tasks", "access", "archive", "federation", "zahnfee", "agent-rights"]
    const paths = ["/settings", "/dashboard", "/buddy", "/werkstatt", "/projects", "/communication", "/teamchat", "/butler",
      "/skills", "/streaming", "/datamining", "/memory", "/vault", "/admin", "/help", "/office"]
    for (const s of sections) expect(CORE.has(helpTopicFor("/x", s)), s).toBe(true)
    for (const p of paths) expect(CORE.has(helpTopicFor(p, null)), p).toBe(true)
  })
})
