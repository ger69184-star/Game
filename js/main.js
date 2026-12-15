import * as THREE from 'three';
import { createLevel } from './levels.js';
import { Player } from './player.js';
import { attackEnemies, createEnemies, getBoss, updateEnemies } from './enemies.js';
import { createAudio } from './audio.js';
import { GameUI } from './ui.js';
import { LEVEL_DEFS, SAVE_KEY, SKINS } from './data.js';
import { loadSave, mergeSaves } from './save.js';
import { GamesPlatform, detectDevice } from './platform.js';

const canvas = document.getElementById('game-canvas');
const loadingNote = document.getElementById('loading-note');
const app = document.getElementById('app');

let save = loadSave();
let renderer;
let scene;
let camera;
let player;
let level;
let enemies = [];
let sound;
let ui;
let platform;
let gameplayReported = false;
let platformReady = Promise.resolve({ available: false, adsAvailable: false, cloudAvailable: false, device: detectDevice() });
let currentLevelIndex = Math.min(save.unlocked, LEVEL_DEFS.length - 1);
let mode = 'menu';
let collectedKeys = 0;
let runCoins = 0;
let elapsed = 0;
let compassSeconds = 0;
let cagePromptVisible = false;
let cageWarningShown = false;
let hudTimer = 0;
let winTimer = 0;
let cameraYaw = 0;
let cameraPitch = 0.26;
let cameraDragging = false;
let cameraPointer = null;
let lastPointer = { x: 0, y: 0 };
let compassArrow = null;
let compassBeam = null;
let compassMarker = null;
let loadFailed = false;
const heldKeys = new Set();
const pendingInput = { jump: false, dash: false, pound: false };
let touchMove = { x: 0, y: 0 };
const lookTarget = new THREE.Vector3();
const desiredCamera = new THREE.Vector3();
const cameraDirection = new THREE.Vector3();
const raycaster = new THREE.Raycaster();
const compassFrom = new THREE.Vector3();
const compassTo = new THREE.Vector3();

function persist(refreshUi = true) {
  save.updatedAt = Date.now();
  try {
    localStorage.setItem(SAVE_KEY, JSON.stringify(save));
  } catch (error) {
    console.warn('Не удалось сохранить прогресс локально.', error);
  }
  platform?.scheduleCloudSave(save);
  if (refreshUi) ui?.updateSave(save);
  else ui?.updateCurrency(save.totalCoins);
}

function getSkin(id = save.equippedSkin) {
  return SKINS.find((skin) => skin.id === id) || SKINS[0];
}

function disposeGroup(group) {
  if (!group) return;
  group.traverse((object) => {
    if (object.geometry) object.geometry.dispose();
    if (object.material) {
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      materials.forEach((material) => material.dispose());
    }
  });
  group.parent?.remove(group);
}

function setupRenderer() {
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance' });
  } catch (error) {
    loadFailed = true;
    console.error('WebGL недоступен:', error);
    loadingNote.textContent = 'Для игры нужен браузер с поддержкой WebGL.';
    return false;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  return true;
}

function setupScene() {
  scene = new THREE.Scene();
  scene.background = new THREE.Color('#9ed9dc');
  scene.fog = new THREE.Fog('#9ed9dc', 47, 100);
  camera = new THREE.PerspectiveCamera(53, window.innerWidth / window.innerHeight, 0.1, 140);
  scene.add(new THREE.HemisphereLight('#eff5df', '#5b725e', 2.0));
  const sun = new THREE.DirectionalLight('#fff2d1', 3.0);
  sun.position.set(-18, 30, 17);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 75;
  sun.shadow.camera.left = -34;
  sun.shadow.camera.right = 34;
  sun.shadow.camera.top = 34;
  sun.shadow.camera.bottom = -34;
  sun.shadow.bias = -0.00035;
  sun.shadow.normalBias = 0.025;
  scene.add(sun);
  const fill = new THREE.DirectionalLight('#b7d8ff', 0.62);
  fill.position.set(20, 10, -22);
  scene.add(fill);
  camera.position.set(0, 6.5, 25);
}

