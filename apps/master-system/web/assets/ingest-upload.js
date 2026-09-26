(() => {
  const zone = document.getElementById('upload-zone');
  const input = document.getElementById('upload-input');
  const pick = document.getElementById('upload-pick');
  const folderInput = document.getElementById('upload-folder-input');
  const folderPick = document.getElementById('upload-folder-pick');
  const list = document.getElementById('upload-list');
  if (!zone || !input || !pick || !list) return;

  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt = bytes => {
    const n = Number(bytes || 0);
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KiB`;
    if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MiB`;
    return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
  };

  let busy = false;

  function row(file) {
    const el = document.createElement('div');
    el.className = 'upload-row';
    el.innerHTML = `<div><strong>${esc(file.name)}</strong><span>${esc(fmt(file.size))}</span></div><b class="warn">QUEUED</b>`;
    list.prepend(el);
    return el;
  }

  function setBusy(value) {
    busy = value;
    zone.dataset.busy = value ? 'true' : 'false';
    pick.disabled = value;
    if (folderPick) folderPick.disabled = value;
  }

  async function jsonResponse(response) {
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
    return payload;
  }

  async function uploadOne(file) {
    const el = row(file);
    const status = el.querySelector('b');
    status.textContent = 'UPLOADING';
    status.className = 'warn';
    try {
      const response = await fetch(`/api/ingest/upload?filename=${encodeURIComponent(file.name)}`, {
        method: 'POST',
        headers: {'Content-Type': 'application/octet-stream'},
        body: file
      });
      const payload = await jsonResponse(response);
      status.textContent = payload.deduplicated ? 'ALREADY INGESTED' : 'STAGED';
      status.className = 'good';
      el.title = payload.job?.id || '';
      return true;
    } catch (error) {
      status.textContent = 'FAILED';
      status.className = 'bad';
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
    setBusy(true);
    let changed = false;
    try {
      for (const file of queue) changed = (await uploadOne(file)) || changed;
    } finally {
      setBusy(false);
      input.value = '';
    }
    if (changed) document.getElementById('refresh')?.click();
  }

  async function uploadFolder(files) {
    if (busy) return;
    const queue = Array.from(files || []).filter(file => file && file.size >= 0);
    if (!queue.length) return;
    const firstPath = queue[0].webkitRelativePath || queue[0].name || 'folder';
    const rootName = firstPath.split('/').filter(Boolean)[0] || 'folder';
    const totalBytes = queue.reduce((sum, file) => sum + Number(file.size || 0), 0);
    const el = row({name: `${rootName}/ · ${queue.length} files`, size: totalBytes});
    const status = el.querySelector('b');
    setBusy(true);
    let folderId = null;
    try {
      status.textContent = 'PREPARING';
      const begin = await jsonResponse(await fetch('/api/ingest/folders/begin', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({name: rootName, expected_files: queue.length})
      }));
      folderId = begin.folder_id;
      if (!folderId) throw new Error('folder upload did not return a session id');

      for (let i = 0; i < queue.length; i++) {
        const file = queue[i];
        const relativePath = file.webkitRelativePath || file.name;
        status.textContent = `UPLOADING ${i + 1}/${queue.length}`;
        const url = `/api/ingest/upload?folder_id=${encodeURIComponent(folderId)}&relative_path=${encodeURIComponent(relativePath)}&filename=${encodeURIComponent(file.name)}`;
        await jsonResponse(await fetch(url, {
          method: 'POST',
          headers: {'Content-Type':'application/octet-stream'},
          body: file
        }));
      }

      status.textContent = 'FINALIZING';
      const final = await jsonResponse(await fetch(`/api/ingest/folders/${encodeURIComponent(folderId)}/finalize`, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: '{}'
      }));
      status.textContent = final.deduplicated ? 'ALREADY INGESTED' : 'STAGED';
      status.className = 'good';
      el.title = final.job?.id || '';
      document.getElementById('refresh')?.click();
    } catch (error) {
      status.textContent = 'FAILED';
      status.className = 'bad';
      const detail = document.createElement('small');
      detail.textContent = error.message + (folderId ? ` · folder session ${folderId}` : '');
      el.appendChild(detail);
    } finally {
      setBusy(false);
      if (folderInput) folderInput.value = '';
    }
  }

  pick.addEventListener('click', () => input.click());
  input.addEventListener('change', () => uploadFiles(input.files));
  if (folderPick && folderInput) {
    folderPick.addEventListener('click', event => { event.stopPropagation(); folderInput.click(); });
    folderInput.addEventListener('change', () => uploadFolder(folderInput.files));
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
