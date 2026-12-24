import { Fragment, useEffect, useState } from 'react';
import { X } from 'lucide-react';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import { dateTime, money } from '@/utils/format';
import { fromServer, t } from '@/i18n';
import '@/components/ModalComponent/ConfirmModal.scss';
import './StrategyLogModal.scss';

/** Every signal a strategy recorded, with the indicator values behind it on request. */
const StrategyLogModal = ({ isOpen, onClose, logs = [], strategyTitle }) => {
  const [expandedId, setExpandedId] = useState(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="modal" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="modal__panel modal__panel--wide log"
        role="dialog"
        aria-modal="true"
        aria-labelledby="log-title"
      >
        <div className="log__head">
          <div>
            <h2 id="log-title" className="modal__title">
              {t('Signal log')}
            </h2>
            <p className="card__subtitle">{strategyTitle}</p>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label={t('Close')}>
            <X aria-hidden="true" />
          </button>
        </div>

        {logs.length === 0 ? (
          <p className="secondary">{t('This strategy has not recorded any signal yet.')}</p>
        ) : (
          <div className="log__table table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>{t('Time')}</th>
                  <th>{t('Ticker')}</th>
                  <th>{t('Signal')}</th>
                  <th className="num">{t('Price')}</th>
                  <th>{t('Order')}</th>
                  <th>{t('What happened')}</th>
                  <th className="actions">
                    <span className="visually-hidden">{t('Details')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <Fragment key={log.id}>
                    <tr>
                      <td className="secondary tnum">{dateTime(log.created_at)}</td>
                      <td className="ticker">{log.ticker}</td>
                      <td>
                        <SignalMark action={log.action} />
                      </td>
                      <td className="num">{money(log.price)}</td>
                      <td>
                        <StatusDot tone={log.executed ? 'positive' : 'neutral'}>
                          {log.executed ? t('Sent') : t('None')}
                        </StatusDot>
                      </td>
                      <td className="secondary log__result">{fromServer(log.result) || '—'}</td>
                      <td className="actions">
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          aria-expanded={expandedId === log.id}
                          onClick={() => setExpandedId(expandedId === log.id ? null : log.id)}
                        >
                          {expandedId === log.id ? t('Hide') : t('Values')}
                        </button>
                      </td>
                    </tr>
                    {expandedId === log.id && (
                      <tr>
                        <td colSpan="7" className="log__debug-cell">
                          <pre className="log__debug">
                            {JSON.stringify(log.debug_data, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default StrategyLogModal;
