import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import svgr from 'vite-plugin-svgr';
import path from 'path';

export default defineConfig(({ mode }) => {
  // Загружаем env-переменные
  const env = loadEnv(mode, process.cwd());

  return {
    // Public path of the application: '/' on its own domain, e.g. '/ats/' when it is
    // served under a path of a shared host (set by deploy/deploy.sh at build time).
    base: env.VITE_BASE_PATH || '/',
    plugins: [react(), svgr()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    // Только для dev-режима
    server:
      mode === 'development'
        ? {
            proxy: {
              '/api': {
                target: 'http://localhost:8000',
                changeOrigin: true,
                secure: false,
              },
            },
          }
        : undefined,
  };
});
