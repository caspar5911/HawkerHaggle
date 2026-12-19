// Release snapshot of caspars-arcade/games/shoo/public/engine.mjs (Shoo! engine 6).
// The simulation has no browser dependencies. Input and collisions use fixed ticks.
export const ENGINE_VERSION = 6;
export const WIDTH = 360;
export const HEIGHT = 640;
export const CEILING = 40;
export const FLOOR = 600;
export const PIGEON_X = 110;
export const START_Y = 300;
export const RADIUS = 13;
export const TICK = 1 / 120;
export const GRAVITY = 1850;
export const FLAP_VY = -500;
export const MAX_FALL = 700;
export const RESTART_DELAY = .35;
export const PAIRED_SHIFT_MIN = 50;
export const PAIRED_SHIFT_MAX = 115;
export const SINGLE_SHIFT_MAX = 120;
export const LARGE_SHIFT = 60;
export const EDGE_CLEARANCE = 80;
export const LOOKAHEAD = WIDTH - PIGEON_X;
export const PILOT_TICKS = 6;

export const EASY_TIME = 10;
export const FULL_DIFFICULTY_TIME = 40;
export const MIN_SPEED = 185;
export const MAX_SPEED = 275;
export const MIN_GAP_Y = 180;
export const MAX_GAP_Y = 450;
export const EASY_GAP = 205;
export const MIN_GAP = 155;
export const EASY_SPACING = 250;
export const MIN_SPACING = 190;
export const GATE_REACH = 140;
export const MOTION_START = 20;
export const MOTION_RAMP = 1;
export const MOTION_MAX_CHANCE = .8;
export const SWAY_AMPLITUDE = 12;
export const FAN_AMPLITUDE = 14;
export const AUNTY_AMPLITUDE = 18;
export const MOTION_PERIOD = 1.6;
export const CLOSE_RANGE = 10;
export const CLOSE_POINTS = 8;
export const RUSH_START = 25;
export const RUSH_INTERVAL = 30;
export const RUSH_DURATION = 5;
export const RUSH_SPEED = 1.15;
export const RUSH_FRIES = 2;

export const HEIST_GRAB_HALF_WIDTH = 22; // (half the width of the snatch column over the food)
export const HEIST_GRAB_BONUS = 40; // (how far above the table top a swoop still snatches the food: about 1.5 pigeons)
const PICKUP_GRAB_BONUS = 7;
const SHIELD_START = 15;
const SHIELD_MIN_SPACING = 30;
const SHIELD_SPACING_VARIATION = 8;
const SHIELD_BONUS = 25;
const SHIELD_TICKS = Math.round(1 / TICK);
export const PRESENT_RADIUS = 5;
export const FOOD_POINTS = Object.freeze({ wing: 35, satay: 45, noodles: 70 });

// Slipper chase tuning. Times are in seconds, and the arrays are indexed by Wanted heat.
export const SLIPPER_FLIGHT = 1.1;
export const SLIPPER_WINDUP = .6;
export const SLIPPER_HEAD_START = .8;
export const SLIPPER_INTERVALS = Object.freeze([0, 1.8, 1.8, 1.4]);
export const SLIPPER_COUNTS = Object.freeze([0, 2, 3, 4]);
export const SLIPPER_CHIRP_TIME = .4;
export const WANTED_TIME = 4; // Minimum Wanted duration.
export const SLIPPER_RADIUS = 9;
export const SLIPPER_GRAVITY = 1100;
export const SLIPPER_ORIGIN_X = -85;
export const SLIPPER_ORIGIN_Y = FLOOR - 14;
export const SLIPPER_AIM_MIN = CEILING + 45;
export const SLIPPER_AIM_MAX = FLOOR - 40;

export const hitRadius = run => RADIUS + .6 * run.weight;
const FOOD_PICKUP_CLEARANCE = 2 * hitRadius({ weight: 5 }) + HEIST_GRAB_BONUS + PICKUP_GRAB_BONUS;
const SHIELD_REACH = hitRadius({ weight: 5 }) + PICKUP_GRAB_BONUS;
const gravity = run => GRAVITY * (1 + .05 * run.weight);
const flapVelocity = run => FLAP_VY * (1 - .03 * run.weight);
const foodMultiplier = run => 1 + .25 * run.weight;
export const nextHeistMultiplier = run => Math.min(3, run.heat + 1);
export function heistPoints(run, type) {
  return Math.round(FOOD_POINTS[type] * nextHeistMultiplier(run) * foodMultiplier(run));
}

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const ramp = FULL_DIFFICULTY_TIME - EASY_TIME;
const acceleration = (MAX_SPEED - MIN_SPEED) / ramp;
export const difficulty = time => clamp((time - EASY_TIME) / ramp, 0, 1);
export const isRush = time => time >= RUSH_START && (time - RUSH_START) % RUSH_INTERVAL < RUSH_DURATION;
export const RUSH_WARNING = 3;
export function rushCountdown(time) {
  const until = time < RUSH_START ? RUSH_START - time :
    RUSH_INTERVAL - (time - RUSH_START) % RUSH_INTERVAL;
  return until <= RUSH_WARNING ? Math.ceil(until) : 0;
}

export const rushRemaining = time => isRush(time)
  ? RUSH_DURATION - (time - RUSH_START) % RUSH_INTERVAL : 0;

const baseSpeed = time => MIN_SPEED + (MAX_SPEED - MIN_SPEED) * difficulty(time);
export const speedAt = time => baseSpeed(time) * (isRush(time) ? RUSH_SPEED : 1);
export const gapAt = time => EASY_GAP - (EASY_GAP - MIN_GAP) * difficulty(time);
export const spacingAt = time => EASY_SPACING - (EASY_SPACING - MIN_SPACING) * difficulty(time);

function baseDistance(time) {
  const rampTime = clamp(time - EASY_TIME, 0, ramp);
  return MIN_SPEED * time + acceleration * rampTime ** 2 / 2 +
    (MAX_SPEED - MIN_SPEED) * Math.max(0, time - FULL_DIFFICULTY_TIME);
}

