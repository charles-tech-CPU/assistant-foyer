<template>
  <div class="page-head">
    <router-link :to="backLink" class="back">← Retour à la liste</router-link>
    <PersonPicker :kind="title?.kind ?? null" />
  </div>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-else-if="!title" class="muted">Chargement de la fiche…</p>

  <template v-if="title">
    <section class="card hero">
      <div class="poster">
        <img v-if="title.posterUrl" :src="title.posterUrl" :alt="`Affiche : ${title.name}`" />
        <span v-else aria-hidden="true">{{ title.kind === 'JEU' ? '🎮' : '🎬' }}</span>
      </div>
      <div class="facts">
        <h2>{{ title.name }}</h2>
        <!-- Serie de ma liste : episodes deja diffuses qu'il reste a voir, en gros. -->
        <p v-if="title.kind === 'SERIE' && title.status && title.remaining !== null" class="remaining">
          <span class="big">{{ title.remaining }}</span>
          <span>
            <strong>épisode{{ title.remaining > 1 ? 's' : '' }} à voir</strong>
            <span class="muted small">{{ title.remaining ? `sur ${title.episodeCount} sortis` : 'à jour !' }}</span>
          </span>
        </p>
        <p class="muted">{{ facts }}</p>
        <p v-if="title.franchise"><strong>Licence :</strong> {{ title.franchise }}</p>
        <p v-if="title.genres.length"><strong>Genre :</strong> {{ title.genres.join(', ') }}</p>
        <p v-if="title.themes.length"><strong>Thèmes :</strong> {{ title.themes.join(', ') }}</p>
        <p v-if="title.releaseDate"><strong>Sortie :</strong> {{ fullDate(title.releaseDate) }}</p>
        <p v-if="title.platforms.length"><strong>Plateformes :</strong> {{ title.platforms.join(', ') }}</p>
        <p v-if="title.developers.length"><strong>Studio :</strong> {{ title.developers.join(', ') }}</p>
        <p v-if="title.kind !== 'JEU'">
          <strong>Disponible sur :</strong>
          {{ title.providers.length ? title.providers.join(', ') : 'non disponible en streaming en France' }}
        </p>
        <p v-if="title.nextEpisode" class="next">
          Prochain épisode : saison {{ title.nextEpisode.season }}, épisode {{ title.nextEpisode.episode }}
          <template v-if="title.nextEpisode.name"> « {{ title.nextEpisode.name }} »</template>
          le {{ longDate(title.nextEpisode.date) }}
        </p>
        <a v-if="title.trailer" :href="title.trailer" target="_blank" rel="noopener" class="trailer">▶ Bande-annonce</a>
        <p v-if="title.source !== 'manual'" class="muted small">
          Fiche mise à jour {{ title.fetchedAt ? `le ${fullDate(title.fetchedAt.slice(0, 10))}` : 'jamais' }}
          (chaque matin à 5h pour les séries)
          <button type="button" class="link-btn" :disabled="busy" @click="refreshNow">↻ Rafraîchir</button>
        </p>

        <!-- Series : l'etat se calcule a partir des episodes ; seul l'abandon se choisit. -->
        <div v-if="title.kind === 'SERIE'" class="status" role="group" aria-label="Ma série">
          <template v-if="title.status">
            <p class="state">
              <span class="badge">{{ title.abandoned ? 'Abandonnée' : statusLabel('SERIE', title.status) }}</span>
              <span class="muted small">
                {{ title.abandoned ? `Sinon : ${statusLabel('SERIE', title.status).toLowerCase()}.` : SERIES_STATE_HELP[title.status] }}
              </span>
            </p>
            <button v-if="['A_VOIR', 'EN_COURS'].includes(title.status)" type="button" class="secondary" :disabled="busy" @click="setStatus('VU')">
              Tout marquer vu
            </button>
            <button v-if="title.abandoned" type="button" :disabled="busy" @click="setAbandoned(false)">Reprendre</button>
            <button v-else type="button" class="secondary" :disabled="busy" @click="setAbandoned(true)">Abandonner</button>
            <button type="button" class="danger" :disabled="busy" @click="setStatus(null)">Retirer de ma liste</button>
          </template>
          <template v-else>
            <button type="button" :disabled="busy" @click="setStatus('A_VOIR')">{{ wishLabel('SERIE') }}</button>
            <button type="button" class="secondary" :disabled="busy" @click="setStatus('VU')">Déjà tout vu</button>
          </template>
        </div>
        <div v-else class="status" role="group" aria-label="Mon statut">
          <button
            v-for="s in ['A_VOIR', 'EN_COURS', 'VU']"
            :key="s"
            type="button"
            :class="{ secondary: title.status !== s }"
            :aria-pressed="title.status === s"
            :disabled="busy"
            @click="setStatus(s)"
          >
            {{ s === 'A_VOIR' ? wishLabel(title.kind) : statusLabel(title.kind, s) }}
          </button>
          <button v-if="title.status" type="button" class="danger" :disabled="busy" @click="setStatus(null)">
            Retirer de ma liste
          </button>
        </div>
      </div>
    </section>

    <section v-if="title.overview" class="card">
      <h3>Résumé</h3>
      <p class="overview">{{ title.overview }}</p>
    </section>

    <section v-if="title.seasons.length" class="card">
      <h3>Épisodes vus <span class="muted">({{ title.progress?.seen ?? 0 }} / {{ title.episodeCount }})</span></h3>
      <details v-for="s in title.seasons" :key="s.number" class="season" :open="seasonOpen(s)">
        <summary>
          {{ s.name }} <span class="muted">— {{ s.seen.length }} / {{ s.episodes }}</span>
        </summary>
        <label class="check all">
          <input type="checkbox" :checked="s.seen.length === s.episodes" :disabled="busy" @change="setEpisodes(s.number, null, $event.target.checked)" />
          Toute la saison
        </label>
        <div class="episodes">
          <label v-for="e in s.episodes" :key="e" class="check">
            <input type="checkbox" :checked="s.seen.includes(e)" :disabled="busy" @change="setEpisodes(s.number, e, $event.target.checked)" />
            Ép. {{ e }}
          </label>
        </div>
      </details>
    </section>

    <section v-if="title.status" class="card">
      <h3>Mon avis</h3>
      <form class="review" @submit.prevent="saveReview({})">
        <label>
          Note sur 10
          <select v-model="review.rating">
            <option :value="null">—</option>
            <option v-for="n in 10" :key="n" :value="n">{{ n }}</option>
          </select>
        </label>
        <label class="grow">
          Commentaire
          <textarea v-model="review.note" rows="2" maxlength="2000"></textarea>
        </label>
        <label v-if="title.kind !== 'SERIE'" class="check">
          <input v-model="review.archived" type="checkbox" />
          Archivé
        </label>
        <button type="submit" :disabled="busy">Enregistrer</button>
      </form>
    </section>

    <section v-if="title.cast.length" class="card">
      <h3>Acteurs principaux</h3>
      <ul class="cast">
        <li v-for="c in title.cast" :key="c.id" :class="{ known: c.alsoIn.length }">
          <img v-if="c.photo" :src="c.photo" :alt="''" loading="lazy" />
          <span v-else class="face" aria-hidden="true">👤</span>
          <div>
            <strong>{{ c.name }}</strong>
            <span v-if="c.character" class="muted"> · {{ c.character }}</span>
            <p v-if="c.alsoIn.length" class="also">Déjà vu dans : {{ c.alsoIn.join(', ') }}</p>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="importedEntries.length" class="card">
      <h3>Mes infos</h3>
      <dl class="imported">
        <template v-for="[key, value] in importedEntries" :key="key">
          <dt>{{ key }}</dt>
          <dd>{{ Array.isArray(value) ? value.join(', ') : value }}</dd>
        </template>
      </dl>
    </section>

    <section v-if="title.recommendations.length" class="card">
      <h3>{{ title.kind === 'JEU' ? 'Même licence et jeux similaires' : 'Dans le même genre' }}</h3>
      <div class="recos">
        <PosterCard
          v-for="r in title.recommendations"
          :key="r.externalId"
          v-bind="r"
          :to="r.titleId ? `/a-regarder/${r.titleId}` : null"
        >
          <span v-if="r.status" class="badge">{{ statusLabel(r.kind, r.status) }}</span>
          <button v-else type="button" class="small-btn" :disabled="busy" @click="addReco(r)">{{ wishLabel(r.kind) }}</button>
        </PosterCard>
      </div>
    </section>
  </template>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import PosterCard from '../components/PosterCard.vue'
