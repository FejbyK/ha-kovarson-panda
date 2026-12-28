/**
 * Kovarson Panda Custom Lovelace Card
 * Zero-dependency Home Assistant dashboard card mirroring the physical front panel.
 *
 * Automatic installation (HA Add-on default, auto_install_card: true):
 *   The add-on copies this file to /config/www/kovarson_panda/kovarson-panda-card.js
 *   and registers the Lovelace resource automatically on startup.
 *
 * Manual installation (YAML resource mode / standalone Docker):
 *   1. Copy this file to /config/www/kovarson_panda/kovarson-panda-card.js
 *   2. Add Lovelace resource /local/kovarson_panda/kovarson-panda-card.js (type: JavaScript Module)
 *   3. Add card: type: custom:kovarson-panda-card
 */

const PANDA_SEG_MAP = {
    "0": "abcdef",
    "1": "bc",
    "2": "abged",
    "3": "abgcd",
    "4": "fgbc",
    "5": "afgcd",
    "6": "afgedc",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
    "-": "g",
    " ": "",
};

const PANDA_SEG_POLYS = {
    a: "4,0 18,0 15.2,3 6.8,3",
    b: "18.5,0.8 20.8,3 19.6,13.4 17.2,14.6 15.5,12.8 16.5,3.6",
    c: "17.2,15.9 19.1,17.2 17.9,27.8 15.3,29.8 14,27 14.7,17.7",
    d: "4,27.5 13.2,27.5 14.2,30.5 2,30.5",
    e: "2.4,16.2 4.7,17.7 3.6,27.1 1,28.8 0.3,27.3 1.6,17.2",
    f: "3.6,1 6.2,3.6 5.1,12.8 2.5,14.5 1,13.1 2.2,3",
    g: "3.6,13.8 15.5,13.8 16.8,15.25 15.1,16.7 3.3,16.7 2,15.25",
};

const PANDA_LED_BITS = {
    podavac: 0x01,
    ventilator: 0x02,
    cerpadlo: 0x04,
    cerpadlo_tuv: 0x08,
    cerpadlo_podlahovky: 0x10,
    cerpadlo_cirkulace: 0x20,
    pokojovy_termostat: 0x40,
    alarm_dioda: 0x80,
};

const PANDA_LED_IDS = [
    "podavac",
    "ventilator",
    "cerpadlo",
    "cerpadlo_podlahovky",
    "cerpadlo_tuv",
    "cerpadlo_cirkulace",
    "pokojovy_termostat",
    "alarm",
];

const PANDA_RED_LEDS = new Set(["pokojovy_termostat", "alarm"]);

const PANDA_BUTTON_ICONS = {
    sipka_nahoru: "mdi:arrow-up-bold",
    sipka_dolu: "mdi:arrow-down-bold",
    zpet: "mdi:home",
    enter: "mdi:keyboard-return",
    zmena_rezimu: "mdi:tune",
    zap_vyp: "mdi:power",
};

const PANDA_BUTTON_SUFFIXES = {
    sipka_nahoru: /sipka_nahoru|arrow_up|up$/,
    sipka_dolu: /sipka_dolu|arrow_down|down$/,
    zpet: /zpet|back|home$/,
    enter: /enter|ok$/,
    zmena_rezimu: /zmena_rezimu|change_mode|mode$/,
    zap_vyp: /zap_vyp|power$/,
};

