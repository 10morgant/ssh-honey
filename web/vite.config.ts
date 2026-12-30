import { defineConfig } from 'vite'
import { devtools } from '@tanstack/devtools-vite'

import { tanstackRouter } from '@tanstack/router-plugin/vite'

import viteReact from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The Python dashboard. The Host header is left unchanged so its websocket Origin check passes.
const backend = { target: process.env.API_URL ?? 'http://127.0.0.1:8080' }

const config = defineConfig({
  resolve: { tsconfigPaths: true },
  server: {
    proxy: {
      '/api': { ...backend, ws: true },
      '/login': backend,
      '/logout': backend,
      '/world.json': backend,
      '/palette.css': backend,
    },
  },
  plugins: [
    devtools(),
    tailwindcss(),
    tanstackRouter({ target: 'react', autoCodeSplitting: true }),
    viteReact(),
  ],
})

export default config
