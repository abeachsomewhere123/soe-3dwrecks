const C='/opt/node22/lib/node_modules/@gltf-transform/cli/node_modules';
(async () => {
const { NodeIO } = require(C + '/@gltf-transform/core'); const { ALL_EXTENSIONS } = require(C + '/@gltf-transform/extensions'); const F = require(C + '/@gltf-transform/functions');
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read('../vrfix/swapped.glb'), wreck = await io.read('wreck.glb');
let gone = 0;
for (const node of doc.getRoot().listNodes()) { const m = node.getMesh(); if (!m) continue;
  for (const p of m.listPrimitives()) if (p.getIndices() && p.getIndices().getCount() / 3 >= 20000) { p.dispose(); gone++; }
  if (!m.listPrimitives().length) { node.dispose(); m.dispose(); } }
const map = F.mergeDocuments(doc, wreck);
const scene = doc.getRoot().listScenes()[0];
for (const s of wreck.getRoot().listScenes()) for (const n of s.listChildren()) scene.addChild(map.get(n));
for (const s of doc.getRoot().listScenes()) if (s !== scene) s.dispose();
await doc.transform(F.prune(), F.unpartition());
await io.write('combined.glb', doc); console.log('removed', gone, 'wreck chunks; nodes now', doc.getRoot().listNodes().length);
})().catch(e => { console.error(e.stack); process.exit(1); });
