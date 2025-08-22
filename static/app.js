let state = {
  bookId: null,
  pages: [],
  current: 0,
  ocr: null,
  showBoxes: true,
  srcLang: 'en',
  tgtLang: 'tr',
  transCache: {}
};

const fileInput = document.getElementById('fileInput');
const pageImg   = document.getElementById('pageImg');
const overlay   = document.getElementById('overlay');
const viewer    = document.getElementById('viewer');
const prevBtn   = document.getElementById('prevBtn');
const nextBtn   = document.getElementById('nextBtn');
const pageInfo  = document.getElementById('pageInfo');
const showBoxes = document.getElementById('showBoxes');
const popover   = document.getElementById('popover');
const searchBox = document.getElementById('searchBox');

fileInput.addEventListener('change', async (e) => {
  const file = e.target.files[0];
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/upload', { method: 'POST', body: fd });
  const j = await res.json();
  state.bookId = j.book_id;
  await loadPages();
  state.current = 0;
  await renderPage();
});

async function loadPages(){
  const res = await fetch(`/api/book/${state.bookId}/pages`);
  const j = await res.json();
  state.pages = j.pages;
}

// Key shortcuts
window.addEventListener('keydown', async (e)=>{
  if(e.key === 'r' || e.key === 'R'){
    // Force re-OCR current page
    if(state.pages.length){
      await renderPage(true);
    }
  }
});

prevBtn.onclick = async ()=>{ if(state.current>0){ state.current--; await renderPage(); }};
nextBtn.onclick = async ()=>{ if(state.current < state.pages.length-1){ state.current++; await renderPage(); }};
showBoxes.onchange = ()=>{
  state.showBoxes = showBoxes.checked;
  document.querySelectorAll('.word-box').forEach(el=>{
    el.classList.toggle('hidden', !state.showBoxes);
  });
};

searchBox.addEventListener('input', ()=>{
  const q = searchBox.value.trim().toLowerCase();
  document.querySelectorAll('.word-box').forEach(el=>{
    const t = el.dataset.text.toLowerCase();
    el.classList.toggle('highlight', q && t.includes(q));
  });
});

async function renderPage(force=false){
  const meta = state.pages[state.current];
  pageInfo.textContent = `${state.current+1} / ${state.pages.length}`;
  pageImg.src = meta.image;
  const ocrUrl = force ? (meta.ocr + '?refresh=1') : meta.ocr;
  const res = await fetch(ocrUrl);
  const payload = await res.json();
  state.ocr = payload;

  await new Promise(r=>{ pageImg.onload = r; });

  const scaleX = pageImg.naturalWidth ? (pageImg.clientWidth / payload.width) : 1;
  const scaleY = pageImg.naturalHeight ? (pageImg.clientHeight / payload.height) : scaleX;

  // Align overlay to the image inside the viewer (relative positioning)
  overlay.style.width = pageImg.clientWidth + 'px';
  overlay.style.height = pageImg.clientHeight + 'px';
  overlay.style.left = pageImg.offsetLeft + 'px';
  overlay.style.top  = pageImg.offsetTop + 'px';

  // temizle
  overlay.innerHTML = '';
  payload.words.forEach(w=>{
    const el = document.createElement('div');
    el.className = 'word-box';
    el.style.left = (w.x * scaleX) + 'px';
    el.style.top  = (w.y * scaleY) + 'px';
    el.style.width  = (w.w * scaleX) + 'px';
    el.style.height = (w.h * scaleY) + 'px';
    el.dataset.text = w.text;

    if(!state.showBoxes) el.classList.add('hidden');
    overlay.appendChild(el);
  });
}

async function showPopoverForBox(box){
  // toggle selected state
  document.querySelectorAll('.word-box.selected').forEach(n=> n.classList.remove('selected'));
  box.classList.add('selected');

  const text = box.dataset.text || '';
  const key = `${state.srcLang}->${state.tgtLang}::${normKey(text)}`;
  let trans = state.transCache[key];
  if(typeof trans !== 'string'){
    const fd = new FormData();
    fd.append('text', text);
    fd.append('src', state.srcLang);
    fd.append('tgt', state.tgtLang);
    try{
      const res = await fetch('/api/translate', { method: 'POST', body: fd });
      const j = await res.json();
      trans = j.translated || '';
    } catch(e) { trans = ''; }
    state.transCache[key] = trans;
  }

  popover.innerHTML = `<div class="orig">${escapeHtml(text)}</div><div class="trans">${escapeHtml(trans)}</div>`;
  popover.classList.remove('hidden');
  positionPopoverAtBox(box);
}

function hidePopover(){
  popover.classList.add('hidden');
  document.querySelectorAll('.word-box.selected').forEach(n=> n.classList.remove('selected'));
}

function positionPopoverAtBox(box){
  const pad = 8;
  const rect = box.getBoundingClientRect();
  // default to right side
  let left = rect.right + pad;
  let top = rect.top + pad;
  // ensure within viewport after content applied
  popover.style.left = left + 'px';
  popover.style.top = top + 'px';
  // adjust if overflowing
  const vw = window.innerWidth, vh = window.innerHeight;
  const pr = popover.getBoundingClientRect();
  if(pr.right > vw) left = Math.max(8, rect.left - pr.width - pad);
  if(pr.bottom > vh) top = Math.max(8, vh - pr.height - 8);
  popover.style.left = left + 'px';
  popover.style.top = top + 'px';
}

// Event delegation: click on word-box to show popover; click elsewhere hides
viewer.addEventListener('click', (e)=>{
  const box = e.target.closest('.word-box');
  if(box){
    e.stopPropagation();
    showPopoverForBox(box);
  } else {
    hidePopover();
  }
});

function escapeHtml(s){
  return s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

function normKey(s){
  // simple normalization similar to backend: trim, lower, strip leading/trailing punctuation
  const lowered = s.trim().toLocaleLowerCase();
  // remove punctuation only at edges
  return lowered.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '');
}

window.addEventListener('resize', ()=>{ if(state.pages.length) renderPage(); });