export function distanceAt(time) {
  const rushTime = Math.max(0, time - RUSH_START);
  const cycles = Math.floor(rushTime / RUSH_INTERVAL);
  const first = baseDistance(RUSH_START + Math.min(RUSH_DURATION, rushTime)) - baseDistance(RUSH_START);
  const later = cycles === 0 ? 0 :
    MAX_SPEED * ((cycles - 1) * RUSH_DURATION + Math.min(RUSH_DURATION, rushTime % RUSH_INTERVAL));
  return baseDistance(time) + (RUSH_SPEED - 1) * (first + later);
}

function mulberry32(state) {
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let bits = Math.imul(state ^ (state >>> 15), state | 1);
    bits ^= bits + Math.imul(bits ^ (bits >>> 7), bits | 61);
    return ((bits ^ (bits >>> 14)) >>> 0) / 4294967296;
  };
}

function mix(seed, index) {
  let hash = seed ^ Math.imul(index + 1, 0x9e3779b1);
  hash = Math.imul(hash ^ (hash >>> 16), 0x85ebca6b);
  hash = Math.imul(hash ^ (hash >>> 13), 0xc2b2ae35);
  return (hash ^ (hash >>> 16)) >>> 0;
}

export function nextSeed(seed) {
  return (Math.imul(seed, 1664525) + 1013904223) >>> 0;
}

// Invert the integrated scroll speed to get the time at a gate's centre.
function crossingTime(x) {
  const distance = x - PIGEON_X;
  let low = distance / (MAX_SPEED * RUSH_SPEED);
  let high = distance / MIN_SPEED;
  while (high - low > 1e-7) {
    const mid = (low + high) / 2;
    if (distanceAt(mid) < distance) low = mid;
    else high = mid;
  }
  return (low + high) / 2;
}

// The first three cues follow the fixed-tick arc of taps at 0, 65 and 130 ticks.
function openingTrail() {
  const items = [];
  let y = START_Y;
  let vy = 0;
  for (let tick = 0; tick <= 156; tick++) {
    if (tick === 60 || tick === 108 || tick === 156) {
      items.push({ x: PIGEON_X + speedAt(0) * tick * TICK, y, type: 'crumb' });
    }
    if (tick % 65 === 0) vy = FLAP_VY;
    vy += GRAVITY * TICK;
    y += vy * TICK;
  }
  return items;
}

const topKinds = ['fan', 'lamp', 'sign'];
const bottomKinds = ['table', 'tray', 'aunty'];
const cache = new Map();
const rect = (x, y, w, h) => Object.freeze({ x, y, w, h });

export function obstacle(kind, x, width, edge, top, amplitude = 0, phase = 0) {
  let parts;
  if (top) {
    const depth = kind === 'fan' ? 49 : kind === 'lamp' ? 29 : 41;
    const mount = kind === 'sign' ? 8 : width / 2 - 3;
    parts = [rect(mount, CEILING, 6, edge - depth - CEILING),
      rect(0, edge - depth, width, depth)];
    if (kind === 'sign') parts.push(rect(width - 14, CEILING, 6, edge - depth - CEILING));
  } else if (kind === 'aunty') {
    const unit = Math.min(1, (FLOOR - edge) / 108);
    const bodyX = Math.round(width * .38);
    const bodyW = width - bodyX;
    parts = [
      rect(bodyX + 4, edge + 4 * unit, bodyW - 9, 30 * unit),
      rect(bodyX, edge + 34 * unit, bodyW, 39 * unit),
      rect(0, edge, bodyX * .6, 15 * unit),
      rect(bodyX * .6, edge + 7 * unit, bodyX * .4 + 4, 7 * unit),
      rect(bodyX + 4, edge + 73 * unit, bodyW - 8, 35 * unit),
    ];
    const stool = FLOOR - edge - 108 * unit;
    if (stool > 0) parts.push(rect(bodyX, edge + 108 * unit, bodyW, stool));
  } else if (kind === 'table') {
    const base = Math.min(10, (FLOOR - edge - 17) / 2);
    parts = [rect(0, edge, width, 17),
      rect(width / 2 - 6, edge + 17, 12, FLOOR - edge - 17 - base),
      rect(width * .22, FLOOR - base, width * .56, base)];
  } else {
    parts = [rect(0, edge, width, FLOOR - edge)];
  }
  return Object.freeze({ kind, x, width, edge, amplitude, phase, parts: Object.freeze(parts) });
}

function motionWave(object, time) {
  return Math.sin(time * 2 * Math.PI / MOTION_PERIOD + object.phase);
}

export function obstacleX(object, time) {
  return object.amplitude && (object.kind === 'lamp' || object.kind === 'sign')
    ? object.x + object.amplitude * motionWave(object, time) * clamp((time - MOTION_START) / MOTION_RAMP, 0, 1)
    : object.x;
}

export function obstacleEdge(object, time) {
  if (!object.amplitude || (object.kind !== 'fan' && object.kind !== 'aunty')) return object.edge;
  // Each moving edge travels away from the nominal corridor, preserving its minimum width.
  const offset = object.amplitude * (1 + motionWave(object, time)) *
    clamp((time - MOTION_START) / MOTION_RAMP, 0, 1);
  return object.edge + (object.kind === 'fan' ? -offset : offset);
}

export function createPose() {
  return { parts: [], storage: Array.from({ length: 6 }, () => ({ x: 0, y: 0, w: 0, h: 0 })) };
}

export function obstaclePose(object, time, pose) {
  if (!object.amplitude) return object;
  pose.x = obstacleX(object, time);
  pose.kind = object.kind;
  pose.width = object.width;
  const dy = obstacleEdge(object, time) - object.edge;
  const verticalScale = dy && object.kind === 'aunty' ? 1 - dy / (FLOOR - object.edge) : 1;
  pose.parts.length = object.parts.length;
  for (let i = 0; i < object.parts.length; i++) {
    const source = object.parts[i];
    const part = pose.parts[i] = pose.storage[i];
    part.x = source.x;
    part.w = source.w;
    part.y = dy && object.kind === 'aunty' ? FLOOR + (source.y - FLOOR) * verticalScale :
      source.y + (i === 0 ? 0 : dy);
    part.h = dy && object.kind === 'fan' && i === 0 ? source.h + dy : source.h * verticalScale;
  }
  return pose;
}

function sway(object) {
  return object?.kind === 'lamp' || object?.kind === 'sign' ? object.amplitude : 0;
}

