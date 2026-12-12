import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  // 独立开发时 base=/；构建给 5180 网关挂载时使用 MCP_ADMIN_BASE=/admin/
  base: process.env.MCP_ADMIN_BASE || '/',
  plugins: [vue()],
  server: {
    port: Number(process.env.MCP_ADMIN_WEB_PORT || 5173),
    proxy: { '/api': process.env.MCP_ADMIN_API_TARGET || 'http://localhost:8190' }
  }
})
