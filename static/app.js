/* Sparkcrew — Marketplace SPA (Internshala / Apna / Snagajob / Instawork inspired) */

(() => {
  'use strict';

  const CATEGORIES = [
    { q: 'billing', title: 'Store & Billing', sub: 'Counters, POS & shelves', icon: 'bag', tone: 'cat-blue' },
    { q: 'cafe', title: 'Cafes & Food', sub: 'Barista, server & prep', icon: 'coffee', tone: 'cat-amber' },
    { q: 'event', title: 'Events & Pop-ups', sub: 'Weekends, stalls & crew', icon: 'calendar', tone: 'cat-violet' },
    { q: 'pharmacy', title: 'Pharmacy Help', sub: 'Counter & packing', icon: 'heart', tone: 'cat-rose' },
    { q: 'tutor', title: 'Tutoring & Office', sub: 'Data entry & Excel', icon: 'book', tone: 'cat-teal' },
    { q: 'packing', title: 'Stock & Dispatch', sub: 'Inventory & errands', icon: 'box', tone: 'cat-green' },
  ];

  const POPULAR_AREAS = [
    'Indiranagar', 'Koramangala', 'HSR Layout', 'Jayanagar',
    'Malleshwaram', 'Whitefield', 'BTM Layout', 'MG Road / Brigade Rd',
  ];

  const state = {
    meta: null,
    stats: null,
    user: null,
    csrf: null,
    route: '/',
    jobs: [],
    filters: { q: '', area: '', job_type: '', pay_type: '', shift_window: '' },
    studentTab: 'shifts',
    employerTab: 'applicants',
    studentApps: [],
    employerJobs: [],
    employerApps: [],
    notifications: [],
    auditLogs: [],
    adminData: null,
    howRole: 'student',
    authRole: 'student',
    profileSkills: [],
    jobSkills: [],
    pollTimer: null,
    lastLoaded: { student: 0, employer: 0, admin: 0, jobs: 0 },
    searchTimer: null,
  };

  const ICONS = {
    zap: '<path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    pin: '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0116 0z"/><circle cx="12" cy="10" r="3"/>',
    bell: '<path d="M18 8a6 6 0 10-12 0c0 7-3 7-3 7h18s-3 0-3-7"/><path d="M13.7 21a2 2 0 01-3.4 0"/>',
    shield: '<path d="M12 2l8 4v6c0 5-3.4 9.5-8 10-4.6-.5-8-5-8-10V6l8-4z"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 018 0v4"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    check: '<path d="M20 6L9 17l-5-5"/>',
    x: '<path d="M18 6L6 18M6 6l12 12"/>',
    trash: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M6 6l1 14h10l1-14"/>',
    download: '<path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
    arrowRight: '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
    bag: '<path d="M6 7h12l1 13H5L6 7z"/><path d="M9 7V5a3 3 0 016 0v2"/>',
    coffee: '<path d="M17 8h1a4 4 0 010 8h-1"/><path d="M3 8h14v9a4 4 0 01-4 4H7a4 4 0 01-4-4V8z"/>',
    calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    heart: '<path d="M12 21s-7-4.5-9-9a5 5 0 019-3 5 5 0 019 3c-2 4.5-9 9-9 9z"/>',
    book: '<path d="M4 19.5A2.5 2.5 0 016.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z"/>',
    box: '<path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/>',
  };
  function icon(name, cls = 'icon') {
    return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  }

  const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(v) { return String(v ?? '').replace(/[&<>"']/g, (ch) => ESC_MAP[ch]); }
  function safeUrl(url) {
    const s = String(url || '').trim();
    return /^(\/|https?:\/\/|tel:)/.test(s) ? esc(s) : '#';
  }
  function initials(name) {
    return String(name || 'S').trim().split(/\s+/).slice(0, 2).map((w) => w[0] || '').join('').toUpperCase() || 'S';
  }
  function fmtDate(iso) {
    if (!iso) return '';
    try { return new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }); }
    catch { return String(iso); }
  }
  function payBadge(job) {
    if (job.pay_type === 'student_decides') {
      return `<div class="job-pay-badge neg"><strong>Student decides</strong><span>Propose rate</span></div>`;
    }
    const amt = Number(job.pay_amount || 0).toLocaleString('en-IN');
    const unit = { hourly: 'per hour', weekly: 'per week', monthly: 'per month' }[job.pay_type] || job.pay_type;
    return `<div class="job-pay-badge"><strong>₹${esc(amt)}</strong><span>${esc(unit)}</span></div>`;
  }
  function statusPill(status) {
    const map = {
      applied: ['pill pill-blue', 'Applied'],
      shortlisted: ['pill pill-amber', 'Shortlisted'],
      interview: ['pill pill-amber', 'Visit store'],
      verified: ['pill pill-green', 'ID verified'],
      hired: ['pill pill-green', 'Hired'],
      declined: ['pill pill-red', 'Not selected'],
      withdrawn: ['pill', 'Withdrawn'],
    };
    const [cls, text] = map[status] || ['pill', status];
    return `<span class="${cls}">${esc(text)}</span>`;
  }
  function idPill(status) {
    if (status === 'verified') return `<span class="pill pill-green">${icon('check')} ID verified</span>`;
    if (status === 'submitted') return `<span class="pill pill-blue">${icon('lock')} ID encrypted</span>`;
    if (status === 'purged') return `<span class="pill">ID erased</span>`;
    return `<span class="pill pill-amber">Add ID</span>`;
  }

  function jobProgressHtml(app) {
    const steps = ['Applied', 'Shortlisted', 'ID Check', 'Booked', 'Paid'];
    if (app.status === 'declined' || app.status === 'withdrawn') {
      const label = app.status === 'declined' ? 'Not selected' : 'Withdrawn';
      return `
        <div class="job-progress">
          <div class="job-progress-head"><span>Shift progress</span><span style="color:var(--danger)">${esc(label)}</span></div>
          <div class="job-progress-track"><div class="job-progress-fill closed" style="width:100%"></div></div>
        </div>
      `;
    }
    let stage = 1;
    let pct = 20;
    let stageText = 'Application sent';
    if (app.status === 'shortlisted') { stage = 2; pct = 40; stageText = 'Shortlisted'; }
    else if (app.status === 'interview') { stage = 2; pct = 50; stageText = 'Visit store'; }
    else if (app.status === 'verified') { stage = 3; pct = 65; stageText = 'ID verified in person'; }
    else if (app.status === 'hired') { stage = 4; pct = 82; stageText = 'Booked / Hired'; }
    if (app.payment_done_at) { stage = 5; pct = 100; stageText = 'Payment done'; }

    return `
      <div class="job-progress">
        <div class="job-progress-head">
          <span>${esc(stageText)}</span>
          <span>${esc(pct)}%</span>
        </div>
        <div class="job-progress-track">
          <div class="job-progress-fill ${stage === 5 ? 'done' : ''}" style="width:${pct}%"></div>
        </div>
        <div class="job-steps-mini">
          ${steps.map((lbl, idx) => {
            const num = idx + 1;
            const cls = stage === 5 ? 'reached complete' : num < stage ? 'reached' : num === stage ? 'reached current' : '';
            return `<div class="job-step-dot ${cls}">${esc(lbl)}</div>`;
          }).join('')}
        </div>
      </div>
    `;
  }

  function toast(msg, kind = 'ok') {
    const root = document.getElementById('toast-root');
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }
  function openModal(html) {
    const root = document.getElementById('modal-root');
    root.innerHTML = `<div class="modal-backdrop" id="modal-backdrop">${html}</div>`;
    root.querySelector('#modal-backdrop').addEventListener('click', (e) => { if (e.target.id === 'modal-backdrop') closeModal(); });
    root.querySelectorAll('[data-close-modal]').forEach((b) => b.addEventListener('click', closeModal));
  }
  function closeModal() { document.getElementById('modal-root').innerHTML = ''; }

  async function api(path, opts = {}) {
    const headers = new Headers(opts.headers || {});
    if (opts.json !== undefined) {
      headers.set('Content-Type', 'application/json');
      opts.body = JSON.stringify(opts.json);
      delete opts.json;
    }
    if ((opts.method || 'GET').toUpperCase() !== 'GET' && state.csrf) headers.set('X-Sparkscrew-CSRF', state.csrf);
    const res = await fetch(path, { ...opts, headers, credentials: 'same-origin' });
    const ct = res.headers.get('content-type') || '';
    if (!ct.includes('application/json')) {
      if (!res.ok) throw new Error(`Request failed (${res.status})`);
      return res;
    }
    const data = await res.json();
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.code = data.code;
      err.status = res.status;
      throw err;
    }
    return data;
  }

  const ROUTES = ['/', '/jobs', '/how-it-works', '/student', '/employer', '/waitlist', '/security', '/login', '/signup', '/admin'];
  function navigate(path) {
    const clean = ROUTES.includes(path) ? path : '/';
    if (window.location.pathname !== clean) window.history.pushState({}, '', clean);
    state.route = clean;
    window.scrollTo({ top: 0 });
    render();
    // Skip extra network call for static/auth routes; refresh data silently if already loaded
    if (clean === '/student' || clean === '/employer' || clean === '/admin' || (clean === '/jobs' && state.user)) {
      const key = clean === '/student' ? 'student' : clean === '/employer' ? 'employer' : clean === '/admin' ? 'admin' : 'jobs';
      const isFresh = Date.now() - state.lastLoaded[key] <= 15000;
      if (!isFresh) loadRouteData({ silent: state.lastLoaded[key] > 0 });
    }
  }
  window.addEventListener('popstate', () => {
    state.route = ROUTES.includes(window.location.pathname) ? window.location.pathname : '/';
    render();
    loadRouteData();
  });

  async function boot() {
    try {
      const [meta, stats, me] = await Promise.all([api('/api/meta'), api('/api/stats'), api('/api/auth/me')]);
      state.meta = meta;
      state.stats = stats;
      state.user = me.user;
      state.csrf = me.csrf_token;
      if (state.user && window.location.pathname === '/') {
        state.route = state.user.role === 'employer' ? '/employer' : state.user.role === 'admin' ? '/admin' : '/student';
        window.history.replaceState({}, '', state.route);
      }
    } catch { toast('Could not reach server.', 'err'); }
    state.route = ROUTES.includes(window.location.pathname) ? window.location.pathname : '/';
    render();
    await loadRouteData();
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(pollCounters, 30000);
  }

  async function pollCounters() {
    if (document.hidden) return;
    try {
      if (state.user) {
        const [stats, me] = await Promise.all([api('/api/stats'), api('/api/auth/me')]);
        state.stats = stats;
        const prev = state.user.unread_notifications || 0;
        state.user = me.user;
        state.csrf = me.csrf_token;
        if (state.user && state.user.unread_notifications > prev) { toast('New notification received.'); renderTopbar(); }
      } else {
        state.stats = await api('/api/stats');
      }
    } catch { /* silent */ }
  }

  function switchStudentTab(tab) {
    if (state.studentTab === tab) return;
    state.studentTab = tab;
    render();
    if ((tab === 'shifts' || tab === 'apps' || tab === 'notifications') && Date.now() - state.lastLoaded.student > 15000) {
      loadRouteData({ silent: true });
    }
  }

  function switchEmployerTab(tab) {
    if (state.employerTab === tab) return;
    state.employerTab = tab;
    render();
    if (tab !== 'post' && Date.now() - state.lastLoaded.employer > 15000) {
      loadRouteData({ silent: true });
    }
  }

  async function loadRouteData(opts = {}) {
    const startRoute = state.route;
    try {
      if (state.route === '/jobs' && state.user) {
        await fetchJobs();
        state.lastLoaded.jobs = Date.now();
      }
      if (state.route === '/student' && state.user?.role === 'student') {
        state.profileSkills = [...(state.user.skills || [])];
        const reqs = [api('/api/student/applications'), api('/api/notifications')];
        if (state.studentTab === 'shifts') reqs.push(fetchJobs());
        const [apps, notifs] = await Promise.all(reqs);
        state.studentApps = apps.applications;
        state.notifications = notifs.notifications;
        state.user.unread_notifications = notifs.unread_count;
        state.lastLoaded.student = Date.now();
      }
      if (state.route === '/employer' && state.user?.role === 'employer') {
        const [jobs, apps, notifs, audit] = await Promise.all([
          api('/api/employer/jobs'), api('/api/employer/applications'), api('/api/notifications'), api('/api/audit-logs'),
        ]);
        state.employerJobs = jobs.jobs;
        state.employerApps = apps.applications;
        state.notifications = notifs.notifications;
        state.user.unread_notifications = notifs.unread_count;
        state.auditLogs = audit.logs;
        state.lastLoaded.employer = Date.now();
      }
      if (state.route === '/admin' && state.user?.role === 'admin') {
        const [ov, audit] = await Promise.all([api('/api/admin/overview'), api('/api/audit-logs')]);
        state.adminData = ov;
        state.auditLogs = audit.logs;
        state.lastLoaded.admin = Date.now();
      }
    } catch (e) {
      if (!opts.silent) toast(e.message, 'err');
    }
    if (state.route === startRoute) {
      // Avoid interrupting a user actively typing in Post a Shift, Profile, or ID Vault forms
      const typingForm = opts.silent && (
        (state.route === '/employer' && state.employerTab === 'post') ||
        (state.route === '/student' && (state.studentTab === 'profile' || state.studentTab === 'idvault'))
      );
      if (!typingForm) render();
    }
  }

  async function fetchJobs() {
    const qs = new URLSearchParams();
    Object.entries(state.filters).forEach(([k, v]) => { if (v) qs.set(k, v); });
    state.jobs = (await api(`/api/jobs?${qs.toString()}`)).jobs;
  }

  // ---------------- Header & Footer ----------------
  function renderTopbar() {
    const u = state.user;
    const unread = u?.unread_notifications || 0;
    const waitlistOpen = Boolean(state.stats?.cap_reached);
    const nav = u
      ? [['/jobs', 'Jobs'], ...(waitlistOpen ? [['/waitlist', 'Waitlist']] : []), ['/security', 'Safety']]
      : [['/', 'Home'], ['/jobs', 'Jobs'], ['/how-it-works', 'How it works'], ...(waitlistOpen ? [['/waitlist', 'Waitlist']] : []), ['/security', 'Safety']];
    if (u?.role === 'student') nav.unshift(['/student', 'Student Hub']);
    if (u?.role === 'employer') nav.unshift(['/employer', 'Employer Hub']);
    if (u?.role === 'admin') nav.unshift(['/admin', 'Admin']);

    const right = u
      ? `<button class="notif-btn" id="open-alerts">${icon('bell')}<span>Alerts</span>${unread > 0 ? `<span class="notif-dot">${esc(unread)}</span>` : ''}</button>
         <button class="btn btn-outline btn-sm" id="logout-btn">Log out</button>`
      : `<button class="btn btn-outline btn-sm" data-nav="/login">Log in</button>
         <button class="btn btn-primary btn-sm" data-nav="/signup">${state.stats?.cap_reached ? 'Join waitlist' : 'Sign up'}</button>`;

    document.getElementById('topbar').innerHTML = `
      <div class="container topbar-inner">
        <div class="brand" data-nav="/">
          <span class="brand-mark">${icon('zap')}</span>
          <span>Sparkcrew</span>
        </div>
        <nav class="nav-links" aria-label="Main navigation">
          ${nav.map(([h, l]) => `<button class="nav-link ${state.route === h ? 'active' : ''}" data-nav="${h}">${esc(l)}</button>`).join('')}
        </nav>
        <div class="nav-actions">${right}</div>
      </div>
    `;
    document.querySelectorAll('#topbar [data-nav]').forEach((el) => el.addEventListener('click', () => navigate(el.dataset.nav)));
    document.getElementById('logout-btn')?.addEventListener('click', async () => {
      try { await api('/api/auth/logout', { method: 'POST' }); } catch { /* ignore */ }
      state.user = null;
      state.csrf = null;
      state.jobs = [];
      state.filters = { q: '', area: '', job_type: '', pay_type: '', shift_window: '' };
      state.studentTab = 'shifts';
      state.employerTab = 'applicants';
      state.studentApps = [];
      state.employerJobs = [];
      state.employerApps = [];
      state.notifications = [];
      state.auditLogs = [];
      state.adminData = null;
      state.profileSkills = [];
      state.jobSkills = [];
      state.lastLoaded = { student: 0, employer: 0, admin: 0, jobs: 0 };
      api('/api/stats').then((st) => { state.stats = st; }).catch(() => {});
      navigate('/');
    });
    document.getElementById('open-alerts')?.addEventListener('click', () => {
      if (state.user.role === 'student') {
        if (state.route === '/student') switchStudentTab('notifications');
        else { state.studentTab = 'notifications'; navigate('/student'); }
      } else if (state.user.role === 'employer') {
        if (state.route === '/employer') switchEmployerTab('notifications');
        else { state.employerTab = 'notifications'; navigate('/employer'); }
      } else navigate('/admin');
    });
  }

  function renderFooter() {
    document.getElementById('footer').innerHTML = `
      <div class="container">
        <div class="footer-grid">
          <div>
            <div class="brand" style="color:#fff" data-nav="/">
              <span class="brand-mark">${icon('zap')}</span>
              <span>Sparkcrew</span>
            </div>
            <p class="mt-12" style="max-width:300px">Part-time and full-time shifts for students across Bengaluru, Karnataka.</p>
          </div>
          <div>
            <h4>For Students</h4>
            <div class="footer-col-links">
              <a href="#" data-nav="/jobs">Browse shifts</a>
              <a href="#" data-nav="/how-it-works">How it works</a>
              <a href="#" data-nav="/signup">Create free account</a>
              <a href="#" data-nav="/waitlist">Join Batch 2 waitlist</a>
            </div>
          </div>
          <div>
            <h4>For Store Owners</h4>
            <div class="footer-col-links">
              <a href="#" data-footer-emp="1">Post a shift</a>
              <a href="#" data-nav="/login">Employer login</a>
            </div>
          </div>
          <div>
            <h4>Trust &amp; Safety</h4>
            <div class="footer-col-links">
              <a href="#" data-nav="/security">Encryption &amp; DPDP</a>
              <a href="#" data-nav="/security">Masked ID policy</a>
            </div>
          </div>
        </div>
        <div class="footer-bottom">
          <span>© 2026 Sparkcrew · Bengaluru</span>
          <span>Encrypted with AES-256-GCM · DPDP-safe masked IDs</span>
        </div>
      </div>
    `;
    document.querySelectorAll('#footer [data-nav]').forEach((el) =>
      el.addEventListener('click', (e) => { e.preventDefault(); navigate(el.dataset.nav); })
    );
    document.querySelector('[data-footer-emp]')?.addEventListener('click', (e) => {
      e.preventDefault();
      state.authRole = 'employer';
      navigate('/signup');
    });
  }

  function render() {
    renderTopbar();
    renderFooter();
    const app = document.getElementById('app');
    switch (state.route) {
      case '/': app.innerHTML = viewHome(); bindHome(); break;
      case '/jobs': app.innerHTML = viewJobsPage(); bindJobsPage(); break;
      case '/how-it-works': app.innerHTML = viewHowPage(); bindHowPage(); break;
      case '/login': app.innerHTML = viewAuth('login'); bindAuth('login'); break;
      case '/signup': app.innerHTML = viewAuth('signup'); bindAuth('signup'); break;
      case '/waitlist': app.innerHTML = viewWaitlist(); bindWaitlist(); break;
      case '/security': app.innerHTML = viewSecurity(); break;
      case '/student': app.innerHTML = viewStudent(); bindStudent(); break;
      case '/employer': app.innerHTML = viewEmployer(); bindEmployer(); break;
      case '/admin': app.innerHTML = viewAdmin(); bindAdmin(); break;
      default: app.innerHTML = viewHome(); bindHome();
    }
    app.querySelectorAll('[data-nav]').forEach((el) => {
      if (el.dataset.boundNav) return;
      el.dataset.boundNav = '1';
      el.addEventListener('click', (e) => { if (el.tagName === 'A') e.preventDefault(); navigate(el.dataset.nav); });
    });
  }

  // ---------------- Shared Helpers ----------------
  function areaOptions(selected = '', includeAll = false) {
    const first = includeAll ? '<option value="">All Bengaluru areas</option>' : '<option value="">Select area</option>';
    return first + (state.meta?.areas || []).map((a) => `<option value="${esc(a)}" ${a === selected ? 'selected' : ''}>${esc(a)}</option>`).join('');
  }

  function jobCardsHtml(showEmptyActions = true) {
    if (state.jobs.length === 0) {
      const hasFilters = Object.values(state.filters).some(Boolean);
      return `
        <div class="empty-card">
          <div class="empty-icon">${icon('bag', 'icon icon-lg')}</div>
          <h3>${hasFilters ? 'No matching shifts found' : 'No live shifts posted yet'}</h3>
          <p>${hasFilters
            ? 'Try clearing your search or choosing a different Bengaluru neighborhood.'
            : 'Real store shifts will appear here as soon as businesses publish them. Drafted sample jobs are removed.'}</p>
          <div class="flex-gap mt-16" style="justify-content:center">
            ${hasFilters
              ? '<button class="btn btn-outline btn-sm" id="clear-filters-empty">Reset filters</button>'
              : showEmptyActions
                ? '<button class="btn btn-primary btn-sm" id="empty-post-btn">Post the first shift</button><button class="btn btn-white btn-sm" id="empty-stu-btn">Sign up as student</button>'
                : ''}
          </div>
        </div>
      `;
    }
    return `
      <div class="jobs-grid">
        ${state.jobs.map((job) => {
          const isLocked = state.user?.role === 'student' && state.user?.jobs_locked;
          const btn = job.has_applied
            ? `<span class="pill pill-green">${icon('check')} Applied</span>`
            : state.user?.role === 'employer'
              ? `<span class="small muted">${esc(job.applicant_count)} applied</span>`
              : isLocked
                ? `<span class="pill pill-red">${icon('lock')} Locked — Pay ₹${esc(state.user.fee_due_inr)}</span>`
                : `<button class="btn btn-primary btn-sm" data-apply-job="${esc(job.id)}">Apply now</button>`;
          return `
            <article class="job-card">
              <div class="job-card-head">
                <div class="job-head-left">
                  <div class="job-avatar">${esc(initials(job.store_name))}</div>
                  <div>
                    <h3>${esc(job.title)}</h3>
                    <div class="job-store">${esc(job.store_name)}</div>
                  </div>
                </div>
                ${payBadge(job)}
              </div>
              <div class="job-meta-pills">
                ${job.distance_label ? `<span class="pill ${job.distance_km !== null && job.distance_km <= 3 ? 'pill-green' : job.distance_km !== null && job.distance_km <= 7 ? 'pill-blue' : ''}">${icon('pin')} ${esc(job.distance_label)}</span>` : ''}
                <span class="pill">${icon('pin')} ${esc(job.area)}</span>
                <span class="pill">${icon('clock')} ${esc(job.shift_label)}</span>
                <span class="pill pill-blue">${esc(job.job_type_label)}</span>
                <span class="pill">${esc(job.shift_days)}</span>
              </div>
              ${job.requirements ? `<p class="job-req">${esc(job.requirements)}</p>` : ''}
              ${job.skills?.length ? `<div class="flex-gap">${job.skills.slice(0, 4).map((s) => `<span class="skill-chip">${esc(s)}</span>`).join('')}</div>` : ''}
              <div class="job-card-foot">
                <span class="small muted">${esc(job.slots)} opening${job.slots === 1 ? '' : 's'}</span>
                ${btn}
              </div>
            </article>
          `;
        }).join('')}
      </div>
    `;
  }

  function bindApplyButtons() {
    document.querySelectorAll('[data-apply-job]').forEach((b) => {
      b.addEventListener('click', () => {
        const job = state.jobs.find((j) => j.id === Number(b.dataset.applyJob));
        if (!job) return;
        if (!state.user) { state.authRole = 'student'; navigate('/signup'); return; }
        if (state.user.role !== 'student') { toast('Sign in as a student to apply.', 'err'); return; }
        openApplyModal(job);
      });
    });
  }

  function openApplyModal(job) {
    const isNeg = job.pay_type === 'student_decides';
    openModal(`
      <div class="modal">
        <div class="modal-head">
          <div><div class="small muted">${esc(job.store_name)} · ${esc(job.area)}</div><h3>${esc(job.title)}</h3></div>
          <button class="modal-close" data-close-modal aria-label="Close">${icon('x')}</button>
        </div>
        <form id="apply-form" class="form-grid">
          ${isNeg ? `
            <div class="alert alert-amber">This store lets you decide the pay. Enter your expected amount below.</div>
            <div class="form-row">
              <div class="field"><label>Expected pay (₹)</label><input class="input" type="number" id="apply-amt" min="10" max="500000" required placeholder="120" /></div>
              <div class="field"><label>Basis</label><select class="select" id="apply-unit"><option value="hourly">Per hour</option><option value="weekly">Per week</option><option value="monthly">Per month</option></select></div>
            </div>
          ` : `<p class="small muted">${esc(job.shift_label)} · ${esc(job.shift_days)} · ₹${esc(job.pay_amount)} (${esc(job.pay_type)})</p>`}
          <div class="field"><label>Short note (optional)</label><textarea class="textarea" id="apply-note" placeholder="Share when you can start."></textarea></div>
          <div class="flex-between">
            <button type="button" class="btn btn-outline" data-close-modal>Cancel</button>
            <button type="submit" class="btn btn-primary">Send application</button>
          </div>
        </form>
      </div>
    `);
    document.getElementById('apply-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const payload = { note: document.getElementById('apply-note').value.trim() };
      if (isNeg) {
        payload.proposed_pay_amount = Number(document.getElementById('apply-amt').value);
        payload.proposed_pay_unit = document.getElementById('apply-unit').value;
      }
      try {
        await api(`/api/jobs/${job.id}/apply`, { method: 'POST', json: payload });
        closeModal();
        toast('Application sent!');
        await fetchJobs();
        if (state.route === '/student') state.studentApps = (await api('/api/student/applications')).applications;
        render();
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  // ---------------- HOME (Minimal Bento Entry Page — no clutter!) ----------------
  function viewHome() {
    const s = state.stats || { student_count: 0, student_cap: 100, spots_left: 100, cap_reached: false, open_jobs_count: 0, employer_count: 0 };
    const pct = Math.min(100, Math.round((s.student_count / Math.max(1, s.student_cap)) * 100));
    const tickerChunk = `
      <span>BENGALURU STUDENT SHIFTS</span><span class="ticker-dot">✦</span>
      <span>ONLY ${esc(s.student_cap)} FREE SPOTS (${esc(s.spots_left)} LEFT)</span><span class="ticker-dot">✦</span>
      <span>7–11 PM &amp; WEEKEND GIGS</span><span class="ticker-dot">✦</span>
      <span>STUDENT DECIDES PAY</span><span class="ticker-dot">✦</span>
      <span>MASKED ID ENCRYPTED</span><span class="ticker-dot">✦</span>
    `;

    return `
      <div class="ticker" aria-hidden="true">
        <div class="ticker-track">${tickerChunk}${tickerChunk}${tickerChunk}</div>
      </div>

      <div class="container bento-wrap">
        <div class="bento-hero">
          <div class="bento-tile tile-main">
            <div>
              <span class="pill">${icon('pin')} Bengaluru, Karnataka</span>
              <h1 class="mt-12">Earn between lectures.</h1>
              <p class="mt-12" style="max-width:520px;font-weight:500;color:#1F2910">Part-time &amp; full-time shifts posted directly by local stores across Bengaluru — hourly, weekly, monthly, or you decide the pay.</p>
            </div>
            <div class="flex-gap">
              <button class="btn btn-ink btn-lg" id="home-jobs-cta">Explore open shifts ${icon('arrowRight')}</button>
              <button class="btn btn-white btn-lg" id="home-emp-cta">Post a shift</button>
            </div>
          </div>

          <div class="bento-tile tile-spots">
            <div class="flex-between">
              <span class="pill pill-amber">${s.cap_reached ? 'Batch 1 Full' : 'Free Beta'}</span>
              <span class="small" style="font-weight:700">${esc(s.spots_left)} left</span>
            </div>
            <div>
              <div class="big-counter">${esc(s.student_count)}<span> / ${esc(s.student_cap)}</span></div>
              <p class="small mt-8" style="color:#EDE9FE;font-weight:500">${s.cap_reached
                ? 'Batch 1 is full — Batch 2 will cost a minimal fee. Hop on the waitlist now.'
                : 'Grab your spot in the first 100 free — Batch 2 will cost a minimal fee.'}</p>
              <div class="progress-track mt-12"><div class="progress-fill ${s.cap_reached ? 'full' : ''}" style="width:${pct}%"></div></div>
            </div>
            <button class="btn btn-primary btn-block" id="spot-cta">${s.cap_reached ? 'Join waitlist' : 'Grab free spot'} ${icon('arrowRight')}</button>
          </div>

          <button class="bento-tile tile-pink" data-nav="/jobs" style="text-align:left">
            <span class="tile-kicker">${icon('lock')} ${state.user ? 'Open feed' : 'Members only'}</span>
            <div class="tile-big-label">${state.user ? `Browse shifts ${icon('arrowRight')}` : `Log in to unlock shifts ${icon('arrowRight')}`}</div>
          </button>

          <button class="bento-tile tile-sky" data-nav="/how-it-works" style="text-align:left">
            <span class="tile-kicker">${icon('zap')} 3 quick steps</span>
            <div class="tile-big-label">See how it works ${icon('arrowRight')}</div>
          </button>
        </div>
      </div>
    `;
  }

  function bindHome() {
    const goStu = () => {
      if (state.user?.role === 'student') navigate('/student');
      else if (state.stats?.cap_reached && !state.user) navigate('/waitlist');
      else { state.authRole = 'student'; navigate('/signup'); }
    };
    const goEmp = () => {
      if (state.user?.role === 'employer') navigate('/employer');
      else { state.authRole = 'employer'; navigate('/signup'); }
    };
    document.getElementById('spot-cta')?.addEventListener('click', goStu);
    document.getElementById('home-emp-cta')?.addEventListener('click', goEmp);
    document.getElementById('home-jobs-cta')?.addEventListener('click', () => navigate('/jobs'));
  }

  // ---------------- DEDICATED /jobs PAGE (Locked until login!) ----------------
  function viewJobsPage() {
    if (!state.user) {
      const s = state.stats || { student_count: 0, student_cap: 100, spots_left: 100, cap_reached: false };
      return `
        <div class="container page-pad">
          <div class="panel" style="max-width:620px;margin:24px auto;text-align:center;background:var(--pink-soft)">
            <div class="empty-icon">${icon('lock', 'icon icon-lg')}</div>
            <span class="pill pill-amber">Members Only</span>
            <h1 class="mt-12" style="font-size:2rem">Sign in to unlock open shifts</h1>
            <p class="mt-12" style="font-weight:500;color:var(--text-2)">
              To protect local stores and students, live shift availability, pay, and locations are visible only after you create an account.
              ${s.cap_reached
                ? ` All ${esc(s.student_cap)} free Batch 1 spots are full — join the Batch 2 waitlist!`
                : ` <strong>${esc(s.spots_left)} of ${esc(s.student_cap)}</strong> free student spots are still open!`}
            </p>
            <div class="flex-gap mt-20" style="justify-content:center">
              <button class="btn btn-primary btn-lg" id="jobs-lock-signup">${s.cap_reached ? 'Join waitlist' : 'Sign up free'}</button>
              <button class="btn btn-white btn-lg" data-nav="/login">Log in</button>
            </div>
          </div>
        </div>
      `;
    }
    const s = state.stats || { employer_count: 0 };
    return `
      <div class="container page-pad">
        <div class="flex-between">
          <div>
            <h1>Open shifts in Bengaluru</h1>
            <p class="small muted mt-8">${state.user?.role === 'student' && state.user?.area ? `Sorted nearest to <strong>${esc(state.user.area)}</strong> first.` : 'Filter by neighborhood, pay structure, or shift window.'}</p>
          </div>
          <button class="btn btn-primary btn-sm" id="jobs-post-btn">Post a shift</button>
        </div>

        <form class="bento-search mt-16" id="hero-search-form">
          <div class="search-input-wrap">${icon('search')}<input id="hero-q" placeholder="Role, store, or skill (billing, cafe...)" value="${esc(state.filters.q)}" /></div>
          <div class="search-input-wrap">${icon('pin')}<select id="hero-area">${areaOptions(state.filters.area, true)}</select></div>
          <button type="submit" class="btn btn-ink">Search</button>
        </form>

        <div class="cat-strip">
          ${CATEGORIES.map((c) => `
            <button class="cat-pill-btn" data-cat-q="${esc(c.q)}">${icon(c.icon)} ${esc(c.title)}</button>
          `).join('')}
        </div>

        <div class="board-split section-gap">
          <aside class="rail-card">
            <div class="flex-between">
              <h3>Filters</h3>
              ${Object.values(state.filters).some(Boolean) ? '<button class="btn btn-ghost btn-sm" id="clear-all" style="padding:3px 8px">Reset</button>' : ''}
            </div>
            <div class="form-grid mt-12">
              <div class="field">
                <label>Pay type</label>
                <select class="select" id="inline-pay">
                  <option value="">Any pay</option>
                  <option value="hourly" ${state.filters.pay_type === 'hourly' ? 'selected' : ''}>Hourly</option>
                  <option value="weekly" ${state.filters.pay_type === 'weekly' ? 'selected' : ''}>Weekly</option>
                  <option value="monthly" ${state.filters.pay_type === 'monthly' ? 'selected' : ''}>Monthly</option>
                  <option value="student_decides" ${state.filters.pay_type === 'student_decides' ? 'selected' : ''}>Student decides</option>
                </select>
              </div>
              <div class="field">
                <label>Shift type</label>
                <select class="select" id="inline-type">
                  <option value="">All types</option>
                  <option value="part_time" ${state.filters.job_type === 'part_time' ? 'selected' : ''}>Part-time</option>
                  <option value="full_time" ${state.filters.job_type === 'full_time' ? 'selected' : ''}>Full-time</option>
                </select>
              </div>
              <div class="field">
                <label>Window</label>
                <select class="select" id="inline-window">
                  <option value="">Any time</option>
                  <option value="morning" ${state.filters.shift_window === 'morning' ? 'selected' : ''}>Morning</option>
                  <option value="afternoon" ${state.filters.shift_window === 'afternoon' ? 'selected' : ''}>Afternoon</option>
                  <option value="evening" ${state.filters.shift_window === 'evening' ? 'selected' : ''}>Evening (7–11 PM)</option>
                </select>
              </div>
            </div>
            <div class="mt-16" style="padding-top:12px;border-top:1.5px dashed var(--ink)">
              <div class="small" style="font-weight:700">${esc(state.jobs.length)} live shift${state.jobs.length === 1 ? '' : 's'}</div>
              <div class="small muted mt-8">${esc(s.employer_count)} store account${s.employer_count === 1 ? '' : 's'}</div>
            </div>
          </aside>

          <div>${jobCardsHtml(true)}</div>
        </div>

        <div class="hoods-tile section-gap">
          <h3>Jump to your hood</h3>
          <div class="hood-cloud">
            ${POPULAR_AREAS.map((area) => `
              <button class="hood-btn ${state.filters.area === area ? 'active' : ''}" data-area-card="${esc(area)}">${esc(area)}</button>
            `).join('')}
          </div>
        </div>
      </div>
    `;
  }

  function bindJobsPage() {
    const goStu = () => {
      if (state.user?.role === 'student') navigate('/student');
      else if (state.stats?.cap_reached && !state.user) navigate('/waitlist');
      else { state.authRole = 'student'; navigate('/signup'); }
    };
    const goEmp = () => {
      if (state.user?.role === 'employer') navigate('/employer');
      else { state.authRole = 'employer'; navigate('/signup'); }
    };
    document.getElementById('jobs-post-btn')?.addEventListener('click', goEmp);
    document.getElementById('jobs-lock-signup')?.addEventListener('click', goStu);
    document.getElementById('empty-post-btn')?.addEventListener('click', goEmp);
    document.getElementById('empty-stu-btn')?.addEventListener('click', goStu);
    document.getElementById('hero-search-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      state.filters.q = document.getElementById('hero-q').value.trim();
      state.filters.area = document.getElementById('hero-area').value;
      await fetchJobs();
      render();
    });
    document.querySelectorAll('[data-cat-q]').forEach((btn) =>
      btn.addEventListener('click', async () => { state.filters.q = btn.dataset.catQ; await fetchJobs(); render(); })
    );
    document.querySelectorAll('[data-area-card]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        const area = btn.dataset.areaCard;
        state.filters.area = state.filters.area === area ? '' : area;
        await fetchJobs();
        render();
      })
    );
    document.getElementById('inline-pay')?.addEventListener('change', async (e) => { state.filters.pay_type = e.target.value; await fetchJobs(); render(); });
    document.getElementById('inline-type')?.addEventListener('change', async (e) => { state.filters.job_type = e.target.value; await fetchJobs(); render(); });
    document.getElementById('inline-window')?.addEventListener('change', async (e) => { state.filters.shift_window = e.target.value; await fetchJobs(); render(); });
    ['clear-all', 'clear-filters-empty'].forEach((id) =>
      document.getElementById(id)?.addEventListener('click', async () => {
        state.filters = { q: '', area: '', job_type: '', pay_type: '', shift_window: '' };
        await fetchJobs();
        render();
      })
    );
    bindApplyButtons();
  }

  // ---------------- DEDICATED /how-it-works PAGE ----------------
  function viewHowPage() {
    const s = state.stats || { student_count: 0, student_cap: 100, spots_left: 100, cap_reached: false };
    const studentSteps = [
      ['01', 'Grab 1 of 100 free spots', 'Sign up free, pick your Bengaluru hood, add skills & optional working hours. Batch 2 costs a minimal fee.'],
      ['02', 'Work & get paid first', 'Apply to shifts & get paid directly by the store. On your first completed payment, a small 20% fee unlocks future jobs (e.g. earn ₹1,000 → ₹200).'],
      ['03', 'Safe in-store ID check', 'Only your masked last 4 ID digits are saved (AES-256-GCM encrypted). Verified in person.'],
    ];
    const storeSteps = [
      ['01', 'Post your shift', 'Need someone 7–11 PM? Drop timing, requirements, and pay — fixed or student-proposed.'],
      ['02', 'Get instant alerts', 'We notify you the moment a student applies. Call or WhatsApp directly from your dashboard.'],
      ['03', 'Verify ID & mark paid', 'Match masked ID in person, delete the photo, and click "Mark Payment Done" once you pay the student.'],
    ];
    const activeSteps = state.howRole === 'store' ? storeSteps : studentSteps;

    return `
      <div class="container page-pad">
        <div class="how-bento">
          <div class="flex-between">
            <div>
              <h1>How Sparkcrew rolls</h1>
              <p class="small muted mt-8">Flip the switch depending on why you're here.</p>
            </div>
            <div class="role-switch">
              <button class="role-switch-btn ${state.howRole === 'student' ? 'active' : ''}" data-how-role="student">For Students</button>
              <button class="role-switch-btn ${state.howRole === 'store' ? 'active' : ''}" data-how-role="store">For Store Owners</button>
            </div>
          </div>
          <div class="steps-row">
            ${activeSteps.map(([num, title, desc]) => `
              <div class="step-item">
                <span class="step-badge">Step ${num}</span>
                <h3>${esc(title)}</h3>
                <p>${esc(desc)}</p>
              </div>
            `).join('')}
          </div>
          <div class="flex-gap mt-20">
            <button class="btn ${state.howRole === 'store' ? 'btn-ink' : 'btn-primary'}" id="how-cta">
              ${state.howRole === 'store' ? 'Post a shift free' : (s.cap_reached ? 'Join student waitlist' : 'Sign up as student')} ${icon('arrowRight')}
            </button>
            <button class="btn btn-white" data-nav="/jobs">Browse shifts</button>
          </div>
        </div>

        <div class="cta-tile section-gap">
          <div>
            <span class="pill">Heads up</span>
            <h2 class="mt-12">${s.cap_reached ? 'Batch 1 hit 100.' : 'Only 100 free student spots.'}</h2>
            <p>${s.cap_reached
              ? 'Grab a spot on the Batch 2 waitlist — zero charge today, minimal fee only when Batch 2 opens.'
              : `Grab your spot in the first ${esc(s.student_cap)} free (${esc(s.spots_left)} left) — Batch 2 will cost a minimal fee.`}</p>
          </div>
          <div>
            <button class="btn btn-ink btn-lg" id="how-band-cta">${s.cap_reached ? 'Join waitlist' : 'Grab free spot'}</button>
          </div>
        </div>
      </div>
    `;
  }

  function bindHowPage() {
    const goStu = () => {
      if (state.user?.role === 'student') navigate('/student');
      else if (state.stats?.cap_reached && !state.user) navigate('/waitlist');
      else { state.authRole = 'student'; navigate('/signup'); }
    };
    const goEmp = () => {
      if (state.user?.role === 'employer') navigate('/employer');
      else { state.authRole = 'employer'; navigate('/signup'); }
    };
    document.querySelectorAll('[data-how-role]').forEach((b) =>
      b.addEventListener('click', () => { state.howRole = b.dataset.howRole; render(); })
    );
    document.getElementById('how-cta')?.addEventListener('click', () => (state.howRole === 'store' ? goEmp() : goStu()));
    document.getElementById('how-band-cta')?.addEventListener('click', goStu);
  }

  // ---------------- AUTH ----------------
  function viewAuth(mode) {
    const isSignup = mode === 'signup';
    const gate = isSignup && state.authRole === 'student' && state.stats?.cap_reached;
    const s = state.stats || { student_count: 0, student_cap: 100, spots_left: 100 };
    return `
      <div class="container page-pad">
        <div class="auth-grid">
          <div class="panel">
            <h2>${isSignup ? 'Create your Sparkcrew account' : 'Welcome back'}</h2>
            <p class="small muted mt-8">${isSignup ? 'Join free as a student or local store owner.' : 'Sign in to continue to your dashboard.'}</p>
            ${isSignup ? `
              <div class="segmented">
                <button class="seg-btn ${state.authRole === 'student' ? 'active' : ''}" data-role="student">Student</button>
                <button class="seg-btn ${state.authRole === 'employer' ? 'active' : ''}" data-role="employer">Store Owner</button>
              </div>
            ` : ''}
            ${gate ? `
              <div class="alert alert-amber">All ${esc(s.student_cap)} free student spots are taken. Join the priority waitlist for Batch 2.</div>
              <button class="btn btn-primary btn-block mt-16" data-nav="/waitlist">Join waitlist</button>
            ` : isSignup ? `
              <form id="signup-form" class="form-grid" novalidate>
                <div class="form-row">
                  <div class="field"><label>Full name</label><input class="input" id="su-name" autocomplete="name" required /></div>
                  <div class="field"><label>Phone (encrypted)</label><input class="input" id="su-phone" type="tel" autocomplete="tel" placeholder="98450 12345" /></div>
                </div>
                ${state.authRole === 'employer'
                  ? `<div class="field"><label>Store / business name</label><input class="input" id="su-biz" autocomplete="organization" required /></div>`
                  : `<div class="form-row">
                      <div class="field"><label>College (optional)</label><input class="input" id="su-college" /></div>
                      <div class="field"><label>Desired hours (optional)</label><input class="input" id="su-hours" placeholder="7–11 PM" /></div>
                    </div>`}
                <div class="field"><label>Bengaluru area</label><select class="select" id="su-area" required>${areaOptions('')}</select></div>
                <div class="form-row">
                  <div class="field"><label>Email</label><input class="input" type="email" id="su-email" autocomplete="email" required /></div>
                  <div class="field"><label>Password (8+ chars)</label><div class="pw-wrap"><input class="input" type="password" id="su-pw" autocomplete="new-password" minlength="8" required /><button type="button" class="pw-toggle" data-toggle-pw="su-pw">Show</button></div></div>
                </div>
                <div id="auth-error"></div>
                <button type="submit" class="btn btn-primary btn-block mt-8" id="signup-submit">${state.authRole === 'employer' ? 'Create store account' : `Claim free spot (${esc(s.spots_left)} left)`}</button>
              </form>
            ` : `
              <form id="login-form" class="form-grid mt-16" novalidate>
                <div class="field"><label>Email</label><input class="input" type="email" id="li-email" autocomplete="email" required /></div>
                <div class="field"><label>Password</label><div class="pw-wrap"><input class="input" type="password" id="li-pw" autocomplete="current-password" required /><button type="button" class="pw-toggle" data-toggle-pw="li-pw">Show</button></div></div>
                <div id="auth-error"></div>
                <button type="submit" class="btn btn-primary btn-block mt-8" id="login-submit">Log in</button>
              </form>
            `}
            <p class="small muted mt-16" style="text-align:center">
              ${isSignup ? `Already have an account? <a href="#" data-nav="/login">Log in</a>` : `New to Sparkcrew? <a href="#" data-nav="/signup">Sign up</a>`}
            </p>
          </div>

          <div class="panel" style="background:var(--grape);color:#fff">
            <span class="pill pill-amber">${icon('shield')} Safe &amp; Encrypted</span>
            <h3 class="mt-12" style="color:#fff;font-size:1.3rem">Built for students &amp; stores in Bengaluru</h3>
            <div class="form-grid mt-16 small" style="color:#F5F3FF;font-weight:500">
              <div><strong style="color:#fff">100 free student spots:</strong> Early students join free before the priority waitlist starts.</div>
              <div><strong style="color:#fff">Masked ID protection:</strong> Full 12-digit Aadhaar numbers are never stored — only encrypted last 4 digits.</div>
              <div><strong style="color:#fff">Flexible pay options:</strong> Hourly, weekly, monthly, or let students propose their own pay.</div>
              <div><strong style="color:#fff">Direct alerts:</strong> Store owners are notified immediately when someone applies.</div>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  function bindAuth(mode) {
    document.querySelectorAll('[data-role]').forEach((b) => b.addEventListener('click', () => { state.authRole = b.dataset.role; render(); }));
    document.querySelectorAll('[data-toggle-pw]').forEach((btn) =>
      btn.addEventListener('click', () => {
        const inp = document.getElementById(btn.dataset.togglePw);
        if (!inp) return;
        const show = inp.type === 'password';
        inp.type = show ? 'text' : 'password';
        btn.textContent = show ? 'Hide' : 'Show';
      })
    );
    const setErr = (msg) => {
      const slot = document.getElementById('auth-error');
      if (slot) slot.innerHTML = msg ? `<div class="alert" style="background:var(--danger-soft);color:var(--danger)">${esc(msg)}</div>` : '';
    };
    if (mode === 'login') {
      document.getElementById('login-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        setErr('');
        const email = document.getElementById('li-email').value.trim();
        const password = document.getElementById('li-pw').value;
        if (!email || !password) { setErr('Please enter both your email and password.'); return; }
        const btn = document.getElementById('login-submit');
        const orig = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner"></span> Logging in...';
        try {
          const res = await api('/api/auth/login', {
            method: 'POST',
            json: { email, password },
          });
          state.user = res.user;
          state.csrf = res.csrf_token;
          api('/api/stats').then((st) => { state.stats = st; }).catch(() => {});
          navigate(res.user.role === 'employer' ? '/employer' : res.user.role === 'admin' ? '/admin' : '/student');
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = orig;
          setErr(err.message);
        }
      });
    } else {
      document.getElementById('signup-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        setErr('');
        const full_name = document.getElementById('su-name').value.trim();
        const phone = document.getElementById('su-phone').value.trim();
        const area = document.getElementById('su-area').value;
        const email = document.getElementById('su-email').value.trim();
        const password = document.getElementById('su-pw').value;
        const business_name = state.authRole === 'employer' ? document.getElementById('su-biz').value.trim() : '';
        if (full_name.length < 2) { setErr('Please enter your full name.'); return; }
        if (state.authRole === 'employer' && business_name.length < 2) { setErr('Please enter your store or business name.'); return; }
        if (!area) { setErr('Please select your Bengaluru area.'); return; }
        if (!email || !email.includes('@')) { setErr('Please enter a valid email address.'); return; }
        if (password.length < 8) { setErr('Password must be at least 8 characters.'); return; }
        const btn = document.getElementById('signup-submit');
        const orig = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner"></span> Creating account...';
        const payload = { role: state.authRole, full_name, phone, area, email, password };
        if (state.authRole === 'employer') payload.business_name = business_name;
        else {
          payload.college = document.getElementById('su-college').value.trim();
          payload.desired_hours = document.getElementById('su-hours').value.trim();
        }
        try {
          const res = await api('/api/auth/register', { method: 'POST', json: payload });
          state.user = res.user;
          state.csrf = res.csrf_token;
          api('/api/stats').then((st) => { state.stats = st; }).catch(() => {});
          navigate(state.authRole === 'employer' ? '/employer' : '/student');
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = orig;
          if (err.code === 'CAP_REACHED') { state.stats = await api('/api/stats'); navigate('/waitlist'); return; }
          setErr(err.message);
        }
      });
    }
  }

  // ---------------- WAITLIST (Locked until all 100 spots fill up!) ----------------
  function viewWaitlist() {
    const s = state.stats || { student_count: 0, student_cap: 100, spots_left: 100, cap_reached: false, waitlist_count: 0 };
    const pct = Math.min(100, Math.round((s.student_count / Math.max(1, s.student_cap)) * 100));
    if (!s.cap_reached) {
      return `
        <div class="container page-pad">
          <div class="panel" style="max-width:620px;margin:24px auto;text-align:center;background:var(--butter-soft)">
            <div class="empty-icon" style="background:var(--lime)">${icon('lock', 'icon icon-lg')}</div>
            <span class="pill pill-green">Batch 1 Still Open</span>
            <h1 class="mt-12" style="font-size:2rem">Waitlist opens after ${esc(s.student_cap)} spots fill up</h1>
            <p class="mt-12" style="font-weight:500;color:var(--text-2)">
              Good news — you don't need to wait! There are still <strong>${esc(s.spots_left)} free student spots</strong> left in Batch 1 (${esc(s.student_count)} / ${esc(s.student_cap)} filled).
            </p>
            <div class="progress-track mt-16" style="max-width:380px;margin-left:auto;margin-right:auto;background:#fff"><div class="progress-fill" style="width:${pct}%"></div></div>
            <div class="flex-gap mt-20" style="justify-content:center">
              <button class="btn btn-primary btn-lg" data-nav="/signup">Grab a free spot now ${icon('arrowRight')}</button>
              <button class="btn btn-white btn-lg" data-nav="/login">Log in</button>
            </div>
          </div>
        </div>
      `;
    }
    return `
      <div class="container page-pad">
        <div class="auth-grid">
          <div class="panel">
            <span class="pill pill-amber">Batch 2 Priority Waitlist</span>
            <h2 class="mt-12">Reserve your spot for Batch 2</h2>
            <p class="small muted mt-8">All ${esc(s.student_cap)} free Batch 1 spots are full! Batch 2 will cost a minimal fee. Nothing is charged today.</p>
            <form id="waitlist-form" class="form-grid mt-16">
              <div class="form-row">
                <div class="field"><label>Full name</label><input class="input" id="wl-name" required /></div>
                <div class="field"><label>Phone (encrypted)</label><input class="input" id="wl-phone" placeholder="98450 12345" /></div>
              </div>
              <div class="form-row">
                <div class="field"><label>Email</label><input class="input" type="email" id="wl-email" required /></div>
                <div class="field"><label>Area</label><select class="select" id="wl-area" required>${areaOptions('')}</select></div>
              </div>
              <div class="form-row">
                <div class="field"><label>College (optional)</label><input class="input" id="wl-college" /></div>
                <div class="field"><label>Preferred hours (optional)</label><input class="input" id="wl-hours" placeholder="7–11 PM" /></div>
              </div>
              <label class="check-row"><input type="checkbox" id="wl-ack" required /><span>I understand joining today is free — Batch 2 will cost a minimal fee when invited.</span></label>
              <button type="submit" class="btn btn-primary btn-block mt-8">Join waitlist</button>
            </form>
            <div id="wl-result" class="mt-12"></div>
          </div>

          <div class="spot-card">
            <span class="pill pill-green">Batch 1 Status</span>
            <div class="spot-count-big">${esc(s.student_count)} <span>/ ${esc(s.student_cap)} students</span></div>
            <div class="progress-track"><div class="progress-fill ${s.cap_reached ? 'full' : ''}" style="width:${pct}%"></div></div>
            <div class="stats-row mt-16" style="grid-template-columns:1fr 1fr">
              <div class="stat-card"><div class="stat-label">On waitlist</div><div class="stat-val">${esc(s.waitlist_count)}</div></div>
              <div class="stat-card"><div class="stat-label">Batch 2 fee</div><div class="stat-val" style="font-size:1.25rem">Minimal</div></div>
            </div>
          </div>
        </div>
      </div>
    `;
  }
  function bindWaitlist() {
    const f = document.getElementById('waitlist-form');
    f?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/waitlist', {
          method: 'POST',
          json: {
            full_name: document.getElementById('wl-name').value.trim(),
            phone: document.getElementById('wl-phone').value.trim(),
            email: document.getElementById('wl-email').value.trim(),
            area: document.getElementById('wl-area').value,
            college: document.getElementById('wl-college').value.trim(),
            desired_hours: document.getElementById('wl-hours').value.trim(),
            fee_acknowledged: document.getElementById('wl-ack').checked,
          },
        });
        document.getElementById('wl-result').innerHTML = `<div class="alert alert-green">#${esc(res.position)} — ${esc(res.message)}</div>`;
        f.reset();
        state.stats = await api('/api/stats');
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  // ---------------- STUDENT HUB ----------------
  function viewStudent() {
    if (!state.user || state.user.role !== 'student') {
      return `<div class="container page-pad"><div class="empty-card"><h3>Student account required</h3><p>Log in as a student to manage your profile, ID vault, and applications.</p><button class="btn btn-primary mt-16" data-nav="/login">Log in</button></div></div>`;
    }
    const u = state.user;
    const tabs = [['shifts', 'Browse Shifts'], ['apps', `Applications (${state.studentApps.length})`], ['profile', 'Profile & Skills'], ['idvault', 'ID Verification'], ['notifications', `Alerts (${u.unread_notifications || 0})`]];
    let body = '';
    if (state.studentTab === 'shifts') {
      body = `
        ${u.area ? `<div class="small muted" style="margin-bottom:10px;font-weight:600">${icon('pin')} Showing shifts nearest to <strong>${esc(u.area)}</strong> first</div>` : ''}
        <div class="hero-search-card" style="margin-top:0;margin-bottom:20px" id="stu-filter-box">
          <div class="search-input-wrap">${icon('search')}<input id="f-q" placeholder="Search role, store, or skill" value="${esc(state.filters.q)}" /></div>
          <div class="search-input-wrap">${icon('pin')}<select id="f-area">${areaOptions(state.filters.area, true)}</select></div>
          <select class="select" id="f-pay" style="min-width:150px">
            <option value="">Any pay</option>
            <option value="hourly" ${state.filters.pay_type === 'hourly' ? 'selected' : ''}>Hourly</option>
            <option value="weekly" ${state.filters.pay_type === 'weekly' ? 'selected' : ''}>Weekly</option>
            <option value="monthly" ${state.filters.pay_type === 'monthly' ? 'selected' : ''}>Monthly</option>
            <option value="student_decides" ${state.filters.pay_type === 'student_decides' ? 'selected' : ''}>Student decides</option>
          </select>
        </div>
        ${jobCardsHtml(false)}
      `;
    } else if (state.studentTab === 'apps') {
      body = state.studentApps.length === 0
        ? `<div class="empty-card"><h3>No applications yet</h3><p>Apply to open shifts from Browse Shifts.</p></div>`
        : `<div class="jobs-grid">${state.studentApps.map((a) => `
            <div class="job-card">
              <div class="job-card-head">
                <div><h3>${esc(a.title)}</h3><div class="job-store">${esc(a.store_name)} · ${esc(a.area)}</div></div>
                ${statusPill(a.status)}
              </div>
              <div class="small muted">${esc(a.shift_label)} · ${esc(a.shift_days)}</div>
              ${jobProgressHtml(a)}
              ${a.proposed_pay_amount ? `<div class="small">Proposed: <strong>₹${esc(a.proposed_pay_amount)} / ${esc(a.proposed_pay_unit)}</strong></div>` : ''}
              ${a.employer_message ? `<div class="alert alert-green">${esc(a.employer_message)}</div>` : ''}
              ${a.employer_phone ? `<div class="small">Store phone: <a href="tel:${safeUrl(a.employer_phone)}">${esc(a.employer_phone)}</a></div>` : ''}
              <div class="job-card-foot">
                <span class="small muted">${esc(fmtDate(a.updated_at))}</span>
                ${a.status === 'applied' ? `<button class="btn btn-danger btn-sm" data-withdraw="${esc(a.id)}">Withdraw</button>` : ''}
              </div>
            </div>
          `).join('')}</div>`;
    } else if (state.studentTab === 'profile') {
      const suggestions = state.meta?.skills || [];
      body = `
        <div class="panel" style="max-width:740px">
          <form id="profile-form" class="form-grid">
            <div class="form-row">
              <div class="field"><label>Full name</label><input class="input" id="pr-name" value="${esc(u.full_name)}" required /></div>
              <div class="field"><label>Phone (encrypted)</label><input class="input" id="pr-phone" value="${esc(u.phone)}" /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Area</label><select class="select" id="pr-area">${areaOptions(u.area)}</select></div>
              <div class="field"><label>College (optional)</label><input class="input" id="pr-college" value="${esc(u.college)}" /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Desired working hours (optional)</label><input class="input" id="pr-hours" value="${esc(u.desired_hours)}" placeholder="7–11 PM" /></div>
              <div class="field"><label>Availability (optional)</label><input class="input" id="pr-avail" value="${esc(u.availability)}" placeholder="Weekdays" /></div>
            </div>
            <div class="field">
              <label>Skills</label>
              <div class="flex-gap" id="skill-picker">${suggestions.map((sk) => `<button type="button" class="skill-chip selectable ${state.profileSkills.includes(sk) ? 'selected' : ''}" data-skill="${esc(sk)}">${esc(sk)}</button>`).join('')}</div>
              <div class="flex-gap mt-8"><input class="input" id="custom-skill" placeholder="Add custom skill" style="max-width:220px" /><button type="button" class="btn btn-outline btn-sm" id="add-custom-skill">Add</button></div>
            </div>
            <div class="field"><label>Bio (optional)</label><textarea class="textarea" id="pr-bio">${esc(u.bio)}</textarea></div>
            <div><button type="submit" class="btn btn-primary">Save profile</button></div>
          </form>
        </div>
      `;
    } else if (state.studentTab === 'idvault') {
      const idTypes = state.meta?.id_types || [];
      body = `
        <div class="two-col">
          <div class="panel">
            <div class="flex-between"><h3>Encrypted ID Verification</h3>${idPill(u.id_status)}</div>
            <div class="alert alert-amber mt-12">Only the last 4 digits are kept and encrypted with AES-256-GCM. If you enter 12 Aadhaar digits, the first 8 are discarded immediately. Cover the first 8 digits on any photo.</div>
            <form id="id-form" class="form-grid mt-16">
              <div class="field"><label>ID type</label><select class="select" id="id-type">${idTypes.map((t) => `<option value="${esc(t.id)}" ${t.id === (u.id_type || 'masked_aadhaar') ? 'selected' : ''}>${esc(t.label)}</option>`).join('')}</select></div>
              <div class="field"><label>Last 4 digits or reference</label><input class="input mono" id="id-number" required placeholder="4821" autocomplete="off" /><span class="field-hint" id="id-mask-preview">Stored masked and encrypted.</span></div>
              <div class="field"><label>Photo (optional, JPG/PNG/WebP ≤ 2 MB)</label><input class="input" type="file" id="id-photo" accept="image/jpeg,image/png,image/webp" /></div>
              <label class="check-row"><input type="checkbox" id="id-consent" required /><span>I consent to encrypting my masked ID for in-person checks by stores I apply to.</span></label>
              <button type="submit" class="btn btn-primary">Save encrypted ID</button>
            </form>
          </div>
          <div class="panel">
            <h3>Saved status</h3>
            <div class="form-grid small mt-12">
              <div class="flex-between"><span class="muted">Status</span>${idPill(u.id_status)}</div>
              <div class="flex-between"><span class="muted">Document</span><strong>${esc(u.id_type_label || '—')}</strong></div>
              <div class="flex-between"><span class="muted">Masked number</span><strong class="mono">${esc(u.id_masked || '—')}</strong></div>
              <div class="flex-between"><span class="muted">Photo</span><strong>${u.id_has_photo ? 'Encrypted' : u.id_photo_purged_at ? 'Deleted' : 'None'}</strong></div>
            </div>
            ${u.id_has_photo ? `<div class="id-preview-box mt-16"><button class="btn btn-white btn-sm" id="preview-own-photo">View my photo</button><div id="own-photo-slot" class="mt-12"></div></div>` : ''}
            <div class="mt-20"><button class="btn btn-danger btn-sm" id="erase-id-btn">${icon('trash')} Erase my ID data</button></div>
          </div>
        </div>
      `;
    } else {
      body = renderNotifs();
    }

    let lockBanner = '';
    if (u.jobs_locked) {
      const pctFee = state.meta?.success_fee_percent || 20;
      const upi = state.meta?.upi_id || '';
      lockBanner = `
        <div class="panel" style="background:var(--pink-soft);margin-bottom:20px">
          <div class="flex-between">
            <div>
              <span class="pill pill-red">${icon('lock')} Account Locked — Fee Due</span>
              <h3 class="mt-8">Pay ₹${esc(u.fee_due_inr)} (${esc(pctFee)}% of your ₹${esc(u.first_earning_inr)} first earning) to unlock more jobs</h3>
              <p class="small mt-8">${upi
                ? `Send <strong>₹${esc(u.fee_due_inr)}</strong> to UPI: <strong class="mono">${esc(upi)}</strong>, then submit your UTR / transaction ref below.`
                : `Send <strong>₹${esc(u.fee_due_inr)}</strong> to Sparkcrew UPI and enter your UTR / transaction ref below. We'll verify & unlock all jobs right away.`}</p>
            </div>
          </div>
          ${u.fee_status === 'submitted'
            ? `<div class="alert alert-amber mt-12"><strong>Payment submitted!</strong> Ref: <span class="mono">${esc(u.fee_utr)}</span>. Waiting for Sparkcrew admin confirmation to unlock your jobs.</div>`
            : `<form id="fee-utr-form" class="flex-gap mt-12">
                <input class="input mono" id="fee-utr-input" required minlength="6" maxlength="40" placeholder="Enter UPI / UTR Transaction Ref" style="max-width:300px" />
                <button type="submit" class="btn btn-ink btn-sm">Submit Payment Ref</button>
              </form>`}
        </div>
      `;
    } else if (u.fee_status === 'paid') {
      lockBanner = `<div class="alert alert-green" style="margin-bottom:16px"><strong>First-earning fee cleared!</strong> All Bengaluru shifts are permanently unlocked for your account.</div>`;
    }

    return `
      <div class="container page-pad">
        <div class="dash-banner">
          <div class="flex-between">
            <div><div class="small muted">Student Hub · ${esc(u.area)}</div><h2 class="mt-8" style="margin-top:2px">${esc(u.full_name)}</h2></div>
            <div class="flex-gap">${u.jobs_locked ? `<span class="pill pill-red">${icon('lock')} Fee ₹${esc(u.fee_due_inr)} due</span>` : ''}${idPill(u.id_status)}</div>
          </div>
          <div class="tabs">${tabs.map(([k, l]) => `<button class="tab-btn ${state.studentTab === k ? 'active' : ''}" data-student-tab="${k}">${esc(l)}</button>`).join('')}</div>
        </div>
        ${lockBanner}
        ${body}
      </div>
    `;
  }

  function bindStudent() {
    document.querySelectorAll('[data-student-tab]').forEach((b) =>
      b.addEventListener('click', () => switchStudentTab(b.dataset.studentTab))
    );
    document.getElementById('f-q')?.addEventListener('input', (e) => {
      state.filters.q = e.target.value.trim();
      if (state.searchTimer) clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(async () => {
        const pos = document.getElementById('f-q')?.selectionStart;
        await fetchJobs();
        if (state.route === '/student' && state.studentTab === 'shifts') {
          render();
          const inp = document.getElementById('f-q');
          if (inp) { inp.focus(); if (pos != null) inp.setSelectionRange(pos, pos); }
        }
      }, 220);
    });
    document.getElementById('f-area')?.addEventListener('change', async (e) => { state.filters.area = e.target.value; await fetchJobs(); render(); });
    document.getElementById('f-pay')?.addEventListener('change', async (e) => { state.filters.pay_type = e.target.value; await fetchJobs(); render(); });
    document.getElementById('clear-filters-empty')?.addEventListener('click', async () => { state.filters = { q: '', area: '', job_type: '', pay_type: '', shift_window: '' }; await fetchJobs(); render(); });
    bindApplyButtons();
    bindNotifActions();
    document.querySelectorAll('[data-withdraw]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Withdraw this application?')) return;
      await api(`/api/applications/${b.dataset.withdraw}`, { method: 'DELETE' });
      loadRouteData();
    }));
    document.querySelectorAll('[data-skill]').forEach((c) => c.addEventListener('click', () => {
      const sk = c.dataset.skill;
      const i = state.profileSkills.indexOf(sk);
      if (i >= 0) state.profileSkills.splice(i, 1); else state.profileSkills.push(sk);
      c.classList.toggle('selected');
    }));
    document.getElementById('add-custom-skill')?.addEventListener('click', () => {
      const inp = document.getElementById('custom-skill');
      const val = inp.value.trim();
      if (!val) return;
      if (!state.profileSkills.includes(val)) state.profileSkills.push(val);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'skill-chip selectable selected';
      btn.textContent = val;
      document.getElementById('skill-picker').appendChild(btn);
      inp.value = '';
    });
    document.getElementById('profile-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/profile', {
          method: 'PATCH',
          json: {
            full_name: document.getElementById('pr-name').value.trim(),
            phone: document.getElementById('pr-phone').value.trim(),
            area: document.getElementById('pr-area').value,
            college: document.getElementById('pr-college').value.trim(),
            desired_hours: document.getElementById('pr-hours').value.trim(),
            availability: document.getElementById('pr-avail').value.trim(),
            skills: state.profileSkills,
            bio: document.getElementById('pr-bio').value.trim(),
          },
        });
        state.user = res.user;
        toast('Profile saved.');
        render();
      } catch (err) { toast(err.message, 'err'); }
    });
    const idInp = document.getElementById('id-number');
    const idType = document.getElementById('id-type');
    const hint = document.getElementById('id-mask-preview');
    const preview = () => {
      if (!idInp || !hint) return;
      const raw = idInp.value.replace(/[\s\-]+/g, '').toUpperCase();
      if (!raw) { hint.textContent = 'Stored masked and encrypted.'; return; }
      const d = raw.replace(/X/g, '');
      if (idType.value === 'masked_aadhaar' && d.length === 12) hint.textContent = `Auto-masks to XXXX XXXX ${d.slice(-4)}.`;
      else if (raw.length >= 4) hint.textContent = `Saved as XXXX ${raw.slice(-4)}.`;
    };
    idInp?.addEventListener('input', preview);
    idType?.addEventListener('change', preview);
    document.getElementById('id-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData();
      fd.append('id_type', idType.value);
      fd.append('id_number', idInp.value.trim());
      fd.append('consent', document.getElementById('id-consent').checked ? '1' : '');
      const f = document.getElementById('id-photo').files[0];
      if (f) fd.append('id_photo', f);
      try {
        const res = await api('/api/profile/verification', { method: 'POST', body: fd });
        state.user = res.user;
        toast('ID saved securely.');
        render();
      } catch (err) { toast(err.message, 'err'); }
    });
    document.getElementById('preview-own-photo')?.addEventListener('click', () => {
      document.getElementById('own-photo-slot').innerHTML = `<img src="/api/profile/id-photo?t=${Date.now()}" alt="ID photo" />`;
    });
    document.getElementById('erase-id-btn')?.addEventListener('click', async () => {
      if (!confirm('Erase your ID data?')) return;
      const res = await api('/api/profile/verification', { method: 'DELETE' });
      state.user = res.user;
      toast('ID data erased.');
      render();
    });
    document.getElementById('fee-utr-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/student/fee-payment', {
          method: 'POST',
          json: { utr_ref: document.getElementById('fee-utr-input').value.trim() },
        });
        state.user = res.user;
        toast(res.message);
        render();
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  // ---------------- EMPLOYER HUB ----------------
  function viewEmployer() {
    if (!state.user || state.user.role !== 'employer') {
      return `<div class="container page-pad"><div class="empty-card"><h3>Store owner account required</h3><p>Log in with a store account to post shifts and verify applicants.</p><button class="btn btn-primary mt-16" data-nav="/login">Log in</button></div></div>`;
    }
    const u = state.user;
    const tabs = [['applicants', `Applicants (${state.employerApps.length})`], ['post', 'Post a Shift'], ['jobs', `My Shifts (${state.employerJobs.length})`], ['notifications', `Alerts (${u.unread_notifications || 0})`], ['audit', 'Access Log']];
    let body = '';
    if (state.employerTab === 'applicants') {
      body = state.employerApps.length === 0
        ? `<div class="empty-card"><h3>No applicants yet</h3><p>Post a shift and local Bengaluru students will apply here.</p><button class="btn btn-primary mt-16" data-emp-tab="post">Post a shift</button></div>`
        : `<div class="jobs-grid">${state.employerApps.map((a) => {
            const st = a.student;
            const wa = st.phone_digits ? `https://wa.me/91${st.phone_digits.slice(-10)}` : '';
            return `
              <div class="job-card">
                <div class="job-card-head">
                  <div class="job-head-left">
                    <div class="job-avatar">${esc(initials(st.full_name))}</div>
                    <div><h3>${esc(st.full_name)}</h3><div class="job-store">Applied for ${esc(a.job_title)}</div></div>
                  </div>
                  ${statusPill(a.status)}
                </div>
                <div class="job-meta-pills">
                  <span class="pill">${esc(st.area)}</span>
                  ${st.college ? `<span class="pill">${esc(st.college)}</span>` : ''}
                  ${idPill(st.id_status)}
                </div>
                ${st.desired_hours ? `<div class="small muted">Preferred hours: ${esc(st.desired_hours)}</div>` : ''}
                ${jobProgressHtml(a)}
                ${a.payment_done_at ? `<div class="pill pill-green" style="width:fit-content">${icon('check')} Paid ₹${esc(a.paid_amount_inr)}</div>` : ''}
                ${a.proposed_pay_amount ? `<div class="pill pill-amber" style="width:fit-content">Proposed: ₹${esc(a.proposed_pay_amount)} / ${esc(a.proposed_pay_unit)}</div>` : ''}
                ${a.note ? `<p class="job-req">${esc(a.note)}</p>` : ''}
                <div class="flex-gap">${(st.skills || []).map((s) => `<span class="skill-chip">${esc(s)}</span>`).join('')}</div>
                <div class="job-card-foot">
                  <div class="flex-gap">
                    ${st.phone ? `<a class="btn btn-white btn-sm" href="tel:${safeUrl(st.phone)}">Call</a>` : ''}
                    ${wa ? `<a class="btn btn-white btn-sm" target="_blank" rel="noopener noreferrer" href="${safeUrl(wa)}">WhatsApp</a>` : ''}
                  </div>
                  <div class="flex-gap">
                    ${!a.payment_done_at ? `<button class="btn btn-outline btn-sm" data-mark-paid="${esc(a.id)}">Mark paid</button>` : ''}
                    <button class="btn btn-primary btn-sm" data-review-app="${esc(a.id)}">Review ID</button>
                  </div>
                </div>
              </div>
            `;
          }).join('')}</div>`;
    } else if (state.employerTab === 'post') {
      const suggestions = state.meta?.skills || [];
      body = `
        <div class="panel" style="max-width:740px">
          <form id="post-job-form" class="form-grid">
            <div class="form-row">
              <div class="field"><label>Store / business name</label><input class="input" id="pj-store" value="${esc(u.business_name)}" required /></div>
              <div class="field"><label>Shift title</label><input class="input" id="pj-title" required placeholder="Evening store helper" /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Bengaluru area</label><select class="select" id="pj-area" required>${areaOptions(u.area)}</select></div>
              <div class="field"><label>Landmark (optional)</label><input class="input" id="pj-addr" placeholder="Near metro station" /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Type</label><select class="select" id="pj-type"><option value="part_time">Part-time</option><option value="full_time">Full-time</option></select></div>
              <div class="field"><label>Openings</label><input class="input" type="number" id="pj-slots" min="1" max="50" value="1" required /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Start time</label><input class="input" type="time" id="pj-start" value="19:00" required /></div>
              <div class="field"><label>End time</label><input class="input" type="time" id="pj-end" value="23:00" required /></div>
            </div>
            <div class="form-row">
              <div class="field"><label>Days</label><input class="input" id="pj-days" value="Mon–Sat" /></div>
              <div class="field"><label>Pay type</label><select class="select" id="pj-pay-type"><option value="hourly">Hourly</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="student_decides">Student decides</option></select></div>
            </div>
            <div class="field" id="pj-pay-amt-wrap"><label>Pay amount (₹)</label><input class="input" type="number" id="pj-pay-amt" min="10" max="500000" value="100" /></div>
            <div class="field"><label>Requirements</label><textarea class="textarea" id="pj-reqs" placeholder="e.g. Comfortable with UPI billing. Bring masked ID for in-person check."></textarea></div>
            <div class="field"><label>Skills (optional)</label><div class="flex-gap">${suggestions.slice(0, 12).map((s) => `<button type="button" class="skill-chip selectable ${state.jobSkills.includes(s) ? 'selected' : ''}" data-job-skill="${esc(s)}">${esc(s)}</button>`).join('')}</div></div>
            <div><button type="submit" class="btn btn-primary">Publish shift</button></div>
          </form>
        </div>
      `;
    } else if (state.employerTab === 'jobs') {
      body = state.employerJobs.length === 0
        ? `<div class="empty-card"><h3>No shifts posted</h3><button class="btn btn-primary mt-16" data-emp-tab="post">Post a shift</button></div>`
        : `<div class="jobs-grid">${state.employerJobs.map((j) => `
            <div class="job-card">
              <div class="job-card-head">
                <div><h3>${esc(j.title)}</h3><div class="job-store">${esc(j.area)} · ${esc(j.shift_label)}</div></div>
                ${payBadge(j)}
              </div>
              <div class="small muted">${esc(j.applicant_count)} applicant(s)</div>
              <div class="job-card-foot">
                <span class="pill ${j.status === 'open' ? 'pill-green' : ''}">${esc(j.status)}</span>
                <div class="flex-gap">
                  ${j.status === 'open' ? `<button class="btn btn-outline btn-sm" data-job-status="paused" data-job-id="${esc(j.id)}">Pause</button>` : `<button class="btn btn-primary btn-sm" data-job-status="open" data-job-id="${esc(j.id)}">Reopen</button>`}
                  <button class="btn btn-danger btn-sm" data-del-job="${esc(j.id)}">Delete</button>
                </div>
              </div>
            </div>
          `).join('')}</div>`;
    } else if (state.employerTab === 'notifications') {
      body = renderNotifs();
    } else {
      body = `<div class="panel"><div class="table-wrap"><table class="table"><thead><tr><th>Time</th><th>Action</th><th>Details</th></tr></thead><tbody>${state.auditLogs.length === 0 ? '<tr><td colspan="3" class="muted">No events yet.</td></tr>' : state.auditLogs.map((l) => `<tr><td class="small">${esc(fmtDate(l.created_at))}</td><td><span class="pill">${esc(l.action)}</span></td><td class="small">${esc(l.details)}</td></tr>`).join('')}</tbody></table></div></div>`;
    }

    return `
      <div class="container page-pad">
        <div class="dash-banner">
          <div class="flex-between">
            <div><div class="small muted">Employer Hub · ${esc(u.area)}</div><h2 style="margin-top:2px">${esc(u.business_name || u.full_name)}</h2></div>
            <button class="btn btn-primary btn-sm" data-emp-tab="post">Post shift</button>
          </div>
          <div class="tabs">${tabs.map(([k, l]) => `<button class="tab-btn ${state.employerTab === k ? 'active' : ''}" data-emp-tab="${k}">${esc(l)}</button>`).join('')}</div>
        </div>
        ${body}
      </div>
    `;
  }

  function bindEmployer() {
    document.querySelectorAll('[data-emp-tab]').forEach((b) =>
      b.addEventListener('click', () => switchEmployerTab(b.dataset.empTab))
    );
    bindNotifActions();
    const pt = document.getElementById('pj-pay-type');
    pt?.addEventListener('change', () => {
      const wrap = document.getElementById('pj-pay-amt-wrap');
      const inp = document.getElementById('pj-pay-amt');
      if (pt.value === 'student_decides') { wrap.style.display = 'none'; inp.required = false; }
      else { wrap.style.display = ''; inp.required = true; }
    });
    document.querySelectorAll('[data-job-skill]').forEach((c) => c.addEventListener('click', () => {
      const s = c.dataset.jobSkill;
      const i = state.jobSkills.indexOf(s);
      if (i >= 0) state.jobSkills.splice(i, 1); else state.jobSkills.push(s);
      c.classList.toggle('selected');
    }));
    document.getElementById('post-job-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const payType = document.getElementById('pj-pay-type').value;
      try {
        await api('/api/jobs', {
          method: 'POST',
          json: {
            store_name: document.getElementById('pj-store').value.trim(),
            title: document.getElementById('pj-title').value.trim(),
            area: document.getElementById('pj-area').value,
            address_hint: document.getElementById('pj-addr').value.trim(),
            job_type: document.getElementById('pj-type').value,
            slots: Number(document.getElementById('pj-slots').value),
            shift_start: document.getElementById('pj-start').value,
            shift_end: document.getElementById('pj-end').value,
            shift_days: document.getElementById('pj-days').value.trim(),
            pay_type: payType,
            pay_amount: payType === 'student_decides' ? null : Number(document.getElementById('pj-pay-amt').value),
            requirements: document.getElementById('pj-reqs').value.trim(),
            description: '',
            skills: state.jobSkills,
          },
        });
        state.jobSkills = [];
        toast('Shift published!');
        state.employerTab = 'jobs';
        loadRouteData();
      } catch (err) { toast(err.message, 'err'); }
    });
    document.querySelectorAll('[data-job-status]').forEach((b) => b.addEventListener('click', async () => {
      await api(`/api/jobs/${b.dataset.jobId}`, { method: 'PATCH', json: { status: b.dataset.jobStatus } });
      loadRouteData();
    }));
    document.querySelectorAll('[data-del-job]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Delete this shift?')) return;
      await api(`/api/jobs/${b.dataset.delJob}`, { method: 'DELETE' });
      loadRouteData();
    }));
    document.querySelectorAll('[data-review-app]').forEach((b) => b.addEventListener('click', () => {
      const app = state.employerApps.find((x) => x.id === Number(b.dataset.reviewApp));
      if (app) openReviewModal(app);
    }));
    document.querySelectorAll('[data-mark-paid]').forEach((b) => b.addEventListener('click', () => {
      const app = state.employerApps.find((x) => x.id === Number(b.dataset.markPaid));
      if (app) openMarkPaidModal(app);
    }));
  }

  function openMarkPaidModal(app) {
    const pct = state.meta?.success_fee_percent || 20;
    const defaultAmt = app.proposed_pay_amount || app.pay_amount || 1000;
    openModal(`
      <div class="modal">
        <div class="modal-head">
          <div><div class="small muted">${esc(app.job_title)}</div><h3>Mark Payment Done</h3></div>
          <button class="modal-close" data-close-modal aria-label="Close">${icon('x')}</button>
        </div>
        <p class="small muted">Confirm how much you paid <strong>${esc(app.student.full_name)}</strong>. If this is their first job earning on Sparkcrew, new jobs lock until they pay the ${esc(pct)}% platform share.</p>
        <form id="mark-paid-form" class="form-grid mt-16">
          <div class="field">
            <label>Amount paid to student (₹)</label>
            <input class="input" type="number" id="mp-amt" min="50" max="500000" value="${esc(defaultAmt)}" required />
            <span class="field-hint" id="mp-preview">Student fee (${esc(pct)}%): ₹${esc(Math.max(1, Math.round(defaultAmt * pct / 100)))}</span>
          </div>
          <div class="flex-between">
            <button type="button" class="btn btn-outline" data-close-modal>Cancel</button>
            <button type="submit" class="btn btn-primary">Confirm Payment Done</button>
          </div>
        </form>
      </div>
    `);
    document.getElementById('mp-amt')?.addEventListener('input', (e) => {
      const v = Number(e.target.value || 0);
      document.getElementById('mp-preview').textContent = `Student fee (${pct}%): ₹${v >= 50 ? Math.max(1, Math.round(v * pct / 100)) : 0}`;
    });
    document.getElementById('mark-paid-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api(`/api/applications/${app.id}/mark-payment-done`, {
          method: 'POST',
          json: { paid_amount_inr: Number(document.getElementById('mp-amt').value) },
        });
        closeModal();
        toast(res.fee_triggered
          ? `Payment marked done! Student notified of ₹${res.fee_due_inr} (${res.fee_percent}%) fee.`
          : 'Payment marked done!');
        loadRouteData();
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  function openReviewModal(app) {
    const st = app.student;
    openModal(`
      <div class="modal">
        <div class="modal-head">
          <div><div class="small muted">${esc(app.job_title)}</div><h3>${esc(st.full_name)}</h3></div>
          <button class="modal-close" data-close-modal aria-label="Close">${icon('x')}</button>
        </div>
        <div class="id-preview-box">
          <div class="small">${esc(st.id_type_label || 'ID')} · <strong class="mono">${esc(st.id_masked || 'Not submitted')}</strong></div>
          ${st.has_id_photo ? `<div class="mt-8"><button type="button" class="btn btn-white btn-sm" id="load-app-photo">Decrypt &amp; view photo</button><div id="app-photo-slot" class="mt-12"></div></div>` : `<div class="small muted mt-8">${st.id_photo_purged_at ? 'Photo deleted after check.' : 'No photo uploaded.'}</div>`}
        </div>
        <form id="review-form" class="form-grid mt-16">
          <div class="field">
            <label>Status</label>
            <select class="select" id="rv-status">
              <option value="applied" ${app.status === 'applied' ? 'selected' : ''}>Applied</option>
              <option value="shortlisted" ${app.status === 'shortlisted' ? 'selected' : ''}>Shortlisted (shares your phone)</option>
              <option value="interview" ${app.status === 'interview' ? 'selected' : ''}>Visit store</option>
              <option value="verified" ${app.status === 'verified' ? 'selected' : ''}>ID verified in person</option>
              <option value="hired" ${app.status === 'hired' ? 'selected' : ''}>Hired</option>
              <option value="declined" ${app.status === 'declined' ? 'selected' : ''}>Not selected</option>
            </select>
          </div>
          <div class="field"><label>Message</label><textarea class="textarea" id="rv-msg">${esc(app.employer_message)}</textarea></div>
          <label class="check-row"><input type="checkbox" id="rv-verify" ${st.id_status === 'verified' ? 'checked' : ''} /><span>ID checked in person at the store</span></label>
          ${st.has_id_photo ? `<label class="check-row"><input type="checkbox" id="rv-purge" /><span>Delete stored photo after checking</span></label>` : ''}
          <div class="flex-between"><button type="button" class="btn btn-outline" data-close-modal>Cancel</button><button type="submit" class="btn btn-primary">Save &amp; notify</button></div>
        </form>
      </div>
    `);
    document.getElementById('load-app-photo')?.addEventListener('click', () => {
      document.getElementById('app-photo-slot').innerHTML = `<img src="/api/applications/${esc(app.id)}/id-photo?t=${Date.now()}" alt="ID photo" />`;
    });
    document.getElementById('review-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api(`/api/applications/${app.id}`, {
          method: 'PATCH',
          json: {
            status: document.getElementById('rv-status').value,
            employer_message: document.getElementById('rv-msg').value.trim(),
            verify_id_in_person: document.getElementById('rv-verify').checked,
            purge_photo: document.getElementById('rv-purge')?.checked || false,
          },
        });
        closeModal();
        toast('Updated!');
        loadRouteData();
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  function renderNotifs() {
    if (state.notifications.length === 0) return `<div class="empty-card"><h3>No alerts yet</h3><p>Applications and replies show up here.</p></div>`;
    return `
      <div class="flex-between" style="margin-bottom:12px"><h3>Alerts</h3><button class="btn btn-ghost btn-sm" id="mark-all-read">Mark all read</button></div>
      <div class="notif-list">${state.notifications.map((n) => `
        <div class="notif-item ${n.is_read ? '' : 'unread'}">
          <div>
            <div class="flex-gap">
              <span class="pill ${n.kind === 'new_job' || n.kind === 'job_posted' ? 'pill-green' : n.kind === 'new_application' ? 'pill-blue' : n.kind === 'fee_due' ? 'pill-red' : 'pill-amber'}">${esc(n.kind.replace(/_/g, ' '))}</span>
              <strong style="font-size:0.9rem">${esc(n.title)}</strong>
            </div>
            <div class="small muted mt-8">${esc(n.body)}</div>
            <div class="small muted mt-8">${esc(fmtDate(n.created_at))}</div>
          </div>
          <div class="flex-gap">
            ${n.kind === 'new_job' && state.user?.role === 'student' ? `<button class="btn btn-primary btn-sm" data-goto-shifts="1">View</button>` : ''}
            ${n.kind === 'new_application' && state.user?.role === 'employer' ? `<button class="btn btn-primary btn-sm" data-goto-apps="1">Review</button>` : ''}
            ${!n.is_read ? `<button class="btn btn-white btn-sm" data-read-notif="${esc(n.id)}">Done</button>` : ''}
          </div>
        </div>
      `).join('')}</div>
    `;
  }
  function bindNotifActions() {
    document.getElementById('mark-all-read')?.addEventListener('click', async () => {
      state.notifications.forEach((n) => { n.is_read = true; });
      if (state.user) state.user.unread_notifications = 0;
      render();
      try { await api('/api/notifications/read-all', { method: 'POST' }); } catch (e) { toast(e.message, 'err'); loadRouteData({ silent: true }); }
    });
    document.querySelectorAll('[data-read-notif]').forEach((b) => b.addEventListener('click', async () => {
      const id = Number(b.dataset.readNotif);
      const item = state.notifications.find((n) => n.id === id);
      if (item && !item.is_read) {
        item.is_read = true;
        if (state.user) state.user.unread_notifications = Math.max(0, (state.user.unread_notifications || 1) - 1);
      }
      render();
      try { await api(`/api/notifications/${id}/read`, { method: 'POST' }); } catch (e) { toast(e.message, 'err'); loadRouteData({ silent: true }); }
    }));
    document.querySelectorAll('[data-goto-shifts]').forEach((b) => b.addEventListener('click', () => switchStudentTab('shifts')));
    document.querySelectorAll('[data-goto-apps]').forEach((b) => b.addEventListener('click', () => switchEmployerTab('applicants')));
  }

  // ---------------- SAFETY ----------------
  function viewSecurity() {
    return `
      <div class="container page-pad">
        <div class="section-head">
          <div><h1>Trust, privacy &amp; encryption</h1><p>How Sparkcrew protects students and local stores in Bengaluru.</p></div>
        </div>
        <div class="two-col">
          <div class="panel">
            <div class="cat-icon cat-blue">${icon('lock', 'icon icon-lg')}</div>
            <h3 class="mt-12">AES-256-GCM Encryption</h3>
            <p class="small muted mt-8">Phone numbers, masked IDs, and optional verification photos are encrypted at rest with random nonces and per-record integrity tags.</p>
          </div>
          <div class="panel">
            <div class="cat-icon cat-amber">${icon('shield', 'icon icon-lg')}</div>
            <h3 class="mt-12">Masked Aadhaar Only</h3>
            <p class="small muted mt-8">Full 12-digit Aadhaar numbers are never stored — only the last 4 digits (<span class="mono">XXXX XXXX 1234</span>), keeping the platform aligned with India’s Aadhaar Act &amp; DPDP Act.</p>
          </div>
          <div class="panel">
            <div class="cat-icon cat-green">${icon('check', 'icon icon-lg')}</div>
            <h3 class="mt-12">EXIF Metadata Stripped</h3>
            <p class="small muted mt-8">Uploaded ID photos are validated and stripped of GPS/EXIF metadata before encryption.</p>
          </div>
          <div class="panel">
            <div class="cat-icon cat-rose">${icon('trash', 'icon icon-lg')}</div>
            <h3 class="mt-12">Scoped Access &amp; Deletion</h3>
            <p class="small muted mt-8">Only the store a student applies to can view their masked ID. Every access is logged, photos can be purged right after verification, and students can erase ID data anytime.</p>
          </div>
        </div>
      </div>
    `;
  }

  // ---------------- ADMIN ----------------
  function viewAdmin() {
    if (!state.user || state.user.role !== 'admin') {
      return `<div class="container page-pad"><div class="empty-card"><h3>Admin access required</h3><button class="btn btn-primary mt-16" data-nav="/login">Log in</button></div></div>`;
    }
    const d = state.adminData;
    if (!d) return `<div class="container page-pad muted">Loading…</div>`;
    const st = d.stats;
    return `
      <div class="container page-pad">
        <div class="section-head">
          <div><h1>Founder Admin</h1><p>Manage your 100-student launch cap and waitlist queue.</p></div>
          <a class="btn btn-white btn-sm" href="/api/admin/waitlist.csv" download="sparkcrew-waitlist.csv">${icon('download')} Export CSV</a>
        </div>
        <div class="stats-row">
          <div class="stat-card"><div class="stat-label">Students</div><div class="stat-val">${esc(st.student_count)} / ${esc(st.student_cap)}</div></div>
          <div class="stat-card"><div class="stat-label">Waitlist</div><div class="stat-val">${esc(st.waitlist_count)}</div></div>
          <div class="stat-card"><div class="stat-label">Stores</div><div class="stat-val">${esc(st.employer_count)}</div></div>
          <div class="stat-card"><div class="stat-label">Shifts</div><div class="stat-val">${esc(st.jobs_count)}</div></div>
        </div>
        <div class="panel mt-20" style="max-width:440px">
          <h4>Student cap</h4>
          <form id="cap-form" class="flex-gap mt-12">
            <input class="input" type="number" id="admin-cap" min="1" max="100000" value="${esc(st.student_cap)}" style="max-width:130px" />
            <button type="submit" class="btn btn-primary btn-sm">Update cap</button>
          </form>
        </div>
        <div class="panel mt-20">
          <h4>First-earning fee payments (${esc((d.fee_requests || []).length)})</h4>
          <p class="small muted mt-8">Students are locked after their first paid shift until their ${esc(st.success_fee_percent || 20)}% fee is confirmed.</p>
          <div class="table-wrap mt-12">
            <table class="table">
              <thead><tr><th>Student</th><th>Earned</th><th>Fee Due</th><th>UTR / Ref</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>${!(d.fee_requests || []).length
                ? '<tr><td colspan="6" class="muted">No fee payments yet.</td></tr>'
                : d.fee_requests.map((f) => `<tr>
                    <td><strong>${esc(f.full_name)}</strong><div class="small muted">${esc(f.email)}</div></td>
                    <td>₹${esc(f.first_earning_inr)}</td>
                    <td><strong>₹${esc(f.fee_due_inr)}</strong></td>
                    <td class="mono small">${esc(f.fee_utr || '—')}</td>
                    <td><span class="pill ${f.fee_status === 'paid' ? 'pill-green' : f.fee_status === 'submitted' ? 'pill-amber' : 'pill-red'}">${esc(f.fee_status)}</span></td>
                    <td>${f.fee_status !== 'paid' ? `<button class="btn btn-primary btn-sm" data-unlock-stu="${esc(f.student_id)}">Confirm &amp; Unlock</button>` : '<span class="small muted">Unlocked</span>'}</td>
                  </tr>`).join('')}</tbody>
            </table>
          </div>
        </div>
        <div class="panel mt-20">
          <h4>Waitlist (${esc(d.waitlist.length)})</h4>
          <div class="table-wrap mt-12">
            <table class="table">
              <thead><tr><th>#</th><th>Name</th><th>Email</th><th>Phone</th><th>Area</th><th>Joined</th></tr></thead>
              <tbody>${d.waitlist.length === 0 ? '<tr><td colspan="6" class="muted">No entries yet.</td></tr>' : d.waitlist.map((w) => `<tr><td>#${esc(w.position)}</td><td>${esc(w.full_name)}</td><td>${esc(w.email)}</td><td>${esc(w.phone || '—')}</td><td>${esc(w.area)}</td><td class="small">${esc(fmtDate(w.created_at))}</td></tr>`).join('')}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  }
  function bindAdmin() {
    document.querySelectorAll('[data-unlock-stu]').forEach((b) =>
      b.addEventListener('click', async () => {
        if (!confirm('Confirm fee payment received and unlock all jobs for this student?')) return;
        try {
          await api(`/api/admin/students/${b.dataset.unlockStu}/unlock-fee`, { method: 'POST' });
          toast('Student unlocked!');
          loadRouteData();
        } catch (err) { toast(err.message, 'err'); }
      })
    );
    document.getElementById('cap-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api('/api/admin/settings', { method: 'PATCH', json: { student_cap: Number(document.getElementById('admin-cap').value) } });
        toast('Cap updated.');
        state.stats = await api('/api/stats');
        loadRouteData();
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  boot();
})();