function createCompassObjects() {
  if (compassArrow) return;
  compassArrow = new THREE.Group();
  const glowMat = new THREE.MeshStandardMaterial({ color: '#a9ffe0', emissive: '#45edb6', emissiveIntensity: 1.35, metalness: 0.12, roughness: 0.25 });
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.075, 0.84, 8), glowMat);
  shaft.position.set(0, 0, 0.38);
  shaft.rotation.x = Math.PI / 2;
  compassArrow.add(shaft);
  const point = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.5, 8), glowMat);
  point.position.set(0, 0, 0.97);
  point.rotation.x = Math.PI / 2;
  compassArrow.add(point);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.43, 0.045, 6, 18), new THREE.MeshStandardMaterial({ color: '#d9f879', emissive: '#b6e640', emissiveIntensity: 0.9, roughness: 0.3 }));
  ring.rotation.x = Math.PI / 2;
  ring.position.y = 0.08;
  compassArrow.add(ring);
  compassArrow.add(new THREE.PointLight('#89ffe1', 1.8, 6, 2));
  compassArrow.visible = false;
  scene.add(compassArrow);
  compassBeam = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: '#8ef5d4', transparent: true, opacity: 0.62 }));
  compassBeam.visible = false;
  scene.add(compassBeam);
  compassMarker = new THREE.Mesh(new THREE.SphereGeometry(0.18, 8, 6), new THREE.MeshBasicMaterial({ color: '#fff09b', transparent: true, opacity: 0.9 }));
  compassMarker.visible = false;
  scene.add(compassMarker);
}

function buildLevel(index) {
  if (level) {
    scene.remove(level.root);
    disposeGroup(level.root);
  }
  for (const enemy of enemies) {
    for (const particle of enemy.debris || []) disposeGroup(particle.mesh);
    disposeGroup(enemy.group);
  }
  enemies = [];
  if (compassArrow) compassArrow.visible = false;
  if (compassBeam) compassBeam.visible = false;
  if (compassMarker) compassMarker.visible = false;
  compassSeconds = 0;
  currentLevelIndex = index;
  level = createLevel(THREE, index);
  scene.add(level.root);
  const fogColor = new THREE.Color(level.config.fog);
  scene.background = new THREE.Color(level.config.sky);
  scene.fog = new THREE.Fog(fogColor, index === 4 ? 34 : 42, index === 4 ? 82 : 105);
  player.setSkin(getSkin());
  player.setCheckpoint(level.spawn);
  player.respawn(true);
  player.yaw = Math.PI;
  player.root.rotation.y = player.yaw;
  enemies = createEnemies(THREE, scene, level);
  collectedKeys = 0;
  runCoins = 0;
  cagePromptVisible = false;
  cageWarningShown = false;
  winTimer = 0;
  level.setCheckpoint(null);
  ui?.setBoss(null);
  ui?.setCagePrompt(false);
  ui?.setHud({ levelIndex, keys: 0, totalCoins: save.totalCoins, runCoins: 0, hearts: player.hearts, maxHearts: player.maxHearts });
  const ambience = new THREE.PointLight(level.config.accent, index === 4 ? 1.1 : 0.45, 22, 2);
  ambience.position.set(index === 4 ? 5 : -8, 7, index === 1 ? 1 : -5);
  level.root.add(ambience);
  scene.updateMatrixWorld(true);
  updateCamera(0.2, true);
}

function gameplayStart() {
  if (gameplayReported || !platform?.ysdk) return;
  platform.gameplayStart();
  gameplayReported = true;
}
function gameplayStop() {
  if (!gameplayReported) return;
  platform?.gameplayStop();
  gameplayReported = false;
}

function showMainMenu() {
  gameplayStop();
  mode = 'menu';
  pendingInput.jump = pendingInput.dash = pendingInput.pound = false;
  heldKeys.clear();
  touchMove = { x: 0, y: 0 };
  cameraDragging = false;
  ui.showMain();
}

function startLevel(index) {
  if (loadFailed) return;
  const chosen = Number(index);
  if (!Number.isInteger(chosen) || chosen < 0 || chosen > save.unlocked || chosen >= LEVEL_DEFS.length) {
    ui.toast('Сначала открой этот мир, Барни.');
    return;
  }
  sound.ensure();
  heldKeys.clear();
  touchMove = { x: 0, y: 0 };
  pendingInput.jump = pendingInput.dash = pendingInput.pound = false;
  buildLevel(chosen);
  mode = 'playing';
  ui.setMode('playing');
  ui.setHud({ levelIndex: chosen, keys: 0, totalCoins: save.totalCoins, runCoins: 0, hearts: player.hearts, maxHearts: player.maxHearts });
  ui.toast(`${LEVEL_DEFS[chosen].name} · ${level.keyHint}`, 4400);
  gameplayStart();
}

