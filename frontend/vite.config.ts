import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";

// T-001 规则 4：开发端口 5173，/api 代理到本机 8787（生产为单端口同源部署）
export default defineConfig({
  plugins: [vue()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8787",
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: "dist",
  },
  test: {
    environment: "node", // T-010 单测用显式全局桩（window/navigator/fetch），不引 jsdom
    include: ["src/**/*.test.ts", "src/**/*.spec.ts"], // lesson.spec.ts 为任务命名离线态单测
  },
});
