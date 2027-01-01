const C='/opt/node22/lib/node_modules/@gltf-transform/cli/node_modules';
(async () => {
const { NodeIO } = require(C + '/@gltf-transform/core');
const { ALL_EXTENSIONS } = require(C + '/@gltf-transform/extensions');
const draco3d = require(C + '/draco3dgltf');
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
const doc = await io.read(process.argv[2]);
for (const e of doc.getRoot().listExtensionsUsed()) if (e.extensionName === 'KHR_draco_mesh_compression') e.dispose();
await io.write(process.argv[3], doc);
})().catch(e => { console.error(e.message); process.exit(1); });
