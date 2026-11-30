// Hawker Rush (v6): run a hawker stall. Customers sit at the counter and order; you build each dish yourself, step by
// step: a cup, then kopi, then condensed milk; a plate, then toast from the toaster (it burns!), kaya and butter...
// then serve it to the customer. Some dishes are built first and then cooked whole: a curry puff (pastry, potato,
// curry) goes into the wok to fry; roti prata goes on the griddle, and must be flipped halfway.
// Quick service earns tips; serving in a row builds a combo, and every 5th serve in a row starts Fever time (double
// tips for a few seconds). Now and then someone special comes: a food critic (serve them quickly for a glowing review,
// or lose a little if they storm off), a big group (three dishes, a big tip), or one of the regulars, who always
// order their favourite.
// A shift comes in waves (a quiet open, the lunch rush, a breather, the dinner rush). A free seat never sits empty for
// long: the next customer due soon walks straight in, so quick players get busier, and can close early for a bonus.
// Deterministic: a seed and the list of actions replay exactly (for checked leaderboards).

export const RULES = 17; // the rules version: the leaderboard server (ENGINE) and every phone in a co-op stall must agree
export const TICK = 1 / 30;
export const SEATS = 4;
export const QUEUE_MAX = 5;
export const DAYS = 15;
export const SHIFT = 120; // seconds in a story or daily shift
export const SPEED_CUSTOMERS = 15; // a speed run: serve them all, as fast as you can
export const MAX_PLAYERS = 4; // co-op: friends sharing one stall
// the waves of a shift: [from second, busyness] (busyness: customers per second, relative)
export const WAVES = [[0, .9, 'open'], [20, 1.9, 'lunch'], [55, .7, 'breather'], [70, 1.6, 'dinner'], [SHIFT - 20, 0, 'closing']];
export const WALK_IN = 15; // a free seat (and nobody queuing): the next customer due within this many seconds sits down
export const FEVER_EVERY = 5; // every 5th customer served in a row starts Fever time…
export const FEVER_TIME = 8; // …for this many seconds: tips are doubled (a customer storming off ends it)
export const CRITIC_FINE = 5; // a food critic who storms off writes a bad review: this much off the takings
// the regulars: the same faces come back, day after day, for their favourite
// (`fav`: at the mixed Daily Rush; `favs`: what they always order at each stall)
export const REGULARS = [
  { id: 'huat', name: 'Uncle Huat', who: 'uncle', fav: 'kopi',
    favs: { kopitiam: 'kopi', drinks: 'sugarcane', prata: 'teh', chickenrice: 'rice', banmian: 'banmian', ckt: 'ckt',
      nasilemak: 'nasiLemak', laksa: 'laksa', dimsum: 'chineseTea', claypot: 'bkt', western: 'fishChips', dessert: 'tauHuay',
      caifan: 'cfCurryKangkong' } },
  { id: 'meiling', name: 'Mei Ling', who: 'student', fav: 'teh',
    favs: { kopitiam: 'teh', drinks: 'bubbleTea', prata: 'cheesePrata', chickenrice: 'soup', banmian: 'malaMild', ckt: 'cktEgg',
      nasilemak: 'nlEgg', laksa: 'laksaFishcake', dimsum: 'harGow', claypot: 'claypotRice', western: 'chickenChop', dessert: 'bubur',
      caifan: 'cfTomatoCabbage' } },
  { id: 'lily', name: 'Little Lily', who: 'kid', fav: 'toast',
    favs: { kopitiam: 'toast', drinks: 'iceKachang', prata: 'rotiTissue', chickenrice: 'satay', banmian: 'eggMian', ckt: 'whiteCake',
      nasilemak: 'nlWing', laksa: 'meeSiam', dimsum: 'custardPau', claypot: 'chrysTea', western: 'friesKetchup', dessert: 'chocWafer',
      caifan: 'cfBeehoonWing' } },
  { id: 'siti', name: 'Kak Siti', who: 'auntie', fav: 'curryPuff',
    favs: { kopitiam: 'eggs', drinks: 'bandung', prata: 'curryPuff', chickenrice: 'satayKetupat', banmian: 'ikanBilisMian', ckt: 'blackCake',
      nasilemak: 'nlOtah', laksa: 'lontong', dimsum: 'siewMai', claypot: 'saltfishRice', western: 'fishSlaw', dessert: 'orhNee',
      caifan: 'cfPorridgeEgg' } },
  { id: 'rajan', name: 'Mr Rajan', who: 'office', fav: 'prata',
    favs: { kopitiam: 'kopiO', drinks: 'limeJuice', prata: 'prata', chickenrice: 'riceChilli', banmian: 'dryMian', ckt: 'cktCockles',
      nasilemak: 'nlSet', laksa: 'meeSiamEgg', dimsum: 'charSiewPau', claypot: 'claypotSausage', western: 'pepperChop', dessert: 'chengTng',
      caifan: 'cfBoxCharSiew' } },
  { id: 'boon', name: 'Boon the builder', who: 'worker', fav: 'rice',
    favs: { kopitiam: 'tehPeng', drinks: 'caneLime', prata: 'murtabak', chickenrice: 'roastRice', banmian: 'malaHot', ckt: 'cktSpecial',
      nasilemak: 'nlRendang', laksa: 'laksaCockles', dimsum: 'taiPau', claypot: 'bktGarlic', western: 'mixedGrill', dessert: 'durianWafer',
      caifan: 'cfBigPlate' } },
];
/** A regular's favourite at a stall (or at the mixed Daily Rush). */
export const favOf = (regular, stall) => (stall ? regular.favs[stall] : regular.fav);
export const EARLY_BONUS = .15; // closing early: up to this much per second left on the clock (all served)

// ---------------------------------------------------------------------------------------------------- the kitchen
// bases: what a dish is built in
export const BASES = { cup: { name: 'Cup' }, plate: { name: 'Plate' }, bowl: { name: 'Bowl' }, pastry: { name: 'Pastry' }, dough: { name: 'Dough' },
  glass: { name: 'Glass' }, icebowl: { name: 'Ice bowl' }, kwayteow: { name: 'Kway teow' }, carrotcake: { name: 'Carrot cake' },
  leaf: { name: 'Banana leaf' }, basket: { name: 'Steamer basket' }, claypot: { name: 'Claypot' }, hotplate: { name: 'Hot plate' },
  dbowl: { name: 'Dessert bowl' }, wafer: { name: 'Wafer' },
  // (cai fan: the rice, porridge or bee hoon is the base; the dishes are scooped on top)
  cfRice: { name: 'White rice' }, cfBox: { name: 'Ta pao box' }, cfPorridge: { name: 'Porridge' }, cfBeehoon: { name: 'Fried bee hoon' } };

// ingredients: what goes into which base (cooked ones come from a cooking station)
export const INGREDIENTS = {
  kopi: { name: 'Kopi', base: 'cup' },
  teh: { name: 'Teh', base: 'cup' },
  milk: { name: 'Condensed milk', base: 'cup' },
  ice: { name: 'Ice', base: 'cup' },
  toast: { name: 'Toast', base: 'plate', cooked: 'toaster' },
  kaya: { name: 'Kaya', base: 'plate' },
  butter: { name: 'Butter', base: 'plate' },
  eggs: { name: 'Soft-boiled eggs', base: 'bowl', cooked: 'pot' },
  soy: { name: 'Soy sauce', base: 'bowl' },
  rice: { name: 'Rice', base: 'plate' },
  chicken: { name: 'Chicken', base: 'plate' },
  cucumber: { name: 'Cucumber', base: 'plate' },
  chilli: { name: 'Chilli', base: 'plate' },
  satay: { name: 'Satay', base: 'plate', cooked: 'grill' },
  peanut: { name: 'Peanut sauce', base: 'plate' },
  potato: { name: 'Potato', base: 'pastry' },
  curry: { name: 'Curry', base: 'pastry' },
  egg: { name: 'Egg', base: 'dough' },
  // (the stalls: an ingredient belongs to one kind of base, so a few have a twin for another base, e.g. sugar)
  evap: { name: 'Evaporated milk', base: 'cup' },
  sugar: { name: 'Sugar', base: 'plate' },
  pepper: { name: 'Pepper', base: 'bowl' },
  onion: { name: 'Onion', base: 'dough' },
  mutton: { name: 'Mutton', base: 'dough' },
  cheese: { name: 'Cheese', base: 'dough' },
  sugarD: { name: 'Sugar', base: 'dough' },
  sardine: { name: 'Sardine', base: 'pastry' },
  sambal: { name: 'Sambal', base: 'pastry' },
  roast: { name: 'Roast chicken', base: 'plate', cooked: 'roaster' },
  ketupat: { name: 'Ketupat', base: 'plate' },
  ginger: { name: 'Ginger sauce', base: 'plate' },
  broth: { name: 'Soup', base: 'bowl' },
  scallion: { name: 'Spring onion', base: 'bowl' },
  tofu: { name: 'Tofu', base: 'bowl' },
  noodles: { name: 'Noodles', base: 'bowl', cooked: 'noodlepot' },
  anchovy: { name: 'Ikan bilis', base: 'bowl' },
  spinach: { name: 'Spinach', base: 'bowl' },
  mince: { name: 'Minced pork', base: 'bowl' },
  blackSauce: { name: 'Black sauce', base: 'bowl' },
  mushroom: { name: 'Mushroom', base: 'bowl' },
  mala: { name: 'Mala', base: 'bowl' },
  driedChilli: { name: 'Dried chilli', base: 'bowl' },
  fish: { name: 'Fish slices', base: 'bowl' },
  peppercorn: { name: 'Sichuan pepper', base: 'bowl' },
  cubes: { name: 'Ice', base: 'glass' },
  lime: { name: 'Lime', base: 'glass' },
  syrup: { name: 'Syrup', base: 'glass' },
  rose: { name: 'Rose syrup', base: 'glass' },
  freshMilk: { name: 'Milk', base: 'glass' },
  milkTea: { name: 'Milk tea', base: 'glass' },
  brownSugar: { name: 'Brown sugar', base: 'glass' },
  cane: { name: 'Sugarcane juice', base: 'glass', cooked: 'juicer' },
  pearls: { name: 'Pearls', base: 'glass', cooked: 'pearlpot' },
  shaved: { name: 'Shaved ice', base: 'icebowl', cooked: 'shaver' },
  colourSyrup: { name: 'Rainbow syrup', base: 'icebowl' },
  corn: { name: 'Sweet corn', base: 'icebowl' },
  beans: { name: 'Red beans', base: 'icebowl' },
  jelly: { name: 'Green jelly', base: 'icebowl' },
  coconut: { name: 'Coconut milk', base: 'icebowl' },
  gula: { name: 'Gula melaka', base: 'icebowl' },
  sweetMilk: { name: 'Condensed milk', base: 'icebowl' },
  darkSauce: { name: 'Dark sauce', base: 'kwayteow' },
  eggK: { name: 'Egg', base: 'kwayteow' },
  sprouts: { name: 'Bean sprouts', base: 'kwayteow' },
  cockles: { name: 'Cockles', base: 'kwayteow' },
  sausage: { name: 'Lap cheong', base: 'kwayteow' },
  prawn: { name: 'Prawns', base: 'kwayteow' },
  eggC: { name: 'Egg', base: 'carrotcake' },
  radish: { name: 'Chai poh', base: 'carrotcake' },
  sweetSauce: { name: 'Sweet sauce', base: 'carrotcake' },
  chilliC: { name: 'Chilli', base: 'carrotcake' },
  // nasi lemak
  lemak: { name: 'Coconut rice', base: 'leaf' },
  sambalL: { name: 'Sambal', base: 'leaf' },
  nuts: { name: 'Ikan bilis & peanuts', base: 'leaf' },
  cucumberL: { name: 'Cucumber', base: 'leaf' },
  otah: { name: 'Otah', base: 'leaf' },
  rendang: { name: 'Beef rendang', base: 'leaf' },
  kangkong: { name: 'Sambal kangkong', base: 'leaf' },
  friedEgg: { name: 'Fried egg', base: 'leaf', cooked: 'eggpan' },
  wing: { name: 'Chicken wing', base: 'leaf', cooked: 'wingfryer' },
  // laksa and mee siam (in the bowl)
  beehoon: { name: 'Bee hoon', base: 'bowl', cooked: 'dipper' },
  laksaGravy: { name: 'Laksa gravy', base: 'bowl' },
  siamGravy: { name: 'Mee siam gravy', base: 'bowl' },
  laksaLeaf: { name: 'Laksa leaf', base: 'bowl' },
  calamansi: { name: 'Lime', base: 'bowl' },
  fishcake: { name: 'Fishcake', base: 'bowl' },
  taupok: { name: 'Tau pok', base: 'bowl' },
  cockleL: { name: 'Cockles', base: 'bowl' },
  prawnL: { name: 'Prawns', base: 'bowl' },
  taukwa: { name: 'Tau kwa', base: 'bowl' },
  lontong: { name: 'Lontong', base: 'bowl' },
  lodeh: { name: 'Lodeh curry', base: 'bowl' },
  // dim sum (in the steamer basket) and Chinese tea
  bun: { name: 'Bun dough', base: 'basket' },
  charsiew: { name: 'Char siew', base: 'basket' },
  skin: { name: 'Siew mai skin', base: 'basket' },
  pork: { name: 'Pork', base: 'basket' },
  prawnS: { name: 'Prawn', base: 'basket' },
  crystal: { name: 'Crystal skin', base: 'basket' },
  lotus: { name: 'Lotus paste', base: 'basket' },
  custard: { name: 'Custard', base: 'basket' },
  roe: { name: 'Fish roe', base: 'basket' },
  ribs: { name: 'Spare ribs', base: 'basket' },
  blackBean: { name: 'Black bean', base: 'basket' },
  eggS: { name: 'Egg', base: 'basket' },
  puer: { name: 'Pu-erh tea', base: 'cup' },
  chrys: { name: 'Chrysanthemum', base: 'cup' },
  // claypot rice and bak kut teh
  riceC: { name: 'Rice', base: 'claypot' },
  chickenC: { name: 'Chicken', base: 'claypot' },
  lapcheongC: { name: 'Lap cheong', base: 'claypot' },
  saltfish: { name: 'Salted fish', base: 'claypot' },
  darkSoyC: { name: 'Dark soy', base: 'claypot' },
  ribsB: { name: 'Pork ribs', base: 'claypot' },
  bktSoup: { name: 'Peppery soup', base: 'claypot' },
  garlicB: { name: 'Garlic', base: 'claypot' },
  shiitake: { name: 'Mushrooms', base: 'claypot' },
  youtiao: { name: 'You tiao', base: 'claypot' },
  // western food (on the hot plate)
  chop: { name: 'Chicken chop', base: 'hotplate', cooked: 'chopgrill' },
  fries: { name: 'Fries', base: 'hotplate', cooked: 'fryer' },
  fishW: { name: 'Fish', base: 'hotplate', cooked: 'fishfryer' },
  coleslaw: { name: 'Coleslaw', base: 'hotplate' },
  bakedBeans: { name: 'Baked beans', base: 'hotplate' },
  pepperSauce: { name: 'Black pepper sauce', base: 'hotplate' },
  mushroomSauce: { name: 'Mushroom sauce', base: 'hotplate' },
  tartar: { name: 'Tartar sauce', base: 'hotplate' },
  garlicBread: { name: 'Garlic bread', base: 'hotplate' },
  hotdog: { name: 'Sausage', base: 'hotplate' },
  ketchup: { name: 'Ketchup', base: 'hotplate' },
  // desserts (warm bowls, and ice cream in a wafer)
  beancurd: { name: 'Tau huay', base: 'dbowl', cooked: 'soypail' },
  yam: { name: 'Yam paste', base: 'dbowl', cooked: 'yamsteamer' },
  syrupD: { name: 'Syrup', base: 'dbowl' },
  gingko: { name: 'Gingko nuts', base: 'dbowl' },
  coconutD: { name: 'Coconut milk', base: 'dbowl' },
  sweetPotato: { name: 'Sweet potato', base: 'dbowl' },
  sago: { name: 'Sago', base: 'dbowl' },
  longan: { name: 'Longan', base: 'dbowl' },
  barley: { name: 'Barley', base: 'dbowl' },
  blackRice: { name: 'Black glutinous rice', base: 'dbowl' },
  chocIC: { name: 'Chocolate ice cream', base: 'wafer' },
  durianIC: { name: 'Durian ice cream', base: 'wafer' },
  cornIC: { name: 'Sweet corn ice cream', base: 'wafer' },
  // cai fan (economy rice): nothing to cook, just scoop what's asked for, onto rice, a ta pao box, porridge or bee hoon
  // (`bases`: the other bases it also goes on)
  ...Object.fromEntries([
    ['cfPork', 'Sweet & sour pork'], ['cfCurryChk', 'Curry chicken'], ['cfBelly', 'Braised pork belly'], ['cfWing', 'Chicken wing'],
    ['cfFish', 'Steamed fish'], ['cfLuncheon', 'Luncheon meat'], ['cfSambalFish', 'Sambal fish'], ['cfCharSiew', 'Char siew'],
    ['cfTomatoEgg', 'Tomato egg'], ['cfSteamEgg', 'Steamed egg'], ['cfBraisedEgg', 'Braised egg'], ['cfTofu', 'Fried tofu'],
    ['cfCabbage', 'Cabbage'], ['cfKangkong', 'Kangkong'], ['cfBeans', 'Long beans'], ['cfBrinjal', 'Brinjal'],
    ['cfCurry', 'Curry gravy'], ['cfBraise', 'Braised sauce'],
  ].map(([id, name]) => [id, { name, base: 'cfRice', bases: ['cfBox', 'cfPorridge', 'cfBeehoon'] }])),
};
/** Whether an ingredient goes on this base (its own, or one of its others). */
export const fits = (ingredient, base) => INGREDIENTS[ingredient].base === base || (INGREDIENTS[ingredient].bases?.includes(base) ?? false);

