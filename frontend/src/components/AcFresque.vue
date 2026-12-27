<template>
  <div class="fresque">
    <header>
      <h3>{{ doc.title }}</h3>
      <p v-if="doc.lede" class="lede">{{ doc.lede }}</p>
      <nav class="jump" aria-label="Sections de la fresque">
        <a v-for="s in doc.sections" :key="s.id" :href="`#fq-${s.id}`" @click.prevent="go(s.id)">{{ s.title }}</a>
      </nav>
      <div v-if="doc.eras?.length" class="eras" aria-label="Les jeux et leurs dates">
        <div v-for="e in doc.eras" :key="e.name" :style="{ '--c': e.color }">
          <strong>{{ e.name }}</strong>{{ e.dates }}
        </div>
      </div>
    </header>

    <section v-for="s in doc.sections" :id="`fq-${s.id}`" :key="s.id">
      <h3 class="sec">{{ s.title }}</h3>
      <template v-for="(b, i) in s.blocks" :key="i">
        <p v-if="b.t === 'p'"><AcRich :parts="b.text" /></p>
        <p v-else-if="b.t === 'note'" class="note"><AcRich :parts="b.text" /></p>
        <div v-else-if="b.t === 'warn'" class="warn" role="note">
          <span class="warn-icon" aria-hidden="true">⚠️</span><p><AcRich :parts="b.text" /></p>
        </div>
        <h4 v-else-if="b.t === 'h3'" :style="eraColor(b.text)" :class="{ game: b.tag }">
          {{ b.text }}<span v-if="b.tag" class="tag">{{ b.tag }}</span>
        </h4>

        <div v-else-if="b.t === 'threads'" class="threads">
          <div v-for="it in b.items" :key="it.title"><b>{{ it.title }}</b><span>{{ it.text }}</span></div>
        </div>

        <ol v-else-if="b.t === 'chain'" class="chain">
          <li v-for="(n, k) in b.nodes" :key="k" class="node">
            <span v-if="n.gen" class="gen">{{ n.gen }}</span>
            <div class="couple">
              <div v-for="(c, j) in n.cards" :key="j" :style="{ '--c': c.color || '#55646f' }">
                <small v-if="c.label">{{ c.label }}</small>
                <b>{{ c.name }}</b>
                <p v-if="c.text">{{ c.text }}</p>
              </div>
            </div>
          </li>
        </ol>

        <div v-else-if="b.t === 'callout'" class="callouts">
          <!-- Une mise en garde (parenté non confirmée, wikis qui divergent...) reste dans un encadré d'avertissement -->
          <template v-for="(p, k) in groupParas(b.paras)" :key="k">
            <div :class="p.warn ? 'warn' : 'callout'" :role="p.warn ? 'note' : null">
              <span v-if="p.warn" class="warn-icon" aria-hidden="true">⚠️</span>
              <div><p v-for="(q, m) in p.items" :key="m"><AcRich :parts="q.text" /></p></div>
            </div>
          </template>
        </div>

        <div v-else-if="b.t === 'timeline'" class="timeline">
          <div class="filters" role="group" aria-label="Filtrer la frise">
            <select v-model="gameFilter" aria-label="Jeu">
              <option value="">Tous les jeux</option>
              <option v-for="g in frise.games" :key="g" :value="g">{{ g }}</option>
            </select>
            <select v-model="kindFilter" aria-label="Type">
              <option value="">Jeux, DLC et liens</option>
              <option v-for="k in frise.kinds" :key="k" :value="k">{{ k }}</option>
            </select>
            <span class="muted small">{{ shown(b.events).length }} / {{ b.events.length }} événements</span>
          </div>
          <ol class="tl">
            <li v-for="(ev, k) in shown(b.events)" :key="k" class="ev" :style="{ '--c': ev.color || '#55646f' }">
              <span class="date">{{ ev.date }}</span>
              <div class="card-ev">
                <div class="chips"><span v-for="c in ev.chips" :key="c" class="chip">{{ c }}</span></div>
                <h5>{{ ev.title }}</h5>
                <p v-for="(p, m) in ev.paras" :key="m"><AcRich :parts="p" /></p>
              </div>
            </li>
          </ol>
        </div>

        <div v-else-if="b.t === 'groups'" class="groups">
          <div v-for="g in b.items" :key="g.title" class="group" :style="{ '--c': g.color || '#55646f' }">
            <h5>{{ g.title }}</h5>
            <ul>
              <li v-for="(e, k) in g.entries" :key="k"><b>{{ e.name }}</b> <span>{{ e.text }}</span></li>
            </ul>
          </div>
        </div>

        <div v-else-if="b.t === 'table'" class="tablewrap">
          <table>
            <thead><tr><th v-for="h in b.head" :key="h">{{ h }}</th></tr></thead>
            <tbody>
              <template v-for="(r, k) in b.rows" :key="k">
                <tr v-if="r.group" class="grp"><th :colspan="b.head.length">{{ r.group }}</th></tr>
                <tr v-else>
                  <td v-for="(c, m) in r.cells" :key="m">
                    <span v-if="m === 0 && r.color" class="badge" :style="{ background: r.color }" />
                    <AcRich :parts="c" />
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>

        <blockquote v-else-if="b.t === 'quote'" class="quote">
          {{ b.text }}<small v-if="b.cite">{{ b.cite }}</small>
        </blockquote>

        <ul v-else-if="b.t === 'list'" class="list">
          <li v-for="(it, k) in b.items" :key="k"><AcRich :parts="it" /></li>
        </ul>

        <ul v-else-if="b.t === 'links'" class="sources">
          <li v-for="(it, k) in b.items" :key="k">
            <a :href="it.href" target="_blank" rel="noopener noreferrer">{{ it.text }}</a>
          </li>
        </ul>
      </template>
    </section>
  </div>
