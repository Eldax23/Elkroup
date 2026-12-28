import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  // the backend only accepts requests from this port (FRONTEND_ORIGINS in .env)
  server: { port: 5173, strictPort: true },
  test: { environment: 'happy-dom', setupFiles: './src/testing.ts' },
});
