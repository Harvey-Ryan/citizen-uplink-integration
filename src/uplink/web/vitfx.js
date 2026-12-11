// Toad Uplink: the ON FOOT figure's status icons (hologram status pull, 2026-12-09; owner: "pull all the hologram
// capabilities and images ... status effects ... and all that"). A column of the game's own status pictures beside the
// figure (its visor's icons, drawn in our meaning colours: green fine, amber watch it, red danger, flashing = it is
// taking your health, grey = not known), each lit by the game's own levels (read from the game's files, 4.10: Toad
// Uplink to-do\Hologram status pull 2026-12-09\01 Game status levels.md). toad-uplink.ps1 (Get-PersonModel "vit")
// says each one's colour and number; the words are here. Point at one (or tap it) = its card: what it is, what the
// game does to you at each level, how to fix it. Our own code and words; the pictures are the game's own.
import { esc, stc } from './util.js';
import { HurtCard } from './hurt.js';

// the game's own pictures (Data\UI\Textures\Vector\Visor\Status, one colour each in the game too): [viewBox, shapes]
const ICON = {
  hunger: ['0 0 128 128', '<path d="M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2 C42.5,76.2,42.5,76.2,42.5,76.2z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M45.9,26.9h-5.7 v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9c0,0,0,0,0-0.1v-2.3C46.5,27.4,46,27,45.9,26.9z M45.9,26.9h-5.7v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9 c0,0,0,0,0-0.1v-2.3C46.5,27.4,46,27,45.9,26.9z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M45.9,26.9h-5.7v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9 c0,0,0,0,0-0.1v-2.3C46.5,27.4,46,27,45.9,26.9z M45.9,26.9h-5.7v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9c0,0,0,0,0-0.1v-2.3 C46.5,27.4,46,27,45.9,26.9z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M42.5,76.2 c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M48.9,49.7 l21.5-12.4V12.4L48.9,0L27.4,12.4v24.9l10.6,6.1l-3.6,7.3l-6-3.5L2.1,62.4v30.4L28.4,108l15.1-8.7l5.8,6.2l-3.1,1.8v13.8l12,6.9 l12-6.9v-13.8l-12-6.9l-4.8,2.8L47.5,97l7.2-4.2V62.4L38.3,53l3.6-7.3L48.9,49.7z M53.4,14.9h8.5V35h-4.4V18.9h-4.1V14.9z M28.4,68.6H16.4v5.6h11.3V79H16.4v10.3h-5.4V63.6h17.5V68.6z M41.1,70.4c1.2,0,2.5,0.4,3.5,1c0.7,0.5,1.9,1.6,2.3,2.1 c0.6,0.7,0.9,1.7,0.9,2.8v6.1H35.6v1.3c0.4,0.6,1.2,1.2,1.4,1.2h4.3c0.2,0,1-0.6,1.4-1c0.1-0.1,0.1-0.1,0.1-0.1l0.1-0.2l0.3,0.1 l4.6,1.3l-0.2,0.4c-0.5,1.1-2.2,2.8-3,3.3c-1,0.6-2.3,1-3.4,1H37c-1.3,0-2.6-0.3-3.5-0.9c-0.7-0.5-1.9-1.6-2.2-2.1 c-0.6-0.8-0.9-1.8-0.9-2.8v-7.5c0-1,0.3-2,0.9-2.8c0.4-0.5,1.5-1.6,2.2-2.1c0.9-0.6,2.3-1,3.5-1H41.1z M35.8,35V14.9h10.1 c0.9,0,1.9,0.3,2.7,0.8c0.5,0.4,1.6,1.4,1.9,1.8c0.6,0.7,0.7,1.6,0.7,2.2v2.4c0,1.4-0.6,2.2-1.2,2.8c0.7,0.7,1.2,1.4,1.2,2.8v2.5 c0,0.8-0.2,1.6-0.7,2.2l0,0c-0.3,0.4-1.4,1.5-1.9,1.8c-0.7,0.5-1.8,0.8-2.7,0.8H35.8z M46.8,30.2C46.8,30.2,46.8,30.2,46.8,30.2 l0-2.4c-0.3-0.4-0.8-0.9-1-0.9h-5.7v4.1h5.7C46,31,46.6,30.6,46.8,30.2z M46.8,22.2v-2.4c-0.3-0.5-0.8-0.9-1-0.9h-5.7V23h5.7 C46,23,46.6,22.6,46.8,22.2z M35.6,76.2v1.7h6.9v-1.6c0,0,0-0.1,0-0.1c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37 C36.7,75.1,36,75.6,35.6,76.2z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2 C42.5,76.2,42.5,76.2,42.5,76.2z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M45.9,26.9h-5.7 v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9c0,0,0,0,0-0.1v-2.3C46.5,27.4,46,27,45.9,26.9z M45.9,26.9h-5.7v4.1h5.7c0.1,0,0.7-0.4,0.9-0.9 c0,0,0,0,0-0.1v-2.3C46.5,27.4,46,27,45.9,26.9z M45.8,18.9h-5.7V23h5.7c0.1,0,0.7-0.5,0.9-0.9v-2.4C46.5,19.4,46,18.9,45.8,18.9z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M42.5,76.2c-0.3-0.4-0.9-0.9-1.3-1.1c0,0-0.1,0-0.1,0H37c-0.3,0-1,0.6-1.4,1.1v1.7h6.9L42.5,76.2C42.5,76.2,42.5,76.2,42.5,76.2z M91.6,120.6C91.6,120.6,91.5,120.6,91.6,120.6c2.9-3.5,8-10,12.2-18.5c4.6-3.3,17.6-14.1,19.5-29.4C120.4,84.5,110.6,93.4,106,97 c3.1-7.6,5.3-16.4,5-25.8c1.5-2.5,7.2-13,4-23.2c1.7,8.8-3,16.5-4.4,18.6c-1.4-11.4-6.8-23.7-18.8-35.8 c9.4,12.6,13.6,24.5,14.6,35.4c-9-17.1-25.7-20.6-26.4-20.8c0.6,0.2,21.4,8.1,26.6,28.2c-0.4,8.5-2.6,16.3-5.7,23 c-4.4-27.1-28-33.2-28-33.2s25,12,25,39c-3.4,6-7.2,10.9-10.5,14.6c-6.2-5.9-17.4-19-17.4-37.5c0-29.7,13.6-37.8,6.7-61.4 c4.1,2.4,41.1,13.8,47.2,52.2S91.6,120.6,91.6,120.6z"/>'],
  thirst: ['0 0 128 128', '<path d="M48.9,43.6c-3.7,5.4-7.5,10.5-11,15.4c-0.8,0.1-1.5,0.2-2.3,0.2c-7.5,0-13.5-5.6-13.5-13.9 c0-8.4,11-15.2,13.5-26.7C37.9,29.3,47.6,36,48.9,43.6z M67.9,17.2C61.1,48.5,31,67.3,31,90.1c0,22.8,16.5,38,36.9,38 c20.4,0,36.9-15.2,36.9-38C104.8,67.3,74.7,48.5,67.9,17.2z M88.4,0c-1.6,7.5-8.9,12-8.9,17.5c0,5.5,4,9.1,8.9,9.1 c4.9,0,8.9-3.7,8.9-9.1C97.3,12,90,7.5,88.4,0z"/>'],
  temp: ['0 0 128 128', '<path d="M91.1,69.5l0.3,3.7L90,74.2l-3-1.5c-0.4-0.2-0.7-0.6-0.8-1l-1.4-5.6c0-0.1,0-0.1,0-0.2l-0.6-4.5 c0-0.1-0.1-0.3-0.1-0.4l-5.9-13.7c-0.1-0.2-0.2-0.5-0.2-0.8l-0.1-1.9c0-0.1,0-0.2-0.1-0.4l-1-4.5l-1.2,6.3c0,0.1,0,0.2,0,0.3 l0.5,10.3c0,0.2-0.1,0.3-0.1,0.5L77.6,76c0.1,0.4,0.1,0.9,0,1.3l-1,9.6c-0.1,0.7,0,1.4,0.2,2.1l1.2,4.9c0.1,0.5,0.2,0.9,0.2,1.4 l0.2,11.1c0,0.4,0,0.8-0.1,1.2l-1.2,6.6c0,0.1,0,0.2,0,0.3l1.1,7.1c0,0.5,0.2,0.9,0.5,1.2l3,2.9l-0.7,2.2h-7.5 c-0.5,0-0.9-0.2-1.2-0.5l-1.1-1.1l0.8-3.7c0-0.1,0-0.3,0-0.4l-1.2-10.8c0-0.4-0.1-0.8-0.2-1.3l-2.7-11.9c-0.1-0.4-0.1-0.8-0.2-1.3 l-0.1-8.6c0-0.3,0-0.6-0.1-0.9l-3.2-22.9h-1l-3.2,22.4C60,87.4,60,87.7,60,88l-0.1,8.6c0,0.4-0.1,0.8-0.2,1.3L57,109.7 c-0.1,0.4-0.1,0.8-0.2,1.3l-1.2,11.4c0,0.1,0,0.3,0,0.4l0.8,3.7l-1.1,1.1c-0.3,0.3-0.8,0.5-1.2,0.5h-7.5l-0.7-2.2l3-2.9 c0.3-0.3,0.5-0.8,0.5-1.2l1.1-7.7c0-0.1,0-0.2,0-0.3l-1.2-6.6c-0.1-0.4-0.1-0.8-0.1-1.2l0.2-11.1c0-0.5,0.1-0.9,0.2-1.4l1.2-4.9 c0.2-0.7,0.2-1.4,0.2-2.1l-1-9.6c0-0.4,0-0.9,0-1.3L51.8,57c0-0.1-0.1-0.2-0.1-0.4l0.5-10.3c0-0.1,0-0.2,0-0.3l-1-5.3l-0.8,3.5 c0,0.1,0,0.2-0.1,0.4l-0.1,1.9c0,0.3-0.1,0.5-0.2,0.8L44,61.1c-0.1,0.1-0.1,0.3-0.1,0.4L43.3,66c0,0.1,0,0.1,0,0.2l-1.4,5.6 c-0.1,0.4-0.4,0.8-0.8,1l-3,1.5l-1.5-0.9l0.3-3.7l-0.4-1l0.5-3.6c0.1-0.3,0.2-0.7,0.5-0.9l1.9-1.9c0.3-0.2,0.4-0.6,0.5-0.9l1.9-14.1 c0-0.3,0.2-0.7,0.3-0.9l1.6-2.5c0.1-0.2,0.2-0.4,0.3-0.6L48.8,26c0.1-0.2,0.2-0.4,0.4-0.5l1.6-0.9c0.2-0.2,0.4-0.4,0.7-0.6l7-2.5 c0.2-0.1,0.4-0.1,0.6-0.1h9.2c0.2,0,0.4,0,0.6,0.1l7,2.5c0.1,0,0.2,0.2,0.3,0.3c0.2,0,0.4,0,0.6,0.1l1.9,1c0.2,0.1,0.4,0.3,0.4,0.5 L84,43c0.1,0.2,0.2,0.4,0.3,0.6l1.6,2.5c0.2,0.3,0.3,0.6,0.3,0.9l1.9,14.1c0,0.4,0.2,0.7,0.5,0.9l1.9,1.9c0.2,0.2,0.4,0.6,0.5,0.9 l0.5,3.6L91.1,69.5z M57.5,14.1l0.7,0.2l0.8,2l2,2.2c0.2,0.3,0.6,0.4,1,0.4h3.6c0.4,0,0.7-0.2,1-0.4l2-2.2l0.7-2l0.8-0.2l0.7-2.2 l0.3-3.1l-0.7-0.7l-0.3-4.6c0-0.5-0.3-0.9-0.7-1.2l-2.4-1.7c-0.6-0.4-1.3-0.6-2-0.6h-2.6c-0.7,0-1.4,0.2-2,0.6l-2.4,1.7 c-0.4,0.3-0.6,0.7-0.7,1.2l-0.3,4.5l-0.6,0.8l0.3,3.1L57.5,14.1z"/>'],
  air: ['0 0 49.7 40.3', '<path d="M24.6,2c0.5,0,0.9,0.1,1.4,0.2c0.3,0.1,0.5,0.8,0.5,1.3c0,3.6,0.1,7.3,0,10.9c0,1,0.3,1.7,1.2,2.2 c0.5,0.3,1,0.6,1.7,1.1c0-0.9,0-1.7,0-2.5c0-0.8,0-1.6,0.1-2.4c0.3-1.9,1.4-3.1,3.2-3.7c0.7-0.2,1.4-0.4,2.1-0.4 c1.2,0,2.3,0.4,3.1,1.5c1.7,2.3,3.3,4.7,4.7,7.2c2.3,4.1,4,8.5,5,13.1c0,0.1,0.5,2-0.5,3.8c-1.1,2.4-3.7,3.9-6.3,3.9 c-0.5,0-0.9,0-1.4-0.1c-1.7-0.4-3.4-0.8-5.1-1.4c-2.8-0.9-4.6-2.9-4.8-5.9c-0.1-2.1,0-6.4,0-6.4l0-2.8c-1.6-1.1-3-2-4.6-3 c-1.5,1-3,2-4.6,3l0,2.9c0,0,0.1,4.8-0.2,7.2c-0.3,2.7-2.2,4.3-4.8,5.1c-1.6,0.5-3.2,0.9-4.8,1.3c-0.5,0.1-1,0.1-1.5,0.1 c-4.2,0-8.1-3.5-6.7-8.7C4,23,6.9,17,10.7,11.4c1.3-1.9,2.9-2.7,4.5-2.7c0.9,0,1.7,0.2,2.5,0.6c1.8,0.9,2.5,2.5,2.6,4.4 c0,1.2,0,2.4,0,3.9c0.9-0.7,1.8-1.2,2.5-1.8c0.3-0.2,0.3-0.8,0.3-1.2c0-3.7,0-7.4,0-11.1c0-0.6,0-1.3,0.6-1.4C24,2,24.3,2,24.6,2 M24.6,0c-0.5,0-0.9,0-1.3,0.1c-1,0.2-2.2,1-2.2,3.3l0,0.1l0,1.6c0,1.5,0,3.1,0,4.6c-0.6-0.9-1.4-1.6-2.5-2.2 c-1.1-0.6-2.3-0.9-3.4-0.9c-2.4,0-4.6,1.3-6.1,3.6C4.9,16.4,2.1,22.6,0.4,29c-0.8,2.8-0.3,5.6,1.4,7.7c1.7,2.2,4.4,3.5,7.3,3.5 c0.6,0,1.3-0.1,1.9-0.2c1.5-0.3,3.1-0.7,5-1.3c3.6-1.1,5.8-3.5,6.2-6.8c0.3-2.5,0.2-7.2,0.2-7.4l0-1.8l0.7-0.4l1.9-1.3l1.6,1.1 l0.9,0.6l0,1.7c0,0.4-0.1,4.5,0,6.6c0.2,3.7,2.4,6.4,6.1,7.7c1.9,0.6,3.7,1.1,5.4,1.4c0.6,0.1,1.2,0.2,1.8,0.2c3.5,0,6.7-2,8.1-5 c1.2-2.2,0.8-4.5,0.7-5.2c-1.2-5-2.9-9.6-5.2-13.6c-1.6-2.9-3.2-5.3-4.8-7.5c-1.1-1.5-2.8-2.3-4.7-2.3c-0.9,0-1.8,0.2-2.7,0.5 c-1.5,0.5-2.7,1.4-3.5,2.5c0-1.9,0-3.9,0-6.3c0-0.1,0-2.7-2-3.2C25.9,0.1,25.3,0,24.6,0L24.6,0z"/>'],
  airBad: ['0 0 49.7 40.3', '<path d="M49.4,31.7c-1.1-5.1-2.9-10-5.4-14.6c-1.5-2.8-3.2-5.5-5.1-8c-0.9-1.2-2-1.7-3.3-1.7c-0.8,0-1.5,0.2-2.3,0.4 c-1.9,0.7-3.1,2-3.5,4.1c-0.1,0.9-0.1,1.8-0.1,2.7c0,0.9,0,1.8,0,2.8c-0.8-0.6-1.3-0.9-1.8-1.2c-1-0.6-1.3-1.3-1.3-2.4 c0.1-4,0-8.1,0-12.1c0-0.6-0.2-1.3-0.5-1.4c-0.5-0.1-1-0.2-1.5-0.2c-0.3,0-0.6,0-1,0.1C23,0.2,23,1,23,1.7c0,4.1,0,8.2,0,12.4 c0,0.4,0,1.1-0.3,1.3c-0.8,0.7-1.7,1.2-2.7,2c0-1.7,0-3,0-4.3c-0.1-2.1-0.9-3.9-2.8-4.9c-0.9-0.4-1.7-0.7-2.7-0.7 c-1.7,0-3.5,0.9-4.9,3c-4.1,6.2-7.2,12.9-9.1,20.1c-1.5,5.8,2.7,9.7,7.2,9.7c0.5,0,1.1,0,1.6-0.1c1.7-0.4,3.5-0.9,5.2-1.4 c2.8-0.9,4.9-2.7,5.2-5.7c0.3-2.7,0.2-8,0.2-8v-3.2c1.7-1.1,3.3-2.2,5-3.3c1.7,1.1,3.2,2.1,5,3.3v3.1c0,0-0.1,4.8,0,7.1 c0.2,3.3,2.2,5.6,5.2,6.6c1.8,0.7,3.7,1.1,5.5,1.6c0.5,0.1,1,0.1,1.5,0.1c2.8,0,5.6-1.7,6.8-4.3C49.9,34,49.4,31.8,49.4,31.7z M14.4,33.3h-3.7v-4.2h3.7C14.4,29.1,14.4,33.3,14.4,33.3z M14.1,26.7h-3l-0.3-11.4h3.7L14.1,26.7z M39.2,33.3h-3.7v-4.2h3.7V33.3z M38.9,26.7h-3l-0.3-11.4h3.7L38.9,26.7z"/>'],
  drug: ['0 0 128 128', '<path d="M83.7,14.4c-1.2-4.7-4.1-8.6-8.2-11c-4.1-2.5-9-3.2-13.6-2c-4.7,1.2-8.6,4.1-11,8.2l-36,60.5 c-5.1,8.5-2.3,19.6,6.3,24.7c2.8,1.7,6,2.5,9.2,2.5c1.5,0,3-0.2,4.5-0.6c4.7-1.2,8.6-4.1,11-8.2l36-60.5 C84.2,23.9,84.9,19.1,83.7,14.4z M80,27l-17.3,29L35.3,39.7l17.3-29c2.2-3.7,5.7-6.3,9.8-7.3c1.3-0.3,2.6-0.5,4-0.5 c2.8,0,5.6,0.8,8.1,2.3c3.7,2.2,6.3,5.7,7.3,9.8C82.8,19.1,82.2,23.4,80,27z"/><path d="M115.6,109.3L95.8,63.2c-1.4-3.2-3.9-5.7-7.2-7c-3.2-1.3-6.8-1.3-10,0.1c-3.2,1.4-5.7,3.9-7,7.2 c-1.3,3.2-1.3,6.8,0.1,10l19.8,46.1c2.1,5,7,7.9,12.1,7.9c1.7,0,3.5-0.3,5.1-1.1c3.2-1.4,5.7-3.9,7-7.2 C117,116,117,112.5,115.6,109.3z M73.5,64.2c1.1-2.8,3.2-4.9,5.9-6.1c2.7-1.2,5.7-1.2,8.5-0.1c2.8,1.1,4.9,3.2,6.1,5.9l9.5,22.1 l-20.4,8.7l-9.5-22.1C72.4,70,72.4,67,73.5,64.2z"/><path d="M78.1,67.9c-0.2,0-0.5-0.1-0.7-0.2c-0.5-0.4-0.7-1.1-0.3-1.6c1.3-1.9,3.3-3.2,5.5-3.6c2.2-0.5,4.4,0,6.3,1.2 c0.5,0.4,0.7,1.1,0.3,1.6c-0.4,0.5-1.1,0.7-1.6,0.3c-1.3-0.9-2.8-1.2-4.4-0.9c-1.6,0.3-3,1.3-4,2.7C78.8,67.7,78.5,67.9,78.1,67.9z"/><path d="M56.6,16.3c-0.3,0-0.5-0.1-0.8-0.2c-0.7-0.4-1-1.4-0.6-2.1c1.6-2.8,4.2-4.8,7.1-5.7c3-0.9,6.1-0.5,8.8,1 c0.7,0.4,1,1.4,0.6,2.1c-0.4,0.7-1.4,1-2.1,0.6c-1.9-1.1-4.1-1.4-6.3-0.7c-2.2,0.7-4.1,2.2-5.3,4.3C57.6,16,57.1,16.3,56.6,16.3z"/>'],
  rad: ['0 0 63.37 59.13', '<path d="M31.69,20.3c2.07,0,4.01,0.56,5.68,1.52L47.51,4.24C42.85,1.55,37.45,0,31.69,0 c-5.78,0-11.19,1.56-15.86,4.26l10.16,17.58C27.66,20.86,29.61,20.3,31.69,20.3z"/><path d="M63.37,31.67l-20.3,0.01c0,0,0,0,0,0.01c0,4.21-2.29,7.88-5.69,9.85l10.16,17.58 C57,53.63,63.37,43.41,63.37,31.69C63.37,31.68,63.37,31.67,63.37,31.67z"/><path d="M20.3,31.69L0,31.71c0.01,11.73,6.39,21.95,15.86,27.43L26,41.54C22.6,39.58,20.31,35.9,20.3,31.69z"/><circle cx="31.67" cy="31.19" r="7.62"/>'],
};
const svg = k => { const i = ICON[k]; return i ? `<svg viewBox="${i[0]}" fill="currentColor" aria-hidden="true">${i[1]}</svg>` : ''; };