const PANDA_CARD_TEMPLATE = `
<style>
  :host {
    display: block;
  }
  ha-card {
    background: transparent;
    border: none;
    box-shadow: none;
    padding: 0;
    overflow: visible;
    position: relative;
  }
  * { box-sizing: border-box; }
  .stage {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    filter: drop-shadow(0 12px 24px rgba(0, 0, 0, 0.45));
    user-select: none;
    position: relative;
  }
  svg#panda-unit {
    width: 100%;
    height: auto;
    display: block;
  }
  .lcd-wrap {
    width: 100%;
    height: 100%;
    border-radius: 5px;
    padding: 10px 12px;
    background:
      linear-gradient(155deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0.03) 34%, rgba(0,0,0,0.12) 100%),
      repeating-linear-gradient(0deg, rgba(0,0,0,0.045) 0px, rgba(0,0,0,0.045) 1px, transparent 1px, transparent 3px),
      repeating-linear-gradient(90deg, rgba(0,0,0,0.03) 0px, rgba(0,0,0,0.03) 1px, transparent 1px, transparent 3px),
      radial-gradient(ellipse at 50% 50%, #9bd8ff 0%, #6cc0f7 68%, #4da3e0 100%);
    box-shadow: inset 0 4px 12px rgba(0,0,0,0.48), inset 0 -2px 6px rgba(0,0,0,0.24);
    color: #091c2e;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", "Courier New", monospace;
    font-weight: 700;
    font-size: 16.5px;
    line-height: 1.38;
    letter-spacing: 0.4px;
    white-space: pre;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    justify-content: center;
    text-shadow: 0.6px 0.8px 0 rgba(9, 28, 46, 0.22);
    transition: background 0.25s ease, color 0.25s ease;
  }
  .lcd-wrap.offline {
    background:
      linear-gradient(155deg, rgba(255,255,255,0.08) 0%, rgba(0,0,0,0.18) 100%),
      radial-gradient(ellipse at 50% 50%, #465461 0%, #333e49 75%, #252e36 100%);
    color: rgba(15, 25, 35, 0.35);
  }
  .lcd-wrap.edit {
    background:
      linear-gradient(155deg, rgba(255,255,255,0.20) 0%, rgba(255,255,255,0.02) 34%, rgba(0,0,0,0.14) 100%),
      repeating-linear-gradient(0deg, rgba(0,0,0,0.04) 0px, rgba(0,0,0,0.04) 1px, transparent 1px, transparent 3px),
      repeating-linear-gradient(90deg, rgba(0,0,0,0.03) 0px, rgba(0,0,0,0.03) 1px, transparent 1px, transparent 3px),
      radial-gradient(ellipse at 50% 50%, #52cc78 0%, #37ad5d 68%, #268745 100%);
    color: #0b2412;
  }
  .lcd-wrap.alarm {
    background:
      linear-gradient(155deg, rgba(255,255,255,0.18) 0%, rgba(255,255,255,0.02) 34%, rgba(0,0,0,0.16) 100%),
      repeating-linear-gradient(0deg, rgba(0,0,0,0.045) 0px, rgba(0,0,0,0.045) 1px, transparent 1px, transparent 3px),
      radial-gradient(ellipse at 50% 50%, #ec6a5c 0%, #cf4336 70%, #a52d22 100%);
    color: #290705;
  }
  .lcd-line {
    height: 1.38em;
    overflow: hidden;
    text-overflow: clip;
  }
  .hw-btn {
    cursor: pointer;
    transform-box: fill-box;
    transform-origin: center;
    transition: transform 0.06s ease, filter 0.12s ease;
  }
  .hw-btn:hover { filter: brightness(1.06); }
  .hw-btn:active { transform: translateY(1.4px) scale(0.975); filter: brightness(0.93); }
  .hw-btn.locked { cursor: not-allowed; }
  .seg-off { fill: rgba(58, 22, 22, 0.22); }
  .seg-on {
    fill: #ff2b1f;
    filter: url(#seg-glow);
  }
  .led-dome { transition: fill 0.15s ease, filter 0.15s ease; }
  .led-dome.on { filter: url(#led-glow); }
  .toast {
    position: absolute;
    bottom: 12px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(24, 16, 16, 0.94);
    border: 1px solid rgba(220, 60, 50, 0.55);
    color: #ffe3e3;
    padding: 7px 14px;
    border-radius: 999px;
    font-size: 12.5px;
    max-width: 92%;
    text-align: center;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s ease;
    z-index: 5;
  }
  .toast.show { opacity: 1; }
</style>
<ha-card>
  <div class="stage">
    <svg id="panda-unit" viewBox="0 0 820 470" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Kovarson Panda">
      <defs>
        <filter id="chassis-grain" x="0%" y="0%" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency="0.95" numOctaves="2" stitchTiles="stitch" result="noise"/>
          <feColorMatrix type="saturate" values="0" in="noise" result="gray"/>
          <feComponentTransfer in="gray" result="alpha">
            <feFuncA type="linear" slope="0.08"/>
          </feComponentTransfer>
          <feBlend in="SourceGraphic" in2="alpha" mode="overlay"/>
        </filter>
        <linearGradient id="metal-top" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#4e5054"/>
          <stop offset="35%" stop-color="#3a3c40"/>
          <stop offset="100%" stop-color="#27292c"/>
        </linearGradient>
        <linearGradient id="metal-front" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#333538"/>
          <stop offset="15%" stop-color="#26282b"/>
          <stop offset="85%" stop-color="#1d1f22"/>
          <stop offset="100%" stop-color="#141517"/>
        </linearGradient>
        <linearGradient id="bezel-grad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#767a80"/>
          <stop offset="14%" stop-color="#5d6166"/>
          <stop offset="52%" stop-color="#4e5156"/>
          <stop offset="88%" stop-color="#3e4145"/>
          <stop offset="100%" stop-color="#2f3235"/>
        </linearGradient>
        <linearGradient id="bezel-inner" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2d3033"/>
          <stop offset="100%" stop-color="#595d62"/>
        </linearGradient>
        <linearGradient id="face-white" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#f2f0e9"/>
          <stop offset="60%" stop-color="#e7e4dc"/>
          <stop offset="100%" stop-color="#dad6cc"/>
        </linearGradient>
        <linearGradient id="face-red" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#ef5033"/>
          <stop offset="55%" stop-color="#e13c22"/>
          <stop offset="100%" stop-color="#c62c17"/>
        </linearGradient>
        <linearGradient id="btn-face" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#f7f5f0"/>
          <stop offset="65%" stop-color="#e4e0d8"/>
          <stop offset="100%" stop-color="#ccc7be"/>
        </linearGradient>
        <radialGradient id="screw-grad" cx="35%" cy="30%" r="70%">
          <stop offset="0%" stop-color="#ffffff"/>
          <stop offset="45%" stop-color="#c8ccd0"/>
          <stop offset="100%" stop-color="#6c7075"/>
        </radialGradient>
        <radialGradient id="cap-grad" cx="35%" cy="30%" r="75%">
          <stop offset="0%" stop-color="#3c3f44"/>
          <stop offset="70%" stop-color="#212326"/>
          <stop offset="100%" stop-color="#141618"/>
        </radialGradient>
        <radialGradient id="led-off-grad" cx="35%" cy="32%" r="70%">
          <stop offset="0%" stop-color="#6d5250"/>
          <stop offset="60%" stop-color="#45302f"/>
          <stop offset="100%" stop-color="#281a1a"/>
        </radialGradient>
        <radialGradient id="led-on-red" cx="38%" cy="35%" r="65%">
          <stop offset="0%" stop-color="#fff0e0"/>
          <stop offset="32%" stop-color="#ff5a36"/>
          <stop offset="72%" stop-color="#e61f12"/>
          <stop offset="100%" stop-color="#9e0e08"/>
        </radialGradient>
        <radialGradient id="led-off-blue" cx="35%" cy="32%" r="70%">
          <stop offset="0%" stop-color="#5a6875"/>
          <stop offset="60%" stop-color="#333f4c"/>
          <stop offset="100%" stop-color="#1b232b"/>
        </radialGradient>
        <radialGradient id="led-on-blue" cx="38%" cy="35%" r="65%">
          <stop offset="0%" stop-color="#f0fbff"/>
          <stop offset="32%" stop-color="#4dc3ff"/>
          <stop offset="72%" stop-color="#0b78ff"/>
          <stop offset="100%" stop-color="#063fa8"/>
        </radialGradient>
        <filter id="led-glow" x="-120%" y="-120%" width="340%" height="340%">
          <feGaussianBlur stdDeviation="3.4" result="blur"/>
          <feMerge>
            <feMergeNode in="blur"/>
            <feMergeNode in="SourceGraphic"/>
          </feMerge>
        </filter>
        <filter id="seg-glow" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="1.9" result="blur"/>
          <feMerge>
            <feMergeNode in="blur"/>
            <feMergeNode in="SourceGraphic"/>
          </feMerge>
        </filter>
        <filter id="btn-shadow" x="-30%" y="-30%" width="160%" height="170%">
          <feDropShadow dx="0" dy="2.2" stdDeviation="2" flood-color="#000" flood-opacity="0.45"/>
        </filter>
        <clipPath id="face-clip">
          <rect x="132" y="102" width="556" height="270" rx="22" ry="22"/>
        </clipPath>
        <linearGradient id="glass-sheen" x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0%" stop-color="rgba(255,255,255,0.12)"/>
          <stop offset="35%" stop-color="rgba(255,255,255,0.02)"/>
          <stop offset="100%" stop-color="rgba(0,0,0,0.05)"/>
        </linearGradient>
      </defs>

      <!-- Metal Controller Enclosure -->
      <path d="M58 64 L762 64 L782 110 L782 414 L38 414 L38 110 Z" fill="url(#metal-top)" stroke="#1b1c1f" stroke-width="1.5"/>
      <rect x="38" y="96" width="744" height="328" rx="10" fill="url(#metal-front)" filter="url(#chassis-grain)" stroke="#18191c" stroke-width="1.5"/>
      <path d="M46 424 L774 424 L768 438 L52 438 Z" fill="#17181b"/>
      <g>
        <circle cx="84" cy="75" r="5" fill="url(#screw-grad)" stroke="#222" stroke-width="0.6"/>
        <circle cx="736" cy="75" r="5" fill="url(#screw-grad)" stroke="#222" stroke-width="0.6"/>
        <circle cx="62" cy="401" r="6.2" fill="url(#screw-grad)" stroke="#1f2023" stroke-width="0.8"/>
        <path d="M58.5 401 L65.5 401 M62 397.5 L62 404.5" stroke="#45484d" stroke-width="1.2"/>
        <circle cx="758" cy="401" r="6.2" fill="url(#screw-grad)" stroke="#1f2023" stroke-width="0.8"/>
        <path d="M754.5 401 L761.5 401 M758 397.5 L758 404.5" stroke="#45484d" stroke-width="1.2"/>
      </g>

      <!-- Grey Rubberized Outer Bezel -->
      <path d="M126 84 L694 84 C748 84 780 156 780 237 C780 318 748 390 694 390 L126 390 C72 390 40 318 40 237 C40 156 72 84 126 84 Z"
            fill="url(#bezel-grad)" stroke="#242629" stroke-width="2"/>
      <path d="M132 98 L688 98 C706 98 712 108 712 122 L712 352 C712 366 706 376 688 376 L132 376 C114 376 108 366 108 352 L108 122 C108 108 114 98 132 98 Z"
            fill="url(#bezel-inner)" opacity="0.65"/>

      <!-- 4 Matte Round Screw Caps -->
      <circle cx="77" cy="147" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
      <circle cx="77" cy="327" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
      <circle cx="743" cy="147" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
      <circle cx="743" cy="327" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>

      <!-- Inner Membrane Faceplate -->
      <g clip-path="url(#face-clip)">
        <rect x="132" y="102" width="556" height="270" fill="url(#face-white)"/>
        <path d="M132 102 L408 102 C376 178 376 296 402 372 L132 372 Z" fill="url(#face-red)"/>
        <path d="M132 102 L370 102 C345 142 290 158 228 152 C178 147 148 155 132 178 Z" fill="url(#face-white)"/>

        <g transform="translate(152, 110)">
          <path d="M13 3 C18 9 18 17 12 24 C10 26 7 25 6 22 C4 16 7 10 13 3 Z" fill="#e13c22"/>
          <path d="M12 10 C15 15 14 20 10 24 C8 21 9 16 12 10 Z" fill="#f7f5f0"/>
          <path d="M18 11 C21 15 20 22 15 27 C13 24 14 19 18 11 Z" fill="#c62c17"/>
          <text x="27" y="24" font-family="'Segoe UI', Arial, sans-serif" font-size="22" font-weight="800" fill="#dd3921" letter-spacing="0.4">KOVARSON</text>
        </g>

        <path d="M352 308 C362 320 364 337 355 352 C350 347 352 337 348 331 C344 339 343 349 348 359 C334 351 331 332 341 317 C338 327 340 331 344 326 C346 319 349 313 352 308 Z"
              fill="none" stroke="#a62011" stroke-width="2" opacity="0.65"/>

        <text x="150" y="362" font-family="Arial, sans-serif" font-size="14" font-weight="700" fill="#f7ece8" opacity="0.88">CE</text>

        <!-- Row 1: Feeder (podavac) -->
        <g transform="translate(390, 128)">
          <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
          <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
          <g stroke="#2c2f33" stroke-linecap="round" fill="none">
            <line x1="-10" y1="-4.2" x2="10" y2="-4.2" stroke-width="1.35"/>
            <line x1="-10" y1="4.2" x2="10" y2="4.2" stroke-width="1.35"/>
            <line x1="-10" y1="0" x2="10" y2="0" stroke-width="0.9"/>
            <path d="M-8.5 3.6 L-5.2 -3.6 M-4.6 3.6 L-1.3 -3.6 M-0.7 3.6 L2.6 -3.6 M3.2 3.6 L6.5 -3.6 M7.1 3.6 L9.6 -2.0" stroke-width="1.55"/>
          </g>
          <circle id="led-podavac" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
        </g>

        <!-- Row 2: Fan (ventilator) -->
        <g transform="translate(390, 178)">
          <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
          <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
          <g fill="#2c2f33">
            <path d="M-0.8 -1.8 C-1.8 -6.6 1.8 -11.0 6.2 -9.4 C8.8 -8.4 8.6 -4.6 5.2 -2.6 C3.4 -1.5 1.2 -1.2 -0.8 -1.8 Z"/>
            <path d="M1.8 -0.8 C6.6 -1.8 11.0 1.8 9.4 6.2 C8.4 8.8 4.6 8.6 2.6 5.2 C1.5 3.4 1.2 1.2 1.8 -0.8 Z"/>
            <path d="M0.8 1.8 C1.8 6.6 -1.8 11.0 -6.2 9.4 C-8.8 8.4 -8.6 4.6 -5.2 2.6 C-3.4 1.5 -1.2 1.2 0.8 1.8 Z"/>
            <path d="M-1.8 0.8 C-6.6 1.8 -11.0 -1.8 -9.4 -6.2 C-8.4 -8.8 -4.6 -8.6 -2.6 -5.2 C-1.5 -3.4 -1.2 -1.2 -1.8 0.8 Z"/>
            <circle cx="0" cy="0" r="2.4"/>
          </g>
          <circle cx="0" cy="0" r="0.9" fill="#f1efe8"/>
          <circle id="led-ventilator" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
        </g>

        <!-- Row 3: Pumps bar (CH / Floor / DHW / Circ) -->
        <g transform="translate(390, 229)">
          <rect x="6" y="-6.2" width="176" height="12.4" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
          <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
          <g stroke="#2c2f33" fill="none" stroke-linecap="round">
            <path d="M-11.5 -3.2 H-6.5 M-11.5 3.2 H-6.5 M-10.8 -4.8 V4.8" stroke-width="1.2"/>
            <path d="M6.5 -3.2 H11.5 M6.5 3.2 H11.5 M10.8 -4.8 V4.8" stroke-width="1.2"/>
            <circle cx="0" cy="0" r="6.8" fill="#f1efe8" stroke-width="1.35"/>
          </g>
          <g fill="#2c2f33">
            <path d="M-0.4 -1.1 C-0.9 -3.9 1.0 -5.6 3.2 -4.7 C4.4 -4.2 4.2 -2.2 2.4 -1.2 Z"/>
            <path d="M1.1 -0.4 C3.9 -0.9 5.6 1.0 4.7 3.2 C4.2 4.4 2.2 4.2 1.2 2.4 Z"/>
            <path d="M0.4 1.1 C0.9 3.9 -1.0 5.6 -3.2 4.7 C-4.4 4.2 -4.2 2.2 -2.4 1.2 Z"/>
            <path d="M-1.1 0.4 C-3.9 0.9 -5.6 -1.0 -4.7 -3.2 C-4.2 -4.4 -2.2 -4.2 -1.2 -2.4 Z"/>
            <circle cx="0" cy="0" r="1.4"/>
          </g>

          <g transform="translate(52, 0)">
            <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
            <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
            <path d="M-9.5 -4.2 H7.2 M-7.2 4.2 H9.5" stroke="#2c2f33" stroke-width="1.25" stroke-linecap="round"/>
            <g fill="#f1efe8" stroke="#2c2f33" stroke-width="1">
              <rect x="-7.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
              <rect x="-4.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
              <rect x="-1.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
              <rect x="2.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
              <rect x="5.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
            </g>
            <circle id="led-cerpadlo" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
          </g>
          <g transform="translate(94, 0)">
            <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
            <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
            <path d="M-9.5 -2.5 L9.5 -2.5" stroke="#2c2f33" stroke-width="1.8" stroke-linecap="round"/>
            <path d="M-7.2 7.2 C-8.2 4.8 -5.4 3.4 -6.4 -0.2 M-3.6 7.2 C-4.6 4.8 -1.8 3.4 -2.8 -0.2 M0.0 7.2 C-1.0 4.8 1.8 3.4 0.8 -0.2 M3.6 7.2 C2.6 4.8 5.4 3.4 4.4 -0.2 M7.2 7.2 C6.2 4.8 9.0 3.4 8.0 -0.2"
                  fill="none" stroke="#2c2f33" stroke-width="1.15" stroke-linecap="round"/>
            <circle id="led-cerpadlo_podlahovky" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
          </g>
          <g transform="translate(136, 0)">
            <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
            <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
            <g fill="none" stroke="#2c2f33" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round">
              <path d="M9.5 -2.6 H-2.8 C-5.4 -2.6 -7.0 -1.0 -7.0 1.4 V2.2 H-4.0 V1.2 C-4.0 0.6 -3.5 0.4 -2.6 0.4 H9.5"/>
              <line x1="1.5" y1="-2.6" x2="1.5" y2="-6.5" stroke-width="1.4"/>
              <line x1="-2.2" y1="-6.5" x2="5.2" y2="-6.5" stroke-width="1.6"/>
            </g>
            <path d="M-5.5 3.0 C-3.6 5.6 -3.8 8.3 -5.5 8.3 C-7.2 8.3 -7.4 5.6 -5.5 3.0 Z" fill="#2c2f33"/>
            <circle id="led-cerpadlo_tuv" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
          </g>
          <g transform="translate(178, 0)">
            <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
            <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
            <g transform="rotate(0)">
              <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
              <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
            </g>
            <g transform="rotate(120)">
              <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
              <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
            </g>
            <g transform="rotate(240)">
              <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
              <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
            </g>
            <circle id="led-cerpadlo_cirkulace" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
          </g>
        </g>

        <!-- Row 4: Room Thermostat (pokojovy_termostat) -->
        <g transform="translate(390, 280)">
          <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
          <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
          <path d="M-2.2 2.5 V-6.3 A2.2 2.2 0 0 1 2.2 -6.3 V2.5 A3.7 3.7 0 1 1 -2.2 2.5 Z" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.25"/>
          <path d="M2.2 -6.2 H4.2 M2.2 -3.7 H4.2 M2.2 -1.2 H4.2" stroke="#2c2f33" stroke-width="1.05" stroke-linecap="round"/>
          <rect x="-0.9" y="-2.5" width="1.8" height="7.0" fill="#2c2f33"/>
          <circle cx="0" cy="5.2" r="2.2" fill="#2c2f33"/>
          <circle id="led-pokojovy_termostat" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-grad)" stroke="#221716" stroke-width="1"/>
        </g>

        <!-- Row 5: Alarm (alarm / alarm_dioda) -->
        <g transform="translate(390, 328)">
          <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
          <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
          <circle cx="0" cy="0" r="9.8" fill="none" stroke="#2c2f33" stroke-width="1.3"/>
          <path d="M-1.5 -6.2 L1.5 -6.2 L1.0 1.4 L-1.0 1.4 Z" fill="#2c2f33"/>
          <circle cx="0" cy="4.6" r="1.6" fill="#2c2f33"/>
          <circle id="led-alarm" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-grad)" stroke="#221716" stroke-width="1"/>
        </g>

        <text x="415" y="362" font-family="'Segoe UI', Arial, sans-serif" font-size="22" font-weight="800" fill="#2a2d31" letter-spacing="0.8">PANDA</text>
        <text x="498" y="352" font-family="'Segoe UI', Arial, sans-serif" font-size="8.2" font-weight="600" fill="#46494e">Řídící jednotka</text>
        <text x="498" y="362" font-family="'Segoe UI', Arial, sans-serif" font-size="8.2" font-weight="600" fill="#46494e">Control Unit</text>

        <g transform="translate(480, 137)">
          <rect x="0" y="0" width="98" height="46" rx="5" fill="#1b1414" stroke="#5b5c5f" stroke-width="2.2"/>
          <rect x="3" y="3" width="92" height="40" rx="3" fill="#241616"/>
          <g id="seg-display" transform="translate(9.5, 7.8)"></g>
          <rect x="3" y="3" width="92" height="40" rx="3" fill="url(#glass-sheen)" pointer-events="none"/>
          <text x="103" y="19" font-family="'Segoe UI', Arial, sans-serif" font-size="18" font-weight="800" fill="#2c2f33">°C</text>
        </g>

        <rect x="167" y="160" width="194" height="122" rx="7" fill="#3a332b" stroke="#222" stroke-width="2"/>
        <foreignObject x="171" y="164" width="186" height="114">
          <div xmlns="http://www.w3.org/1999/xhtml" id="lcd-screen" class="lcd-wrap offline">
            <div class="lcd-line" id="lcd-0"></div>
            <div class="lcd-line" id="lcd-1"></div>
            <div class="lcd-line" id="lcd-2"></div>
            <div class="lcd-line" id="lcd-3"></div>
          </div>
        </foreignObject>

        <!-- Manual badge: Feeder (next to Power button) -->
        <g transform="translate(186, 333)" pointer-events="none">
          <circle cx="0" cy="0" r="11.5" fill="rgba(225,60,34,0.35)" stroke="#5b120a" stroke-width="1.2"/>
          <g stroke="#5b120a" stroke-linecap="round" fill="none">
            <line x1="-7" y1="-2.8" x2="7" y2="-2.8" stroke-width="1.0"/>
            <line x1="-7" y1="2.8" x2="7" y2="2.8" stroke-width="1.0"/>
            <line x1="-7" y1="0" x2="7" y2="0" stroke-width="0.7"/>
            <path d="M-5.8 2.4 L-3.4 -2.4 M-2.8 2.4 L-0.4 -2.4 M0.2 2.4 L2.6 -2.4 M3.2 2.4 L5.6 -2.4" stroke-width="1.15"/>
          </g>
        </g>

        <g class="hw-btn" data-btn="zap_vyp" filter="url(#btn-shadow)">
          <title>Zap / Vyp</title>
          <circle cx="212" cy="316" r="24" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <circle cx="212" cy="316" r="20.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
          <path d="M204 309.5 A10.5 10.5 0 1 0 220 309.5" fill="none" stroke="#202225" stroke-width="2.7" stroke-linecap="round"/>
          <line x1="212" y1="303.5" x2="212" y2="315" stroke="#202225" stroke-width="2.7" stroke-linecap="round"/>
        </g>

        <!-- Manual badge: CH Pump / Radiator (next to Mode/Gears button) -->
        <g transform="translate(267, 355)" pointer-events="none">
          <circle cx="0" cy="0" r="11.5" fill="rgba(225,60,34,0.35)" stroke="#5b120a" stroke-width="1.2"/>
          <path d="M-6.8 -3.0 H5.2 M-5.2 3.0 H6.8" stroke="#5b120a" stroke-width="0.95" stroke-linecap="round"/>
          <g fill="none" stroke="#5b120a" stroke-width="0.95">
            <rect x="-5.0" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
            <rect x="-2.4" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
            <rect x="0.2" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
            <rect x="2.8" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
          </g>
        </g>

        <g class="hw-btn" data-btn="zmena_rezimu" filter="url(#btn-shadow)">
          <title>Změna režimu</title>
          <circle cx="294" cy="340" r="24" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <circle cx="294" cy="340" r="20.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
          <g transform="translate(287, 345)">
            <g stroke="#202225" stroke-width="3.0" stroke-linecap="butt">
              <line x1="0" y1="-9.8" x2="0" y2="9.8"/>
              <line x1="-9.8" y1="0" x2="9.8" y2="0"/>
              <line x1="-6.9" y1="-6.9" x2="6.9" y2="6.9"/>
              <line x1="-6.9" y1="6.9" x2="6.9" y2="-6.9"/>
              <line x1="-3.75" y1="-9.05" x2="3.75" y2="9.05"/>
              <line x1="-9.05" y1="-3.75" x2="9.05" y2="3.75"/>
              <line x1="-9.05" y1="3.75" x2="9.05" y2="-3.75"/>
              <line x1="-3.75" y1="9.05" x2="3.75" y2="-9.05"/>
            </g>
            <circle cx="0" cy="0" r="7.4" fill="#202225"/>
            <circle cx="0" cy="0" r="3.4" fill="#e7e4dc"/>
          </g>
          <g transform="translate(301, 334)">
            <g stroke="#202225" stroke-width="2.5" stroke-linecap="butt">
              <line x1="0" y1="-7.8" x2="0" y2="7.8"/>
              <line x1="-7.8" y1="0" x2="7.8" y2="0"/>
              <line x1="-5.5" y1="-5.5" x2="5.5" y2="5.5"/>
              <line x1="-5.5" y1="5.5" x2="5.5" y2="-5.5"/>
              <line x1="-3.0" y1="-7.2" x2="3.0" y2="7.2"/>
              <line x1="-7.2" y1="-3.0" x2="7.2" y2="3.0"/>
            </g>
            <circle cx="0" cy="0" r="5.8" fill="#202225"/>
            <circle cx="0" cy="0" r="2.6" fill="#e7e4dc"/>
          </g>
        </g>

        <g class="hw-btn" data-btn="sipka_nahoru" filter="url(#btn-shadow)">
          <title>Šipka nahoru</title>
          <path d="M636 112 C639 107 645 107 648 112 L671 151 C674 156 670 161 664 161 L620 161 C614 161 610 156 613 151 Z"
                fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <path d="M642 126 L657 151 L627 151 Z" fill="#e13c22" stroke="#9e1e10" stroke-width="1"/>
        </g>

        <!-- Manual badge: Fan (next to BACK button) -->
        <g transform="translate(613, 179)" pointer-events="none">
          <circle cx="0" cy="0" r="11.5" fill="#e7e4dc" stroke="#2c2f33" stroke-width="1.2"/>
          <g fill="#2c2f33">
            <path d="M-0.6 -1.4 C-1.4 -5.1 1.4 -8.4 4.8 -7.2 C6.8 -6.4 6.6 -3.5 4.0 -2.0 C2.6 -1.2 0.9 -0.9 -0.6 -1.4 Z"/>
            <path d="M1.4 -0.6 C5.1 -1.4 8.4 1.4 7.2 4.8 C6.4 6.8 3.5 6.6 2.0 4.0 C1.2 2.6 0.9 0.9 1.4 -0.6 Z"/>
            <path d="M0.6 1.4 C1.4 5.1 -1.4 8.4 -4.8 7.2 C-6.8 6.4 -6.6 3.5 -4.0 2.0 C-2.6 1.2 -0.9 0.9 0.6 1.4 Z"/>
            <path d="M-1.4 0.6 C-5.1 1.4 -8.4 -1.4 -7.2 -4.8 C-6.4 -6.8 -3.5 -6.6 -2.0 -4.0 C-1.2 -2.6 -0.9 -0.9 -1.4 0.6 Z"/>
            <circle cx="0" cy="0" r="1.8"/>
          </g>
          <circle cx="0" cy="0" r="0.7" fill="#e7e4dc"/>
        </g>

        <g class="hw-btn" data-btn="zpet" filter="url(#btn-shadow)">
          <title>Zpět (Domů)</title>
          <circle cx="642" cy="202" r="26" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <circle cx="642" cy="202" r="22.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
          <text x="642" y="198" text-anchor="middle" font-family="'Segoe UI', Arial, sans-serif" font-size="11.5" font-weight="800" fill="#202225">BACK</text>
          <line x1="655" y1="208" x2="636" y2="208" stroke="#202225" stroke-width="3.6" stroke-linecap="butt"/>
          <polygon points="628,208 638,202.5 638,213.5" fill="#202225"/>
        </g>

        <g class="hw-btn" data-btn="enter" filter="url(#btn-shadow)">
          <title>OK (ENTER)</title>
          <circle cx="642" cy="268" r="26" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <circle cx="642" cy="268" r="22.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
          <text x="642" y="275.5" text-anchor="middle" font-family="'Segoe UI', Arial, sans-serif" font-size="21" font-weight="800" fill="#202225">OK</text>
        </g>

        <g class="hw-btn" data-btn="sipka_dolu" filter="url(#btn-shadow)">
          <title>Šipka dolů</title>
          <path d="M620 307 L664 307 C670 307 674 312 671 317 L648 356 C645 361 639 361 636 356 L613 317 C610 312 614 307 620 307 Z"
                fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
          <path d="M642 342 L627 317 L657 317 Z" fill="#e13c22" stroke="#9e1e10" stroke-width="1"/>
        </g>

        <rect x="132" y="102" width="556" height="270" fill="url(#glass-sheen)" pointer-events="none"/>
      </g>
    </svg>
    <div id="toast" class="toast"></div>
  </div>
</ha-card>
`;

