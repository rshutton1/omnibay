<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import MechFilterRail from '@/components/MechFilterRail.vue'
import { loadMechIndex } from '@/engine/client'
import { warmEngine } from '@/engine/runtime'
import { HARDPOINT_TYPES, matches, mechFilters, quirkValueText } from '@/mechFilters'
import type { MechIndexEntry, QuirkOption } from '@/types'

// The browser reads a precomputed index, so it renders without booting the
// Python engine. Filtering 1,278 records in memory is instant.
const all = shallowRef<MechIndexEntry[]>([])
const quirks = shallowRef<QuirkOption[]>([])
const loading = ref(true)
const error = ref<string | null>(null)

const factions = ref<string[]>([])
const weightClasses = ref<string[]>([])

onMounted(async () => {
  try {
    const index = await loadMechIndex()
    all.value = index.mechs
    quirks.value = index.quirks
    factions.value = index.meta.factions
    weightClasses.value = index.meta.weight_classes
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
    // Browsing is the natural window in which to pay the engine's start-up
    // cost, so the mech lab opens without a wait.
    warmEngine()
  }
})

const mechs = computed(() =>
  all.value.filter((mech) => matches(mech, mechFilters, quirks.value)),
)

const total = computed(() => mechs.value.length)

const grouped = computed(() => {
  const groups = new Map<string, MechIndexEntry[]>()
  for (const mech of mechs.value) {
    const list = groups.get(mech.weight_class) ?? []
    list.push(mech)
    groups.set(mech.weight_class, list)
  }
  return [...groups.entries()]
})
</script>

<template>
  <p v-if="error" class="danger-text">{{ error }}</p>
  <p v-else-if="loading" class="muted">Loading…</p>

  <div v-else class="browser">
    <MechFilterRail
      class="filters"
      :factions="factions"
      :weight-classes="weightClasses"
      :quirks="quirks"
    />

    <div class="results">
      <p class="muted count" role="status">
        {{ total }} matching. Omnimechs are listed by their stock pods.
      </p>
      <p v-if="!total">No mech has all of that. Try removing a filter.</p>

      <section v-for="[weight, list] in grouped" :key="weight" class="group">
        <h2>{{ weight }} <span class="muted">({{ list.length }})</span></h2>
        <div class="grid">
          <article v-for="mech in list" :key="mech.id" class="card panel">
            <header>
              <strong>{{ mech.display_name }}</strong>
              <span class="muted">{{ mech.max_tons }}t · {{ Math.round(mech.top_speed) }} kph</span>
            </header>
            <div class="hardpoints">
              <template v-for="type in HARDPOINT_TYPES" :key="type">
                <span v-if="mech.hardpoints[type]" :class="`hp-${type}`">
                  {{ mech.hardpoints[type] }}{{ type[0].toUpperCase() }}
                </span>
              </template>
              <span v-if="mech.ecm" class="hp-ecm">ECM</span>
              <span v-if="mech.masc" class="muted">MASC</span>
              <span v-if="mech.jump_jets" class="muted">{{ mech.jump_jets }}JJ</span>
            </div>
            <div v-if="mechFilters.quirks.length" class="found mono">
              <span v-for="wanted in mechFilters.quirks" :key="wanted.id">
                <span class="faint">{{ quirks[wanted.id].label }}</span>
                <span class="ok-text">
                  {{ quirkValueText(mech.quirks[wanted.id], quirks[wanted.id]) }}
                </span>
              </span>
            </div>
            <footer>
              <span class="muted tag">{{ mech.is_omnimech ? 'Omni' : mech.faction }}</span>
              <RouterLink :to="`/mechlab/${mech.name}`">Build</RouterLink>
              <RouterLink :to="`/info/${mech.name}`">Info</RouterLink>
            </footer>
          </article>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.browser {
  display: grid;
  grid-template-columns: 254px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
/* Stays put beside a long list, scrolling on its own when it is the taller. */
.filters {
  position: sticky;
  top: 58px;
  max-height: calc(100vh - 72px);
  overflow-y: auto;
}
.count {
  margin: 4px 0 0;
}
.group h2 {
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-dim);
  margin: 18px 0 8px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: var(--gap);
}
.card {
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.card header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}
.hardpoints {
  display: flex;
  gap: 8px;
  font-size: 12px;
  font-family: ui-monospace, Menlo, monospace;
  min-height: 16px;
}
.found {
  display: flex;
  flex-direction: column;
  gap: 1px;
  font-size: 10px;
}
.found > span {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.card footer {
  display: flex;
  gap: 10px;
  align-items: center;
  font-size: 12px;
  border-top: 1px solid var(--border);
  padding-top: 6px;
}
.tag {
  margin-right: auto;
}

@media (max-width: 760px) {
  .browser {
    grid-template-columns: minmax(0, 1fr);
  }
  .filters {
    position: static;
    max-height: none;
  }
}
</style>
