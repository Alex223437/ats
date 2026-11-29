import { useState, useEffect, lazy } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuthContext } from './context/AuthContext';
import ThemeAwareToaster from './ThemeAwareToaster';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import HeaderComponent from './components/HeaderComponent/HeaderComponent';
import './App.css';

// Lazy pages
const Dashboard = lazy(() => import('./pages/Dashboard'));
const LoginComponent = lazy(() => import('./components/AuthComponents/LoginComponent/LoginComponent'));
const RegisterComponent = lazy(() => import('./components/AuthComponents/RegisterComponent/RegisterComponent'));
const StrategyPage = lazy(() => import('./pages/Strategy/StrategyPage'))
const AnalyticsPage = lazy(() => import('./pages/Analytics/AnalyticsPage'));
const BacktestPage = lazy(() => import('./pages/Backtest/BacktestPage'));
const TradingPage = lazy(() => import('./pages/Trading/TradingPage'));
const SettingsPage = lazy(() => import('./pages/Settings/SettingsPage'));


const App = () => {
  const { user, logout, loading } = useAuthContext();
  const [longLoad, setLongLoad] = useState(false);

  useEffect(() => {
    if (loading) {
      const timer = setTimeout(() => setLongLoad(true), 10000); 
      return () => clearTimeout(timer);
    }
  }, [loading]);

  if (loading) {
    return (
      <div className="loading-overlay">
        <LoaderSpinner size={90} color="#c084fc" />
        {longLoad && (
          <p className="loading-text">
            The server is responding slowly. If the page doesn’t load within a minute, please contact the developer.
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="App">
      <HeaderComponent user={user} onLogout={logout} />
      <main className="main">
        <Routes>
          <Route path="/" element={user ? <Dashboard /> : <Navigate to="/login" replace />} />
          <Route path="/login" element={<LoginComponent />} />
          <Route path="/register" element={<RegisterComponent />} />
          <Route path="/trades" element={user ? <TradingPage /> : <Navigate to="/login" replace />} />
          <Route path="/settings" element={ user ? (<SettingsPage/>) : <Navigate to="/login" replace />} />
          <Route path="/strategy" element={user ? <StrategyPage /> : <Navigate to="/login" replace />} />
          <Route path="/analytics" element={user ? <AnalyticsPage /> : <Navigate to="/login" replace />} />
          <Route path="/backtest" element={user ? <BacktestPage /> : <Navigate to="/login" replace />} />
        </Routes>
      </main>
      <ThemeAwareToaster/>
    </div>
  );
};

export default App;