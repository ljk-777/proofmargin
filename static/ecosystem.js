'use strict';

function zoteroStatus(message) {
  get('zotero-status').textContent = message;
}
async function showZoteroAttachments(item) {
  zoteroStatus('正在查询选中条目的 PDF 附件…');
  const container = get('zotero-attachments');
  container.replaceChildren();
  try {
    const files = await api('zotero-attachments', {item: item.key});
    container.append(textElement('h3', item.title));
    if (!files.length) return zoteroStatus('未找到可导入的 PDF 附件。');
    for (const file of files) {
      const row = document.createElement('div');
      row.append(button('导入 ' + file.title, async () => {
        if (!window.confirm('将此 Zotero PDF 复制到 ProofMargin 的本地论文库？')) return;
        try {
          zoteroStatus('正在导入所选 PDF…');
          const imported = await api('zotero-import', {item: item.key, attachment: file.key, consent: true});
          await library(imported.id);
          get('zotero-dialog').close();
          get('status').textContent = 'Zotero 论文已导入';
        } catch (error) { zoteroStatus(error.message); }
      }));
      container.append(row);
    }
    zoteroStatus('');
  } catch (error) { zoteroStatus(error.message); }
}
get('zotero-button').onclick = () => get('zotero-dialog').showModal();
get('zotero-close').onclick = () => get('zotero-dialog').close();
form('zotero-search', async fields => {
  get('zotero-attachments').replaceChildren();
  get('zotero-results').replaceChildren();
  zoteroStatus('正在搜索本地 Zotero…');
  try {
    const rows = await api('zotero-search', fields);
    get('zotero-results').replaceChildren(...rows.map(item => button(
      [item.title, item.authors.join(', '), item.date].filter(Boolean).join(' · '),
      () => showZoteroAttachments(item))));
    zoteroStatus(rows.length ? '选择条目以查看附件。' : '没有匹配条目。');
  } catch (error) { zoteroStatus(error.message); }
});

function showCodeLinks() {
  const links = (paper.code_links || []).map(item => {
    const row = document.createElement('div');
    const link = textElement('a', item.label);
    link.href = item.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    row.append(link);
    const origin = paper.nodes.find(candidate => candidate.id === item.node);
    if (origin) row.append(button('定位 ' + origin.label, () => select(origin)));
    row.append(button('移除', async () => {
      const id = paper.id;
      const updated = await api('code-link', {paper: id, id: item.id, remove: true});
      if (id === paper.id) render(updated, node?.id, source?.id);
    }));
    return row;
  });
  get('code-links').replaceChildren(...links);
  options(get('code-link').elements.node, [['', '整篇论文'], ...paper.nodes.map(item => [item.id, item.label])]);
  get('code-link').elements.node.value = node?.id || '';
}
document.addEventListener('paper-rendered', showCodeLinks);
document.addEventListener('node-selected', () => { get('code-link').elements.node.value = node?.id || ''; });
form('code-link', async fields => {
  const id = paper.id;
  const updated = await api('code-link', {...fields, paper: id});
  if (id === paper.id) {
    get('code-link').reset();
    render(updated, node?.id, source?.id);
  }
  get('status').textContent = '代码链接已保存';
});
