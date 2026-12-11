import { describe, expect, it } from "vitest"
import { agentAccess } from "./_ServerRow"
import type { ProjectServer } from "./types"

const base: ProjectServer = {
  kind: "container", id: "c1", name: "ct", owner: "till", desired_state: "running", actual_state: "running",
  cpu: 1, ram_mb: 512, network_mode: "nat", project_id: "p1",
}

describe("agentAccess (Ziel testbetrieb E1, Variante C)", () => {
  it("unprivilegiert: Agenten dürfen", () => {
    expect(agentAccess({ ...base, agent_safety: "ok" })).toEqual({ key: "servers.agent_ok", ok: true })
  })
  it("privilegiert oder unsicher ohne Freigabe: gesperrt, mit Freigabe: erlaubt", () => {
    expect(agentAccess({ ...base, agent_safety: "privileged" })?.ok).toBe(false)
    expect(agentAccess({ ...base, agent_safety: "unsafe" })).toEqual({ key: "servers.agent_unsafe", ok: false })
    for (const safety of ["privileged", "unsafe"] as const) {
      expect(agentAccess({ ...base, agent_safety: safety, agent_privileged_ok: true })).toEqual(
        { key: "servers.agent_privileged_allowed", ok: true })
    }
  })
  it("VMs und Container ohne Prüfung: kein Hinweis", () => {
    expect(agentAccess({ ...base, kind: "vm", agent_safety: "ok" })).toBeNull()
    expect(agentAccess(base)).toBeNull()
  })
})
