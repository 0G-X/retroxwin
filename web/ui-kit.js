/* RetroX Win UI kit: SVG icon set and static i18n strings (split from app.js). */
(function () {
  'use strict';

const ICONS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  dice: '<rect x="3" y="3" width="18" height="18" rx="4.5"/><circle cx="8.5" cy="8.5" r="1.2" fill="currentColor" stroke="none"/><circle cx="15.5" cy="8.5" r="1.2" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/><circle cx="8.5" cy="15.5" r="1.2" fill="currentColor" stroke="none"/><circle cx="15.5" cy="15.5" r="1.2" fill="currentColor" stroke="none"/>',
  refresh: '<path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3h.1a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9v.1a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  play: '<path d="M7 4.5v15l13-7.5z" fill="currentColor" stroke="none"/>',
  heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z"/>',
  heartFill: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z" fill="currentColor" stroke="none"/>',
  starFill: '<path d="m12 2.5 2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z" fill="currentColor" stroke="none"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  download: '<path d="M12 3v12"/><path d="m7 11 5 5 5-5"/><path d="M4 21h16"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  alert: '<path d="M12 3 2.5 20h19z"/><path d="M12 9v5"/><circle cx="12" cy="17" r=".9" fill="currentColor" stroke="none"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="7.5" r=".9" fill="currentColor" stroke="none"/>',
  grid: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.8"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1.2" fill="currentColor" stroke="none"/><circle cx="4" cy="12" r="1.2" fill="currentColor" stroke="none"/><circle cx="4" cy="18" r="1.2" fill="currentColor" stroke="none"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2.2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  gamepad: '<path d="M6 8h12a4 4 0 0 1 4 4v3a3 3 0 0 1-5.2 2L15 15H9l-1.8 2A3 3 0 0 1 2 15v-3a4 4 0 0 1 4-4z"/><path d="M7 11v4M5 13h4"/><circle cx="16" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="18" cy="14" r="1" fill="currentColor" stroke="none"/>',
  console: '<rect x="2.5" y="4.5" width="19" height="12.5" rx="2.5"/><path d="M7 21h10M12 17v4"/><path d="M7.5 11h4M9.5 9v4"/><circle cx="15.5" cy="10.2" r=".9" fill="currentColor" stroke="none"/><circle cx="17.3" cy="12.2" r=".9" fill="currentColor" stroke="none"/>',
  handheld: '<rect x="6" y="2.5" width="12" height="19" rx="3"/><rect x="8.5" y="5.5" width="7" height="6" rx="1"/><path d="M9 16h2M10 15v2"/><circle cx="14.8" cy="15.3" r=".8" fill="currentColor" stroke="none"/><circle cx="15.4" cy="17.4" r=".8" fill="currentColor" stroke="none"/>',
  arcade: '<path d="M12 3v9"/><circle cx="12" cy="3.6" r="1.7"/><rect x="6.5" y="12" width="11" height="7" rx="2"/><path d="M8.5 15.5h2M9.5 14.5v2"/><circle cx="14" cy="14.8" r=".8" fill="currentColor" stroke="none"/><circle cx="15.6" cy="16.4" r=".8" fill="currentColor" stroke="none"/>',
  disc: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M6.2 7.2a7 7 0 0 1 5-3.2"/><path d="M17.8 16.8a7 7 0 0 1-5 3.2"/>',
  computer: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/><path d="M7 10l2 2 2-3 2 2 2-1.5"/>',
  monitor: '<rect x="2.5" y="4" width="19" height="13" rx="2.5"/><path d="M8 21h8M12 17v4"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5L5 20"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M8 4v16M16 4v16M3 9h5M3 15h5M16 9h5M16 15h5"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M9 10h.01M12 10h.01M15 10h.01M18 10h.01M7 14h10"/>',
  sparkles: '<path d="M12 3l1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8L5.5 9.5l4.8-1.7z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  chevronRight: '<path d="m9 5 7 7-7 7"/>',
  arrowRight: '<path d="M4 12h16"/><path d="m14 6 6 6-6 6"/>',
  shield: '<path d="M12 3 4.5 6v5.5c0 4.4 3.1 7.7 7.5 9.5 4.4-1.8 7.5-5.1 7.5-9.5V6z"/><path d="m8.7 12 2.2 2.2 4.4-4.6"/>',
  zap: '<path d="M13 2 4 14h6l-1 8 9-12h-6z"/>',
  save: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v6h7V3M8 21v-7h8v7"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
  library: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.8"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.8"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.8"/>',
  volume: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6"/><path d="M18.5 6.5a8 8 0 0 1 0 11"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  windows: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/>',
  steam: '<circle cx="12" cy="12" r="9"/><circle cx="15.2" cy="8.8" r="2.3"/><path d="M3.6 14.2 9 16.8"/><circle cx="9.6" cy="17.2" r="1.7"/>',
  cast: '<rect x="2.5" y="4" width="19" height="12.5" rx="2.2"/><path d="M2.5 20.5h.01"/><path d="M6 20.5a3.5 3.5 0 0 0-3.5-3.5"/><path d="M10 20.5a7.5 7.5 0 0 0-7.5-7.5"/>',
  terminal: '<rect x="2.5" y="4" width="19" height="16" rx="2.5"/><path d="m7 9 3 3-3 3"/><path d="M12.5 15H17"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16"/><path d="M9 7V4.5h6V7"/><path d="M6.5 7 7.5 20h9L17.5 7"/><path d="M10 11v5M14 11v5"/>',
  edit: '<path d="M4 20h4L19.5 8.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M14.5 6.5l3 3"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18z"/>'
};

function icon(name, cls) {
  return `<svg class="${cls || ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ''}</svg>`;
}

const STATIC_I18N = {
  'brand.home': ['RetroX Win 首页', 'RetroX Win Home'],
  'nav.aria': ['主导航', 'Main navigation'],
  'nav.home': ['首页', 'Home'],
  'nav.library': ['游戏库', 'Library'],
  'nav.recent': ['最近游玩', 'Recently Played'],
  'nav.favorites': ['我的收藏', 'Favorites'],
  'nav.cores': ['模拟器核心', 'Emulator Cores'],
  'nav.settings': ['设置', 'Settings'],
  'gp.tip': ['手柄导航已启用，点击查看按键说明', 'Gamepad navigation is active. Click for button help.'],
  'gp.connected': ['手柄已连接', 'Gamepad connected'],
  'gp.keys': ['A 确认 · B 返回', 'A OK · B Back'],
  'side.total': ['游戏总数', 'Total games'],
  'side.cores': ['已就绪核心', 'Cores ready'],
  'side.loading': ['ROM 目录加载中…', 'Loading ROM folder…'],
  'search.placeholder': ['搜索游戏、平台或拼音…', 'Search games, platforms or pinyin…'],
  'top.random': ['随机玩一款', 'Play a random game'],
  'top.rescan': ['重新扫描游戏库', 'Rescan library'],
  'top.settings': ['设置', 'Settings'],
  'gphelp.aria': ['手柄操作说明', 'Gamepad controls'],
  'gphelp.title': ['手柄导航', 'Gamepad Navigation'],
  'gphelp.sub': ['无需鼠标即可操作 RetroX Win', 'Control RetroX Win without a mouse'],
  'gphelp.k1': ['方向键 / 左摇杆', 'D-Pad / Left Stick'],
  'gphelp.d1': ['移动选择（左边缘进侧栏）', 'Move focus (left edge opens sidebar)'],
  'gphelp.d2': ['确认 · 打开详情 · 文本框呼出键盘', 'Confirm · Details · Open keyboard on inputs'],
  'gphelp.d3': ['返回上一级 / 收起游戏面板', 'Back one level / Minimize game panel'],
  'gphelp.d4': ['游戏快捷操作菜单', 'Game quick actions menu'],
  'gphelp.d5': ['一键启动 / 切回游戏', 'Quick launch / Switch to game'],
  'gphelp.d6': ['切换主导航栏目 / 弹窗标签', 'Switch sections / Dialog tabs'],
  'gphelp.d7': ['游戏库切平台 · 其他页翻屏', 'Cycle platform in library · Page scroll'],
  'gphelp.d8': ['搜索游戏（屏幕键盘）', 'Search games (on-screen keyboard)'],
  'gphelp.d9': ['全局快捷菜单', 'Global quick menu'],
  'gphelp.d10': ['焦点在侧栏与主内容间切换', 'Toggle focus between sidebar and content'],
  'gphelp.d11': ['回到顶部 / 平滑滚动内容', 'Jump to top / Smooth scroll'],
  'gphelp.k12': ['屏幕键盘内', 'On-screen keyboard'],
  'gphelp.d12': ['A 输入 · B 退格 · Y 空格 · Start 完成 · Select 取消', 'A Type · B Backspace · Y Space · Start Done · Select Cancel'],
  'gphelp.foot': [
    '游戏全屏运行时手柄由 RetroArch 接管；切回 RetroX Win 窗口后自动恢复界面导航。按 <kbd>B</kbd>、<kbd>Select</kbd> 或 <kbd>Start</kbd> 关闭本说明。',
    'While a game runs fullscreen, RetroArch takes over the gamepad; switching back to the RetroX Win window restores UI navigation. Press <kbd>B</kbd>, <kbd>Select</kbd> or <kbd>Start</kbd> to close this help.'
  ]
};

  window.RetroXUI = { ICONS, icon, STATIC_I18N };
})();
