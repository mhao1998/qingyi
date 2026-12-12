import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    watch: {
      // 编辑器/工具会先写 .xxx.tmpdir 再原子替换；Windows 上 Vite 监听这些临时目录会 EBUSY 崩溃
      ignored: ['**/.*.tmpdir/**', '**/.*.tmp', '**/node_modules/**', '**/dist/**'],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8010',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // antd 与 rc-*、@ant-design/icons 互相引用，强行拆包会触发 circular chunk；
    // 这里保留一个 antd vendor chunk，并把告警阈值调到该体积之上。
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          antd: ['antd', '@ant-design/icons'],
        },
      },
    },
  },
});