// cooking stations (it all burns if left ready too long). Most cook one ingredient (bread on the charcoal grill...);
// the wok and the griddle cook a whole dish you built first. The griddle's prata must be flipped halfway.
export const STATIONS = {
  toaster: { name: 'Toast grill', makes: 'toast', cook: 3.2, burn: 5, slots: 2 },
  pot: { name: 'Egg pot', makes: 'eggs', cook: 3.6, burn: 6, slots: 2 },
  grill: { name: 'Satay grill', makes: 'satay', cook: 4, burn: 4.5, slots: 2 },
  wok: { name: 'Wok', dishes: true, cook: 4, burn: 5, slots: 2 },
  griddle: { name: 'Prata griddle', dishes: true, flip: true, cook: 4, burn: 3.5, slots: 2 },
  // (the stalls' own: `spoils` is what happens when it's left too long, if it isn't burning)
  roaster: { name: 'Roast oven', makes: 'roast', cook: 4, burn: 5, slots: 2 },
  noodlepot: { name: 'Noodle pot', makes: 'noodles', cook: 3.4, burn: 5.5, slots: 2, spoils: 'soggy' },
  juicer: { name: 'Cane press', makes: 'cane', cook: 3, burn: 6, slots: 2, spoils: 'spilt' },
  pearlpot: { name: 'Pearl pot', makes: 'pearls', cook: 4, burn: 6, slots: 2, spoils: 'mushy' },
  shaver: { name: 'Ice shaver', makes: 'shaved', cook: 2.6, burn: 5, slots: 2, spoils: 'melted' },
  bigwok: { name: 'Big wok', dishes: true, flip: true, toss: true, cook: 4, burn: 3.5, slots: 2 },
  pan: { name: 'Flat pan', dishes: true, cook: 4, burn: 4.5, slots: 2 },
  eggpan: { name: 'Egg pan', makes: 'friedEgg', cook: 2.6, burn: 5, slots: 2 },
  wingfryer: { name: 'Wing fryer', makes: 'wing', cook: 3.6, burn: 5, slots: 2 },
  dipper: { name: 'Noodle basket', makes: 'beehoon', cook: 3, burn: 5.5, slots: 2, spoils: 'soggy' },
  steamer: { name: 'Steamer', dishes: true, cook: 4.4, burn: 5.5, slots: 3, spoils: 'soggy' },
  charcoal: { name: 'Charcoal stove', dishes: true, cook: 5.5, burn: 5, slots: 3 },
  chopgrill: { name: 'Chop grill', makes: 'chop', cook: 3.6, burn: 4.5, slots: 2 },
  fryer: { name: 'Fryer', makes: 'fries', cook: 2.6, burn: 5.5, slots: 3 },
  fishfryer: { name: 'Fish fryer', makes: 'fishW', cook: 3.4, burn: 5, slots: 2 },
  soypail: { name: 'Tau huay pail', makes: 'beancurd', cook: 2.4, burn: 6, slots: 2, spoils: 'cold' },
  yamsteamer: { name: 'Yam steamer', makes: 'yam', cook: 3.6, burn: 5.5, slots: 2 },
};

