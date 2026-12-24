import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import api, { onSessionEnd } from '../services/apiService';
import { t } from '@/i18n';

const REFRESH_EVERY = 5 * 60 * 1000;
const RETRY_EVERY = 10 * 1000;

const AuthContext = createContext();

/** Who is logged in. Only the server's word ends a session, never a request that failed. */
export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  // 'loading' until the server answers for the first time, 'unreachable' when it does not.
  const [status, setStatus] = useState('loading');

  const loggedIn = useRef(false);
  loggedIn.current = Boolean(user);

  const loadUser = useCallback(async () => {
    try {
      setUser((await api.get('/users/me')).data);
      setStatus('ready');
    } catch (error) {
      setStatus(error.response?.status === 401 ? 'ready' : 'unreachable');
    }
  }, []);

  const logout = useCallback(async () => {
    await api.post('/logout');
    setUser(null);
  }, []);

  useEffect(() => {
    onSessionEnd(() => {
      if (loggedIn.current) toast(t('Your session has ended, log in again'), { id: 'session-end' });
      setUser(null);
    });
    loadUser();
  }, [loadUser]);

  useEffect(() => {
    if (status !== 'unreachable') return undefined;
    const timer = setInterval(loadUser, RETRY_EVERY);
    return () => clearInterval(timer);
  }, [status, loadUser]);

  // An open page keeps the session alive; an outage of the server is waited out.
  const active = Boolean(user);
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(() => api.get('/refresh').catch(() => {}), REFRESH_EVERY);
    return () => clearInterval(timer);
  }, [active]);

  return (
    <AuthContext.Provider value={{ user, setUser, status, loadUser, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuthContext = () => useContext(AuthContext);