async function initializePlatform() {
  platform = new GamesPlatform();
  ui.setPlatformInfo({ available: false, device: detectDevice() });
  platformReady = platform.init().then(async (info) => {
    ui.setPlatformInfo(info);
    platform.signalReady();
    if (info.available && mode === 'playing') gameplayStart();
    if (info.cloudAvailable) {
      const cloudSave = await platform.loadCloudSave();
      if (cloudSave) {
        save = mergeSaves(save, cloudSave);
        player?.setSkin(getSkin());
        persist();
      } else if (platform.cloudReadSucceeded) {
        platform.scheduleCloudSave(save);
      }
      ui.updateSave(save);
    }
    return info;
  }).catch((error) => {
    console.info('Запуск локального режима без SDK.', error);
    const info = { available: false, device: detectDevice() };
    ui.setPlatformInfo(info);
    return info;
  });
  return platformReady;
}

async function showRewarded(kind, onReward) {
  if ((kind === 'revive' && mode !== 'gameover') || (kind === 'double' && mode !== 'victory') || (kind === 'compass' && mode !== 'playing')) return;
  const resumeMode = mode;
  ui.setRewardBusy(kind, true);
  const info = await platformReady;
  if (mode !== resumeMode) {
    ui.setRewardBusy(kind, false);
    return;
  }
  if (!info?.adsAvailable || !platform?.ysdk?.adv?.showRewardedVideo) {
    ui.setRewardBusy(kind, false);
    ui.toast(info?.available ? 'Рекламное видео сейчас недоступно. Награда не начислена.' : 'Наградное видео доступно только при запуске через Яндекс Игры.');
    return;
  }
  mode = 'ad';
  ui.setMode('ad');
  gameplayStop();
  let result = { available: false, rewarded: false };
  try {
    result = await platform.showRewardedVideo();
  } catch (error) {
    console.warn('Не удалось завершить показ наградного видео.', error);
  }
  ui.setRewardBusy(kind, false);
  mode = resumeMode;
  ui.setMode(resumeMode);
  if (resumeMode === 'playing') gameplayStart();
  if (result.rewarded) onReward();
  else if (!result.available) ui.toast('Не удалось открыть видео. Попробуй ещё раз.');
  else ui.toast('Видео нужно досмотреть до конца, чтобы получить награду.');
}

function startCompass() {
  if (mode !== 'playing') return;
  if (compassSeconds > 0) {
    ui.toast(`Компас уже активен: ${Math.ceil(compassSeconds)} сек.`);
    return;
  }
  const available = level.pickups.some((pickup) => pickup.type === 'key' && pickup.active && !pickup.collected);
  if (!available) {
    ui.toast('Все ключи уже у тебя. Ищи клетку друга!');
    return;
  }
  showRewarded('compass', () => {
    compassSeconds = 30;
    createCompassObjects();
    compassArrow.visible = true;
    compassBeam.visible = true;
    compassMarker.visible = true;
    sound.play('key');
    ui.toast('Компас светится 30 секунд — следуй за стрелкой!');
  });
}

function interactCage() {
  if (mode !== 'playing' || !level.cage) return;
  if (collectedKeys < 3) {
    ui.toast(`Клетка закрыта. Осталось найти ${3 - collectedKeys} ключа.`);
    return;
  }
  const dx = player.root.position.x - level.cage.x;
  const dz = player.root.position.z - level.cage.z;
  if (Math.hypot(dx, dz) > 4.0) {
    ui.toast('Подойди поближе к клетке.');
    return;
  }
  if (level.openCage()) {
    cagePromptVisible = false;
    ui.setCagePrompt(false);
    sound.play('win');
    ui.toast('Клетка открыта! Друг снова свободен!');
    winTimer = 1.15;
  }
}

