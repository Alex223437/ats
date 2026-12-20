import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import { date } from '@/utils/format';

const AccountInfoCard = () => {
  const { fetchUserSettings, updateUserProfile, userSettings, loadingUser, updatingUser } =
    useSettingsApi();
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
      await updateUserProfile({ username, email, password: password || undefined });
      setPassword('');
      toast.success('Account saved');
    } catch {
      toast.error('The account was not saved, try again');
    }
  };

  return (
    <Card
      as="form"
      onSubmit={handleSave}
      title="Sign-in details"
      subtitle={userSettings?.created_at ? `Member since ${date(userSettings.created_at)}` : undefined}
    >
      <div className="settings-fields">
        <div className="form-grid">
          <Field label="Username" htmlFor="acc-username">
            <input
              id="acc-username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              disabled={loadingUser}
            />
          </Field>
          <Field label="Email" htmlFor="acc-email">
            <input
              id="acc-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={loadingUser}
            />
          </Field>
        </div>
        <Field label="New password" htmlFor="acc-password" help="Leave it empty to keep your password.">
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
        <button type="submit" className="btn btn--primary" disabled={updatingUser || loadingUser}>
          {updatingUser ? 'Saving…' : 'Save account'}
        </button>
      </div>
    </Card>
  );
};

export default AccountInfoCard;
