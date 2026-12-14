const KEY = 'st_recent_papers'

export interface RecentPaper {
  id: number
  title: string
}

export function getRecentPapers(): RecentPaper[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]')
    if (!Array.isArray(raw)) return []
    return raw
      .filter(
        (item): item is RecentPaper =>
          item && typeof item.id === 'number' && typeof item.title === 'string',
      )
      .slice(0, 10)
  } catch {
    return []
  }
}

export function pushRecentPaper(paper: RecentPaper): void {
  const list = getRecentPapers().filter((item) => item.id !== paper.id)
  list.unshift(paper)
  localStorage.setItem(KEY, JSON.stringify(list.slice(0, 10)))
}
