import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import { makeRouter } from "./router";
import { mountTracker } from "./services/tracker";
import { mountWatchdog } from "./services/watchdog";
import "./styles/tokens.css";

const app = createApp(App);
const router = makeRouter();
app.use(createPinia());
app.use(router);
app.mount("#app");

// T-011 规则 3：tracker（含 page_view 路由钩子）与 watchdog 在应用启动挂载
mountTracker(router);
mountWatchdog();
