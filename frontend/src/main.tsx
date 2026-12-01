import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './styles.css'

// An iOS home-screen web clip has no reload button and can be restored from
// memory, so it keeps running the bundle it was launched with. Re-check the
// deployed entry script whenever the app is foregrounded and reload if the
// server now serves a different (content-hashed) build.
function watchForDeploys() {
  let reloading = false

  const check = async () => {
    if (reloading || document.visibilityState !== 'visible') return
    const current = document.querySelector<HTMLScriptElement>('script[type="module"][src]')?.src
    if (!current) return
    try {
      const res = await fetch(window.location.pathname, {
        cache: 'no-store',
        headers: { 'Cache-Control': 'no-cache' },
      })
      if (!res.ok) return
      const html = await res.text()
      const next = html.match(/src="([^"]*\/assets\/[^"]+\.js)"/)?.[1]
      if (!next) return
      if (new URL(next, window.location.href).href !== current) {
        reloading = true
        window.location.reload()
      }
    } catch {
      // Offline or server restarting: keep the current build and try later.
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void check()
  })
  window.addEventListener('pageshow', () => void check())
}

watchForDeploys()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
