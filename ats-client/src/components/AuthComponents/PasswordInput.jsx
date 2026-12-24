import { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { t } from '@/i18n';

const PasswordInput = ({ id, name, value, onChange, autoComplete }) => {
  const [visible, setVisible] = useState(false);
  return (
    <div className="password">
      <input
        id={id}
        name={name}
        type={visible ? 'text' : 'password'}
        autoComplete={autoComplete}
        value={value}
        onChange={onChange}
        required
      />
      <button
        type="button"
        className="icon-btn password__toggle"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? t('Hide password') : t('Show password')}
        aria-pressed={visible}
      >
        {visible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
      </button>
    </div>
  );
};

export default PasswordInput;
