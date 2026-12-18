// One editable page for both clients. Run on each Metro start and iOS export.
// Mark browser-only markup and JS with the paired "pwa" comments in index.html.
const fs = require('node:fs');
const path = require('node:path');
const source = path.join(__dirname, '..', 'index.html');
const output = path.join(__dirname, 'ui.js');
const web = fs.readFileSync(source, 'utf8').replace(/\r\n/g, '\n');
const phone = web
  .replace(/<!-- pwa -->[\s\S]*?<!-- \/pwa -->\n/g, '')
  .replace(/^\/\/ pwa\n[\s\S]*?^\/\/ \/pwa\n/gm, '')
  .replace('function installGuide(){\n}', "function installGuide(){return ''}")
  .replace("if(hsNative){hostMessage('ready')}else{\n}", "hostMessage('ready');")
  .replace('const hsNative=false;', 'const hsNative=true;')
  .replaceAll('@media (max-width:719px),(pointer:coarse) and (max-height:540px),(display-mode:standalone)', '@media (min-width:0px)');
if (!phone.includes('const hsNative=true;') || !phone.includes("hostMessage('ready');") ||
    !phone.includes('window.flowScheduled=') || phone.includes('serviceWorker.register(') ||
    phone.includes('rel="manifest"')) {
  throw new Error('HomeSound: index.html içində Expo bölmələrini yoxla.');
}
const js = 'export default ' + JSON.stringify(phone) + ';\n';
if (!fs.existsSync(output) || fs.readFileSync(output, 'utf8') !== js) {
  fs.writeFileSync(output, js, 'utf8');
}
