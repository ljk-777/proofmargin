import {getDocument, GlobalWorkerOptions} from '/vendor/pdfjs/build/pdf.mjs';

const assetRoot = '/vendor/pdfjs/';
GlobalWorkerOptions.workerSrc = assetRoot + 'build/pdf.worker.mjs';

const canvas = document.getElementById('page-canvas');
const reader = document.getElementById('page-image');
let task;
let currentUrl;
let rendering;
let sequence = 0;
let visibleRegions = [];
let onSelect;
let parameters;
let completed;

function draw(regions, selected) {
  const context = canvas.getContext('2d');
  for (const region of regions) {
    const active = region.id === selected;
    context.fillStyle = active ? '#df9b3559' : '#76a8911a';
    context.strokeStyle = active ? '#b16514' : '#429374a8';
    context.fillRect(region.x, region.y, region.w, region.h);
    context.strokeRect(region.x, region.y, region.w, region.h);
  }
}

async function show(url, pageNumber, sources, selected, select) {
  parameters = [url, pageNumber, sources, selected, select];
  const token = ++sequence;
  completed = undefined;
  if (rendering) rendering.cancel();
  visibleRegions = [];
  onSelect = select;
  if (url !== currentUrl) {
    if (task) task.destroy().catch(() => {});
    currentUrl = url;
    task = getDocument({
      url,
      cMapUrl: assetRoot + 'cmaps/',
      standardFontDataUrl: assetRoot + 'standard_fonts/',
      wasmUrl: assetRoot + 'wasm/',
      iccUrl: assetRoot + 'iccs/',
      isEvalSupported: false,
    });
  }
  try {
    const doc = await task.promise;
    if (token !== sequence) return;
    const page = await doc.getPage(pageNumber);
    if (token !== sequence) return;
    const size = page.getViewport({scale: 1});
    const width = Math.max(1, reader.parentElement.clientWidth);
    const viewport = page.getViewport({scale: Math.min(2, width / size.width) * Math.min(2, devicePixelRatio)});
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    rendering = page.render({canvas, viewport});
    await rendering.promise;
    if (token !== sequence) return;
    visibleRegions = sources.filter(source => source.pdf_bbox || (page.rotate === 0 &&
      page.view[0] === 0 && page.view[1] === 0)).map(source => {
      const [left, top, right, bottom] = source.pdf_bbox || source.bbox;
      const [x0, y0] = viewport.convertToViewportPoint(left, top);
      const [x1, y1] = viewport.convertToViewportPoint(right, bottom);
      return {id: source.id, overlay: source.overlay, x: Math.min(x0, x1), y: Math.min(y0, y1),
        w: Math.abs(x1 - x0), h: Math.abs(y1 - y0)};
    });
    draw(visibleRegions, selected);
    completed = {url, page: pageNumber};
    reader.hidden = false;
    document.getElementById('pdf').hidden = true;
  } catch (error) {
    if (token !== sequence || error.name === 'RenderingCancelledException') return;
    console.warn('PDF canvas unavailable:', error.message);
    reader.hidden = true;
    document.getElementById('pdf').hidden = false;
  }
}
canvas.addEventListener('click', event => {
  const bounds = canvas.getBoundingClientRect();
  const x = (event.clientX - bounds.left) * canvas.width / bounds.width;
  const y = (event.clientY - bounds.top) * canvas.height / bounds.height;
  const region = visibleRegions.filter(r => !r.overlay && x >= r.x && x <= r.x + r.w &&
    y >= r.y && y <= r.y + r.h).sort((a, b) => a.w * a.h - b.w * b.h)[0];
  if (region) onSelect(region.id);
});
window.addEventListener('resize', () => { if (parameters) show(...parameters); });
function pageImage(url, page) {
  if (completed?.url !== url || completed.page !== page || reader.hidden) {
    throw Error('请等待对应的 PDF 页面渲染完成。');
  }
  const limit = 1250;
  const factor = Math.min(1, limit / Math.max(canvas.width, canvas.height));
  const destination = document.createElement('canvas');
  destination.width = Math.ceil(canvas.width * factor);
  destination.height = Math.ceil(canvas.height * factor);
  destination.getContext('2d').drawImage(canvas, 0, 0, destination.width, destination.height);
  return destination.toDataURL('image/png');
}
export {show, pageImage};
