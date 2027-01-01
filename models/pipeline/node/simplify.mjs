// node simplify.mjs in.glb out.glb ratio error : weld + meshopt-simplify every primitive (positions-only input).
import { io } from './io.mjs';
import { weld, simplify, prune } from '@gltf-transform/functions';
import { MeshoptSimplifier } from 'meshoptimizer';
await MeshoptSimplifier.ready;
const [src, out, ratio, error] = process.argv.slice(2);
const doc = await io.read(src);
await doc.transform(weld(), simplify({ simplifier: MeshoptSimplifier, ratio: Number(ratio), error: Number(error) }), prune());
await io.write(out, doc);
let n = 0; for (const m of doc.getRoot().listMeshes()) for (const p of m.listPrimitives()) n += p.getIndices().getCount() / 3;
console.log(JSON.stringify({ triangles: n }));
