const C='/opt/node22/lib/node_modules/@gltf-transform/cli/node_modules';
(async () => {
const { NodeIO } = require(C + '/@gltf-transform/core');
const { ALL_EXTENSIONS } = require(C + '/@gltf-transform/extensions');
const draco3d = require(C + '/draco3dgltf');
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
const live = await io.read('raw.glb'), clean = await io.read('../cleanB.glb');
const lp = live.getRoot().listMeshes().flatMap(m => m.listPrimitives());
const cp = clean.getRoot().listMeshes().flatMap(m => m.listPrimitives());
let n = 0;
for (let i = 0; i < cp.length; i++) {
  const a = lp[i], b = cp[i];
  if (a.getIndices().getCount() !== b.getIndices().getCount()) throw new Error('chunk ' + i + ' does not match');
  for (const s of ['POSITION', 'NORMAL', 'TEXCOORD_0']) a.getAttribute(s).setArray(b.getAttribute(s).getArray().slice());
  a.getIndices().setArray(b.getIndices().getArray().slice()); n++;
}
for (const e of live.getRoot().listExtensionsUsed()) if (e.extensionName === 'KHR_draco_mesh_compression') e.dispose();
await io.write('swapped.glb', live); console.log('swapped', n, 'wreck chunks of', lp.length, 'primitives');
})().catch(e => { console.error(e.message); process.exit(1); });
