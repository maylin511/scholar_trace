const KEY = 'st_compare'

type Slot = number | null

/** 对比槽位：[A, B]，未选择为 null。兼容旧的数字数组存储格式。 */
export function getCompareSlots(): [Slot, Slot] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]')
    if (Array.isArray(raw)) {
      const slots: [Slot, Slot] = [null, null]
      for (let i = 0; i < 2; i += 1) {
        if (typeof raw[i] === 'number') slots[i] = raw[i]
      }
      return slots
    }
  } catch {
    /* ignore */
  }
  return [null, null]
}

function saveSlots(slots: [Slot, Slot]) {
  localStorage.setItem(KEY, JSON.stringify(slots))
}

export function getCompareIds(): number[] {
  return getCompareSlots().filter((id): id is number => typeof id === 'number')
}

/** 在对比页直接指定槽位（A=0 / B=1）。 */
export function setCompareSlot(slot: 0 | 1, id: number): [Slot, Slot] {
  const slots = getCompareSlots()
  if (slots[1 - slot] === id) slots[1 - slot] = null
  slots[slot] = id
  saveSlots(slots)
  return slots
}

/** 详情页「加入对比」：先填空槽位，都满了则丢弃最早的（A←B←新）。 */
export function addCompareId(id: number): number[] {
  const slots = getCompareSlots()
  if (slots.includes(id)) return getCompareIds()
  if (!slots[0]) slots[0] = id
  else if (!slots[1]) slots[1] = id
  else {
    slots[0] = slots[1]
    slots[1] = id
  }
  saveSlots(slots)
  return getCompareIds()
}

export function removeCompareId(id: number): number[] {
  const slots = getCompareSlots()
  if (slots[0] === id) slots[0] = null
  if (slots[1] === id) slots[1] = null
  saveSlots(slots)
  return getCompareIds()
}

export function clearCompare(): void {
  saveSlots([null, null])
}
