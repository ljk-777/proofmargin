'use strict';
const get = id => document.getElementById(id);
const kinds = ['Overview','Research Problem','Research Gap','Mechanism','Experiment','Discussion','Claim','Limitation','References','Hypothesis','Contribution','Equation','Section','Figure','Table'];
const relations = ['supports','addresses','requires','contradicts','compares_with'];
let paper, node, source, page = 1;
let activeCell;
const pdfViewer = import('/pdf-viewer.mjs').catch(() => null);
let mathRenderer;
let profiles = {};
const conversations = new Map();
function conversationKey(paperId, sourceId) {
  return paperId + '/' + sourceId + (activeCell ? '/' + activeCell.row + '/' + activeCell.column : '');
}
function showScope() {
  get('model-scope').textContent = activeCell ? '仅发送选中单元格 · ' + activeCell.text : '';
}
async function loadProfiles() {
  profiles = await api('model-profiles');
  describeProfile();
}
function describeProfile() {
  const task = get('explain').elements.task.value;
  const model = profiles[task];
  get('model-target').textContent = model ? model.host + ' · ' + model.model : '该角色尚未配置';
  const visual = task === 'vision';
  get('page-permission').hidden = !visual;
  get('explain').elements.pageConsent.required = visual;
}
function updateConversation() {
  const turns = paper && source ? conversations.get(conversationKey(paper.id, source.id)) || [] : [];
  const cards = turns.map(turn => {
    const section = document.createElement('article');
    section.className = 'review-card';
    const question = document.createElement('strong');
    question.textContent = '提问 · ' + turn.question;
    const answer = document.createElement('pre');
    answer.textContent = turn.result.answer;
    const meta = document.createElement('small');
    const tokens = turn.result.usage?.total_tokens;
    meta.textContent = 'AI 分析 · ' + turn.task + (Number.isFinite(tokens) ? ' · ' + tokens + ' 令牌' : '') +
      (turn.result.cached ? ' · 缓存' : '');
    section.append(question);
    const evidence = turn.result.grounded;
    if (turn.result.structured_failed) section.append(textElement('small', '模型未返回可识别的证据 JSON。'));
    if (evidence) {
      for (const fact of evidence.facts) {
        const part = document.createElement('details');
        part.append(textElement('summary', '模型归纳 · ' + fact.statement),
          textElement('blockquote', fact.quote), button('原文 · ' + fact.source, () => select(node, bySource(fact.source))));
        section.append(part);
      }
      if (evidence.rejected) section.append(textElement('small', '已移除 ' + evidence.rejected + ' 条引文不匹配的陈述。'));
      if (evidence.missing_evidence) section.append(textElement('p', '缺少证据 · ' + evidence.missing_evidence));
    }
    section.append(answer, meta);
    return section;
  });
  get('conversation').replaceChildren(...cards);
  const result = turns.at(-1)?.result;
  const citations = (result?.citations || []).map(id => button('模型引用 · ' + id, () => {
    const item = bySource(id);
    select(node, item);
  }));
  if (result && !result.citations?.length) {
    citations.push(textElement('p', '回答未包含可核对的引文。'));
  }
  if (result?.invalid_citations?.length) {
    const warning = document.createElement('p');
    warning.textContent = '模型引用了未发送的来源 ' + result.invalid_citations.join(', ');
    citations.push(warning);
  }
  get('citations').replaceChildren(...citations);
}
function sourceLocation(excerpt) {
  return excerpt.type === 'latex' || excerpt.file
    ? excerpt.file + ' · 第 ' + excerpt.line + '–' + (excerpt.end_line || excerpt.line) + ' 行'
    : '第 ' + excerpt.page + ' 页';
}
function showFormula(excerpt) {
  const formula = get('formula');
  formula.hidden = true;
  if (!excerpt?.latex) return;
  mathRenderer ||= import('/vendor/katex/katex.mjs').then(module => module.default).catch(() => null);
  mathRenderer.then(renderer => {
    if (source !== excerpt || !renderer) return;
    formula.hidden = false;
    renderer.render(excerpt.latex, formula, {output: 'mathml', displayMode: true,
      trust: false, throwOnError: false, maxExpand: 100, maxSize: 12});
  });
}
async function api(path, body, title) {
  const headers = {'X-ProofMargin': '1'};
  if (title) headers['X-Paper-Title'] = encodeURIComponent(title);
  const res = await fetch('/api/' + path, body === undefined ? {} : {
    method: 'POST', headers, body: title ? body : JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
function guarded(action) {
  return async event => {
    event?.preventDefault();
    try { await action(event); } catch (error) { get('status').textContent = error.message; }
  };
}
function button(label, action) {
  const element = document.createElement('button');
  element.type = 'button';
  element.textContent = label;
  element.onclick = guarded(action);
  return element;
}
function options(select, entries) {
  select.replaceChildren(...entries.map(([id, label]) => new Option(label, id)));
}
function bySource(id) { return paper.sources.find(item => item.id === id); }
function showPage(number) {
  page = Math.min(paper.pages, Math.max(1, number));
  const url = '/api/papers/' + paper.id + '/pdf#page=' + page;
  if (get('pdf').getAttribute('src') !== url) get('pdf').src = url;
  get('open').href = url;
  get('page').textContent = page + ' / ' + paper.pages;
  get('prev').disabled = page === 1;
  get('next').disabled = page === paper.pages;
  const activePaper = paper.id;
  const currentPage = page;
  const passages = paper.sources.filter(item => item.page === currentPage);
  function selectPassage(id) {
    const item = bySource(id);
    const related = paper.nodes.find(candidate => candidate.sources.includes(id) && candidate.origin === 'artifact candidate') ||
      paper.nodes.find(candidate => candidate.sources.includes(id));
    select(related, item);
  }
  get('passages').replaceChildren(...passages.map(item =>
    button(item.text.slice(0, 150), () => selectPassage(item.id))));
  pdfViewer.then(viewer => {
    if (viewer && paper.id === activePaper && page === currentPage) {
      const cell = activeCell && source?.page === page ? [{id: 'active-cell', pdf_bbox: activeCell.pdf_bbox, overlay: true}] : [];
      viewer.show(url.split('#')[0], page, [...passages, ...cell], cell.length ? cell[0].id : source?.id, selectPassage);
    }
  });
}
const questionPresets = {
  Equation: [
    ['变量与维度', '解释公式的每个变量、维度和约束。指出摘录未给定的量。'],
    ['分步推导', '基于摘录分步解释推导。逐步标明论文给出的步骤与用于理解的补充推理。'],
    ['代码示例', '给出可用于理解该公式的最小代码示例。注明这是示例及其假设。'],
  ],
  Mechanism: [
    ['方法架构', '梳理输入、输出、数据流、模块依赖和训练目标。明确标注摘录中的信息缺口。'],
    ['设计动机', '解释方法的设计动机及它解决的问题。区分作者阐述和推断。'],
  ],
  Experiment: [
    ['对照和指标', '提取实验设定、对照组、数据集、评价指标与结果。缺失的字段请标明。'],
    ['证据局限', '分析该实验能支持哪些结论，以及统计、对照和外推方面的限制。'],
  ],
  Claim: [
    ['结论与证据', '区分作者结论和摘录中的实际证据，并指出还需要核对哪些实验。'],
  ],
};
function showQuestionPresets(kind) {
  get('question-presets').replaceChildren(...(questionPresets[kind] || []).map(([label, question]) =>
    button(label, () => {
      get('explain').elements.question.value = question;
      get('explain').elements.question.focus();
    })));
}
function select(next, excerpt) {
  node = next;
  activeCell = undefined;
  showScope();
  showQuestionPresets(node?.kind);
  source = excerpt ?? (node?.kind === 'Table' || node?.kind === 'Figure'
    ? node.sources.map(bySource).find(s => s?.rows || s?.type === 'figure_region') : undefined)
    ?? (node && bySource(node.sources[0]));
  get('node-detail').textContent = node?.detail || '';
  get('excerpt').textContent = source ? source.text : '此节点没有证据';
  get('excerpt').hidden = !!source?.rows;
  get('location').textContent = source ? sourceLocation(source) +
    (source.type === 'pdf_equation' ? ' · PDF 公式片段，符号和顺序请核对原图' :
      source.type === 'ocr' ? ' · OCR 转写，请核对原图' : '') : '';
  showFormula(source);
  showTable(source);
  get('explain').querySelectorAll('input[type=checkbox]').forEach(input => {
    if (input.required || input.name === 'pageConsent') input.checked = false;
  });
  get('explain').querySelector('button').disabled = !source;
  describeProfile();
  updateConversation();
  get('edit').hidden = get('edge').hidden = !node;
  get('new-node').hidden = !source;
  if (source?.page) showPage(source.page);
  get('evidence').replaceChildren(...(node?.sources || []).map(id => {
    const item = bySource(id);
    const title = item.rows ? '表格区域' : item.type === 'figure_region' ? '图像区域' :
      node.kind === 'Table' ? '表题' : node.kind === 'Figure' ? '图题' : item.section;
    const choice = button(title + ' · ' + sourceLocation(item), () => select(node, item));
    choice.setAttribute('aria-pressed', String(item.id === source?.id));
    return choice;
  }));
  if (node) {
    get('edit').elements.label.value = node.label;
    get('edit').elements.kind.value = node.kind;
    get('edit').elements.detail.value = node.detail || '';
    options(get('edge').elements.target, paper.nodes.filter(item => item !== node).map(item => [item.id, item.label]));
    get('edge').querySelector('button').disabled = paper.nodes.length < 2;
  }
  get('inline-references').replaceChildren(...(source?.reference_indices || []).map(index => {
    const reference = paper.references[index];
    return button('引文 · ' + reference.label, () => selectReference(reference));
  }));
  for (const item of get('graph').children) item.setAttribute('aria-pressed', String(item.dataset.id === node?.id));
  const link = new URL(location.href);
  link.searchParams.set('paper', paper.id);
  if (source) link.searchParams.set('source', source.id);
  else link.searchParams.delete('source');
  history.replaceState(null, '', link);
  document.dispatchEvent(new Event('node-selected'));
}
function showTable(excerpt) {
  const container = get('table-evidence');
  container.hidden = get('table-lookup-panel').hidden = !excerpt?.rows;
  get('table-lookup').reset();
  get('table-lookup-result').textContent = '';
  container.replaceChildren();
  if (!excerpt?.rows) return;
  const table = document.createElement('table');
  const caption = document.createElement('caption');
  caption.textContent = '表格候选 · 点击数值定位，分组和表头请对照原图';
  table.append(caption);
  const body = table.createTBody();
  const picks = [];
  excerpt.rows.forEach((cells, rowNumber) => {
    const row = body.insertRow();
    cells.forEach((cell, colNumber) => {
      const pick = button(cell.text, () => {
        const same = activeCell?.row === rowNumber && activeCell?.column === colNumber;
        activeCell = same ? undefined : {...cell, row: rowNumber, column: colNumber};
        for (const option of picks) option.setAttribute('aria-pressed', String(option === pick && !same));
        showScope();
        updateConversation();
        get('explain').querySelector('input[required]').checked = false;
        showPage(excerpt.page);
      });
      pick.setAttribute('aria-pressed', 'false');
      pick.dataset.row = rowNumber;
      pick.dataset.column = colNumber;
      picks.push(pick);
      row.insertCell().append(pick);
    });
  });
  container.append(table);
}
function selectReference(reference) {
  const location = bySource(reference.source);
  const related = paper.nodes.find(candidate => candidate.kind === 'References' &&
    candidate.sources.includes(reference.source));
  select(related, location);
}
function render(next, selection, excerpt) {
  paper = next;
  get('title').textContent = paper.title;
  for (const item of get('library').children) {
    if (item.dataset.paper === paper.id) item.setAttribute('aria-current', 'true');
    else item.removeAttribute('aria-current');
  }
  get('welcome').hidden = true;
  get('reader').hidden = get('workspace').hidden = false;
  get('reprocess').hidden = paper.layout_update_available === false ||
    (paper.layout_update_available === undefined && paper.parser_version >= 6);
  get('reference-panel').hidden = !paper.references?.length;
  get('reference-list').replaceChildren(...(paper.references || []).map(item =>
    button((item.label || '[' + item.number + ']') + ' · ' + item.title, () => selectReference(item))));
  get('tex-files').replaceChildren(...(paper.source_files || []).map(file => {
    const block = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = file.name;
    const content = document.createElement('pre');
    content.textContent = file.text;
    block.append(title, content);
    return block;
  }));
  get('graph').replaceChildren(...paper.nodes.map(item => {
    const card = button(item.label, () => select(item));
    const kind = document.createElement('small');
    kind.textContent = item.kind + ' · ' + item.origin;
    card.prepend(kind);
    card.dataset.id = item.id;
    card.dataset.kind = item.kind;
    return card;
  }));
  get('edges').replaceChildren(...paper.edges.map(item => {
    const row = document.createElement('div');
    const from = paper.nodes.find(n => n.id === item.from);
    const to = paper.nodes.find(n => n.id === item.to);
    row.append(button(from.label, () => select(from)), ' → ' + item.relation + ' → ',
      button(to.label, () => select(to)), ' · ' + item.origin + ' ',
      button('移除', async () => render(await api('edge', {paper: paper.id, node: from.id,
        target: to.id, relation: item.relation, remove: true}), node?.id, source?.id)));
    return row;
  }));
  showPage(1);
  requestAnimationFrame(drawGraph);
  document.dispatchEvent(new Event('paper-rendered'));
  const selectedSource = bySource(excerpt);
  const active = paper.nodes.find(item => item.id === selection) ||
    (selectedSource && paper.nodes.find(item => item.sources.includes(selectedSource.id)));
  select(active || (!selectedSource ? paper.nodes[0] : undefined), selectedSource);
}
form('table-lookup', async fields => {
  const selected = source;
  try {
    const result = await api('table-lookup', {...fields, paper: paper.id, source: selected.id});
    if (source !== selected) return;
    const match = get('table-evidence').querySelector('button[data-row="' + result.row +
      '"][data-column="' + result.column + '"]');
    if (match.getAttribute('aria-pressed') !== 'true') match.click();
    get('table-lookup-result').textContent = result.row_label + ' × ' + result.column_label + ' = ' + result.text;
  } catch (error) {
    if (source === selected) get('table-lookup-result').textContent = error.message;
  }
});
let libraryItems = [];
function showLibrary() {
  const query = get('library-filter').value.trim().toLocaleLowerCase();
  get('library').replaceChildren(...libraryItems.filter(item =>
    item.title.toLocaleLowerCase().includes(query)).map(item => {
      const entry = button(item.title, async () => {
        render(await api('papers/' + item.id));
        get('status').textContent = '';
      });
      entry.dataset.paper = item.id;
      if (paper?.id === item.id) entry.setAttribute('aria-current', 'true');
      return entry;
    }));
}
get('library-filter').oninput = showLibrary;
async function library(id, excerpt) {
  libraryItems = await api('papers');
  showLibrary();
  const chosen = libraryItems.find(item => item.id === id) || libraryItems[0];
  if (chosen) render(await api('papers/' + chosen.id), undefined, chosen.id === id ? excerpt : undefined);
}
function form(id, action) {
  get(id).onsubmit = guarded(event => action(Object.fromEntries(new FormData(event.currentTarget))));
}
options(get('edit').elements.kind, kinds.map(kind => [kind, kind]));
options(get('new-node').elements.kind, kinds.map(kind => [kind, kind]));
form('new-node', async fields => {
  const id = paper.id;
  const updated = await api('node', {...fields, paper: id, source: source.id});
  if (paper.id === id) render(updated, updated.nodes.at(-1).id);
  get('new-node').reset();
});
function drawGraph() {
  const map = get('graph-map');
  if (!paper || !map.clientWidth || !map.clientHeight) return;
  const canvas = get('graph-lines');
  const ratio = Math.min(2, devicePixelRatio);
  const bounds = map.getBoundingClientRect();
  canvas.width = Math.round(bounds.width * ratio);
  canvas.height = Math.round(bounds.height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio);
  const boxes = new Map([...get('graph').children].map(card => [card.dataset.id, card.getBoundingClientRect()]));
  for (const edge of paper.edges) {
    const from = boxes.get(edge.from);
    const to = boxes.get(edge.to);
    if (!from || !to) continue;
    const fy = (from.top + from.height / 2) - bounds.top;
    const ty = (to.top + to.height / 2) - bounds.top;
    const side = from.left === to.left || from.left < to.left ? 'right' : 'left';
    const targetSide = from.left === to.left ? side : side === 'right' ? 'left' : 'right';
    const fx = from[side] - bounds.left;
    const tx = to[targetSide] - bounds.left;
    const control = fx + (side === 'right' ? 15 : -15);
    const near = tx + (targetSide === 'right' ? 15 : -15);
    ctx.strokeStyle = edge.origin === 'user' ? '#23684e' : '#888d69';
    ctx.setLineDash(edge.origin === 'user' ? [] : [3, 3]);
    ctx.beginPath();
    ctx.moveTo(fx, fy);
    ctx.bezierCurveTo(control, fy, near, ty, tx, ty);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.moveTo(tx + Math.sign(near - tx) * 5, ty - 4);
    ctx.lineTo(tx, ty);
    ctx.lineTo(tx + Math.sign(near - tx) * 5, ty + 4);
    ctx.stroke();
  }
}
new ResizeObserver(drawGraph).observe(get('graph-map'));
options(get('edge').elements.relation, relations.map(rel => [rel, rel]));
get('reprocess').onclick = guarded(async () => {
  const id = paper.id;
  const summary = await api('reprocess', {paper: id});
  const revised = await api('papers/' + id);
  if (paper.id === id) render(revised, node?.id, source?.id);
  get('status').textContent = '解析已更新 · 新增 ' + summary.new_sources + ' 个证据、' +
    summary.new_nodes + ' 个候选节点';
});
get('prev').onclick = () => showPage(page - 1);
get('next').onclick = () => showPage(page + 1);
get('settings').onclick = guarded(async () => {
  get('dialog').showModal();
  await loadProfiles();
  describeSettings();
});
function describeSettings() {
  const model = profiles[get('config').elements.task.value];
  get('config-status').textContent = model ? '当前设置 ' + model.host + ' · ' + model.model : '';
  get('remove-profile').disabled = !model;
}
get('config').elements.task.onchange = () => {
  const fields = get('config').elements;
  fields.base.value = fields.model.value = fields.key.value = fields.temperature.value = '';
  describeSettings();
};
get('remove-profile').onclick = guarded(async () => {
  await api('config', {task: get('config').elements.task.value, remove: true});
  await loadProfiles();
  describeSettings();
});
get('explain').elements.task.onchange = () => {
  get('explain').querySelector('input[required]').checked = false;
  get('explain').elements.pageConsent.checked = false;
  describeProfile();
};
get('cancel').onclick = () => get('dialog').close();
get('file').onchange = guarded(async event => {
  const file = event.target.files[0];
  if (!file) return;
  get('status').textContent = '正在解析 PDF…';
  try { await library((await api('upload', file, file.name)).id); }
  finally { event.target.value = ''; }
  get('status').textContent = '导入完成';
});
get('latex-file').onchange = guarded(async event => {
  const file = event.target.files[0];
  if (!file) return;
  const id = paper.id;
  try {
    const updated = await api('papers/' + id + '/latex', file, file.name);
    if (id === paper.id) render(updated, node?.id, source?.id);
  } finally { event.target.value = ''; }
  get('status').textContent = 'LaTeX 源码已附加';
});
form('arxiv-source', async body => {
  const id = paper.id;
  get('status').textContent = '正在获取 LaTeX 源码…';
  const updated = await api('arxiv-source', {...body, paper: id});
  if (id === paper.id) render(updated, node?.id, source?.id);
  get('status').textContent = 'LaTeX 源码已附加';
});
form('arxiv', async body => {
  get('status').textContent = '正在下载并解析…';
  await library((await api('arxiv', body)).id);
  get('status').textContent = '导入完成';
});
form('config', async body => {
  await api('config', body);
  const task = body.task;
  get('config').reset();
  get('config').elements.task.value = task;
  await loadProfiles();
  get('dialog').close();
  get('status').textContent = '模型已配置';
});
for (const action of ['edit', 'edge']) form(action, async fields => {
  const paperId = paper.id;
  const nodeId = node.id;
  const saved = await api(action, {...fields, paper: paperId, node: nodeId});
  if (paper.id === paperId) render(saved, node?.id, source?.id);
  get('status').textContent = '已保存';
});
form('explain', async fields => {
  const excerpt = source;
  const paperId = paper.id;
  const key = conversationKey(paperId, excerpt.id);
  const cell = activeCell ? {row: activeCell.row, column: activeCell.column} : undefined;
  const previous = conversations.get(key) || [];
  const history = fields.follow ? previous.slice(-3).flatMap(turn => [
    {role: 'user', content: turn.question.slice(0, 1600)},
    {role: 'assistant', content: turn.result.answer.slice(0, 1600)},
  ]) : [];
  let image;
  if (fields.task === 'vision') {
    const viewer = await pdfViewer;
    if (!viewer || !excerpt.page) throw Error('视觉模型需要已渲染的 PDF 摘录。');
    image = viewer.pageImage('/api/papers/' + paperId + '/pdf', excerpt.page);
  }
  get('status').textContent = '正在等待模型…';
  const result = await api('explain', {task: fields.task, question: fields.question,
    paper: paperId, node: node?.id, source: excerpt.id, consent: true, cell,
    page_consent: !!fields.pageConsent, use_cache: !!fields.useCache, history, image});
  conversations.set(key, [...(conversations.get(key) || []), {question: fields.question,
    task: fields.task, result}].slice(-8));
  if (conversations.size > 32) conversations.delete(conversations.keys().next().value);
  if (paper.id === paperId && source?.id === excerpt.id && conversationKey(paperId, excerpt.id) === key) {
    updateConversation();
    document.querySelector('#explain input[required]').checked = false;
    get('explain').elements.pageConsent.checked = false;
  }
  get('status').textContent = result.cached ? '已读取会话缓存' : '模型请求已完成';
});
guarded(async () => {
  const params = new URLSearchParams(location.search);
  await Promise.all([library(params.get('paper'), params.get('source')), loadProfiles()]);
})();
