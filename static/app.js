const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

const avatarEditor = document.querySelector('[data-avatar-editor]');
if (avatarEditor) {
    const input = avatarEditor.elements.avatar_photo;
    const preview = avatarEditor.querySelector('.custom-preview');
    const status = avatarEditor.querySelector('[data-avatar-status]');
    const original = preview.src;
    let url = null;
    input.addEventListener('change', () => {
        if (url) URL.revokeObjectURL(url);
        url = null;
        preview.src = original;
        const file = input.files[0];
        status.textContent = '';
        if (!file) return;
        if (file.size > 8 * 1024 * 1024) {
            input.value = '';
            status.textContent = '头像图片最多 8 MB。';
            return;
        }
        avatarEditor.querySelector('[name=avatar][value=custom]').checked = true;
        url = URL.createObjectURL(file);
        preview.src = url;
        status.textContent = '已选照片，保存后生效。';
    });
}

const landingStrip = document.querySelector('[data-landing-strip]');
if (landingStrip) {
    const controls = document.querySelector('.landing-strip-controls');
    const dots = Array.from(controls.querySelectorAll('.strip-dot'));
    const motion = controls.querySelector('.strip-motion');
    let paused = false;
    let visible = false;
    let resumeAfter = 0;
    const pictures = Array.from(landingStrip.querySelectorAll('.strip-photo'));
    if (pictures.length > 1) landingStrip.classList.add('has-fan');

    function scrollLimit() {
        return landingStrip.scrollWidth - landingStrip.clientWidth;
    }

    function pictureOffset(picture) {
        return picture.offsetLeft + picture.offsetWidth / 2 - landingStrip.clientWidth / 2;
    }

    function updateControls() {
        const limit = scrollLimit();
        controls.hidden = limit <= 1;
        landingStrip.classList.toggle('strip-fits', limit <= 1);
        motion.hidden = reducedMotion.matches;
        const center = landingStrip.scrollLeft + landingStrip.clientWidth / 2;
        for (const picture of pictures) {
            const distance = (picture.offsetLeft + picture.offsetWidth / 2 - center) / picture.offsetWidth;
            const depth = Math.min(1, Math.abs(distance) / 1.45);
            picture.style.setProperty('--fan-scale', 1.12 - depth * .31);
            picture.style.setProperty('--fan-tilt', Math.max(-10, Math.min(10, distance * 8)) + 'deg');
            picture.style.setProperty('--fan-drop', depth * 21 + 'px');
            picture.style.setProperty('--fan-blur', depth * .82 + 'px');
            picture.style.setProperty('--fan-opacity', 1 - depth * .15);
            picture.style.setProperty('--fan-layer', Math.round((1 - depth) * 9));
        }
        const position = limit > 1 ? Math.min(2, Math.round(landingStrip.scrollLeft / limit * 2)) : 0;
        dots.forEach((dot, index) => {
            if (index === position) dot.setAttribute('aria-current', 'true');
            else dot.removeAttribute('aria-current');
        });
    }

    function holdAfterInteraction() {
        resumeAfter = performance.now() + 5000;
    }

    function scrollToPosition(left) {
        landingStrip.scrollTo({left, behavior: reducedMotion.matches ? 'instant' : 'smooth'});
    }

    dots.forEach((dot, index) => {
        dot.addEventListener('click', () => {
            holdAfterInteraction();
            scrollToPosition(scrollLimit() * index / (dots.length - 1));
        });
    });
    motion.addEventListener('click', () => {
        paused = !paused;
        motion.setAttribute('aria-label', paused ? '继续自动滚动' : '暂停自动滚动');
        motion.firstElementChild.textContent = paused ? '▶' : 'Ⅱ';
    });
    landingStrip.addEventListener('pointerdown', holdAfterInteraction, {passive: true});
    landingStrip.addEventListener('pointerup', holdAfterInteraction, {passive: true});
    landingStrip.addEventListener('wheel', holdAfterInteraction, {passive: true});
    landingStrip.addEventListener('scroll', updateControls, {passive: true});
    reducedMotion.addEventListener('change', updateControls);
    new ResizeObserver(updateControls).observe(landingStrip);
    new IntersectionObserver(([entry]) => {
        visible = entry.intersectionRatio >= .3;
    }, {threshold: .3}).observe(landingStrip);
    if (!reducedMotion.matches && pictures.length > 2 && scrollLimit() > 0) {
        landingStrip.scrollLeft = pictureOffset(pictures[1]);
    }
    updateControls();

    window.setInterval(() => {
        if (paused || reducedMotion.matches || document.hidden || !visible || performance.now() < resumeAfter ||
            landingStrip.matches(':hover, :focus-within')) return;
        const limit = scrollLimit();
        if (limit <= 1) return;
        const next = pictures.find(picture => pictureOffset(picture) > landingStrip.scrollLeft + 6);
        scrollToPosition(landingStrip.scrollLeft >= limit - 2 ? 0 : Math.min(limit, next ? pictureOffset(next) : limit));
    }, 3500);
}

