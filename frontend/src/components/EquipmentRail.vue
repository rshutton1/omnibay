<script setup lang="ts">
/**
 * The right rail: what you can add.
 *
 * Instead of a destination dropdown, each row shows a chip per component and
 * only lights the ones that can actually take the item right now — the answer
 * to "where does this fit?" is visible before you commit, and installing is a
 * single click on the destination you want.
 */
import { computed, ref } from 'vue'
import type { DragPayload } from '@/composables/useEquipmentDrag'
import type { BuildState, CalcResult, EquipmentItem, UpgradeOption } from '@/types'

const props = defineProps<{
  equipment: EquipmentItem[]
  upgrades: Record<string, UpgradeOption[]>
  build: BuildState
  result: CalcResult
  faction: string
  /** Smallest and largest engine rating the chassis takes. */
  engineRange: [number, number]
}>()

const emit = defineEmits<{
  (event: 'install', component: string, itemId: number): void
  (event: 'hover-targets', components: string[]): void
  (event: 'lift-item', payload: DragPayload, pointerEvent: PointerEvent): void
  (event: 'hover-weapon', itemId: number | null, x: number, y: number): void
  (event: 'set-upgrade', category: 'armor' | 'structure' | 'heatsinks', itemId: number): void
  (event: 'artemis', value: boolean): void
}>()

const CATEGORIES = [
  { value: 'weapon', label: 'Weapons' },
  { value: 'ammo', label: 'Ammo' },
  { value: 'module', label: 'Equipment' },
  { value: 'engine', label: 'Engines' },
  { value: 'jumpjet', label: 'Jump jets' },
  { value: 'masc', label: 'MASC' },
] as const

const UPGRADE_CATEGORIES = [
  { key: 'armor', label: 'Armor' },
  { key: 'structure', label: 'Structure' },
  { key: 'heatsinks', label: 'Heat sinks' },
] as const

const search = ref('')
const chosen = ref<string>('weapon')

function matchesFaction(item: { faction: string }): boolean {
  if (!item.faction) return true
  const wanted = props.faction.toLowerCase().replace(/\s/g, '')
  return item.faction
    .toLowerCase()
    .split(',')
    .some((part) => part.replace(/\s/g, '') === wanted)
}

const components = computed(() => Object.values(props.result.components))

/** Hardpoints of a type, leaving out any taken by weapons built into the mech. */
function openHardpoints(type: string): number {
  return components.value.reduce(
    (total, component) =>
      total +
      (component.hardpoint_capacity[type] ?? 0) -
      component.fixed_items.filter((item) => item.hardpoint_type === type).length,
    0,
  )
}

function builtIn(category: string): number {
  return components.value.reduce(
    (total, component) =>
      total + component.fixed_items.filter((item) => item.category === category).length,
    0,
  )
}

/**
 * Whether this mech, with the omnipods it has on, could ever mount an item.
 *
 * Only what the chassis rules out is hidden. Something that merely does not
 * fit right now, for want of slots or tonnage, stays listed with its
 * destinations dimmed.
 */
const canMount = computed(() => {
  const { mech, jump_jets, heat } = props.result
  const hardpoints = new Set(
    components.value.flatMap((component) =>
      Object.keys(component.hardpoint_capacity).filter(
        (type) => component.hardpoint_capacity[type] > 0,
      ),
    ),
  )
  const open = new Set([...hardpoints].filter((type) => openHardpoints(type) > 0))
  const jets = jump_jets.limit > builtIn('jumpjet')
  const masc = mech.masc && !builtIn('masc')
  const ecm = components.value.some((component) => component.ecm)
  const [minRating, maxRating] = props.engineRange

  return (item: EquipmentItem): boolean => {
    if (item.built_in || !matchesFaction(item)) return false
    if (item.tons_range) {
      const [from, below] = item.tons_range
      if (mech.max_tons < from || mech.max_tons >= below) return false
    }
    switch (item.item_type) {
      case 'weapon':
        return open.has(item.group)
      case 'ammo':
        return hardpoints.has(item.group)
      case 'jumpjet':
        return jets
      case 'masc':
        return masc
      case 'engine': {
        // An omnimech's engine is welded in.
        const rating = Number(item.stats.rating)
        return !mech.is_omnimech && rating >= minRating && rating <= maxRating
      }
    }
    if (item.category === 'ecm') return ecm
    // The heat sink upgrade decides which kind the whole mech uses.
    if (item.category === 'heatsink') return /double/i.test(item.display_name) === heat.double
    return true
  }
})

