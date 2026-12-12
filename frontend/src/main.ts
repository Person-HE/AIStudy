import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import { makeRouter } from "./router";
import { mountTracker } from "./services/tracker";
import { mountWatchdog } from "./services/watchdog";
import { registerServiceWorker } from "./services/push";
import "./styles/tokens.css";
import "./styles/app.css";

const app = createApp(App);
const router = makeRouter();
app.use(createPinia());
app.use(router);
app.mount("#app");

// T-011 规则 3 + T-085：tracker（含 page_view 路由钩子）与 watchdog/FocusAgent 启动挂载
mountTracker(router);
void mountWatchdog();

// T-013 规则 4：App 启动注册 sw（订阅动作本身由设置页/通知域触发 subscribePush）
registerServiceWorker();
