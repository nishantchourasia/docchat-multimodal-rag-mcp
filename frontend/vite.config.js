import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // FastAPI backend; SSE streams pass through the proxy unbuffered
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
