'use strict';

const setupFields = [['dataset', '数据集'], ['split', '切分'], ['metric', '指标'],
  ['unit', '单位'], ['protocol', '实验协议']];
const comparability = {one_paper: '仅一篇论文', descriptive: '描述性比较',
  missing_conditions: '条件缺失，不能直接比较', different_conditions: '实验设置不同，不能直接比较',
  matching_reported_conditions: '所填实验条件相同，仍需核对'};
const verdictLabels = {insufficient: '证据不足', supports: '支持',
  partially_supports: '部分支持', contradicts: '矛盾'};
let project;
let editingAnchor;

function textElement(tag, content) {
  const element = document.createElement(tag);
  element.textContent = content;
  return element;
}

function buildSetup(container) {
  container.replaceChildren(...setupFields.map(([name, title]) => {
    const label = textElement('label', title);
    const input = document.createElement('input');
    input.name = name;
    input.maxLength = 160;
    label.append(input);
    return label;
  }));
}
document.querySelectorAll('.setup').forEach(buildSetup);

function jumpTo(id) {
  const excerpt = bySource(id);
  if (!excerpt) return;
  const related = paper.nodes.find(n => n.sources.includes(id));
  select(related, excerpt);
  get(excerpt.rows ? 'table-evidence' : 'excerpt').scrollIntoView({block: 'nearest'});
}
function claimReview() {
  const rows = paper.claim_matrix || [];
  const summary = get('claim-panel').querySelector('summary');
  summary.textContent = '实验论证 · ' + rows.length + ' 条结论';
  get('review').hidden = !rows.length;
  const cards = rows.map(row => {
    const card = document.createElement('article');
    card.className = 'review-card';
    card.append(textElement('strong', row.label));
    if (row.statement) card.append(button('作者陈述 · ' + sourceLocation(row.statement), () => jumpTo(row.statement.id)));
    for (const candidate of row.candidates) {
      card.append(textElement('small', '候选关系 · ' + candidate.relation + ' · ' + candidate.origin));
      for (const id of candidate.sources) {
        card.append(button(candidate.label + ' · ' + sourceLocation(bySource(id)), () => jumpTo(id)));
      }
    }
    card.append(textElement('p', row.review ? '人工核验 · ' + verdictLabels[row.review.verdict]
      : '待核验 · 尚未确认实验依据'));
    for (const id of row.review?.sources || (row.review?.source ? [row.review.source] : [])) {
      card.append(button('核验证据 · ' + sourceLocation(bySource(id)), () => jumpTo(id)));
    }
    if (row.review?.reported_fact) card.append(textElement('p', '实验报告（人工摘录） · ' + row.review.reported_fact));
    if (row.review?.analysis) card.append(textElement('p', '个人判断 · ' + row.review.analysis));
    return card;
  });
  get('claims').replaceChildren(...cards);
  options(get('review').elements.node, rows.map(row => [row.node, row.label]));
  const excerpts = paper.sources.map(s => [s.id, sourceLocation(s) + ' · ' + s.text.slice(0, 66)]);
  options(get('review').elements.source, [['', '尚无证据'], ...excerpts]);
  options(get('review').elements.additional, excerpts);
  updateReviewForm();
}
function updateReviewForm() {
  const fields = get('review').elements;
  const review = (paper.claim_matrix || []).find(row => row.node === fields.node.value)?.review;
  for (const key of ['source', 'verdict', 'reported_fact', 'analysis']) {
    fields[key].value = review?.[key] ?? (key === 'verdict' ? 'insufficient' : '');
  }
  for (const option of fields.additional.options) {
    option.selected = option.value !== review?.source && (review?.sources || []).includes(option.value);
  }
  for (const [key] of setupFields) fields[key].value = review?.setup?.[key] ?? '';
}
document.addEventListener('paper-rendered', claimReview);
get('review').elements.node.onchange = updateReviewForm;
form('review', async fields => {
  const id = paper.id;
  const additional = Array.from(get('review').elements.additional.selectedOptions, option => option.value);
  const updated = await api('claim-review', {...fields, paper: id, additional});
  if (paper.id === id) {
    const previous = get('review').elements.node.value;
    render(updated, node?.id, source?.id);
    get('review').elements.node.value = previous;
    updateReviewForm();
  }
  get('status').textContent = '核验已保存';
});

