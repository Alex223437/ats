import { NavLink, Link } from 'react-router-dom';
import {
  LayoutDashboard,
  ArrowLeftRight,
  Workflow,
  ChartLine,
  FlaskConical,
  Compass,
  Settings,
  LogOut,
} from 'lucide-react';
import { toast } from 'react-hot-toast';
import logoMark from '../../assets/logo/logo-mark.png';
import './HeaderComponent.scss';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/trades', label: 'Trading', icon: ArrowLeftRight },
  { to: '/strategy', label: 'Strategies', icon: Workflow },
  { to: '/analytics', label: 'Analytics', icon: ChartLine },
  { to: '/backtest', label: 'Backtest', icon: FlaskConical },
  { to: '/advisor', label: 'Advisor', icon: Compass },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const HeaderComponent = ({ user, onLogout }) => {
  const handleLogout = async () => {
    try {
      await onLogout();
      toast.success('Logged out');
    } catch {
      toast.error('Could not log out, try again');
    }
  };

  return (
    <header className="topbar">
      <div className="topbar__inner">
        <Link to="/" className="topbar__brand" aria-label="ATS, automated trading system">
          <img src={logoMark} alt="" width="31" height="28" />
        </Link>

        {user && (
          <nav className="topbar__nav" aria-label="Main">
            {NAV.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={item.label}
                  className={({ isActive }) => `topbar__link${isActive ? ' is-active' : ''}`}
                >
                  <Icon aria-hidden="true" />
                  <span className="topbar__link-label">{item.label}</span>
                </NavLink>
              );
            })}
          </nav>
        )}

        <div className="topbar__user">
          {user ? (
            <>
              <span className="topbar__name" title={user.email}>
                {user.username || user.email}
              </span>
              <button type="button" className="btn btn--ghost btn--sm" onClick={handleLogout} aria-label="Log out">
                <LogOut aria-hidden="true" />
                <span className="topbar__logout-label">Log out</span>
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login" className="btn btn--ghost btn--sm">
                Log in
              </NavLink>
              <NavLink to="/register" className="btn btn--secondary btn--sm">
                Create account
              </NavLink>
            </>
          )}
        </div>
      </div>
    </header>
  );
};

export default HeaderComponent;
