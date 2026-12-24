import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import { language, LANGUAGES, setLanguage, t } from '@/i18n';

/** The language of the interface; the page opens again in the chosen one. */
const LanguageCard = () => (
  <Card>
    <div className="form-grid form-grid--3">
      <Field label={t('Interface')} help={t('Emails stay in English.')}>
        <Segmented
          block
          label={t('Interface')}
          options={LANGUAGES}
          value={language}
          onChange={(value) => value !== language && setLanguage(value)}
        />
      </Field>
    </div>
  </Card>
);

export default LanguageCard;