document.addEventListener('submit', event => {
    const form = event.target;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
        event.preventDefault();
        return;
    }
    if (event.defaultPrevented || !form.matches('[data-editor]')) return;
    const button = form.querySelector('[data-save-button]');
    const label = button.querySelector('[data-save-label]');
    button.dataset.idleLabel = label.textContent;
    label.textContent = '正在保存…';
    button.disabled = true;
});

const campusMenu = document.querySelector('[data-campus-menu]');
if (campusMenu) {
    campusMenu.addEventListener('click', event => {
        const option = event.target.closest('[data-campus-value]');
        if (!option || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
        event.preventDefault();
        const form = campusMenu.closest('form');
        form.elements.campus.value = option.dataset.campusValue;
        form.requestSubmit();
    });
    document.addEventListener('pointerdown', event => {
        if (!campusMenu.contains(event.target)) campusMenu.open = false;
    });
    campusMenu.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            campusMenu.open = false;
            campusMenu.querySelector('summary').focus();
        }
    });
}

const selectedCategory = document.querySelector('.atlas-categories [aria-current]');
if (selectedCategory) {
    const categories = selectedCategory.parentElement;
    const active = selectedCategory.getBoundingClientRect();
    const strip = categories.getBoundingClientRect();
    if (active.right > strip.right || active.left < strip.left) {
        categories.scrollLeft += active.left - strip.left - (strip.width - active.width) / 2;
    }
}

document.querySelectorAll('[data-auto-submit]').forEach(form => {
    form.addEventListener('change', event => {
        if (event.target.matches('input[type="month"], [data-submit-change]')) form.requestSubmit();
    });
});

const locationEntry = document.querySelector('[data-location-entry]');
if (locationEntry) {
    const button = locationEntry.querySelector('[data-locate]');
    const clear = locationEntry.querySelector('[data-clear-location]');
    const status = locationEntry.querySelector('[data-location-status]');
    const latitude = locationEntry.querySelector('[name=latitude]');
    const longitude = locationEntry.querySelector('[name=longitude]');
    const nameField = locationEntry.querySelector('[name=location]');
    const defaultPlaceholder = nameField.placeholder === '当前位置' ? '添加地点' : nameField.placeholder;
    const toggle = locationEntry.querySelector('[data-location-toggle]');
    const options = locationEntry.querySelector('.journal-location-options');

    toggle.addEventListener('click', () => {
        options.hidden = !options.hidden;
        toggle.setAttribute('aria-expanded', String(!options.hidden));
    });

    button.addEventListener('click', () => {
        if (!navigator.geolocation || !window.isSecureContext) {
            status.textContent = '当前浏览器无法获取定位，可以直接填写地点名称。';
            return;
        }
        button.disabled = true;
        status.textContent = '正在获取当前位置…';
        navigator.geolocation.getCurrentPosition(({coords}) => {
            latitude.value = coords.latitude.toFixed(6);
            longitude.value = coords.longitude.toFixed(6);
            status.textContent = '已附上当前位置，保存后仅自己可见。';
            nameField.placeholder = '当前位置';
            clear.hidden = false;
            button.disabled = false;
        }, error => {
            status.textContent = error.code === 1 ?
                '未获得定位权限，可以直接填写地点名称。' : '暂时无法定位，可以重试或填写地点名称。';
            button.disabled = false;
        }, {timeout: 12000, maximumAge: 30000});
    });

    clear.addEventListener('click', () => {
        latitude.value = '';
        longitude.value = '';
        status.textContent = '已移除定位。';
        nameField.placeholder = defaultPlaceholder;
        clear.hidden = true;
        button.focus();
    });
}

