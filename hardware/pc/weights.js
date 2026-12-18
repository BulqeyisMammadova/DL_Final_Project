import manifest from './net/manifest.js';

// One gzip member contains unquantized float32 YAMNet and three MeanMLP heads.
// The worker checks the SHA-256 of the decoded bytes before reading tensors.
export async function startModel(worker, bytes) {
 const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
 const data = await new Response(stream).arrayBuffer();
 if (data.byteLength !== manifest.length) throw Error('Model faylı tam deyil.');
 worker.postMessage({type:'init',data}, [data]);
}
