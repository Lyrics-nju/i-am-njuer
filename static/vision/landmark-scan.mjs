import {matchLandmark, referenceIndex} from './landmark-match.mjs';

let vision;
let queue = Promise.resolve();
const side = 224;
const moduleAsset = name => new URL(name, import.meta.url).href;

function loadTensorFlow() {
    if (window.tf) return Promise.resolve(window.tf);
    return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = moduleAsset('tf.min.js');
        script.onload = () => window.tf ? resolve(window.tf) : reject(new Error('TensorFlow failed to start'));
        script.onerror = () => {
            script.remove();
            reject(new Error('TensorFlow could not be loaded'));
        };
        document.head.append(script);
    });
}

function loadVision() {
    if (!vision) {
        vision = Promise.all([loadTensorFlow(), fetch(moduleAsset('references.json')).then(response => {
            if (!response.ok) throw new Error('Landmark index could not be loaded');
            return response.json();
        })]).then(async ([tf, references]) => {
            await tf.ready();
            return {tf, model: await tf.loadGraphModel(moduleAsset('model.json')),
                places: references.places, index: referenceIndex(references.samples)};
        }).catch(error => {
            vision = undefined;
            throw error;
        });
    }
    return vision;
}

async function recommend(image) {
    image.loading = 'eager';
    const {tf, model, places, index} = await loadVision();
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = side;
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0, side, side);

    async function embedding() {
        const result = tf.tidy(() => model.predict(tf.browser.fromPixels(canvas).toFloat().div(255).expandDims(0)));
        try { return await result.data(); }
        finally { result.dispose(); }
    }

    let features;
    try {
        features = await embedding();
    } catch (error) {
        if (tf.getBackend() === 'cpu') throw error;
        await tf.setBackend('cpu');
        features = await embedding();
    }
    return places[matchLandmark(features, index)] ?? null;
}

function enqueue(image) {
    const result = queue.then(() => recommend(image));
    queue = result.catch(() => {});
    return result;
}

function scanUpload(file) {
    const image = new Image();
    const url = URL.createObjectURL(file);
    image.src = url;
    return enqueue(image)
        .then(match => match ?? [])
        .catch(() => null)
        .finally(() => URL.revokeObjectURL(url));
}

function prepareEditor(editor) {
    const {photos, location, place, latitude} = editor.elements;
    const defaultPlaceholder = location.placeholder;
    const fingerprint = file => JSON.stringify([file.name, file.size, file.lastModified, file.type]);
    const scans = new Map();
    const currentFiles = () => [...photos.files].filter(file => file.name);
    let batch = Promise.resolve();
    let locationTouched = false;
    let suggestedName = '';
    let waitingToSubmit = false;
    let resumingSubmit = false;

    function keepManualLocation() {
        locationTouched = true;
        if (suggestedName) location.placeholder = defaultPlaceholder;
        suggestedName = '';
    }
    location.addEventListener('input', keepManualLocation);
    place.addEventListener('change', keepManualLocation);
    editor.querySelector('[data-locate]').addEventListener('click', keepManualLocation);
    editor.querySelector('[data-clear-location]').addEventListener('click', keepManualLocation);

    function updatePhotos() {
        const files = currentFiles();
        if (files.length > 6 || files.some(file => file.size > 8 * 1024 * 1024)) return;
        if (suggestedName) location.placeholder = defaultPlaceholder;
        suggestedName = '';
        const results = files.map(file => {
            const key = fingerprint(file);
            if (!scans.has(key)) {
                const scan = {result: null, done: false};
                scan.promise = scanUpload(file).then(result => {
                    scan.result = result;
                    scan.done = true;
                    return result;
                });
                scans.set(key, scan);
            }
            return scans.get(key).promise;
        });
        const pending = Promise.all(results);
        batch = pending;
        pending.then(matches => {
            const [first] = matches;
            if (batch !== pending || !first?.length || locationTouched || location.value.trim() || place.value || latitude.value) return;
            if (!matches.every(match => match?.[0] === first[0] && match?.[1] === first[1])) return;
            suggestedName = first[1];
            location.placeholder = suggestedName;
        });
    }

    photos.addEventListener('change', updatePhotos);
    editor.addEventListener('formdata', ({formData}) => {
        const files = formData.getAll('photos').filter(file => file.name);
        const hints = files.map(file => scans.get(fingerprint(file))?.result ?? null);
        if (hints.some(hint => hint !== null)) formData.set('landmark_hints', JSON.stringify(hints));
        if (suggestedName && !location.value.trim() && !place.value && !latitude.value) {
            formData.set('location', suggestedName);
        }
    });
    editor.addEventListener('submit', async event => {
        if (resumingSubmit || event.defaultPrevented) return;
        if (!waitingToSubmit && !currentFiles().some(file => scans.get(fingerprint(file))?.done === false)) return;
        event.preventDefault();
        if (waitingToSubmit) return;
        waitingToSubmit = true;
        const label = editor.querySelector('[data-save-label]');
        const idleLabel = label.textContent;
        label.textContent = '正在保存…';
        let timeout;
        await Promise.race([batch, new Promise(resolve => { timeout = setTimeout(resolve, 4000); })]);
        clearTimeout(timeout);
        waitingToSubmit = false;
        label.textContent = idleLabel;
        resumingSubmit = true;
        editor.requestSubmit(event.submitter);
        resumingSubmit = false;
    }, {capture: true});
    updatePhotos();
}

const editor = document.querySelector('[data-editor]');
if (editor) prepareEditor(editor);

for (const target of document.querySelectorAll('[data-photo-suggestion]')) {
    const select = target.matches('select') ? target : null;
    const image = select?.closest('.photo-panel').querySelector('[data-checkin-photo]') ?? new Image();
    if (!select) image.src = target.dataset.photoSource;
    let touched = false;
    for (const event of ['pointerdown', 'keydown', 'change']) {
        select?.addEventListener(event, () => { touched = true; }, {once: true});
    }
    enqueue(image).then(match => {
        if (select && !touched && match) {
            const option = [...select.options].find(item =>
                item.dataset.campus === match[0] && item.dataset.placeName === match[1]);
            if (option) select.value = option.value;
        }
        return fetch(target.dataset.photoSuggestion, {
            method: 'POST',
            body: new URLSearchParams({csrf: target.dataset.csrf, hint: JSON.stringify(match ?? [])}),
            keepalive: true,
        });
    }).catch(() => {});
}
