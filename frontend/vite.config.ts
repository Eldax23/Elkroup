import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// the browser only talks to this server , and it passes the api calls to the backend
const backend = process.env.BACKEND_URL ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    // not the default port , so it can run next to other projects
    port: 5180,
    strictPort: true,
    proxy: { '/api': backend, '/media': backend },
  },
  test: { environment: 'happy-dom', setupFiles: './src/testing.ts' },
});
