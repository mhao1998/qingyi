import { expect, test } from 'vitest'
import { needsFacts, measure, lines } from './contentChecks'

test('flags incomplete listing copy even when platform checks are empty', () => {
  for (const s of [' ', 'SPECS: pending supplier input.', 'pending evidence review', 'TBD', '尺寸待确认']) {
    expect(needsFacts(s)).toBe(true)
  }
  expect(needsFacts('Self-Cleaning Slicker Brush for Dogs')).toBe(false)
})
test('measures saved text as code points and UTF-8 bytes', () => {
  expect(measure(' 狗🐕 ', '狗🐕 ')).toEqual({ characters: 2, bytes: 7 })
  expect(measure('a'.repeat(201), '猫'.repeat(84))).toEqual({characters: 201, bytes: 252})
  expect(lines('  A \n\n B ')).toEqual(['A','B'])
})

