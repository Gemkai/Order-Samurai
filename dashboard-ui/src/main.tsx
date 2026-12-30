import { Component, StrictMode, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/700.css'
import './index.css'
import App from './App.tsx'

// Without a boundary, one malformed WS frame or a payload-contract drift throws
// during render and leaves a permanent blank page. Catch it, show a recoverable
// message + reload, instead of a white screen.
class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) { return { error } }
  render() {
    if (this.state.error) {
      return (
        <div className="mono" style={{ color: 'var(--sword)', padding: 40 }}>
          Dashboard hit a render error: {String(this.state.error.message || this.state.error)}
          <br />
          <button style={{ marginTop: 16 }} onClick={() => location.reload()}>Reload</button>
        </div>
      )
    }
    return this.props.children
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
