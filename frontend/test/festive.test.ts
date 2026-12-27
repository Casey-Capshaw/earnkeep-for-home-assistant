// The December run of special days: Christmas, then the New Year's Eve countdown.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { specialFor } from '../src/world/festive.ts';

const on = (y: number, m: number, d: number) => specialFor(new Date(y, m - 1, d, 12), []);

test('December counts down to Christmas, then to New Year\'s Eve', () => {
  const want: [number, string, string, string][] = [
    [1, 'christmas', '24 sleeps until Christmas!', 'lead-up'],
    [23, 'christmas', '2 sleeps until Christmas!', 'lead-up'],
    [24, 'christmas', "It's Christmas Eve!", 'full'],
    [25, 'christmas', 'Merry Christmas!', 'full'],
    [26, 'new-years-eve', "5 sleeps until New Year's Eve!", 'lead-up'],
    [29, 'new-years-eve', "2 sleeps until New Year's Eve!", 'lead-up'],
    [30, 'new-years-eve', "1 sleep until New Year's Eve!", 'lead-up'],
    [31, 'new-years-eve', "Happy New Year's Eve!", 'full'],
  ];
  for (const [day, kind, banner, intensity] of want) {
    const s = on(2026, 12, day);
    assert.deepEqual([s?.kind, s?.banner, s?.intensity], [kind, banner, intensity], `December ${day}`);
  }
  assert.equal(on(2027, 1, 1)?.kind, 'new-year');
  assert.equal(on(2026, 11, 30), null);
});

test('no banner ever counts zero or negative sleeps', () => {
  for (let i = 0; i < 366; i++) {
    const s = on(2028, 1, 1 + i);
    if (s) assert.doesNotMatch(s.banner, /(^|\s)(-\d+|0) sleep/, `${i}: ${s.banner}`);
  }
});
