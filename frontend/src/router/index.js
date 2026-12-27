import { createRouter, createWebHistory } from 'vue-router'
import AssassinsView from '../views/AssassinsView.vue'
import BooksView from '../views/BooksView.vue'
import BriefView from '../views/BriefView.vue'
import ChatView from '../views/ChatView.vue'
import ChildAdventureView from '../views/ChildAdventureView.vue'
import ChildLearningView from '../views/ChildLearningView.vue'
import HomeworkView from '../views/HomeworkView.vue'
import JobSearchView from '../views/JobSearchView.vue'
import LearningSubjectView from '../views/LearningSubjectView.vue'
import LearningView from '../views/LearningView.vue'
import LessonView from '../views/LessonView.vue'
import MailsView from '../views/MailsView.vue'
import MediaView from '../views/MediaView.vue'
import PokemonView from '../views/PokemonView.vue'
import ProgressView from '../views/ProgressView.vue'
import TitleView from '../views/TitleView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: BriefView },
    { path: '/devoirs', component: HomeworkView },
    { path: '/a-regarder', component: MediaView },
    { path: '/a-regarder/:id', component: TitleView, props: true },
    { path: '/livres', component: BooksView },
    { path: '/discuter', component: ChatView },
    { path: '/pokemon', component: PokemonView },
    { path: '/assassins-creed', component: AssassinsView },
    { path: '/apprendre', component: LearningView },
    // Parcours personnalise de l'enfant et son aventure (avant /apprendre/:subjectKey, plus general)
    { path: '/apprendre/enfant', component: ChildLearningView },
    { path: '/apprendre/aventure', component: ChildAdventureView },
    { path: '/apprendre/:subjectKey', component: LearningSubjectView, props: true },
    { path: '/apprendre/:subjectKey/:lessonKey', component: LessonView, props: true },
    { path: '/progres', component: ProgressView },
    { path: '/mails', component: MailsView },
    // Page discrete (hors navigation) : acces par la petite icone en bas de page
    { path: '/emploi', component: JobSearchView }
  ]
})
