// One-off upload point for the dev bucket. No key: it accepts only the files
// listed in ALLOWED, each checked by exact size and SHA-256, and never overwrites.
// Fill in from `stat -c %s File.glb` and `sha256sum File.glb`. Bind the target bucket as DEV.
// Deploy only with the owner's approval, and delete the worker once the upload is checked.
const ALLOWED = {
  'Name.glb': { size: 0, sha256: 'SHA256_OF_THE_FILE' }
};
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');

export default {
  async fetch(request, env) {
    const key = decodeURIComponent(new URL(request.url).pathname.slice(1));
    const want = ALLOWED[key];
    if (request.method === 'GET' && !key) return Response.json({ accepts: Object.keys(ALLOWED) });
    if (!want) return new Response('Not accepted here', { status: 404 });
    if (request.method === 'HEAD' || request.method === 'GET') {
      const head = await env.DEV.head(key);
      return Response.json(head ? { key, size: head.size, uploaded: head.uploaded } : null);
    }
    if (request.method !== 'PUT') return new Response('Use PUT', { status: 405 });
    if (Number(request.headers.get('content-length')) !== want.size) {
      return new Response(`Expected Content-Length ${want.size}`, { status: 400 });
    }
    if (await env.DEV.head(key)) return new Response('Already uploaded', { status: 409 });

    // Hash as the bytes go to R2 (with R2's backpressure), then keep the
    // object only if the hash matches.
    const digest = new crypto.DigestStream('SHA-256');
    const dw = digest.getWriter();
    const { readable, writable } = new FixedLengthStream(want.size);
    const hashing = new TransformStream({
      async transform(chunk, c) { await dw.write(chunk); c.enqueue(chunk); },
      async flush() { await dw.close(); }
    });
    const piping = request.body.pipeThrough(hashing).pipeTo(writable);
    const [obj] = await Promise.all([
      env.DEV.put(key, readable, { httpMetadata: { contentType: 'model/gltf-binary' } }),
      piping
    ]);
    const got = hex(await digest.digest);
    if (got !== want.sha256) {
      await env.DEV.delete(key);
      return new Response(`SHA-256 mismatch (got ${got}); nothing kept`, { status: 400 });
    }
    return Response.json({ ok: true, key, size: obj.size, sha256: got });
  }
};
