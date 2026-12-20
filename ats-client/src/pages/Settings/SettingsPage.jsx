import BrokerIntegrationCard from '@/components/SettingsComponent/BrokerIntegrationCard';
import TradingPreferencesCard from '@/components/SettingsComponent/TradingPreferencesCard';
import NotificationSettingsCard from '@/components/SettingsComponent/NotificationSettingsCard';
import AccountInfoCard from '@/components/SettingsComponent/AccountInfoCard';
import PageHeader from '@/components/ui/PageHeader';
import SunIcon from '@/assets/svg/sun.svg?react';
import './SettingsPage.scss';

const SECTIONS = [
  {
    title: 'Broker',
    text: 'ATS trades through Alpaca. Start with a paper account: it behaves like a real one but uses virtual money.',
    card: <BrokerIntegrationCard />,
  },
  {
    title: 'Notifications',
    text: 'Which events reach your inbox. Everything is also visible in the app.',
    card: <NotificationSettingsCard />,
  },
  {
    title: 'Trading defaults',
    text: 'The values a new strategy starts with, so you do not type them every time.',
    card: <TradingPreferencesCard />,
  },
  {
    title: 'Account',
    text: 'Your name, email and password for signing in to ATS.',
    card: <AccountInfoCard />,
  },
];

const SettingsPage = () => (
  <div className="page settings">
    <div className="settings__header">
      <PageHeader
        title="Settings"
        description="Your broker connection, notifications, the defaults for new strategies and your account."
      />
      <SunIcon className="doodle settings__doodle" aria-hidden="true" />
    </div>
    {SECTIONS.map((section) => (
      <section key={section.title} className="settings__section" aria-label={section.title}>
        <div className="settings__intro">
          <h2 className="settings__title">{section.title}</h2>
          <p className="settings__text">{section.text}</p>
        </div>
        {section.card}
      </section>
    ))}
    <p className="settings__version">ATS, automated trading system · v0.1.0</p>
  </div>
);

export default SettingsPage;
