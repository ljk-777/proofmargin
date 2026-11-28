'use strict';
const get = id => document.getElementById(id);
const kinds = ['Overview','Research Problem','Research Gap','Mechanism','Experiment','Discussion','Claim','Limitation','References','Hypothesis','Contribution','Equation','Section'];
const relations = ['supports','addresses','requires','contradicts','compares_with'];
let paper, node, source, page = 1;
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
  get('passages').replaceChildren(...paper.sources.filter(item => item.page === page).map(item =>
    button(item.text.slice(0, 150), () => {
      const related = paper.nodes.find(candidate => candidate.sources.includes(item.id));
      select(related, item);
    })));
}
function select(next, excerpt) {
  node = next;
  source = excerpt ?? (node && bySource(node.sources[0]));
  get('excerpt').textContent = source ? source.text : '此节点没有证据';
  get('answer').textContent = '';
  get('explain').reset();
  get('explain').querySelector('button').disabled = !source || !node;
  get('edit').hidden = get('edge').hidden = !node;
  if (source) showPage(source.page);
  get('evidence').replaceChildren(...(node?.sources || []).map(id =>
    button('第 ' + bySource(id).page + ' 页 · ' + id, () => select(node, bySource(id)))));
  if (node) {
    get('edit').elements.label.value = node.label;
    get('edit').elements.kind.value = node.kind;
    options(get('edge').elements.target, paper.nodes.filter(item => item !== node).map(item => [item.id, item.label]));
    get('edge').querySelector('button').disabled = paper.nodes.length < 2;
  }
  for (const item of get('graph').children) item.setAttribute('aria-pressed', String(item.dataset.id === node?.id));
}
function render(next, selection, excerpt) {
  paper = next;
  get('title').textContent = paper.title;
  get('welcome').hidden = true;
  get('reader').hidden = get('workspace').hidden = false;
  get('graph').replaceChildren(...paper.nodes.map(item => {
    const card = button(item.label, () => select(item));
    const kind = document.createElement('small');
    kind.textContent = item.kind + ' · ' + item.origin;
    card.prepend(kind);
    card.dataset.id = item.id;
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
  select(paper.nodes.find(item => item.id === selection) || paper.nodes[0], bySource(excerpt));
}
async function library(id) {
  const papers = await api('papers');
  get('library').replaceChildren(...papers.map(item => button(item.title, async () => {
    render(await api('papers/' + item.id));
    get('status').textContent = '';
  })));
  if (id || papers.length) render(await api('papers/' + (id || papers[0].id)));
}
function form(id, action) {
  get(id).onsubmit = guarded(event => action(Object.fromEntries(new FormData(event.currentTarget))));
}
options(get('edit').elements.kind, kinds.map(kind => [kind, kind]));
options(get('edge').elements.relation, relations.map(rel => [rel, rel]));
get('prev').onclick = () => showPage(page - 1);
get('next').onclick = () => showPage(page + 1);
get('settings').onclick = () => get('dialog').showModal();
get('cancel').onclick = () => get('dialog').close();
get('file').onchange = guarded(async event => {
  const file = event.target.files[0];
  if (!file) return;
  get('status').textContent = '正在解析 PDF…';
  try { await library((await api('upload', file, file.name)).id); }
  finally { event.target.value = ''; }
  get('status').textContent = '导入完成';
});
form('arxiv', async body => {
  get('status').textContent = '正在下载并解析…';
  await library((await api('arxiv', body)).id);
  get('status').textContent = '导入完成';
});
form('config', async body => {
  await api('config', body);
  get('config').elements.key.value = '';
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
  const sourceId = source.id;
  const paperId = paper.id;
  get('status').textContent = '正在等待模型…';
  const result = await api('explain', {...fields, paper: paperId, node: node.id,
    source: sourceId, consent: true});
  if (paper.id === paperId && source?.id === sourceId) {
    get('answer').textContent = 'AI 分析 · 已发送摘录 ' + result.sources.join(', ') + '\n\n' +
      result.answer + (result.usage ? '\n\n令牌用量 ' + JSON.stringify(result.usage) : '');
  }
  get('status').textContent = '模型请求已完成';
});
guarded(() => library())();