const communityWall = document.querySelector('.community-wall');
if (communityWall && window.ResizeObserver) {
    const narrow = matchMedia('(max-width:620px)');
    const prints = Array.from(communityWall.querySelectorAll('.community-print'));
    function layOut() {
        communityWall.classList.toggle('community-masonry', narrow.matches);
        for (const print of prints) {
            if (narrow.matches) print.style.gridRowEnd = 'span ' + Math.ceil(print.offsetHeight + 10);
            else print.style.removeProperty('grid-row-end');
        }
    }
    const observer = new ResizeObserver(entries => {
        for (const {target} of entries) {
            if (narrow.matches) target.style.gridRowEnd = 'span ' + Math.ceil(target.offsetHeight + 10);
        }
    });
    prints.forEach(print => observer.observe(print));
    narrow.addEventListener('change', layOut);
    layOut();
}

const editor = document.querySelector('[data-editor]');
const coverPage = document.querySelector('[data-journal-cover]');
if (editor && coverPage) {
    const heading = document.querySelector('[data-journal-heading]');
    let alreadyOpened = false;
    try { alreadyOpened = sessionStorage.getItem('nju-journal-open') === '1'; }
    catch { /* Continue without session persistence. */ }
    if (!alreadyOpened) {
        coverPage.hidden = false;
        heading.hidden = true;
        editor.hidden = true;
        coverPage.querySelector('[data-open-journal]').addEventListener('click', () => {
            try { sessionStorage.setItem('nju-journal-open','1'); }
            catch { /* Opening the notebook does not depend on storage. */ }
            coverPage.hidden = true;
            heading.hidden = false;
            editor.hidden = false;
            heading.focus({preventScroll: true});
            if (!reducedMotion.matches) editor.animate([{opacity:.35, transform:'translateY(8px)'},{opacity:1, transform:'none'}],
                {duration:420, easing:'cubic-bezier(.22,1,.36,1)'});
        });
    }
}
if (editor) {
    const feedback = editor.querySelector('[data-save-error]');
    const clearFeedback = () => { feedback.hidden = true; };
    editor.addEventListener('input', clearFeedback);
    editor.addEventListener('change', clearFeedback);
    const input = editor.elements.photos;
    const cover = editor.elements.cover_index;
    const previews = editor.querySelector('[data-previews]');
    const status = editor.querySelector('[data-upload-status]');
    let urls = [];
    let files = [];

    function syncFiles(list) {
        const chosen = new DataTransfer();
        list.forEach(file => chosen.items.add(file));
        input.files = chosen.files;
    }

    input.addEventListener('change', () => {
        const selected = Array.from(input.files);
        const previousCover = Number(cover.value);
        const identity = file => [file.name, file.size, file.lastModified].join(':');
        const chosen = window.DataTransfer ? Array.from(new Map([...files, ...selected].map(file => [identity(file), file])).values()) : selected;
        let message = '';
        if (chosen.length > 6) message = '一次最多上传 6 张照片。';
        else if (chosen.some(file => file.size > 8 * 1024 * 1024)) message = '每张照片须在 8 MB 以内。';
        if (message) {
            if (window.DataTransfer) syncFiles(files);
            input.setCustomValidity(files.length ? '' : message);
            status.textContent = message;
            return;
        }
        files = chosen;
        if (window.DataTransfer) syncFiles(files);
        urls.forEach(url => URL.revokeObjectURL(url));
        urls = [];
        previews.replaceChildren();
        editor.classList.toggle('has-uploaded-photos', files.length > 0);
        previews.parentElement.style.setProperty('--photo-extra', Math.max(0, files.length - 3) * 30 + 'px');
        input.setCustomValidity('');
        status.textContent = '';
        files.forEach((file, index) => {
            const url = URL.createObjectURL(file);
            urls.push(url);
            const item = document.createElement('figure');
            item.className = 'upload-preview';
            const img = document.createElement('img');
            img.src = url;
            img.alt = '照片 ' + (index + 1);
            const button = document.createElement('button');
            button.className = 'text';
            button.type = 'button';
            button.dataset.coverIndex = index;
            item.append(img, button);
            previews.append(item);
        });
        markCover(window.DataTransfer && previousCover < files.length ? previousCover : 0);
    });

    function markCover(index) {
        cover.value = index;
        let level = 0;
        previews.querySelectorAll('[data-cover-index]').forEach(button => {
            const active = Number(button.dataset.coverIndex) === index;
            button.setAttribute('aria-pressed', active);
            button.textContent = active ? '✓ 封面照片' : '设为封面';
            button.setAttribute('aria-label', active ? '当前封面' : '将照片 ' + (Number(button.dataset.coverIndex) + 1) + ' 设为封面');
            button.parentElement.style.setProperty('--stack-level', active ? 0 : level++);
        });
    }

    previews.addEventListener('click', event => {
        const button = event.target.closest('[data-cover-index]');
        if (button) markCover(Number(button.dataset.coverIndex));
    });
}

