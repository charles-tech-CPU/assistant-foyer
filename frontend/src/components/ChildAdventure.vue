<template>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-for="p in problems" :key="p" class="muted problem">Histoire à corriger — {{ p }}</p>

  <!-- Choix de l'histoire (s'il y en a plusieurs) -->
  <ul v-if="!story && stories.length" class="stories">
    <li v-for="s in stories" :key="s.key" class="card">
      <h3>{{ s.title }}</h3>
      <p v-if="s.intro">{{ s.intro }}</p>
      <p v-if="s.chapter" class="muted">{{ s.finished ? 'Aventure finie !' : `Tu en es à : ${s.chapter}` }}</p>
      <button type="button" :disabled="busy" @click="open(s.key)">{{ s.chapter && !s.finished ? 'Continuer' : 'Ouvrir' }}</button>
    </li>
  </ul>

  <section v-if="story" class="card adventure">
    <div class="head">
      <h3>{{ story.title }}</h3>
      <ul v-if="game" class="stats" aria-label="Tes points">
        <li v-for="s in story.stats" :key="s.key" :title="s.label">
          <span aria-hidden="true">{{ s.icon }}</span><span class="sr-only">{{ s.label }}</span> {{ game.stats[s.key] }}
        </li>
      </ul>
    </div>

    <!-- Debut : repartir les points -->
    <template v-if="!game">
      <MascotFriend>{{ left ? `Il te reste ${left} point${left > 1 ? 's' : ''} à donner !` : 'Parfait, on y va ?' }}</MascotFriend>
      <p v-if="story.intro" class="intro">{{ story.intro }}</p>
      <ul class="sharing">
        <li v-for="s in story.stats" :key="s.key">
          <span class="stat-name"><span aria-hidden="true">{{ s.icon }}</span> {{ s.label }}</span>
          <button type="button" class="secondary round" :aria-label="`Moins de ${s.label}`" :disabled="!points[s.key]" @click="points[s.key] -= 1">−</button>
          <span class="value" aria-live="polite">{{ points[s.key] }}</span>
          <button type="button" class="secondary round" :aria-label="`Plus de ${s.label}`" :disabled="!left" @click="points[s.key] += 1">+</button>
        </li>
      </ul>
      <button type="button" class="go" :disabled="left > 0 || busy" @click="begin">C'est parti !</button>
    </template>

    <!-- Resultat du choix : le de, puis ce qui se passe -->
    <template v-else-if="step === 'result'">
      <div v-if="roll" class="roll">
        <span class="die" :aria-label="`Le dé fait ${roll.die}`" role="img">{{ roll.die }}</span>
        <span>+ {{ statOf(roll.stat).icon }} {{ roll.bonus }} = <strong>{{ roll.total }}</strong></span>
      </div>
      <MascotFriend small :mood="!roll || roll.success ? 'happy' : 'cheer'">{{ resultTitle }}</MascotFriend>
      <StoryText :paragraphs="game.last.text" />
      <button type="button" class="go" @click="step = 'chapter'">Continuer →</button>
    </template>

    <!-- Chapitre -->
    <template v-else>
      <h4>{{ node.title }}</h4>
      <StoryText :paragraphs="node.text" />

      <ChildExercise v-if="node.reading && !hasRead" :key="node.key" :exercise="node.reading" @next="hasRead = true" />
      <template v-else>
        <StoryText v-if="node.after.length" :paragraphs="node.after" />
        <MascotFriend v-if="node.end" mood="happy">Quelle belle aventure, bravo ! 🎉</MascotFriend>
        <div v-else-if="node.choices.length" class="choices">
          <button v-for="(c, i) in node.choices" :key="i" type="button" class="secondary choice" :disabled="busy" @click="advance(i)">
            <span v-if="c.stat" class="tag">🎲 {{ statOf(c.stat).icon }} {{ statOf(c.stat).label }}</span>
            {{ c.label }}
          </button>
        </div>
        <button v-else type="button" class="go" :disabled="busy" @click="advance()">Continuer →</button>
      </template>
    </template>

    <!-- Effacer la partie : en deux temps, pour ne pas la perdre par erreur -->
    <div v-if="game && canReset" class="restart">
      <button v-if="!confirming" type="button" class="secondary back" @click="confirming = true">↺ Recommencer l'aventure</button>
      <template v-else>
        <p role="alert">Recommencer depuis le début ? La partie gardée sera effacée.</p>
        <button type="button" class="secondary" @click="confirming = false">Non, je continue</button>
        <button type="button" class="danger" :disabled="busy" @click="reset">Oui, tout effacer</button>
      </template>
    </div>

    <button v-if="stories.length > 1" type="button" class="secondary back" @click="close">← Les autres histoires</button>
  </section>
</template>

