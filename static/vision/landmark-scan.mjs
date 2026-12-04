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

const observer = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        observer.unobserve(entry.target);
        entry.target.querySelector('[data-scan-start]').click();
    }
}, {rootMargin:'0px 0px 120px',threshold:0}) : null;

for (const panel of document.querySelectorAll('[data-landmark-scan]')) {
    const form = panel.closest('form');
    const image = panel.closest('.photo-panel').querySelector('[data-checkin-photo]');
    const status = panel.querySelector('[data-scan-status]');
    const start = panel.querySelector('[data-scan-start]');
    const confirm = panel.querySelector('[data-scan-confirm]');
    panel.hidden = false;
    status.textContent = '从照片找校园地标';
    start.addEventListener('click', () => {
        observer?.unobserve(panel);
        start.disabled = true;
        confirm.hidden = true;
        confirm.disabled = true;
        status.textContent = '正在识别照片…';
        queue = queue.then(async () => {
            try {
                const match = await recommend(image);
                const option = match && [...form.elements.landmark.options].find(item =>
                    item.dataset.campus === match[0] && item.dataset.placeName === match[1]);
                if (!option) {
                    status.textContent = '没有找到可靠的地标，可以在下方手动选择。';
                    return;
                }
                status.textContent = `可能是${match[1]} · ${match[0]}`;
                confirm.textContent = `确认在${match[1]}打卡`;
                confirm.value = option.value;
                confirm.disabled = false;
                confirm.hidden = false;
                start.hidden = true;
            } catch {
                status.textContent = '暂时无法识别，可以重试或手动选择。';
            } finally {
                start.disabled = false;
            }
        });
    });
    observer?.observe(panel);
}
