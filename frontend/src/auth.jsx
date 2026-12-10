import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, token } from './api'

const AuthCtx = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const logout = useCallback(() => { token.clear(); setUser(null) }, [])

  useEffect(() => {
    const onLogout = () => setUser(null)
    window.addEventListener('cardioxai:logout', onLogout)
    if (token.get()) {
      api.me().then(setUser).catch(() => token.clear()).finally(() => setLoading(false))
    } else setLoading(false)
    return () => window.removeEventListener('cardioxai:logout', onLogout)
  }, [])

  const login = async (email, password) => {
    const t = await api.login(email, password)
    token.set(t.access_token)
    setUser(await api.me())
  }

  return <AuthCtx.Provider value={{ user, setUser, loading, login, logout }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)