const mountable = computed(() => props.equipment.filter(canMount.value))

/** Tabs with something in them for this mech. */
const tabs = computed(() =>
  CATEGORIES.filter((entry) => mountable.value.some((item) => item.item_type === entry.value)),
)

/** The chosen tab, unless a different mech or omnipod has emptied it. */
const category = computed(() =>
  tabs.value.some((entry) => entry.value === chosen.value)
    ? chosen.value
    : (tabs.value[0]?.value ?? 'weapon'),
)

const visible = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return mountable.value
    .filter((item) => item.item_type === category.value)
    .filter((item) => !needle || item.display_name.toLowerCase().includes(needle))
    .sort((a, b) => a.display_name.localeCompare(b.display_name))
})

/** Upgrades for the mech's own tech base, plus whatever it already has. */
function upgradeOptions(key: (typeof UPGRADE_CATEGORIES)[number]['key']): UpgradeOption[] {
  return (props.upgrades[key] ?? []).filter(
    (option) => matchesFaction(option) || option.id === props.build.upgrades[key],
  )
}

const usesMissiles = computed(() =>
  components.value.some((component) => (component.hardpoint_capacity.missile ?? 0) > 0),
)

/**
 * Shelves within a tab, in MechDB's order. Empty ones are left out, so the
 * list answers "what can this mech carry?" rather than listing the game.
 */
const SHELVES: Record<string, { key: string; label: string; tone: string }[]> = {
  weapon: [
    { key: 'energy', label: 'Energy', tone: 'cat-weapon-energy' },
    { key: 'ballistic', label: 'Ballistic', tone: 'cat-weapon-ballistic' },
    { key: 'missile', label: 'Missile', tone: 'cat-weapon-missile' },
    { key: 'ams', label: 'AMS', tone: 'cat-weapon-ams' },
  ],
  ammo: [
    { key: 'ballistic', label: 'Ballistic ammo', tone: 'cat-weapon-ballistic' },
    { key: 'missile', label: 'Missile ammo', tone: 'cat-weapon-missile' },
    { key: 'ams', label: 'AMS ammo', tone: 'cat-weapon-ams' },
  ],
  module: [
    { key: 'ecm', label: 'ECM', tone: 'cat-ecm' },
    { key: 'sensor', label: 'Sensor', tone: 'cat-equipment' },
    { key: 'misc', label: 'Misc', tone: 'cat-equipment' },
  ],
  engine: [{ key: 'engine', label: 'Engines', tone: 'cat-engine' }],
  jumpjet: [{ key: 'jumpjet', label: 'Jump jets', tone: 'cat-jumpjet' }],
  masc: [{ key: 'masc', label: 'MASC', tone: 'cat-masc' }],
}

const shelves = computed(() => {
  const defs = SHELVES[category.value] ?? [{ key: 'other', label: 'Other', tone: 'cat-equipment' }]
  const byGroup = new Map<string, EquipmentItem[]>()
  for (const item of visible.value) {
    const list = byGroup.get(item.group) ?? []
    list.push(item)
    byGroup.set(item.group, list)
  }
  return defs
    .map((shelf) => ({ ...shelf, items: byGroup.get(shelf.key) ?? [] }))
    .filter((shelf) => shelf.items.length)
})

/** Shelves the user has folded shut. Keyed by tab so folding ammo leaves weapons alone. */
const collapsed = ref(new Set<string>())

function shelfId(key: string): string {
  return `${category.value}:${key}`
}

