import { DEFAULT_SAVE, LEGACY_SAVE_KEY, LEVEL_DEFS, SAVE_KEY, SKINS } from './data.js';

export function freshSave() {
  return {
    ...DEFAULT_SAVE,
    completed: [...DEFAULT_SAVE.completed],
    ownedSkins: [...DEFAULT_SAVE.ownedSkins],
  };
}

export function normalizeSave(saved, legacy = false) {
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return freshSave();
  const completed = Array.from({ length: LEVEL_DEFS.length }, (_, index) => Boolean(saved.completed?.[index]));
  const unlockedValue = Number(saved.unlocked);
  let unlocked = Number.isFinite(unlockedValue) ? Math.max(0, Math.floor(unlockedValue)) : 0;
  const coinValue = Number(saved.totalCoins);
  const timestampValue = Number(saved.updatedAt);
  if (legacy) {
    // v1 had Valley, Desert, Factory. Move Factory's completion to the new final chapter.
    const factoryCompleted = Boolean(saved.completed?.[2]);
    completed[2] = false;
    completed[3] = false;
    completed[4] = factoryCompleted;
    if (factoryCompleted || unlocked >= 2) unlocked = LEVEL_DEFS.length - 1;
    else unlocked = Math.min(unlocked, 1);
  }
  const result = {
    ...freshSave(),
    ...saved,
    completed,
    ownedSkins: Array.isArray(saved.ownedSkins) ? [...new Set(['bear', ...saved.ownedSkins])] : ['bear'],
    unlocked: Math.max(0, Math.min(LEVEL_DEFS.length - 1, unlocked)),
    totalCoins: Number.isFinite(coinValue) ? Math.max(0, Math.floor(coinValue)) : 0,
    updatedAt: Number.isFinite(timestampValue) ? Math.max(0, Math.floor(timestampValue)) : 0,
    soundEnabled: saved.soundEnabled !== false,
    touchEnabled: Boolean(saved.touchEnabled),
    touchChoiceMade: Boolean(saved.touchChoiceMade),
  };
  if (!SKINS.some((skin) => skin.id === result.equippedSkin && result.ownedSkins.includes(skin.id))) result.equippedSkin = 'bear';
  return result;
}

export function loadSave(storage = undefined) {
  try {
    const store = storage ?? globalThis.localStorage;
    if (!store) return freshSave();
    const current = store.getItem(SAVE_KEY);
    const legacy = !current && store.getItem(LEGACY_SAVE_KEY);
    const serialized = current || legacy;
    if (!serialized) return freshSave();
    const migrated = normalizeSave(JSON.parse(serialized), Boolean(legacy));
    if (legacy) {
      try { store.setItem(SAVE_KEY, JSON.stringify(migrated)); }
      catch (error) { console.warn('Не удалось записать перенесённое сохранение, но данные загружены в эту сессию.', error); }
    }
    return migrated;
  } catch (error) {
    console.warn('Не удалось прочитать сохранение, будет создано новое.', error);
    return freshSave();
  }
}

export function mergeSaves(localSave, cloudRaw) {
  const local = normalizeSave(localSave);
  const cloud = normalizeSave(cloudRaw);
  const localTime = Number(local.updatedAt) || 0;
  const cloudTime = Number(cloud.updatedAt) || 0;
  const newest = cloudTime > localTime ? cloud : local;
  const coins = localTime || cloudTime ? newest.totalCoins : Math.max(local.totalCoins, cloud.totalCoins);
  return normalizeSave({
    ...newest,
    unlocked: Math.max(local.unlocked, cloud.unlocked),
    completed: local.completed.map((value, index) => value || cloud.completed[index]),
    ownedSkins: [...new Set([...local.ownedSkins, ...cloud.ownedSkins])],
    equippedSkin: newest.equippedSkin,
    totalCoins: coins,
    updatedAt: Math.max(localTime, cloudTime),
  });
}
