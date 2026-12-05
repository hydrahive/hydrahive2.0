import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { ShellExecCard } from "./ShellExecCard"
import { parsePlain } from "./shellPlain"

describe("ShellExecCard", () => {
  it("liest den Klartext des gespeicherten Verlaufs", () => {
    const d = parsePlain("exit_code: 2\n--- stdout ---\nzeile1\nzeile2\n--- stderr ---\nkaputt")
    expect(d).toEqual({ exit_code: 2, stdout: "zeile1\nzeile2", stderr: "kaputt", timed_out: false })
  })

  it("erkennt Timeout mit FEHLER-Zeile davor", () => {
    const d = parsePlain("FEHLER: Timeout nach 5s\nexit_code: -1\ntimed_out: true\n--- stdout ---\nbisher")
    expect(d?.timed_out).toBe(true)
    expect(d?.stdout).toBe("bisher")
  })

  it("fremder Text ist kein Shell-Ergebnis", () => {
    expect(parsePlain("irgendwas")).toBeNull()
  })

  it("rendert JSON (Live) und Klartext (Verlauf) gleich", () => {
    const live = renderToStaticMarkup(<ShellExecCard content={JSON.stringify({ exit_code: 0, stdout: "hallo", stderr: "" })} />)
    const stored = renderToStaticMarkup(<ShellExecCard content={"exit_code: 0\n--- stdout ---\nhallo"} />)
    expect(live).toContain("hallo")
    expect(live).toMatch(/exit (<!-- -->)?0/)
    expect(stored).toBe(live)
  })
})