const PATTERN_GAP = 198;
const PATTERN_STEP = 34;
const PATTERN_TOP = Math.max(MIN_GAP_Y, CEILING + PATTERN_GAP / 2 + 53);
const PATTERN_BOTTOM = Math.min(MAX_GAP_Y, FLOOR - PATTERN_GAP / 2 - 22);
const patterns = ['fan alley', 'broom brigade', 'lamp staircase'];

function gatePattern(seed, index, time, previous) {
  if (time < 15) return null;
  if (previous?.pattern && previous.pattern !== 'breather') {
    if (previous.patternStep + 1 < previous.patternLength) {
      return { pattern: previous.pattern, patternStep: previous.patternStep + 1, patternLength: previous.patternLength };
    }
    return { pattern: 'breather', patternStep: 0, patternLength: 1 };
  }
  // Pick one entry slot per block, leaving ordinary gates between set pieces.
  const rng = mulberry32(mix(seed, Math.floor(index / 11)));
  if (index % 11 !== Math.floor(rng() * 5)) return null;
  const pattern = patterns[Math.floor(rng() * patterns.length)];
  const limit = PAIRED_SHIFT_MIN + (PAIRED_SHIFT_MAX - PAIRED_SHIFT_MIN) * difficulty(time);
  const min = Math.max(PATTERN_TOP, previous.gapY - limit);
  const max = Math.min(PATTERN_BOTTOM, previous.gapY + limit);
  const start = clamp(previous.gapY, 245, 365) - (pattern === 'broom brigade' ? PATTERN_STEP : 0);
  const descent = pattern === 'lamp staircase' ? 2 * PATTERN_STEP : pattern === 'broom brigade' ? PATTERN_STEP : 0;
  const lowestStart = Math.min(max, PATTERN_BOTTOM - descent);
  if (min > lowestStart) return null;
  return { pattern, patternStep: 0, startY: clamp(start, min, lowestStart), patternLength: pattern === 'broom brigade' && rng() < .5 ? 2 : 3 };
}

function makeGate(seed, index, previous) {
  const rng = mulberry32(mix(seed, index));
  let x = previous ? previous.x + EASY_SPACING : PIGEON_X + 320;
  if (previous) {
    // Spacing depends on the crossing it determines. Three corrections converge below a tick.
    for (let pass = 0; pass < 3; pass++) x = previous.x + spacingAt(crossingTime(x));
  }
  // Size the opening for the earliest possible contact, including sway.
  const time = crossingTime(x - GATE_REACH);
  const crossing = crossingTime(x);
  const piece = gatePattern(seed, index, time, previous);
  const pattern = piece?.pattern;
  const patternStep = piece?.patternStep;
  const direction = index < 3 ? 0 : rng() * 2 - 1;
  const single = time >= EASY_TIME && rng() < .2 && !piece;
  const change = single ? SINGLE_SHIFT_MAX :
    PAIRED_SHIFT_MIN + (PAIRED_SHIFT_MAX - PAIRED_SHIFT_MIN) * difficulty(time);
  const shift = !piece ? direction * change : pattern === 'broom brigade' ? (patternStep % 2 ? PATTERN_STEP : -PATTERN_STEP) :
    pattern === 'lamp staircase' && patternStep > 0 ? PATTERN_STEP : 0;
  const gapSize = piece ? (pattern === 'breather' ? 220 : PATTERN_GAP) : gapAt(time) + (single ? 24 : 0);
  // The wider single openings can use the full vertical change.
  let gapY = index < 3 ? START_Y + mix(seed, index + 1000) % 49 - 24 : piece?.startY ?? clamp(previous.gapY + shift,
    Math.max(MIN_GAP_Y, CEILING + gapSize / 2 + 53), Math.min(MAX_GAP_Y, FLOOR - gapSize / 2 - 22));
  if (pattern === 'breather') {
    const limit = PAIRED_SHIFT_MIN + (PAIRED_SHIFT_MAX - PAIRED_SHIFT_MIN) * difficulty(time);
    gapY = clamp(gapY, previous.gapY - limit, previous.gapY + limit);
  }
  const spread = difficulty(time);
  const rolledStagger = Math.round(109 * spread + rng() * (70 - 65 * spread)) * (rng() < .5 ? -1 : 1);
  const stagger = piece ? 0 : rolledStagger;
  const topWidth = 60 + Math.floor(rng() * (31 - 20 * spread));
  const bottomWidth = 60 + Math.floor(rng() * (31 - 20 * spread));
  const rolledTop = topKinds[Math.floor(rng() * topKinds.length)];
  const topKind = pattern === 'fan alley' ? 'fan' : pattern === 'lamp staircase' ? 'lamp' :
    pattern === 'breather' ? 'sign' : rolledTop;
  const rolledBottom = bottomKinds[Math.floor(rng() * bottomKinds.length)];
  const demoDish = index === 2 || index === 3;
  const bottomKind = demoDish ? 'table' : pattern === 'broom brigade' ? 'aunty' : piece ? 'tray' : rolledBottom;
  // Leave the approach open on big changes in elevation.
  const topOnly = single && (Math.abs(shift) > 55 ? shift < 0 : rng() < .5);
  const motionChance = !piece && crossing >= MOTION_START ? MOTION_MAX_CHANCE * difficulty(crossing) : 0;
  const topAmplitude = rng() < motionChance ? (topKind === 'fan' ? FAN_AMPLITUDE : SWAY_AMPLITUDE) * difficulty(crossing) : 0;
  const bottomAmplitude = bottomKind === 'aunty' && rng() < motionChance ? AUNTY_AMPLITUDE * difficulty(crossing) : 0;
  const phase = rng() * Math.PI * 2;
  // Give quicker flaps room above the cue path at the first gate.
  const topEdge = index === 0 ? Math.min(gapY - gapSize / 2, START_Y - 92) : gapY - gapSize / 2;
  const top = single && !topOnly ? null :
    obstacle(topKind, stagger / 2 - topWidth / 2, topWidth, topEdge, true,
      topKind === 'fan' ? Math.min(topAmplitude, (topEdge - CEILING - 49) / 2) : topAmplitude, phase);
  const bottom = topOnly ? null :
    obstacle(bottomKind, -stagger / 2 - bottomWidth / 2, bottomWidth, demoDish ? 480 : gapY + gapSize / 2, false,
      Math.min(bottomAmplitude, (FLOOR - gapY - gapSize / 2 - 17) / 2), phase);
  if (pattern === 'breather') x += 45;
  const actualShift = previous ? Math.abs(gapY - previous.gapY) : 0;
  if (previous) {
    const right = Math.max(previous.top ? previous.top.x + previous.top.width + sway(previous.top) : -Infinity,
      previous.bottom ? previous.bottom.x + previous.bottom.width : -Infinity);
    const left = Math.min(top ? top.x - sway(top) : Infinity, bottom?.x ?? Infinity);
    // Give the biggest climbs and drops additional time at late-game speed.
    const clearance = (actualShift > LARGE_SHIFT ? EDGE_CLEARANCE + actualShift * 1.05 :
      (65 + actualShift * .9) * spread) *
      (isRush(crossing) || isRush(crossingTime(x - 120)) ? RUSH_SPEED : 1);
    x = Math.max(x, previous.x + right + clearance - left);
  }
  const items = index === 0 ? openingTrail() : [];
  if (index < 3) {
    for (let n = 0; n < 5; n++) {
      items.push({ x: x + (n - 2) * 30, y: gapY - 36 * Math.sin(n * Math.PI / 4), type: 'crumb' });
    }
  } else {
    items.push({ x: x - 27, y: gapY - 13, type: 'crumb' },
      { x: x + 6, y: gapY - 23, type: 'crumb' });
    const edge = top && (!bottom || rng() < .5) ? -1 : 1;
    items.push({ x: x + 38, y: gapY + edge * (gapSize / 2 - 23), type: 'fries' });
  }
  if (isRush(crossingTime(x))) {
    items.push({ x: x - 12, y: gapY, type: 'fries' });
  }
  let uncle = null;
  if (bottom && (bottom.kind === 'table' || bottom.kind === 'tray')) {
    const firstGrab = crossingTime(x + bottom.x + bottom.width / 2 - RADIUS - 3 - HEIST_GRAB_BONUS);
    if (demoDish || (!piece && firstGrab >= EASY_TIME && rng() < (bottom.kind === 'table' ? .78 : .38))) {
      const roll = index === 2 ? 0 : index === 3 ? .75 : rng();
      const type = firstGrab >= MOTION_START && roll > .88 ? 'noodles' : roll > .53 ? 'satay' : 'wing';
      const food = { x: x + bottom.x + bottom.width / 2, y: bottom.edge, type, key: `heist-${index}` };
      for (const item of items) {
        if (item.type === 'fries' && Math.hypot(item.x - food.x, item.y - food.y) <= FOOD_PICKUP_CLEARANCE) {
          item.y = gapY;
        }
      }
      items.push(food);
    }
    if (bottom.kind === 'table' && (demoDish || rng() < .55)) {
      uncle = Object.freeze({ x: x + bottom.x + bottom.width + 21, y: FLOOR - 61 });
    }
  }
  const arrival = crossingTime(x);
  let nextShieldTime = previous?.nextShieldTime ?? SHIELD_START + 4 * mulberry32(mix(seed, -1))();
  // Even the heaviest pigeon cannot reach the pickup before its scheduled time.
  if (x - PIGEON_X - SHIELD_REACH >= distanceAt(nextShieldTime)) {
    // Use the nominal corridor. Moving edges open it further, and the buffer leaves
    // room for the heaviest pigeon. Keep out of a dish's taller grab column.
    const clearance = SHIELD_REACH + 8;
    const dish = items.some(item => FOOD_POINTS[item.type]);
    const lower = !dish && bottom && (!top || items.some(item => item.type === 'fries' && item.y < gapY));
    const y = lower ? gapY + gapSize / 2 - clearance : gapY - gapSize / 2 + clearance;
    items.push({ x, y, type: 'shield', key: `shield-${index}` });
    nextShieldTime = arrival + SHIELD_MIN_SPACING + SHIELD_SPACING_VARIATION * rng();
  }
  return Object.freeze({ x, gapY, gapSize, time: arrival, nextShieldTime, pattern, patternStep,
    patternLength: piece?.patternLength, top, bottom, uncle, items: Object.freeze(items.map(Object.freeze)) });
}