function toggleShelf(key: string) {
  const id = shelfId(key)
  const next = new Set(collapsed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  collapsed.value = next
}

/** Ordered so the chips read left to right like the mirrored mech diagram. */
const componentOrder = [
  'right_arm',
  'right_torso',
  'head',
  'centre_torso',
  'left_torso',
  'left_arm',
  'right_leg',
  'left_leg',
]

function fitsIn(item: EquipmentItem, componentName: string): boolean {
  const component = props.result.components[componentName]
  if (!component) return false
  if (component.free_slots < Math.max(1, item.slots)) return false
  if (item.category === 'ecm' && !component.ecm) return false
  if (!item.hardpoint_type) return true
  const capacity = component.hardpoint_capacity[item.hardpoint_type] ?? 0
  const used = component.hardpoints[item.hardpoint_type] ?? 0
  return used < capacity
}

function targetsFor(item: EquipmentItem): string[] {
  return componentOrder.filter((name) => fitsIn(item, name))
}

function onRowHover(event: MouseEvent, item: EquipmentItem) {
  emit('hover-weapon', item.id, event.clientX, event.clientY)
}

/** Start a drag out of the catalogue. Clicks on the chips are unaffected. */
function onRowPointerDown(event: PointerEvent, item: EquipmentItem) {
  // Chips are buttons; let them handle their own clicks.
  if ((event.target as HTMLElement).closest('button')) return
  emit(
    'lift-item',
    {
      itemId: item.id,
      label: item.display_name,
      category: item.category,
      slots: item.slots,
      tons: item.tons,
      origin: null,
    },
    event,
  )
}

/** Colour the row by what kind of thing it is, matching the slot grid. */
function toneFor(item: EquipmentItem): string {
  return `cat-${item.category}`
}
</script>

<template>
  <aside class="rail">
    <section class="panel clip catalogue">
      <div class="controls">
        <div class="tabs">
          <button
            v-for="entry in tabs"
            :key="entry.value"
            :class="{ active: category === entry.value }"
            @click="chosen = entry.value"
          >
            {{ entry.label }}
          </button>
        </div>
        <input v-model="search" type="search" placeholder="Filter…" />
      </div>

      <div class="shelves" @mouseleave="emit('hover-targets', [])">
        <section v-for="shelf in shelves" :key="shelf.key" class="shelf" :class="shelf.tone">
          <button
            class="shelf-head"
            :class="{ folded: collapsed.has(shelfId(shelf.key)) }"
            :aria-expanded="!collapsed.has(shelfId(shelf.key))"
            @click="toggleShelf(shelf.key)"
          >
            <span class="chevron" aria-hidden="true">▾</span>
            <span class="shelf-label">{{ shelf.label }}</span>
            <span class="shelf-count mono">{{ shelf.items.length }}</span>
            <span class="shelf-col mono">slots</span>
            <span class="shelf-col mono">tons</span>
          </button>
          <ul v-show="!collapsed.has(shelfId(shelf.key))" class="items">
            <li
              v-for="item in shelf.items"
              :key="item.id"
              :class="[toneFor(item), { draggable: targetsFor(item).length }]"
              @mouseenter="emit('hover-targets', targetsFor(item))"
              @mousemove="onRowHover($event, item)"
              @mouseleave="emit('hover-weapon', null, 0, 0)"
              @pointerdown="onRowPointerDown($event, item)"
            >
              <div class="row">
                <span class="spine" />
                <span class="name">{{ item.display_name }}</span>
                <span class="stat mono faint">{{ item.slots }}</span>
                <span class="stat mono faint">{{ item.tons }}</span>
              </div>
              <div class="targets">
                <button
                  v-for="name in componentOrder"
                  :key="name"
                  class="chip mono"
                  :disabled="!fitsIn(item, name)"
                  :title="
                    fitsIn(item, name)
                      ? `Install in ${result.components[name].label}`
                      : `Will not fit in ${result.components[name].label}`
                  "
                  @click="emit('install', name, item.id)"
                >
                  {{ result.components[name].abbreviation }}
                </button>
              </div>
            </li>
          </ul>
        </section>
        <p v-if="!shelves.length" class="none faint">Nothing matches.</p>
      </div>
    </section>

    <section class="panel clip upgrades">
      <h3 class="rail-heading">Upgrades</h3>
      <label v-for="entry in UPGRADE_CATEGORIES" :key="entry.key">
        <span class="faint">{{ entry.label }}</span>
        <select
          :value="build.upgrades[entry.key] ?? ''"
          @change="emit('set-upgrade', entry.key, Number(($event.target as HTMLSelectElement).value))"
        >
          <option v-for="option in upgradeOptions(entry.key)" :key="option.id" :value="option.id">
            {{ option.display_name }}
          </option>
        </select>
      </label>
      <label v-if="usesMissiles || build.upgrades.artemis" class="check">
        <input
          type="checkbox"
          :checked="build.upgrades.artemis"
          @change="emit('artemis', ($event.target as HTMLInputElement).checked)"
        />
        <span class="faint">Artemis guidance</span>
      </label>
    </section>
  </aside>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: var(--gap);
  min-width: 0;
}
.catalogue {
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.controls {
  padding: 7px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
.tabs button {
  font-size: 10px;
  padding: 3px 7px;
  color: var(--text-dim);
  background: var(--bg-sunken);
}
.tabs button.active {
  color: var(--accent);
  border-color: var(--accent-dim);
  background: #1e242e;
}
.controls input {
  font-size: 11px;
}

.shelves {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 5px;
  max-height: 620px;
  overflow-y: auto;
}
/* Solid class-coloured bar with dark text, as MechDB's warehouse headers.
   The columns line up with the slots/tons figures in the rows below. */
.shelf-head {
  width: 100%;
  display: grid;
  grid-template-columns: 10px 1fr auto 30px 34px;
  align-items: center;
  gap: 5px;
  padding: 3px 6px 3px 4px;
  border: none;
  border-radius: 2px;
  background: var(--tone, var(--c-equipment));
  color: var(--c-slot-text-dark);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  text-align: left;
  cursor: pointer;
}
/* Outranks the global button:hover, which would otherwise dim the bar. */
.shelf-head:hover:not(:disabled) {
  background: var(--tone, var(--c-equipment));
  border: none;
  filter: brightness(1.08);
}
.chevron {
  font-size: 10px;
  line-height: 1;
  transition: transform 0.12s;
}
.shelf-head.folded .chevron {
  transform: rotate(-90deg);
}
.shelf-count {
  font-weight: 400;
  font-size: 9px;
  opacity: 0.7;
}
.shelf-col {
  font-weight: 400;
  font-size: 8.5px;
  letter-spacing: 0;
  text-transform: none;
  text-align: right;
  opacity: 0.75;
}
.items {
  list-style: none;
  margin: 0;
  padding: 3px 0 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.items li {
  background: var(--bg-cell);
  border-radius: 2px;
  padding: 4px 5px 5px;
}
.items li.draggable .name {
  cursor: grab;
}
.row {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
}
.spine {
  width: 3px;
  height: 11px;
  border-radius: 2px;
  background: var(--tone, var(--c-equipment));
  flex: none;
}
.name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--tone, var(--text));
}
.stat {
  font-size: 9.5px;
  white-space: nowrap;
  text-align: right;
  flex: none;
}
.stat:nth-last-child(2) {
  width: 30px;
}
.stat:last-child {
  width: 34px;
}
.targets {
  display: flex;
  gap: 2px;
  margin-top: 3px;
}
.chip {
  flex: 1;
  padding: 1px 0;
  font-size: 8.5px;
  letter-spacing: 0.04em;
  background: var(--bg-sunken);
  border-color: var(--border);
  color: var(--text-faint);
}
.chip:not(:disabled) {
  color: var(--text);
  border-color: var(--border-strong);
  background: #202832;
}
.chip:not(:disabled):hover {
  background: var(--accent);
  border-color: var(--accent);
  color: #12160c;
}
/* Kept legible rather than nearly invisible: a row of dim chips is the answer
   to "where does this fit?" (nowhere), not a rendering failure. */
.chip:disabled {
  opacity: 0.5;
  border-style: dashed;
}
.none {
  margin: 0;
  padding: 6px 4px;
  font-size: 11px;
}


.upgrades {
  padding: 9px 11px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.upgrades label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
}
.upgrades select {
  flex: 1;
  min-width: 0;
  font-size: 10.5px;
  padding: 3px 5px;
}
.check {
  justify-content: flex-start;
  gap: 5px;
}
</style>