</template>

<script setup>
// Fresque chronologique Assassin's Creed : rendu du fichier JSON depose sur le serveur (voir README).
import { computed, ref } from 'vue'
import AcRich from './AcRich.vue'

const props = defineProps({ doc: { type: Object, required: true } })

const gameFilter = ref('')
const kindFilter = ref('')

// Frise : premiere pastille = le jeu, la seconde = le type (Jeu, DLC, Lien...)
const frise = computed(() => {
  const games = new Set()
  const kinds = new Set()
  for (const s of props.doc.sections) {
    for (const b of s.blocks) {
      if (b.t !== 'timeline') continue
      for (const ev of b.events) {
        if (ev.chips[0]) games.add(ev.chips[0])
        for (const c of ev.chips.slice(1)) kinds.add(c)
      }
    }
  }
  return { games: [...games], kinds: [...kinds] }
})

function shown(events) {
  return events.filter(ev =>
    (!gameFilter.value || ev.chips[0] === gameFilter.value) &&
    (!kindFilter.value || ev.chips.slice(1).includes(kindFilter.value)))
}

// Paragraphes consecutifs de meme nature regroupes : un encadre normal, un encadre d'avertissement
function groupParas(paras) {
  const out = []
  for (const p of paras) {
    const warn = Boolean(p.warn)
    if (out.length && out.at(-1).warn === warn) out.at(-1).items.push(p)
    else out.push({ warn, items: [p] })
  }
  return out
}

const eraByName = computed(() => Object.fromEntries((props.doc.eras ?? []).map(e => [e.name, e.color])))
function eraColor(title) {
  const c = eraByName.value[title]
  return c ? { '--c': c } : {}
}

