// The public demo embeds both the sample movies and query in the browser.
// The module and model are downloaded only when the user performs AI search.
export const JS_MODEL = "Xenova/all-MiniLM-L6-v2";
const LIBRARY = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1";

export function movieDocument(movie) {
  return movie.title + ". Genres: " + movie.genres.join(", ") + ". Plot: " + movie.overview;
}

export function cosine(a, b) {
  if (a.length !== b.length || !a.length) throw new Error("Mismatched embedding dimensions");
  let product = 0, normA = 0, normB = 0;
  for (let i = 0; i < a.length; i++) {
    if (!Number.isFinite(a[i]) || !Number.isFinite(b[i])) throw new Error("Invalid embedding");
    product += a[i] * b[i];
    normA += a[i] * a[i];
    normB += b[i] * b[i];
  }
  if (!normA || !normB) throw new Error("Zero embedding");
  return Math.max(-1, Math.min(1, product / Math.sqrt(normA * normB)));
}

export function rankVectors(movies, vectors, query, limit = 10) {
  if (movies.length !== vectors.length) throw new Error("Mismatched catalog");
  return movies.map((movie, i) => ({movie, similarity: cosine(vectors[i], query)}))
    .sort((a, b) => b.similarity - a.similarity || a.movie.id - b.movie.id).slice(0, limit);
}

export function createBrowserSearch(load = async onProgress => {
  onProgress("Loading the local language model for the first search…");
  const {pipeline, env} = await import(/* @vite-ignore */ LIBRARY);
  env.allowLocalModels = false;
  env.useBrowserCache = true;
  if (env.backends?.onnx?.wasm) env.backends.onnx.wasm.numThreads = 1;
  return pipeline("feature-extraction", JS_MODEL, {
    device: "wasm", dtype: "q8",
    progress_callback: event => {
      if (event.status === "progress" && event.file?.endsWith(".onnx")) {
        const percent = Math.round(event.progress || 0);
        onProgress(percent >= 100 ? "Download complete. Initializing the AI model." : "Downloading AI model. " + percent + "%");
      }
    },
  });
}) {
  let modelPromise;
  let vectorsPromise;
  let fingerprint;
  return async function search(movies, query, limit, onProgress = () => {}) {
    if (!query.trim() || query.length > 500) throw new Error("Enter a description");
    if (!movies.length) return [];
    if (!modelPromise) {
      modelPromise = load(onProgress).catch(error => { modelPromise = undefined; throw error; });
    }
    const model = await modelPromise;
    const texts = movies.map(movieDocument);
    const key = JSON.stringify(movies.map((movie, i) => [movie.id, texts[i]]));
    if (!vectorsPromise || fingerprint !== key) {
      fingerprint = key;
      onProgress("Creating movie embeddings…");
      vectorsPromise = (async () => {
        const vectors = [];
        for (let i = 0; i < texts.length; i += 16) {
          onProgress(`Creating movie embeddings (${i}/${texts.length}).`);
          const output = await model(texts.slice(i, i + 16), {pooling: "mean", normalize: true});
          vectors.push(...output.tolist());
        }
        return vectors;
      })()
        .catch(error => { vectorsPromise = undefined; throw error; });
    }
    const vectors = await vectorsPromise;
    onProgress("Searching by meaning…");
    const output = await model([query.trim()], {pooling: "mean", normalize: true});
    return rankVectors(movies, vectors, output.tolist()[0], limit);
  };
}
