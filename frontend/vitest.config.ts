import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    // 只测纯函数，不挂 DOM，跑得快
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
});
