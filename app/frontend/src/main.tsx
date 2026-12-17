import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import App from './App.tsx'

const Studio = lazy(() => import('./studio'))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "") || "/"}>
      <Suspense>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="*" element={<Studio />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
)