import { ensureMediaPerson, loadPersons, personId, SERIES_STATE_HELP, statusLabel, wishLabel } from '../media'
import api, { errorMessage } from '../services/api'

const props = defineProps({ id: { type: String, required: true } })

const title = ref(null)
const error = ref('')
const busy = ref(false)
const review = reactive({ rating: null, note: '', archived: false })

const backLink = computed(() => {
  const kind = title.value?.kind ?? 'SERIE'
  const t = title.value
  let statut = t?.status ?? 'A_VOIR'
  if (t?.abandoned) statut = 'ABANDONNEES'
  else if (t?.archived) statut = 'ARCHIVES'
  return { path: '/a-regarder', query: { type: kind, statut } }
})

const facts = computed(() => {
  const t = title.value
  const parts = [t.typeLabel, t.years || t.year]
  if (t.kind === 'FILM' && t.runtime) parts.push(`${Math.floor(t.runtime / 60)}h${String(t.runtime % 60).padStart(2, '0')}`)
  if (t.kind === 'SERIE' && t.seasonCount) {
    parts.push(`${t.seasonCount} saison${t.seasonCount > 1 ? 's' : ''}, ${t.episodeCount} épisodes`)
  }
  if (t.statusLabel) parts.push(t.statusLabel)
  return parts.filter(Boolean).join(' · ')
})

const importedEntries = computed(() => Object.entries(title.value?.imported ?? {}))

function fullDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
}

function longDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
}

// Saison ouverte : celle en cours (ni vide ni complete), sinon la premiere pas finie.
function seasonOpen(season) {
  const current = title.value.seasons.find(s => s.seen.length > 0 && s.seen.length < s.episodes)
    ?? title.value.seasons.find(s => s.seen.length < s.episodes)
  return current?.number === season.number
}

function show(t) {
  title.value = t
  // Series : seul Charles est propose (bascule et recharge si une autre personne etait choisie).
  ensureMediaPerson(t.kind)
  Object.assign(review, { rating: t.rating, note: t.note ?? '', archived: t.archived })
}

async function act(call, fallback) {
  busy.value = true
  error.value = ''
  try {
    show(await call())
  } catch (e) {
    error.value = errorMessage(e, fallback)
  } finally {
    busy.value = false
  }
}

const load = () => act(() => api.getTitle(props.id, personId.value), 'Impossible de charger cette fiche.')
const refreshNow = () =>
  act(() => api.refreshTitle(props.id, personId.value), 'Mise à jour impossible pour le moment.')
const setStatus = s => act(() => api.setStatus(props.id, personId.value, s), 'Impossible de changer le statut.')
const setAbandoned = abandoned =>
  act(() => api.setAbandoned(props.id, personId.value, abandoned), 'Impossible de changer cette série.')
const setEpisodes = (season, episode, seen) =>
  act(() => api.setEpisodes(props.id, personId.value, season, episode, seen), 'Impossible de cocher cet épisode.')
const saveReview = changes =>
  act(() => api.setReview(props.id, personId.value, { ...review, ...changes }), "Impossible d'enregistrer.")

async function addReco(reco) {
  busy.value = true
  try {
    const added = await api.addTitle(personId.value, reco.kind, reco.externalId, 'A_VOIR')
    Object.assign(reco, { titleId: added.id, status: added.status })
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'ajouter ce titre.")
  } finally {
    busy.value = false
  }
}

watch(() => props.id, load)
watch(personId, load)
onMounted(async () => {
  try {
    await loadPersons()
  } catch {
    // sans la liste des personnes, on garde celle choisie sur l'appareil
  }
  await load()
})
</script>

<style scoped>
.back {
  font-weight: 600;
}
section.card {
  margin-bottom: 14px;
}
h3 {
  margin: 0 0 10px;
}
.hero {
  display: flex;
  gap: 20px;
  flex-wrap: wrap;
}
.poster {
  width: 200px;
  aspect-ratio: 2 / 3;
  border-radius: 12px;
  overflow: hidden;
  background: var(--surface-2);
  display: grid;
  place-items: center;
  font-size: 48px;
  flex-shrink: 0;
}
.poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.facts {
  flex: 1;
  min-width: 240px;
}
.facts h2 {
  margin: 0 0 4px;
}
.facts p {
  margin: 6px 0;
}
.remaining {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 10px 0 !important;
}
.remaining > span:last-child {
  display: flex;
  flex-direction: column;
}
.big {
  font-size: 56px;
  font-weight: 800;
  line-height: 1;
  color: var(--primary);
}
.next {
  color: var(--primary);
  font-weight: 600;
}
.trailer {
  display: inline-block;
  margin: 6px 0;
  font-weight: 600;
}
.status {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 12px;
}
.state {
  flex-basis: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0 0 4px;
}
.small {
  font-size: 14px;
}
.link-btn {
  min-height: 0;
  padding: 2px 6px;
  font-size: 14px;
  background: none;
  color: var(--primary);
  border: none;
}
.overview {
  margin: 0;
  line-height: 1.5;
  white-space: pre-line;
}
.season {
  border-top: 1px solid var(--border);
  padding: 10px 0;
}
.season summary {
  cursor: pointer;
  font-weight: 600;
  min-height: 32px;
}
.episodes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(100px, 1fr));
  gap: 8px;
  margin-top: 8px;
}
.check {
  display: flex;
  align-items: center;
  gap: 8px;
}
.check.all {
  margin-top: 8px;
  font-weight: 600;
}
.review {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  align-items: flex-end;
}
.review label:not(.check) {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-weight: 600;
}
.review .grow {
  flex: 1;
  min-width: 200px;
}
.cast {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
}
.cast li {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 6px;
  border-radius: 10px;
}
.cast li.known {
  background: var(--primary-soft);
}
.cast img,
.face {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  object-fit: cover;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  background: var(--surface-2);
}
.also {
  margin: 2px 0 0;
  font-size: 14px;
  color: var(--primary);
  font-weight: 600;
}
.imported {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 6px 14px;
  margin: 0;
}
.imported dt {
  font-weight: 600;
  text-transform: capitalize;
}
.imported dd {
  margin: 0;
}
.recos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
  gap: 14px;
}
.small-btn {
  min-height: 40px;
  padding: 8px 10px;
  font-size: 14px;
}
.badge {
  align-self: flex-start;
  font-size: 13px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
  color: var(--primary);
  background: var(--primary-soft);
}
</style>
