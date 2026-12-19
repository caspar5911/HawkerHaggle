// Release snapshot of caspars-arcade/games/shoo/public/engine.mjs (Shoo! engine 1).
// The simulation has no browser dependencies. Input and collisions use fixed ticks.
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
export const LOOKAHEAD = 360;
export const PILOT_TICKS = 6;

export const EASY_TIME = 10;
export const FULL_DIFFICULTY_TIME = 40;
export const MIN_SPEED = 185;
export const MAX_SPEED = 300;
export const MIN_GAP_Y = 180;
export const MAX_GAP_Y = 450;
export const EASY_GAP = 205;
export const MIN_GAP = 125;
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
export const CLOSE_POINTS = 3;
export const RUSH_START = 25;
export const RUSH_INTERVAL = 30;
export const RUSH_DURATION = 5;
export const RUSH_SPEED = 1.15;
export const RUSH_FRIES = 2;

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const ramp = FULL_DIFFICULTY_TIME - EASY_TIME;
const acceleration = (MAX_SPEED - MIN_SPEED) / ramp;
export const difficulty = time => clamp((time - EASY_TIME) / ramp, 0, 1);
export const isRush = time => time >= RUSH_START && (time - RUSH_START) % RUSH_INTERVAL < RUSH_DURATION;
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

