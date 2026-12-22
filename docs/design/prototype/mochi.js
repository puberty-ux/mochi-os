// Mochi Glass: shared data for every screen (apps, looks, wallpapers, logo).
window.MOCHI = (function () {
  // id, name, icon, tile tone (d dark, l light, s silver), colour pair
  var A = [
    ['web', 'Firefox', 'globe-hemisphere-west', 'd', '#ff9b4a', '#e2402f', 'Internet'],
    ['files', 'Files', 'folder', 's', '#6fb4ff', '#2f6fe0', 'System'],
    ['writer', 'Writer', 'file-text', 'l', '#69a8ff', '#2257c9', 'Productivity'],
    ['calc', 'Calc', 'table', 'd', '#5fd68f', '#1d8f52', 'Productivity'],
    ['impress', 'Impress', 'presentation-chart', 's', '#ffa86b', '#dd5a26', 'Productivity'],
    ['term', 'Terminal', 'terminal', 'd', '#5a5f70', '#1c1e28', 'Development'],
    ['ai', 'Mochi AI', 'sparkle', 'l', '#c79bff', '#7a3ff0', 'AI'],
    ['settings', 'Settings', 'gear-fine', 's', '#a9b1c2', '#5a6276', 'System'],
    ['software', 'Software', 'bag', 'd', '#ff8fb1', '#d43f7c', 'System'],
    ['calendar', 'Calendar', 'calendar-blank', 'l', '#ff8d84', '#d9363f', 'Productivity'],
    ['weather', 'Weather', 'cloud-sun', 's', '#7fd0ff', '#2c8ee0', 'Internet'],
    ['music', 'Music', 'music-notes', 'l', '#ff86c8', '#c22c9a', 'Multimedia'],
    ['video', 'Video Player', 'play-circle', 'd', '#9a8bff', '#4b39d6', 'Multimedia'],
    ['camera', 'Camera', 'camera', 's', '#7be0d2', '#1f9c93', 'Graphics'],
    ['papers', 'Papers', 'book-open-text', 'l', '#ffb36b', '#d86a1b', 'Graphics'],
    ['images', 'Image Viewer', 'image', 'd', '#8be07a', '#2f9b48', 'Graphics'],
    ['notes', 'Text Editor', 'note-pencil', 'l', '#ffd75e', '#e09a14', 'Utilities'],
    ['calcu', 'Calculator', 'calculator', 'd', '#ffb45c', '#e0701a', 'Utilities'],
    ['contacts', 'Contacts', 'user-circle', 's', '#8fb8ff', '#4a63d8', 'Utilities'],
    ['tasks', 'Task Manager', 'chart-line-up', 'd', '#64dcb0', '#16906c', 'System']
  ].map(function (a) {
    return { id: a[0], name: a[1], cls: 'i f-' + a[2], tone: 't ' + a[3], vars: { '--c1': a[4], '--c2': a[5] }, cat: a[6] };
  });
  var by = {}; A.forEach(function (a) { by[a.id] = a; });
  var IMG = {"first-light": ["38661acb6bf8578747d8840c2cc225ee", "a233a66692602144a6d27794551b3c96"], "first-light-dusk": ["ad6efe799cd4de4c006854c2742ce6ba", "48d77d3a523b6591763f57a8c22d683f"], "eclipse": ["93070b5f97cd3f1e38d69443d36c5f89", "4a7f961b2c120d4ed754a481611652ba"], "drift-mono": ["a628643f501a02ebdd1cb0581af041d2", "73fbc882f4e4f9063f11e92aea4102a3"], "mochi-light": ["51a50c8164f691458053062afc3bd806", "ba2cefc4b3540b5f9094f3b67de09c6d"], "mochi-dark": ["c7ff3b82439016762476249e41e8c6e7", "98f56f14ec2bdbfab3e60dd27436cdf9"], "silver-forms": ["ae8ad3b04b2e7e448aca8799a954f66e", "86b2bd2e77e9599973743a811ae0ffd3"], "colour-forms": ["c6a1bc5837f084fe177f851409a05100", "4a530e24d2aea3957281b0226c2b9747"], "drift": ["2038d2ca1aefdf3d321ec29c69542f04", "8ef3431795f486730b782ce5a74f445b"], "descent": ["bfe0325b66c9b0a1b948537c991d0fb6", "831a2ffb81e03c8dc9d957e8abd052e1"]};
  var img = function (id, small) { return '/_blob/' + (IMG[id] || IMG['first-light'])[small ? 1 : 0]; };
  var W = [
    ['first-light', 'First Light', 'Monochrome'], ['silver-forms', 'Silver Forms', 'Monochrome'],
    ['descent', 'Descent', 'Monochrome'], ['drift-mono', 'Drift, silver', 'Monochrome'], ['eclipse', 'Eclipse', 'Monochrome'],
    ['first-light-dusk', 'First Light, dusk', 'Colour'], ['colour-forms', 'Colour Forms', 'Colour'], ['drift', 'Drift', 'Colour'],
    ['mochi-light', 'Mochi Hills', 'Original'], ['mochi-dark', 'Mochi Hills, night', 'Original']
  ].map(function (w) { return { id: w[0], name: w[1], kind: w[2], src: img(w[0]), th: img(w[0], true) }; });
  // look id -> name, css class, icon style, the wallpaper it suggests
  var L = {
    pure: ['Pure Monochrome', 'pure', 'mono', 'first-light'],
    silver: ['Soft Silver', 'silver', 'mono', 'silver-forms'],
    graphite: ['Dark Graphite', 'graphite', 'mono', 'eclipse'],
    colour: ['Colourful Glass', 'colour', 'colour', 'first-light-dusk'],
    custom: ['Custom', 'graphite', 'tint', 'drift-mono']
  };
  var CUSTOM = { '--tint': '12,40,36', '--btint': '8,30,27', '--dtint': '30,84,74', '--wtint': '12,38,34', '--sheet': 'rgba(6,26,23,.70)', '--pa': '.62', '--acc': '#7fe3c0', '--onacc': '#06241c', '--sel': '#7fe3c0', '--selfg': '#06241c', '--fg2': '#b9d6cd', '--sat': '1.3' };
  return { img: img, apps: A, by: by, walls: W, looks: L, custom: CUSTOM };
})();