// each status: its name, what it is, the game's own levels (what it does to you there) and how to fix it
const VIT = {
  hunger: { name: 'NUTRITION', icon: 'hunger',
    what: 'How fed you are: 100 is full. It falls by itself, from full to Starved in about 3 hours, faster when you run, jump or fight and when you are cold.',
    levels: [['25', 'The game warns you: low.'], ['15', 'Starved: muffled hearing, red at the edges of your eyes, your stomach growls.'], ['5', 'You lose health.']],
    fix: 'Eat something: food from your backpack, a shop or a vending machine.' },
  thirst: { name: 'HYDRATION', icon: 'thirst',
    what: 'How much water you have: 100 is full. It falls faster than food, from full to Dehydrated in about 2 hours, faster when you run, jump or fight and when you are hot.',
    levels: [['25', 'The game warns you: low.'], ['15', 'Dehydrated: blurred vision and a headache.'], ['5', 'You lose health.']],
    fix: 'Drink something: a drink from your backpack, a shop or a vending machine.' },
  temp: { name: 'BODY TEMP', icon: 'temp',
    what: 'Your own body\'s temperature: 36.5 °C is normal. Your suit keeps it there while the air outside stays inside the suit\'s range (SUIT TEMP on this card).',
    levels: [['35 °C', 'Too cold (hypothermia): shivering, muffled hearing, bright light hurts, you get hungry faster.'], ['31 °C', 'You lose health.'],
      ['38 °C', 'Too hot (hyperthermia): a headache, flashes in your eyes, you get thirsty faster.'], ['42 °C', 'You lose health.']],
    fix: 'Get inside or out of the weather, or wear an undersuit or armour made for the temperature out here.' },
  air: { name: 'AIR', icon: 'air', iconBad: 'airBad',
    what: 'The air you breathe and the oxygen you have. Where the air isn\'t safe, only a helmet on your head keeps you breathing.',
    levels: [['Air not safe', 'Keep your helmet on.'], ['Low oxygen', 'You start to suffocate.'], ['Almost none', 'You lose health.']],
    fix: 'Put your helmet on, get somewhere with safe air, or use an oxygen pen.' },
  drug: { name: 'DRUG LEVEL', icon: 'drug',
    what: 'How much medicine is in your blood. Every med pen and the ParaMed add to it; it wears off by itself, about 1 point a minute.',
    levels: [['50', 'Mildly intoxicated: your aim sways, double vision, wheezing, you move slower.'], ['75', 'Intoxicated: you stagger and steer badly, and hits knock you about more.'],
      ['100', 'Overdosed: you pass out and lose health.']],
    fix: 'Let it wear off, and don\'t take another pen until it\'s down.' },
  rad: { name: 'RADIATION', icon: 'rad',
    what: 'Radiation where you are. Your suit soaks up some of it; what gets through builds up in your body and fades again once you\'re out of it.',
    levels: [['1,000', 'Radiation sickness: dark spots in your eyes.'], ['3,300', 'Worse, and you lose health.'], ['6,600', 'Severe: you lose health faster.']],
    fix: 'Leave the area, or wear a suit made against radiation.',
    // (the game sends a radiation number, but it has never been above 0 for us yet: which of these it is isn't known)
    unsure: 'The game sends a radiation number, but the app can\'t tell yet which of these levels it means.' } };
