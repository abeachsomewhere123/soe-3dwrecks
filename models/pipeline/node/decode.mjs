// node decode.mjs in.glb out.glb : drop Draco / Meshopt / quantisation so plain readers can use the file.
import { io } from './io.mjs';
import { dequantize } from '@gltf-transform/functions';
const [src, out] = process.argv.slice(2);
const doc = await io.read(src);
await doc.transform(dequantize());
for (const e of doc.getRoot().listExtensionsUsed()) {
  if (['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_mesh_quantization'].includes(e.extensionName)) e.dispose();
}
await io.write(out, doc);
