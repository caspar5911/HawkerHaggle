import { readFileSync } from 'node:fs';
import { replay } from './engine.mjs';

const { seed, taps, drops } = JSON.parse(readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(replay(seed, taps, drops)));