function completeLevel() {
  if (mode !== 'playing') return;
  gameplayStop();
  mode = 'victory';
  save.completed[currentLevelIndex] = true;
  save.unlocked = Math.max(save.unlocked, Math.min(LEVEL_DEFS.length - 1, currentLevelIndex + 1));
  persist();
  sound.play('win');
  ui.showVictory(currentLevelIndex, runCoins);
  ui.updateSave(save);
}

function revive() {
  showRewarded('revive', () => {
    player.respawn(true);
    mode = 'playing';
    ui.setMode('playing');
    ui.setHud({ levelIndex: currentLevelIndex, keys: collectedKeys, totalCoins: save.totalCoins, runCoins, hearts: player.hearts, maxHearts: player.maxHearts });
    sound.play('win');
    ui.toast('Барни вернулся! Чекпоинт сохранён, HP восстановлены.');
    gameplayStart();
  });
}

function doubleCoins() {
  if (mode !== 'victory') return;
  showRewarded('double', () => {
    save.totalCoins += runCoins;
    persist();
    ui.markDoubleClaimed();
    sound.play('key');
    ui.toast(`Награда удвоена: +${runCoins} мёд-монет!`);
  });
}

function purchaseSkin(id) {
  const skin = SKINS.find((item) => item.id === id);
  if (!skin) return;
  if (save.ownedSkins.includes(id)) {
    equipSkin(id);
    return;
  }
  if (save.totalCoins < skin.price) {
    ui.toast('Пока не хватает мёд-монет. Исследуй миры ещё раз!');
    return;
  }
  save.totalCoins -= skin.price;
  save.ownedSkins.push(id);
  save.equippedSkin = id;
  persist();
  player.setSkin(skin);
  sound.play('key');
  ui.toast(`Новый образ «${skin.name}» — уже на Барни!`);
}

function equipSkin(id) {
  if (!save.ownedSkins.includes(id)) return;
  save.equippedSkin = id;
  player.setSkin(getSkin(id));
  persist();
  sound.play('click');
  ui.toast(`Образ «${getSkin(id).name}» надет.`);
}

function enterMenu() {
  showMainMenu();
  ui.updateSave(save);
}

ui = new GameUI({
  onUiClick: () => sound?.play('click'),
  onContinue: () => startLevel(Math.min(save.unlocked, LEVEL_DEFS.length - 1)),
  onSelectLevel: (index) => startLevel(index),
  onToMenu: () => enterMenu(),
  onResume: () => {
    if (mode === 'paused') {
      mode = 'playing';
      ui.setMode('playing');
      gameplayStart();
      sound.play('click');
    }
  },
  onPause: () => {
    if (mode === 'playing') {
      mode = 'paused';
      gameplayStop();
      ui.showPause();
      sound.play('click');
    }
  },
  onRevive: () => revive(),
  onDouble: () => doubleCoins(),
  onNext: () => {
    if (currentLevelIndex < LEVEL_DEFS.length - 1 && currentLevelIndex + 1 <= save.unlocked) startLevel(currentLevelIndex + 1);
  },
  onInteract: () => interactCage(),
  onCompass: () => startCompass(),
  onBuySkin: (id) => purchaseSkin(id),
  onEquipSkin: (id) => equipSkin(id),
  onSoundToggle: () => {
    save.soundEnabled = !save.soundEnabled;
    sound.setEnabled(save.soundEnabled);
    persist();
  },
  onTouchToggle: (value) => {
    save.touchEnabled = Boolean(value);
    save.touchChoiceMade = true;
    persist();
  },
  onTouchMove: (x, y) => { touchMove = { x, y }; },
  onJump: () => { pendingInput.jump = true; sound.ensure(); },
  onDash: () => { pendingInput.dash = true; sound.ensure(); },
  onPound: () => { pendingInput.pound = true; sound.ensure(); },
});

sound = createAudio(save.soundEnabled);
ui.updateSave(save);
ui.setPlatformInfo({ available: false, device: detectDevice() });

if (setupRenderer()) {
  setupScene();
  player = new Player(THREE, scene, getSkin());
  buildLevel(currentLevelIndex);
}
initializePlatform();

