(() => {
    if (!Element.prototype.animate) return;
    const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
    const main = document.getElementById('main');
    const ease = 'cubic-bezier(.22,1,.36,1)';
    const arrivalKey = 'nju-campus-arrival';
    const timing = {badge: 940, gather: 650, wall: 2150, pinDelay: 1280, pin: 740};

    function markArrival(kind) {
        try { sessionStorage.setItem(arrivalKey, JSON.stringify({kind, at: Date.now()})); }
        catch { /* Navigation works in storage-restricted browsers. */ }
    }

    function readArrival() {
        try {
            const value = JSON.parse(sessionStorage.getItem(arrivalKey));
            sessionStorage.removeItem(arrivalKey);
            return value && Date.now() - value.at < 8000 ? value.kind : null;
        } catch { return null; }
    }

    function makeLayer(variant, duration) {
        const layer = document.createElement('div');
        layer.className = 'campus-transition ' + variant;
        layer.style.setProperty('--motion-duration', duration + 'ms');
        layer.setAttribute('aria-hidden', 'true');
        layer.inert = true;
        document.body.append(layer);
        return layer;
    }

    function center(rect) {
        return {x: rect.left + rect.width / 2, y: rect.top + rect.height / 2};
    }

    function at(point, angle = 0, scale = 1) {
        return 'translate(' + point.x + 'px,' + point.y + 'px) translate(-50%,-50%) rotate(' +
            angle + 'deg) scale(' + scale + ')';
    }

    function frameCenter() {
        return {x: innerWidth / 2, y: innerHeight * .48};
    }

    function makePrint(image, caption, snippet) {
        const print = document.createElement('div');
        print.className = 'travel-print';
        const visual = document.createElement(image ? 'img' : 'div');
        visual.className = 'travel-visual';
        if (image) {
            visual.alt = '';
            visual.src = image;
        } else {
            visual.textContent = snippet || '纸上记忆';
        }
        const label = document.createElement('span');
        label.className = 'travel-caption';
        label.textContent = caption || '未命名记忆';
        print.append(visual, label);
        return print;
    }

    const badgeStage = document.querySelector('.badge-stage');
    if (badgeStage) {
        badgeStage.addEventListener('click', event => {
            const badge = event.target.closest('[data-badge]');
            if (!badge || motionPreference.matches || event.defaultPrevented || event.button !== 0 ||
                event.metaKey || event.shiftKey || event.ctrlKey || event.altKey) return;
            event.preventDefault();
            if (badgeStage.classList.contains('is-entering')) return;

            const start = center(badge.getBoundingClientRect());
            const angle = Number.parseFloat(getComputedStyle(badge).getPropertyValue('--angle')) || 0;
            const layer = makeLayer('badge-transition', timing.badge);
            const traveler = badge.cloneNode(true);
            traveler.removeAttribute('data-badge');
            traveler.classList.add('travel-badge');
            traveler.style.width = badge.offsetWidth + 'px';
            const destination = {x: innerWidth / 2, y: innerHeight * .42};
            const orbit = document.createElement('span');
            orbit.className = 'badge-orbit';
            traveler.append(orbit);
            layer.append(traveler);
            badgeStage.classList.add('is-entering');
            badge.classList.add('badge-in-flight');
            traveler.animate([
                {transform: at(start, angle), opacity: 1, easing: 'ease-in-out'},
                {transform: at(start, angle - 1, 1.045), opacity: 1, offset: .11, easing: ease},
                {transform: at(destination, -5, 1.14), opacity: 1, offset: .52, easing: 'ease-in-out'},
                {transform: at(destination, 2.5, 1.16) + ' perspective(440px) rotateY(-12deg)', opacity: 1, offset: .79, easing: 'ease-in'},
                {transform: at({x:destination.x,y:destination.y-4}, 0, 1.18), opacity: 0}
            ], {duration: timing.badge, fill: 'both'}).finished.then(() => {
                markArrival('badge');
                location.assign(badge.href);
            });
        });
    }

    const editor = document.querySelector('[data-editor] [name=return_to_wall]')?.form;
    if (editor && window.fetch) {
        let saving = false;
        window.addEventListener('pageshow', event => { if (event.persisted) saving = false; });
        editor.addEventListener('submit', async event => {
            if (event.defaultPrevented) return;
            if (motionPreference.matches && !saving) return;
            event.preventDefault();
            if (saving) return;
            saving = true;
            const button = editor.querySelector('[data-save-button]');
            const error = editor.querySelector('[data-save-error]');
            const label = button.querySelector('[data-save-label]');
            button.dataset.idleLabel = label.textContent;
            label.textContent = '正在保存…';
            button.disabled = true;
            error.hidden = true;
            try {
                const response = await fetch(editor.action || location.href, {
                    method: 'POST', body: new FormData(editor), headers: {'Accept': 'application/json'}
                });
                if (response.redirected && new URL(response.url).pathname === '/auth') {
                    throw new Error('登录已过期。请重新登录后保存，表单内容仍在当前页面。');
                }
                const result = response.headers.get('Content-Type')?.includes('application/json')
                    ? await response.json() : {};
                if (response.status !== 201 || !result.destination) {
                    throw new Error(result.error || (response.status === 413 ?
                        '上传照片超过大小限制，请减少照片后再试。' : '保存未完成，请检查登录状态后再试。'));
                }
                const destination = new URL(result.destination, location.href);
                if (destination.origin !== location.origin) throw new Error('请从我的记忆查看保存结果。');
                await leaveNotebook(editor, button, destination.href).catch(() => location.assign(destination.href));
            } catch (err) {
                saving = false;
                error.textContent = err instanceof TypeError ?
                    '暂时无法确认保存结果，请先到我的记忆查看。当前表单内容已保留。' : err.message;
                error.hidden = false;
                label.textContent = button.dataset.idleLabel;
                button.disabled = false;
            }
        });
    }

    async function leaveNotebook(form, button, destination) {
        if (motionPreference.matches) {
            location.assign(destination);
            return;
        }
        const selected = form.querySelector('.upload-preview:has([aria-pressed="true"]) img');
        const photoBounds = selected?.getBoundingClientRect();
        const start = center(photoBounds && photoBounds.bottom > 0 && photoBounds.top < innerHeight ?
            photoBounds : button.getBoundingClientRect());
        const layer = makeLayer('notebook-transition', timing.gather);
        const print = makePrint(selected?.src, form.elements.title.value.trim(), form.elements.body.value.trim());
        layer.append(print);
        form.classList.add('notebook-gathering');
        await print.animate([
            {transform: at(start, -4, .63), opacity: 0},
            {transform: at(frameCenter(), -5), opacity: 1, offset: .69},
            {transform: at(frameCenter(), -4), opacity: 1}
        ], {duration: timing.gather, easing: 'linear', fill: 'both'}).finished;
        markArrival('save');
        location.assign(destination);
    }

    function placeOnWall(card) {
        const size = card.getBoundingClientRect();
        if (size.bottom > innerHeight - 75 || size.top < 0) {
            card.scrollIntoView({block:'center', behavior:'instant'});
        }
        const layer = makeLayer('wall-transition', timing.wall);
        const target = center(card.getBoundingClientRect());
        const heading = card.querySelector('.print-title > span');
        const printed = makePrint(card.querySelector('.print-face > img')?.src,
            heading?.textContent, card.querySelector('.word-photo')?.textContent);
        const pin = document.createElement('span');
        pin.className = 'travel-pin';
        const warmth = document.createElement('span');
        warmth.className = 'pin-warmth';
        layer.append(warmth, printed, pin);
        const scale = card.offsetWidth / printed.offsetWidth;
        const turn = Number.parseFloat(getComputedStyle(card).getPropertyValue('--turn')) || 0;
        const end = at(target, turn, scale);
        const start = {x: frameCenter().x, y: frameCenter().y};
        const pinEnd = {x: target.x, y: target.y - card.offsetHeight / 2};
        warmth.style.left = pinEnd.x + 'px';
        warmth.style.top = pinEnd.y + 'px';
        main.style.setProperty('--wall-motion-duration', timing.wall + 'ms');
        const skip = document.querySelector('[data-skip-motion]');
        card.classList.add('awaiting-travel-print');
        main.classList.add('wall-arriving');
        const skipAnchor = skip?.parentElement;
        if (skip) {
            document.body.append(skip);
            skip.classList.add('motion-control');
            skip.hidden = false;
        }

        const paperAnimation = printed.animate([
            {transform: at(start, -4), opacity: 1, easing: ease},
            {transform: at({x: (start.x + target.x) / 2, y: Math.min(start.y, target.y) - 34}, -7, (scale + 1) / 2), opacity: 1, offset: .41, easing: 'ease-in-out'},
            {transform: end, opacity: 1, offset: .62},
            {transform: end, opacity: 1, offset: .79},
            {transform: at({x:target.x,y:target.y+2}, turn, scale * 1.012), opacity: 1, offset: .85},
            {transform: end, opacity: 1, offset: .92},
            {transform: end, opacity: 0}
        ], {duration: timing.wall, fill: 'both'});
        const pinAnimation = pin.animate([
            {transform: at({x: pinEnd.x + 7, y: pinEnd.y - 83}, -27, 1.25), opacity: 0},
            {transform: at({x: pinEnd.x + 5, y: pinEnd.y - 54}, -21, 1.14), opacity: 1, offset: .17},
            {transform: at(pinEnd, 0), opacity: 1, offset: .72},
            {transform: at(pinEnd, 0), opacity: 0}
        ], {delay: timing.pinDelay, duration: timing.pin, easing: 'ease-in-out', fill: 'both'});

        let finished = false;
        function finish() {
            if (finished) return;
            finished = true;
            card.classList.remove('awaiting-travel-print');
            main.classList.remove('wall-arriving');
            main.style.removeProperty('--wall-motion-duration');
            if (skip) {
                skip.hidden = true;
                skip.classList.remove('motion-control');
                skipAnchor.prepend(skip);
            }
            layer.remove();
            paperAnimation.cancel();
            pinAnimation.cancel();
        }
        window.setTimeout(() => card.classList.remove('awaiting-travel-print'), timing.wall * .88);
        if (skip) skip.addEventListener('click', () => {
            finish();
            card.querySelector('.print-tools a')?.focus({preventScroll:true});
        }, {once: true});
        Promise.allSettled([paperAnimation.finished, pinAnimation.finished]).then(finish);
    }

    window.addEventListener('pageshow', event => {
        if (!event.persisted) return;
        document.querySelectorAll('.campus-transition').forEach(layer => layer.remove());
        document.querySelector('.badge-stage')?.classList.remove('is-entering');
        document.querySelector('.badge-in-flight')?.classList.remove('badge-in-flight');
        document.querySelector('.notebook-gathering')?.classList.remove('notebook-gathering');
    });

    const arrival = readArrival();
    if (motionPreference.matches) return;
    if (arrival === 'badge') {
        document.body.classList.add('badge-arrival');
    } else if (arrival === 'save') {
        const card = document.querySelector('[data-new-memory]');
        if (card) placeOnWall(card);
    }
})();
