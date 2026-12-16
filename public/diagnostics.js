import publicDsn from './diagnostics-config.js';

const consentKey = 'michaelmwu-diagnostics-consent-v1';
const siteOrigin = 'https://michaelmwu.com';

function parseDsn(value) {
  try {
    const dsn = new URL(value);
    if (dsn.origin === 'https://sentry.travelwithmoo.com' &&
        /^[a-f0-9]{32}$/i.test(dsn.username) && !dsn.password &&
        /^\/\d+\/?$/.test(dsn.pathname) && !dsn.search && !dsn.hash) {
      const project = dsn.pathname.split('/')[1];
      return new URL(`/api/${project}/envelope/`, dsn.origin);
    }
  } catch {
    // A missing or invalid public configuration disables diagnostics.
  }
}

function hasConsent() {
  try {
    return navigator.globalPrivacyControl !== true &&
      localStorage.getItem(consentKey) === 'allowed';
  } catch {
    return false;
  }
}

function installDiagnostics(endpoint) {
  const form = document.createElement('fieldset');
  form.innerHTML = '<legend>Error diagnostics</legend>' +
    '<label><input type="checkbox"> Share basic error reports</label>' +
    '<p>If you opt in, we send the error category and time to Moo Sentry and keep the report for 30 days.</p>' +
    '<details><summary>Privacy details</summary>' +
    '<p>Restricted operational logs may include IP address, path, time, status, and browser user agent.</p></details>';
  const checkbox = form.querySelector('input');
  const description = form.querySelector('p');
  description.id = 'diagnostics-description';
  checkbox.setAttribute('aria-describedby', description.id);
  const disclosure = description.textContent;
  const refreshPreference = () => {
    checkbox.disabled = navigator.globalPrivacyControl === true;
    checkbox.checked = hasConsent();
    description.textContent = checkbox.disabled
      ? 'Error reporting is off because Global Privacy Control is enabled.'
      : disclosure;
  };
  checkbox.addEventListener('change', () => {
    try {
      localStorage.setItem(consentKey, checkbox.checked && !checkbox.disabled ? 'allowed' : 'declined');
    } catch {
      // A preference that cannot be stored does not enable reporting.
    }
    refreshPreference();
  });
  window.addEventListener('storage', refreshPreference);
  refreshPreference();
  form.className = 'error-diagnostics';
  const style = document.createElement('link');
  style.rel = 'stylesheet';
  style.href = '/diagnostics.css';
  document.head.append(style);
  document.querySelector('main').append(form);

  const sent = new Set();
  function report(kind) {
    if (!hasConsent() || sent.has(kind)) return;
    sent.add(kind);
    try {
      const eventId = crypto.randomUUID().replaceAll('-', '');
      const timestamp = new Date().toISOString();
      const body = [
        { event_id: eventId, dsn: publicDsn, sent_at: timestamp },
        { type: 'event' },
        { event_id: eventId, timestamp, platform: 'javascript', level: 'error', message: kind }
      ].map(value => JSON.stringify(value)).join('\n') + '\n';
      void fetch(endpoint, {
        method: 'POST',
        body,
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        redirect: 'error'
      }).catch(() => {});
    } catch {
      // Reporting never interferes with the page.
    }
  }

  window.addEventListener('error', event => {
    if (event instanceof ErrorEvent) report('Unhandled browser error');
  });
  window.addEventListener('unhandledrejection', () => report('Unhandled browser rejection'));
}

const endpoint = parseDsn(publicDsn);
if (endpoint && location.origin === siteOrigin) installDiagnostics(endpoint);
