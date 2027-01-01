// node fixplate.mjs in.glb ref.glb out.glb name : put back texture `name` from ref (ETC1S spoils fine lettering).
import { io } from './io.mjs';
const [src, ref, out, name] = process.argv.slice(2);
const doc = await io.read(src), refDoc = await io.read(ref);
const orig = refDoc.getRoot().listTextures().find(t => t.getName() === name);
const t = doc.getRoot().listTextures().find(t => t.getName() === name);
if (!orig || !t) throw new Error('texture ' + name + ' not found');
t.setImage(orig.getImage()).setMimeType(orig.getMimeType());
await io.write(out, doc);