function handleCombatEvents(events) {
  for (const event of events) {
    if (event.type === 'bossHit') {
      sound.play('boss');
      ui.toast(`${event.enemy.name || 'Босс'} оглушён! Ещё ${event.remaining} удара.`, 1250);
    } else if (event.type === 'bossDefeated') {
      sound.play('boss');
      const bossKey = level.activateBossKey();
      if (bossKey) ui.toast('Босс повержен — забери выпавший золотой ключ!', 2800);
      else ui.toast('Страж повержен! Путь свободен.', 1800);
      for (let i = 0; i < 3; i += 1) level.spawnBonusCoin(event.position.x + (i - 1) * 0.8, event.position.y + 0.6, event.position.z + 0.25);
    } else if (event.type === 'enemyDefeated') {
      sound.play('hit');
      level.spawnBonusCoin(event.position.x, event.position.y + 0.2, event.position.z);
    } else if (event.type === 'enemyBounce') {
      sound.play('hit');
    } else if (event.type === 'bossWindup') {
      ui.toast(`${event.enemy.name || 'Босс'} готовится к рывку!`, 850);
    } else if (event.type === 'playerHurt') {
      sound.play('hurt');
      ui.toast('Осторожно! Боковое касание отнимает сердечко.', 1100);
    }
  }
  if (player.hearts <= 0 && mode === 'playing') {
    gameplayStop();
    mode = 'gameover';
    ui.showGameOver();
    sound.play('hurt');
  }
}

function collectPickups() {
  const bearCenter = player.root.position.clone();
  bearCenter.y += 0.92;
  let changed = false;
  for (const pickup of level.pickups) {
    if (!pickup.active || pickup.collected) continue;
    const dx = pickup.group.position.x - bearCenter.x;
    const dy = pickup.group.position.y - bearCenter.y;
    const dz = pickup.group.position.z - bearCenter.z;
    const range = pickup.type === 'key' ? 1.15 : 0.8;
    if (dx * dx + dy * dy + dz * dz > range * range) continue;
    pickup.collected = true;
    pickup.group.visible = false;
    if (pickup.type === 'coin') {
      runCoins += 1;
      save.totalCoins += 1;
      sound.play('coin');
      if (runCoins % 5 === 0) ui.toast(`Сладкая находка! +${runCoins} мёд-монет за этот забег.`);
    } else {
      collectedKeys += 1;
      sound.play('key');
      ui.toast(`Золотой ключ ${collectedKeys} из 3 найден!`, 1800);
      if (collectedKeys === 3) {
        sound.play('win');
        ui.toast('Все ключи собраны. Найди клетку и освободи друга!', 3200);
      }
    }
    changed = true;
  }
  if (changed) persist(false);
}

function updateCheckpoints() {
  for (const checkpoint of level.checkpoints) {
    if (checkpoint.active) continue;
    const dx = player.root.position.x - checkpoint.x;
    const dz = player.root.position.z - checkpoint.z;
    if (Math.hypot(dx, dz) < 1.85) {
      level.setCheckpoint(checkpoint);
      player.setCheckpoint(new THREE.Vector3(checkpoint.x, 0, checkpoint.z));
      sound.play('key');
      ui.toast(`Чекпоинт сохранён: ${checkpoint.label}. Нажми R, чтобы вернуться.`);
    }
  }
}

function distanceToSegmentXZ(px, pz, x1, z1, x2, z2) {
  const vx = x2 - x1;
  const vz = z2 - z1;
  const lengthSq = vx * vx + vz * vz;
  const t = lengthSq === 0 ? 0 : THREE.MathUtils.clamp(((px - x1) * vx + (pz - z1) * vz) / lengthSq, 0, 1);
  return Math.hypot(px - (x1 + vx * t), pz - (z1 + vz * t));
}

