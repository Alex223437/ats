import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import { t } from '@/i18n';

const NotificationSettingsCard = () => {
  const { fetchNotifications, updateNotifications, notificationSettings, updatingNotifications } =
    useSettingsApi();

  const [emailAlerts, setEmailAlerts] = useState(false);
  const [onSignal, setOnSignal] = useState(false);
  const [onOrderFilled, setOnOrderFilled] = useState(false);
  const [onError, setOnError] = useState(false);

  useEffect(() => {
    fetchNotifications();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (notificationSettings) {
      setEmailAlerts(notificationSettings.email_alerts_enabled);
      setOnSignal(notificationSettings.notify_on_signal);
      setOnOrderFilled(notificationSettings.notify_on_order_filled);
      setOnError(notificationSettings.notify_on_error);
    }
  }, [notificationSettings]);

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      await updateNotifications({
        email_alerts_enabled: emailAlerts,
        notify_on_signal: onSignal,
        notify_on_order_filled: onOrderFilled,
        notify_on_error: onError,
      });
      toast.success(t('Notifications saved'));
    } catch {
      toast.error(t('Notifications were not saved, try again'));
    }
  };

  const options = [
    ['signal', t('A strategy gives a signal'), onSignal, setOnSignal],
    ['filled', t('An order is filled'), onOrderFilled, setOnOrderFilled],
    ['error', t('Something goes wrong, for example a rejected order'), onError, setOnError],
  ];

  return (
    <Card as="form" onSubmit={handleSave}>
      <div className="form-grid form-grid--3">
        <Field label={t('Emails')} help={t('They go to the address of your account.')}>
          <Segmented
            block
            label={t('Emails')}
            value={emailAlerts ? 'on' : 'off'}
            onChange={(v) => setEmailAlerts(v === 'on')}
            options={[
              { value: 'on', label: t('On') },
              { value: 'off', label: t('Off') },
            ]}
          />
        </Field>
        <fieldset className="settings-checks form-grid__wide" disabled={!emailAlerts}>
          <legend className="field__label">{t('Email me when')}</legend>
          {options.map(([key, text, checked, set]) => (
            <label key={key} className="check">
              <input type="checkbox" checked={checked} onChange={(e) => set(e.target.checked)} />
              {text}
            </label>
          ))}
        </fieldset>
      </div>
      <div className="settings-actions">
        <button type="submit" className="btn btn--primary" disabled={updatingNotifications}>
          {updatingNotifications ? t('Saving…') : t('Save notifications')}
        </button>
      </div>
    </Card>
  );
};

export default NotificationSettingsCard;
