// node merge_extras.mjs model.glb out.glb extra1.glb [extra2.glb ...] : add props (divers, markers) that are
// already in the model's coordinates. Each extra is placed under the model's scene unchanged.
import { io } from './io.mjs';
import { mergeDocuments, unpartition, prune } from '@gltf-transform/functions';
const [src, out, ...extras] = process.argv.slice(2);
const doc = await io.read(src);
const scene = doc.getRoot().listScenes()[0];
for (const p of extras) {
  const ex = await io.read(p);
  const map = mergeDocuments(doc, ex);
  for (const s of ex.getRoot().listScenes()) for (const n of s.listChildren()) scene.addChild(map.get(n));
}
for (const s of doc.getRoot().listScenes()) if (s !== scene) s.dispose();
doc.getRoot().setDefaultScene(scene);
await doc.transform(prune(), unpartition());
await io.write(out, doc);
