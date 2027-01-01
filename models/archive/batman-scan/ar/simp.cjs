const C='/opt/node22/lib/node_modules/@gltf-transform/cli/node_modules';
(async () => {
const { NodeIO } = require(C + '/@gltf-transform/core');
const { ALL_EXTENSIONS } = require(C + '/@gltf-transform/extensions');
const F = require(C + '/@gltf-transform/functions');
const { MeshoptSimplifier } = require(C + '/meshoptimizer');
await MeshoptSimplifier.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read('../vrfix/swapped.glb');
const [ratio, error, lock] = [Number(process.argv[2]), Number(process.argv[3]), process.argv[4] === 'lock'];
let before = 0, after = 0;
for (const mesh of doc.getRoot().listMeshes()) for (const p of mesh.listPrimitives()) {
  const n = p.getIndices() ? p.getIndices().getCount() / 3 : 0;
  if (n < 20000) continue;  // divers and small parts stay as they are
  before += n;
  F.weldPrimitive(p, {});
  F.simplifyPrimitive(p, { simplifier: MeshoptSimplifier, ratio, error, lockBorder: lock });
  after += p.getIndices().getCount() / 3;
}
await doc.transform(F.prune());
await io.write(process.argv[5], doc);
console.log({ ratio, error, lock, before, after });
})().catch(e => { console.error(e.stack); process.exit(1); });
