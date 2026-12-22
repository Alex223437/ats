import { useEffect, useRef, useState } from 'react';
import { NavLink, Link, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  ArrowLeftRight,
  Workflow,
  ChartLine,
  FlaskConical,
  Compass,
  Settings,
  LogOut,
  Menu,
  X,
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

/** Logo, pages and account; on narrow screens the pages and the account are in a menu. */
const HeaderComponent = ({ user, onLogout }) => {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const ref = useRef(null);

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    const onPointer = (e) => !ref.current?.contains(e.target) && setOpen(false);
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [open]);

  const handleLogout = async () => {
    setOpen(false);
    try {
      await onLogout();
      toast.success('Logged out');
    } catch {
      toast.error('Could not log out, try again');
    }
  };

  return (
    <header className="topbar" ref={ref}>
      <div className="topbar__inner">
        <Link to="/" className="topbar__brand" aria-label="ATS, automated trading system">
          <img src={logoMark} alt="" width="31" height="28" />
        </Link>

        {user ? (
          <>
            <div id="main-menu" className={`topbar__menu${open ? ' is-open' : ''}`}>
              <nav className="topbar__nav" aria-label="Main">
                {NAV.map(({ to, label, icon: Icon, end }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={end}
                    onClick={() => setOpen(false)}
                    className={({ isActive }) => `topbar__link${isActive ? ' is-active' : ''}`}
                  >
                    <Icon aria-hidden="true" />
                    {label}
                  </NavLink>
                ))}
              </nav>
              <div className="topbar__user">
                <span className="topbar__name" title={user.email}>
                  {user.username || user.email}
                </span>
                <button type="button" className="btn btn--ghost btn--sm" onClick={handleLogout}>
                  <LogOut aria-hidden="true" />
                  Log out
                </button>
              </div>
            </div>
            <button
              type="button"
              className="icon-btn topbar__toggle"
              aria-label={open ? 'Close the menu' : 'Open the menu'}
              aria-expanded={open}
              aria-controls="main-menu"
              onClick={() => setOpen((v) => !v)}
            >
              {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
            </button>
          </>
        ) : (
          <div className="topbar__guest">
            <NavLink to="/login" className="btn btn--ghost btn--sm">
              Log in
            </NavLink>
            <NavLink to="/register" className="btn btn--secondary btn--sm">
              Create account
            </NavLink>
          </div>
        )}
      </div>
    </header>
  );
};

export default HeaderComponent;
