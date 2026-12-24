import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import { useAuthContext } from '@/context/AuthContext';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import { reasonOf } from '@/utils/errors';
import { date } from '@/utils/format';
import { t } from '@/i18n';

const AccountInfoCard = () => {
  const { fetchUserSettings, updateUserProfile, userSettings, loadingUser, updatingUser } =
    useSettingsApi();
  const { setUser } = useAuthContext();
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  useEffect(() => {
    fetchUserSettings();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (userSettings) {
      setUsername(userSettings.username || '');
      setEmail(userSettings.email || '');
    }
  }, [userSettings]);

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      const saved = await updateUserProfile({ username, email, password: password || undefined });
      setUsername(saved.username);
      setEmail(saved.email);
      setPassword('');
      setUser((user) => ({ ...user, ...saved })); // the name in the header
      toast.success(t('Account saved'));
    } catch (err) {
      toast.error(reasonOf(err, t('The account was not saved, try again')));
    }
  };

  return (
    <Card as="form" onSubmit={handleSave}>
      <div className="form-grid form-grid--3">
        <Field label={t('Username')} htmlFor="acc-username">
          <input
            id="acc-username"
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            disabled={loadingUser}
          />
        </Field>
        <Field label={t('Email')} htmlFor="acc-email">
          <input
            id="acc-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={loadingUser}
          />
        </Field>
        <Field
          label={t('New password')}
          htmlFor="acc-password"
          help={t('Leave it empty to keep your password. A new one logs out your other devices.')}
        >
          <input
            id="acc-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={loadingUser}
          />
        </Field>
      </div>
      <div className="settings-actions">
        {userSettings?.created_at && (
          <p className="settings-actions__note">
            {t('Member since {date}', { date: date(userSettings.created_at) })}
          </p>
        )}
        <button type="submit" className="btn btn--primary" disabled={updatingUser || loadingUser}>
          {updatingUser ? t('Saving…') : t('Save account')}
        </button>
      </div>
    </Card>
  );
};

export default AccountInfoCard;
