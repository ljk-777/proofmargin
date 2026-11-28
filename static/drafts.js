'use strict';

let draftState;
const draftNames = {graph: '论证草稿', claim: '证据分析草稿', workspace: '跨论文综合草稿'};
const draftForm = get('draft-form');

function draftTarget(state) {
  return state.mode === 'workspace' ? state.workspace : state.paper;
}

function changeDraftModel() {
  const model = profiles[draftForm.elements.task.value];
  get('draft-model').textContent = model ? model.host + ' · ' + model.model : '该角色尚未配置';
}

async function loadDraftPaper(id) {
  if (!id) return;
  const state = draftState;
  if (!state.documents.has(id)) {
    state.documents.set(id, await api('papers/' + id));
  }
  if (draftState === state && get('draft-paper').value === id) renderDraftSources();
}

async function openDraft(mode) {
  const state = {mode, paper: paper?.id, workspace: project?.id,
    claim: mode === 'claim' ? get('review').elements.node.value : undefined,
    documents: new Map(), selection: new Map()};
  draftState = state;
  if (paper) state.documents.set(paper.id, paper);
  const entries = mode === 'workspace' ? project.papers : [{id: paper.id, title: paper.title}];
  options(get('draft-paper'), entries.map(entry => [entry.id, entry.title]));
  get('draft-paper').value = entries.some(entry => entry.id === paper?.id) ? paper.id : entries[0]?.id || '';
  get('draft-title').textContent = draftNames[mode];
  draftForm.reset();
  get('draft-filter').value = '';
  get('draft-options').replaceChildren();
  get('draft-status').textContent = '请选择最多 8 个摘录。每段最多发送预览中的 1,500 字符。';
  get('draft-results').replaceChildren();
  if (mode === 'claim') {
    const claim = paper.nodes.find(item => item.id === state.claim);
    const selected = claim?.sources.map(bySource).find(Boolean);
    if (selected) state.selection.set(paper.id + selected.id, {document: paper, source: selected});
  } else if (source && entries.some(entry => entry.id === paper?.id)) {
    state.selection.set(paper.id + source.id, {document: paper, source});
  }
  get('draft-dialog').showModal();
  await Promise.all([loadProfiles(), loadDraftPaper(get('draft-paper').value)]);
  if (draftState !== state) return;
  changeDraftModel();
  renderDraftSources();
  await refreshDrafts();
}
function renderDraftSources() {
  const state = draftState;
  const paperDocument = state.documents.get(get('draft-paper').value);
  const words = get('draft-filter').value.toLocaleLowerCase().trim().split(/\s+/);
  const sources = paperDocument?.sources.filter(excerpt => {
    const candidate = (sourceLocation(excerpt) + ' ' + excerpt.section + ' ' + excerpt.text).toLocaleLowerCase();
    return words.every(word => candidate.includes(word));
  }) || [];
  get('draft-options').replaceChildren(...sources.slice(0, 32).map(excerpt => {
    const key = paperDocument.id + excerpt.id;
    const selected = state.selection.has(key);
    return button((selected ? '✓ ' : '') + sourceLocation(excerpt) + ' · ' + excerpt.text.slice(0, 105), () => {
      if (selected) state.selection.delete(key);
      else if (state.selection.size < 8) state.selection.set(key, {document: paperDocument, source: excerpt});
      else throw Error('每次最多选择 8 个摘录。');
      draftForm.querySelector('input[required]').checked = false;
      renderDraftSources();
    });
  }));
  if (sources.length > 32) {
    get('draft-options').append(textElement('small', '继续筛选以查看其余 ' + (sources.length - 32) + ' 个匹配。'));
  }
  get('draft-selected').replaceChildren(...[...state.selection].map(([key, chosen]) => {
    const preview = document.createElement('details');
    const heading = textElement('summary', chosen.document.title + ' · ' + sourceLocation(chosen.source));
    const text = textElement('pre', chosen.source.text.slice(0, 1500));
    preview.append(heading, text, button('移除摘录', () => {
      state.selection.delete(key);
      draftForm.querySelector('input[required]').checked = false;
      renderDraftSources();
    }));
    return preview;
  }));
}

async function jumpDraftEvidence(evidence) {
  if (paper?.id !== evidence.paper) render(await api('papers/' + evidence.paper), undefined, evidence.source);
  get('draft-dialog').close();
  if (get('project-dialog').open) get('project-dialog').close();
  jumpTo(evidence.source);
}

