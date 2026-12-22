import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '@/hooks/useAuth';
import Field from '@/components/ui/Field';
import { reasonOf } from '@/utils/errors';
import StarIcon from '@/assets/svg/star2.svg?react';
import AuthLayout from '../AuthLayout';
import PasswordInput from '../PasswordInput';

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
      toast.success('Account created, log in to continue');
      navigate('/login');
    } catch (err) {
      setError(reasonOf(err, 'The account was not created, try again'));
    }
  };

  return (
    <AuthLayout doodle={StarIcon}>
      <h1 className="auth__title">Create account</h1>
      <form className="auth__fields" onSubmit={handleSubmit}>
        <Field label="Username" htmlFor="reg-username">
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
        <Field label="Email" htmlFor="reg-email">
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
          label="Password"
          htmlFor="reg-password"
          help="At least 8 characters, with a letter and a digit."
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
          {loading ? 'Creating…' : 'Create account'}
        </button>
      </form>
      <p className="auth__switch">
        Have an account?{' '}
        <Link to="/login" className="link">
          Log in
        </Link>
      </p>
    </AuthLayout>
  );
};

export default Register;