export function obstacleAt(seed, index) {
  seed >>>= 0;
  let gates = cache.get(seed);
  if (!gates) {
    if (cache.size >= 16) cache.delete(cache.keys().next().value);
    gates = [];
    cache.set(seed, gates);
  }
  for (let i = gates.length; i <= index; i++) gates.push(makeGate(seed, i, gates[i - 1]));
  return gates[index];
}

export function nextDishWithin(run, seconds, gateAt = obstacleAt) {
  for (let index = run.gateIndex; index < run.gateIndex + 3; index++) {
    const gate = gateAt(run.seed, index);
    if (!gate) break;
    for (const item of gate.items) {
      if (!Object.hasOwn(FOOD_POINTS, item.type) || run.collected.has(item.key ?? item.x)) continue;
      const arrival = item.x === gate.x && gate.time !== undefined ? gate.time : crossingTime(item.x);
      if (arrival >= run.time && arrival <= run.time + seconds) return true;
    }
  }
  return false;
}

export function createRun(seed = 1) {
  return {
    seed: seed >>> 0, phase: 'ready', y: START_Y, vy: 0, time: 0, readyFor: 0, deadFor: 0,
    distance: 0, gateIndex: 0, streak: 1, consecutiveFries: 0, itemPoints: 0, score: 0, cause: null, flapAge: 1,
    collected: new Set(), pickups: [], crumbChain: 0, nextCrumbOrder: 0, rush: false, nearMisses: 0, longestStreak: 0,
    closeSeen: 0, closeAwarded: 0, closePending: 0,
    shield: 0, shieldSaves: 0, shieldUntilTick: 0,
    weight: 0, heists: 0, presents: 0, presentsLanded: 0, escapePending: false, wanted: 0, heat: 0,
    wantedUntilTick: 0, wantedDuration: 0, nextThrow: null, throwsLeft: 0,
    slippers: [], blobs: [], thrower: null, throws: 0,
  };
}

export function tap(run) {
  if (run.phase === 'dead') {
    if (run.deadFor < RESTART_DELAY) return false;
    Object.assign(run, createRun(nextSeed(run.seed)));
  }
  run.phase = 'playing';
  run.vy = flapVelocity(run);
  run.flapAge = 0;
  return true;
}

const collisionPose = createPose();

