import { useState, useEffect, lazy, Suspense } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { useAuthContext } from './context/AuthContext';
import { Toaster } from 'react-hot-toast';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import ErrorBoundary from '@/components/ui/ErrorBoundary';
import HeaderComponent from './components/HeaderComponent/HeaderComponent';
import { t } from '@/i18n';
import './App.scss';

// Lazy pages
const Dashboard = lazy(() => import('./pages/Dashboard'));
const LoginComponent = lazy(
  () => import('./components/AuthComponents/LoginComponent/LoginComponent')
);
const RegisterComponent = lazy(
  () => import('./components/AuthComponents/RegisterComponent/RegisterComponent')
);
const StrategyPage = lazy(() => import('./pages/Strategy/StrategyPage'));
const AnalyticsPage = lazy(() => import('./pages/Analytics/AnalyticsPage'));
const BacktestPage = lazy(() => import('./pages/Backtest/BacktestPage'));
const TradingPage = lazy(() => import('./pages/Trading/TradingPage'));
const SettingsPage = lazy(() => import('./pages/Settings/SettingsPage'));
const AdvisorPage = lazy(() => import('./pages/Advisor/AdvisorPage'));
const EvidencePage = lazy(() => import('./pages/Evidence/EvidencePage'));

const toastStyle = {
  background: 'var(--raised)',
  color: 'var(--text)',
  border: '1px solid var(--line-strong)',
  borderRadius: 'var(--radius)',
  padding: '12px 16px',
  fontSize: 'var(--fs-body)',
  lineHeight: '24px',
  boxShadow: 'var(--shadow-float)',
};

const App = () => {
  const { user, status, loadUser, logout } = useAuthContext();
  const [longLoad, setLongLoad] = useState(false);
  const loading = status === 'loading';
  const { pathname } = useLocation();

  // A link at the bottom of one page opened the next one in the middle.
  useEffect(() => {
    window.scrollTo(0, 0); // its promise must not be returned as a clean-up
  }, [pathname]);

  useEffect(() => {
    if (loading) {
      const timer = setTimeout(() => setLongLoad(true), 10000);
      return () => clearTimeout(timer);
    }
  }, [loading]);

  if (loading) {
    return (
      <div className="app-loading">
        <LoaderSpinner size={24} label={t('Connecting to the server')} showLabel />
        {longLoad && (
          <p className="app-loading__note">
            {t(
              'The server is slow to answer. If the page has not loaded in a minute, contact the developer.'
            )}
          </p>
        )}
      </div>
    );
  }

  if (status === 'unreachable') {
    return (
      <div className="app-loading">
        <p>{t('The server does not answer.')}</p>
        <p className="app-loading__note">
          {t('ATS tries again every ten seconds and opens as soon as the server is back.')}
        </p>
        <button type="button" className="btn btn--secondary" onClick={loadUser}>
          {t('Try now')}
        </button>
      </div>
    );
  }

  const page = (element) => (user ? element : <Navigate to="/login" replace />);

  return (
    <div className="app">
      <HeaderComponent user={user} onLogout={logout} />
      <main className="app__main">
        <ErrorBoundary key={pathname}>
          <Suspense
            fallback={
              <div className="app-loading app-loading--inline">
                <LoaderSpinner />
              </div>
            }
          >
            <Routes>
              <Route path="/" element={page(<Dashboard />)} />
              <Route path="/login" element={<LoginComponent />} />
              <Route path="/register" element={<RegisterComponent />} />
              <Route path="/trades" element={page(<TradingPage />)} />
              <Route path="/settings" element={page(<SettingsPage />)} />
              <Route path="/strategy" element={page(<StrategyPage />)} />
              <Route path="/analytics" element={page(<AnalyticsPage />)} />
              <Route path="/backtest" element={page(<BacktestPage />)} />
              <Route path="/advisor" element={page(<AdvisorPage />)} />
              <Route path="/advisor/evidence" element={page(<EvidencePage />)} />
            </Routes>
          </Suspense>
        </ErrorBoundary>
      </main>
      <Toaster
        position="bottom-right"
        toastOptions={{
          duration: 4000,
          style: toastStyle,
          success: { iconTheme: { primary: '#4cc38a', secondary: '#141415' } },
          error: { iconTheme: { primary: '#ef6a6e', secondary: '#141415' } },
        }}
      />
    </div>
  );
};

export default App;
