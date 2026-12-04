const minimumSimilarity = .68;
const minimumGap = .035;

function unitVector(values) {
    let squaredLength = 0;
    for (const value of values) squaredLength += value * value;
    const length = Math.sqrt(squaredLength);
    return length ? Float32Array.from(values, value => value / length) : null;
}

export function referenceIndex(samples) {
    return samples.map(([place, encoded]) => {
        const bytes = Uint8Array.from(atob(encoded), value => value.charCodeAt(0));
        return [place, unitVector(bytes)];
    });
}

export function matchLandmark(values, index) {
    const vector = unitVector(values);
    if (!vector) return null;
    const scores = new Map();
    for (const [place, reference] of index) {
        if (!reference || reference.length !== vector.length) continue;
        let score = 0;
        for (let i = 0; i < vector.length; i++) score += vector[i] * reference[i];
        scores.set(place, Math.max(scores.get(place) ?? -1, score));
    }
    const [[place, score] = [null, 0], [, runnerUp] = [null, 0]] = [...scores].sort((a, b) => b[1] - a[1]);
    return place && score >= minimumSimilarity && score - runnerUp >= minimumGap ? place : null;
}
