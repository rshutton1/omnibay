// What the mech browser can be narrowed by, and the rules for matching.
import { reactive } from 'vue'
import type { MechIndexEntry, QuirkOption } from '@/types'

export const HARDPOINT_TYPES = ['energy', 'ballistic', 'missile', 'ams'] as const
export type HardpointType = (typeof HARDPOINT_TYPES)[number]

/** Where a hardpoint must be. A pair matches on whichever side has more. */
export const PLACES: { value: string; label: string; components: string[] }[] = [
  { value: '', label: 'Anywhere', components: [] },
  { value: 'arm', label: 'One arm', components: ['right_arm', 'left_arm'] },
  { value: 'side', label: 'One side torso', components: ['right_torso', 'left_torso'] },
  { value: 'right_arm', label: 'Right arm', components: ['right_arm'] },
  { value: 'right_torso', label: 'Right torso', components: ['right_torso'] },
  { value: 'centre_torso', label: 'Centre torso', components: ['centre_torso'] },
  { value: 'head', label: 'Head', components: ['head'] },
  { value: 'left_torso', label: 'Left torso', components: ['left_torso'] },
  { value: 'left_arm', label: 'Left arm', components: ['left_arm'] },
]

export const EXTRAS = [
  { value: 'ecm', label: 'ECM' },
  { value: 'masc', label: 'MASC' },
  { value: 'jets', label: 'Jump jets' },
] as const
export type Extra = (typeof EXTRAS)[number]['value']

export interface QuirkFilter {
  /** Position in the index's quirk list. */
  id: number
  /** Smallest benefit worth listing, as a positive number. */
  min: number | ''
}

export interface MechFilters {
  search: string
  faction: string
  weightClass: string
  chassisType: '' | 'omni' | 'battle'
  variants: '' | 'hero' | 'no-specials'
  extras: Extra[]
  minSpeed: number | ''
  hardpoints: Record<HardpointType, { min: number; place: string }>
  quirks: QuirkFilter[]
}

function blank(): MechFilters {
  return {
    search: '',
    faction: '',
    weightClass: '',
    chassisType: '',
    variants: '',
    extras: [],
    minSpeed: '',
    hardpoints: {
      energy: { min: 0, place: '' },
      ballistic: { min: 0, place: '' },
      missile: { min: 0, place: '' },
      ams: { min: 0, place: '' },
    },
    quirks: [],
  }
}

/** Shared, so opening a mech and coming back keeps the search. */
export const mechFilters = reactive<MechFilters>(blank())

export function resetFilters() {
  Object.assign(mechFilters, blank())
}

export function hasFilters(filters: MechFilters): boolean {
  return JSON.stringify(filters) !== JSON.stringify(blank())
}

/** Weapons of one type the mech can carry in the given place. */
function mountsAt(mech: MechIndexEntry, type: HardpointType, place: string): number {
  const mounts = mech.mounts[type]
  if (!mounts) return 0
  const components = PLACES.find((candidate) => candidate.value === place)?.components ?? []
  if (!components.length) return mech.hardpoints[type] ?? 0
  return Math.max(...components.map((component) => mounts[component] ?? 0))
}

/** Only a quirk that helps counts: nobody is looking for a cooldown penalty. */
function hasQuirk(mech: MechIndexEntry, wanted: QuirkFilter, quirks: QuirkOption[]): boolean {
  const value = mech.quirks[wanted.id]
  if (value === undefined) return false
  const benefit = quirks[wanted.id].lower_is_better ? -value : value
  return benefit > 0 && benefit >= Number(wanted.min)
}

export function matches(
  mech: MechIndexEntry,
  filters: MechFilters,
  quirks: QuirkOption[],
): boolean {
  const needle = filters.search.trim().toLowerCase()
  if (
    needle &&
    ![mech.name, mech.display_name, mech.chassis].some((text) => text.toLowerCase().includes(needle))
  )
    return false
  if (filters.faction && mech.faction !== filters.faction) return false
  if (filters.weightClass && mech.weight_class !== filters.weightClass) return false
  if (filters.chassisType && mech.is_omnimech !== (filters.chassisType === 'omni')) return false
  if (filters.variants === 'hero' && mech.variant_type !== 'hero') return false
  if (filters.variants === 'no-specials' && !['standard', 'hero'].includes(mech.variant_type))
    return false
  if (filters.extras.includes('ecm') && !mech.ecm) return false
  if (filters.extras.includes('masc') && !mech.masc) return false
  if (filters.extras.includes('jets') && !mech.jump_jets) return false
  if (mech.top_speed < Number(filters.minSpeed)) return false
  if (
    HARDPOINT_TYPES.some((type) => {
      const { min, place } = filters.hardpoints[type]
      return min > 0 && mountsAt(mech, type, place) < min
    })
  )
    return false
  return filters.quirks.every((wanted) => hasQuirk(mech, wanted, quirks))
}

export function quirkValueText(value: number, quirk: QuirkOption): string {
  return `${value > 0 ? '+' : ''}${value}${quirk.percent ? '%' : ''}`
}
