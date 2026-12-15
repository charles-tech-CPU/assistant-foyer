import { createRouter, createWebHistory } from 'vue-router'
import BriefView from '../views/BriefView.vue'
import ChatView from '../views/ChatView.vue'
import HomeworkView from '../views/HomeworkView.vue'
import MediaView from '../views/MediaView.vue'
import PokemonView from '../views/PokemonView.vue'
import TitleView from '../views/TitleView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: BriefView },
    { path: '/devoirs', component: HomeworkView },
    { path: '/a-regarder', component: MediaView },
    { path: '/a-regarder/:id', component: TitleView, props: true },
    { path: '/discuter', component: ChatView },
    { path: '/pokemon', component: PokemonView }
  ]
})
