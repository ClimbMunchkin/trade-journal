(function () {
  'use strict';

  // ---------- Данные с сервера ----------
  const APP_DATA = JSON.parse(document.getElementById('app-data').textContent);
  const ALL_TAGS = APP_DATA.tags || [];
  const URLS = APP_DATA.urls || {};

  // ---------- Элементы ----------
  const modal       = document.getElementById('addModal');
  const form        = document.getElementById('addForm');
  const errEl       = document.getElementById('modalError');
  const titleEl     = document.getElementById('addModalTitle');
  const submitBtn   = document.getElementById('submitBtn');

  const fileInput   = document.getElementById('screenshotFile');
  const preview     = document.getElementById('screenshotPreview');
  const previewImg  = document.getElementById('screenshotImg');
  const removeBtn   = document.getElementById('screenshotRemove');
  const removeFlag  = document.getElementById('removeScreenshotFlag');
  const dropZone    = document.getElementById('screenshotDrop');

  const lightbox    = document.getElementById('lightbox');
  const lightboxImg = document.getElementById('lightboxImg');

  const tagsModal   = document.getElementById('tagsModal');
  const tagForm     = document.getElementById('tagForm');
  const tagFormTitle = document.getElementById('tagFormTitle');
  const tagNameInput = document.getElementById('tagNameInput');
  const tagCategoryInput = document.getElementById('tagCategoryInput');
  const tagDescInput = document.getElementById('tagDescInput');
  const tagSubmitBtn = document.getElementById('tagSubmitBtn');
  const tagCancelEditBtn = document.getElementById('tagCancelEditBtn');

  const tagMultiselect = document.getElementById('tagMultiselect');
  const tagChips       = document.getElementById('tagChips');
  const tagSearch      = document.getElementById('tagSearch');
  const tagDropdown    = document.getElementById('tagDropdown');
  const tagHiddenInputs = document.getElementById('tagHiddenInputs');

  let selectedTagIds = new Set();
  let previewObjectUrl = null;

  // ---------- Утилиты ----------
  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // ---------- Тема ----------
  function toggleTheme() {
    const html = document.documentElement;
    const isDark = html.getAttribute('data-theme') === 'dark';
    const next = isDark ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) {}
    updateThemeIcon();
    updateChartTheme();
  }

  function updateThemeIcon() {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const icon = document.getElementById('themeIcon');
    if (icon) icon.textContent = isDark ? '☀️' : '🌙';
  }

  function updateChartTheme() {
    if (!window.equityChart) return;
    const cs = getComputedStyle(document.documentElement);
    const border = cs.getPropertyValue('--chart-border').trim();
    const bg     = cs.getPropertyValue('--chart-bg').trim();
    const tick   = cs.getPropertyValue('--chart-tick').trim();
    const grid   = cs.getPropertyValue('--chart-grid').trim();

    const ds = window.equityChart.data.datasets[0];
    ds.borderColor = border;
    ds.backgroundColor = bg;
    ds.pointBackgroundColor = border;

    window.equityChart.options.scales.y.ticks.color = tick;
    window.equityChart.options.scales.y.grid.color  = grid;
    window.equityChart.options.scales.x.ticks.color = tick;
    window.equityChart.options.scales.x.grid.color  = grid;

    window.equityChart.update();
  }

  // ---------- Мультиселект тэгов ----------
  function renderChips() {
    Array.from(tagChips.children).forEach(el => {
      if (el !== tagSearch) el.remove();
    });

    selectedTagIds.forEach(id => {
      const tag = ALL_TAGS.find(t => String(t.id) === id);
      if (!tag) return;

      const chip = document.createElement('span');
      chip.className = 'tag-chip';
      chip.innerHTML =
        `<span>${escapeHtml(tag.name)}</span>` +
        `<span class="tag-chip-remove" title="Убрать">×</span>`;

      chip.querySelector('.tag-chip-remove').addEventListener('click', (e) => {
        e.stopPropagation();
        removeTag(id);
      });

      tagChips.insertBefore(chip, tagSearch);
    });

    tagHiddenInputs.innerHTML = '';
    selectedTagIds.forEach(id => {
      const inp = document.createElement('input');
      inp.type = 'hidden';
      inp.name = 'tag_ids';
      inp.value = id;
      tagHiddenInputs.appendChild(inp);
    });

    tagSearch.placeholder = selectedTagIds.size === 0 ? 'Выберите тэги...' : '';
  }

  function renderDropdown(filterText) {
    const q = (filterText || '').trim().toLowerCase();

    const list = ALL_TAGS.filter(t => {
      if (!q) return true;
      return t.name.toLowerCase().includes(q) ||
             (t.category || '').toLowerCase().includes(q) ||
             (t.description || '').toLowerCase().includes(q);
    });

    tagDropdown.innerHTML = '';

    if (!list.length) {
      const empty = document.createElement('div');
      empty.className = 'tag-option-empty';
      empty.textContent = 'Ничего не найдено';
      tagDropdown.appendChild(empty);
      return;
    }

    list.forEach(t => {
      const id = String(t.id);
      const isSelected = selectedTagIds.has(id);

      const opt = document.createElement('div');
      opt.className = 'tag-option' + (isSelected ? ' selected' : '');
      opt.title = t.category + (t.description ? ' — ' + t.description : '');
      opt.innerHTML =
        `<span>${escapeHtml(t.name)}</span>` +
        `<span class="tag-option-check">✓</span>`;

      opt.addEventListener('click', () => toggleTag(id));
      tagDropdown.appendChild(opt);
    });
  }

  function openDropdown() {
    tagDropdown.classList.add('open');
  }

  function closeDropdown() {
    tagDropdown.classList.remove('open');
  }

  function toggleTag(id) {
    if (selectedTagIds.has(id)) {
      selectedTagIds.delete(id);
    } else {
      selectedTagIds.add(id);
    }
    renderChips();
    renderDropdown(tagSearch.value);
  }

  function removeTag(id) {
    selectedTagIds.delete(id);
    renderChips();
    if (tagDropdown.classList.contains('open')) {
      renderDropdown(tagSearch.value);
    }
  }

  function setSelectedTagIds(ids) {
    selectedTagIds = new Set((ids || []).map(String));
    renderChips();
    tagSearch.value = '';
    if (tagDropdown.classList.contains('open')) {
      renderDropdown('');
    }
  }

  // ---------- Модалка сделки ----------
  function openModal(trade) {
    errEl.textContent = '';
    clearPreview();
    closeDropdown();
    tagSearch.value = '';

    if (trade) {
      titleEl.textContent   = `✏️ Редактировать сделку #${trade.id}`;
      submitBtn.textContent = 'Сохранить';
      form.action = URLS.editBase + trade.id;

      form.elements.symbol.value      = trade.symbol;
      form.elements.direction.value   = trade.direction;
      form.elements.entry_price.value = trade.entry_price;
      form.elements.exit_price.value  = trade.exit_price;
      form.elements.quantity.value    = trade.quantity;
      form.elements.fees.value        = trade.fees;
      form.elements.entry_date.value  = trade.entry_date;
      form.elements.exit_date.value   = trade.exit_date;
      form.elements.notes.value       = trade.notes;

      if (trade.screenshot) {
        previewImg.src = URLS.screenshotBase + trade.id +
                         '?v=' + (trade.screenshot_ver || Date.now());
        preview.style.display = 'block';
      }

      setSelectedTagIds(
        trade.tag_ids ? String(trade.tag_ids).split(',').filter(Boolean) : []
      );
    } else {
      titleEl.textContent   = '➕ Добавить сделку';
      submitBtn.textContent = 'Добавить';
      form.action = URLS.add;
      form.reset();
      setSelectedTagIds([]);
    }

    modal.classList.add('open');
    setTimeout(() => form.elements.symbol.focus(), 60);
  }

  function openEditModal(btn) {
    const row = btn.closest('tr');
    openModal({
      id:             row.dataset.id,
      symbol:         row.dataset.symbol,
      direction:      row.dataset.direction,
      entry_price:    row.dataset.entryPrice,
      exit_price:     row.dataset.exitPrice,
      quantity:       row.dataset.quantity,
      fees:           row.dataset.fees,
      entry_date:     row.dataset.entryDate,
      exit_date:      row.dataset.exitDate,
      notes:          row.dataset.notes,
      screenshot:     row.dataset.screenshot,
      screenshot_ver: row.dataset.screenshotVer,
      tag_ids:        row.dataset.tagIds,
    });
  }

  function closeModal() {
    modal.classList.remove('open');
    clearPreview();
    closeDropdown();
  }

  // ---------- Скриншот ----------
  function clearPreview() {
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
    preview.style.display = 'none';
    previewImg.removeAttribute('src');
    fileInput.value = '';
    removeFlag.value = '0';
  }

  function showFilePreview(file) {
    if (!file || !file.type.startsWith('image/')) return;
    if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
    previewObjectUrl = URL.createObjectURL(file);
    previewImg.src = previewObjectUrl;
    preview.style.display = 'block';
    removeFlag.value = '0';
  }

  // ---------- Управление тэгами ----------
  function openTagsModal() {
    tagsModal.classList.add('open');
  }

  function closeTagsModal() {
    tagsModal.classList.remove('open');
    resetTagForm();
    try {
      const url = new URL(window.location.href);
      if (url.searchParams.has('manage_tags')) {
        url.searchParams.delete('manage_tags');
        history.replaceState(null, '', url.toString());
      }
    } catch (e) {}
  }

  function resetTagForm() {
    tagForm.action = URLS.tagAdd;
    tagFormTitle.textContent = '➕ Новый тэг';
    tagSubmitBtn.textContent = 'Добавить тэг';
    tagCancelEditBtn.style.display = 'none';
    tagForm.reset();
  }

  function editTag(btn) {
    const id = btn.dataset.tagId;
    tagForm.action = URLS.tagEditBase + id;
    tagFormTitle.textContent = `✏️ Редактировать тэг #${id}`;
    tagSubmitBtn.textContent = 'Сохранить';
    tagCancelEditBtn.style.display = 'inline-block';

    tagNameInput.value = btn.dataset.tagName;
    tagCategoryInput.value = btn.dataset.tagCategory;
    tagDescInput.value = btn.dataset.tagDesc;
    tagNameInput.focus();
  }

  // ---------- Лайтбокс ----------
  function openLightbox(url) {
    lightboxImg.src = url;
    lightbox.classList.add('open');
  }

  function closeLightbox() {
    lightbox.classList.remove('open');
    lightboxImg.removeAttribute('src');
  }

  // ---------- График ----------
  function initChart() {
    const canvas = document.getElementById('equityChart');
    if (!canvas) return;

    const equity = APP_DATA.equity || [];
    const cs = getComputedStyle(document.documentElement);
    const border = cs.getPropertyValue('--chart-border').trim();
    const bg     = cs.getPropertyValue('--chart-bg').trim();
    const tick   = cs.getPropertyValue('--chart-tick').trim();
    const grid   = cs.getPropertyValue('--chart-grid').trim();

    window.equityChart = new Chart(canvas, {
      type: 'line',
      data: {
        labels: equity.map((_, i) => i),
        datasets: [{
          label: 'Кумулятивный P&L',
          data: equity,
          borderColor: border,
          backgroundColor: bg,
          fill: true,
          tension: 0.2,
          pointRadius: 3,
          pointBackgroundColor: border,
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { color: tick },
            grid:  { color: grid },
          },
          x: {
            ticks: { color: tick },
            grid:  { color: grid },
          },
        }
      }
    });
  }

  // ---------- Слушатели ----------
  tagChips.addEventListener('click', (e) => {
    if (e.target.closest('.tag-chip-remove')) return;
    tagSearch.focus();
  });

  tagSearch.addEventListener('focus', () => {
    renderDropdown(tagSearch.value);
    openDropdown();
  });

  tagSearch.addEventListener('input', () => {
    renderDropdown(tagSearch.value);
    openDropdown();
  });

  tagSearch.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const q = tagSearch.value.trim().toLowerCase();
      const first = ALL_TAGS.find(t => {
        const id = String(t.id);
        if (selectedTagIds.has(id)) return false;
        if (!q) return true;
        return t.name.toLowerCase().includes(q) ||
               (t.category || '').toLowerCase().includes(q) ||
               (t.description || '').toLowerCase().includes(q);
      });
      if (first) {
        toggleTag(String(first.id));
        tagSearch.value = '';
        renderDropdown('');
      }
    } else if (e.key === 'Backspace' && tagSearch.value === '' && selectedTagIds.size > 0) {
      const ids = Array.from(selectedTagIds);
      removeTag(ids[ids.length - 1]);
    }
  });

  document.addEventListener('click', (e) => {
    if (!tagMultiselect.contains(e.target)) {
      closeDropdown();
    }
  });

  fileInput.addEventListener('change', () => {
    const file = fileInput.files[0];
    if (file) showFilePreview(file);
  });

  removeBtn.addEventListener('click', () => {
    fileInput.value = '';
    clearPreview();
    removeFlag.value = '1';
  });

  document.addEventListener('paste', (e) => {
    if (!modal.classList.contains('open')) return;
    const items = e.clipboardData?.items || [];
    for (const item of items) {
      if (item.type.startsWith('image/')) {
        const file = item.getAsFile();
        if (!file) continue;
        try {
          const dt = new DataTransfer();
          dt.items.add(file);
          fileInput.files = dt.files;
          showFilePreview(file);
          e.preventDefault();
        } catch (err) {
          console.error('paste:', err);
        }
        break;
      }
    }
  });

  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.style.borderColor = 'var(--green)';
  });
  dropZone.addEventListener('dragleave', () => {
    dropZone.style.borderColor = '';
  });
  dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.style.borderColor = '';
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      showFilePreview(file);
    } catch (err) {
      console.error('drop:', err);
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (lightbox.classList.contains('open')) {
        closeLightbox();
      } else if (tagDropdown.classList.contains('open')) {
        closeDropdown();
        tagSearch.blur();
      } else if (tagsModal.classList.contains('open')) {
        closeTagsModal();
      } else if (modal.classList.contains('open')) {
        closeModal();
      }
    }
  });

  modal.addEventListener('click', (e) => {
    if (e.target === modal) closeModal();
  });
  tagsModal.addEventListener('click', (e) => {
    if (e.target === tagsModal) closeTagsModal();
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    errEl.textContent = '';
    submitBtn.disabled = true;

    try {
      const resp = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
      });
      const data = await resp.json();

      if (data.ok) {
        location.reload();
      } else {
        errEl.textContent = '❌ ' + (data.error || 'Не удалось сохранить');
      }
    } catch (err) {
      errEl.textContent = '❌ Сетевая ошибка: ' + err.message;
    } finally {
      submitBtn.disabled = false;
    }
  });

  // ---------- Экспорт для inline-обработчиков ----------
  window.toggleTheme      = toggleTheme;
  window.openModal        = openModal;
  window.closeModal       = closeModal;
  window.openEditModal    = openEditModal;
  window.openLightbox     = openLightbox;
  window.closeLightbox    = closeLightbox;
  window.editTag          = editTag;
  window.resetTagForm     = resetTagForm;
  window.closeTagsModal   = closeTagsModal;

  // ---------- Инициализация ----------
  updateThemeIcon();
  renderChips();
  initChart();

  if (APP_DATA.manageTags) {
    openTagsModal();
  }
})();