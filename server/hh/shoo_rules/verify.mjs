import { readFileSync } from 'node:fs';
import { createReplay, stepReplay } from './engine.mjs';

const { seed, taps, drops } = JSON.parse(readFileSync(0, 'utf8'));
const flight = createReplay(seed, taps, drops);
if (flight) {
  while (stepReplay(flight)) { /* Run until death or the replay limit. */ }
}
process.stdout.write(JSON.stringify(flight?.run.phase === 'dead'
  ? { score: flight.run.score, ticks: flight.tick }
  : null));
