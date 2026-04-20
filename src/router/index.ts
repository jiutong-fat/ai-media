import { createRouter, createWebHashHistory } from "vue-router";
import Home from "../views/home/index.vue";
import Image from "../views/image/index.vue";
import Video from "../views/video/index.vue";

const routes = [
    { path: "/", component: Home },
    { path: "/image", component: Image },
    { path: "/video", component: Video },
]

const router = createRouter({
    history: createWebHashHistory(),
    routes,
});

export default router;