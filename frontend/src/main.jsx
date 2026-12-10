import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import '@fontsource/noto-sans-telugu/400.css'
import '@fontsource/noto-sans-telugu/600.css'
import '@fontsource/noto-sans-oriya/400.css'
import '@fontsource/noto-sans-oriya/600.css'
import './index.css'
import { AuthProvider, useAuth } from './auth'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Assess from './pages/Assess'
import Result from './pages/Result'
import History from './pages/History'
import Admin from './pages/Admin'
import ModelCard from './pages/ModelCard'
import Account from './pages/Account'

function Protected({ children, admin, account }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="grid min-h-screen place-items-center"><Spinner label="Loading" /></div>
  if (!user) return <Navigate to="/login" replace />
  if (user.must_change_password && !account) return <Navigate to="/account" replace />
  if (admin && user.role !== 'admin') return <Navigate to="/" replace />
  return <Layout>{children}</Layout>
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<Protected><Dashboard /></Protected>} />
          <Route path="/assess" element={<Protected><Assess /></Protected>} />
          <Route path="/predictions/:id" element={<Protected><Result /></Protected>} />
          <Route path="/history" element={<Protected><History /></Protected>} />
          <Route path="/model" element={<Protected><ModelCard /></Protected>} />
<Route path="/account" element={<Protected account><Account /></Protected>} />
          <Route path="/admin" element={<Protected admin><Admin /></Protected>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
)