const journalAccount = document.body.dataset.journalAccount;
if (journalAccount) {
    const draftKey = 'nju-text-draft-' + journalAccount;
    if (document.querySelector('[data-journal-saved]')) {
        try { sessionStorage.removeItem(draftKey); }
        catch { /* Drafts remain optional. */ }
    }
    if (editor?.hasAttribute('data-journal-draft')) {
        const label = editor.querySelector('[data-draft-indicator]');
        const fields = ['title','body','happened','location','place','tags','mood'];
        let waiting = 0;
        try {
            const saved = JSON.parse(sessionStorage.getItem(draftKey));
            if (saved) {
                fields.forEach(name => {
                    if (typeof saved[name] === 'string') editor.elements[name].value = saved[name];
                });
                label.textContent = '文字草稿已保存';
            }
        } catch { /* A restricted browser can still use the journal. */ }

        function rememberDraft() {
            waiting = 0;
            const draft = Object.fromEntries(fields.map(name => [name, editor.elements[name].value]));
            try {
                if (fields.some(name => name !== 'happened' && draft[name].trim()) ||
                    draft.happened !== editor.elements.happened.dataset.today) {
                    sessionStorage.setItem(draftKey, JSON.stringify(draft));
                    label.textContent = '文字草稿已保存';
                } else {
                    sessionStorage.removeItem(draftKey);
                    label.textContent = '手账草稿';
                }
            } catch { label.textContent = '手账草稿'; }
        }

        function queueDraft() {
            window.clearTimeout(waiting);
            waiting = window.setTimeout(rememberDraft, 370);
        }
        editor.addEventListener('input', queueDraft);
        editor.addEventListener('change', queueDraft);
        window.addEventListener('pagehide', () => {
            if (!waiting) return;
            window.clearTimeout(waiting);
            rememberDraft();
        });
    }
}
const journalDate = editor?.elements.happened;
if (journalDate) {
    const readout = editor.querySelector('.journal-date-text');
    function writeDate() {
        const [year, month, day] = journalDate.value.split('-');
        readout.textContent = year ?
            year + '年' + Number(month) + '月' + Number(day) + '日' +
            (journalDate.value === journalDate.dataset.today ? '（今天）' : '') : '添加日期';
    }
    writeDate();
    readout.closest('label').classList.add('date-enhanced');
    journalDate.addEventListener('input', writeDate);
}