// The first three cues follow the fixed-tick arc of taps at 0, .5 and 1 s.
function openingTrail() {
  const items = [];
  let y = START_Y;
  let vy = 0;
  for (let tick = 0; tick <= 156; tick++) {
    if (tick === 60 || tick === 108 || tick === 156) {
      items.push({ x: PIGEON_X + speedAt(0) * tick * TICK, y, type: 'crumb' });
    }
    if (tick % 60 === 0) vy = FLAP_VY;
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
  const direction = index < 3 ? 0 : rng() * 2 - 1;
  const single = time >= EASY_TIME && rng() < .2;
  const change = single ? SINGLE_SHIFT_MAX :
    PAIRED_SHIFT_MIN + (PAIRED_SHIFT_MAX - PAIRED_SHIFT_MIN) * difficulty(time);
  const shift = direction * change;
  const gapSize = gapAt(time) + (single ? 24 : 0);
  // The wider single openings can use the full vertical change.
  const gapY = index < 3 ? START_Y : clamp(previous.gapY + shift,
    Math.max(MIN_GAP_Y, CEILING + gapSize / 2 + 53), Math.min(MAX_GAP_Y, FLOOR - gapSize / 2 - 22));
  const spread = difficulty(time);
  const stagger = Math.round(109 * spread + rng() * (70 - 65 * spread)) * (rng() < .5 ? -1 : 1);
  const topWidth = 60 + Math.floor(rng() * (31 - 20 * spread));
  const bottomWidth = 60 + Math.floor(rng() * (31 - 20 * spread));
  const topKind = topKinds[Math.floor(rng() * topKinds.length)];
  const bottomKind = bottomKinds[Math.floor(rng() * bottomKinds.length)];
  // Leave the approach open on big changes in elevation.
  const topOnly = single && (Math.abs(shift) > 55 ? shift < 0 : rng() < .5);
  const motionChance = crossing >= MOTION_START ? MOTION_MAX_CHANCE * difficulty(crossing) : 0;
  const topAmplitude = rng() < motionChance ? (topKind === 'fan' ? FAN_AMPLITUDE : SWAY_AMPLITUDE) * difficulty(crossing) : 0;
  const bottomAmplitude = bottomKind === 'aunty' && rng() < motionChance ? AUNTY_AMPLITUDE * difficulty(crossing) : 0;
  const phase = rng() * Math.PI * 2;
  const top = single && !topOnly ? null :
    obstacle(topKind, stagger / 2 - topWidth / 2, topWidth, gapY - gapSize / 2, true,
      topKind === 'fan' ? Math.min(topAmplitude, (gapY - gapSize / 2 - CEILING - 49) / 2) : topAmplitude, phase);
  const bottom = topOnly ? null :
    obstacle(bottomKind, -stagger / 2 - bottomWidth / 2, bottomWidth, gapY + gapSize / 2, false,
      Math.min(bottomAmplitude, (FLOOR - gapY - gapSize / 2 - 17) / 2), phase);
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
  return Object.freeze({ x, gapY, gapSize, time: crossingTime(x), top, bottom, items: Object.freeze(items.map(Object.freeze)) });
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

export function createRun(seed = 1) {
  return {
    seed: seed >>> 0, phase: 'ready', y: START_Y, vy: 0, time: 0, readyFor: 0, deadFor: 0,
    distance: 0, gateIndex: 0, streak: 1, consecutiveFries: 0, itemPoints: 0, score: 0, cause: null, flapAge: 1,
    collected: new Set(), pickups: [], rush: false, nearMisses: 0, longestStreak: 0,
    closeSeen: 0, closeAwarded: 0, closePending: 0,
  };
}

export function tap(run) {
  if (run.phase === 'dead') {
    if (run.deadFor < RESTART_DELAY) return false;
    Object.assign(run, createRun(nextSeed(run.seed)));
  }
  run.phase = 'playing';
  run.vy = FLAP_VY;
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

function checkObstacle(run, object, side, localX) {
  if (!object) return false;
  const pose = obstaclePose(object, run.time, collisionPose);
  const clearance = clearanceSquared(run.y, localX, pose);
  if (clearance <= RADIUS ** 2) {
    die(run, object.kind === 'aunty' ? 'broom' : object.kind);
    return true;
  }
  if (run.closeAwarded & side) return false;
  if (clearance <= (RADIUS + CLOSE_RANGE) ** 2) run.closeSeen |= side;
  // Wait until even full sway cannot bring the obstacle back into contact.
  if ((run.closeSeen & side) && localX > object.x + object.width + sway(object) + RADIUS + CLOSE_RANGE) {
    run.closePending |= side;
  }
  return false;
}

function die(run, cause) {
  run.phase = 'dead';
  run.cause = cause;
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
  run.time = Math.round(oldTime / TICK + 1) * TICK;
  run.distance += distanceAt(run.time) - distanceAt(oldTime);
  run.rush = isRush(run.time);
  run.flapAge += TICK;
  run.vy = Math.min(MAX_FALL, run.vy + GRAVITY * TICK);
  run.y += run.vy * TICK;
  if (run.y <= CEILING + RADIUS) {
    run.y = CEILING + RADIUS;
    run.vy = 0;
  }
  run.score = Math.floor(run.distance / 30) + run.itemPoints;
  if (run.y >= FLOOR - RADIUS) {
    run.y = FLOOR - RADIUS;
    die(run, 'floor');
    return;
  }

  const worldX = run.distance + PIGEON_X;
  let gate = gateAt(run.seed, run.gateIndex);
  if (gate.x < worldX - GATE_REACH) {
    let foundFries = false;
    for (const item of gate.items) {
      if (item.type === 'fries' && run.collected.has(item.x)) foundFries = true;
      run.collected.delete(item.x);
    }
    if (!foundFries) {
      run.consecutiveFries = 0;
      run.streak = 1;
    }
    run.closeSeen >>= 2;
    run.closeAwarded >>= 2;
    gate = gateAt(run.seed, ++run.gateIndex);
  }
  const localX = worldX - gate.x;
  if (Math.abs(localX) <= GATE_REACH &&
      (checkObstacle(run, gate.top, 1, localX) || checkObstacle(run, gate.bottom, 2, localX))) return;
  const next = gateAt(run.seed, run.gateIndex + 1);
  const nextX = worldX - next.x;
  if (Math.abs(nextX) <= GATE_REACH &&
      (checkObstacle(run, next.top, 4, nextX) || checkObstacle(run, next.bottom, 8, nextX))) return;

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

  for (const item of gate.items) {
    if (run.collected.has(item.x)) continue;
    if ((worldX - item.x) ** 2 + (run.y - item.y) ** 2 > (RADIUS + 7) ** 2) continue;
    run.collected.add(item.x);
    if (item.type === 'fries') {
      run.consecutiveFries++;
      run.longestStreak = Math.max(run.longestStreak, run.consecutiveFries);
      run.streak = Math.min(3, run.consecutiveFries);
    }
    const points = item.type === 'fries' ? 15 * run.streak * (run.rush ? RUSH_FRIES : 1) : 5;
    run.pickups.push({ ...item, points, multiplier: item.type === 'fries' ? run.streak : 1 });
    run.itemPoints += points;
    run.score += points;
  }
}

// The debug pilot plans over the visible corridor in 50 ms increments.
export function autopilot(run, gateAt = obstacleAt, leadTicks = 0) {
  if (run.phase !== 'playing') return run.phase === 'ready';
  const horizon = leadTicks ? 21 : 24;
  const beam = leadTicks ? 36 : 60;
  const tolerance = leadTicks ? .047 : .053;
  const timingWeight = leadTicks ? 9 : 13;
  const reaction = (PILOT_TICKS + (leadTicks ? leadTicks * 2 + 1 : 0)) * TICK;
  if (run.y + (run.vy + GRAVITY * reaction / 2) * reaction >= FLOOR - RADIUS) return true;
  const x = run.distance + PIGEON_X;
  const base = distanceAt(run.time);
  const gates = [];
  for (let i = run.gateIndex; i < run.gateIndex + 3; i++) {
    const gate = gateAt(run.seed, i);
    if (!gate || gate.x + Math.min(gate.top?.x ?? Infinity, gate.bottom?.x ?? Infinity) > x + LOOKAHEAD) break;
    gates.push(gate);
  }
  const bounds = [];
  let y = run.y;
  let vy = run.vy;
  for (let tick = 0; tick < leadTicks; tick++) {
    vy = Math.min(MAX_FALL, vy + GRAVITY * TICK);
    y = Math.max(CEILING + RADIUS, y + vy * TICK);
  }
  for (let tick = 1; tick <= horizon * PILOT_TICKS + leadTicks; tick++) {
    const time = run.time + tick * TICK;
    const at = x + distanceAt(time) - base;
    let top = CEILING + RADIUS;
    let bottom = FLOOR - RADIUS;
    let target = START_Y;
    for (let i = 0; i < gates.length; i++) {
      const gate = gates[i];
      if (!i) target = gate.gapY;
      else {
        const previous = gates[i - 1];
        const mix = clamp((at - previous.x - 35) / (gate.x - previous.x - 70), 0, 1);
        target += mix * (gate.gapY - previous.gapY);
      }
      for (let side = 0; side < 2; side++) {
        const object = side === 0 ? gate.top : gate.bottom;
        if (!object || Math.abs(at - gate.x) > GATE_REACH) continue;
        const pose = obstaclePose(object, time, collisionPose);
        const localX = at - gate.x - pose.x;
        for (const part of pose.parts) {
          const dx = localX - clamp(localX, part.x, part.x + part.w);
          if (Math.abs(dx) > RADIUS) continue;
          const margin = Math.sqrt(RADIUS ** 2 - dx ** 2);
          if (side === 0) top = Math.max(top, part.y + part.h + margin);
          else bottom = Math.min(bottom, part.y - margin);
        }
      }
    }
    if (top > CEILING + RADIUS && bottom < FLOOR - RADIUS) target = (top + bottom) / 2;
    bounds.push({ top, bottom, target });
  }

  // Penalize routes whose clearance depends on the exact flap tick. Moving a
  // tap changes vertical position even after the following tap resets velocity.
  let paths = [{ y, vy, cost: 0, flap: false, tapVy: 0, age: 0, carry: 0 }];
  for (let decision = 0; decision < horizon; decision++) {
    const candidates = [];
    for (const path of paths) {
      for (let flap = 0; flap <= 1; flap++) {
        let y = path.y;
        let vy = flap ? FLAP_VY : path.vy;
        let cost = path.cost + flap * 90;
        const firstFlap = decision === 0 ? !!flap : path.flap;
        const tapVy = flap ? path.vy - FLAP_VY : path.tapVy;
        let age = flap ? 0 : path.age;
        const carry = flap ? Math.max(path.carry, path.tapVy ? Math.abs(path.tapVy - GRAVITY * path.age) * tolerance : 0) : path.carry;
        for (let tick = 0; tick < PILOT_TICKS; tick++) {
          vy = Math.min(MAX_FALL, vy + GRAVITY * TICK);
          y += vy * TICK;
          if (y <= CEILING + RADIUS) {
            y = CEILING + RADIUS;
            vy = 0;
          }
          const { top, bottom, target } = bounds[leadTicks + decision * PILOT_TICKS + tick];
          age += TICK;
          const near = Math.min(y - top, bottom - y);
          const timing = Math.max(carry, tapVy ? Math.abs(tapVy - GRAVITY * age) * Math.min(age, tolerance) : 0);
          const risk = Math.max(0, 47 - near);
          const urgency = Math.max(0, timing + 8 - near);
          const floorRisk = Math.max(0, y - (FLOOR - RADIUS - 68));
          const hit = (y <= top && top > CEILING + RADIUS) || y >= bottom;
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

// 🏆 Leaderboard check: the same run again from its seed and its taps (engine ticks after the starting tap, in order).
// The browser and the arcade server both use this, so a saved score is the score the taps really reach.
export const MAX_REPLAY_TICKS = 20 * 60 * 120; // 20 minutes of flight
export const MAX_REPLAY_TAPS = 20000;

/** The score a run reaches, or null if the taps don't make sense or the run never ends. */
export function replay(seed, taps) {
  if (!Number.isInteger(seed) || seed < 0 || seed > 0xffffffff || !Array.isArray(taps) ||
      taps.length > MAX_REPLAY_TAPS) return null;
  for (let i = 0; i < taps.length; i++) {
    const t = taps[i];
    if (!Number.isInteger(t) || t < 0 || t > MAX_REPLAY_TICKS || (i > 0 && t < taps[i - 1])) return null;
  }
  const run = createRun(seed);
  tap(run);
  let ticks = 0;
  for (const t of taps) {
    while (ticks < t && run.phase === 'playing') {
      step(run);
      ticks++;
    }
    if (run.phase !== 'playing') break;
    tap(run);
  }
  while (run.phase === 'playing' && ticks < MAX_REPLAY_TICKS) {
    step(run);
    ticks++;
  }
  return run.phase === 'dead' ? run.score : null;
}
