import { createRouter, createWebHistory } from 'vue-router'
import BriefView from '../views/BriefView.vue'
import ChatView from '../views/ChatView.vue'
import HomeworkView from '../views/HomeworkView.vue'
import WatchlistView from '../views/WatchlistView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: BriefView },
    { path: '/devoirs', component: HomeworkView },
    { path: '/a-regarder', component: WatchlistView },
    { path: '/discuter', component: ChatView }
  ]
})
