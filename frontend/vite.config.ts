import path from "path"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    // Update-Skripte und Modul-Installer bauen nach dist.neu und tauschen erst nach Erfolg (update-rollback.md, U2).
    outDir: process.env.HH_FRONTEND_OUTDIR || "dist",
    sourcemap: true,
    rollupOptions: {
      output: {
        manualChunks(id) {
          // Nur auf Paketgrenzen matchen: `node_modules/react` traf früher auch
          // react-force-graph-3d (→ three), react-markdown, react-syntax-highlighter
          // (→ refractor) usw. und zog sie alle in den Start-Chunk (Review 29.11.2026, B).
          if (/node_modules\/(react|react-dom|react-router|react-router-dom|scheduler)\//.test(id)) return "vendor-react"
          // lucide-react NICHT in einen festen Chunk zwingen: Seit module-icon.ts die
          // Icons über lucide-react/dynamic nachlädt, würde die Regel alle ~1.950
          // Icon-Dateien (auch die dynamischen) in den Start-Chunk ziehen. Rollup
          // verteilt die statisch genutzten Icons so auf die Chunks ihrer Nutzer.
          if (id.includes("node_modules/clsx") || id.includes("node_modules/tailwind-merge")) return "vendor-ui"
          // Keine d3-Regel mehr: d3-* kommt nur noch transitiv über den lazy geladenen
          // 3D-Graphen (react-force-graph-3d) und landet so in dessen Chunk statt im Start.
          // Keine feste @xyflow-Regel: Der Chunk nahm geteilte Pakete (zustand,
          // use-sync-external-store, react/jsx-runtime) mit und wurde so vom Start
          // geladen, obwohl nur Butler/Blueprint den Graph-Editor brauchen.
          if (id.includes("node_modules/i18next") || id.includes("node_modules/react-i18next")) return "vendor-i18n"
          if (id.includes("node_modules/@tiptap") || id.includes("node_modules/prosemirror-") || id.includes("node_modules/marked")) return "vendor-prose"
        },
      },
    },
  },
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
        ws: true,
      },
      "/vnc-ws": {
        target: "ws://127.0.0.1:6080",
        ws: true,
        rewrite: (p) => p.replace(/^\/vnc-ws/, ""),
      },
    },
  },
})