async function openProjects(requested) {
  const available = await api('workspaces');
  options(get('project-list'), [['', '选择研究空间'], ...available.map(w => [w.id, w.name])]);
  const id = requested || available[0]?.id || '';
  get('project-list').value = id;
  await loadProject(id);
}
async function loadProject(id) {
  renderProject(id ? await api('workspaces/' + id) : undefined);
  get('record').reset();
}
function projectButton(title, action) {
  return button(title, async () => {
    get('project-status').textContent = '';
    try { await action(); } catch (error) { get('project-status').textContent = error.message; }
  });
}
function anchorButton(record) {
  return projectButton('原文 · ' + sourceLocation(record), async () => {
    const next = await api('papers/' + record.paper);
    get('project-dialog').close();
    render(next, undefined, record.source);
    jumpTo(record.source);
  });
}
function renderProject(next) {
  project = next;
  get('project-content').hidden = !project;
  if (!project) return;
  get('add-membership').disabled = !paper || project.papers.some(p => p.id === paper.id);
  get('exports').replaceChildren(...['md', 'json', 'csv'].map(format => {
    const link = textElement('a', format.toUpperCase());
    link.href = '/api/workspaces/' + project.id + '/export/' + format;
    return link;
  }));
  get('members').replaceChildren(...project.papers.map(item => projectButton(item.title, async () => {
    get('project-dialog').close();
    render(await api('papers/' + item.id));
  })));
  get('records').replaceChildren(...project.records.map(record => {
    const article = document.createElement('article');
    article.className = 'review-card';
    article.append(textElement('strong', record.label), textElement('p', record.value));
    if (record.source) article.append(anchorButton(record));
    article.append(projectButton('编辑', () => editRecord(record)),
      projectButton('删除', async () => {
        if (!window.confirm('删除这条研究记录？')) return;
        renderProject(await api('record', {workspace: project.id, id: record.id, remove: true}));
        get('record').reset();
      }));
    return article;
  }));
  const table = document.createElement('table');
  const heading = table.createTHead().insertRow();
  for (const label of ['维度', '可比性', ...project.papers.map(p => p.title)]) {
    heading.append(textElement('th', label));
  }
  const body = table.createTBody();
  for (const dimension of project.matrix) {
    const row = body.insertRow();
    row.insertCell().textContent = dimension.label;
    row.insertCell().textContent = comparability[dimension.comparability];
    for (const item of project.papers) {
      const cell = row.insertCell();
      const matches = dimension.cells.filter(record => record.paper === item.id);
      if (!matches.length) cell.textContent = '缺少证据';
      for (const record of matches) {
        cell.append(textElement('p', record.value), anchorButton(record));
      }
    }
  }
  get('matrix').replaceChildren(textElement('h2', '跨论文比较'),
    project.matrix.length ? table : textElement('p', '为不同论文添加同名维度后可进行对照。'));
  updateRecord();
}
function editRecord(record) {
  const fields = get('record').elements;
  for (const field of ['id', 'kind', 'label', 'value']) fields[field].value = record[field];
  fields.mode.value = record.mode ?? 'descriptive';
  for (const [key] of setupFields) fields[key].value = record.setup?.[key] ?? '';
  editingAnchor = record.source ? {paper: record.paper, source: record.source, page: record.page, file: record.file, line: record.line, end_line: record.end_line} : undefined;
  fields.attach.checked = !!editingAnchor;
  updateRecord();
  fields.label.focus();
}
function updateRecord() {
  const fields = get('record').elements;
  const comparing = fields.kind.value === 'comparison';
  get('comparison-fields').hidden = !comparing;
  fields.attach.required = comparing;
  const reference = editingAnchor || (paper && source && {paper: paper.id, source: source.id, page: source.page,
    file: source.file, line: source.line, end_line: source.end_line});
  fields.attach.disabled = !reference || !project?.papers.some(p => p.id === reference.paper);
  get('attachment').textContent = fields.attach.disabled ? '（请先选择空间内论文的摘录）'
    : ' · ' + sourceLocation(reference);
}
get('record').elements.kind.onchange = updateRecord;
get('record').addEventListener('reset', () => {
  editingAnchor = undefined;
  queueMicrotask(updateRecord);
});
get('projects').onclick = guarded(async () => {
  get('project-dialog').showModal();
  await openProjects(project?.id);
});
get('close-projects').onclick = () => get('project-dialog').close();
get('project-list').onchange = guarded(event => loadProject(event.target.value));
get('add-membership').onclick = async () => {
  try {
    renderProject(await api('membership', {workspace: project.id, paper: paper.id}));
  } catch (error) { get('project-status').textContent = error.message; }
};
function projectForm(id, action) {
  form(id, async fields => {
    get('project-status').textContent = '';
    try { await action(fields); }
    catch (error) { get('project-status').textContent = error.message; }
  });
}
projectForm('create-project', async fields => {
  const created = await api('workspaces', fields);
  await openProjects(created.id);
  get('create-project').reset();
});
projectForm('record', async fields => {
  if (fields.kind === 'comparison' && !fields.attach) {
    throw Error('请先添加当前论文，并选择要引用的原文摘录。');
  }
  if (fields.attach) {
    Object.assign(fields, editingAnchor || {paper: paper.id, source: source.id});
  }
  renderProject(await api('record', {...fields, workspace: project.id}));
  get('record').reset();
  get('project-status').textContent = '条目已保存';
});
