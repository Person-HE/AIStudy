import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import { makeRouter } from "./router";
import "./styles/tokens.css";

const app = createApp(App);
app.use(createPinia());
app.use(makeRouter());
app.mount("#app");
