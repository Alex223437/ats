import { useState } from 'react';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';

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
          Delete
        </button>
      )}
      <button type="submit" className="btn btn--primary" disabled={disabled || saving}>
        {saving ? 'Saving…' : strategy ? 'Save changes' : 'Create strategy'}
      </button>
      <ConfirmModal
        isOpen={confirming}
        title={`Delete ${strategy?.title}?`}
        message="The strategy and its settings are removed. This cannot be undone."
        confirmText="Delete"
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