function clearanceSquared(y, x, object) {
  let closest = Infinity;
  const localX = x - object.x;
  for (const part of object.parts) {
    const dx = localX - clamp(localX, part.x, part.x + part.w);
    const dy = y - clamp(y, part.y, part.y + part.h);
    closest = Math.min(closest, dx * dx + dy * dy);
  }
  return closest;
}

function checkObstacle(run, object, side, localX, radius, tick) {
  if (!object) return false;
  const pose = obstaclePose(object, run.time, collisionPose);
  const clearance = clearanceSquared(run.y, localX, pose);
  if (clearance <= radius ** 2) {
    run.closeSeen &= ~side;
    return fatalHit(run, object.kind === 'aunty' ? 'broom' : object.kind, tick);
  }
  if (tick < run.shieldUntilTick || (run.closeAwarded & side)) return false;
  if (clearance <= (radius + CLOSE_RANGE) ** 2) run.closeSeen |= side;
  // Wait until even full sway cannot bring the obstacle back into contact.
  if ((run.closeSeen & side) && localX > object.x + object.width + sway(object) + radius + CLOSE_RANGE) {
    run.closePending |= side;
  }
  return false;
}

function fatalHit(run, cause, tick) {
  if (tick < run.shieldUntilTick) return false;
  if (run.shield) {
    run.shield = 0;
    run.shieldSaves++;
    run.shieldUntilTick = tick + SHIELD_TICKS;
    // Knock the pigeon away from what it hit: down from a hanging lamp, fan or sign, up from anything else.
    run.vy = cause === 'lamp' || cause === 'fan' || cause === 'sign' ? -.4 * flapVelocity(run) : .8 * flapVelocity(run);
    run.pickups.push({ type: 'shieldSaved', x: run.distance + PIGEON_X, y: run.y });
    if (cause === 'floor') run.y -= hitRadius(run);
    return false;
  }
  run.phase = 'dead';
  run.cause = cause;
  return true;
}

export function drop(run) {
  if (run.phase !== 'playing' || run.weight < 1) return false;
  const points = Math.round(40 * foodMultiplier(run));
  run.weight -= 1;
  run.presents++;
  run.blobs.push({ x: run.distance + PIGEON_X, y: run.y + hitRadius(run), vx: speedAt(run.time) * .35, vy: 0, points });
  return true;
}

function removeAt(list, index) {
  for (let i = index + 1; i < list.length; i++) list[i - 1] = list[i];
  list.length--;
}

function advanceSlippers(run, worldX) {
  if (run.nextThrow !== null && run.time + TICK / 2 >= run.nextThrow - SLIPPER_WINDUP &&
      run.thrower?.release !== run.nextThrow) {
    const x = worldX + distanceAt(run.nextThrow) - distanceAt(run.time) + SLIPPER_ORIGIN_X;
    run.thrower = { x, release: run.nextThrow };
  }
  if (run.nextThrow !== null && run.time + TICK / 2 >= run.nextThrow) {
    const x = run.thrower.x;
    const y = SLIPPER_ORIGIN_Y;
    const futureX = worldX + distanceAt(run.time + SLIPPER_FLIGHT) - distanceAt(run.time);
    const futureY = clamp(run.y, SLIPPER_AIM_MIN, SLIPPER_AIM_MAX);
    run.slippers.push({
      x, y, born: run.time, arrives: run.time + SLIPPER_FLIGHT, number: run.throws + 1,
      vx: (futureX - x) / SLIPPER_FLIGHT,
      vy: (futureY - y) / SLIPPER_FLIGHT - SLIPPER_GRAVITY * (SLIPPER_FLIGHT + TICK) / 2,
    });
    run.throwsLeft--;
    run.nextThrow = run.throwsLeft > 0 ? run.time + SLIPPER_INTERVALS[run.heat] : null;
    run.throws++;
  }
  for (let i = run.slippers.length - 1; i >= 0; i--) {
    const shoe = run.slippers[i];
    if (shoe.born < run.time) {
      shoe.vy += SLIPPER_GRAVITY * TICK;
      shoe.x += shoe.vx * TICK;
      shoe.y += shoe.vy * TICK;
    }
  }
}

function checkSlippers(run, radius, tick) {
  if (tick < run.shieldUntilTick) return false;
  for (let i = 0; i < run.slippers.length; i++) {
    const shoe = run.slippers[i];
    // Resolve the hit at the marked crossing height so the descending arc leaves room to dodge.
    if (Math.abs(shoe.arrives - run.time) < TICK / 2 && Math.abs(shoe.y - run.y) <= radius + SLIPPER_RADIUS) {
      if (fatalHit(run, 'slipper', tick)) return true;
      removeAt(run.slippers, i);
      break;
    }
  }
  return false;
}

function award(run, event) {
  run.itemPoints += event.points;
  run.score += event.points;
  run.pickups.push(event);
}

function presentHitsUncle(x, y, uncle) {
  return ((x - uncle.x) / (13 + PRESENT_RADIUS)) ** 2 +
    ((y - uncle.y) / (15 + PRESENT_RADIUS)) ** 2 <= 1;
}

export function canPrankUncle(run, uncle) {
  if (run.weight < 1) return false;
  const x = run.distance + PIGEON_X;
  const y = run.y + RADIUS + .6 * (run.weight - 1);
  const vx = speedAt(run.time) * .35;
  if (uncle.x < x - 18 || uncle.x > x + vx + 18) return false;
  for (let tick = 1; ; tick++) {
    const at = y + GRAVITY * TICK ** 2 * tick * (tick + 1) / 2;
    if (presentHitsUncle(x + vx * tick * TICK, at, uncle)) return true;
    if (at >= FLOOR - PRESENT_RADIUS) return false;
  }
}

function advancePresents(run) {
  for (let i = run.blobs.length - 1; i >= 0; i--) {
    const blob = run.blobs[i];
    blob.vy += GRAVITY * TICK;
    blob.y += blob.vy * TICK;
    blob.x += blob.vx * TICK;
    for (let j = run.slippers.length - 1; j >= 0; j--) {
      const shoe = run.slippers[j];
      if (shoe.y >= FLOOR ||
          (blob.x - shoe.x) ** 2 + (blob.y - shoe.y) ** 2 > (PRESENT_RADIUS + SLIPPER_RADIUS) ** 2) continue;
      award(run, { type: 'splatBlock', x: blob.x, y: blob.y, points: 20 });
      removeAt(run.slippers, j);
      removeAt(run.blobs, i);
      break;
    }
  }
}

