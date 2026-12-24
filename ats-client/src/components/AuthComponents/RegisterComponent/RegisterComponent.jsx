import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '@/hooks/useAuth';
import Field from '@/components/ui/Field';
import { reasonOf } from '@/utils/errors';
import StarIcon from '@/assets/svg/star2.svg?react';
import AuthLayout from '../AuthLayout';
import PasswordInput from '../PasswordInput';
import { t } from '@/i18n';
import T from '@/i18n/T';

const Register = () => {
  const [formData, setFormData] = useState({ username: '', email: '', password: '' });
  const [error, setError] = useState('');
  const navigate = useNavigate();
  const { registerUser, loading } = useAuth();

  const handleChange = (e) => setFormData((prev) => ({ ...prev, [e.target.name]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await registerUser(formData);
      toast.success(t('Account created, log in to continue'));
      navigate('/login');
    } catch (err) {
      setError(reasonOf(err, t('The account was not created, try again')));
    }
  };

  return (
    <AuthLayout doodle={StarIcon}>
      <h1 className="auth__title">{t('Create account')}</h1>
      <form className="auth__fields" onSubmit={handleSubmit}>
        <Field label={t('Username')} htmlFor="reg-username">
          <input
            id="reg-username"
            name="username"
            type="text"
            autoComplete="username"
            value={formData.username}
            onChange={handleChange}
            required
          />
        </Field>
        <Field label={t('Email')} htmlFor="reg-email">
          <input
            id="reg-email"
            name="email"
            type="email"
            autoComplete="email"
            value={formData.email}
            onChange={handleChange}
            required
          />
        </Field>
        <Field
          label={t('Password')}
          htmlFor="reg-password"
          help={t('At least 8 characters, with a letter and a digit.')}
        >
          <PasswordInput
            id="reg-password"
            name="password"
            autoComplete="new-password"
            value={formData.password}
            onChange={handleChange}
          />
        </Field>
        {error && <p className="auth__error">{error}</p>}
        <button type="submit" className="btn btn--primary btn--block" disabled={loading}>
          {loading ? t('Creating…') : t('Create account')}
        </button>
      </form>
      <p className="auth__switch">
        <T
          text="Have an account? {link}"
          link={
            <Link to="/login" className="link">
              {t('Log in')}
            </Link>
          }
        />
      </p>
    </AuthLayout>
  );
};

export default Register;
