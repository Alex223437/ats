import { Component } from 'react';
import Card from './Card';
import EmptyState from './EmptyState';
import { t } from '@/i18n';

/** Keeps the header and the menu when a page fails; without it the window went blank. */
class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page">
        <Card>
          <EmptyState
            title={t('This page stopped working')}
            action={
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => window.location.reload()}
              >
                {t('Open it again')}
              </button>
            }
          >
            {t('It is a mistake in ATS, your account and your strategies are fine.')}
          </EmptyState>
        </Card>
      </div>
    );
  }
}

export default ErrorBoundary;
