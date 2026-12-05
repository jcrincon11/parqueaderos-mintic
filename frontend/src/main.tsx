import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ToastProvider } from './components/ui'
import './index.css'
import AdminLayout from './pages/admin/AdminLayout'
import Audit from './pages/admin/Audit'
import Dashboard from './pages/admin/Dashboard'
import Links from './pages/admin/Links'
import Periods from './pages/admin/Periods'
import Slots from './pages/admin/Slots'
import Portal from './pages/Portal'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/admin" replace />} />
          <Route path="/admin" element={<AdminLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="plazas" element={<Slots />} />
            <Route path="periodos" element={<Periods />} />
            <Route path="enlaces" element={<Links />} />
            <Route path="auditoria" element={<Audit />} />
          </Route>
          <Route path="/registro/:token" element={<Portal />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  </StrictMode>,
)
