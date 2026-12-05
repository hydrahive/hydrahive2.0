/** Klartext des shell_exec-Ergebnisses (core tools/_shell_output.py) zurück in die Felder lesen. */

export interface ShellOutput {
  exit_code?: number
  stdout?: string
  stderr?: string
  timed_out?: boolean
}

const STDOUT_MARK = "\n--- stdout ---\n"
const STDERR_MARK = "\n--- stderr ---\n"

export function parsePlain(content: string): ShellOutput | null {
  const body = content.replace(/^FEHLER: [^\n]*\n/, "")
  const m = /^exit_code: (-?\d+)\n/.exec(body)
  if (!m) return null
  const cut = body.indexOf(STDOUT_MARK)
  if (cut < 0) return null
  const head = body.slice(0, cut)
  let rest = body.slice(cut + STDOUT_MARK.length)
  let stderr = ""
  const errAt = rest.lastIndexOf(STDERR_MARK)
  if (errAt >= 0) {
    stderr = rest.slice(errAt + STDERR_MARK.length)
    rest = rest.slice(0, errAt)
  }
  return { exit_code: Number(m[1]), stdout: rest, stderr, timed_out: /\ntimed_out: true(\n|$)/.test(head) }
}
