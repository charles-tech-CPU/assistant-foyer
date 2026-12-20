<template>
  <div class="scroll">
    <table class="grid">
      <thead>
        <tr>
          <td></td>
          <th v-for="col in round.question.cols" :key="col" scope="col">{{ col }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, r) in round.question.rows" :key="row">
          <th scope="row">{{ row }}</th>
          <td v-for="(col, c) in round.question.cols" :key="col">
            <button
              type="button"
              class="cell"
              :class="{ filled: cellAt(r, c).pokemon, selected: !round.finished && selected === r * SIZE + c }"
              :disabled="busy || round.finished || !!cellAt(r, c).pokemon"
              :aria-pressed="selected === r * SIZE + c"
              :aria-label="cellLabel(row, col, cellAt(r, c))"
              @click="emit('select', r * SIZE + c)"
            >
              <template v-if="cellAt(r, c).pokemon">
                <img v-if="cellAt(r, c).pokemon.imageUrl" :src="cellAt(r, c).pokemon.imageUrl" alt="" />
                <strong>{{ cellAt(r, c).pokemon.name }}</strong>
                <span class="pts">+{{ cellAt(r, c).points }}</span>
              </template>
              <span v-else-if="!round.finished" class="muted">{{ cellAt(r, c).points }} pt{{ cellAt(r, c).points > 1 ? 's' : '' }}</span>
              <span v-if="cellAt(r, c).possible" class="muted possible">{{ cellAt(r, c).possible }} possibles</span>
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
// Grille du Pokemorpion : criteres en tete de ligne et de colonne, une case choisie a la fois.
const SIZE = 3

const props = defineProps({
  round: { type: Object, required: true },
  selected: { type: Number, default: null },
  busy: { type: Boolean, default: false }
})
const emit = defineEmits(['select'])

const cellAt = (r, c) => props.round.cells[r * SIZE + c]
const cellLabel = (row, col, cell) => `${row}, ${col} : ${cell.pokemon?.name ?? 'case vide'}`
</script>

<style scoped>
.scroll {
  overflow-x: auto;
}
.grid {
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 6px;
}
.grid th {
  padding: 4px;
  font-size: 14px;
  font-weight: 700;
  text-align: center;
  overflow-wrap: break-word;
}
.grid td {
  padding: 0;
}
.cell {
  width: 100%;
  height: 132px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  background: var(--surface-2);
  border: 2px solid var(--border);
  color: var(--text);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.cell:disabled {
  opacity: 1;
}
.cell.selected {
  border-color: var(--primary);
  background: var(--primary-soft);
}
.cell.filled {
  border-color: var(--success);
}
.cell img {
  width: 64px;
  height: 64px;
  object-fit: contain;
}
.pts {
  color: var(--success);
  font-weight: 700;
}
.possible {
  font-size: 12px;
}
@media (max-width: 560px) {
  .grid {
    border-spacing: 3px;
  }
  .grid th,
  .cell {
    font-size: 11px;
    padding: 2px;
  }
  .cell {
    height: 108px;
  }
  .cell img {
    width: 48px;
    height: 48px;
  }
}
</style>
