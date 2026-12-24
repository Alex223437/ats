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
import { language, LANGUAGES, setLanguage, t } from '@/i18n';
import './HeaderComponent.scss';

const NAV = [
  { to: '/', label: t('Dashboard'), icon: LayoutDashboard, end: true },
  { to: '/trades', label: t('Trading'), icon: ArrowLeftRight },
  { to: '/strategy', label: t('Strategies'), icon: Workflow },
  { to: '/analytics', label: t('Analytics'), icon: ChartLine },
  { to: '/backtest', label: t('Backtest'), icon: FlaskConical },
  { to: '/advisor', label: t('Advisor'), icon: Compass },
  { to: '/settings', label: t('Settings'), icon: Settings },
];

/** Before signing in there are no settings, so the other language is offered here. */
const other = LANGUAGES.find(({ value }) => value !== language);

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
      toast.success(t('Logged out'));
    } catch {
      toast.error(t('Could not log out, try again'));
    }
  };

  return (
    <header className="topbar" ref={ref}>
      <div className="topbar__inner">
        <Link to="/" className="topbar__brand" aria-label={t('ATS, automated trading system')}>
          <img src={logoMark} alt="" width="31" height="28" />
        </Link>

        {user ? (
          <>
            <div id="main-menu" className={`topbar__menu${open ? ' is-open' : ''}`}>
              <nav className="topbar__nav" aria-label={t('Main')}>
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
                  {t('Log out')}
                </button>
              </div>
            </div>
            <button
              type="button"
              className="icon-btn topbar__toggle"
              aria-label={open ? t('Close the menu') : t('Open the menu')}
              aria-expanded={open}
              aria-controls="main-menu"
              onClick={() => setOpen((v) => !v)}
            >
              {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
            </button>
          </>
        ) : (
          <div className="topbar__guest">
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              lang={other.value}
              onClick={() => setLanguage(other.value)}
            >
              {other.label}
            </button>
            <NavLink to="/login" className="btn btn--ghost btn--sm">
              {t('Log in')}
            </NavLink>
            <NavLink to="/register" className="btn btn--secondary btn--sm">
              {t('Create account')}
            </NavLink>
          </div>
        )}
      </div>
    </header>
  );
};

export default HeaderComponent;
