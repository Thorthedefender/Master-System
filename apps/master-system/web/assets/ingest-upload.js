(() => {
  const zone = document.getElementById('upload-zone');
  const input = document.getElementById('upload-input');
  const pick = document.getElementById('upload-pick');
  const folderPick = document.getElementById('upload-folder-pick');
  const folderInput = document.getElementById('upload-folder-input');
  const list = document.getElementById('upload-list');
  if (!zone || !input || !pick || !list) return;

  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt = bytes => {
    const n = Number(bytes || 0);
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KiB`;
    return `${(n / (1024 * 1024)).toFixed(1)} MiB`;
  };

  let busy = false;

  function displayName(file) {
    return file.webkitRelativePath || file.name;
  }

  function row(file) {
    const el = document.createElement('div');
    el.className = 'upload-row';
    el.innerHTML = `<div><strong>${esc(displayName(file))}</strong><span>${esc(fmt(file.size))}</span></div><b class="warn">QUEUED</b>`;
    list.prepend(el);
    return el;
  }

  async function uploadOne(file) {
    const el = row(file);
    const state = el.querySelector('b');
    state.textContent = 'UPLOADING';
    state.className = 'warn';
    try {
      const relativePath = file.webkitRelativePath || file.name;
      const response = await fetch(`/api/ingest/upload?filename=${encodeURIComponent(file.name)}&relative_path=${encodeURIComponent(relativePath)}`, {
        method: 'POST',
        headers: {'Content-Type': 'application/octet-stream'},
        body: file
      });
      let payload = {};
      try { payload = await response.json(); } catch (_) {}
      if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
      state.textContent = payload.deduplicated ? 'ALREADY INGESTED' : 'STAGED';
      state.className = 'good';
      el.title = payload.job?.id || '';
      return true;
    } catch (error) {
      state.textContent = 'FAILED';
      state.className = 'bad';
      const detail = document.createElement('small');
      detail.textContent = error.message;
      el.appendChild(detail);
      return false;
    }
  }

  async function uploadFiles(files) {
    if (busy) return;
    const queue = Array.from(files || []).filter(file => file && file.size > 0);
    if (!queue.length) return;
    busy = true;
    zone.dataset.busy = 'true';
    pick.disabled = true;
    if (folderPick) folderPick.disabled = true;
    let changed = false;
    try {
      for (const file of queue) changed = (await uploadOne(file)) || changed;
    } finally {
      busy = false;
      zone.dataset.busy = 'false';
      pick.disabled = false;
      if (folderPick) folderPick.disabled = false;
      input.value = '';
      if (folderInput) folderInput.value = '';
    }
    if (changed) document.getElementById('refresh')?.click();
  }

  pick.addEventListener('click', () => input.click());
  input.addEventListener('change', () => uploadFiles(input.files));
  if (folderPick && folderInput) {
    folderPick.addEventListener('click', event => {
      event.stopPropagation();
      folderInput.click();
    });
    folderInput.addEventListener('change', () => uploadFiles(folderInput.files));
  }
  zone.addEventListener('click', event => {
    if (event.target === zone || event.target.closest('.upload-copy')) input.click();
  });
  zone.addEventListener('dragover', event => {
    event.preventDefault();
    zone.classList.add('dragging');
  });
  zone.addEventListener('dragleave', () => zone.classList.remove('dragging'));
  zone.addEventListener('drop', event => {
    event.preventDefault();
    zone.classList.remove('dragging');
    uploadFiles(event.dataTransfer?.files);
  });
})();
