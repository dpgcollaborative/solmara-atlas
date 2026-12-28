(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('data').textContent);
  const node = (tag, text) => {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  };
  const date = (iso, year = false) => new Date(iso + 'T12:00:00Z').toLocaleDateString('en-GB', {
    day: 'numeric', month: 'short', year: year ? 'numeric' : undefined, timeZone: 'UTC',
  });
  const cash = n => 'XSL ' + n.toLocaleString('en-GB');
  const has = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);

  function locate(story) {
    const map = byId('locator');
    const [cx, cy] = story.point;
    const layer = (tag, attrs) => {
      const item = document.createElementNS('http://www.w3.org/2000/svg', tag);
      for (const [k, v] of Object.entries(attrs)) item.setAttribute(k, v);
      map.append(item);
    };
    map.setAttribute('aria-label', story.place + ' in ' + story.province + ' province, Solmara');
    map.replaceChildren();
    layer('path', { d: data.map, fill: '#92cbb4', stroke: '#205651', 'stroke-width': 0.8 });
    layer('circle', { cx, cy, r: 9, fill: 'none', stroke: '#fff', 'stroke-width': 1 });
    layer('circle', { cx, cy, r: 4, fill: '#ffbf69', stroke: '#103c3a', 'stroke-width': 1.6 });
  }

  function atlas(key, story) {
    for (const link of byId('cases').children) {
      if (link.hash === '#' + key) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    document.title = story.name + ' | Solmara Atlas';
    byId('subject').textContent = story.name + ' · ' + story.service;
    byId('place').textContent = story.place + ' · ' + story.province + ' province';
    byId('title').textContent = story.title;
    locate(story);
    byId('boundary').textContent = story.boundary;
    byId('when').textContent = 'Simulation begins · ' + date(story.date, true);
    byId('assumption').textContent = story.assumption;
    const list = byId('history');
    list.replaceChildren();
    for (const moment of story.history) {
      const row = node('li', '');
      row.dataset.event = moment.ids.join(' ');
      const detail = node('details', '');
      const summary = node('summary', '');
      summary.append(node('time', date(moment.date)), node('span', moment.title));
      detail.append(summary);
      for (const id of moment.ids) {
        const event = data.events[id];
        detail.append(node('p', event.event), node('small', [id, event.site, event.person].join(' · ')));
      }
      row.append(detail);
      list.append(row);
    }
    const home = data.homes[story.household];
    byId('amounts').replaceChildren();
    const amount = (label, value) => {
      const p = node('p', label);
      p.append(node('strong', cash(value)));
      byId('amounts').append(p);
    };
    amount('Closing funds', home.closing);
    for (const [shock, label] of Object.entries(story.comparisons || {})) amount(label, data.shocks[shock]);
    byId('context').textContent = story.context;

    const sources = byId('citations');
    sources.replaceChildren(
      node('p', 'January home · G2 / P1 / I1'),
      node('code', [story.household, home.place, home.door].join(' · ')),
      node('p', 'Expand a dated event to see its record. All later choices are workshop assumptions.'),
    );
    const paths = ['country', 'people', 'sites', 'population', 'timeline', 'households', 'ledger',
      'budgets', 'policy', 'areas', 'gazetteer'];
    if (key === 'nela') paths.push('health');
    if (story.comparisons) paths.push('stress');
    if (key === 'halvi') {
      paths.push('regional');
      sources.append(node('p', 'R1 · From this door to BK-006 on a dry Tuesday. A 30-minute visit, with FR-02 open or closed. Seat availability is unknown.'));
    }
    for (const field of paths) sources.append(node('code', data.sources[field]));
  }

  // A bookmark is a path through the available choices, never a supplied result.
  function resolve(hash) {
    const [key, ...ids] = (hash || 'nela').split('/');
    if (!has(data.cases, key)) return null;
    const story = data.cases[key];
    const trail = [{ id: 'start', choice: null }];
    let step = story.steps.start;
    for (const id of ids) {
      if (!has(step.next, id)) return null;
      trail.push({ id, choice: step.next[id] });
      step = story.steps[id];
    }
    return { key, story, trail, step, path: [key, ...ids].join('/') };
  }

  function save({ story, path, trail, step }) {
    const record = {
      simulation: true, reference: story.reference, scenario: story.service,
      begins: story.date, assumption: story.assumption, path,
      events: story.history.flatMap(moment => moment.ids),
      trail: trail.map(({ id, choice }) => {
        const { office, title, reason, evidence, notice } = story.steps[id];
        return { id, choice, office, title, reason, evidence, notice };
      }),
      xsl: step.xsl, packs: step.packs,
      complete: !Object.keys(step.next).length,
    };
    const file = new Blob([JSON.stringify(record, null, 2)], { type: 'application/json' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(file);
    link.download = story.reference + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function decision(state) {
    const { story, path, trail, step } = state;
    byId('decision').dataset.path = path;
    byId('office').textContent = step.office;
    byId('number').textContent = 'Step ' + trail.length;
    byId('question').textContent = step.title;
    byId('reason').textContent = step.reason;
    byId('evidence').replaceChildren(node('strong', 'Evidence to use'), step.evidence);
    byId('message').textContent = step.notice;
    const actions = byId('actions');
    actions.replaceChildren();
    const end = !Object.keys(step.next).length;
    if (!end) actions.append(node('h3', 'Choose what happens next'));
    for (const [id, label] of Object.entries(step.next)) {
      const button = node('button', label);
      button.dataset.go = id;
      button.onclick = () => { location.hash = path + '/' + id; };
      actions.append(button);
    }
    byId('discussion').hidden = !end;
    byId('discussion').replaceChildren(node('h3', 'Discuss the outcome'), story.discuss);
    byId('back').disabled = trail.length === 1;
    byId('back').onclick = () => { location.hash = path.slice(0, path.lastIndexOf('/')); };
    byId('reset').onclick = () => { location.hash = state.key; };
    byId('trail').replaceChildren(...trail.map(({ id, choice }) => {
      const item = story.steps[id];
      const row = node('li', '');
      row.append(node('strong', choice || item.title), ' ', node('span', item.office));
      return row;
    }));
    const result = step.xsl ? cash(step.xsl) + ' confirmed' :
      step.packs ? '1 seed pack collected' : 'No delivery confirmed';
    byId('total').textContent = result + ' · ' + story.reference;
    byId('save').onclick = () => save(state);
  }

  let previous;
  function show() {
    const requested = resolve(location.hash.slice(1));
    const state = requested || resolve('nela');
    byId('warning').hidden = Boolean(requested);
    if (previous !== state.key) {
      atlas(state.key, state.story);
      byId('events').open = window.innerWidth > 720;
      byId('budget').open = false;
      byId('sources').open = false;
    }
    decision(state);
    if (previous && previous === state.key && requested) {
      byId('question').focus({ preventScroll: true });
      byId('decision').scrollIntoView({ block: 'nearest' });
    } else {
      window.scrollTo(0, 0);
    }
    previous = state.key;
  }

  for (const [key, story] of Object.entries(data.cases)) {
    const link = node('a', '');
    link.href = '#' + key;
    link.append(node('strong', story.name), node('span', story.service));
    byId('cases').append(link);
  }
  byId('print').onclick = () => window.print();
  window.addEventListener('hashchange', show);
  show();
})();
