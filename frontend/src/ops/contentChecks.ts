export function needsFacts(text: string) {
  return !text.trim() || /\bpending\b|\btbd\b|\bto be confirmed\b|待补充|待确认|待提供|暂无资料/i.test(text)
}

export const lines = (text: string) => text.split('\n').map(s => s.trim()).filter(Boolean)

export function measure(title: string, terms: string) {
  return { characters: Array.from(title.trim()).length, bytes: new TextEncoder().encode(terms.trim()).length }
}

