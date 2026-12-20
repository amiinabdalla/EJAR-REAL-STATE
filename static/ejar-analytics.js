/* Optional public-page measurement. Do not send form values, URLs with queries,
   contact details, property titles, or account identifiers. */
(() => {
  'use strict';
  const id = 'G-GHR3M3RFLL';
  const key = 'ejar_analytics_consent_v1';
  const path = location.pathname;
  if (!(path === '/' || /^\/property\/\d+\/?$/.test(path))) return;
  const panel = document.getElementById('ejar-analytics-choice');
  const allow = document.getElementById('ejar-analytics-allow');
  const deny = document.getElementById('ejar-analytics-deny');
  const settings = document.getElementById('ejar-analytics-settings');
  if (!panel || !allow || !deny || !settings) return;
  let choice = '';
  try { choice = localStorage.getItem(key) || ''; } catch (_) {}
  let started = false;
  const page = {
    page_location: location.origin + path,
    page_title: path === '/' ? 'EJAR Home' : 'EJAR Property',
    page_referrer: ''
  };
  try {
    const ref = new URL(document.referrer);
    if (ref.origin !== location.origin && ['http:', 'https:'].includes(ref.protocol))
      page.page_referrer = ref.origin + '/';
  } catch (_) {}
  function start() {
    if (started || choice !== 'yes') return;
    started = true;
    window['ga-disable-' + id] = false;
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
    window.gtag('consent', 'default', {
      analytics_storage: 'granted', ad_storage: 'denied',
      ad_user_data: 'denied', ad_personalization: 'denied'
    });
    window.gtag('js', new Date());
    window.gtag('config', id, {
      ...page, send_page_view: false, allow_google_signals: false,
      allow_ad_personalization_signals: false
    });
    window.gtag('event', 'page_view', {...page, send_to: id});
    const script = document.createElement('script');
    script.async = true;
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
    script.referrerPolicy = 'no-referrer';
    document.head.appendChild(script);
  }
  function event(name) {
    if (choice === 'yes' && started) window.gtag('event', name, {...page, send_to: id});
  }
  function choose(value) {
    choice = value;
    try { localStorage.setItem(key, value); } catch (_) {}
    panel.hidden = true;
    if (value === 'yes') start();
    else {
      window['ga-disable-' + id] = true;
      if (started) {
        window.gtag('consent', 'update', {analytics_storage: 'denied'});
        // Disable the loaded tag immediately; reload without loading it.
        for (const entry of document.cookie.split(';')) {
          const name = entry.split('=')[0].trim();
          if (name === '_ga' || name.startsWith('_ga_')) {
            document.cookie = name + '=; Max-Age=0; Path=/';
            document.cookie = name + '=; Max-Age=0; Path=/; Domain=' + location.hostname;
          }
        }
        location.reload();
      }
    }
  }
  allow.addEventListener('click', () => choose('yes'));
  deny.addEventListener('click', () => choose('no'));
  settings.addEventListener('click', () => { panel.hidden = false; allow.focus(); });
  settings.hidden = false;
  panel.hidden = choice === 'yes' || choice === 'no';
  start();
  document.addEventListener('click', e => {
    const target = e.target instanceof Element ? e.target : null;
    if (!target) return;
    const link = target.closest('a[href]');
    if (link) {
      const href = new URL(link.href, location.origin);
      if (href.hostname === 'wa.me') event('whatsapp_click');
      else if (href.origin === location.origin && /^\/property\/\d+\/?$/.test(href.pathname)) event('listing_click');
      else if (href.origin === location.origin && ['/add', '/add-property', '/add_property'].includes(href.pathname)) event('add_property_click');
    }
    if (target.closest('#shareBtn')) event('share_click');
    if (target.closest('#tabOurs, #tabGoogle')) event('map_tab_click');
  });
  document.addEventListener('submit', e => {
    if (e.target.id === 'filters') event('property_filter');
  }, true);
})();
