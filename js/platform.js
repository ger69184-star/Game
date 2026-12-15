const SDK_URL = 'https://yandex.ru/games/sdk/v2';

export function detectDevice(ysdk = null) {
  const ua = navigator.userAgent || '';
  const sdkType = String(ysdk?.deviceInfo?.type || '').toLowerCase();
  const touch = Boolean(
    window.matchMedia?.('(pointer: coarse)').matches
    || navigator.maxTouchPoints > 0
    || /Android|iPhone|iPad|iPod|Mobile|Tablet/i.test(ua)
    || sdkType === 'mobile'
    || sdkType === 'tablet'
  );
  let type = 'desktop';
  if (sdkType.includes('tv') || /SmartTV|HbbTV|Tizen/i.test(ua)) type = 'tv';
  else if (sdkType === 'tablet' || /iPad|Tablet/i.test(ua) || (touch && Math.min(window.innerWidth, window.innerHeight) >= 700)) type = 'tablet';
  else if (touch) type = 'mobile';
  return {
    type,
    touchControls: touch,
    compact: window.innerWidth <= 650,
    orientation: window.innerWidth > window.innerHeight ? 'landscape' : 'portrait',
    language: ysdk?.environment?.i18n?.lang || navigator.language || 'ru',
  };
}

function withTimeout(promise, timeoutMs, label) {
  let timeoutId;
  const timeout = new Promise((_, reject) => {
    timeoutId = window.setTimeout(() => reject(new Error(`${label} timed out`)), timeoutMs);
  });
  return Promise.race([Promise.resolve(promise), timeout]).finally(() => window.clearTimeout(timeoutId));
}

function loadYandexSdk(timeoutMs = 7000) {
  if (window.YaGames?.init) return Promise.resolve(true);
  return new Promise((resolve) => {
    let settled = false;
    let timeoutId;
    const finish = (loaded) => {
      if (settled) return;
      settled = true;
      window.clearTimeout(timeoutId);
      resolve(Boolean(loaded && window.YaGames?.init));
    };
    timeoutId = window.setTimeout(() => finish(false), timeoutMs);
    const existing = document.querySelector(`script[src="${SDK_URL}"]`);
    if (existing) {
      existing.addEventListener('load', () => finish(true), { once: true });
      existing.addEventListener('error', () => finish(false), { once: true });
      return;
    }
    const script = document.createElement('script');
    script.src = SDK_URL;
    script.async = true;
    script.onload = () => finish(true);
    script.onerror = () => finish(false);
    document.head.appendChild(script);
  });
}

export class GamesPlatform {
  constructor() {
    this.ysdk = null;
    this.player = null;
    this.ready = false;
    this.readyRequested = false;
    this.readySignaled = false;
    this.initPromise = null;
    this.cloudSaveTimer = 0;
    this.cloudReadSucceeded = false;
    this.cloudWriteQueue = Promise.resolve();
    this.device = detectDevice();
  }

  init() {
    if (!this.initPromise) this.initPromise = this.#initialize();
    return this.initPromise;
  }

  async #initialize() {
    if (!await loadYandexSdk()) {
      this.device = detectDevice();
      return this.#getInfo();
    }
    try {
      this.ysdk = await withTimeout(window.YaGames.init(), 12000, 'Yandex Games SDK initialization');
      if (!this.ysdk) throw new Error('Yandex Games SDK returned no instance.');
      this.ready = true;
      this.device = detectDevice(this.ysdk);
      this.signalReady();
      if (typeof this.ysdk.getPlayer === 'function') {
        try {
          this.player = await withTimeout(this.ysdk.getPlayer({ scopes: false }), 5000, 'Yandex Games player initialization');
        } catch (error) {
          console.info('Yandex Games player storage is unavailable; using local save.', error);
          this.player = null;
        }
      }
      return this.#getInfo();
    } catch (error) {
      console.info('Yandex Games SDK initialization failed; using local mode.', error);
      this.ysdk = null;
      this.player = null;
      this.ready = false;
      this.device = detectDevice();
      return this.#getInfo();
    }
  }

  #getInfo() {
    return {
      available: Boolean(this.ysdk),
      adsAvailable: typeof this.ysdk?.adv?.showRewardedVideo === 'function',
      cloudAvailable: typeof this.player?.getData === 'function' && typeof this.player?.setData === 'function',
      device: this.device,
    };
  }

  signalReady() {
    this.readyRequested = true;
    if (!this.ready || this.readySignaled) return;
    try {
      this.ysdk?.features?.LoadingAPI?.ready?.();
    } catch (error) {
      console.info('LoadingAPI.ready was not accepted by the current SDK host.', error);
    }
    this.readySignaled = true;
  }

  gameplayStart() {
    try { this.ysdk?.features?.GameplayAPI?.start?.(); }
    catch (error) { console.info('GameplayAPI start skipped.', error); }
  }

  gameplayStop() {
    try { this.ysdk?.features?.GameplayAPI?.stop?.(); }
    catch (error) { console.info('GameplayAPI stop skipped.', error); }
  }

  async loadCloudSave() {
    this.cloudReadSucceeded = false;
    if (typeof this.player?.getData !== 'function') return null;
    try {
      const data = await this.player.getData();
      this.cloudReadSucceeded = true;
      const save = data?.bearKingdomSave;
      return save && typeof save === 'object' && !Array.isArray(save) ? save : null;
    } catch (error) {
      console.info('Cloud save could not be loaded.', error);
      return null;
    }
  }

  scheduleCloudSave(save) {
    if (typeof this.player?.setData !== 'function') return false;
    window.clearTimeout(this.cloudSaveTimer);
    const snapshot = JSON.parse(JSON.stringify(save));
    this.cloudSaveTimer = window.setTimeout(() => { this.#writeCloudSave(snapshot); }, 1300);
    return true;
  }

  flushCloudSave(save) {
    if (typeof this.player?.setData !== 'function') return Promise.resolve(false);
    window.clearTimeout(this.cloudSaveTimer);
    this.cloudSaveTimer = 0;
    const snapshot = JSON.parse(JSON.stringify(save));
    return this.#writeCloudSave(snapshot);
  }

  #writeCloudSave(snapshot) {
    this.cloudWriteQueue = this.cloudWriteQueue.catch(() => false).then(async () => {
      if (typeof this.player?.setData !== 'function') return false;
      try {
        await this.player.setData({ bearKingdomSave: snapshot }, true);
        return true;
      } catch (error) {
        console.info('Cloud save could not be written.', error);
        return false;
      }
    });
    return this.cloudWriteQueue;
  }

  async showRewardedVideo() {
    const showRewardedVideo = this.ysdk?.adv?.showRewardedVideo;
    if (typeof showRewardedVideo !== 'function') return { available: false, rewarded: false };
    return new Promise((resolve) => {
      let rewarded = false;
      let settled = false;
      let timeoutId;
      const finish = (available) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timeoutId);
        resolve({ available, rewarded });
      };
      timeoutId = window.setTimeout(() => finish(false), 60000);
      try {
        const result = showRewardedVideo.call(this.ysdk.adv, {
          callbacks: {
            onOpen: () => {},
            onRewarded: () => { rewarded = true; },
            onClose: () => finish(true),
            onError: (error) => {
              console.warn('Rewarded video failed.', error);
              finish(false);
            },
          },
        });
        result?.catch?.((error) => {
          console.warn('Rewarded video request rejected.', error);
          finish(false);
        });
      } catch (error) {
        console.warn('Could not open rewarded video.', error);
        finish(false);
      }
    });
  }
}