function displayEvidence(evidence) {
  return evidence.map(anchor => {
    const box = document.createElement('div');
    box.append(button(anchor.title + ' · ' + sourceLocation(anchor), () => jumpDraftEvidence(anchor)),
      textElement('blockquote', anchor.quote));
    return box;
  });
}

function draftCard(state, draft) {
  const panel = document.createElement('details');
  const usage = draft.usage?.total_tokens;
  panel.append(textElement('summary', 'AI 草稿 · ' + (draft.nodes || draft.items).length + ' 项' +
    (Number.isFinite(usage) ? ' · ' + usage + ' 令牌' : '')));
  if (draft.rejected) {
    panel.append(textElement('p', '已排除 ' + draft.rejected + ' 条无法核对引文或结构的建议。'));
  }
  const picks = new Map();
  for (const item of draft.nodes || draft.items) {
    const card = document.createElement('article');
    card.className = 'review-card';
    card.append(textElement('strong', item.label), textElement('small', 'AI 候选 · ' + item.kind),
      textElement('p', item.detail), ...displayEvidence(item.evidence));
    if (state.mode === 'graph') {
      const label = textElement('label', ' 导入为候选节点');
      const check = document.createElement('input');
      check.type = 'checkbox';
      check.disabled = paper.id === state.paper && paper.nodes.some(node => node.id === 'ai-' + draft.id + '-' + item.id);
      label.prepend(check);
      picks.set(item.id, check);
      card.append(label);
    }
    panel.append(card);
  }
  if (state.mode === 'graph' && draft.nodes.length) {
    const labels = new Map(draft.nodes.map(item => [item.id, item.label]));
    for (const relation of draft.edges) {
      const edge = document.createElement('details');
      edge.append(textElement('summary', labels.get(relation.from) + ' → ' + relation.relation + ' → ' +
        labels.get(relation.to)), ...displayEvidence(relation.evidence));
      panel.append(edge);
    }
    panel.append(button('导入所选候选', async () => {
      const chosen = [...picks].filter(([, check]) => check.checked).map(([id]) => id);
      const updated = await api('draft-accept', {paper: state.paper, draft: draft.id, selected: chosen});
      if (paper.id === state.paper) render(updated, node?.id, source?.id);
      get('draft-status').textContent = '候选已加入逻辑图，现有编辑已保留。';
      await refreshDrafts();
    }));
  }
  return panel;
}

async function refreshDrafts() {
  const state = draftState;
  const drafts = await api('drafts/' + state.mode + '/' + draftTarget(state));
  if (draftState !== state) return;
  const cards = drafts.filter(d => state.mode !== 'claim' || d.claim === state.claim).map(d => draftCard(state, d));
  if (cards.length) cards[0].open = true;
  get('draft-results').replaceChildren(...cards);
}
get('graph-draft').onclick = guarded(() => openDraft('graph'));
get('claim-draft').onclick = guarded(() => {
  if (!get('review').elements.node.value) throw Error('请先选择一个结论节点。');
  return openDraft('claim');
});
get('workspace-draft').onclick = guarded(() => {
  if (project.papers.length < 2) throw Error('研究空间中至少需要两篇论文。');
  return openDraft('workspace');
});
get('close-draft').onclick = () => get('draft-dialog').close();
get('draft-paper').onchange = guarded(event => loadDraftPaper(event.target.value));
get('draft-filter').oninput = renderDraftSources;
draftForm.elements.task.onchange = () => {
  draftForm.querySelector('input[required]').checked = false;
  changeDraftModel();
};
form('draft-form', async fields => {
  const state = draftState;
  const refs = [...state.selection.values()].map(item => ({paper: item.document.id, source: item.source.id}));
  const submit = draftForm.querySelector('button[type=submit]');
  submit.disabled = true;
  get('draft-status').textContent = '正在生成并核对引文…';
  try {
    await api('draft', {mode: state.mode, paper: state.paper, workspace: state.workspace, claim: state.claim,
      task: fields.task, refs, focus: fields.focus, consent: true});
    if (draftState === state) {
      await refreshDrafts();
      get('draft-status').textContent = '草稿已保存，判断仍需人工核验。';
      draftForm.querySelector('input[required]').checked = false;
    }
  } catch (error) {
    if (draftState === state) get('draft-status').textContent = error.message;
  } finally { submit.disabled = false; }
});