const journalTags = editor?.querySelector('[data-journal-tags]');
if (journalTags) {
    const storage = editor.elements.tags;
    const field = journalTags.querySelector('.journal-tag-field');
    const items = journalTags.querySelector('[data-tag-items]');
    const add = journalTags.querySelector('[data-add-tag]');
    const input = document.createElement('input');
    input.setAttribute('aria-label','填写标签');
    input.placeholder = '添加标签';
    input.maxLength = 40;
    input.hidden = true;
    let tags = storage.value.split(/[,，]/).map(tag => tag.trim()).filter(Boolean);
    storage.type = 'hidden';
    field.append(input);
    add.hidden = false;

    function syncTags() {
        storage.value = [...new Set([...tags, input.value.trim()].filter(Boolean))].join(',');
        storage.dispatchEvent(new Event('input',{bubbles:true}));
    }
    function paintTags() {
        items.replaceChildren();
        for (const tag of tags) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'journal-tag-chip text';
            button.setAttribute('aria-label','移除标签 ' + tag);
            button.textContent = tag + ' ×';
            button.addEventListener('click', () => {
                tags = tags.filter(value => value !== tag);
                syncTags();
                paintTags();
                add.focus();
            });
            items.append(button);
        }
    }
    function commitTag() {
        if (input.value.trim()) tags = [...new Set([...tags, input.value.trim()])];
        input.value = '';
        input.hidden = true;
        syncTags();
        paintTags();
    }
    add.addEventListener('click', () => {
        input.hidden = false;
        input.focus();
    });
    input.addEventListener('input', syncTags);
    input.addEventListener('blur', commitTag);
    input.addEventListener('keydown', event => {
        if (!['Enter', ',', '，'].includes(event.key)) return;
        event.preventDefault();
        commitTag();
        add.focus();
    });
    paintTags();
}

document.addEventListener('click', event => {
    const flip = event.target.closest('[data-flip]');
    if (flip) {
        const print = flip.closest('.polaroid');
        const front = print.querySelector('.print-face');
        const back = print.querySelector('.print-back');
        const flipped = print.classList.toggle('flipped');
        front.inert = flipped;
        back.inert = !flipped;
        front.setAttribute('aria-expanded', flipped);
        (flipped ? back.querySelector('[data-flip]') : front).focus({preventScroll: true});
    }

});

window.addEventListener('pageshow', () => {
    document.querySelectorAll('[data-save-button][data-idle-label]').forEach(button => {
        button.querySelector('[data-save-label]').textContent = button.dataset.idleLabel;
        button.disabled = false;
    });
});

document.querySelectorAll('[data-drag], [data-wall]').forEach(surface => {
    const horizontal = surface.hasAttribute('data-drag');
    let pointer = null;
    let start = 0;
    let offset = 0;
    let dragging = false;
    let draggedAt = -1000;

    surface.addEventListener('dragstart', event => event.preventDefault());
    surface.addEventListener('pointerdown', event => {
        if (event.pointerType !== 'mouse' || event.button !== 0) return;
        if (!horizontal && event.target.closest('.print-tools, .print-back')) return;
        pointer = event.pointerId;
        start = horizontal ? event.clientX : event.clientY;
        offset = horizontal ? surface.scrollLeft : window.scrollY;
    });
    surface.addEventListener('pointermove', event => {
        if (event.pointerId !== pointer || !event.buttons) return;
        const distance = start - (horizontal ? event.clientX : event.clientY);
        if (!dragging && Math.abs(distance) < 6) return;
        if (!dragging) {
            dragging = true;
            surface.setPointerCapture(pointer);
            surface.classList.add('is-dragging');
        }
        if (horizontal) surface.scrollLeft = offset + distance;
        else window.scrollTo(0, offset + distance);
    });
    function stop() {
        if (dragging) draggedAt = performance.now();
        pointer = null;
        dragging = false;
        surface.classList.remove('is-dragging');
    }
    surface.addEventListener('pointerup', stop);
    surface.addEventListener('pointercancel', stop);
    surface.addEventListener('lostpointercapture', stop);
    surface.addEventListener('click', event => {
        if (event.detail > 0 && performance.now() - draggedAt < 180) {
            event.preventDefault();
            event.stopPropagation();
        }
    }, true);
});