function go(id) {
  document.getElementById(`fq-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<style scoped>
.fresque { display: flex; flex-direction: column; gap: 8px; line-height: 1.55; }
header h3 { font-size: 24px; margin: 0; }
.lede { color: var(--text-muted); margin: 8px 0 0; }
.jump { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
.jump a {
  font-size: 13px; padding: 5px 11px; border: 1px solid var(--border); border-radius: 999px;
  background: var(--surface); color: var(--text); text-decoration: none;
}
.eras { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; margin-top: 16px; }
.eras div {
  padding: 8px 10px; font-size: 13px; border: 1px solid var(--border); border-top: 4px solid var(--c);
  border-radius: 10px; background: var(--surface);
}
.eras strong { display: block; font-size: 15px; }
section { margin-top: 30px; scroll-margin-top: 12px; }
h3.sec { font-size: 21px; margin: 0 0 10px; }
h4 { font-size: 17px; margin: 20px 0 8px; }
h4.game { padding-left: 12px; border-left: 4px solid var(--c, var(--border)); }
.tag { font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px; margin-left: 8px; background: var(--surface-2); }
p { margin: 0 0 10px; }
.note { font-size: 14px; color: var(--text-muted); }
.small { font-size: 13px; }

.threads { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); }
.threads div { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }
.threads b { display: block; margin-bottom: 4px; }
.threads span { color: var(--text-muted); font-size: 14px; }

.chain { list-style: none; margin: 10px 0 0; padding: 0; }
.node { position: relative; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 28px; }
.node:not(:last-child)::after {
  content: "↓"; position: absolute; left: 50%; bottom: -25px; transform: translateX(-50%); color: var(--text-muted); font-size: 18px;
}
.gen { display: block; font-size: 12px; text-transform: uppercase; letter-spacing: .06em; color: var(--text-muted); font-weight: 700; margin-bottom: 8px; }
.couple { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
.couple > div { border-left: 4px solid var(--c); background: var(--surface-2); border-radius: 8px; padding: 9px 11px; }
.couple small { display: block; color: var(--text-muted); font-size: 12px; font-weight: 700; letter-spacing: .03em; margin-bottom: 2px; }
.couple b { display: block; font-size: 17px; }
.couple p { margin: 2px 0 0; font-size: 14px; }

.callouts { display: flex; flex-direction: column; gap: 8px; margin: 6px 0 12px; }
.callout { border: 1px solid var(--border); border-left: 4px solid #9a6a0c; background: var(--surface); border-radius: 10px; padding: 10px 13px; }
.callout p:last-child, .warn p:last-child { margin: 0; }
/* Mise en garde : visuellement a part du texte normal */
.warn {
  display: flex; gap: 10px; align-items: flex-start; margin: 6px 0 12px;
  border: 1px solid #f59e0b; border-left: 6px solid #d97706; background: #fffbeb; color: #78350f;
  border-radius: 10px; padding: 10px 13px;
}
.callouts .warn { margin: 0; }
.warn-icon { font-size: 18px; line-height: 1.4; }

.filters { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 8px 0 16px; }
.tl { list-style: none; margin: 0; padding: 0; position: relative; }
.tl::before { content: ""; position: absolute; left: 7px; top: 6px; bottom: 6px; width: 2px; background: var(--border); }
.ev { position: relative; padding: 0 0 18px 30px; }
.ev::before {
  content: ""; position: absolute; left: 0; top: 5px; width: 12px; height: 12px; border-radius: 50%;
  background: var(--c); border: 2px solid var(--surface); box-shadow: 0 0 0 2px var(--c);
}
.date { font-size: 14px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; color: var(--c); }
.card-ev { margin-top: 4px; background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--c); border-radius: 10px; padding: 11px 14px; }
.card-ev h5 { font-size: 16px; margin: 0 0 6px; }
.card-ev p { font-size: 14px; margin-bottom: 6px; }
.card-ev p:last-child { margin-bottom: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
.chip { font-size: 11px; font-weight: 700; padding: 2px 9px; border-radius: 999px; background: color-mix(in srgb, var(--c) 16%, white); }

.groups { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
.group { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
.group h5 { font-size: 15px; margin: 0 0 8px; display: flex; align-items: center; gap: 8px; }
.group h5::before { content: ""; width: 10px; height: 10px; border-radius: 50%; background: var(--c); flex: none; }
.group ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; }
.group li { font-size: 14px; padding-top: 6px; border-top: 1px solid var(--border); }
.group li:first-child { border-top: 0; padding-top: 0; }
.group li span { color: var(--text-muted); }

.tablewrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); margin: 6px 0 14px; }
table { border-collapse: collapse; width: 100%; min-width: 620px; font-size: 13px; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--border); }
thead th { font-size: 12px; text-transform: uppercase; letter-spacing: .05em; color: var(--text-muted); }
tr:last-child td { border-bottom: 0; }
td:first-child { font-weight: 600; }
tr.grp th { background: var(--surface-2); font-size: 13px; letter-spacing: .03em; }
.badge { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }

.quote { margin: 8px 0; border: 1px solid var(--border); border-left: 4px solid #1d5f8c; border-radius: 10px; padding: 10px 14px; background: var(--surface); font-size: 17px; }
.quote small { display: block; font-size: 13px; color: var(--text-muted); margin-top: 4px; }
.list { margin: 0 0 10px; padding-left: 22px; }
.sources { font-size: 14px; padding-left: 20px; columns: 2 280px; }
</style>
