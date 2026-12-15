import { createRouter, createWebHistory } from 'vue-router'
import BriefView from '../views/BriefView.vue'
import ChatView from '../views/ChatView.vue'
import HomeworkView from '../views/HomeworkView.vue'
import LearningSubjectView from '../views/LearningSubjectView.vue'
import LearningView from '../views/LearningView.vue'
import LessonView from '../views/LessonView.vue'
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
    { path: '/pokemon', component: PokemonView },
    { path: '/apprendre', component: LearningView },
    { path: '/apprendre/:subjectKey', component: LearningSubjectView, props: true },
    { path: '/apprendre/:subjectKey/:lessonKey', component: LessonView, props: true }
  ]
})
