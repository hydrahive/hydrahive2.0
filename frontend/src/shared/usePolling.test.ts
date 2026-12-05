import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

// Mini-Renderer ohne DOM: useRef/useEffect je Aufrufstelle (Slot), Effekte laufen
// synchron, bei gleichen deps nicht erneut; unmount() ruft alle Aufräumfunktionen.
const h = vi.hoisted(() => ({ i: 0, slots: [] as { ref?: { current: unknown }; deps?: unknown[]; cleanup?: () => void }[] }))
vi.mock("react", () => ({
  useRef: (v: unknown) => {
    const s = (h.slots[h.i++] ??= {})
    return (s.ref ??= { current: v })
  },
  useEffect: (fn: () => void | (() => void), deps?: unknown[]) => {
    const s = (h.slots[h.i++] ??= {})
    if (s.deps && deps && deps.length === s.deps.length && deps.every((d, j) => Object.is(d, s.deps![j]))) return
    s.cleanup?.()
    s.deps = deps
    s.cleanup = fn() || undefined
  },
}))
import { startPolling, usePolling } from "./usePolling"

class FakeDoc extends EventTarget {
  visibilityState: "visible" | "hidden" = "visible"
  set(v: "visible" | "hidden") { this.visibilityState = v; this.dispatchEvent(new Event("visibilitychange")) }
}

let doc: FakeDoc
beforeEach(() => {
  vi.useFakeTimers()
  doc = new FakeDoc()
  vi.stubGlobal("document", doc)
  h.i = 0; h.slots = []
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe("startPolling (W1)", () => {
  it("sichtbar: läuft im Takt, ohne Sofortaufruf beim Start", () => {
    const fn = vi.fn()
    startPolling(fn, 1000)
    expect(fn).toHaveBeenCalledTimes(0)
    vi.advanceTimersByTime(3000)
    expect(fn).toHaveBeenCalledTimes(3)
  })

  it("versteckt: keine Aufrufe; wieder sichtbar: sofort einer, dann Takt", () => {
    const fn = vi.fn()
    startPolling(fn, 1000)
    vi.advanceTimersByTime(1000)
    expect(fn).toHaveBeenCalledTimes(1)
    doc.set("hidden")
    vi.advanceTimersByTime(10_000)
    expect(fn).toHaveBeenCalledTimes(1)
    doc.set("visible")
    expect(fn).toHaveBeenCalledTimes(2)
    vi.advanceTimersByTime(999)
    expect(fn).toHaveBeenCalledTimes(2)
    vi.advanceTimersByTime(1)
    expect(fn).toHaveBeenCalledTimes(3)
  })

  it("Start bei verstecktem Tab: nichts, bis er sichtbar wird", () => {
    doc.visibilityState = "hidden"
    const fn = vi.fn()
    startPolling(fn, 1000)
    vi.advanceTimersByTime(5000)
    expect(fn).not.toHaveBeenCalled()
    doc.set("visible")
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it("doppeltes visible-Ereignis löst keinen Extra-Aufruf aus", () => {
    const fn = vi.fn()
    startPolling(fn, 1000)
    doc.set("visible")
    expect(fn).not.toHaveBeenCalled()
  })
})

describe("usePolling (W2)", () => {
  const useRender = (fn: () => unknown, ms: number | null) => { h.i = 0; usePolling(fn, ms) }
  const unmount = () => h.slots.forEach((s) => s.cleanup?.())

  it("Unmount stoppt das Polling und den visibility-Listener", () => {
    const fn = vi.fn()
    useRender(fn, 1000)
    vi.advanceTimersByTime(2000)
    expect(fn).toHaveBeenCalledTimes(2)
    unmount()
    vi.advanceTimersByTime(5000)
    doc.set("hidden"); doc.set("visible")
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it("wechselnde fn: es läuft immer die aktuelle, ohne Neustart des Takts", () => {
    const a = vi.fn(), b = vi.fn()
    useRender(a, 1000)
    vi.advanceTimersByTime(600)
    useRender(b, 1000)
    vi.advanceTimersByTime(400)
    expect(a).not.toHaveBeenCalled()
    expect(b).toHaveBeenCalledTimes(1)
  })

  it("ms = null schaltet ab, Wechsel des Intervalls startet neu", () => {
    const fn = vi.fn()
    useRender(fn, null)
    vi.advanceTimersByTime(5000)
    expect(fn).not.toHaveBeenCalled()
    useRender(fn, 2000)
    vi.advanceTimersByTime(2000)
    expect(fn).toHaveBeenCalledTimes(1)
    useRender(fn, null)
    vi.advanceTimersByTime(10_000)
    expect(fn).toHaveBeenCalledTimes(1)
  })
})
