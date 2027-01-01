const C='/opt/node22/lib/node_modules/@gltf-transform/cli/node_modules';
(async () => {
const { NodeIO } = require(C + '/@gltf-transform/core'); const F = require(C + '/@gltf-transform/functions'); const { MeshoptSimplifier } = require(C + '/meshoptimizer');
await MeshoptSimplifier.ready; const io = new NodeIO(); const doc = await io.read('merged.glb');
const p = doc.getRoot().listMeshes()[0].listPrimitives()[0];
F.simplifyPrimitive(p, { simplifier: MeshoptSimplifier, ratio: Number(process.argv[2]), error: Number(process.argv[3]), lockBorder: false });
await doc.transform(F.prune(), F.dedup()); await io.write('low.glb', doc); console.log('tris', p.getIndices().getCount() / 3);
})();