function updateHazards() {
  for (const hazard of level.hazards) {
    if (hazard.active === false || hazard.damageCooldown > 0) continue;
    let distance;
    if (hazard.type === 'laser') {
      distance = distanceToSegmentXZ(player.root.position.x, player.root.position.z, hazard.x1, hazard.z1, hazard.x2, hazard.z2);
      if (distance > 0.62 || Math.abs(player.root.position.y + 0.9 - hazard.y) > 1.3) continue;
    } else {
      distance = Math.hypot(player.root.position.x - hazard.x, player.root.position.z - hazard.z);
      if (distance > hazard.radius || Math.abs(player.root.position.y + 0.65 - hazard.y) > 2.0) continue;
    }
    const hurt = player.damage(new THREE.Vector3(hazard.x, player.root.position.y, hazard.z));
    if (hurt) {
      hazard.damageCooldown = hazard.type === 'laser' ? 1.05 : 1.35;
      sound.play('hurt');
      ui.toast(hazard.type === 'laser' ? 'Лазерный барьер! Ищи безопасный момент.' : 'Опасный пресс! Отойди от его зоны.', 1200);
      if (player.hearts <= 0) {
        gameplayStop();
        mode = 'gameover';
        ui.showGameOver();
      }
    }
  }
}

function breakNearbyCrates() {
  if (player.dashTimer <= 0) return;
  for (const crate of level.breakables) {
    if (crate.broken) continue;
    const distance = Math.hypot(player.root.position.x - crate.x, player.root.position.z - crate.z);
    if (distance < 1.18 && Math.abs(player.root.position.y) < 1.1) {
      level.breakBox(crate);
      sound.play('hit');
      ui.toast('Ящик разбит! Внутри была мёд-монета.', 1100);
    }
  }
}

function updateCagePrompt() {
  if (!level.cage || level.cage.opened || mode !== 'playing') {
    if (cagePromptVisible) ui.setCagePrompt(false);
    cagePromptVisible = false;
    return;
  }
  const distance = Math.hypot(player.root.position.x - level.cage.x, player.root.position.z - level.cage.z);
  const canOpen = collectedKeys >= 3 && distance < 4.1;
  if (canOpen !== cagePromptVisible) {
    cagePromptVisible = canOpen;
    ui.setCagePrompt(canOpen);
  }
  if (distance < 4.0 && collectedKeys < 3 && !cageWarningShown) {
    cageWarningShown = true;
    ui.toast(`Энергетический замок: ещё ${3 - collectedKeys} золотых ключа.`);
  }
  if (distance >= 5.0) cageWarningShown = false;
}

function updateCompass(dt) {
  if (compassSeconds <= 0 || !compassArrow) return;
  compassSeconds = Math.max(0, compassSeconds - dt);
  const targets = level.pickups.filter((pickup) => pickup.type === 'key' && pickup.active && !pickup.collected);
  if (!targets.length) {
    compassSeconds = 0;
    compassArrow.visible = false;
    compassBeam.visible = false;
    compassMarker.visible = false;
    return;
  }
  let target = targets[0];
  let nearest = Infinity;
  for (const item of targets) {
    const dx = item.group.position.x - player.root.position.x;
    const dz = item.group.position.z - player.root.position.z;
    const distance = dx * dx + dz * dz;
    if (distance < nearest) { nearest = distance; target = item; }
  }
  const dx = target.group.position.x - player.root.position.x;
  const dz = target.group.position.z - player.root.position.z;
  compassArrow.position.set(player.root.position.x, player.root.position.y + 2.55 + Math.sin(elapsed * 5) * 0.08, player.root.position.z);
  compassArrow.rotation.y = Math.atan2(dx, dz);
  compassArrow.rotation.z = Math.sin(elapsed * 2) * 0.06;
  compassFrom.set(player.root.position.x, player.root.position.y + 1.8, player.root.position.z);
  compassTo.set(target.group.position.x, target.group.position.y + 0.22, target.group.position.z);
  compassBeam.geometry.setFromPoints([compassFrom, compassTo]);
  compassBeam.computeLineDistances?.();
  compassMarker.position.copy(compassTo);
  compassMarker.scale.setScalar(0.86 + (Math.sin(elapsed * 5) + 1) * 0.2);
  if (compassSeconds <= 0) {
    compassArrow.visible = false;
    compassBeam.visible = false;
    compassMarker.visible = false;
  }
}

