<script setup lang="ts">
// 占位页（T-010 规则 1）：所有骨架路由先统一渲染「建设中」，待各域任务填充真实页面。
// 通过路由 meta.title 显示当前区块名，并列出 8 主入口便于骨架联调。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { NAV_ITEMS } from "../router";

const route = useRoute();
const title = computed(() => (route.meta.title as string) ?? "建设中");
</script>

<template>
  <section class="k-card placeholder">
    <h2>{{ title }}</h2>
    <p class="hint">本区块建设中（T-010 骨架占位，真实页面由各业务域任务填充）。</p>
    <nav class="nav-links">
      <RouterLink v-for="item in NAV_ITEMS" :key="item.name" :to="{ name: item.name }" class="nav-link">
        {{ item.title }}
      </RouterLink>
    </nav>
  </section>
</template>

<style scoped>
.placeholder {
  max-width: 720px;
  margin: 24px auto;
}
.hint {
  color: var(--text-faint);
}
.nav-links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}
.nav-link {
  color: var(--anneal);
  text-decoration: none;
  border: 1px solid var(--anneal);
  border-radius: var(--radius-sm);
  padding: 4px 10px;
}
.nav-link:hover {
  background: var(--anneal);
  color: var(--whiteheat);
}
</style>
