import { lazy, Suspense } from "react"

/**
 * Markdown ohne react-markdown/refractor im Startpfad (Review 29.11.2026, Etappe B).
 *
 * Für Stellen, die auf jeder Seite gerendert werden (z. B. der Hilfe-Assistent im
 * Layout). Bis der Markdown-Chunk da ist, steht der Text roh mit Zeilenumbrüchen,
 * damit nichts leer bleibt. Seiten, die ohnehin lazy laden, nutzen weiter Markdown direkt.
 */
const Markdown = lazy(() => import("./Markdown").then((m) => ({ default: m.Markdown })))

export function LazyMarkdown({ text }: { text: string }) {
  return (
    <Suspense fallback={<div className="whitespace-pre-wrap">{text}</div>}>
      <Markdown text={text} />
    </Suspense>
  )
}