function updatePresents(run, gateAt) {
  for (let i = run.blobs.length - 1; i >= 0; i--) {
    const blob = run.blobs[i];
    let target;
    let targetX;
    for (let j = Math.max(0, run.gateIndex - 2); j <= run.gateIndex + 1; j++) {
      const gate = gateAt(run.seed, j);
      if (Math.abs(blob.x - gate.x) > GATE_REACH) continue;
      const uncle = gate.uncle;
      if (uncle && presentHitsUncle(blob.x, blob.y, uncle)) {
        target = 'uncle';
        targetX = uncle.x;
        break;
      }
      if (gate.bottom?.kind === 'aunty') {
        const pose = obstaclePose(gate.bottom, run.time, collisionPose);
        const head = pose.parts[0];
        const x = blob.x - gate.x - pose.x;
        const dx = x - clamp(x, head.x, head.x + head.w);
        const dy = blob.y - clamp(blob.y, head.y, head.y + head.h);
        if (dx * dx + dy * dy <= PRESENT_RADIUS ** 2) {
          target = 'aunty';
          targetX = gate.x;
          break;
        }
      }
    }
    if (target || blob.y >= FLOOR - PRESENT_RADIUS) {
      if (target) run.presentsLanded++;
      award(run, { type: 'splat', x: blob.x, y: Math.min(blob.y, FLOOR), target, targetX, points: target ? blob.points : 0 });
      removeAt(run.blobs, i);
    }
  }
}

function allCrumbsCollected(run, items) {
  for (const item of items) {
    if (item.type === 'crumb' && !run.collected.has(item.key ?? item.x)) return false;
  }
  return true;
}

function collect(run, items, worldX, radius, tick, heistsOnly = false) {
  let crumbOrder = -1;
  for (const item of items) {
    if (item.type === 'crumb') crumbOrder++;
    const base = FOOD_POINTS[item.type];
    const key = item.key ?? item.x;
    if ((heistsOnly && !base) || run.collected.has(key)) continue;
    if (base) {
      // Table food: a tall, narrow column above the plate. A swoop down onto it steals it with room to spare,
      // flying past nearby (or low over the table's edge) does not.
      const above = item.y - run.y;
      if (Math.abs(worldX - item.x) > HEIST_GRAB_HALF_WIDTH || above < 0 || above > radius + HEIST_GRAB_BONUS) continue;
    } else if ((worldX - item.x) ** 2 + (run.y - item.y) ** 2 > (radius + PICKUP_GRAB_BONUS) ** 2) {
      continue;
    }
    run.collected.add(key);
    if (base) {
      award(run, { ...item, type: 'heist', radius, points: heistPoints(run, item.type) });
      run.heat = nextHeistMultiplier(run);
      if (run.thrower?.release > run.time + TICK / 2) run.thrower = null;
      run.nextThrow = run.time + SLIPPER_HEAD_START;
      run.throwsLeft = SLIPPER_COUNTS[run.heat];
      // Extend Wanted through the final crossing when needed. Escape still waits for any shoes to land.
      const duration = SLIPPER_HEAD_START + (run.throwsLeft - 1) * SLIPPER_INTERVALS[run.heat] + SLIPPER_FLIGHT;
      const wantedTicks = Math.round(Math.max(WANTED_TIME, duration) / TICK);
      run.wanted = run.wantedDuration = wantedTicks * TICK;
      run.wantedUntilTick = tick + wantedTicks;
      run.heists++;
      run.weight = Math.min(5, run.weight + 1);
    } else if (item.type === 'shield') {
      run.pickups.push(item);
      if (run.shield) award(run, { ...item, type: 'shieldBonus', points: SHIELD_BONUS });
      run.shield = 1;
    } else if (item.type === 'fries') {
      run.consecutiveFries++;
      run.longestStreak = Math.max(run.longestStreak, run.consecutiveFries);
      run.streak = Math.min(3, run.consecutiveFries);
      const points = Math.round(15 * run.streak * (run.rush ? RUSH_FRIES : 1) * foodMultiplier(run));
      award(run, { ...item, points, multiplier: run.streak });
      run.weight = Math.min(5, run.weight + .5);
    } else {
      run.crumbChain = (crumbOrder === run.nextCrumbOrder ? run.crumbChain : 0) + 1;
      run.nextCrumbOrder = crumbOrder + 1;
      award(run, { ...item, points: 5, multiplier: 1, crumbChain: run.crumbChain });
      if (allCrumbsCollected(run, items)) {
        run.pickups.push({ type: 'crumbJingle' });
      }
    }
  }
}

