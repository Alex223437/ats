import { useEffect, useRef } from 'react';
import { t } from '@/i18n';
import './ConfirmModal.scss';

/** Asks once before something that cannot be undone. Escape or a click outside cancels. */
const ConfirmModal = ({
  isOpen,
  title,
  message,
  onConfirm,
  onCancel,
  loading,
  confirmText = t('Confirm'),
  cancelText = t('Cancel'),
  busyText = t('Working…'),
  tone = 'danger',
}) => {
  const cancelRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    cancelRef.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [isOpen, onCancel]);

  if (!isOpen) return null;

  return (
    <div className="modal" onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
      <div className="modal__panel" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
        <h2 id="confirm-title" className="modal__title">
          {title}
        </h2>
        {message && <p className="modal__text">{message}</p>}
        <div className="modal__actions">
          <button
            ref={cancelRef}
            type="button"
            className="btn btn--secondary"
            onClick={onCancel}
            disabled={loading}
          >
            {cancelText}
          </button>
          <button
            type="button"
            className={`btn ${tone === 'danger' ? 'btn--danger' : 'btn--primary'}`}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading ? busyText : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ConfirmModal;
