import { useState } from 'react';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';
import { t } from '@/i18n';

/** Save, and for a saved strategy also delete, which asks first. */
const EditorActions = ({ strategy, disabled, saving, onDelete }) => {
  const [confirming, setConfirming] = useState(false);
  return (
    <div className="editor__actions">
      {strategy && (
        <button
          type="button"
          className="btn btn--danger"
          disabled={disabled}
          onClick={() => setConfirming(true)}
        >
          {t('Delete')}
        </button>
      )}
      <button type="submit" className="btn btn--primary" disabled={disabled || saving}>
        {saving ? t('Saving…') : strategy ? t('Save changes') : t('Create strategy')}
      </button>
      <ConfirmModal
        isOpen={confirming}
        title={t('Delete {title}?', { title: strategy?.title })}
        message={t(
          'Its settings, signals and results are removed for good. Shares it holds stay in your Alpaca account.'
        )}
        confirmText={t('Delete')}
        onConfirm={() => {
          setConfirming(false);
          onDelete(strategy.id);
        }}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
};

export default EditorActions;