export function step(run, gateAt = obstacleAt) {
  run.pickups.length = 0;
  if (run.phase === 'ready') {
    run.readyFor += TICK;
    return;
  }
  if (run.phase === 'dead') {
    run.deadFor += TICK;
    return;
  }

  const oldTime = run.time;
  const tick = Math.round(oldTime / TICK + 1);
  run.time = tick * TICK;
  run.distance += distanceAt(run.time) - distanceAt(oldTime);
  const wasRush = run.rush;
  const previousHeat = run.heat;
  run.wanted = Math.max(0, run.wantedUntilTick - tick) * TICK;
  if (run.wanted === 0) run.heat = 0;
  run.rush = isRush(run.time);
  run.flapAge += TICK;
  const radius = hitRadius(run);
  run.vy = Math.min(MAX_FALL, run.vy + gravity(run) * TICK);
  run.y += run.vy * TICK;
  if (run.y <= CEILING + radius) {
    run.y = CEILING + radius;
    run.vy = 0;
  }
  run.score = Math.floor(run.distance / 30) + run.itemPoints;
  if (run.y >= FLOOR - radius) {
    run.y = FLOOR - radius;
    if (fatalHit(run, 'floor', tick)) return;
    run.vy = Math.min(0, run.vy);
  }

  const worldX = run.distance + PIGEON_X;
  advanceSlippers(run, worldX);
  if (run.blobs.length) advancePresents(run);
  if (checkSlippers(run, radius, tick)) return;
  let gate = gateAt(run.seed, run.gateIndex);
  if (gate.x < worldX - GATE_REACH) {
    let foundFries = false;
    let crumbCount = 0;
    for (const item of gate.items) {
      if (item.type === 'fries' && run.collected.has(item.x)) foundFries = true;
      if (item.type === 'crumb') crumbCount++;
      run.collected.delete(item.key ?? item.x);
    }
    if (run.nextCrumbOrder !== crumbCount) run.crumbChain = 0;
    run.nextCrumbOrder = 0;
    if (!foundFries) {
      if (run.consecutiveFries > 1) run.pickups.push({ type: 'streakBroken', x: worldX, y: run.y });
      run.consecutiveFries = 0;
      run.streak = 1;
    }
    run.closeSeen >>= 2;
    run.closeAwarded >>= 2;
    gate = gateAt(run.seed, ++run.gateIndex);
  }
  const localX = worldX - gate.x;
  if (Math.abs(localX) <= GATE_REACH &&
      (checkObstacle(run, gate.top, 1, localX, radius, tick) || checkObstacle(run, gate.bottom, 2, localX, radius, tick))) return;
  const next = gateAt(run.seed, run.gateIndex + 1);
  const nextX = worldX - next.x;
  if (Math.abs(nextX) <= GATE_REACH &&
      (checkObstacle(run, next.top, 4, nextX, radius, tick) || checkObstacle(run, next.bottom, 8, nextX, radius, tick))) return;

  if (run.closePending) {
    for (let side = 1; side <= 8; side *= 2) {
      if (!(run.closePending & side)) continue;
      run.closeAwarded |= side;
      run.nearMisses++;
      run.itemPoints += CLOSE_POINTS;
      run.score += CLOSE_POINTS;
      run.pickups.push({ type: 'close', x: worldX, y: run.y, points: CLOSE_POINTS });
    }
    run.closePending = 0;
  }

  for (let i = run.slippers.length - 1; i >= 0; i--) {
    const shoe = run.slippers[i];
    if (shoe.x - worldX > radius + SLIPPER_RADIUS) shoe.dodged = true;
    if (shoe.y < FLOOR) continue;
    if (shoe.dodged) {
      award(run, { type: 'trickShot', x: shoe.x, y: FLOOR - 16,
        target: (shoe.number - 1) % 3, points: shoe.number % 3 === 0 ? 5 : 0 });
    }
    removeAt(run.slippers, i);
  }
  if (previousHeat && !run.heat) {
    award(run, { type: 'escapeBonus', x: worldX, y: run.y, points: 15 * previousHeat });
    run.escapePending = true;
  }
  if (wasRush && !run.rush) {
    award(run, { type: 'rushSurvived', x: worldX, y: run.y, points: 25 });
  }
  collect(run, gate.items, worldX, radius, tick);
  if (Math.abs(nextX) <= GATE_REACH) collect(run, next.items, worldX, radius, tick, true);
  if (run.escapePending && !run.wanted && !run.slippers.length) {
    run.pickups.push({ type: 'escape', x: worldX, y: run.y });
    run.escapePending = false;
  }
  if (run.blobs.length) updatePresents(run, gateAt);
}