function handlePlayerEvents(events) {
  for (const event of events) {
    if (event.type === 'jump') sound.play('jump');
    else if (event.type === 'doubleJump') sound.play('double');
    else if (event.type === 'dash') {
      sound.play('dash');
      handleCombatEvents(attackEnemies(THREE, enemies, 'dash', player, level));
    } else if (event.type === 'poundStart') sound.play('hit');
    else if (event.type === 'poundImpact') {
      sound.play('hit');
      const button = level.pressButtonNear(player.root.position);
      if (button) {
        level.spawnBonusCoin(button.x - 0.42, 0.25, button.z);
        level.spawnBonusCoin(button.x + 0.42, 0.25, button.z);
        sound.play('key');
        ui.toast(button.effect === 'disable-laser' ? 'Аварийный выключатель нажат — лазер отключён! +2 монеты.' : `Большая кнопка «${button.label}» нажата! +2 монеты.`);
      }
      handleCombatEvents(attackEnemies(THREE, enemies, 'stomp', player, level));
    } else if (event.type === 'trampoline') sound.play('trampoline');
    else if (event.type === 'fell') ui.toast('Барни вернулся к чекпоинту.', 1000);
  }
}

function getMovementInput() {
  const horizontal = (heldKeys.has('KeyD') || heldKeys.has('ArrowRight') ? 1 : 0)
    - (heldKeys.has('KeyA') || heldKeys.has('ArrowLeft') ? 1 : 0)
    + touchMove.x;
  const forward = (heldKeys.has('KeyW') || heldKeys.has('ArrowUp') ? 1 : 0)
    - (heldKeys.has('KeyS') || heldKeys.has('ArrowDown') ? 1 : 0)
    + touchMove.y;
  const input = new THREE.Vector2(horizontal, forward);
  if (input.length() > 1) input.normalize();
  const forwardVector = new THREE.Vector3(-Math.sin(cameraYaw), 0, -Math.cos(cameraYaw));
  const rightVector = new THREE.Vector3(Math.cos(cameraYaw), 0, -Math.sin(cameraYaw));
  return rightVector.multiplyScalar(input.x).addScaledVector(forwardVector, input.y);
}

function updateCamera(dt, snap = false) {
  if (!camera || !player) return;
  lookTarget.set(player.root.position.x, player.root.position.y + 1.02, player.root.position.z);
  const horizontalDistance = 7.3 * Math.cos(cameraPitch);
  const verticalOffset = 7.3 * Math.sin(cameraPitch) + 0.75;
  desiredCamera.set(
    lookTarget.x + Math.sin(cameraYaw) * horizontalDistance,
    lookTarget.y + verticalOffset,
    lookTarget.z + Math.cos(cameraYaw) * horizontalDistance,
  );
  cameraDirection.copy(desiredCamera).sub(lookTarget);
  const desiredLength = cameraDirection.length();
  cameraDirection.normalize();
  if (level?.cameraObstacles?.length) {
    scene.updateMatrixWorld(true);
    raycaster.set(lookTarget, cameraDirection);
    raycaster.far = desiredLength;
    const hits = raycaster.intersectObjects(level.cameraObstacles, false);
    const wall = hits.find((hit) => hit.distance > 0.35);
    if (wall) desiredCamera.copy(lookTarget).addScaledVector(cameraDirection, Math.max(2.25, wall.distance - 0.38));
  }
  if (snap) camera.position.copy(desiredCamera);
  else camera.position.lerp(desiredCamera, 1 - Math.exp(-Math.max(0.01, dt) * 5.8));
  camera.lookAt(lookTarget);
}

function updateGame(dt) {
  const move = getMovementInput();
  const input = { move, jumpPressed: pendingInput.jump, dashPressed: pendingInput.dash, poundPressed: pendingInput.pound };
  pendingInput.jump = false;
  pendingInput.dash = false;
  pendingInput.pound = false;
  handlePlayerEvents(player.update(dt, input, level));
  const enemyEvents = updateEnemies(THREE, enemies, dt, elapsed, player, level);
  handleCombatEvents(enemyEvents);
  if (mode !== 'playing') return;

  collectPickups();
  updateCheckpoints();
  updateHazards();
  if (mode !== 'playing') return;
  breakNearbyCrates();
  updateCagePrompt();
  updateCompass(dt);
  if (winTimer > 0) {
    winTimer -= dt;
    if (winTimer <= 0) completeLevel();
  }
  hudTimer += dt;
  if (hudTimer > 0.085) {
    hudTimer = 0;
    ui.setHud({ levelIndex: currentLevelIndex, keys: collectedKeys, totalCoins: save.totalCoins, runCoins, hearts: player.hearts, maxHearts: player.maxHearts, boss: getBoss(enemies), compassSeconds });
  }
}

