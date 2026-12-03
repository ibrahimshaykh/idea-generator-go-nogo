import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  const gateway = env.GATEWAY_URL
  return {
    plugins: [react()],
    server: {
      port: 3000,
      proxy: gateway ? { '/api': { target: gateway, rewrite: (path) => path.replace(/^\/api/, '') } } : undefined,
    },
  }
})
