import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import fs from 'fs';
const [src, out] = process.argv.slice(2);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
const doc = await io.read(src);
const P = [], I = [], C = []; let base = 0;
for (const node of doc.getRoot().listNodes()) {
  const mesh = node.getMesh(); if (!mesh || /diver/i.test(mesh.getName() + node.getName())) continue;
  const m = node.getWorldMatrix();
  for (const prim of mesh.listPrimitives()) {
    const pos = prim.getAttribute('POSITION'), idx = prim.getIndices();
    const n = pos.getCount(), v = [0, 0, 0];
    for (let i = 0; i < n; i++) {
      pos.getElement(i, v);
      P.push(m[0]*v[0]+m[4]*v[1]+m[8]*v[2]+m[12], m[1]*v[0]+m[5]*v[1]+m[9]*v[2]+m[13], m[2]*v[0]+m[6]*v[1]+m[10]*v[2]+m[14]);
    }
    const a = idx.getArray(); for (let i = 0; i < a.length; i++) I.push(a[i] + base);
    base += n;
    console.log(node.getName(), mesh.getName(), n, a.length / 3);
  }
}
fs.writeFileSync(out + '.pos', Buffer.from(new Float32Array(P).buffer));
fs.writeFileSync(out + '.idx', Buffer.from(new Uint32Array(I).buffer));
