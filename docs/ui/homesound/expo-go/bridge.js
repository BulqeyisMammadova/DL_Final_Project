// All inputs pass through this small allowlist. No message provides code or a URL.
const names = new Map([
  ['door', 'Qapı döyülür'],
  ['bell', 'Qapı zəngi çalır'],
  ['baby', 'Körpə ağlayır'],
  ['alarm', 'Siqnal səslənir'],
]);
const scope = 'homesound.flow.ios.v1';
const storeKey = '@' + scope + '/ui';
const seconds = 8;
const validId = id => Number.isSafeInteger(id) && id >= 0;
const requestId = id => scope + '.' + id;
const fromFlow = req => req?.content?.data?.source === scope &&
  validId(req.content.data.id) && req.identifier === requestId(req.content.data.id);
const parseState = data => {
  if (typeof data !== 'string' || data.length > 65536) return null;
  try {
    const state = JSON.parse(data);
    return state && typeof state === 'object' && !Array.isArray(state) ? data : null;
  } catch { return null; }
};

export function makeBridge(N, storage, run, imageFor = async () => null) {
  let ready = false;
  let generation = 0;
  let pending = null;
  let lastResponse = '';
  let writes = Promise.resolve();
  let jobs = Promise.resolve();
  const handled = new Set();

  function note(msg) {
    if (ready) run('flowNativeNote', msg);
  }

  function open() {
    if (ready && pending !== null) {
      run('flowOpenEvent', pending);
      pending = null;
    }
  }

  function tap(response) {
    const req = response?.notification?.request;
    if (!fromFlow(req)) return;
    const fingerprint = req.identifier + '-' + response.notification.date;
    if (fingerprint === lastResponse) return;
    lastResponse = fingerprint;
    pending = req.content.data.id;
    open();
    try { N.clearLastNotificationResponse(); } catch {}
  }

  async function restore() {
    ready = false;
    const start = ++generation;
    let data = null;
    let failed = false;
    try {
      await writes;
      data = parseState(await storage.getItem(storeKey));
    } catch { failed = true; }
    if (start !== generation) return;
    ready = true;
    run('flowRestore', data);
    open();
    if (failed) note('Əvvəlki tarixçəni açmaq mümkün olmadı.');
  }

  function save(data) {
    const text = parseState(data);
    if (text === null) return;
    writes = writes.then(() => storage.setItem(storeKey, text))
      .catch(() => note('Telefon yaddaşını yoxla. Tarixçə saxlanmadı.'));
  }

  async function cancel(identifier) {
    await Promise.all([
      N.cancelScheduledNotificationAsync(identifier),
      N.dismissNotificationAsync(identifier)
    ]);
  }

  async function clear() {
    // Never cancel another Expo project's notifications.
    const [scheduled, visible] = await Promise.all([
      N.getAllScheduledNotificationsAsync(), N.getPresentedNotificationsAsync()
    ]);
    const mine = [...scheduled, ...visible.map(n => n.request)].filter(fromFlow);
    await Promise.all([...new Set(mine.map(n => n.identifier))].map(cancel));
    handled.clear();
  }

  async function notify({ id, key, v }) {
    if (!names.has(key) || typeof v !== 'boolean' || !validId(id) || handled.has(id)) return;
    handled.add(id);
    if (handled.size > 200) handled.delete(handled.values().next().value);
    let p = await N.getPermissionsAsync();
    if (p.status === 'undetermined') {
      p = await N.requestPermissionsAsync({ ios: {
        allowAlert: true, allowBadge: false, allowSound: true,
      } });
    }
    const quiet = p.ios?.status === N.IosAuthorizationStatus.PROVISIONAL;
    if (!p.granted && !quiet) {
      note('iPhone ayarlarında Expo Go üçün bildiriş icazəsini aç.');
      return;
    }
    let image;
    try {
      const file = await imageFor(key);
      if (typeof file === 'string' && file.startsWith('file://') && file.endsWith('.png')) image = file;
    } catch {
      // A missing attachment must not prevent the text alert.
    }
    const request = {
      identifier: requestId(id),
      content: {
        title: 'HomeSound · Sınaq',
        body: names.get(key),
        sound: v ? 'default' : false,
        data: { source: scope, id, key, sound: v },
      },
      trigger: { type: N.SchedulableTriggerInputTypes.TIME_INTERVAL, seconds, repeats: false },
    };
    if (image) request.content.image = image;
    try {
      await N.scheduleNotificationAsync(request);
    } catch (e) {
      if (!image) throw e;
      delete request.content.image;
      await N.scheduleNotificationAsync(request);
    }
    if (ready) run('flowScheduled', { id, end: Date.now() + seconds * 1000 });
    note(quiet || p.ios?.allowsDisplayOnLockScreen === false
      ? '8 saniyə sonra Bildiriş Mərkəzini yoxla. Kilid ekranı üçün icazəyə bax.'
      : 'Sınaq üçün ekranı kilidlə. Bildiriş 8 saniyəyə planlandı.');
  }

  // Persist independently of a system permission dialog. Order cancellations after scheduling.
  function receive(text) {
    if (typeof text !== 'string' || text.length > 140000) return;
    let m;
    try { m = JSON.parse(text); } catch { return; }
    if (!m || typeof m !== 'object') return;
    if (m.type === 'ready') return restore();
    if (!ready) return;
    if (m.type === 'save') return save(m.data);
    const task = m.type === 'notify' ? () => notify(m)
      : m.type === 'seen' && validId(m.id) ? () => cancel(requestId(m.id))
      : m.type === 'clear' ? () => clear() : null;
    if (!task) return;
    jobs = jobs.then(task).catch(() => note('Sınaq bildirişini yoxla. iOS əməliyyatı tamamlamadı.'));
    return jobs;
  }

  return { receive, tap, reset() { ready = false; generation++; } };
}