function pauseGame() {
  if (mode !== 'playing') return;
  mode = 'paused';
  gameplayStop();
  ui.showPause();
}

function handleKeyDown(event) {
  const code = event.code;
  if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(code)) event.preventDefault();
  sound?.ensure();
  if (mode === 'playing') {
    if (!event.repeat && code === 'Space') pendingInput.jump = true;
    if (!event.repeat && (code === 'ShiftLeft' || code === 'ShiftRight' || code === 'KeyE')) pendingInput.dash = true;
    if (!event.repeat && (code === 'KeyC' || code === 'ControlLeft' || code === 'ControlRight')) pendingInput.pound = true;
    if (!event.repeat && (code === 'KeyF' || code === 'Enter')) interactCage();
    if (!event.repeat && code === 'KeyR') {
      player.respawn(false);
      ui.toast('Возврат к последнему чекпоинту.');
    }
    if (!event.repeat && code === 'Escape') pauseGame();
  } else if (!event.repeat && code === 'Escape') {
    if (mode === 'paused') {
      mode = 'playing';
      ui.setMode('playing');
      gameplayStart();
    } else if (mode === 'menu') ui.showMain();
  }
  heldKeys.add(code);
}

function handleKeyUp(event) { heldKeys.delete(event.code); }
window.addEventListener('keydown', handleKeyDown, { passive: false });
window.addEventListener('keyup', handleKeyUp);
window.addEventListener('blur', () => {
  heldKeys.clear();
  touchMove = { x: 0, y: 0 };
  pendingInput.jump = pendingInput.dash = pendingInput.pound = false;
  cameraDragging = false;
});

document.addEventListener('visibilitychange', () => {
  if (document.hidden && mode === 'playing') pauseGame();
});
window.addEventListener('pagehide', () => {
  gameplayStop();
  platform?.flushCloudSave(save);
});

app.addEventListener('pointerdown', (event) => {
  if (mode !== 'playing') return;
  if (event.target.closest('button') || event.target.closest('.stick-area') || event.target.closest('.touch-action') || event.target.closest('.touch-use')) return;
  if (event.pointerType === 'touch' && event.clientX < window.innerWidth * 0.42) return;
  cameraDragging = true;
  cameraPointer = event.pointerId;
  lastPointer = { x: event.clientX, y: event.clientY };
  app.setPointerCapture?.(event.pointerId);
  if (event.pointerType === 'mouse') event.preventDefault();
});
app.addEventListener('pointermove', (event) => {
  if (!cameraDragging || event.pointerId !== cameraPointer) return;
  const dx = event.clientX - lastPointer.x;
  const dy = event.clientY - lastPointer.y;
  lastPointer = { x: event.clientX, y: event.clientY };
  const sensitivity = event.pointerType === 'touch' ? 0.009 : 0.0065;
  cameraYaw -= dx * sensitivity;
  cameraPitch = THREE.MathUtils.clamp(cameraPitch + dy * 0.0045, 0.06, 0.78);
});
const stopCameraDrag = (event) => {
  if (event.pointerId !== cameraPointer) return;
  cameraDragging = false;
  cameraPointer = null;
};
app.addEventListener('pointerup', stopCameraDrag);
app.addEventListener('pointercancel', stopCameraDrag);

window.addEventListener('resize', () => {
  if (!renderer || !camera) return;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  ui.setDeviceInfo(platform?.device || detectDevice(platform?.ysdk));
});

let lastTime = performance.now();
function frame(now) {
  requestAnimationFrame(frame);
  if (!renderer || !scene || !camera || !player || !level) return;
  const dt = Math.min((now - lastTime) / 1000, 0.04);
  lastTime = now;
  if (mode === 'playing' || mode === 'menu') elapsed += dt;
  if (mode === 'playing' || mode === 'menu') level.update(dt, elapsed);
  if (mode === 'playing') updateGame(dt);
  else if (mode === 'menu') player.idle?.(dt);
  updateCamera(dt);
  renderer.render(scene, camera);
  if (loadingNote && !loadingNote.classList.contains('loaded')) {
    window.setTimeout(() => loadingNote.classList.add('loaded'), 650);
  }
}
requestAnimationFrame(frame);
