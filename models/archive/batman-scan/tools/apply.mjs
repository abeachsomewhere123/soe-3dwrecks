import { NodeIO } from '@gltf-transform/core';
import { transformMesh } from '@gltf-transform/functions';
import fs from 'fs';
const [inp, out, xf] = process.argv.slice(2);
const { matrix } = JSON.parse(fs.readFileSync(xf, 'utf8'));
const m = [];                       // gl-matrix is column-major
for (let col = 0; col < 4; col++) for (let row = 0; row < 4; row++) m.push(matrix[row][col]);
const io = new NodeIO();
const doc = await io.read(inp);
const root = doc.getRoot();
for (const node of root.listNodes()) {
  if (node.getMatrix().some((v, i) => Math.abs(v - (i % 5 === 0 ? 1 : 0)) > 1e-9)) console.log('note: node has its own transform', node.getName());
}
for (const mesh of root.listMeshes()) transformMesh(mesh, m);
root.getAsset().generator = 'Agisoft Metashape; levelled and scaled for SOE 3D wrecks';
await io.write(out, doc);
const b = root.listMeshes()[0].listPrimitives()[0].getAttribute('POSITION');
console.log('min', b.getMin([]).map(v => v.toFixed(2)).join(' '), 'max', b.getMax([]).map(v => v.toFixed(2)).join(' '));
