import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '../../../hooks/useAuth';
import { useAuthContext } from '@/context/AuthContext';
import Field from '@/components/ui/Field';
import CloudIcon from '@/assets/svg/cloud.svg?react';
import AuthLayout from '../AuthLayout';
import PasswordInput from '../PasswordInput';

const Login = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const navigate = useNavigate();
  const { loginUser, loading, error } = useAuth();
  const { loadUser } = useAuthContext();

  const handleLogin = async (e) => {
    e.preventDefault();
    try {
      await loginUser(email, password);
      await loadUser();
      navigate('/');
    } catch (err) {
      console.error(err);
      toast.error('Wrong email, username or password');
    }
  };

  return (
    <AuthLayout doodle={CloudIcon}>
      <h1 className="auth__title">Log in</h1>
      <form onSubmit={handleLogin} className="auth__fields">
        <Field label="Email or username" htmlFor="login-email">
          <input
            id="login-email"
            type="text"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </Field>
        <Field label="Password" htmlFor="login-password">
          <PasswordInput
            id="login-password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        {error && <p className="auth__error">{typeof error === 'string' ? error : 'Could not log in'}</p>}
        <button type="submit" className="btn btn--primary btn--lg btn--block" disabled={loading}>
          {loading ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="auth__switch">
        No account yet? <Link to="/register" className="link">Create one</Link>
      </p>
    </AuthLayout>
  );
};

export default Login;
