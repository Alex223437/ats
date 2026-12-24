import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../../../hooks/useAuth';
import { useAuthContext } from '@/context/AuthContext';
import Field from '@/components/ui/Field';
import CloudIcon from '@/assets/svg/cloud.svg?react';
import AuthLayout from '../AuthLayout';
import PasswordInput from '../PasswordInput';
import { t } from '@/i18n';
import T from '@/i18n/T';

const Login = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const { loginUser, loading } = useAuth();
  const { loadUser } = useAuthContext();

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await loginUser(email, password);
      await loadUser();
      navigate('/');
    } catch (err) {
      setError(
        err?.response?.status === 401
          ? t('Wrong email, username or password.')
          : t('Could not reach the server, try again in a minute.')
      );
    }
  };

  return (
    <AuthLayout doodle={CloudIcon}>
      <h1 className="auth__title">{t('Log in')}</h1>
      <form onSubmit={handleLogin} className="auth__fields">
        <Field label={t('Email or username')} htmlFor="login-email">
          <input
            id="login-email"
            type="text"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </Field>
        <Field label={t('Password')} htmlFor="login-password">
          <PasswordInput
            id="login-password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        {error && <p className="auth__error">{error}</p>}
        <button type="submit" className="btn btn--primary btn--block" disabled={loading}>
          {loading ? t('Logging in…') : t('Log in')}
        </button>
      </form>
      <p className="auth__switch">
        <T
          text="No account yet? {link}"
          link={
            <Link to="/register" className="link">
              {t('Create one|account')}
            </Link>
          }
        />
      </p>
    </AuthLayout>
  );
};

export default Login;