const ORDER = ['hunger', 'thirst', 'temp', 'air', 'drug', 'rad'];

// the card of one status, beside the CHARACTER panel like a body part's (hurt.js): its look and its place are the
// same; point at it with the mouse = shown while the pointer stays, a tap = kept open (a tap on it again, off it, its
// X or Esc closes it)
class VitCard extends HurtCard {
  constructor(host) { super(host); this.key = null; this.it = null; }
  show(it, e) {
    clearTimeout(this.goT);
    if (this.key === it.k && this.pinned) { this.close(); return; }
    this.key = it.k; this.it = it; this.part = it.k; this.pinned = true;
    if (e) this.y = e.clientY;
    this.draw();
  }
  hover(it, e) {
    clearTimeout(this.goT);
    if (this.pinned) return;
    if (!it) { this.goT = setTimeout(() => { if (!this.pinned && !this.overCard) this.close(); }, 250); return; }
    if (e) this.y = e.clientY;
    if (this.key === it.k && this.el) return;
    this.key = it.k; this.it = it; this.part = it.k;
    this.draw();
  }
  // new numbers from the game: an open card follows
  setItem(it) {
    if (!this.key) return;
    if (!it) { this.close(); return; }
    this.it = it;
    if (this.el) this.draw();
  }
  close() { super.close(); this.key = null; this.it = null; }
  draw() {
    const it = this.it, w = it && VIT[it.k];
    if (!w) return;
    const col = it.state === 'amber' || it.state === 'red' ? it.state : it.state === 'grey' ? 'grey' : 'ok';
    const now = [it.v, it.word].filter(Boolean).join(' · ');
    let html = `<button class="hc-x" type="button" aria-label="Close">✕</button><div class="hc-part">${esc(w.name)}</div>`;
    html += now ? `<div class="hc-sev">${esc(now)}</div>` : '';
    if (it.note) html += `<div class="hc-txt">${esc(it.note)}</div>`;
    html += `<div class="hc-k">WHAT IT IS</div><div class="hc-txt">${esc(w.what)}</div>`;
    html += `<div class="hc-k">THE GAME'S LEVELS</div>` + w.levels.map(([a, b]) => `<div class="pk-r"><span>${esc(a)}</span><b>${esc(b)}</b></div>`).join('');
    if (w.unsure && it.state !== 'green' && it.state !== 'grey') html += `<div class="hc-txt vc-uns">${esc(w.unsure)}</div>`;
    html += `<div class="hc-k">FIX IT</div><div class="hc-txt">${esc(w.fix)}</div>`;
    html += `<div class="hc-ft">The levels and the picture are the game's own.</div>`;
    if (!this.el) {
      this.el = document.createElement('div');
      this.el.className = 'hurtcard pcard vcard';
      this.el.addEventListener('click', e => { if (e.target.closest('.hc-x')) this.close(); });
      this.el.addEventListener('pointerenter', () => { this.overCard = true; clearTimeout(this.goT); });
      this.el.addEventListener('pointerleave', () => { this.overCard = false; if (!this.pinned) this.goT = setTimeout(() => { if (!this.pinned && !this.overCard) this.close(); }, 250); });
      document.body.appendChild(this.el);
      document.addEventListener('keydown', this.onKey);
      document.addEventListener('pointerdown', this.onDoc, true);
      window.addEventListener('resize', this.onSize);
    }
    this.el.dataset.col = col;
    this.el.classList.toggle('pin', this.pinned);
    this.el.innerHTML = html;
    this.place();
  }
}

