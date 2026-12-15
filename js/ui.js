import { LEVEL_DEFS, SKINS } from './data.js';

const byId = (id) => document.getElementById(id);

export class GameUI {
  constructor(actions = {}) {
    this.actions = actions;
    this.app = byId('app');
    this.toastTimer = 0;
    this.touchEnabled = Boolean(window.matchMedia?.('(pointer: coarse)').matches || 'ontouchstart' in window);
    this.autoTouch = this.touchEnabled;
    this.touchChoiceMade = false;
    this.touchMove = { x: 0, y: 0 };
    this.stickPointer = null;
    this.save = null;
    this.currentMode = 'menu';
    this.rewardBusy = false;
    this.platformAvailable = false;
    this.adsAvailable = false;
    this.cloudAvailable = false;
    this.device = null;
    this.#bindButtons();
    this.#bindStick();
    this.#applyTouchState();
  }

  #listen(id, event, callback) {
    const element = byId(id);
    if (element) element.addEventListener(event, callback);
  }

  #click(id, callback) {
    this.#listen(id, 'click', (event) => {
      event.preventDefault();
      this.actions.onUiClick?.();
      callback(event);
    });
  }

  #bindButtons() {
    this.#click('brand-home', () => this.actions.onToMenu?.());
    this.#click('continue-btn', () => this.actions.onContinue?.());
    this.#click('worlds-btn', () => this.showWorlds());
    this.#click('shop-btn', () => this.showShop());
    this.#click('resume-btn', () => this.actions.onResume?.());
    this.#click('pause-open-btn', () => this.actions.onPause?.());
    this.#click('pause-menu-btn', () => this.actions.onToMenu?.());
    this.#click('revive-btn', () => this.actions.onRevive?.());
    this.#click('defeat-menu-btn', () => this.actions.onToMenu?.());
    this.#click('double-btn', () => this.actions.onDouble?.());
    this.#click('next-btn', () => this.actions.onNext?.());
    this.#click('victory-menu-btn', () => this.actions.onToMenu?.());
    this.#click('free-friend-btn', () => this.actions.onInteract?.());
    this.#click('compass-btn', () => this.actions.onCompass?.());
    this.#click('sound-toggle', () => this.actions.onSoundToggle?.());
    this.#click('touch-toggle', () => {
      this.touchChoiceMade = true;
      this.touchEnabled = !this.touchEnabled;
      this.#applyTouchState();
      this.actions.onTouchToggle?.(this.touchEnabled);
    });
    document.querySelectorAll('[data-action="menu"]').forEach((button) => {
      button.addEventListener('click', (event) => {
        event.preventDefault();
        this.actions.onUiClick?.();
        this.showMain();
      });
    });

    this.#listen('touch-jump', 'pointerdown', (event) => { event.preventDefault(); this.actions.onJump?.(); });
    this.#listen('touch-dash', 'pointerdown', (event) => { event.preventDefault(); this.actions.onDash?.(); });
    this.#listen('touch-pound', 'pointerdown', (event) => { event.preventDefault(); this.actions.onPound?.(); });
    this.#listen('touch-use', 'pointerdown', (event) => { event.preventDefault(); this.actions.onInteract?.(); });

    byId('world-cards')?.addEventListener('click', (event) => {
      const card = event.target.closest('[data-level]');
      if (!card) return;
      this.actions.onUiClick?.();
      const levelIndex = Number(card.dataset.level);
      if (card.classList.contains('locked')) {
        this.toast('Сначала спаси друга в предыдущем мире.');
        return;
      }
      this.actions.onSelectLevel?.(levelIndex);
    });
    byId('skin-cards')?.addEventListener('click', (event) => {
      const button = event.target.closest('[data-skin-action]');
      if (!button) return;
      this.actions.onUiClick?.();
      const skinId = button.dataset.skin;
      if (button.dataset.skinAction === 'equip') this.actions.onEquipSkin?.(skinId);
      else this.actions.onBuySkin?.(skinId);
    });
  }

  #bindStick() {
    const area = byId('stick-area');
    const knob = byId('stick-knob');
    if (!area || !knob) return;
    const maxRadius = 38;
    const move = (event) => {
      if (this.stickPointer !== event.pointerId) return;
      const rect = area.getBoundingClientRect();
      const dx = event.clientX - (rect.left + rect.width / 2);
      const dy = event.clientY - (rect.top + rect.height / 2);
      const length = Math.hypot(dx, dy);
      const scale = length > maxRadius ? maxRadius / length : 1;
      const x = dx * scale;
      const y = dy * scale;
      knob.style.transform = `translate(calc(-50% + ${x}px), calc(-50% + ${y}px))`;
      this.touchMove = { x: x / maxRadius, y: -y / maxRadius };
      this.actions.onTouchMove?.(this.touchMove.x, this.touchMove.y);
    };
    const finish = (event) => {
      if (this.stickPointer !== event.pointerId) return;
      this.stickPointer = null;
      this.touchMove = { x: 0, y: 0 };
      knob.style.transform = 'translate(-50%, -50%)';
      this.actions.onTouchMove?.(0, 0);
    };
    area.addEventListener('pointerdown', (event) => {
      event.preventDefault();
      this.stickPointer = event.pointerId;
      area.setPointerCapture?.(event.pointerId);
      move(event);
    });
    area.addEventListener('pointermove', move);
    area.addEventListener('pointerup', finish);
    area.addEventListener('pointercancel', finish);
  }

  #applyTouchState() {
    byId('touch-controls')?.classList.toggle('enabled', this.touchEnabled && this.currentMode === 'playing');
    const touchButton = byId('touch-toggle');
    if (touchButton) {
      touchButton.classList.toggle('active-toggle', this.touchEnabled);
      touchButton.setAttribute('aria-label', this.touchEnabled ? 'Выключить сенсорное управление' : 'Включить сенсорное управление');
    }
  }

  setMode(mode) {
    this.currentMode = mode;
    this.app?.classList.toggle('is-playing', mode === 'playing' || mode === 'paused' || mode === 'gameover' || mode === 'victory' || mode === 'ad');
    byId('hud')?.classList.toggle('hidden', mode !== 'playing');
    if (mode !== 'playing') this.setCagePrompt(false);
    this.#applyTouchState();
    if (mode === 'playing') this.hideScreens();
  }

  hideScreens() {
    document.querySelectorAll('.screen').forEach((screen) => screen.classList.remove('active-screen'));
  }

  showMain() {
    this.setMode('menu');
    this.hideScreens();
    byId('main-menu')?.classList.add('active-screen');
    this.setCagePrompt(false);
  }

  showWorlds() {
    if (!this.save) return;
    this.renderWorlds(this.save);
    this.hideScreens();
    byId('world-screen')?.classList.add('active-screen');
  }

  showShop() {
    if (!this.save) return;
    this.renderSkins(this.save);
    this.hideScreens();
    byId('shop-screen')?.classList.add('active-screen');
  }

  showPause() {
    this.setMode('paused');
    this.hideScreens();
    byId('pause-screen')?.classList.add('active-screen');
  }

  showGameOver() {
    this.setMode('gameover');
    this.hideScreens();
    byId('gameover-screen')?.classList.add('active-screen');
  }

  showVictory(levelIndex, runCoins) {
    this.setMode('victory');
    this.hideScreens();
    byId('victory-screen')?.classList.add('active-screen');
    const isFinal = levelIndex >= LEVEL_DEFS.length - 1;
    const level = LEVEL_DEFS[levelIndex] || LEVEL_DEFS[0];
    byId('victory-kicker').textContent = isFinal ? 'ЗОЛОТОЙ УЛЕЙ ВЕРНУЛСЯ ДОМОЙ' : `ГЛАВА ${String(levelIndex + 1).padStart(2, '0')} ПРОЙДЕНА`;
    byId('victory-title').innerHTML = isFinal ? 'Королевство<br /><em>спасено!</em>' : 'Ты герой,<br /><em>Барни!</em>';
    byId('victory-copy').textContent = level.victoryText || 'Друг свободен, а путь в следующий мир теперь открыт.';
    byId('victory-coins').textContent = String(runCoins);
    byId('next-btn').classList.toggle('hidden', isFinal);
    byId('double-btn').disabled = false;
    byId('double-btn').classList.remove('claimed');
    byId('double-note').textContent = this.adsAvailable
      ? 'Награда за просмотр видео · Яндекс Игры'
      : this.platformAvailable ? 'Наградное видео сейчас недоступно в этой среде.' : 'Наградное видео доступно при запуске через Яндекс Игры.';
    byId('double-note').classList.remove('hidden');
  }

  setRewardBusy(kind, busy) {
    const button = byId(kind === 'revive' ? 'revive-btn' : kind === 'double' ? 'double-btn' : 'compass-btn');
    if (!button) return;
    button.disabled = busy;
    button.classList.toggle('is-loading', busy);
    button.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  markDoubleClaimed() {
    const button = byId('double-btn');
    button.disabled = true;
    button.classList.add('claimed');
    button.querySelector('span').textContent = 'Монеты удвоены ✓';
    byId('double-note').textContent = 'Бонус добавлен в копилку.';
  }

  setSound(enabled) {
    const button = byId('sound-toggle');
    if (!button) return;
    button.textContent = enabled ? '♫' : '♪';
    button.classList.toggle('muted', !enabled);
    button.setAttribute('aria-label', enabled ? 'Выключить звук' : 'Включить звук');
  }

  setDeviceInfo(device) {
    if (!device) return;
    this.device = device;
    this.autoTouch = Boolean(device.touchControls);
    document.documentElement.dataset.device = device.type || 'desktop';
    document.documentElement.dataset.orientation = device.orientation || 'portrait';
    if (!this.touchChoiceMade) this.touchEnabled = this.autoTouch;
    this.#applyTouchState();
  }

  setPlatformInfo(info) {
    this.platformAvailable = Boolean(info?.available);
    this.adsAvailable = Boolean(info?.adsAvailable);
    this.cloudAvailable = Boolean(info?.cloudAvailable);
    this.setDeviceInfo(info?.device);
    document.documentElement.dataset.platform = this.platformAvailable ? 'yandex-games' : 'web';
    document.documentElement.dataset.storage = this.cloudAvailable ? 'cloud' : 'local';
    const note = this.adsAvailable
      ? 'Награда за просмотр видео · Яндекс Игры'
      : this.platformAvailable ? 'Наградное видео сейчас недоступно в этой среде.' : 'Наградное видео доступно при запуске через Яндекс Игры.';
    document.querySelectorAll('.ad-note').forEach((element) => { element.textContent = note; });
    const deviceLabel = this.device?.touchControls ? 'СЕНСОРНОЕ УПРАВЛЕНИЕ' : 'КЛАВИАТУРА И МЫШЬ';
    const storageLabel = this.cloudAvailable ? 'ОБЛАЧНОЕ СОХРАНЕНИЕ · ЯНДЕКС ИГРЫ' : 'ЛОКАЛЬНОЕ СОХРАНЕНИЕ · ЭТОТ БРАУЗЕР';
    const status = byId('platform-status');
    if (status) {
      status.textContent = `${deviceLabel} · ${storageLabel}`;
      status.title = `Устройство определено автоматически: ${this.device?.type || 'desktop'}.`;
    }
  }

  updateCurrency(totalCoins) {
    byId('menu-coins').textContent = String(totalCoins || 0);
    byId('shop-coins').textContent = String(totalCoins || 0);
  }

  updateSave(save) {
    this.save = save;
    byId('menu-coins').textContent = String(save.totalCoins || 0);
    byId('shop-coins').textContent = String(save.totalCoins || 0);
    const completedCount = save.completed.filter(Boolean).length;
    const lastUnlocked = Math.min(save.unlocked || 0, LEVEL_DEFS.length - 1);
    byId('save-world-name').textContent = LEVEL_DEFS[lastUnlocked].name;
    const romanChapters = ['I', 'II', 'III', 'IV', 'V'];
    if (byId('story-chapter')) byId('story-chapter').textContent = `ГЛАВА ${romanChapters[lastUnlocked] || String(lastUnlocked + 1)}`;
    if (byId('story-target')) byId('story-target').textContent = `ТВОЯ ЦЕЛЬ · ${LEVEL_DEFS[lastUnlocked].shortName.toUpperCase()}`;
    byId('save-progress').textContent = completedCount
      ? `${completedCount} ИЗ ${LEVEL_DEFS.length} МИРОВ ПРОЙДЕНО · МИР ${String(lastUnlocked + 1).padStart(2, '0')}`
      : `МИР ${String(lastUnlocked + 1).padStart(2, '0')} · ${save.totalCoins ? 'ПРОДОЛЖАЙ ПРИКЛЮЧЕНИЕ' : 'НОВОЕ ПРИКЛЮЧЕНИЕ'}`;
    document.querySelectorAll('#save-bars i').forEach((bar, index) => bar.classList.toggle('filled', index < (save.unlocked || 0) + 1));
    this.setSound(save.soundEnabled !== false);
    if (!this.touchChoiceMade) this.touchChoiceMade = Boolean(save.touchChoiceMade);
    this.touchEnabled = this.touchChoiceMade ? Boolean(save.touchEnabled) : this.autoTouch;
    this.#applyTouchState();
    this.renderWorlds(save);
    this.renderSkins(save);
  }

  renderWorlds(save) {
    const container = byId('world-cards');
    if (!container) return;
    container.innerHTML = LEVEL_DEFS.map((level, index) => {
      const unlocked = index <= (save.unlocked || 0);
      const complete = Boolean(save.completed[index]);
      const status = complete ? 'СПАСЁН' : unlocked ? 'ОТКРЫТ' : 'ЗАКРЫТ';
      const count = complete ? 'МИР ПРОЙДЕН' : unlocked ? 'СОБЕРИ 3 КЛЮЧА' : 'ОТКРОЕТСЯ ПОЗЖЕ';
      const marks = [0, 1, 2].map((i) => `<i class="${complete ? 'filled' : ''}"></i>`).join('');
      return `<button class="world-card ${unlocked ? '' : 'locked'}" data-level="${index}" style="--world-color:${level.color}" ${unlocked ? '' : 'aria-disabled="true"'}>
        <span class="world-card-top"><small>МИР ${String(index + 1).padStart(2, '0')} / ${String(LEVEL_DEFS.length).padStart(2, '0')}</small><span class="world-status">${status}</span></span>
        <span class="world-card-art" aria-hidden="true">${unlocked ? level.icon : '🔒'}</span>
        <span><h3>${level.name}</h3><p>${level.cardText}</p></span>
        <span class="world-card-bottom"><span>${count}</span><span class="key-dots">${marks}</span></span>
      </button>`;
    }).join('');
  }

  renderSkins(save) {
    const container = byId('skin-cards');
    if (!container) return;
    container.innerHTML = SKINS.map((skin) => {
      const owned = save.ownedSkins.includes(skin.id);
      const equipped = save.equippedSkin === skin.id;
      const action = owned ? 'equip' : 'buy';
      const label = equipped ? 'НАДЕТО' : owned ? 'НАДЕТЬ' : `КУПИТЬ · ✦ ${skin.price}`;
      const buttonClass = equipped ? 'button button-primary' : owned ? 'button button-glass' : 'button button-gold';
      const disabled = equipped || (!owned && save.totalCoins < skin.price);
      return `<article class="skin-card ${equipped ? 'equipped' : ''}" style="--skin-color:${skin.color}">
        <span class="shop-card-flag">${equipped ? 'СЕЙЧАС НА БАРНИ' : skin.label}</span>
        <div class="skin-avatar" aria-hidden="true">🐻</div>
        <h3>${skin.name}</h3><p>${skin.description}</p>
        <button class="${buttonClass}" data-skin-action="${action}" data-skin="${skin.id}" ${disabled ? 'disabled' : ''}><span>${label}</span></button>
      </article>`;
    }).join('');
  }

  setHud({ levelIndex, keys = 0, totalCoins = 0, runCoins = 0, hearts = 3, maxHearts = 3, boss = null, compassSeconds = 0 } = {}) {
    const level = LEVEL_DEFS[levelIndex] || LEVEL_DEFS[0];
    byId('hud-world-index').textContent = String(levelIndex + 1).padStart(2, '0');
    byId('hud-world-name').textContent = level.name;
    byId('hud-objective').textContent = keys >= 3 ? 'Доберись до клетки друга' : 'Найди 3 золотых ключа';
    byId('hud-keys').textContent = String(keys);
    byId('hud-total-coins').textContent = String(totalCoins);
    byId('hud-run-coins').textContent = `+${runCoins} ЭТОТ ЗАБЕГ`;
    const heartContainer = byId('health-row');
    if (heartContainer.dataset.count !== `${hearts}-${maxHearts}`) {
      heartContainer.dataset.count = `${hearts}-${maxHearts}`;
      heartContainer.innerHTML = Array.from({ length: maxHearts }, (_, index) => `<span class="heart ${index >= hearts ? 'empty' : ''}" aria-hidden="true">♥</span>`).join('');
    }
    document.querySelectorAll('#key-dots i').forEach((dot, index) => dot.classList.toggle('filled', index < keys));
    this.setBoss(boss);
    const compassButton = byId('compass-btn');
    compassButton?.classList.toggle('compass-active', compassSeconds > 0);
    const compassLabel = compassButton?.querySelector('span:last-child');
    if (compassLabel) compassLabel.innerHTML = compassSeconds > 0 ? `Компас<br /><small>${Math.ceil(compassSeconds)} сек.</small>` : 'Компас<br /><small>к ключу</small>';
  }

  setBoss(boss) {
    const meter = byId('boss-meter');
    if (!boss) {
      meter?.classList.add('hidden');
      return;
    }
    meter?.classList.remove('hidden');
    byId('boss-name').textContent = boss.name || 'СТРАЖ';
    byId('boss-hp-count').textContent = `${boss.hp} / ${boss.maxHp}`;
    byId('boss-hp-fill').style.width = `${Math.max(0, boss.hp / boss.maxHp) * 100}%`;
  }

  setCagePrompt(visible) {
    byId('cage-action')?.classList.toggle('hidden', !visible);
    byId('touch-use')?.classList.toggle('hidden', !visible);
  }

  toast(message, duration = 2400) {
    const element = byId('hint-toast');
    if (!element) return;
    element.textContent = message;
    element.classList.add('visible');
    window.clearTimeout(this.toastTimer);
    this.toastTimer = window.setTimeout(() => element.classList.remove('visible'), duration);
  }

  setTouchMove(x, y) {
    this.touchMove = { x, y };
  }

  get touchInput() {
    return { ...this.touchMove };
  }
}