// The debug pilot plans over the visible corridor in 50 ms increments and avoids heists by default.
export function autopilot(run, gateAt = obstacleAt, leadTicks = 0, { avoidFood = true } = {}) {
  if (run.phase !== 'playing') return run.phase === 'ready';
  const radius = hitRadius(run);
  const g = gravity(run);
  const flapVy = flapVelocity(run);
  const horizon = leadTicks ? 21 : 24;
  const beam = leadTicks ? 36 : 60;
  const tolerance = leadTicks ? .047 : .053;
  const timingWeight = leadTicks ? 9 : 13;
  const reaction = (PILOT_TICKS + (leadTicks ? leadTicks * 2 + 1 : 0)) * TICK;
  if (run.y + (run.vy + g * reaction / 2) * reaction >= FLOOR - radius) return true;
  const x = run.distance + PIGEON_X;
  const base = distanceAt(run.time);
  const slippers = run.slippers.filter(shoe => Math.abs(shoe.x - x) <= LOOKAHEAD);
  const gates = [];
  const food = [];
  for (let i = run.gateIndex; i < run.gateIndex + 3; i++) {
    const gate = gateAt(run.seed, i);
    if (!gate) break;
    if (avoidFood) {
      for (const item of gate.items) {
        if (FOOD_POINTS[item.type] && item.x - HEIST_GRAB_HALF_WIDTH <= x + LOOKAHEAD &&
            item.x + HEIST_GRAB_HALF_WIDTH >= x && !run.collected.has(item.key ?? item.x)) food.push(item);
      }
    }
    const visible = object => {
      if (!object) return null;
      const left = gate.x + obstacleX(object, run.time);
      return left <= x + LOOKAHEAD && left + object.width >= x - PIGEON_X ? object : null;
    };
    const top = visible(gate.top);
    const bottom = visible(gate.bottom);
    if (!top && !bottom) continue;
    const topEdge = top ? obstacleEdge(top, run.time) : obstacleEdge(bottom, run.time) - gapAt(run.time);
    const bottomEdge = bottom ? obstacleEdge(bottom, run.time) : topEdge + gapAt(run.time);
    const gapY = (topEdge + bottomEdge) / 2;
    const left = gate.x + Math.min(top ? obstacleX(top, run.time) : Infinity,
      bottom ? obstacleX(bottom, run.time) : Infinity);
    const right = gate.x + Math.max(top ? obstacleX(top, run.time) + top.width : -Infinity,
      bottom ? obstacleX(bottom, run.time) + bottom.width : -Infinity);
    gates.push({ x: gate.x, top, bottom, gapY, left, right });
  }
  const bounds = [];
  let y = run.y;
  let vy = run.vy;
  for (let tick = 0; tick < leadTicks; tick++) {
    vy = Math.min(MAX_FALL, vy + g * TICK);
    y = Math.max(CEILING + radius, y + vy * TICK);
  }
  for (let tick = 1; tick <= horizon * PILOT_TICKS + leadTicks; tick++) {
    const time = run.time + tick * TICK;
    const at = x + distanceAt(time) - base;
    let top = CEILING + radius;
    let bottom = FLOOR - radius;
    let target = START_Y;
    for (let i = 0; i < gates.length; i++) {
      const gate = gates[i];
      if (!i) target = gate.gapY;
      else {
        const previous = gates[i - 1];
        const transitionStart = Math.min(previous.right, gate.left - 90);
        const mix = clamp((at - transitionStart) / (gate.left - transitionStart), 0, 1);
        target += mix * (gate.gapY - previous.gapY);
      }
      for (let side = 0; side < 2; side++) {
        const object = side === 0 ? gate.top : gate.bottom;
        if (!object || Math.abs(at - gate.x) > GATE_REACH) continue;
        const pose = obstaclePose(object, time, collisionPose);
        const localX = at - gate.x - pose.x;
        for (const part of pose.parts) {
          const dx = localX - clamp(localX, part.x, part.x + part.w);
          if (Math.abs(dx) > radius) continue;
          const margin = Math.sqrt(radius ** 2 - dx ** 2);
          if (side === 0) top = Math.max(top, part.y + part.h + margin);
          else bottom = Math.min(bottom, part.y - margin);
        }
      }
    }
    if (top > CEILING + radius && bottom < FLOOR - radius) target = (top + bottom) / 2;
    for (const item of food) {
      if (Math.abs(at - item.x) <= HEIST_GRAB_HALF_WIDTH) bottom = Math.min(bottom, item.y - radius - HEIST_GRAB_BONUS);
    }
    let slipperY = Infinity;
    let slipperMargin = 0;
    const dt = tick * TICK;
    const slipperBuffer = 24;
    for (const shoe of slippers) {
      const dx = shoe.x + shoe.vx * dt - at;
      const reach = radius + SLIPPER_RADIUS + slipperBuffer;
      if (Math.abs(dx) >= reach) continue;
      const y = shoe.y + (shoe.vy + SLIPPER_GRAVITY * (dt + TICK) / 2) * dt;
      if (y >= FLOOR) continue;
      const margin = Math.sqrt(reach ** 2 - dx ** 2) - slipperBuffer;
      if (margin <= slipperMargin && slipperY !== Infinity) continue;
      slipperY = y;
      slipperMargin = margin;
    }
    bounds.push({ top, bottom, target, slipperY, slipperMargin });
  }

  // Penalize routes whose clearance depends on the exact flap tick. Moving a
  // tap changes vertical position even after the following tap resets velocity.
  let paths = [{ y, vy, cost: 0, flap: false, tapVy: 0, age: 0, carry: 0 }];
  for (let decision = 0; decision < horizon; decision++) {
    const candidates = [];
    for (const path of paths) {
      for (let flap = 0; flap <= 1; flap++) {
        let y = path.y;
        let vy = flap ? flapVy : path.vy;
        let cost = path.cost + flap * 90;
        const firstFlap = decision === 0 ? !!flap : path.flap;
        const tapVy = flap ? path.vy - flapVy : path.tapVy;
        let age = flap ? 0 : path.age;
        const carry = flap ? Math.max(path.carry, path.tapVy ? Math.abs(path.tapVy - g * path.age) * tolerance : 0) : path.carry;
        for (let tick = 0; tick < PILOT_TICKS; tick++) {
          vy = Math.min(MAX_FALL, vy + g * TICK);
          y += vy * TICK;
          if (y <= CEILING + radius) {
            y = CEILING + radius;
            vy = 0;
          }
          const { top, bottom, target, slipperY, slipperMargin } = bounds[leadTicks + decision * PILOT_TICKS + tick];
          age += TICK;
          const slipperClearance = Math.abs(y - slipperY) - slipperMargin;
          const near = Math.min(y - top, bottom - y, slipperClearance);
          const timing = Math.max(carry, tapVy ? Math.abs(tapVy - g * age) * Math.min(age, tolerance) : 0);
          const risk = Math.max(0, 47 - near);
          const urgency = Math.max(0, timing + 8 - near);
          const floorRisk = Math.max(0, y - (FLOOR - radius - 68));
          const hit = (y <= top && top > CEILING + radius) || y >= bottom || slipperClearance <= 0;
          cost += ((y - target) ** 2 * .008 + risk ** 2 + timingWeight * urgency ** 2 + 5 * floorRisk ** 2 +
            (hit ? 200000 : 0)) / (1 + decision * .12);
        }
        candidates.push({ y, vy, tapVy, age, carry, cost, flap: firstFlap });
      }
    }
    candidates.sort((a, b) => a.cost - b.cost);
    paths = [];
    for (const candidate of candidates) {
      if (paths.some(path => Math.abs(path.y - candidate.y) < 5 && Math.abs(path.vy - candidate.vy) < 30)) continue;
      paths.push(candidate);
      if (paths.length === beam) break;
    }
  }
  return paths[0].flap;
}

// Leaderboard replay uses the seed and input ticks after the implicit starting tap.
export const MAX_REPLAY_TICKS = 20 * 60 * 120; // 20 minutes of flight
export const MAX_REPLAY_TAPS = 20000;

function validTicks(actions) {
  if (!Array.isArray(actions) || actions.length > MAX_REPLAY_TAPS) return false;
  for (let i = 0; i < actions.length; i++) {
    const tick = actions[i];
    if (!Number.isInteger(tick) || tick < 0 || tick > MAX_REPLAY_TICKS || (i > 0 && tick < actions[i - 1])) return false;
  }
  return true;
}

// Both the leaderboard replay and the daily ghost use this input order.
export function createReplay(seed, taps, drops = []) {
  if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff || !validTicks(taps) || !validTicks(drops)) return null;
  const run = createRun(seed);
  tap(run);
  return { run, taps, drops, tick: 0, nextTap: 0, nextDrop: 0 };
}

export function stepReplay(replay) {
  const { run, tick, taps, drops } = replay;
  if (run.phase !== 'playing' || tick >= MAX_REPLAY_TICKS) return false;
  while (taps[replay.nextTap] === tick) {
    tap(run);
    replay.nextTap++;
  }
  while (drops[replay.nextDrop] === tick) {
    drop(run);
    replay.nextDrop++;
  }
  step(run);
  replay.tick++;
  return true;
}

/** The score a run reaches, or null if the input is invalid or the run never ends. */
export function replay(seed, taps, drops = []) {
  const flight = createReplay(seed, taps, drops);
  if (!flight) return null;
  while (stepReplay(flight)) { /* Run until death or the replay limit. */ }
  return flight.run.phase === 'dead' ? flight.run.score : null;
}