<script setup>
// « L'aventure dont tu es le heros » : l'histoire, les choix et les jets de de viennent du serveur, qui garde la
// partie. Un jet moins bon raconte la scene autrement : jamais de blocage, jamais de reproche.
import { computed, onMounted, reactive, ref } from 'vue'
import ChildExercise from './ChildExercise.vue'
import MascotFriend from './MascotFriend.vue'
import StoryText from './StoryText.vue'
import api, { errorMessage } from '../services/api'

// canReset : l'appli de l'enfant (page Caitlyn) ne propose pas d'effacer la partie ; un parent le fait d'ici.
defineProps({ canReset: { type: Boolean, default: true } })

const stories = ref([])
const problems = ref([])
const story = ref(null)
const points = reactive({})
const step = ref('chapter') // 'result' : ce que donne le choix, puis 'chapter'
const hasRead = ref(false)
const confirming = ref(false)
const busy = ref(false)
const error = ref('')

const game = computed(() => story.value?.game)
const node = computed(() => game.value.node)
const roll = computed(() => game.value.last?.roll)
const left = computed(() => story.value.points - Object.values(points).reduce((a, b) => a + b, 0))
const statOf = key => story.value.stats.find(s => s.key === key)
const resultTitle = computed(() => {
  if (!roll.value) return 'Bonne idée !'
  return roll.value.success ? 'Réussi !' : 'Oh, une surprise !'
})

async function call(action, fallback) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
  } catch (e) {
    error.value = errorMessage(e, fallback)
  } finally {
    busy.value = false
  }
}

function show(loaded) {
  story.value = loaded
  hasRead.value = false
  confirming.value = false
  step.value = loaded.game?.last ? 'result' : 'chapter'
  if (!loaded.game) clearPoints()
}

function clearPoints() {
  for (const key of Object.keys(points)) delete points[key]
  for (const s of story.value.stats) points[s.key] = 0
}

const open = key => call(async () => show(await api.getAdventure(key)), "Impossible d'ouvrir cette histoire.")
const begin = () => call(async () => show(await api.startAdventure(story.value.key, { ...points })), "Impossible de commencer l'histoire.")
const reset = () => call(async () => show(await api.resetAdventure(story.value.key)), "Impossible d'effacer la partie.")
const advance = choice => call(
  async () => show(await api.advanceAdventure(story.value.key, node.value.key, choice)),
  "La suite de l'histoire n'arrive pas, réessaie."
)

const load = () => call(async () => {
  const found = await api.getAdventures()
  stories.value = found.stories
  problems.value = found.problems
  if (found.stories.length === 1) show(await api.getAdventure(found.stories[0].key))
}, 'Impossible de charger les histoires.')

async function close() {
  story.value = null
  await load()
}

onMounted(load)
</script>

<style scoped>
.stories { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }
.stories h3 { margin: 0 0 8px; }
.problem { font-size: 14px; }
.adventure { display: flex; flex-direction: column; align-items: center; gap: 18px; padding: 20px 18px 28px; }
.head { width: 100%; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.head h3 { margin: 0; font-size: 20px; }
h4 { margin: 0; font-size: 26px; color: var(--accent); text-align: center; }
.stats { list-style: none; margin: 0; padding: 0; display: flex; gap: 8px; }
.stats li { padding: 4px 12px; border-radius: 999px; background: var(--surface-2); font-weight: 700; }
.intro { margin: 0; text-align: center; }
.sharing { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
.sharing li { display: grid; grid-template-columns: 150px 56px 48px 56px; align-items: center; gap: 8px; }
.stat-name { font-size: 20px; font-weight: 700; }
.value { font-size: 30px; font-weight: 800; text-align: center; }
.round { width: 56px; height: 56px; padding: 0; border-radius: 50%; font-size: 28px; line-height: 1; }
.go { font-size: 20px; padding: 14px 28px; }
.choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; width: 100%; max-width: 720px; }
.choice { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 16px; font-size: 19px; line-height: 1.4; }
.tag { padding: 3px 12px; border-radius: 999px; background: color-mix(in srgb, var(--accent) 14%, white); font-size: 15px; }
.roll { display: flex; align-items: center; gap: 14px; font-size: 26px; }
.die {
  display: grid; place-items: center; width: 72px; height: 72px; border-radius: 16px; background: #fff;
  border: 3px solid var(--accent); font-size: 40px; font-weight: 800; animation: rolling 0.7s ease-out;
}
.restart { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 10px; margin-top: 10px; }
.restart p { flex-basis: 100%; margin: 0; text-align: center; font-weight: 700; }
.back { font-size: 15px; }
@keyframes rolling { from { transform: rotate(-540deg) scale(0.4); } 70% { transform: rotate(20deg) scale(1.1); } }
@media (max-width: 420px) { .sharing li { grid-template-columns: 112px 52px 36px 52px; } .stat-name { font-size: 17px; } }
@media (prefers-reduced-motion: reduce) { .die { animation: none; } }
</style>
