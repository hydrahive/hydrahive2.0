import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { i18nReady } from './i18n'
import App from './App.tsx'
import { applyTheme, getStoredTheme } from './shared/theme'
import { applyLook, getStoredLook } from './shared/look'

applyTheme(getStoredTheme())
applyLook(getStoredLook())

// Erst rendern, wenn die aktive Sprache geladen ist (Englisch lädt lazy nach).
void i18nReady.then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})
