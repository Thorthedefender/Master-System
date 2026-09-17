(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  function textRows(rootId) {
    const root = $(rootId);
    if (!root) return [];
    return Array.from(root.querySelectorAll('.item strong'))
      .map(x => x.textContent.trim())
      .filter(Boolean)
      .slice(0,4);
  }

  function draw() {
    const title = $('node-title')?.textContent?.trim() || 'Node';
    const state = $('node-status')?.textContent?.trim() || 'UNKNOWN';
    const inputs = textRows('inputs');
    const outputs = textRows('outputs');
    const childRoot = $('children');
    const children = childRoot ? Array.from(childRoot.querySelectorAll('a.child')).slice(0,10) : [];

    if ($('lineage-title')) $('lineage-title').textContent = title;
    if ($('lineage-state')) $('lineage-state').textContent = state;
    if ($('lineage-inputs')) $('lineage-inputs').innerHTML = (inputs.length ? inputs : ['No live inputs'])
      .map(x => `<div class="lineage-chip in">${esc(x)}</div>`).join('');
    if ($('lineage-outputs')) $('lineage-outputs').innerHTML = (outputs.length ? outputs : ['No live outputs'])
      .map(x => `<div class="lineage-chip out">${esc(x)}</div>`).join('');
    if ($('lineage-neighbors')) {
      $('lineage-neighbors').innerHTML = children.length
        ? children.map(link => `<a href="${esc(link.getAttribute('href') || '#')}">${esc(link.querySelector('strong')?.textContent || 'Related node')} →</a>`).join('')
        : '<span class="micro">No child/neighbor nodes published for this layer.</span>';
    }
  }

  const targets = ['node-title','node-status','inputs','outputs','children']
    .map($)
    .filter(Boolean);
  const observer = new MutationObserver(draw);
  for (const target of targets) observer.observe(target,{subtree:true,childList:true,characterData:true,attributes:true});
  draw();
})();