class KovarsonPandaCard extends HTMLElement {
    constructor() {
        super();
        this._config = {};
        this._hass = null;
        this._entities = null;
        this._lastStateCount = -1;
        this._lastSignature = "";
        this._toastTimer = null;

        this.attachShadow({mode: "open"});
        this.shadowRoot.innerHTML = PANDA_CARD_TEMPLATE;
        this._buildSevenSeg();

        this.shadowRoot.querySelectorAll(".hw-btn").forEach((btn) => {
            btn.addEventListener("click", () => this._handleButton(btn.dataset.btn));
        });
    }

    set hass(hass) {
        this._hass = hass;
        this._render();
    }

    static getStubConfig() {
        return {};
    }

    setConfig(config) {
        this._config = config ? {...config} : {};
        this._entities = null;
        this._lastStateCount = -1;
        this._lastSignature = "";
        if (this._hass) {
            this._render();
        }
    }

    getCardSize() {
        return 5;
    }

    getGridOptions() {
        return {
            rows: 5,
            columns: 12,
            min_rows: 3,
            min_columns: 6,
        };
    }

    _buildSevenSeg() {
        const NS = "http://www.w3.org/2000/svg";
        const root = this.shadowRoot.getElementById("seg-display");
        if (!root) return;
        root.innerHTML = "";
        for (let i = 0; i < 3; i++) {
            const g = document.createElementNS(NS, "g");
            g.setAttribute("transform", `translate(${i * 29}, 0)`);
            g.id = `digit-${i}`;
            for (const [seg, pts] of Object.entries(PANDA_SEG_POLYS)) {
                const p = document.createElementNS(NS, "polygon");
                p.setAttribute("points", pts);
                p.setAttribute("class", "seg-off");
                p.dataset.seg = seg;
                g.appendChild(p);
            }
            if (i < 2) {
                const dp = document.createElementNS(NS, "circle");
                dp.setAttribute("cx", "22.4");
                dp.setAttribute("cy", "28.8");
                dp.setAttribute("r", "1.9");
                dp.setAttribute("class", "seg-off");
                dp.id = `dp-${i}`;
                g.appendChild(dp);
            }
            root.appendChild(g);
        }
    }

