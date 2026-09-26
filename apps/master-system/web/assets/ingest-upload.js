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

  function sendUpload(file, relativePath, state) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const url = `/api/ingest/upload?filename=${encodeURIComponent(file.name)}&relative_path=${encodeURIComponent(relativePath)}`;
      xhr.open('POST', url);
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      xhr.responseType = 'text';
      xhr.timeout = 0;

      xhr.upload.addEventListener('progress', event => {
        if (!event.lengthComputable || !event.total) return;
        const percent = Math.min(100, Math.floor((event.loaded / event.total) * 100));
        state.textContent = percent >= 100 ? 'PROCESSING' : `UPLOADING ${percent}%`;
      });

      xhr.addEventListener('load', () => {
        let payload = {};
        try { payload = JSON.parse(xhr.responseText || '{}'); } catch (_) {}
        if (xhr.status < 200 || xhr.status >= 300) {
          const message = payload.detail || payload.error || `${xhr.status} ${xhr.statusText || 'upload failed'}`;
          reject(new Error(message));
          return;
        }
        resolve(payload);
      });
      xhr.addEventListener('error', () => reject(new Error(
        'Network path closed during upload. MSC now supports streamed large uploads; refresh after the current server update and retry.'
      )));
      xhr.addEventListener('abort', () => reject(new Error('Upload aborted.')));
      xhr.send(file);
    });
  }

  async function uploadOne(file) {
    const el = row(file);
    const state = el.querySelector('b');
    state.textContent = 'UPLOADING 0%';
    state.className = 'warn';
    try {
      const relativePath = file.webkitRelativePath || file.name;
      const payload = await sendUpload(file, relativePath, state);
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