// dishes: a base and exactly these ingredients (in any order); `cook`: then cooked whole at that station;
// `day` it joins the menu
export const DISHES = {
  kopi: { name: 'Kopi', base: 'cup', has: ['kopi', 'milk'], price: 2, day: 1 },
  kopiO: { name: 'Kopi-O', base: 'cup', has: ['kopi'], price: 1.5, day: 2 },
  toast: { name: 'Kaya toast', base: 'plate', has: ['toast', 'kaya', 'butter'], price: 3, day: 2 },
  curryPuff: { name: 'Curry puff', base: 'pastry', has: ['potato', 'curry'], cook: 'wok', price: 3.5, day: 3 },
  eggs: { name: 'Soft-boiled eggs', base: 'bowl', has: ['eggs', 'soy'], price: 2, day: 4 },
  teh: { name: 'Teh', base: 'cup', has: ['teh', 'milk'], price: 2, day: 4 },
  kopiPeng: { name: 'Kopi peng', base: 'cup', has: ['kopi', 'milk', 'ice'], price: 2.5, day: 5 },
  prata: { name: 'Roti prata', base: 'dough', has: [], cook: 'griddle', price: 2.5, day: 6 },
  rice: { name: 'Chicken rice', base: 'plate', has: ['rice', 'chicken', 'cucumber'], price: 5, day: 7 },
  satay: { name: 'Satay', base: 'plate', has: ['satay', 'peanut'], price: 5, day: 8 },
  riceChilli: { name: 'Chicken rice + chilli', base: 'plate', has: ['rice', 'chicken', 'cucumber', 'chilli'], price: 5.5, day: 9 },
  tehPeng: { name: 'Teh peng', base: 'cup', has: ['teh', 'milk', 'ice'], price: 2.5, day: 10 },
  rotiTelur: { name: 'Roti telur', base: 'dough', has: ['egg'], cook: 'griddle', price: 3.5, day: 11 },
  // (the stalls' own dishes: no `day`, so they are never in the mixed Daily Rush and Speed Run)
  kopiC: { name: 'Kopi-C', base: 'cup', has: ['kopi', 'evap'], price: 2 },
  tehC: { name: 'Teh-C', base: 'cup', has: ['teh', 'evap'], price: 2 },
  yuanyang: { name: 'Yuan yang', base: 'cup', has: ['kopi', 'teh', 'milk'], price: 2.5 },
  pepperEggs: { name: 'Eggs with pepper', base: 'bowl', has: ['eggs', 'soy', 'pepper'], price: 2.5 },
  sugarToast: { name: 'Butter sugar toast', base: 'plate', has: ['toast', 'butter', 'sugar'], price: 3 },
  limeJuice: { name: 'Lime juice', base: 'glass', has: ['lime', 'syrup', 'cubes'], price: 2 },
  bandung: { name: 'Bandung', base: 'glass', has: ['rose', 'freshMilk', 'cubes'], price: 2 },
  sugarcane: { name: 'Sugarcane juice', base: 'glass', has: ['cane', 'cubes'], price: 2.5 },
  caneLime: { name: 'Sugarcane lime', base: 'glass', has: ['cane', 'lime', 'cubes'], price: 3 },
  bubbleTea: { name: 'Bubble tea', base: 'glass', has: ['milkTea', 'pearls'], price: 3.5 },
  icedBoba: { name: 'Iced bubble tea', base: 'glass', has: ['milkTea', 'pearls', 'cubes'], price: 4 },
  brownBoba: { name: 'Brown sugar boba', base: 'glass', has: ['freshMilk', 'brownSugar', 'pearls'], price: 4.5 },
  roseBoba: { name: 'Bandung boba', base: 'glass', has: ['rose', 'freshMilk', 'pearls'], price: 4 },
  iceKachang: { name: 'Ice kachang', base: 'icebowl', has: ['shaved', 'colourSyrup', 'corn', 'beans'], price: 4 },
  chendol: { name: 'Chendol', base: 'icebowl', has: ['shaved', 'jelly', 'coconut', 'gula'], price: 4 },
  kachangSpecial: { name: 'Ice kachang special', base: 'icebowl', has: ['shaved', 'colourSyrup', 'corn', 'beans', 'sweetMilk'], price: 5 },
  rotiBawang: { name: 'Roti bawang', base: 'dough', has: ['onion'], cook: 'griddle', price: 3 },
  telurBawang: { name: 'Roti telur bawang', base: 'dough', has: ['egg', 'onion'], cook: 'griddle', price: 4 },
  murtabak: { name: 'Murtabak', base: 'dough', has: ['egg', 'onion', 'mutton'], cook: 'griddle', price: 6 },
  cheesePrata: { name: 'Cheese prata', base: 'dough', has: ['cheese'], cook: 'griddle', price: 3.5 },
  rotiTissue: { name: 'Roti tissue', base: 'dough', has: ['sugarD'], cook: 'griddle', price: 3.5 },
  sardinePuff: { name: 'Sardine puff', base: 'pastry', has: ['sardine', 'sambal'], cook: 'wok', price: 3.5 },
  soup: { name: 'Chicken soup', base: 'bowl', has: ['broth', 'scallion'], price: 2 },
  tofuSoup: { name: 'Tofu soup', base: 'bowl', has: ['broth', 'scallion', 'tofu'], price: 2.5 },
  roastRice: { name: 'Roast chicken rice', base: 'plate', has: ['rice', 'roast', 'cucumber'], price: 5 },
  roastChilli: { name: 'Roast chicken rice + chilli', base: 'plate', has: ['rice', 'roast', 'cucumber', 'chilli'], price: 5.5 },
  riceSpecial: { name: 'Chicken rice special', base: 'plate', has: ['rice', 'chicken', 'cucumber', 'chilli', 'ginger'], price: 6 },
  roastSpecial: { name: 'Roast chicken special', base: 'plate', has: ['rice', 'roast', 'cucumber', 'chilli', 'ginger'], price: 6.5 },
  satayKetupat: { name: 'Satay with ketupat', base: 'plate', has: ['satay', 'peanut', 'ketupat'], price: 5.5 },
  sataySet: { name: 'Satay set', base: 'plate', has: ['satay', 'peanut', 'ketupat', 'cucumber'], price: 6 },
  banmian: { name: 'Ban mian', base: 'bowl', has: ['noodles', 'broth'], price: 3.5 },
  ikanBilisMian: { name: 'Ikan bilis ban mian', base: 'bowl', has: ['noodles', 'broth', 'anchovy'], price: 4 },
  spinachMian: { name: 'Ban mian with spinach', base: 'bowl', has: ['noodles', 'broth', 'anchovy', 'spinach'], price: 4.5 },
  eggMian: { name: 'Ban mian with egg', base: 'bowl', has: ['noodles', 'broth', 'anchovy', 'eggs'], price: 5 },
  fishMian: { name: 'Fish ban mian', base: 'bowl', has: ['noodles', 'broth', 'fish', 'spinach'], price: 5.5 },
  dryMian: { name: 'Dry ban mian', base: 'bowl', has: ['noodles', 'blackSauce', 'mince'], price: 4 },
  mushroomMian: { name: 'Mushroom dry ban mian', base: 'bowl', has: ['noodles', 'blackSauce', 'mince', 'mushroom'], price: 5 },
  malaMild: { name: 'Mala ban mian (mild)', base: 'bowl', has: ['noodles', 'mala', 'mince'], price: 4.5 },
  malaHot: { name: 'Mala ban mian (hot)', base: 'bowl', has: ['noodles', 'mala', 'mince', 'driedChilli'], price: 5 },
  malaEgg: { name: 'Mala ban mian with egg', base: 'bowl', has: ['noodles', 'mala', 'mince', 'eggs'], price: 5.5 },
  malaExtra: { name: 'Mala ban mian (extra hot)', base: 'bowl', has: ['noodles', 'mala', 'mince', 'driedChilli', 'peppercorn'], price: 6 },
  ckt: { name: 'Char kway teow', base: 'kwayteow', has: ['darkSauce'], cook: 'bigwok', price: 3.5 },
  cktEgg: { name: 'Char kway teow + egg', base: 'kwayteow', has: ['darkSauce', 'eggK'], cook: 'bigwok', price: 4 },
  cktSprouts: { name: 'Char kway teow + sprouts', base: 'kwayteow', has: ['darkSauce', 'eggK', 'sprouts'], cook: 'bigwok', price: 4.5 },
  cktCockles: { name: 'Char kway teow + cockles', base: 'kwayteow', has: ['darkSauce', 'eggK', 'sprouts', 'cockles'], cook: 'bigwok', price: 5.5 },
  cktSausage: { name: 'Char kway teow + lap cheong', base: 'kwayteow', has: ['darkSauce', 'eggK', 'sausage'], cook: 'bigwok', price: 5 },
  cktPrawn: { name: 'Prawn char kway teow', base: 'kwayteow', has: ['darkSauce', 'eggK', 'sprouts', 'prawn'], cook: 'bigwok', price: 6 },
  cktSpecial: { name: 'Char kway teow special', base: 'kwayteow', has: ['darkSauce', 'eggK', 'sprouts', 'cockles', 'sausage'], cook: 'bigwok', price: 6.5 },
  whiteCake: { name: 'White carrot cake', base: 'carrotcake', has: ['eggC', 'radish'], cook: 'pan', price: 3.5 },
  blackCake: { name: 'Black carrot cake', base: 'carrotcake', has: ['eggC', 'radish', 'sweetSauce'], cook: 'pan', price: 4 },
  spicyWhite: { name: 'White carrot cake (spicy)', base: 'carrotcake', has: ['eggC', 'radish', 'chilliC'], cook: 'pan', price: 4 },
  spicyBlack: { name: 'Black carrot cake (spicy)', base: 'carrotcake', has: ['eggC', 'radish', 'sweetSauce', 'chilliC'], cook: 'pan', price: 4.5 },
  nasiLemak: { name: 'Nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'nuts'], price: 3 },
  nlEgg: { name: 'Nasi lemak + egg', base: 'leaf', has: ['lemak', 'sambalL', 'nuts', 'friedEgg'], price: 3.5 },
  nlWing: { name: 'Chicken wing nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'nuts', 'wing'], price: 4.5 },
  nlOtah: { name: 'Otah nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'otah'], price: 3.5 },
  nlSet: { name: 'Nasi lemak set', base: 'leaf', has: ['lemak', 'sambalL', 'nuts', 'friedEgg', 'cucumberL'], price: 4 },
  nlWingEgg: { name: 'Chicken wing + egg nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'nuts', 'wing', 'friedEgg'], price: 5 },
  nlRendang: { name: 'Rendang nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'rendang'], price: 5 },
  nlOtahEgg: { name: 'Otah + egg nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'otah', 'friedEgg'], price: 4.5 },
  nlKangkong: { name: 'Nasi lemak with kangkong', base: 'leaf', has: ['lemak', 'sambalL', 'nuts', 'kangkong'], price: 4 },
  nlRendangEgg: { name: 'Rendang + egg nasi lemak', base: 'leaf', has: ['lemak', 'sambalL', 'rendang', 'friedEgg'], price: 5.5 },
  nlDeluxe: { name: 'Nasi lemak deluxe', base: 'leaf', has: ['lemak', 'sambalL', 'wing', 'friedEgg', 'otah'], price: 6.5 },
  laksa: { name: 'Laksa', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf'], price: 4 },
  meeSiam: { name: 'Mee siam', base: 'bowl', has: ['beehoon', 'siamGravy', 'calamansi'], price: 3.5 },
  laksaFishcake: { name: 'Laksa with fishcake', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf', 'fishcake'], price: 4.5 },
  meeSiamEgg: { name: 'Mee siam with egg', base: 'bowl', has: ['beehoon', 'siamGravy', 'calamansi', 'eggs'], price: 4 },
  laksaCockles: { name: 'Laksa with cockles', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf', 'cockleL'], price: 5 },
  lontong: { name: 'Lontong', base: 'bowl', has: ['lontong', 'lodeh'], price: 3.5 },
  laksaPrawn: { name: 'Prawn laksa', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf', 'prawnL'], price: 5.5 },
  meeSiamSpecial: { name: 'Mee siam special', base: 'bowl', has: ['beehoon', 'siamGravy', 'calamansi', 'eggs', 'taukwa'], price: 5 },
  lontongEgg: { name: 'Lontong with egg', base: 'bowl', has: ['lontong', 'lodeh', 'eggs'], price: 4 },
  laksaTaupok: { name: 'Laksa with tau pok', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf', 'fishcake', 'taupok'], price: 5 },
  laksaSpecial: { name: 'Laksa special', base: 'bowl', has: ['beehoon', 'laksaGravy', 'laksaLeaf', 'prawnL', 'cockleL'], price: 6.5 },
  charSiewPau: { name: 'Char siew pau', base: 'basket', has: ['bun', 'charsiew'], cook: 'steamer', price: 2.5 },
  siewMai: { name: 'Siew mai', base: 'basket', has: ['skin', 'pork'], cook: 'steamer', price: 3 },
  chineseTea: { name: 'Chinese tea', base: 'cup', has: ['puer'], price: 1.5 },
  harGow: { name: 'Har gow', base: 'basket', has: ['crystal', 'prawnS'], cook: 'steamer', price: 3.5 },
  lotusPau: { name: 'Lotus pau', base: 'basket', has: ['bun', 'lotus'], cook: 'steamer', price: 2.5 },
  prawnSiewMai: { name: 'Prawn siew mai', base: 'basket', has: ['skin', 'pork', 'prawnS'], cook: 'steamer', price: 3.5 },
  custardPau: { name: 'Custard pau', base: 'basket', has: ['bun', 'custard'], cook: 'steamer', price: 3 },
  chrysTea: { name: 'Chrysanthemum tea', base: 'cup', has: ['chrys'], price: 1.5 },
  paiGu: { name: 'Steamed spare ribs', base: 'basket', has: ['ribs', 'blackBean'], cook: 'steamer', price: 4 },
  roeSiewMai: { name: 'Siew mai with roe', base: 'basket', has: ['skin', 'pork', 'prawnS', 'roe'], cook: 'steamer', price: 4 },
  taiPau: { name: 'Big pau', base: 'basket', has: ['bun', 'pork', 'eggS'], cook: 'steamer', price: 4 },
  claypotRice: { name: 'Claypot rice', base: 'claypot', has: ['riceC', 'chickenC'], cook: 'charcoal', price: 4.5 },
  bkt: { name: 'Bak kut teh', base: 'claypot', has: ['ribsB', 'bktSoup'], cook: 'charcoal', price: 5 },
  claypotSausage: { name: 'Claypot rice + lap cheong', base: 'claypot', has: ['riceC', 'chickenC', 'lapcheongC'], cook: 'charcoal', price: 5.5 },
  bktGarlic: { name: 'Bak kut teh + garlic', base: 'claypot', has: ['ribsB', 'bktSoup', 'garlicB'], cook: 'charcoal', price: 5.5 },
  claypotSoy: { name: 'Claypot rice with dark soy', base: 'claypot', has: ['riceC', 'chickenC', 'lapcheongC', 'darkSoyC'], cook: 'charcoal', price: 6 },
  saltfishRice: { name: 'Salted fish claypot rice', base: 'claypot', has: ['riceC', 'chickenC', 'saltfish'], cook: 'charcoal', price: 5.5 },
  bktSpecial: { name: 'Bak kut teh special', base: 'claypot', has: ['ribsB', 'bktSoup', 'garlicB', 'shiitake'], cook: 'charcoal', price: 6.5 },
  claypotSpecial: { name: 'Claypot rice special', base: 'claypot', has: ['riceC', 'chickenC', 'lapcheongC', 'saltfish', 'darkSoyC'], cook: 'charcoal', price: 7 },
  bktYoutiao: { name: 'Bak kut teh + you tiao', base: 'claypot', has: ['ribsB', 'bktSoup', 'garlicB', 'youtiao'], cook: 'charcoal', price: 6.5 },
  friesKetchup: { name: 'Fries', base: 'hotplate', has: ['fries', 'ketchup'], price: 2.5 },
  chickenChop: { name: 'Chicken chop', base: 'hotplate', has: ['chop', 'fries'], price: 5.5 },
  fishChips: { name: 'Fish and chips', base: 'hotplate', has: ['fishW', 'fries'], price: 5.5 },
  sausageBeans: { name: 'Sausage and beans', base: 'hotplate', has: ['hotdog', 'bakedBeans', 'fries'], price: 4.5 },
  pepperChop: { name: 'Black pepper chicken chop', base: 'hotplate', has: ['chop', 'fries', 'pepperSauce'], price: 6 },
  fishSlaw: { name: 'Fish and chips + tartar', base: 'hotplate', has: ['fishW', 'fries', 'tartar'], price: 6 },
  mushroomChop: { name: 'Mushroom chicken chop', base: 'hotplate', has: ['chop', 'fries', 'mushroomSauce'], price: 6 },
  mixedGrill: { name: 'Mixed grill', base: 'hotplate', has: ['chop', 'hotdog', 'fries', 'bakedBeans'], price: 7.5 },
  chopBread: { name: 'Chicken chop + garlic bread', base: 'hotplate', has: ['chop', 'fries', 'coleslaw', 'garlicBread'], price: 7 },
  fishBread: { name: 'Fish and chips + garlic bread', base: 'hotplate', has: ['fishW', 'fries', 'tartar', 'garlicBread'], price: 7 },
  chopSet: { name: 'Black pepper chop set', base: 'hotplate', has: ['chop', 'fries', 'coleslaw', 'pepperSauce', 'garlicBread'], price: 8 },
  tauHuay: { name: 'Tau huay', base: 'dbowl', has: ['beancurd', 'syrupD'], price: 2 },
  chocWafer: { name: 'Chocolate ice cream wafer', base: 'wafer', has: ['chocIC'], price: 1.5 },
  orhNee: { name: 'Orh nee', base: 'dbowl', has: ['yam', 'gingko'], price: 3 },
  durianWafer: { name: 'Durian ice cream wafer', base: 'wafer', has: ['durianIC'], price: 2 },
  bubur: { name: 'Bubur cha cha', base: 'dbowl', has: ['coconutD', 'sweetPotato', 'sago'], price: 3 },
  cornWafer: { name: 'Sweet corn ice cream wafer', base: 'wafer', has: ['cornIC'], price: 1.5 },
  chengTng: { name: 'Cheng tng', base: 'dbowl', has: ['longan', 'gingko', 'barley', 'syrupD'], price: 3 },
  orhNeeCoconut: { name: 'Orh nee with coconut', base: 'dbowl', has: ['yam', 'gingko', 'coconutD'], price: 3.5 },
  doubleWafer: { name: 'Double ice cream wafer', base: 'wafer', has: ['chocIC', 'durianIC'], price: 2.5 },
  pulutHitam: { name: 'Pulut hitam', base: 'dbowl', has: ['blackRice', 'coconutD'], price: 3 },
  tauHuayLongan: { name: 'Tau huay with longan', base: 'dbowl', has: ['beancurd', 'syrupD', 'longan'], price: 3 },
  // cai fan: rice (or a ta pao box, porridge, bee hoon) and the dishes asked for; priced by how much is on it
  cfPorkCabbage: { name: 'Sweet & sour pork, cabbage', base: 'cfRice', has: ['cfPork', 'cfCabbage'], price: 3.0 },
  cfCurryKangkong: { name: 'Curry chicken, kangkong', base: 'cfRice', has: ['cfCurryChk', 'cfKangkong'], price: 3.0 },
  cfCharSiewBeans: { name: 'Char siew, long beans', base: 'cfRice', has: ['cfCharSiew', 'cfBeans'], price: 3.0 },
  cfTomatoCabbage: { name: 'Tomato egg, cabbage', base: 'cfRice', has: ['cfTomatoEgg', 'cfCabbage'], price: 2.5 },
  cfCharSiewEgg: { name: 'Char siew, steamed egg', base: 'cfRice', has: ['cfCharSiew', 'cfSteamEgg'], price: 3.0 },
  cfPorkTofu: { name: 'Sweet & sour pork, fried tofu', base: 'cfRice', has: ['cfPork', 'cfTofu'], price: 3.0 },
  cfCurryThree: { name: 'Curry chicken, tomato egg, cabbage', base: 'cfRice', has: ['cfCurryChk', 'cfTomatoEgg', 'cfCabbage'], price: 3.5 },
  cfLuncheonThree: { name: 'Luncheon meat, steamed egg, kangkong', base: 'cfRice', has: ['cfLuncheon', 'cfSteamEgg', 'cfKangkong'], price: 3.5 },
  cfPorkThree: { name: 'Sweet & sour pork, fried tofu, long beans', base: 'cfRice', has: ['cfPork', 'cfTofu', 'cfBeans'], price: 3.5 },
  cfCurryDrown: { name: 'Curry chicken, cabbage, with curry', base: 'cfRice', has: ['cfCurryChk', 'cfCabbage', 'cfCurry'], price: 3.0 },
  cfLuncheonCurry: { name: 'Luncheon meat, tomato egg, with curry', base: 'cfRice', has: ['cfLuncheon', 'cfTomatoEgg', 'cfCurry'], price: 3.0 },
  cfPorkCurry: { name: 'Sweet & sour pork, long beans, with curry', base: 'cfRice', has: ['cfPork', 'cfBeans', 'cfCurry'], price: 3.0 },
  cfBoxWing: { name: 'Ta pao: chicken wing, cabbage', base: 'cfBox', has: ['cfWing', 'cfCabbage'], price: 3.5 },
  cfBoxCharSiew: { name: 'Ta pao: char siew, tomato egg, kangkong', base: 'cfBox', has: ['cfCharSiew', 'cfTomatoEgg', 'cfKangkong'], price: 4.0 },
  cfBoxCurry: { name: 'Ta pao: curry chicken, fried tofu, with curry', base: 'cfBox', has: ['cfCurryChk', 'cfTofu', 'cfCurry'], price: 3.5 },
  cfPorridgeEgg: { name: 'Porridge: steamed egg, kangkong', base: 'cfPorridge', has: ['cfSteamEgg', 'cfKangkong'], price: 2.5 },
  cfPorridgeLuncheon: { name: 'Porridge: braised egg, luncheon meat', base: 'cfPorridge', has: ['cfBraisedEgg', 'cfLuncheon'], price: 3.0 },
  cfPorridgeThree: { name: 'Porridge: fried tofu, cabbage, braised egg', base: 'cfPorridge', has: ['cfTofu', 'cfCabbage', 'cfBraisedEgg'], price: 3.0 },
  cfBeehoonLuncheon: { name: 'Bee hoon: luncheon meat, tomato egg', base: 'cfBeehoon', has: ['cfLuncheon', 'cfTomatoEgg'], price: 3.0 },
  cfBeehoonWing: { name: 'Bee hoon: chicken wing, cabbage', base: 'cfBeehoon', has: ['cfWing', 'cfCabbage'], price: 3.0 },
  cfBeehoonFish: { name: 'Bee hoon: steamed fish, long beans, steamed egg', base: 'cfBeehoon', has: ['cfFish', 'cfBeans', 'cfSteamEgg'], price: 3.5 },
  cfBigPlate: { name: 'Pork belly, braised egg, fried tofu, kangkong', base: 'cfRice', has: ['cfBelly', 'cfBraisedEgg', 'cfTofu', 'cfKangkong'], price: 4.0 },
  cfFourCurry: { name: 'Curry chicken, chicken wing, tomato egg, cabbage', base: 'cfRice', has: ['cfCurryChk', 'cfWing', 'cfTomatoEgg', 'cfCabbage'], price: 4.5 },
  cfBoxFour: { name: 'Ta pao: char siew, luncheon meat, steamed egg, long beans', base: 'cfBox', has: ['cfCharSiew', 'cfLuncheon', 'cfSteamEgg', 'cfBeans'], price: 5.0 },
  cfSambalBrinjal: { name: 'Sambal fish, brinjal', base: 'cfRice', has: ['cfSambalFish', 'cfBrinjal'], price: 3.0 },
  cfFishBrinjal: { name: 'Steamed fish, brinjal, steamed egg', base: 'cfRice', has: ['cfFish', 'cfBrinjal', 'cfSteamEgg'], price: 3.5 },
  cfBoxSambal: { name: 'Ta pao: sambal fish, tomato egg, kangkong', base: 'cfBox', has: ['cfSambalFish', 'cfTomatoEgg', 'cfKangkong'], price: 4.0 },
  cfBellyBraised: { name: 'Pork belly, braised egg, with braised sauce', base: 'cfRice', has: ['cfBelly', 'cfBraisedEgg', 'cfBraise'], price: 3.0 },
  cfCharSiewBraised: { name: 'Char siew, fried tofu, cabbage, with braised sauce', base: 'cfRice', has: ['cfCharSiew', 'cfTofu', 'cfCabbage', 'cfBraise'], price: 3.5 },
  cfBoxBelly: { name: 'Ta pao: pork belly, brinjal, with braised sauce', base: 'cfBox', has: ['cfBelly', 'cfBrinjal', 'cfBraise'], price: 3.5 },
  cfWorks: { name: 'The works: curry chicken, sweet & sour pork, tomato egg, cabbage, with curry', base: 'cfRice', has: ['cfCurryChk', 'cfPork', 'cfTomatoEgg', 'cfCabbage', 'cfCurry'], price: 4.5 },
  cfBoxWorks: { name: 'Ta pao, the works: chicken wing, pork belly, steamed egg, long beans, with curry', base: 'cfBox', has: ['cfWing', 'cfBelly', 'cfSteamEgg', 'cfBeans', 'cfCurry'], price: 5.0 },
  cfBeehoonWorks: { name: 'Bee hoon, the works: sambal fish, luncheon meat, fried tofu, kangkong, with curry', base: 'cfBeehoon', has: ['cfSambalFish', 'cfLuncheon', 'cfTofu', 'cfKangkong', 'cfCurry'], price: 4.5 },
};

// 🏪 the stalls: each its own story of 15 days, a dish (or two) joining the menu on its day, and its own endless streets.
// The Kopitiam is open from the start; the others open once its day OPEN_AT is cleared. (A shift without a stall is the mixed menu of the
// Daily Rush and the Speed Run: the dishes with a `day` above.)
export const OPEN_AT = 5;
export const STALLS = {
  kopitiam: { streets: 1.08, pace: 1.78, name: 'Kopitiam', icon: '☕', what: 'Kopi, teh, kaya toast and eggs',
    menu: { kopi: 1, kopiO: 2, toast: 2, eggs: 3, teh: 4, kopiPeng: 5, kopiC: 6, pepperEggs: 7, tehPeng: 8, yuanyang: 9, sugarToast: 10, tehC: 11 } },
  drinks: { streets: 1.33, pace: 1.2, name: 'Drinks stall', icon: '🧋', what: 'Lime juice, sugarcane, bubble tea and ice kachang',
    menu: { limeJuice: 1, bandung: 2, sugarcane: 3, iceKachang: 4, bubbleTea: 5, caneLime: 6, chendol: 7, icedBoba: 8, brownBoba: 9,
      kachangSpecial: 10, roseBoba: 11 } },
  prata: { streets: 0.85, pace: 1.38, name: 'Prata stall', icon: '🫓', what: 'Roti prata, murtabak, curry puffs and teh',
    menu: { prata: 1, teh: 2, rotiTelur: 3, curryPuff: 4, rotiBawang: 5, sardinePuff: 6, telurBawang: 7, tehPeng: 8, murtabak: 9,
      cheesePrata: 10, rotiTissue: 11 } },
  chickenrice: { streets: 1.16, pace: 1.38, name: 'Chicken rice & satay', icon: '🍗', what: 'Chicken rice, roast chicken, satay and soup',
    menu: { rice: 1, soup: 2, satay: 3, riceChilli: 4, roastRice: 5, satayKetupat: 6, roastChilli: 7, sataySet: 8, riceSpecial: 9,
      tofuSoup: 10, roastSpecial: 11 } },
  banmian: { streets: 1.21, pace: 0.98, name: 'Ban mian & mala', icon: '🍜', what: 'Noodles in soup, dry, and mala from mild to extra hot',
    menu: { banmian: 1, ikanBilisMian: 2, dryMian: 3, spinachMian: 4, malaMild: 5, eggMian: 6, malaHot: 7, mushroomMian: 8, fishMian: 9,
      malaEgg: 10, malaExtra: 11 } },
  ckt: { streets: 1.34, pace: 0.85, name: 'Char kway teow', icon: '🔥', what: 'Char kway teow and carrot cake, tossed in a roaring wok',
    menu: { ckt: 1, cktEgg: 2, whiteCake: 3, cktSprouts: 4, blackCake: 5, cktCockles: 6, cktSausage: 7, spicyWhite: 8, cktSpecial: 9,
      cktPrawn: 10, spicyBlack: 11 } },
  nasilemak: { streets: 1.17, pace: 0.97, name: 'Nasi lemak', icon: '🍛', what: 'Coconut rice on a banana leaf: sambal, fried egg, chicken wing, otah',
    menu: { nasiLemak: 1, nlEgg: 2, nlWing: 3, nlOtah: 4, nlSet: 5, nlWingEgg: 6, nlRendang: 7, nlOtahEgg: 8, nlKangkong: 9,
      nlRendangEgg: 10, nlDeluxe: 11 } },
  laksa: { streets: 1.42, pace: 0.97, name: 'Laksa & mee siam', icon: '🍤', what: 'Laksa, mee siam and lontong, in rich curry gravy',
    menu: { laksa: 1, meeSiam: 2, laksaFishcake: 3, meeSiamEgg: 4, laksaCockles: 5, lontong: 6, laksaPrawn: 7, meeSiamSpecial: 8,
      lontongEgg: 9, laksaTaupok: 10, laksaSpecial: 11 } },
  dimsum: { streets: 1.06, pace: 1.5, name: 'Dim sum', icon: '🥟', what: 'Pau, siew mai and har gow from the steamer, and Chinese tea',
    menu: { charSiewPau: 1, siewMai: 2, chineseTea: 3, harGow: 4, lotusPau: 5, prawnSiewMai: 6, custardPau: 7, chrysTea: 8, paiGu: 9,
      roeSiewMai: 10, taiPau: 11 } },
  claypot: { streets: 0.87, pace: 1.18, name: 'Claypot & bak kut teh', icon: '🍲', what: 'Claypot rice and bak kut teh over the charcoal',
    menu: { claypotRice: 1, chineseTea: 2, bkt: 3, claypotSausage: 4, bktGarlic: 5, claypotSoy: 6, saltfishRice: 7, bktSpecial: 8,
      claypotSpecial: 9, chrysTea: 10, bktYoutiao: 11 } },
  western: { streets: 1.18, pace: 0.97, name: 'Western food', icon: '🍔', what: 'Chicken chop, fish and chips, and fries on a sizzling plate',
    menu: { friesKetchup: 1, chickenChop: 2, fishChips: 3, sausageBeans: 4, pepperChop: 5, fishSlaw: 6, mushroomChop: 7, mixedGrill: 8,
      chopBread: 9, fishBread: 10, chopSet: 11 } },
  dessert: { streets: 1.25, pace: 1.66, name: 'Desserts', icon: '🍨', what: 'Tau huay, orh nee, bubur cha cha and ice cream wafers',
    menu: { tauHuay: 1, chocWafer: 2, orhNee: 3, durianWafer: 4, bubur: 5, cornWafer: 6, chengTng: 7, orhNeeCoconut: 8, doubleWafer: 9,
      pulutHitam: 10, tauHuayLongan: 11 } },
  caifan: { streets: 1.23, pace: 1.83, name: 'Cai fan', icon: '🍚', what: 'Economy rice: rice, porridge or bee hoon with the dishes they point at',
    menu: { cfPorkCabbage: 1, cfCurryKangkong: 1, cfCharSiewBeans: 1, cfTomatoCabbage: 2, cfCharSiewEgg: 2,
      cfPorkTofu: 2, cfCurryThree: 3, cfLuncheonThree: 3, cfPorkThree: 3, cfCurryDrown: 4, cfLuncheonCurry: 4,
      cfPorkCurry: 4, cfBoxWing: 5, cfBoxCharSiew: 5, cfBoxCurry: 5, cfPorridgeEgg: 6, cfPorridgeLuncheon: 6,
      cfPorridgeThree: 6, cfBeehoonLuncheon: 7, cfBeehoonWing: 7, cfBeehoonFish: 7, cfBigPlate: 8, cfFourCurry: 8,
      cfBoxFour: 8, cfSambalBrinjal: 9, cfFishBrinjal: 9, cfBoxSambal: 9, cfBellyBraised: 10, cfCharSiewBraised: 10,
      cfBoxBelly: 10, cfWorks: 11, cfBoxWorks: 11, cfBeehoonWorks: 11 } },
};
export const stallOf = id => (Object.hasOwn(STALLS, id) ? id : null);
// the mixed menu (Daily Rush, Speed Run): the dishes with a `day`
const CLASSIC = Object.keys(DISHES).filter(d => DISHES[d].day);
/** Every dish a shift's kitchen knows (what a dish on the counter could still become). */
export const poolFor = stall => (stallOf(stall) ? Object.keys(STALLS[stall].menu) : CLASSIC);

// the counter's prep spots (where dishes are built)
export const PREP = 3;

// customers (patience: a share of the usual)
export const PEOPLE = [
  { id: 'uncle', name: 'Uncle', patience: 1.15 },
  { id: 'auntie', name: 'Auntie', patience: 1.2 },
  { id: 'office', name: 'Office worker', patience: .8 },
  { id: 'student', name: 'Student', patience: 1 },
  { id: 'worker', name: 'Construction worker', patience: .9 },
  { id: 'kid', name: 'Kid', patience: .95 },
  { id: 'tourist', name: 'Tourist', patience: 1.1 },
];

export const UPGRADES = {
  prep: { name: 'Bigger counter', what: 'One more spot to build dishes on', costs: [250] },
  // (the first level cheap; the later ones spread through the story, so the kitchen doesn't get easy all at once)
  fast: { name: 'Faster stoves', what: 'Everything on the stove line cooks 15% faster (wok and griddle too)', costs: [100, 350, 800] },
  timer: { name: 'Kitchen timer', what: 'Food takes 2 s longer to burn', costs: [60, 250] },
  slots: { name: 'Extra burners', what: 'Every grill, pot, wok and griddle cooks one more at once', costs: [200, 600] },
  fan: { name: 'Standing fan', what: 'Customers wait 12% longer', costs: [120, 400, 900] },
  tipjar: { name: 'Tip jar', what: 'Tips are 20% bigger', costs: [100, 450] },
};

// 🔧 A stall's own equipment (bought for each stall, 3 levels: `gear` in a stall shift's upgrades): its stoves cook 8%
// faster and food takes a second longer to burn, each level; at a stall with no stoves (cai fan) customers wait 6%
// longer instead. ⚡ Boosts, for one story shift: calm (customers wait 25% longer), lucky (tips +50%), spot (one more
// spot on the counter). None of them counts without a stall (the Daily Rush and Speed Run are the same for everyone).
export const GEAR_LEVELS = 3;
export const BOOSTS = {
  calm: { name: 'Kopi break', icon: '☕', what: 'Customers wait 25% longer, this shift' },
  lucky: { name: 'Lucky cat', icon: '🍀', what: 'Tips are 50% bigger, this shift' },
  spot: { name: 'Fold-out table', icon: '🧺', what: 'One more spot to build dishes on, this shift only' },
  mercy: { name: 'Second chance', icon: '😌', what: 'The first three customers who walk out don’t break your combo or Fever' },
  opening: { name: 'Opening rush', icon: '💰', what: 'Double tips for the first minute' },
};
// ⭐ A stall's signature dish (`sig`: its place on the stall's menu, from 1): it sells for 30% more, and customers order
// it a little more often. 🪑 An extra table (`table`): one more seat, more customers come (15% more), and they sit
// comfortably (waiting 25% longer). (A seat alone made a shift harder: more customers waiting at once.)
export const SIG_BONUS = 1.5;
export const TABLE_CROWD = 1.15;
export const TABLE_PATIENCE = 1.25;
export const MERCY = 3;
export const sigDish = (upgrades = {}, stall = null) => (stall && upgrades.sig > 0 ? Object.keys(STALLS[stall]?.menu ?? {})[upgrades.sig - 1] ?? null : null);
const STALL_ONLY = ['gear', 'sig', 'table', ...Object.keys(BOOSTS)];
/** A shift's upgrades as the rules use them: a stall's own equipment and boosts only at a stall. */
export const upgradesFor = (upgrades = {}, stall = null) =>
  (stall ? upgrades : Object.fromEntries(Object.entries(upgrades).filter(([k]) => !STALL_ONLY.includes(k))));

export const DECOR = {
  lanterns: { name: 'Red lanterns', cost: 400 },
  plants: { name: 'Potted plants', cost: 600 },
  sign: { name: 'HAWKER RUSH banner', cost: 1000 },
  neon: { name: 'Neon OPEN sign', cost: 1500 },
};

export const BURNT_COST = 1; // binning burnt food
export const WASTE_COST = .5; // binning a dish you built

// ---------------------------------------------------------------------------------------------------- dice
function mulberry32(a) {
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hash(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return h >>> 0;
}

const round2 = v => Math.round(v * 100) / 100;

// ---------------------------------------------------------------------------------------------------- menu and customers
/** The menu on `day` (of a stall's story, or of the mixed menu without a stall). */
export function menuFor(day, stall = null) {
  if (day > DAYS) return endless(day, stall).menu;
  if (stallOf(stall)) return Object.keys(STALLS[stall].menu).filter(d => STALLS[stall].menu[d] <= day);
  return Object.keys(DISHES).filter(d => DISHES[d].day <= day);
}

// ---------------------------------------------------------------------------------------------------- ♾️ endless days
// After the story (day 16 on) the days never run out. Each one is built from its number alone: the days come in
// streets of ten (a gentle opening day first, a festival night last), and the eight days between take turns through
// the twists, each street in its own order. A twist picks the day's menu (a few dishes, with a special) and its
// crowd. How busy a day is eases up street by street towards a ceiling, so day 500 is no harder than day 100: what
// keeps changing is the mix.
export const STREET = 10;
export const STREETS = ['Chinatown', 'Tiong Bahru', 'Kampong Glam', 'Little India', 'Katong', 'Toa Payoh', 'Geylang',
  'Ang Mo Kio', 'Bedok', 'Jurong', 'Clementi', 'Serangoon', 'Holland Village', 'Changi', 'Sentosa'];
// crowd: customers more or fewer than usual; patience: × how long they wait; kinds: [critic, group, regular] chances;
// big: an extra dish for everyone (at least); menu: the dishes it always has (the rest of the day's menu is drawn);
// special: the day's specials (else one drawn); stall: only at that stall (null: the mixed menu); cooked: its menu is
// three of the stall's dishes that need the stove; favs: its menu is the regulars' favourites
export const TWISTS = {
  opening: { name: 'Opening day', icon: '🎀', what: 'Your first day on a new street: a gentle start', crowd: -2 },
  lunch: { name: 'Big lunch rush', icon: '🍱', what: 'A quiet morning, then everyone comes at once', rush: true },
  family: { name: 'Family day', icon: '👨‍👩‍👧', what: 'Big groups with big orders, and big tips', crowd: -4, kinds: [.04, .3, .1] },
  critics: { name: 'Critics in town', icon: '📝', what: 'Lots of food critics: serve them fast for a glowing review', crowd: 1,
    kinds: [.18, .05, .1] },
  regulars: { name: 'Regulars’ day', icon: '💕', what: 'All your regulars drop by for their favourite',
    crowd: 1, favs: true, kinds: [.03, .05, .45] },
  rain: { name: 'Rainy day', icon: '🌧️', what: 'Fewer customers, but everyone orders more', crowd: -6, big: 1, patience: 1.1 },
  // (the kitchen itself is different today: prep: counter spots fewer; slots: places on every stove fewer;
  // heat: × cooking time and × time to burn)
  tiny: { name: 'Tiny stall', icon: '🏠', what: 'A borrowed stall: one counter spot fewer', crowd: -3, prep: 1 },
  gas: { name: 'Gas trouble', icon: '🔧', what: 'Every stove cooks one thing at a time', crowd: -2, slots: 1, cooked: true },
  fierce: { name: 'Fierce fire', icon: '🔥', what: 'The stoves run hot: food cooks faster, and burns sooner', crowd: -3,
    heat: [.7, .65], cooked: true },
  festival: { name: 'Festival night', icon: '🏮', what: 'The busiest night on the street: the whole menu, and a double bonus',
    crowd: 2, size: 99, kinds: [.07, .1, .12] },
  // each stall's own (and the mixed menu's)
  hot: { name: 'Hot day', icon: '🧊', what: 'Everyone wants a cold drink', crowd: 3, stall: ['kopitiam', null],
    menu: ['kopi', 'kopiPeng', 'tehPeng', 'teh'], special: ['kopiPeng', 'tehPeng'] },
  breakfast: { name: 'Breakfast crowd', icon: '🍞', what: 'Kopi, kaya toast and eggs', crowd: 2, size: 6, stall: ['kopitiam', null],
    menu: ['kopi', 'kopiO', 'teh', 'toast', 'eggs'], special: ['toast'] },
  prata: { name: 'Prata party', icon: '🫓', what: 'Roti prata and roti telur all morning', crowd: 0, stall: ['prata', null],
    menu: ['prata', 'rotiTelur'], special: ['prata', 'rotiTelur'] },
  murtabak: { name: 'Murtabak night', icon: '🌙', what: 'Big, stuffed and flipped: murtabak for everyone', crowd: -2, stall: ['prata'],
    menu: ['murtabak', 'telurBawang'], special: ['murtabak'] },
  heatwave: { name: 'Heatwave', icon: '🥵', what: 'Everyone wants a big bowl of shaved ice', crowd: -1, stall: ['drinks'],
    menu: ['iceKachang', 'chendol', 'kachangSpecial'], special: ['iceKachang', 'chendol'] },
  boba: { name: 'Bubble tea craze', icon: '🧋', what: 'The queue is all bubble tea', crowd: 1, stall: ['drinks'],
    menu: ['bubbleTea', 'icedBoba', 'brownBoba', 'roseBoba'], special: ['bubbleTea', 'brownBoba'] },
  satayNight: { name: 'Satay night', icon: '🍢', what: 'Sticks and sticks of satay on the grill', crowd: 0, stall: ['chickenrice'],
    menu: ['satay', 'satayKetupat', 'sataySet'], special: ['satay', 'sataySet'] },
  roastDay: { name: 'Roast day', icon: '🍗', what: 'Everyone wants the roast chicken', crowd: 0, stall: ['chickenrice'],
    menu: ['roastRice', 'roastChilli', 'roastSpecial'], special: ['roastRice'] },
  mala: { name: 'Mala madness', icon: '🌶️', what: 'Everyone wants it spicy: mild, hot and extra hot', crowd: 0, stall: ['banmian'],
    menu: ['malaMild', 'malaHot', 'malaExtra'], special: ['malaHot', 'malaExtra'] },
  soupWeather: { name: 'Soup weather', icon: '🍲', what: 'A cool day: bowls of noodles in hot soup', crowd: 1, stall: ['banmian'],
    menu: ['banmian', 'ikanBilisMian', 'spinachMian', 'fishMian'], special: ['fishMian'] },
  kwayteow: { name: 'Kway teow craze', icon: '🥢', what: 'Plate after plate of char kway teow', crowd: 0, stall: ['ckt'],
    menu: ['ckt', 'cktEgg', 'cktCockles', 'cktSpecial'], special: ['cktCockles'] },
  carrot: { name: 'Carrot cake morning', icon: '🥕', what: 'White, black and spicy carrot cake', crowd: 1, stall: ['ckt'],
    menu: ['whiteCake', 'blackCake', 'spicyWhite', 'spicyBlack'], special: ['blackCake'] },
  wings: { name: 'Chicken wing frenzy', icon: '🍗', what: 'Everyone wants a crispy chicken wing', crowd: 0, stall: ['nasilemak'],
    menu: ['nlWing', 'nlWingEgg', 'nlDeluxe'], special: ['nlWing'] },
  packets: { name: 'Office breakfast', icon: '💼', what: 'Packet after packet of nasi lemak for the office crowd', crowd: 2, size: 6,
    stall: ['nasilemak'], menu: ['nasiLemak', 'nlEgg', 'nlOtah', 'nlSet'], special: ['nlSet'] },
  laksaLovers: { name: 'Laksa lovers', icon: '🍤', what: 'Bowl after bowl of laksa, with all the toppings', crowd: 0, stall: ['laksa'],
    menu: ['laksa', 'laksaFishcake', 'laksaCockles', 'laksaPrawn', 'laksaSpecial'], special: ['laksaCockles'] },
  hariRaya: { name: 'Hari Raya', icon: '🌙', what: 'Lontong and mee siam for the celebration', crowd: -2, stall: ['laksa'],
    kinds: [.04, .25, .1], menu: ['lontong', 'lontongEgg', 'meeSiam', 'meeSiamEgg'], special: ['lontong'] },
  yumcha: { name: 'Yum cha morning', icon: '🍵', what: 'Families come for tea and dim sum', crowd: -3, stall: ['dimsum'],
    kinds: [.04, .3, .1], menu: ['chineseTea', 'chrysTea', 'siewMai', 'harGow', 'charSiewPau'], special: ['harGow'] },
  pauRush: { name: 'Pau rush', icon: '🥟', what: 'Soft, fluffy pau, fresh from the steamer', crowd: 1, stall: ['dimsum'],
    menu: ['charSiewPau', 'lotusPau', 'custardPau', 'taiPau'], special: ['custardPau'] },
  bktNight: { name: 'Bak kut teh night', icon: '🌙', what: 'Peppery soup for the late-night crowd', crowd: 0, stall: ['claypot'],
    menu: ['bkt', 'bktGarlic', 'bktSpecial', 'bktYoutiao'], special: ['bktSpecial'] },
  claypotWeather: { name: 'Claypot weather', icon: '🌧️', what: 'A cool evening: everyone wants claypot rice', crowd: -1, stall: ['claypot'],
    menu: ['claypotRice', 'claypotSausage', 'claypotSoy', 'saltfishRice', 'claypotSpecial'], special: ['claypotSoy'] },
  chops: { name: 'Chicken chop craze', icon: '🍖', what: 'Chicken chop with every sauce there is', crowd: 0, stall: ['western'],
    menu: ['chickenChop', 'pepperChop', 'mushroomChop', 'chopSet'], special: ['pepperChop'] },
  fishFriday: { name: 'Fish Friday', icon: '🐟', what: 'Fish and chips, and lots of it', crowd: 1, stall: ['western'],
    menu: ['fishChips', 'fishSlaw', 'fishBread'], special: ['fishChips'] },
  warmNight: { name: 'Warm dessert night', icon: '🥣', what: 'Bowls of something warm and sweet', crowd: 0, stall: ['dessert'],
    menu: ['orhNee', 'bubur', 'chengTng', 'pulutHitam', 'orhNeeCoconut'], special: ['bubur'] },
  iceCream: { name: 'Ice cream uncle', icon: '🍦', what: 'Kids queue for ice cream wafers', crowd: 2, stall: ['dessert'],
    menu: ['chocWafer', 'durianWafer', 'cornWafer', 'doubleWafer'], special: ['durianWafer'] },
  officeLunch: { name: 'Office lunch', icon: '🏢', what: 'The whole office wants ta pao boxes', crowd: 2, stall: ['caifan'],
    menu: ['cfBoxWing', 'cfBoxCharSiew', 'cfBoxCurry', 'cfBoxFour', 'cfBoxSambal', 'cfBoxBelly', 'cfBoxWorks'], special: ['cfBoxCharSiew'] },
  curryRice: { name: 'Curry rice day', icon: '🍛', what: 'Everyone wants it drowned in curry', crowd: 0, stall: ['caifan'],
    menu: ['cfCurryDrown', 'cfLuncheonCurry', 'cfPorkCurry', 'cfBoxCurry', 'cfWorks', 'cfBoxWorks', 'cfBeehoonWorks'], special: ['cfCurryDrown'] },
};
const GENERAL = ['lunch', 'family', 'critics', 'regulars', 'rain', 'tiny', 'gas', 'fierce'];
/** The twists the days between a street's opening and its festival take turns through, at a stall. */
export const twistsFor = (stall = null) => [...GENERAL, ...Object.keys(TWISTS).filter(id => TWISTS[id].stall?.includes(stallOf(stall)))];
// how busy each day of a street is, before the street's own level (a breather after the hard days)
const RHYTHM = [0, .2, .35, .5, .3, .6, .7, .45, .8, 1];
// an endless day's customers, from the quietest day to the busiest (solo), and how much less patient they are
const ENDLESS_CROWD = [20, 30];
const ENDLESS_HURRY = [.08, .16];
const ENDLESS_SPECIAL = .25; // (how often an order is the day's special, for each special)
const usesStove = d => Boolean(DISHES[d].cook || DISHES[d].has.some(i => INGREDIENTS[i].cooked));

/** An endless day (16 on) at a stall: { street, name, round, place (1–10), twist, menu, special, busy (0–1) }, or null. */
export function endless(day, stall = null) {
  if (!Number.isInteger(day) || day <= DAYS) return null;
  stall = stallOf(stall);
  const tag = stall ? `${stall}:` : '';
  const street = Math.floor((day - DAYS - 1) / STREET), place = (day - DAYS - 1) % STREET;
  const rng = mulberry32(hash(`hawker-rush-endless:${tag}${street}`));
  const order = twistsFor(stall);
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  const twist = place === 0 ? 'opening' : place === STREET - 1 ? 'festival' : order[place - 1];
  const t = TWISTS[twist];
  // the day's menu: the twist's own dishes, then others drawn at random (8 dishes in all, or the size it asks for)
  const pick = mulberry32(hash(`hawker-rush-endless-menu:${tag}${day}`));
  const all = poolFor(stall);
  let own = t.menu ?? [];
  if (t.favs) own = REGULARS.map(r => favOf(r, stall));
  if (t.cooked) {
    const hot = all.filter(usesStove);
    own = [];
    while (own.length < Math.min(3, hot.length)) {
      const d = hot[Math.floor(pick() * hot.length)];
      if (!own.includes(d)) own.push(d);
    }
  }
  const menu = own.filter(d => all.includes(d));
  const size = Math.min(all.length, Math.max(menu.length, t.size ?? (stall === 'caifan' ? 12 : 8)));
  while (menu.length < size) {
    const d = all[Math.floor(pick() * all.length)];
    if (!menu.includes(d)) menu.push(d);
  }
  const special = t.special ? t.special.filter(d => menu.includes(d)) : twist === 'festival' ? [] : [menu[Math.floor(pick() * menu.length)]];
  // busy: the street's level (climbing towards a ceiling) and where the day falls in the street
  const level = 1 - .75 ** street;
  const busy = Math.round((.55 * level + .45 * RHYTHM[place]) * 1000) / 1000;
  return { street: street + 1, name: STREETS[street % STREETS.length], round: Math.floor(street / STREETS.length) + 1,
    place: place + 1, twist, menu: all.filter(d => menu.includes(d)), special, busy };
}

// 🍽️ The menu of the day: what a shift actually serves (the kitchen shows only what it needs). A story day at a stall:
// that day's new dish(es) and a few earlier ones, taking turns day to day (at most 4 dishes on days 1-5, 5 on 6-10, 6
// on 11-15; cai fan 5, 6, 8 plates); the streets after (Hard mode): their own menu of the day. The Daily Rush and
// Speed Run: 6 of the mixed menu, the same for everyone, from the 30th of November 2026 (its day and its week); every
// earlier day and week as it was, so their boards replay exactly.
export const SMALL_DAILY_FROM = '2026-11-30';
export const SMALL_SPEED_FROM = '2026-11-30';
const MENU_CAP = { story: [4, 5, 6], caifan: [5, 6, 8] };
const MIXED_DAY = 6;
function pickFrom(list, n, key) {
  const pick = mulberry32(hash(key));
  const left = [...list], out = [];
  while (out.length < n && left.length) out.push(left.splice(Math.floor(pick() * left.length), 1)[0]);
  return out;
}
/** A Daily Rush or Speed Run from the day its small menu began (the seed names the day: nothing else needed). */
// 🍽️ One dish a customer (easy to read on a phone): every stall's shifts at once; the boards from their next period
// (today's Daily Rush and this week's Speed Run as they began). A group is 2-3 friends together, each with one dish.
export const ONE_DISH_DAILY_FROM = '2026-12-01';
export const ONE_DISH_SPEED_FROM = '2026-12-07';
export function oneDish(mode, seed, stall) {
  if (stallOf(stall)) return true;
  const date = /^(daily|speed)-(\d{4}-\d{2}-\d{2})$/.exec(String(seed));
  const speed = mode === 'speed';
  return Boolean(date && date[1] === (speed ? 'speed' : 'daily') && date[2] >= (speed ? ONE_DISH_SPEED_FROM : ONE_DISH_DAILY_FROM));
}
export function smallBoard(mode, seed) {
  const speed = mode === 'speed';
  const date = /^(daily|speed)-(\d{4}-\d{2}-\d{2})$/.exec(String(seed));
  return Boolean(date && date[1] === (speed ? 'speed' : 'daily') && date[2] >= (speed ? SMALL_SPEED_FROM : SMALL_DAILY_FROM));
}
export function servedMenu({ day = 1, mode = 'day', stall = null, seed = '' } = {}) {
  const speed = mode === 'speed';
  stall = speed ? null : stallOf(stall);
  if (!stall) {
    const all = menuFor(speed ? DAYS : day, null);
    if (!smallBoard(mode, seed)) return all;
    const chosen = pickFrom(all, MIXED_DAY, `hawker-rush-menu:${seed}`);
    return all.filter(d => chosen.includes(d));
  }
  if (day > DAYS) return menuFor(day, stall);
  const all = menuFor(day, stall);
  const cap = MENU_CAP[stall === 'caifan' ? 'caifan' : 'story'][day <= 5 ? 0 : day <= 10 ? 1 : 2];
  if (all.length <= cap) return all;
  const fresh = newOn(day, stall);
  const earlier = all.filter(d => !fresh.includes(d));
  const chosen = [...fresh, ...pickFrom(earlier, cap - fresh.length, `hawker-rush-menu:${stall}:${day}`)];
  return all.filter(d => chosen.includes(d));
}

export function newOn(day, stall = null) {
  if (stallOf(stall)) return Object.keys(STALLS[stall].menu).filter(d => STALLS[stall].menu[d] === day);
  return Object.keys(DISHES).filter(d => DISHES[d].day === day);
}

/** The ingredients, bases and stations a day needs (the kitchen shows only these). */
export function kitchenFor(day, stall = null) {
  return kitchenOf(menuFor(day, stall));
}

/** The ingredients, bases and stations these dishes need. */
export function kitchenOf(menu) {
  const bases = new Set(), ingredients = new Set(), stations = new Set();
  for (const d of menu) {
    bases.add(DISHES[d].base);
    if (DISHES[d].cook) stations.add(DISHES[d].cook);
    for (const i of DISHES[d].has) {
      if (INGREDIENTS[i].cooked) stations.add(INGREDIENTS[i].cooked);
      else ingredients.add(i);
    }
  }
  return { bases: [...bases], ingredients: [...ingredients], stations: [...stations] };
}

/** How many steps a dish takes (a base, each ingredient; cooking counts double): for patience. */
export function steps(dish) {
  const d = DISHES[dish];
  return 1 + d.has.reduce((n, i) => n + (INGREDIENTS[i].cooked ? 2 : 1), 0) + (d.cook ? 2 + (STATIONS[d.cook].flip ? 1 : 0) : 0);
}

/** How many friends share the stall (1 to MAX_PLAYERS). */
export function playersOf(spec) {
  const n = spec?.players;
  return Number.isInteger(n) && n >= 1 && n <= MAX_PLAYERS ? n : 1;
}
export const seatsFor = players => SEATS + (players >= 2 ? 1 : 0) + (players >= 4 ? 1 : 0);
export const teamSlots = players => Math.min(2, Math.max(0, players - 1));
export const prepFor = (players, upgrades = {}) => PREP + (upgrades.prep ?? 0) + Math.min(3, 2 * (players - 1));

/** How busy the stall is at second `t` (the waves, eased in on the first days). */
function busyness(t, day, rush = false) {
  const ease = Math.min(1, day / 4);
  let w = 0;
  for (const [from, b] of WAVES) if (t >= from) w = b;
  if (rush && w) w = w > 1 ? w * 1.45 : w * .45; // (a big lunch rush: the busy waves busier, the quiet ones quieter)
  return w === 0 ? 0 : 1 + ease * (w - 1);
}

/** When `count` customers arrive: spread by the waves (more in the rushes), each a little early or late. */
function arrivalTimes(count, day, rng, rush = false) {
  const step = .5, end = SHIFT - 20, start = 1.5;
  const cum = [0];
  for (let t = start; t < end; t += step) cum.push(cum[cum.length - 1] + busyness(t, day, rush) * step);
  const total = cum[cum.length - 1];
  const out = [];
  for (let i = 0; i < count; i++) {
    const u = total * (i + .15 + rng() * .7) / count;
    let k = 1;
    while (k < cum.length - 1 && cum[k] < u) k++;
    const t = start + (k - 1) * step + step * (u - cum[k - 1]) / Math.max(1e-9, cum[k] - cum[k - 1]);
    out.push(Math.min(end, Math.max(start, t)));
  }
  return out;
}

/**
 * The customers of a shift. `mode`: 'day' (a story or daily shift, in waves), or 'speed' (a speed run: a steady line
 * of customers, every dish on the menu). `players`: friends sharing the stall (more of them, more customers).
 */
const usesNoStove = stall => !Object.keys(STALLS[stall]?.menu ?? {}).some(d => DISHES[d].cook || DISHES[d].has.some(i => INGREDIENTS[i].cooked));
export function schedule({ day = 1, seed = 1, mode = 'day', upgrades = {}, players = 1, stall = null } = {}) {
  const team = playersOf({ players });
  const speed = mode === 'speed';
  stall = speed ? null : stallOf(stall); // (a speed run is always the mixed menu)
  const rng = mulberry32(hash(`hawker-rush-3:${mode}:${seed}:${day}:${team}` + (stall ? `:${stall}` : '')));
  const menu = servedMenu({ day, mode, stall, seed });
  const far = speed ? null : endless(day, stall); // (an endless day: its twist decides the crowd)
  // (the Daily Rush from 30 Nov 2026: casual like a stall's story: 18 customers, one or two plates, patient)
  const gentle = !speed && !stall && smallBoard(mode, seed);
  const single = oneDish(mode, seed, stall);
  const signature = sigDish(upgrades, stall);
  const twist = far ? TWISTS[far.twist] : {};
  const fresh = speed ? [] : far ? far.special : newOn(day, stall);
  // (after day 10 the crowd grows more slowly: the whole menu is on, and roti telur takes many taps)
  const learning = !speed && day >= 9 && fresh.some(d => DISHES[d].cook) && !far; // (a new cooked dish: a learning day, a smaller crowd)
  const solo = speed ? SPEED_CUSTOMERS
    : far ? Math.round(ENDLESS_CROWD[0] + (ENDLESS_CROWD[1] - ENDLESS_CROWD[0]) * far.busy) + (twist.crowd ?? 0)
      // (a stall's story is the casual part: its crowd grows more gently, to 22 by day 15; the mixed menu as it was)
      : gentle ? (single ? 25 : 18)
      : stall ? Math.min(22, 9 + Math.round(Math.min(day, 10) * 1.0 + Math.max(0, day - 10) * .5)) - (learning ? 2 : 0)
        : Math.min(30, 9 + Math.round(Math.min(day, 10) * 1.3 + Math.max(0, day - 10) * .6)) - (learning ? 2 : 0);
  // (a stall with more cooking to do gets a smaller crowd: `pace`; and on its streets, where any of its dishes can
  // come up any day, `streets` more)
  const pace = stall ? (STALLS[stall].pace ?? 1) * (far ? STALLS[stall].streets ?? 1 : 1) : 1;
  const count = Math.round((stall ? Math.round(solo * pace * (upgrades.table ? TABLE_CROWD : 1)) : solo) * (1 + .6 * (team - 1)));
  const times = speed ? null : arrivalTimes(count, day, rng, Boolean(twist.rush));
  if (times) times[0] = 1.5; // (someone is always waiting when the stall opens)
  const hard = speed ? .2 : far ? ENDLESS_HURRY[0] + (ENDLESS_HURRY[1] - ENDLESS_HURRY[0]) * far.busy
    : stall || gentle ? Math.min(.1, day * .01) : day >= 11 ? .15 : Math.min(.2, day * .018); // (a stall's story: more patient)
  const [criticAt, groupAt, regularAt] = twist.kinds ?? [.05, .06, .11];
  const people = [];
  const regularsToday = new Set();
  let at = 1.5;
  for (let i = 0; i < count; i++) {
    if (speed) {
      if (i > 0) at += 1.2 + rng() * 1.3;
    } else at = times[i];
    // (how many plates: at a stall an ordinary customer wants one or two, and only a big group three or more; the
    // mixed menu of the Daily Rush and Speed Run as it always was, so the boards stay the same)
    const big = single ? 0 : Math.max(twist.big ?? 0,
      speed ? (rng() < .35 ? 1 : 0) : day === 1 ? 0 : day < 4 ? (rng() < .3 ? 1 : 0)
        : stall ? (far ? (rng() < .15 ? 2 : rng() < .5 ? 1 : 0) : (rng() < .45 ? 1 : 0)) : gentle ? (rng() < .45 ? 1 : 0)
          : (rng() < .2 ? 2 : rng() < .5 ? 1 : 0));
    // (🔥 Hard mode, the streets after the story: some three-plate orders again)
    const order = [];
    for (let k = 0; k <= big; k++) {
      order.push(fresh.length && rng() < (far ? ENDLESS_SPECIAL * fresh.length : day >= 9 ? .22 : .35) ? fresh[Math.floor(rng() * fresh.length)] : menu[Math.floor(rng() * menu.length)]);
      // (the signature dish, if it's on today's menu: ordered a little more often)
      if (signature && menu.includes(signature) && order.at(-1) !== signature && rng() < .12) order[order.length - 1] = signature;
    }
    let who = PEOPLE[Math.floor(rng() * PEOPLE.length)];
    // someone special? (story and daily shifts: a speed run is the same plain line for everyone)
    let kind = null, regular = null;
    if (!speed) {
      const roll = rng();
      const regulars = REGULARS.filter(r => menu.includes(favOf(r, stall)) && !regularsToday.has(r.id));
      if (day >= 4 && roll < criticAt) kind = 'critic';
      else if (day >= 3 && roll < criticAt + groupAt) {
        kind = 'group';
        if (!single) while (order.length < (stall === 'caifan' ? 2 : 3)) order.push(menu[Math.floor(rng() * menu.length)]);
      } else if (day >= 2 && roll < criticAt + groupAt + regularAt && regulars.length) {
        kind = 'regular';
        regular = regulars[Math.floor(rng() * regulars.length)];
        regularsToday.add(regular.id);
        order[0] = favOf(regular, stall);
        who = PEOPLE.find(p => p.id === regular.who);
      }
    }
    if (stall === 'caifan' && order.length > 2) order.length = 2; // (cai fan: every plate is several dishes already)
    const work = order.reduce((n, d) => n + steps(d), 0);
    const mood = kind === 'critic' ? .75 : kind === 'group' ? 1.35 : 1;
    // (at a stall, each plate after the first: a quarter more time to wait)
    const plates = stall || gentle ? 1 + (far ? .15 : .25) * (order.length - 1) : 1;
    const own = stall ? (1 + (usesNoStove(stall) ? .06 * Math.min(GEAR_LEVELS, upgrades.gear ?? 0) : 0)) * (upgrades.calm ? 1.25 : 1) *
      (upgrades.table ? TABLE_PATIENCE : 1) : 1;
    const patience = (16 + 4 * work) * who.patience * mood * plates * own * (1 - hard) * (twist.patience ?? 1) * (1 + .12 * (upgrades.fan ?? 0));
    people.push({ id: i, at: round2(at), who: who.id, order, patience: round2(patience), ...(kind ? { kind } : {}), ...(regular ? { regular: regular.id } : {}) });
    // (👥 a group, one dish each: 1 or 2 friends come in with them (as part of the day's crowd), a moment apart)
    if (single && kind === 'group') {
      const friends = Math.min(count - 1 - i, rng() < .4 ? 2 : 1);
      for (let f = 1; f <= friends; f++) {
        const mate = PEOPLE[Math.floor(rng() * PEOPLE.length)];
        const dish = menu[Math.floor(rng() * menu.length)];
        const p = (16 + 4 * steps(dish)) * mate.patience * mood * own * (1 - hard) * (twist.patience ?? 1) * (1 + .12 * (upgrades.fan ?? 0));
        people.push({ id: i + f, at: round2(at + .4 * f), who: mate.id, order: [dish], patience: round2(p), kind: 'group' });
      }
      i += friends;
    }
  }
  return people.sort((a, b) => a.at - b.at || a.id - b.id);
}

/** The stars of a day: a share of what every order is worth before tips. */
export function goals(people, day = 1) {
  const worth = people.reduce((s, p) => s + p.order.reduce((t, d) => t + DISHES[d].price, 0), 0);
  // (from day 9, the first star — enough to go on — asks a little less: a busy shift with a few losses still counts)
  return [Math.round(worth * (day >= 9 ? .38 : .45)), Math.round(worth * .8), Math.round(worth * 1.05)];
}

export function starsFor(coins, goal) {
  return goal.filter(g => coins >= g).length;
}

// ---------------------------------------------------------------------------------------------------- a shift
/** A new shift. `spec`: { day, seed, mode: 'day'|'speed', upgrades, players }. */
export function createShift(spec = {}) {
  const { day = 1, seed = 1, mode = 'day' } = spec;
  const players = playersOf(spec);
  const stall = mode === 'speed' ? null : stallOf(spec.stall); // (none: the mixed menu of the Daily Rush and Speed Run)
  const upgrades = upgradesFor(spec.upgrades ?? {}, stall);
  const people = schedule({ day, seed, mode, upgrades, players, stall });
  const menu = servedMenu({ day, mode, stall, seed });
  const kitchen = kitchenOf(menu);
  const twist = mode === 'speed' ? {} : TWISTS[endless(day, stall)?.twist] ?? {}; // (an endless day's kitchen may be different)
  const stations = {};
  for (const id of kitchen.stations) {
    // (👫 a bigger team, a bigger stove: one more place per extra cook, up to two more, so they don't queue)
    stations[id] = { slots: Array.from({ length: Math.max(1, STATIONS[id].slots + (upgrades.slots ?? 0) - (twist.slots ?? 0) + teamSlots(players)) }, () => null) };
  }
  return {
    day, seed, mode, upgrades, kitchen, menu, players, ...(stall ? { stall } : {}),
    t: 0, ticks: 0, phase: 'running', wave: -1,
    arrivals: people, next: 0,
    seats: Array.from({ length: seatsFor(players) + (upgrades.table ? 1 : 0) }, () => null),
    queue: [],
    prep: Array.from({ length: Math.max(2, prepFor(players, upgrades) + (upgrades.spot ? 1 : 0) - (twist.prep ?? 0)) }, () => null),
    ...(twist.heat ? { heat: twist.heat } : {}),
    stations,
    coins: 0, tips: 0, served: 0, dishes: 0, lost: 0, passed: 0, burnt: 0, wasted: 0, combo: 0, bestCombo: 0,
    early: 0, earlyBonus: 0, feverUntil: 0, fevers: 0, reviews: 0,
    goal: goals(people, mode === 'speed' ? DAYS : day),
    events: [],
  };
}

const gearOf = shift => (shift.stall ? Math.min(GEAR_LEVELS, shift.upgrades.gear ?? 0) : 0);
const cookTime = (shift, id) => STATIONS[id].cook * .85 ** (shift.upgrades.fast ?? 0) * .92 ** gearOf(shift) * (shift.heat?.[0] ?? 1);
const burnTime = (shift, id) => (STATIONS[id].burn + 2 * (shift.upgrades.timer ?? 0) + gearOf(shift)) * (shift.heat?.[1] ?? 1);

const sameMix = (d, item) => d.base === item.base && d.has.length === item.has.length && d.has.every(i => item.has.includes(i));

/** What a dish on the counter is (a dish id when it's exactly a finished dish, else null). */
export function dishOf(item) {
  if (!item) return null;
  for (const [id, d] of Object.entries(DISHES)) {
    if (sameMix(d, item) && Boolean(d.cook) === Boolean(item.cooked)) return id;
  }
  return null;
}

/** A built dish waiting to be cooked whole (a curry puff for the wok...): its dish id, else null. */
export function readyToCook(item) {
  if (!item || item.cooked) return null;
  for (const [id, d] of Object.entries(DISHES)) if (d.cook && sameMix(d, item)) return id;
  return null;
}

/** Which dishes this item could still become (by adding more, or cooking it). `pool`: the dishes to think of (a
 * shift's: `poolFor(shift.stall)`). */
export function couldBe(item, pool = Object.keys(DISHES)) {
  if (item.cooked) return pool.filter(id => DISHES[id].cook && sameMix(DISHES[id], item));
  return pool.filter(id => {
    const d = DISHES[id];
    return d.base === item.base && item.has.every(i => d.has.includes(i));
  });
}

/** The dishes the seated customers still need (who needs it most first). */
export function wanted(shift) {
  const out = [];
  shift.seats.forEach((c, seat) => {
    if (!c || c.leaving) return;
    c.order.forEach((d, k) => {
      if (!c.got[k]) out.push({ dish: d, seat, left: c.left });
    });
  });
  return out.sort((a, b) => a.left - b.left);
}

/** Where a tapped ingredient should go: the best dish on the counter to add it to (or -1). */
export function autoSpot(shift, ingredient) {
  const need = wanted(shift).map(w => w.dish);
  let best = -1, bestScore = -1;
  shift.prep.forEach((item, i) => {
    if (!item || item.cooked || !fits(ingredient, item.base) || item.has.includes(ingredient)) return;
    const options = couldBe({ base: item.base, has: [...item.has, ingredient] }, poolFor(shift.stall));
    if (!options.length) return;
    // a dish someone is waiting for is best; then any dish it could still become
    const score = options.some(d => need.includes(d)) ? 2 : 1;
    if (score > bestScore) {
      best = i;
      bestScore = score;
    }
  });
  return best;
}

/** Put a base (a cup, a plate, a bowl) on the counter. `spot`: which one (-1: the first free). */
export function placeBase(shift, base, spot = -1) {
  if (shift.phase !== 'running' || !shift.kitchen.bases.includes(base)) return false;
  const i = spot >= 0 ? spot : shift.prep.indexOf(null);
  if (i < 0 || i >= shift.prep.length || shift.prep[i]) {
    shift.events.push({ type: 'counter-full' });
    return false;
  }
  shift.prep[i] = { base, has: [] };
  shift.events.push({ type: 'base', spot: i, base });
  return true;
}

/** Add an ingredient (from its jar, or a cooked one from its station) to a dish on the counter. */
export function addIngredient(shift, ingredient, spot = -1) {
  if (shift.phase !== 'running') return false;
  const ing = INGREDIENTS[ingredient];
  if (!ing) return false;
  let slot = -1;
  if (ing.cooked) {
    const st = shift.stations[ing.cooked];
    if (!st) return false;
    st.slots.forEach((it, k) => { // (the ready one closest to burning)
      if (it && it.state === 'ready' && (slot < 0 || it.t > st.slots[slot].t)) slot = k;
    });
    if (slot < 0) return false;
  } else if (!shift.kitchen.ingredients.includes(ingredient)) return false;
  const i = spot >= 0 ? spot : autoSpot(shift, ingredient);
  const item = shift.prep[i];
  if (!item || item.cooked || !fits(ingredient, item.base) || item.has.includes(ingredient) ||
      !couldBe({ base: item.base, has: [...item.has, ingredient] }, poolFor(shift.stall)).length) {
    shift.events.push({ type: 'wrong', ingredient, spot: i });
    return false;
  }
  item.has.push(ingredient);
  if (ing.cooked) shift.stations[ing.cooked].slots[slot] = null;
  shift.events.push({ type: 'add', ingredient, spot: i, dish: dishOf(item) });
  return true;
}

/** Start cooking at a station (bread on the grill, eggs in the pot, satay on the grill). `slot`: in that place, if
 * it's free (else the first free one). */
export function cook(shift, id, slot = -1) {
  if (shift.phase !== 'running' || !shift.stations[id] || STATIONS[id].dishes) return false;
  const slots = shift.stations[id].slots;
  const free = Number.isInteger(slot) && slot >= 0 && slot < slots.length && slots[slot] === null ? slot : slots.indexOf(null);
  if (free < 0) {
    shift.events.push({ type: 'station-full', station: id });
    return false;
  }
  slots[free] = { t: 0, state: 'cooking' };
  shift.events.push({ type: 'cook', station: id, slot: free });
  return true;
}

/** Put a built dish into its station to cook whole (the curry puff into the wok, the prata onto the griddle). */
export function cookDish(shift, spot) {
  if (shift.phase !== 'running') return false;
  const item = shift.prep[spot];
  const dish = readyToCook(item);
  if (!dish) {
    shift.events.push({ type: 'not-ready', spot });
    return false;
  }
  const id = DISHES[dish].cook;
  const slots = shift.stations[id]?.slots;
  const free = slots ? slots.indexOf(null) : -1;
  if (free < 0) {
    shift.events.push({ type: 'station-full', station: id });
    return false;
  }
  slots[free] = { t: 0, state: 'cooking', item: { base: item.base, has: [...item.has] } };
  shift.prep[spot] = null;
  shift.events.push({ type: 'cook-dish', station: id, slot: free, spot, dish });
  return true;
}

/** Flip what's waiting to be flipped on the griddle. */
export function flip(shift, id) {
  const slots = shift.stations[id]?.slots;
  const k = slots && shift.phase === 'running' ? slots.findIndex(it => it && it.state === 'flip') : -1;
  if (k < 0) return false;
  slots[k] = { ...slots[k], state: 'cooking', t: 0, flipped: true };
  shift.events.push({ type: 'flip', station: id, slot: k });
  return true;
}

/** Take a cooked dish out of its station onto the counter (`spot`, or the first free one). */
export function takeOut(shift, id, spot = -1) {
  const slots = shift.stations[id]?.slots;
  if (!slots || !STATIONS[id].dishes || shift.phase !== 'running') return false;
  let k = -1;
  slots.forEach((it, j) => { // (the ready one closest to burning)
    if (it && it.state === 'ready' && (k < 0 || it.t > slots[k].t)) k = j;
  });
  if (k < 0) return false;
  const i = spot >= 0 ? spot : shift.prep.indexOf(null);
  if (i < 0 || i >= shift.prep.length || shift.prep[i]) {
    shift.events.push({ type: 'counter-full' });
    return false;
  }
  shift.prep[i] = { ...slots[k].item, cooked: true };
  slots[k] = null;
  shift.events.push({ type: 'take', station: id, spot: i, dish: dishOf(shift.prep[i]) });
  return true;
}

/** Bin burnt food at a station (in place `slot`, if that's burnt; else the first burnt one). */
export function binBurnt(shift, id, slot = -1) {
  const slots = shift.stations[id]?.slots;
  const k = !slots ? -1 : Number.isInteger(slot) && slot >= 0 && slots[slot]?.state === 'burnt' ? slot : slots.findIndex(it => it && it.state === 'burnt');
  if (k < 0 || shift.phase !== 'running') return false;
  slots[k] = null;
  shift.coins = round2(Math.max(0, shift.coins - BURNT_COST));
  shift.events.push({ type: 'bin-burnt', station: id, slot: k });
  return true;
}

/** Bin a dish from the counter (a mistake). */
export function binDish(shift, spot) {
  if (shift.phase !== 'running' || !shift.prep[spot]) return false;
  shift.prep[spot] = null;
  shift.coins = round2(Math.max(0, shift.coins - WASTE_COST));
  shift.wasted++;
  shift.events.push({ type: 'bin-dish', spot });
  return true;
}

/** Who should get a finished dish: `seat` if they want it, else whoever wants it and has least patience left. */
export function servingFor(shift, dish, seat = -1) {
  const wants = s => {
    const c = shift.seats[s];
    return c && !c.leaving && c.order.some((d, k) => d === dish && !c.got[k]);
  };
  if (seat >= 0) return wants(seat) ? seat : -1;
  let best = -1;
  shift.seats.forEach((c, s) => {
    if (wants(s) && (best < 0 || c.left < shift.seats[best].left)) best = s;
  });
  return best;
}

/** Serve a finished dish from the counter (to `seat`, or whoever needs it most). */
export function serve(shift, spot, seat = -1) {
  if (shift.phase !== 'running') return false;
  const dish = dishOf(shift.prep[spot]);
  const to = dish ? servingFor(shift, dish, seat) : -1;
  if (to < 0) {
    shift.events.push({ type: dish ? 'not-wanted' : 'not-ready', spot, seat });
    return false;
  }
  shift.prep[spot] = null;
  const c = shift.seats[to];
  c.got[c.order.findIndex((d, k) => d === dish && !c.got[k])] = true;
  shift.dishes++;
  shift.events.push({ type: 'serve', spot, seat: to, dish });
  if (c.got.every(Boolean)) pay(shift, to);
  return true;
}

function pay(shift, seat) {
  const c = shift.seats[seat];
  const signature = sigDish(shift.upgrades, shift.stall);
  const base = c.order.reduce((s, d) => s + DISHES[d].price * (d === signature ? SIG_BONUS : 1), 0);
  const quick = Math.max(0, c.left / c.patience);
  const fever = shift.t < shift.feverUntil;
  const tip = base * .6 * quick * (1 + .2 * (shift.upgrades.tipjar ?? 0)) * (shift.stall && shift.upgrades.lucky ? 1.5 : 1) *
    (c.kind === 'group' ? 1.5 : c.kind === 'regular' ? 1.25 : 1) * (fever ? 2 : 1) *
    (shift.stall && shift.upgrades.opening && shift.t < 60 ? 2 : 1); // (💰 the opening rush)
  // the food critic: served quickly, a glowing review (worth the dishes' price again)
  const review = c.kind === 'critic' ? (quick > .5 ? 'great' : 'fine') : null;
  const combo = 1 + Math.min(.5, shift.combo * .1);
  const amount = round2((base + tip + (review === 'great' ? base : 0)) * combo);
  shift.coins = round2(shift.coins + amount);
  shift.tips = round2(shift.tips + amount - base);
  shift.served++;
  shift.combo++;
  shift.bestCombo = Math.max(shift.bestCombo, shift.combo);
  c.leaving = 'happy';
  c.leaveAt = shift.t + 1.2; // (a moment to eat and smile)
  if (review === 'great') shift.reviews++;
  shift.events.push({ type: 'paid', seat, amount, combo: shift.combo, perfect: quick > .6, fever,
    ...(c.kind ? { kind: c.kind } : {}), ...(c.regular ? { regular: c.regular } : {}), ...(review ? { review } : {}) });
  if (shift.combo % FEVER_EVERY === 0) {
    shift.feverUntil = round2(shift.t + FEVER_TIME);
    shift.fevers++;
    shift.events.push({ type: 'fever', until: shift.feverUntil });
  }
}

function seatSomeone(shift, person) {
  const free = shift.seats.indexOf(null);
  if (free < 0) return false;
  shift.seats[free] = { ...person, left: person.patience, got: person.order.map(() => false), since: shift.t };
  shift.events.push({ type: 'arrive', seat: free });
  return true;
}

/** One tick: customers arrive and wait, food cooks (and burns), the clock runs. */
export function step(shift) {
  if (shift.phase !== 'running') return;
  shift.ticks++;
  shift.t = shift.ticks / 30;
  if (shift.mode !== 'speed') {
    let w = -1;
    WAVES.forEach(([from], k) => { if (shift.t >= from) w = k; });
    if (w !== shift.wave) {
      shift.wave = w;
      if (w > 0) shift.events.push({ type: 'wave', wave: WAVES[w][2] });
    }
  }
  while (shift.next < shift.arrivals.length && shift.arrivals[shift.next].at <= shift.t) {
    const p = shift.arrivals[shift.next++];
    if (!seatSomeone(shift, p)) {
      if (shift.queue.length < QUEUE_MAX || shift.mode === 'speed') shift.queue.push(p);
      else {
        shift.passed++;
        shift.events.push({ type: 'passed' });
      }
    }
  }
  shift.seats.forEach((c, i) => {
    if (!c) return;
    if (c.leaving) {
      if (shift.t >= c.leaveAt) shift.seats[i] = null;
      return;
    }
    c.left -= TICK;
    if (c.left <= 0) {
      c.left = 0;
      c.leaving = 'angry';
      c.leaveAt = shift.t + 1;
      shift.lost++;
      // (😌 a second chance: the first few to walk out keep the combo and Fever going)
      const spared = shift.stall && shift.upgrades.mercy && shift.lost <= MERCY;
      if (!spared) shift.combo = 0;
      if (!spared && shift.feverUntil > shift.t) {
        shift.feverUntil = shift.t;
        shift.events.push({ type: 'fever-end' });
      }
      const fine = c.kind === 'critic' ? Math.min(CRITIC_FINE, shift.coins) : 0;
      shift.coins = round2(shift.coins - fine);
      shift.events.push({ type: 'angry', seat: i, ...(fine ? { review: 'bad', fine } : {}) });
    }
  });
  while (shift.queue.length && shift.seats.includes(null)) seatSomeone(shift, shift.queue.shift());
  // a free seat and nobody queuing: whoever is due soon walks straight in (no waiting around for the clock)
  while (shift.mode !== 'speed' && !shift.queue.length && shift.seats.includes(null) && shift.next < shift.arrivals.length &&
         shift.arrivals[shift.next].at <= shift.t + WALK_IN) seatSomeone(shift, shift.arrivals[shift.next++]);
  for (const [id, st] of Object.entries(shift.stations)) {
    st.slots.forEach((it, k) => {
      if (!it) return;
      it.t += TICK;
      const half = STATIONS[id].flip;
      if (it.state === 'cooking' && it.t >= cookTime(shift, id) * (half ? .5 : 1)) {
        it.state = half && !it.flipped ? 'flip' : 'ready';
        it.t = 0;
        shift.events.push({ type: it.state === 'flip' ? 'flip-me' : 'ready', station: id, slot: k });
      } else if ((it.state === 'ready' || it.state === 'flip') && it.t >= burnTime(shift, id)) {
        it.state = 'burnt';
        shift.burnt++;
        shift.events.push({ type: 'burnt', station: id, slot: k });
      }
    });
  }
  const everyoneDone = shift.next >= shift.arrivals.length && !shift.queue.length && shift.seats.every(c => !c);
  if (shift.mode !== 'speed' && everyoneDone && shift.t < SHIFT) {
    // everyone has been and gone: close early, with a bonus for the time left
    // (the bonus is for good service: it shrinks with every customer who left unhappy or walked past)
    const share = shift.served / Math.max(1, shift.served + shift.lost + shift.passed);
    shift.early = Math.floor(SHIFT - shift.t);
    shift.earlyBonus = round2(shift.early * EARLY_BONUS * share);
    shift.coins = round2(shift.coins + shift.earlyBonus);
    shift.phase = 'over';
    shift.events.push({ type: 'closed-early', seconds: shift.early, amount: shift.earlyBonus }, { type: 'over' });
  } else if ((shift.mode === 'speed' && everyoneDone) || (shift.mode !== 'speed' && shift.t >= SHIFT)) {
    shift.phase = 'over';
    shift.events.push({ type: 'over' });
  }
}

/** A cooking slot's progress: 0..1 while cooking; how close to burning while ready. */
export function progress(shift, id, it) {
  if (it.state === 'cooking') {
    if (!STATIONS[id].flip) return Math.min(1, it.t / cookTime(shift, id));
    return Math.min(1, (it.flipped ? .5 : 0) + it.t / cookTime(shift, id));
  }
  if (it.state === 'ready' || it.state === 'flip') return Math.min(1, it.t / burnTime(shift, id));
  return 1;
}

/** The speed run's time, in seconds (each customer who left angry, or walked past, adds 10 s). */
export function speedTime(shift) {
  return Math.round((shift.t + 10 * (shift.lost + shift.passed)) * 100) / 100;
}

// ---------------------------------------------------------------------------------------------------- actions and replays
/**
 * Every player action, as recorded for a replay: [tick, kind, a, b].
 * kinds: 'base' (base, spot), 'add' (ingredient, spot), 'cook' (station), 'serve' (spot, seat),
 * 'bin-dish' (spot), 'bin-burnt' (station), 'cook-dish' (spot: into its wok/griddle), 'flip' (station),
 * 'take' (station, spot: a cooked dish onto the counter).
 */
export function act(shift, kind, a, b = -1) {
  switch (kind) {
    case 'base': return placeBase(shift, a, b);
    case 'add': return addIngredient(shift, a, b);
    case 'cook': return cook(shift, a, b);
    case 'serve': return serve(shift, a, b);
    case 'bin-dish': return binDish(shift, a);
    case 'bin-burnt': return binBurnt(shift, a, b);
    case 'cook-dish': return cookDish(shift, a);
    case 'flip': return flip(shift, a);
    case 'take': return takeOut(shift, a, b);
    default: return false;
  }
}

/** Replay a shift from its actions (for checking a score). */
export function replay(spec, actions, limit = 30 * 60 * 30) {
  const shift = createShift(spec);
  let i = 0;
  while (shift.phase === 'running' && shift.ticks < limit) {
    while (i < actions.length && actions[i][0] <= shift.ticks) {
      const [, kind, a, b] = actions[i++];
      act(shift, kind, a, b);
    }
    step(shift);
    shift.events.length = 0;
  }
  return shift;
}

// ---------------------------------------------------------------------------------------------------- daily, speed run, shop
export function dayKey(date = new Date()) {
  return new Date(date.getTime() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}
export const FIRST_DAILY = '2026-11-27';

/** Today's daily rush: the same shift for everyone (every dish, a standard stall). */
export function daily(day = dayKey()) {
  return {
    key: day,
    number: Math.round((Date.parse(day) - Date.parse(FIRST_DAILY)) / 86400000) + 1,
    spec: { day: 12, seed: 'daily-' + day, mode: 'day', upgrades: {} },
  };
}

/** This week's speed run: the same 15 customers for everyone (Monday to Sunday, Singapore time). */
export function speedRun(date = new Date()) {
  const d = new Date(Date.parse(dayKey(date)));
  const monday = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 86400000).toISOString().slice(0, 10);
  return { key: monday, spec: { day: DAYS, seed: 'speed-' + monday, mode: 'speed', upgrades: {} } };
}

export function upgradeCost(id, level = 0) {
  return UPGRADES[id].costs[level] ?? null;
}
