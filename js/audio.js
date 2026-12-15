export function createAudio(initiallyEnabled = true) {
  let context = null;
  let enabled = Boolean(initiallyEnabled);

  function ensureContext() {
    if (!enabled) return null;
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) return null;
    if (!context) context = new AudioContextClass();
    if (context.state === 'suspended') context.resume().catch(() => {});
    return context;
  }

  function note(frequency, duration = 0.12, wave = 'sine', volume = 0.06, delay = 0, endFrequency = null) {
    const audio = ensureContext();
    if (!audio) return;
    const start = audio.currentTime + delay;
    const oscillator = audio.createOscillator();
    const gain = audio.createGain();
    const filter = audio.createBiquadFilter();
    oscillator.type = wave;
    oscillator.frequency.setValueAtTime(frequency, start);
    if (endFrequency) oscillator.frequency.exponentialRampToValueAtTime(Math.max(25, endFrequency), start + duration);
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(4200, start);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, volume), start + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    oscillator.connect(filter);
    filter.connect(gain);
    gain.connect(audio.destination);
    oscillator.start(start);
    oscillator.stop(start + duration + 0.025);
    oscillator.onended = () => {
      oscillator.disconnect();
      filter.disconnect();
      gain.disconnect();
    };
  }

  function play(name = 'click') {
    if (!enabled) return;
    switch (name) {
      case 'jump':
        note(390, 0.1, 'triangle', 0.045, 0, 660);
        break;
      case 'double':
        note(470, 0.11, 'triangle', 0.05, 0, 760);
        note(690, 0.14, 'sine', 0.035, 0.07, 920);
        break;
      case 'coin':
        note(740, 0.085, 'sine', 0.04, 0, 1040);
        note(1050, 0.11, 'sine', 0.03, 0.045, 1370);
        break;
      case 'key':
        note(523.25, 0.3, 'triangle', 0.055, 0);
        note(659.25, 0.35, 'triangle', 0.05, 0.08);
        note(783.99, 0.45, 'sine', 0.045, 0.16);
        note(1046.5, 0.6, 'sine', 0.035, 0.25);
        break;
      case 'dash':
        note(220, 0.15, 'sawtooth', 0.028, 0, 95);
        note(350, 0.09, 'triangle', 0.035, 0.035, 170);
        break;
      case 'hit':
        note(170, 0.11, 'square', 0.035, 0, 80);
        break;
      case 'hurt':
        note(250, 0.22, 'sawtooth', 0.045, 0, 75);
        note(120, 0.18, 'triangle', 0.035, 0.04, 60);
        break;
      case 'boss':
        note(180, 0.18, 'square', 0.05, 0, 100);
        note(540, 0.2, 'triangle', 0.045, 0.08, 260);
        break;
      case 'trampoline':
        note(260, 0.14, 'sine', 0.035, 0, 520);
        note(520, 0.16, 'triangle', 0.035, 0.06, 780);
        break;
      case 'win':
        [523.25, 659.25, 783.99, 1046.5].forEach((freq, index) => note(freq, 0.46, index === 3 ? 'sine' : 'triangle', 0.05, index * 0.1));
        break;
      case 'click':
      default:
        note(480, 0.055, 'sine', 0.024, 0, 600);
        break;
    }
  }

  return {
    play,
    ensure: ensureContext,
    setEnabled(value) {
      enabled = Boolean(value);
      if (enabled) ensureContext();
    },
    get enabled() { return enabled; },
  };
}