    _showToast(msg) {
        const el = this.shadowRoot.getElementById("toast");
        if (!el) return;
        el.textContent = msg;
        el.className = "toast show";
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => {
            el.className = "toast";
        }, 3200);
    }

    _entitiesNeedResolve(states) {
        if (!this._entities) return true;
        const count = Object.keys(states).length;
        if (count !== this._lastStateCount) return true;
        if (this._entities.lcd && !states[this._entities.lcd]) return true;
        return false;
    }

    _resolveEntities(hass) {
        const states = hass.states || {};
        const stateIds = Object.keys(states);
        this._lastStateCount = stateIds.length;
        const cfg = this._config || {};
        const prefix = String(cfg.entity_prefix || "kovarson_panda").toLowerCase();

        // 1. LCD preview entity
        let lcd = cfg.lcd_entity || null;
        if (!lcd) {
            const lcdCandidates = stateIds.filter((id) => {
                if (!id.startsWith("sensor.")) return false;
                const attrs = states[id]?.attributes || {};
                return attrs.line_1 !== undefined && attrs.line_4 !== undefined && attrs.screen !== undefined;
            });
            lcd =
                lcdCandidates.find((id) => id.toLowerCase().includes(prefix)) ||
                lcdCandidates[0] ||
                null;
        }

        // 2. Gather sibling entities belonging to the same HA device (language-independent)
        const reg = hass.entities || {};
        const deviceId = lcd && reg[lcd] ? reg[lcd].device_id : null;
        let deviceEntities = [];
        if (deviceId) {
            deviceEntities = stateIds.filter((id) => reg[id]?.device_id === deviceId);
        }
        if (!deviceEntities.length) {
            deviceEntities = stateIds.filter((id) => id.toLowerCase().includes(prefix));
        }

        // 3. Status byte entity
        let status = cfg.status_entity || null;
        if (!status) {
            status =
                deviceEntities.find(
                    (id) =>
                        id.startsWith("sensor.") &&
                        (/^0x[0-9a-f]{2}$/i.test(String(states[id]?.state || "")) ||
                            /(status_bajt|status_byte)$/i.test(id))
                ) || null;
        }

        // 4. Alarm binary_sensor
        let alarm = cfg.alarm_entity || null;
        if (!alarm) {
            alarm =
                deviceEntities.find((id) => {
                    if (!id.startsWith("binary_sensor.")) return false;
                    const attrs = states[id]?.attributes || {};
                    return attrs.device_class === "problem" && attrs.icon === "mdi:alert";
                }) ||
                deviceEntities.find((id) => /^binary_sensor\..*_alarm$/.test(id)) ||
                null;
        }

        // 5. Climate entity
        let climate = cfg.climate_entity || null;
        if (!climate) {
            climate = deviceEntities.find((id) => id.startsWith("climate.")) || null;
        }

        // 6. Boiler temperature sensor
        let temperature = cfg.temperature_entity || null;
        if (!temperature) {
            temperature =
                deviceEntities.find(
                    (id) => id.startsWith("sensor.") && /(teplota_kotle|boiler_temp)/i.test(id)
                ) || null;
        }

        // 7. Binary sensor fallbacks for individual LEDs
        const ledFallbacks = {
            podavac: deviceEntities.find((id) => id.startsWith("binary_sensor.") && /(podavac|feeder)$/i.test(id)) || null,
            ventilator: deviceEntities.find((id) => id.startsWith("binary_sensor.") && /(ventilator|fan)$/i.test(id)) || null,
            cerpadlo: deviceEntities.find((id) => id.startsWith("binary_sensor.") && /(cerpadlo|ch_pump|heating_pump)$/i.test(id)) || null,
            cerpadlo_tuv: deviceEntities.find((id) => id.startsWith("binary_sensor.") && (states[id]?.attributes?.icon === "mdi:water-pump" || /(tuv|dhw)/i.test(id))) || null,
            cerpadlo_podlahovky: deviceEntities.find((id) => id.startsWith("binary_sensor.") && (states[id]?.attributes?.icon === "mdi:heating-coil" || /(podlahov|floor)/i.test(id))) || null,
            cerpadlo_cirkulace: deviceEntities.find((id) => id.startsWith("binary_sensor.") && (states[id]?.attributes?.icon === "mdi:pump" || /(cirkulac|circ)/i.test(id))) || null,
            pokojovy_termostat: deviceEntities.find((id) => id.startsWith("binary_sensor.") && (states[id]?.attributes?.icon === "mdi:thermostat" || /(termostat|thermostat)/i.test(id))) || null,
            alarm_dioda: deviceEntities.find((id) => id.startsWith("binary_sensor.") && (states[id]?.attributes?.icon === "mdi:alarm-light" || /(alarm_dioda|alarm_led)/i.test(id))) || null,
        };

        // 8. 6 physical buttons (matched by icon first for full 10-language support)
        const buttons = {};
        const cfgButtons = cfg.buttons || {};
        const deviceButtons = deviceEntities.filter((id) => id.startsWith("button."));
        for (const [key, icon] of Object.entries(PANDA_BUTTON_ICONS)) {
            if (typeof cfgButtons[key] === "string" && cfgButtons[key].startsWith("button.")) {
                buttons[key] = cfgButtons[key];
                continue;
            }
            buttons[key] =
                deviceButtons.find((id) => states[id]?.attributes?.icon === icon) ||
                deviceButtons.find((id) => PANDA_BUTTON_SUFFIXES[key].test(id.toLowerCase())) ||
                null;
        }

        this._entities = {lcd, status, alarm, climate, temperature, ledFallbacks, buttons};
    }

    _handleButton(btnKey) {
        if (!this._hass || this._config.disable_buttons) return;
        if (this._entitiesNeedResolve(this._hass.states || {})) {
            this._resolveEntities(this._hass);
        }
        const entityId = this._entities?.buttons?.[btnKey];
        const st = entityId ? this._hass.states?.[entityId] : null;
        if (!entityId || !st || st.state === "unavailable") {
            this._showToast("Tlačítko není dostupné. Povolte v doplňku allow_raw_buttons: true.");
            return;
        }
        this._hass.callService("button", "press", {entity_id: entityId});
    }

    _renderSevenSeg(tempVal, online) {
        let chars = ["-", "-", "-"];
        let dpIndex = -1;
        if (online && tempVal !== undefined && tempVal !== null && tempVal !== "") {
            const num = Number(tempVal);
            if (Number.isFinite(num)) {
                const clamped = Math.max(-9.9, Math.min(999, num));
                if (clamped >= 100 || clamped <= -10) {
                    chars = String(Math.round(clamped)).padStart(3, " ").slice(-3).split("");
                } else {
                    const parts = clamped.toFixed(1).split(".");
                    const intPart = parts[0].padStart(2, " ").slice(-2);
                    chars = [intPart[0], intPart[1], parts[1][0]];
                    dpIndex = 1;
                }
            }
        }
        for (let i = 0; i < 3; i++) {
            const active = PANDA_SEG_MAP[chars[i]] || "";
            const g = this.shadowRoot.getElementById(`digit-${i}`);
            if (!g) continue;
            g.querySelectorAll("polygon").forEach((p) => {
                p.setAttribute("class", active.includes(p.dataset.seg) ? "seg-on" : "seg-off");
            });
        }
        for (let i = 0; i < 2; i++) {
            const dp = this.shadowRoot.getElementById(`dp-${i}`);
            if (dp) dp.setAttribute("class", i === dpIndex ? "seg-on" : "seg-off");
        }
    }

    _render() {
        if (!this._hass) return;
        const states = this._hass.states || {};
        if (this._entitiesNeedResolve(states)) {
            this._resolveEntities(this._hass);
        }
        const e = this._entities;
        const lcdState = e.lcd ? states[e.lcd] : null;
        const online = Boolean(
            lcdState && lcdState.state !== "unavailable" && lcdState.state !== "unknown"
        );
        const attrs = lcdState?.attributes || {};
        const lines = online
            ? [attrs.line_1 || "", attrs.line_2 || "", attrs.line_3 || "", attrs.line_4 || ""]
            : ["", "", "", ""];
        const editMode = Boolean(attrs.edit_mode);

        const statusState = e.status ? states[e.status] : null;
        const rawHex = statusState && statusState.state ? String(statusState.state) : "";
        const statusByte = /^0x[0-9a-f]{2}$/i.test(rawHex) ? parseInt(rawHex, 16) : null;

        const alarmState = e.alarm ? states[e.alarm] : null;
        const hwAlarm =
            statusByte !== null
                ? Boolean(statusByte & PANDA_LED_BITS.alarm_dioda)
                : e.ledFallbacks.alarm_dioda && states[e.ledFallbacks.alarm_dioda]?.state === "on";
        const isAlarm = online && ((alarmState && alarmState.state === "on") || hwAlarm);

        let tempVal = null;
        const tempState = e.temperature ? states[e.temperature] : null;
        if (tempState && tempState.state !== "unavailable" && tempState.state !== "unknown") {
            tempVal = tempState.state;
        } else if (e.climate && states[e.climate]?.attributes?.current_temperature !== undefined) {
            tempVal = states[e.climate].attributes.current_temperature;
        }

        const ledStates = {};
        for (const key of PANDA_LED_IDS) {
            if (!online) {
                ledStates[key] = false;
            } else if (key === "alarm") {
                ledStates[key] = isAlarm;
            } else if (statusByte !== null) {
                ledStates[key] = Boolean(statusByte & PANDA_LED_BITS[key]);
            } else {
                const fbId = e.ledFallbacks[key];
                ledStates[key] = Boolean(fbId && states[fbId]?.state === "on");
            }
        }

        const btnFlags = Object.keys(PANDA_BUTTON_ICONS)
            .map((k) => {
                const id = e.buttons[k];
                return !this._config.disable_buttons && id && states[id] && states[id].state !== "unavailable"
                    ? "1"
                    : "0";
            })
            .join("");

        const sig = JSON.stringify([online, lines, editMode, isAlarm, tempVal, ledStates, btnFlags]);
        if (sig === this._lastSignature) return;
        this._lastSignature = sig;

        const lcdEl = this.shadowRoot.getElementById("lcd-screen");
        if (lcdEl) {
            let cls = "lcd-wrap";
            if (!online) cls += " offline";
            else if (isAlarm) cls += " alarm";
            else if (editMode) cls += " edit";
            lcdEl.className = cls;
        }
        for (let i = 0; i < 4; i++) {
            const lineEl = this.shadowRoot.getElementById(`lcd-${i}`);
            if (lineEl) lineEl.textContent = lines[i];
        }

        this._renderSevenSeg(tempVal, online);

        for (const key of PANDA_LED_IDS) {
            const el = this.shadowRoot.getElementById(`led-${key}`);
            if (!el) continue;
            const isOn = Boolean(ledStates[key]);
            const isRed = PANDA_RED_LEDS.has(key);
            el.setAttribute(
                "fill",
                isOn
                    ? isRed
                        ? "url(#led-on-red)"
                        : "url(#led-on-blue)"
                    : isRed
                        ? "url(#led-off-grad)"
                        : "url(#led-off-blue)"
            );
            el.setAttribute("class", isOn ? "led-dome on" : "led-dome");
        }

        this.shadowRoot.querySelectorAll(".hw-btn").forEach((btn) => {
            const key = btn.dataset.btn;
            const id = e.buttons[key];
            const available =
                !this._config.disable_buttons && id && states[id] && states[id].state !== "unavailable";
            btn.classList.toggle("locked", !available);
        });
    }
}

if (!customElements.get("kovarson-panda-card")) {
    customElements.define("kovarson-panda-card", KovarsonPandaCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "kovarson-panda-card")) {
    window.customCards.push({
        type: "kovarson-panda-card",
        name: "Kovarson Panda",
        description: "Fotorealistický virtuální čelní panel kotle Kovarson Panda.",
        preview: true,
    });
}