// the column of icons, kept in the figure's 3D picture (pages.js feedFigure): update(list) with the model's "vit"
// ([{ k, state, v, word, flash, note }]); other() = the figure's body-part card, closed when a status card opens
export class VitIcons {
  constructor(host, other) {
    this.el = document.createElement('div');
    this.el.className = 'vfx';
    this.el.setAttribute('role', 'group');
    this.el.setAttribute('aria-label', 'Your status');
    host.appendChild(this.el);
    this.card = new VitCard(this.el);
    this.other = other;
    this.list = [];
    this.sig = '';
    const itOf = e => { const b = e.target.closest && e.target.closest('[data-vi]'); return b ? this.list.find(x => x.k === b.dataset.vi) || null : null; };
    this.el.addEventListener('click', e => {
      const it = itOf(e);
      if (!it) return;
      const o = this.other && this.other();
      if (o) o.close();
      this.card.show(it, e);
    });
    // (a mouse: the card while the pointer is on the icon, like the body parts; a finger: the tap above)
    this.el.addEventListener('pointerover', e => {
      if (e.pointerType === 'touch') return;
      const it = itOf(e);
      if (!it) return;
      const o = this.other && this.other();
      if (o && !o.pinned) o.close();
      this.card.hover(it, e);
    });
    this.el.addEventListener('pointerout', e => {
      if (e.pointerType === 'touch') return;
      if (e.relatedTarget && this.el.contains(e.relatedTarget) && itOf({ target: e.relatedTarget })) return;
      this.card.hover(null, e);
    });
  }
  update(list) {
    const by = new Map((Array.isArray(list) ? list : []).filter(it => it && VIT[it.k]).map(it => [it.k, it]));
    this.list = ORDER.filter(k => by.has(k)).map(k => by.get(k));
    const sig = JSON.stringify(this.list);
    if (sig !== this.sig) {
      this.sig = sig;
      this.el.innerHTML = this.list.map(it => {
        const w = VIT[it.k];
        const ic = it.state === 'red' && w.iconBad ? w.iconBad : w.icon;
        const lab = [w.name, it.v, it.word].filter(Boolean).join(': ');
        return `<button type="button" class="vi ${stc(it.state)}${it.flash ? ' fl' : ''}" data-vi="${esc(it.k)}" aria-label="${esc(lab)}">${svg(ic)}<b>${esc(it.v || '—')}</b></button>`;
      }).join('');
      this.el.hidden = !this.list.length;
    }
    this.card.setItem(this.list.find(x => x.k === this.card.key));
  }
  dispose() {
    this.card.close();
    this.card.io.disconnect();
    this.el.remove();
  }
}