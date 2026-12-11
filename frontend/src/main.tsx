import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth'
import { ToastProvider } from './components/ui'
import './index.css'
import Activate from './pages/Activate'
import Account from './pages/admin/Account'
import AdminLayout, { RequirePerm } from './pages/admin/AdminLayout'
import Audit from './pages/admin/Audit'
import Dashboard from './pages/admin/Dashboard'
import Links from './pages/admin/Links'
import Periods from './pages/admin/Periods'
import Slots from './pages/admin/Slots'
import Users from './pages/admin/Users'
import QrPorteria from './pages/admin/QrPorteria'
import Ingreso from './pages/gate/Ingreso'
import MiCuenta from './pages/gate/MiCuenta'
import Ocupacion from './pages/gate/Ocupacion'
import Porteria from './pages/gate/Porteria'
import Ticket from './pages/gate/Ticket'
import Portal from './pages/Portal'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Navigate to="/admin" replace />} />
            <Route path="/admin" element={<AdminLayout />}>
              <Route index element={<Dashboard />} />
              <Route path="plazas" element={<Slots />} />
              <Route path="periodos" element={<Periods />} />
              <Route path="enlaces" element={<RequirePerm perm="links"><Links /></RequirePerm>} />
              <Route path="auditoria" element={<RequirePerm perm="audit"><Audit /></RequirePerm>} />
              <Route path="usuarios" element={<RequirePerm perm="critical"><Users /></RequirePerm>} />
              <Route path="cuenta" element={<Account />} />
              <Route path="qr" element={<RequirePerm perm="gate"><QrPorteria /></RequirePerm>} />
            </Route>
            <Route path="/registro/:token" element={<Portal />} />
            <Route path="/activar/:token" element={<Activate />} />
            <Route path="/ingreso" element={<Ingreso />} />
            <Route path="/ingreso/ticket/:code" element={<Ticket />} />
            <Route path="/porteria" element={<Porteria />} />
            <Route path="/ocupacion" element={<Ocupacion />} />
            <Route path="/mi-cuenta" element={<MiCuenta />} />
            <Route path="*" element={<Navigate to="/admin" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  </StrictMode>,
)
