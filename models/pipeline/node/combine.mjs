// node combine.mjs full.glb wreck.glb out.glb minFaces : replace the big scan chunks of full.glb with wreck.glb,
// keeping small extras (divers, props) as they are.
import { io } from './io.mjs';
import { mergeDocuments, prune, unpartition } from '@gltf-transform/functions';
const [fullPath, wreckPath, out, minFaces] = process.argv.slice(2);
const doc = await io.read(fullPath), wreck = await io.read(wreckPath);
let gone = 0;
for (const node of doc.getRoot().listNodes()) {
  const m = node.getMesh(); if (!m) continue;
  for (const p of m.listPrimitives()) if (p.getIndices() && p.getIndices().getCount() / 3 >= Number(minFaces)) { p.dispose(); gone++; }
  if (!m.listPrimitives().length) { node.dispose(); m.dispose(); }
}
const map = mergeDocuments(doc, wreck);
const scene = doc.getRoot().listScenes()[0];
for (const s of wreck.getRoot().listScenes()) for (const n of s.listChildren()) scene.addChild(map.get(n));
for (const s of doc.getRoot().listScenes()) if (s !== scene) s.dispose();
for (const e of doc.getRoot().listExtensionsUsed()) if (e.extensionName === 'KHR_draco_mesh_compression') e.dispose();
await doc.transform(prune(), unpartition());
await io.write(out, doc);
console.log(JSON.stringify({ removedChunks: gone, nodes: doc.getRoot().listNodes().length }));
