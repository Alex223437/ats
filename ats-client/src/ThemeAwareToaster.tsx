import { Toaster } from 'react-hot-toast';
import { useEffect, useState } from 'react';

const ThemeAwareToaster = () => {
  const [isLightTheme, setIsLightTheme] = useState(
    document.documentElement.getAttribute('data-theme') === 'light'
  );

  useEffect(() => {
    const observer = new MutationObserver(() => {
      const theme = document.documentElement.getAttribute('data-theme');
      setIsLightTheme(theme === 'light');
    });

    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    });

    return () => observer.disconnect();
  }, []);

  return (
    <Toaster
      position="top-right"
      toastOptions={{
        duration: 4000,
        style: {
          borderRadius: '12px',
          backdropFilter: 'blur(12px)',
          padding: '16px',
          color: isLightTheme ? '#1f2937' : '#f1f5f9',
          fontWeight: 500,
        },
        success: {
          style: {
            background: isLightTheme ? 'rgba(187, 247, 208, 0.9)' : 'rgba(34, 197, 94, 0.25)',
            border: `1px solid ${isLightTheme ? '#16a34a' : '#22c55e'}`,
            boxShadow: isLightTheme
              ? '0 8px 20px rgba(22, 163, 74, 0.2)'
              : '0 8px 20px rgba(34, 197, 94, 0.4)',
          },
        },
        error: {
          style: {
            background: isLightTheme ? 'rgba(254, 202, 202, 0.9)' : 'rgba(239, 68, 68, 0.25)',
            border: `1px solid ${isLightTheme ? '#dc2626' : '#ef4444'}`,
            boxShadow: isLightTheme
              ? '0 8px 20px rgba(220, 38, 38, 0.2)'
              : '0 8px 20px rgba(239, 68, 68, 0.4)',
          },
        },
        blank: {
          style: {
            background: isLightTheme ? 'rgba(243, 244, 246, 0.9)' : 'rgba(30, 27, 75, 0.4)',
            border: `1px solid ${isLightTheme ? '#cbd5e1' : '#a5b4fc'}`,
            boxShadow: isLightTheme
              ? '0 8px 20px rgba(203, 213, 225, 0.2)'
              : '0 8px 20px rgba(124, 58, 237, 0.2)',
          },
        },
      }}
    />
  );
};

export default ThemeAwareToaster;