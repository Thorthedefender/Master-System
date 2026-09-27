(() => {
  const zone = document.getElementById('upload-zone');
  const input = document.getElementById('upload-input');
  const pick = document.getElementById('upload-pick');
  const folderPick = document.getElementById('upload-folder-pick');
  const folderInput = document.getElementById('upload-folder-input');
  const list = document.getElementById('upload-list');
  const projectInput = document.getElementById('upload-project');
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

  function inferredProject(file, relativePath='') {
    const explicit = String(projectInput?.value || '').trim();
    if (explicit) return explicit;
    const path = String(relativePath || file?.webkitRelativePath || file?.name || '').trim();
    const parts = path.split('/').filter(Boolean);
    if (parts.length > 1) return parts[0];
    const name = String(file?.name || parts[0] || 'Browser Upload');
    return name.replace(/\.[^.]+$/, '').trim() || 'Browser Upload';
  }

  function currentProject(fallback='') {
    return String(projectInput?.value || fallback || '').trim();
  }

  function sendUpload(file, relativePath, state, batchId = '') {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      let url = `/api/ingest/upload?filename=${encodeURIComponent(file.name)}&relative_path=${encodeURIComponent(relativePath)}`;
      if (batchId) url += `&batch_id=${encodeURIComponent(batchId)}`;
      const sourceProject = inferredProject(file, relativePath);
      if (sourceProject) url += `&source_project=${encodeURIComponent(sourceProject)}`;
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
        'Network path closed during upload. MSC streams large ingest uploads end to end; verify the current server revision and retry.'
      )));
      xhr.addEventListener('abort', () => reject(new Error('Upload aborted.')));
      xhr.send(file);
    });
  }

  async function jsonPost(path, body = {}) {
    const response = await fetch(path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body),
    });
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `HTTP ${response.status}`);
    return payload;
  }

  async function startFolderBatch(files) {
    const queue = Array.from(files || []).filter(file => file && file.size > 0);
    const firstPath = queue[0]?.webkitRelativePath || queue[0]?.name || 'folder';
    const rootName = firstPath.split('/').filter(Boolean)[0] || 'folder';
    return jsonPost('/api/ingest/folder-batches/start', {
      root_name: rootName,
      expected_files: queue.length,
      expected_bytes: queue.reduce((total, file) => total + Number(file.size || 0), 0),
      source_project: currentProject(rootName) || rootName,
    });
  }

  async function finalizeFolderBatch(batchId) {
    return jsonPost(`/api/ingest/folder-batches/${encodeURIComponent(batchId)}/finalize`);
  }

  async function abortFolderBatch(batchId) {
    try {
      await jsonPost(`/api/ingest/folder-batches/${encodeURIComponent(batchId)}/abort`);
    } catch (_) {}
  }
  async function uploadOne(file, batchId = '') {
    const el = row(file);
    if (batchId) el.dataset.batchId = batchId;
    const state = el.querySelector('b');
    state.textContent = 'UPLOADING 0%';
    state.className = 'warn';
    try {
      const relativePath = file.webkitRelativePath || file.name;
      const payload = await sendUpload(file, relativePath, state, batchId);
      state.textContent = batchId ? 'RECEIVED' : (payload.deduplicated ? 'ALREADY INGESTED' : 'STAGED');
      state.className = 'good';
      el.title = payload.job?.id || batchId || '';
      return {ok: true, el, state, payload};
    } catch (error) {
      state.textContent = 'FAILED';
      state.className = 'bad';
      const detail = document.createElement('small');
      detail.textContent = error.message;
      el.appendChild(detail);
      return {ok: false, el, state, error};
    }
  }

  async function uploadFiles(files, {folder = false} = {}) {
    if (busy) return;
    const queue = Array.from(files || []).filter(file => file && file.size > 0);
    if (!queue.length) return;
    busy = true;
    zone.dataset.busy = 'true';
    pick.disabled = true;
    if (folderPick) folderPick.disabled = true;
    let changed = false;
    let batchId = '';
    const uploaded = [];
    try {
      if (folder) {
        const batch = await startFolderBatch(queue);
        batchId = batch.batch_id || '';
        if (!batchId) throw new Error('MSC did not return a folder batch id.');
      }

      for (const file of queue) {
        const result = await uploadOne(file, batchId);
        uploaded.push(result);
        if (!result.ok) {
          if (batchId) await abortFolderBatch(batchId);
          batchId = '';
          return;
        }
        if (!folder) changed = true;
      }

      if (folder && batchId) {
        const payload = await finalizeFolderBatch(batchId);
        uploaded.forEach(item => {
          item.state.textContent = payload.deduplicated ? 'ALREADY INGESTED' : 'STAGED';
          item.state.className = 'good';
          item.el.title = payload.job?.id || '';
        });
        changed = true;
        batchId = '';
      }
    } catch (error) {
      if (batchId) await abortFolderBatch(batchId);
      const detail = document.createElement('div');
      detail.className = 'upload-row';
      detail.innerHTML = `<div><strong>Folder ingest failed</strong><span>${esc(error.message)}</span></div><b class="bad">FAILED</b>`;
      list.prepend(detail);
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
    folderInput.addEventListener('change', () => uploadFiles(folderInput.files, {folder: true}));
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
