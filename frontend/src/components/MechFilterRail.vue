<script setup lang="ts">
/**
 * The browser's filter rail: what a mech must have to be listed.
 *
 * It edits the shared filter state directly; the view does the matching.
 */
import { computed, ref } from 'vue'
import {
  EXTRAS,
  HARDPOINT_TYPES,
  PLACES,
  hasFilters,
  mechFilters as filters,
  resetFilters,
} from '@/mechFilters'
import type { QuirkOption } from '@/types'

const props = defineProps<{
  factions: string[]
  weightClasses: string[]
  quirks: QuirkOption[]
}>()

const quirkSearch = ref('')

const quirkChoices = computed(() => {
  const words = quirkSearch.value.toLowerCase().split(/\s+/).filter(Boolean)
  const taken = new Set(filters.quirks.map((quirk) => quirk.id))
  return props.quirks
    .map((quirk, id) => ({ ...quirk, id }))
    .filter(
      (quirk) =>
        !taken.has(quirk.id) && words.every((word) => quirk.label.toLowerCase().includes(word)),
    )
})

function addQuirk(id: number) {
  filters.quirks.push({ id, min: '' })
  quirkSearch.value = ''
}

function addFirstMatch() {
  if (quirkSearch.value.trim() && quirkChoices.value.length) addQuirk(quirkChoices.value[0].id)
}

function removeQuirk(id: number) {
  filters.quirks = filters.quirks.filter((quirk) => quirk.id !== id)
}

function reset() {
  resetFilters()
  quirkSearch.value = ''
}
</script>

<template>
  <aside class="rail panel" aria-label="Mech filters">
    <input
      v-model="filters.search"
      type="search"
      placeholder="Search chassis or variant…"
      aria-label="Search chassis or variant"
    />

    <div class="selects">
      <select v-model="filters.faction" aria-label="Faction">
        <option value="">All factions</option>
        <option v-for="f in factions" :key="f" :value="f">{{ f }}</option>
      </select>
      <select v-model="filters.weightClass" aria-label="Weight class">
        <option value="">All weights</option>
        <option v-for="w in weightClasses" :key="w" :value="w">{{ w }}</option>
      </select>
      <select v-model="filters.chassisType" aria-label="Chassis type">
        <option value="">All types</option>
        <option value="omni">Omnimechs</option>
        <option value="battle">Battlemechs</option>
      </select>
      <select v-model="filters.variants" aria-label="Variants">
        <option value="">All variants</option>
        <option value="hero">Heroes only</option>
        <option value="no-specials">Hide specials</option>
      </select>
    </div>

    <section>
      <h3 class="rail-heading">Equipment</h3>
      <div class="extras">
        <label v-for="extra in EXTRAS" :key="extra.value">
          <input v-model="filters.extras" type="checkbox" :value="extra.value" />
          {{ extra.label }}
        </label>
      </div>
    </section>

    <section>
      <h3 class="rail-heading">Top speed</h3>
      <label class="speed" title="With the largest engine it takes, before pilot skills">
        at least
        <input v-model.number="filters.minSpeed" class="mono" type="number" min="0" step="5" />
        kph
      </label>
    </section>

    <section>
      <h3 class="rail-heading">Hardpoints</h3>
      <div v-for="type in HARDPOINT_TYPES" :key="type" class="hardpoint">
        <span :class="`hp-${type}`">{{ type === 'ams' ? 'AMS' : type }}</span>
        <select v-model.number="filters.hardpoints[type].min" :aria-label="`Minimum ${type}`">
          <option :value="0">any</option>
          <option v-for="n in 12" :key="n" :value="n">{{ n }}+</option>
        </select>
        <select
          v-model="filters.hardpoints[type].place"
          :disabled="!filters.hardpoints[type].min"
          :aria-label="`Where the ${type} hardpoints are`"
        >
          <option v-for="place in PLACES" :key="place.value" :value="place.value">
            {{ place.label }}
          </option>
        </select>
      </div>
    </section>

    <section>
      <h3 class="rail-heading">Quirks</h3>
      <div v-for="wanted in filters.quirks" :key="wanted.id" class="wanted">
        <span class="wanted-label">{{ quirks[wanted.id].label }}</span>
        <label title="Smallest bonus to list">
          ≥
          <input
            v-model.number="wanted.min"
            class="mono"
            type="number"
            min="0"
            placeholder="any"
            :aria-label="`Minimum ${quirks[wanted.id].label}`"
          />
          <span class="unit">{{ quirks[wanted.id].percent ? '%' : '' }}</span>
        </label>
        <button
          class="drop"
          :aria-label="`Remove ${quirks[wanted.id].label}`"
          @click="removeQuirk(wanted.id)"
        >
          ×
        </button>
      </div>
      <input
        v-model="quirkSearch"
        type="search"
        placeholder="Find a quirk…"
        aria-label="Find a quirk"
        @keydown.enter.prevent="addFirstMatch()"
      />
      <ul class="choices">
        <li v-for="quirk in quirkChoices" :key="quirk.id">
          <button @click="addQuirk(quirk.id)">
            {{ quirk.label }}<span v-if="quirk.percent" class="faint"> %</span>
          </button>
        </li>
        <li v-if="!quirkChoices.length" class="faint none">No quirk by that name</li>
      </ul>
    </section>

    <button :disabled="!hasFilters(filters)" @click="reset()">Clear filters</button>
  </aside>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 10px 11px;
  font-size: 12px;
}
.rail > input,
section > input {
  width: 100%;
}
.selects {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
}
.extras {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.extras label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.extras input {
  margin: 0;
  accent-color: var(--accent);
}
.speed input {
  width: 68px;
  margin: 0 3px;
}
.hardpoint {
  display: grid;
  grid-template-columns: 58px 58px minmax(0, 1fr);
  gap: 5px;
  align-items: center;
  margin-bottom: 4px;
  text-transform: capitalize;
}
.hardpoint select {
  padding: 3px 4px;
}
.hardpoint select:disabled {
  opacity: 0.35;
}
.wanted {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 5px;
  padding: 3px 3px 3px 7px;
  background: var(--bg-cell);
  border-radius: 2px;
  font-size: 11px;
}
.wanted-label {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.wanted label {
  white-space: nowrap;
}
.wanted input {
  width: 50px;
  padding: 2px 4px;
}
.unit {
  display: inline-block;
  width: 1em;
}
.drop {
  padding: 0 5px;
  background: none;
  border: none;
  color: var(--text-dim);
}
.drop:hover:not(:disabled) {
  background: none;
  color: var(--danger);
}
.choices {
  list-style: none;
  margin: 4px 0 0;
  padding: 0;
  height: 170px;
  overflow-y: auto;
  background: var(--bg-sunken);
  border-radius: var(--radius);
}
.choices button {
  width: 100%;
  padding: 2px 7px;
  text-align: left;
  font-size: 11px;
  background: none;
  border: none;
  border-radius: 0;
}
.choices button:hover {
  background: var(--bg-cell);
}
.none {
  padding: 4px 7px;
}
</style>
