// Review-Welle 2, W2b/E3: das eine MCP-Fenster mit Lesemodus für Nicht-Admins.
import { renderToStaticMarkup } from "react-dom/server"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

const h = vi.hoisted(() => ({ rolle: "admin" }))
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (k: string) => k }) }))
vi.mock("@/features/auth/useAuthStore", () => ({ useAuthStore: (sel: (s: { role: string }) => unknown) => sel({ role: h.rolle }) }))
vi.mock("@/features/mcp/api", () => ({ mcpApi: { list: () => new Promise(() => {}) } }))
vi.mock("./AdminOverlay", () => ({
  AdminOverlay: ({ children, headerActions, eyebrow }: { children: ReactNode; headerActions?: ReactNode; eyebrow?: string }) =>
    <div data-eyebrow={eyebrow}><header>{headerActions}</header>{children}</div>,
}))
vi.mock("@/features/mcp/McpServerForm", () => ({
  McpServerForm: ({ readOnly }: { readOnly?: boolean }) => <div data-form-readonly={String(Boolean(readOnly))} />,
}))
vi.mock("@/features/mcp/QuickAddPanel", () => ({ QuickAddPanel: () => <div data-quick-add-panel="1" /> }))
vi.mock("@/features/mcp/NewMcpServerDialog", () => ({ NewMcpServerDialog: () => <div data-new-dialog="1" /> }))
import { McpOverlay } from "./McpOverlay"
import type { McpServer } from "@/features/mcp/types"

const server = { id: "fs", name: "Filesystem" } as McpServer
const render = (role: string, servers: McpServer[] = [server]) => {
  h.rolle = role
  return renderToStaticMarkup(<McpOverlay onClose={() => {}} initialServers={servers} />)
}

describe("MCP-Fenster (E3)", () => {
  it("Nutzer: Lesemodus – keine Neu-/Schnell-hinzufügen-Knöpfe, Formular schreibgeschützt", () => {
    const html = render("user")
    expect(html).not.toContain('data-mcp-new="1"')
    expect(html).not.toContain('data-mcp-quick-add="1"')
    expect(html).not.toContain("data-quick-add-panel")
    expect(html).toContain('data-form-readonly="true"')
    expect(html).toContain('data-mcp-server="fs"')          // Server bleiben sichtbar
    expect(html).toContain('data-eyebrow="overlay.read_only_badge"')
  })

  it("Admin: Neu-Knopf, Schnell hinzufügen, Formular beschreibbar", () => {
    const html = render("admin")
    expect(html).toContain('data-mcp-new="1"')
    expect(html).toContain('data-mcp-quick-add="1"')
    expect(html).toContain('data-form-readonly="false"')
  })

  it("Nutzer ohne Server: Hinweis statt QuickAdd", () => {
    const html = render("user", [])
    expect(html).toContain('data-mcp-readonly-hint="1"')
    expect(html).not.toContain("data-quick-add-panel")
  })

  it("Admin ohne Server: QuickAdd", () => {
    expect(render("admin", [])).toContain('data-quick-add-panel="1"')
  })
})
