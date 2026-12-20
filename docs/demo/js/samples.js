// expected is the text drawn in the image, from the dataset labels
// (word-to-number samples show words, not the digits the player types).
export const SAMPLES = [
  { name: 'Krypton/map', src: '../thumbs/out_Archy-X_Krypton_map.png', roi: null },
  { name: 'haq/mapcha', src: 'samples/haq_mapcha_map.png', roi: [28, 68, 71, 46] },
  { name: 'XProtect/code', src: 'samples/xprotect_code.png', roi: null, expected: '5dqnZ9' },
  { name: 'Limbo/symbols', src: 'samples/limbofilter_symbols.png', roi: [19, 22, 84, 76], expected: 'БЬ5' },
  { name: 'Limbo/digits', src: 'samples/limbofilter_digits.png', roi: [15, 20, 94, 83], expected: '9183' },
  { name: 'Limbo/map', src: 'samples/limbofilter_map.png', roi: [4, 34, 105, 69], expected: 'четыреста двадцать три' },
  { name: 'Limbo photo/bold', src: 'samples/limbo_photo_bold.png', roi: [18, 24, 101, 89], expected: '756' },
  { name: 'Limbo photo/flat', src: 'samples/limbo_photo_flat.png', roi: [19, 26, 89, 82], expected: '007' },
  { name: 'Limbo photo/shadow-filled', src: 'samples/limbo_photo_shadow_filled.png', roi: [10, 21, 101, 98], expected: '798' },
  { name: 'Limbo photo/shadow-hollow', src: 'samples/limbo_photo_shadow_hollow.png', roi: [13, 28, 98, 89], expected: '258' },
  { name: 'GalleryCaptcha/ru-web', src: 'samples/gallery_ru_web.png', roi: [24, 23, 103, 44], expected: 'cVejm' },
  { name: 'CaptchaVerifyZ/map', src: 'samples/captchaverifyz_map.png', roi: [24, 48, 80, 28], expected: 'AYKZB' }
];
