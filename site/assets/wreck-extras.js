// Extras for wrecks that have a data file in /assets/wrecks/<model key>.json:
//
//  - Points of interest: numbered markers on the wreck. Click one (or pick
//    it from the list) in the browser, or look at it for a moment in VR, to
//    open a card with what it is, the date and a picture.
//  - Depth gauge: a dive watch on the left controller in VR showing depth,
//    maximum depth, dive time and ascent rate. Depth is the seabed depth from
//    the data file less your height above the sand. The browser shows depth
//    only. It is not a dive computer and shows no decompression information.
//  - Then and now: a ghost of the ship as built, drawn from the registered
//    dimensions and fitted to the scan. The slider (or a thumbstick click in
//    VR) fades the wreck down and the ghost up. It is labelled indicative.
//
// Positions in the data file are in the model file's own coordinates, so
// everything here is added to the model and moves with it when BelowJS
// centres it and underwater.js levels it.

import * as THREE from 'three';
import { fitSeabed } from '/assets/level.js';

// Phones either way up (matches the layout in viewer.css and wreck-extras.css).
const PHONE = '(max-width: 640px), (max-height: 500px)';
const DATA_URL = (key) => `/assets/wrecks/${encodeURIComponent(key)}.json`;

const MARKER_SIZE = 0.8;          // metres across, at least, in VR
const VR_MARKER_ANGLE = 0.045;    // radians across, beyond 18 m
const DESKTOP_MARKER_PX = 30;     // pixels across in the browser
const GAZE_ANGLE = THREE.MathUtils.degToRad(5);
const GAZE_RANGE = 40;            // metres
const DWELL_SECONDS = 1.2;
const PANEL_DISTANCE = 1.5;       // metres from your eyes in VR
const PANEL_WIDTH = 0.9;
const PANEL_CLOSE_DISTANCE = 4;   // the VR card closes once you move this far
const BLEND_SECONDS = 1.5;
const WRECK_DIM = 0.75;           // how far the wreck darkens at full "then"
const ASCENT_WARN = 9;            // metres per minute
const THUMBSTICK_BUTTON = 3;      // xr-standard gamepad: thumbstick press


// options: ui (the Explore panel; default true), dimWreck (darken the scan
// as the reconstruction fades in; default true), inside (hide the scan when
// the camera is in the wheelhouse; default true).
export function addWreckExtras(viewer, options = {}) {
    const opts = { ui: true, dimWreck: true, inside: true, ...options };
    const below = viewer.belowViewer;
    const renderer = below.renderer;
    const scene = below.sceneManager.scene;
    const cache = new Map();

    const ui = makeDesktopUi(opts.ui ? (viewer.container || document.body) : null);
    const card = makeCard(viewer.container || document.body);
    const gauge = makeGauge();
    const vrCard = makeVrCard();
    scene.add(vrCard.mesh);

    let state = null;          // everything for the loaded model
    let loading = null;        // the model whose data file is on its way
    let blend = 0;             // 0 now, 1 then
    let blendTarget = 0;
    let tween = null;          // desktop camera fly-to
    const dive = { start: 0, max: 0, smoothed: null, rate: 0, lastDraw: 0 };
    const stickWasDown = new Map();
    const scaleTmp = new THREE.Vector3();
    // Tabletop AR (the /ar/ page), as opposed to VR with seabed passthrough.
    const isTableAR = () => below.arManager?.isARPresenting === true;
    const handedness = new Map();

    // Know which controller is in which hand, even before BelowJS does.
    for (let i = 0; i < 2; i++) {
        const controller = renderer.xr.getController(i);
        controller.addEventListener('connected', (e) => {
            // A Vision Pro pinch is a point in the air, not a wrist.
            if (e.data?.targetRayMode === 'transient-pointer') return;
            handedness.set(i, e.data?.handedness);
        });
        controller.addEventListener('disconnected', () => handedness.delete(i));
    }

    // Two quick pinches do what a thumbstick click does (BelowJS
    // vr.pinchMovement; builds or pages without it never fire this).
    below.on('vr-double-pinch', () => {
        if (state?.ghost) blendTarget = blendTarget > 0.5 ? 0 : 1;
    });

    renderer.xr.addEventListener('sessionstart', () => {
        dive.start = performance.now();
        dive.max = 0;
        dive.smoothed = null;
        dive.rate = 0;
        card.hide();
    });
    renderer.xr.addEventListener('sessionend', () => {
        gauge.mesh.removeFromParent();
        vrCard.hide();
    });

    viewer.on('modelLoaded', async ({ model }) => {
        // ModelViewer can report the same load twice.
        if (model && (state?.model === model || loading === model)) return;
        clear();
        loading = model;
        if (!model) return;
        const key = viewer.currentModelKey;
        let data = cache.get(key);
        if (data === undefined) {
            try {
                const res = await fetch(DATA_URL(key), { cache: 'no-cache' });   // revalidate: the site caches assets for hours
                data = res.ok ? await res.json() : null;
            } catch {
                data = null;
            }
            cache.set(key, data);
        }
        // Another model may have loaded while the file was on its way.
        if (loading !== model) return;
        loading = null;
        if (!data) return;
        state = build(model, data);
        // The VR Easter egg: swim all the way up and the surface and a dive
        // boat are there (BelowJS vr.surfaceDepth; older builds skip it).
        viewer.belowViewer?.setSurfaceDepth?.(Number.isFinite(data.seabedDepth) ? data.seabedDepth : null);
        ui.show(state, {
            onPoi: (poi) => openDesktop(poi),
            onBlend: (value) => { blendTarget = value; blend = value; },
            onInside: () => (state?.inside ? stepOutside() : stepInside()),
            hasGhost: !!state.ghost,
            hasInside: !!state.ghost?.inside
        });
    });

    function clear() {
        if (state) {
            state.root.removeFromParent();
            setWreckDim(state, 0);
            for (const m of state.wreckMeshes) m.visible = true;
        }
        state = null;
        blend = blendTarget = 0;
        tween = null;
        ui.hide();
        card.hide();
        vrCard.hide();
    }

    function build(model, data) {
        // The sand plane, in world space, after levelling. Fit it before the
        // ghost is added so the masts don't count as scan.
        const seabed = fitSeabed(model);

        const root = new THREE.Group();
        root.name = 'wreck-extras';
        model.add(root);

        const ghost = data.ghost ? makeGhost(data.ghost, renderer, below.modelLoader?.loader, opts.ar) : null;
        if (ghost) root.add(ghost.group);

        // Markers are in the model's coordinates, or (ship) in the
        // reconstruction's frame, for features of the reconstruction.
        const markers = (data.pois || []).filter((poi) => poi.position || (poi.ship && ghost)).map((poi, i) => {
            const sprite = makeMarker(i + 1);
            if (poi.position) sprite.position.fromArray(poi.position);
            else sprite.position.copy(ghost.toModel(poi.ship));
            sprite.userData.poi = { ...poi, number: i + 1, built: poi.built || data.built };
            root.add(sprite);
            return sprite;
        });

        // Remember the wreck's own colours so "then" can darken them.
        const materials = new Set();
        // The scanned sand round the wreck stays as it is, to match the
        // seabed. Material names don't always survive loading, so sand is
        // also any part of the scan that is flat (under 2 m high).
        const sandMeshes = new Set();
        const v = new THREE.Vector3();
        model.updateMatrixWorld(true);
        model.traverse((o) => {
            if (!o.isMesh || isInside(o, root)) return;
            const named = [].concat(o.material).some((m) => /sand/i.test(m?.name || ''));
            // Height of each point above the fitted seabed; sand if nine in
            // ten points are within 1.5 m of it (stray points don't count).
            const pos = o.geometry?.attributes?.position;
            let flat = false;
            if (pos) {
                const step = Math.max(1, Math.floor(pos.count / 2000)), heights = [];
                for (let i = 0; i < pos.count; i += step) {
                    v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld);
                    heights.push(v.y - (seabed.a * v.x + seabed.b * v.z + seabed.c));
                }
                heights.sort((p, q) => p - q);
                flat = heights[Math.floor(heights.length * 0.9)] < 1.5;
            }
            if (named || flat) sandMeshes.add(o);
        });
        model.traverse((o) => {
            if (!o.isMesh || isInside(o, root) || sandMeshes.has(o)) return;
            for (const m of [].concat(o.material)) if (m?.color) materials.add(m);
        });
        for (const m of materials) m.userData.extrasBase ??= m.color.clone();
        const wreckMeshes = [];
        model.traverse((o) => { if (o.isMesh && !isInside(o, root)) wreckMeshes.push(o); });

        return { model, root, markers, ghost, materials, wreckMeshes, sandMeshes, seabed, data, dwell: null, dwellTime: 0, openPoi: null, openAt: new THREE.Vector3(), inside: false, savedView: null };
    }

    // ── Desktop ─────────────────────────────────────────────────────────

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downAt = null;
    const canvas = renderer.domElement;
    canvas.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', (e) => {
        if (!state || !downAt || renderer.xr.isPresenting) return;
        const moved = Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]);
        downAt = null;
        if (moved > 6) return;
        const rect = canvas.getBoundingClientRect();
        pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
        const camera = below.cameraManager.camera;
        raycaster.setFromCamera(pointer, camera);
        const hit = raycaster.intersectObjects(state.markers.filter((m) => m.visible), false)[0];
        if (hit) openDesktop(hit.object.userData.poi, hit.object);
    });
    canvas.addEventListener('pointermove', (e) => {
        if (!state || renderer.xr.isPresenting || e.buttons) return;
        const rect = canvas.getBoundingClientRect();
        pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
        raycaster.setFromCamera(pointer, below.cameraManager.camera);
        const over = raycaster.intersectObjects(state.markers, false).length > 0;
        canvas.style.cursor = over ? 'pointer' : '';
    });

    function openDesktop(poi, sprite) {
        if (!state) return;
        sprite ??= state.markers.find((m) => m.userData.poi.id === poi.id);
        card.show(poi);
        ui.select(poi.id);
        // Markers on the reconstruction fade it in so there is something to see.
        if (poi.reveal && blendTarget < 1) blendTarget = 1;
        if (poi.action === 'inside') {
            if (window.matchMedia(PHONE).matches) ui.collapse();
            stepInside();
            return;
        }
        // Phones have room for the card or the list, not both.
        if (window.matchMedia(PHONE).matches) ui.collapse();
        // Fly the orbit camera to look at the marker from where it is now,
        // closing in to about 12 m.
        const camera = below.cameraManager.camera;
        const controls = below.cameraManager.getControls?.();
        if (!controls?.target || !sprite) return;
        const to = sprite.getWorldPosition(new THREE.Vector3());
        const offset = camera.position.clone().sub(controls.target);
        const distance = Math.min(offset.length(), 12);
        const camTo = to.clone().add(offset.setLength(distance));
        tween = {
            t: 0,
            fromTarget: controls.target.clone(), toTarget: to,
            fromCam: camera.position.clone(), toCam: camTo
        };
    }

    // ── Stepping into the wheelhouse ───────────────────────────────────
    //
    // Brings the reconstruction fully in and puts you on the bridge,
    // standing aft on the port side. While you are inside, the scanned
    // wreck (which passes through the reconstruction) and the markers are
    // hidden. Leave by the button, or just fly or zoom out.

    function insidePose() {
        const g = state?.ghost;
        if (!g?.inside) return null;
        state.model.updateMatrixWorld(true);
        const toWorld = (p) => g.toModel(p).applyMatrix4(state.model.matrixWorld);
        return {
            eye: toWorld(g.inside.eye), look: toWorld(g.inside.look),
            doorEye: toWorld(g.inside.door.eye), doorLook: toWorld(g.inside.door.look)
        };
    }

    function stepInside() {
        const pose = insidePose();
        if (!pose) return;
        blendTarget = blend = 1;
        ui.setBlend(1);
        if (renderer.xr.isPresenting) {
            const camera = below.cameraManager.camera, rig = camera.parent;
            if (!rig) return;
            const dir = pose.look.clone().sub(pose.eye);
            const yaw = Math.atan2(-dir.x, -dir.z);
            rig.rotation.set(0, yaw, 0);
            const head = camera.position.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
            rig.position.copy(pose.eye).sub(head);
            return;
        }
        const camera = below.cameraManager.camera;
        const controls = below.cameraManager.getControls?.();
        if (!controls?.target) return;
        if (!state.inside) state.savedView = { cam: camera.position.clone(), target: controls.target.clone() };
        tween = {
            t: 0, fromTarget: controls.target.clone(), toTarget: pose.look, fromCam: camera.position.clone(), toCam: pose.eye,
            viaCam: state.inside ? null : pose.doorEye, viaTarget: pose.doorLook
        };
    }

    function stepOutside() {
        const camera = below.cameraManager.camera;
        const controls = below.cameraManager.getControls?.();
        if (!controls?.target || renderer.xr.isPresenting) return;
        const back = state.savedView || { cam: camera.position.clone().add(new THREE.Vector3(12, 10, 12)), target: controls.target.clone() };
        tween = { t: 0, fromTarget: controls.target.clone(), toTarget: back.target, fromCam: camera.position.clone(), toCam: back.cam };
        state.savedView = null;
    }

    const shipEye = new THREE.Vector3();
    function updateInside() {
        const b = state.ghost?.inside?.bounds;
        let inside = false;
        if (b && blend > 0.5 && !isTableAR()) {
            shipEye.copy(eye).applyMatrix4(state.model.matrixWorld.clone().invert());
            const p = state.ghost.fromModel(shipEye);
            inside = p.x > b.x0 && p.x < b.x1 && p.y > b.y0 && p.y < b.y1 && Math.abs(p.z) < b.z;
        }
        if (inside === state.inside) return;
        state.inside = inside;
        for (const m of state.wreckMeshes) m.visible = !inside;
        for (const m of state.markers) m.visible = !inside;
        ui.setInside(inside);
    }

    // ── Every frame ─────────────────────────────────────────────────────

    const eye = new THREE.Vector3();
    const forward = new THREE.Vector3();
    const toMarker = new THREE.Vector3();
    const markerWorld = new THREE.Vector3();

    below.on('before-render', (deltaTime) => {
        if (!state) return;
        const dt = Math.min(deltaTime || 0.016, 0.1);
        const xr = renderer.xr.isPresenting;
        const camera = below.cameraManager.camera;
        headPose(eye, forward);
        if (opts.inside) updateInside();

        // Then and now.
        if (xr) pollThumbsticks();
        if (blend !== blendTarget) {
            const step = dt / BLEND_SECONDS;
            blend = blendTarget > blend ? Math.min(blendTarget, blend + step) : Math.max(blendTarget, blend - step);
            ui.setBlend(blend);
        }
        applyBlend(state, opts.dimWreck ? blend : 0, blend);

        // Desktop camera fly-to.
        if (tween && !xr) {
            const controls = below.cameraManager.getControls?.();
            tween.t = Math.min(1, tween.t + dt / (tween.viaCam ? 2.6 : 1.2));
            const ease = (t) => t * t * (3 - 2 * t);
            const cam = below.cameraManager.camera.position;
            if (tween.viaCam) {
                // Up to the doorway, then in.
                const first = tween.t < 0.5, k = ease(first ? tween.t * 2 : tween.t * 2 - 1);
                controls.target.lerpVectors(first ? tween.fromTarget : tween.viaTarget, first ? tween.viaTarget : tween.toTarget, k);
                cam.lerpVectors(first ? tween.fromCam : tween.viaCam, first ? tween.viaCam : tween.toCam, k);
            } else {
                const k = ease(tween.t);
                controls.target.lerpVectors(tween.fromTarget, tween.toTarget, k);
                cam.lerpVectors(tween.fromCam, tween.toCam, k);
            }
            controls.update?.();
            if (tween.t >= 1) tween = null;
        }

        // Markers keep a readable size: a fixed size on screen in the
        // browser, and at least a set angle across in VR. They fade out up
        // close so they never fill the view.
        // In tabletop AR the wreck is a model on a table, so sizes and
        // distances shrink with it; marker sizes are set in world metres and
        // converted to the model's (scaled) units.
        const table = isTableAR();
        const modelScale = state.model.getWorldScale(scaleTmp).x || 1;
        const perPixel = xr ? 0 : 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov || 50) / 2) / Math.max(1, renderer.domElement.clientHeight);
        for (const m of state.markers) {
            m.getWorldPosition(markerWorld);
            const d = markerWorld.distanceTo(eye);
            const size = table ? Math.max(0.022, d * VR_MARKER_ANGLE * 0.7)
                : xr ? Math.max(MARKER_SIZE, d * VR_MARKER_ANGLE)
                : d * perPixel * DESKTOP_MARKER_PX;
            m.scale.setScalar(size / modelScale);
            const near = table ? THREE.MathUtils.clamp((d - 0.04) / 0.1, 0, 1) : THREE.MathUtils.clamp((d - 0.6) / 1.5, 0, 1);
            m.material.opacity = near * (0.95 - 0.5 * blend);
        }

        // Depth: seabed depth less the eyes' height above the sand plane.
        const { a, b, c } = state.seabed;
        const sandY = a * eye.x + b * eye.z + c;
        const depth = Math.max(0, (state.data.seabedDepth || 0) - (eye.y - sandY));
        updateDive(depth, dt);

        if (xr) {
            updateGaze(dt, modelScale);
            // No depth gauge on a tabletop model.
            if (table) gauge.mesh.removeFromParent();
            else updateGauge(depth);
        } else {
            ui.setDepth(depth, state.data.seabedDepth);
        }
    });

    function updateDive(depth, dt) {
        if (dive.smoothed === null) { dive.smoothed = depth; return; }
        const k = 1 - Math.exp(-dt / 1.5);
        const previous = dive.smoothed;
        dive.smoothed += (depth - dive.smoothed) * k;
        const rate = ((previous - dive.smoothed) / Math.max(dt, 1e-3)) * 60; // up is positive
        dive.rate += (rate - dive.rate) * k;
        dive.max = Math.max(dive.max, depth);
    }

    function pollThumbsticks() {
        const session = renderer.xr.getSession();
        if (!session || !state?.ghost) return;
        for (const source of session.inputSources) {
            const pressed = source.gamepad?.buttons?.[THUMBSTICK_BUTTON]?.pressed === true;
            if (pressed && !stickWasDown.get(source)) blendTarget = blendTarget > 0.5 ? 0 : 1;
            stickWasDown.set(source, pressed);
        }
    }

    // Where the eyes are and which way they look, in the scene. In VR, at
    // this point in the frame three's XR camera holds the headset pose in the
    // room, and the BelowJS rig (the camera's parent) places the room in the
    // scene. The rig's camera itself still has the orbit controls' aim.
    const rigQuaternion = new THREE.Quaternion();
    function headPose(position, direction) {
        const camera = below.cameraManager.camera;
        const rig = camera.parent;
        if (!renderer.xr.isPresenting || !rig) {
            camera.getWorldPosition(position);
            camera.getWorldDirection(direction);
            return;
        }
        const head = renderer.xr.getCamera();
        rig.updateWorldMatrix(true, false);
        position.copy(head.position).applyMatrix4(rig.matrixWorld);
        direction.set(0, 0, -1).applyQuaternion(head.quaternion)
            .applyQuaternion(rig.getWorldQuaternion(rigQuaternion)).normalize();
    }

    function updateGaze(dt, modelScale = 1) {
        let best = null;
        let bestAngle = GAZE_ANGLE;
        for (const m of state.markers) {
            m.getWorldPosition(markerWorld);
            toMarker.subVectors(markerWorld, eye);
            const d = toMarker.length();
            if (d > GAZE_RANGE || d < (modelScale < 0.5 ? 0.05 : 0.3)) continue;
            // Allow a bigger target for markers that are close.
            const angle = forward.angleTo(toMarker) - Math.atan((m.scale.x * modelScale) / 2 / d) * 0.5;
            if (angle < bestAngle) { bestAngle = angle; best = m; }
        }

        if (best !== state.dwell) {
            if (state.dwell) setMarkerProgress(state.dwell, 0);
            state.dwell = best;
            state.dwellTime = 0;
        }
        if (best) {
            state.dwellTime += dt;
            setMarkerProgress(best, Math.min(1, state.dwellTime / DWELL_SECONDS));
            if (state.dwellTime >= DWELL_SECONDS && state.dwellTime - dt < DWELL_SECONDS) {
                const poi = best.userData.poi;
                if (state.openPoi === poi.id) {
                    vrCard.hide();
                    state.openPoi = null;
                } else if (poi.action === 'inside') {
                    stepInside();
                    const pose = insidePose();
                    if (pose) {
                        vrCard.show(poi, pose.eye, pose.look.clone().sub(pose.eye).normalize());
                        state.openPoi = poi.id;
                        state.openAt.copy(pose.eye);
                    }
                } else {
                    if (poi.reveal && blendTarget < 1) blendTarget = 1;
                    vrCard.show(poi, eye, forward);
                    state.openPoi = poi.id;
                    state.openAt.copy(eye);
                }
            }
        }
        if (state.openPoi && eye.distanceTo(state.openAt) > PANEL_CLOSE_DISTANCE) {
            vrCard.hide();
            state.openPoi = null;
        }
    }

    function updateGauge(depth) {
        const grip = findGrip();
        if (!grip) return;
        if (!grip.parent) scene.add(grip);   // BelowJS only adds grips to the scene in VR
        if (gauge.mesh.parent !== grip) grip.add(gauge.mesh);
        const now = performance.now();
        if (now - dive.lastDraw < 250) return;
        dive.lastDraw = now;
        gauge.draw({
            depth,
            max: dive.max,
            seconds: (now - dive.start) / 1000,
            rate: dive.rate
        });
    }

    function findGrip() {
        let fallback = null;
        for (let i = 0; i < 2; i++) {
            const hand = renderer.xr.getController(i).userData?.handedness || handedness.get(i);
            const grip = renderer.xr.getControllerGrip(i);
            if (hand === 'left') return grip;
            if (hand && !fallback) fallback = grip;
        }
        return fallback;
    }

    // Exposed for testing and for setting up photos.
    const api = {
        viewer,
        get state() { return state; },
        get blend() { return blend; },
        stepInside: () => stepInside(),
        // Change an option (ui, dimWreck, inside) after start-up.
        setOption: (name, value) => { opts[name] = value; },
        stepOutside: () => stepOutside(),
        insidePose: () => insidePose(),
        gauge: gauge.mesh,
        vrCard: vrCard.mesh,
        setBlend(value) { blend = blendTarget = value; ui.setBlend(value); },
        open: (id) => {
            const poi = state?.markers.find((m) => m.userData.poi.id === id)?.userData.poi;
            if (poi) openDesktop(poi);
        },
        renderVrCard: (id) => {
            const poi = state?.markers.find((m) => m.userData.poi.id === id)?.userData.poi;
            return poi ? vrCard.render(poi) : null;
        },
        renderGauge: (values) => gauge.draw(values)
    };
    window.wreckExtras = api;
    return api;
}

function isInside(object, ancestor) {
    for (let o = object; o; o = o.parent) if (o === ancestor) return true;
    return false;
}

// Fade the wreck down (dim) and the ghost up (blend).
function applyBlend(state, dim, blend = dim) {
    setWreckDim(state, dim);
    if (!state.ghost) return;
    state.ghost.group.visible = blend > 0.005;
    state.ghost.setOpacity(blend);
}

function setWreckDim(state, blend) {
    if (state.lastDim === blend) return;
    state.lastDim = blend;
    const f = 1 - WRECK_DIM * blend;
    for (const m of state.materials) {
        if (m.userData.extrasBase) m.color.copy(m.userData.extrasBase).multiplyScalar(f);
    }
}

// ── Markers ──────────────────────────────────────────────────────────────

function makeMarker(number) {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 128;
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const material = new THREE.SpriteMaterial({ map: texture, depthTest: false, depthWrite: false, transparent: true, fog: false });
    const sprite = new THREE.Sprite(material);
    sprite.scale.setScalar(MARKER_SIZE);
    sprite.renderOrder = 20;
    sprite.userData.canvas = canvas;
    sprite.userData.number = number;
    drawMarker(sprite, 0);
    return sprite;
}

function drawMarker(sprite, progress) {
    const canvas = sprite.userData.canvas;
    const ctx = canvas.getContext('2d');
    const s = canvas.width;
    ctx.clearRect(0, 0, s, s);
    ctx.beginPath();
    ctx.arc(s / 2, s / 2, s * 0.3, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(0, 24, 40, 0.75)';
    ctx.fill();
    ctx.lineWidth = s * 0.05;
    ctx.strokeStyle = '#ffd36b';
    ctx.stroke();
    if (progress > 0) {
        ctx.beginPath();
        ctx.arc(s / 2, s / 2, s * 0.42, -Math.PI / 2, -Math.PI / 2 + progress * Math.PI * 2);
        ctx.lineWidth = s * 0.07;
        ctx.strokeStyle = '#ffffff';
        ctx.stroke();
    }
    ctx.fillStyle = '#ffffff';
    ctx.font = `600 ${s * 0.32}px -apple-system, "Segoe UI", Roboto, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(sprite.userData.number), s / 2, s / 2 + s * 0.02);
    sprite.material.map.needsUpdate = true;
}

function setMarkerProgress(sprite, progress) {
    const step = Math.round(progress * 24);
    if (sprite.userData.progressStep === step) return;
    sprite.userData.progressStep = step;
    drawMarker(sprite, step / 24);
}

// ── Ghost hull ───────────────────────────────────────────────────────────
//
// Built in the ship's own frame (x forward, y up from the keel, z to
// starboard, metres; x matches distance along the scanned wreck), then placed
// with the keel point and the forward, up and starboard directions measured
// from the scan, so it takes the wreck's list. The hull is sized from the
// registered dimensions. The deckhouse, wheelhouse, funnel, masts and towing
// gear follow the layout steam tugs of the period share; their sizes and
// positions are set in the data file and are indicative.

function makeGhost(g, renderer, gltfLoader, ar = false) {
    const group = new THREE.Group();
    group.name = 'ghost-as-built';
    const h = g.hull || {};
    const L = g.bow - g.stern;
    const halfBeam = g.beam / 2;
    const deckSide = h.deckAtSide ?? g.depth;
    const bulwark = h.bulwark ?? 0.85;
    const sheerBow = h.sheerBow ?? 1.2;
    const sheerStern = h.sheerStern ?? 0.4;
    const counter = h.counter ?? 2.5;          // round stern overhang aft of the sternpost
    const sternpost = g.stern + counter;
    const midship = g.stern + 0.45 * L;

    // Plan: a round stern (half circle about the half beam), parallel body,
    // and a bow whose length and fullness are set in the data (a higher
    // fullness keeps the beam further forward, as on a tug).
    const bowStart = g.bow - (h.bowLength ?? 0.42) * L;
    const bowFullness = h.bowFullness ?? 1.8;
    const breadth = (x) => {
        let f = 1;
        if (x < g.stern + halfBeam) f = Math.sqrt(Math.max(0, 1 - ((g.stern + halfBeam - x) / halfBeam) ** 2));
        else if (x > bowStart) f = 1 - ((x - bowStart) / (g.bow - bowStart)) ** bowFullness;
        return halfBeam * Math.max(f, 0.015);
    };

    // The wreck's list changes along its length and the hull has shifted a
    // little. g.twist gives, at stations along the hull, the change in list
    // (degrees, more to port is positive) and the shift (up and starboard,
    // metres) from the overall placement. Everything is bent to follow it.
    const twist = g.twist;
    const twistAt = (x) => {
        if (!twist?.at?.length) return [0, 0, 0];
        const at = twist.at;
        let i = 0;
        while (i < at.length - 2 && x > at[i + 1]) i++;
        const t = THREE.MathUtils.clamp((x - at[i]) / (at[i + 1] - at[i] || 1), 0, 1);
        const lerp = (arr) => arr[i] + (arr[i + 1] - arr[i]) * t;
        return [THREE.MathUtils.degToRad(lerp(twist.roll)), lerp(twist.up), lerp(twist.starboard)];
    };
    const warp = (arr) => {
        for (let k = 0; k < arr.length; k += 3) {
            const [d, du, ds] = twistAt(arr[k]);
            if (!d && !du && !ds) continue;
            const y = arr[k + 1], z = arr[k + 2], cos = Math.cos(d), sin = Math.sin(d);
            arr[k + 1] = du + y * cos + z * sin;
            arr[k + 2] = ds - y * sin + z * cos;
        }
        return arr;
    };
    // Deck at side with sheer rising to both ends, more at the bow.
    const mainDeck = (x) => deckSide + (x > midship
        ? sheerBow * ((x - midship) / (g.bow - midship)) ** 2
        : sheerStern * ((midship - x) / (midship - g.stern)) ** 2);
    // Raised decks: a raised quarterdeck or poop aft, a forecastle forward
    // (hull.raised: from, to, height above the main deck). The shell plating
    // runs up to them and they step down at their breaks.
    const raised = h.raised || [];
    const raisedAt = (x) => raised.find((r) => x >= r.from && x <= r.to);
    const deck = (x) => mainDeck(x) + (raisedAt(x)?.height ?? 0);
    // Stern of a single screw steamer: the hull runs aft to a thin
    // propeller post; aft of it is the open aperture for the propeller, then
    // the rudder hung on the sternpost, all under the counter, which
    // overhangs to the round stern. The keel runs on under the aperture as
    // the sole piece. The forefoot rounds up into a near plumb stem.
    const aperture = h.aperture ?? 1.5;            // propeller post to sternpost
    const propPost = sternpost + aperture;
    const counterBottom = h.counterBottom ?? 3.0;  // underside of the counter above the keel
    const run = h.run ?? 7;                        // length over which the lower hull fines to the propeller post
    const forefoot = 3.5;
    const bottom = (x) => {
        if (x < sternpost) {
            const k = (sternpost - x) / (sternpost - g.stern);
            return counterBottom + (deck(x) - 0.35 - counterBottom) * (1 - Math.sqrt(Math.max(0, 1 - k * k)));
        }
        if (x < propPost) return counterBottom;
        if (x > g.bow - forefoot) return deck(x) * (1 - Math.sqrt(Math.max(0, 1 - ((x - (g.bow - forefoot)) / forefoot) ** 2)));
        return 0;
    };
    // The lower hull fines away towards the propeller post below the counter.
    const smooth = (t) => { t = THREE.MathUtils.clamp(t, 0, 1); return t * t * (3 - 2 * t); };
    const runFactor = (x, y) => {
        if (x < propPost || x > propPost + run) return 1;
        const f = 0.04 + 0.96 * smooth((x - propPost) / run);
        return f + (1 - f) * smooth((y - (counterBottom - 1.2)) / 1.2);
    };
    // Section: rounded bilge low down, wall sided above.
    const section = (eta) => (eta < 0.42 ? Math.pow(1 - Math.pow(1 - eta / 0.42, 2.2), 1 / 2.2) : 1);

    // Stations: evenly spaced, plus either side of the propeller post so
    // the aperture has a clean edge.
    const XS = [];
    for (let i = 0; i <= 80; i++) XS.push(g.stern + (i / 80) * L);
    XS.push(propPost - 0.002, propPost + 0.002, sternpost);
    for (const r of raised) for (const b of [r.from, r.to]) if (b > g.stern + 0.01 && b < g.bow - 0.01) XS.push(b - 0.002, b + 0.002);
    XS.sort((a, b) => a - b);
    const STATIONS = XS.length - 1;
    const ROWS = 16;
    const xAt = (i) => XS[i];
    const hullPoint = (x, side, eta) => {
        const yb = bottom(x);
        const y = yb + (deck(x) - yb) * eta;
        return [x, y, side * breadth(x) * section(eta) * runFactor(x, y)];
    };

    // ── Surfaces ──────────────────────────────────────────────────────
    // Painted, planked and varnished materials with textures drawn in the
    // browser. UVs are in metres in the ship's frame, set before the twist
    // is applied, so paint lines (the waterline, plating seams) stay level
    // with the ship.
    const mats = shipMaterials(h.waterline ?? 2.9, g.colours || {}, g.name?.text || 'EURO');
    const meshes = [];
    const fadeHooks = [];   // extra things to fade with the reconstruction (the lamp's light)
    const shipGroup = new THREE.Group();
    const addMesh = (geo, material, uv = 'box') => {
        if (uv === 'box') boxUV(geo);
        warp(geo.attributes.position.array);
        geo.computeVertexNormals();
        const mesh = new THREE.Mesh(geo, material);
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.raycast = () => {};
        meshes.push(mesh);
        return mesh;
    };
    const gridGeo = (rows, point, uvOf) => {
        const pos = [], uv = [], idx = [];
        for (let i = 0; i <= STATIONS; i++) {
            for (let j = 0; j < rows; j++) {
                const p = point(xAt(i), j);
                pos.push(...p);
                uv.push(...uvOf(p));
            }
        }
        for (let i = 0; i < STATIONS; i++) {
            for (let j = 0; j < rows - 1; j++) {
                const q = i * rows + j;
                idx.push(q, q + rows, q + 1, q + 1, q + rows, q + rows + 1);
            }
        }
        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
        geo.setIndex(idx);
        return geo;
    };
    const sideUV = (p) => [p[0], p[1]];

    // Shell: port deck edge, round the keel, starboard deck edge; then the
    // bulwarks and the deck.
    const cols = ROWS * 2 + 1;
    addMesh(gridGeo(cols, (x, j) => {
        const side = j < ROWS ? -1 : 1;
        return hullPoint(x, side, j < ROWS ? 1 - j / ROWS : (j - ROWS) / ROWS);
    }, sideUV), mats.hull, 'given');
    const bulwarkAt = (x) => { const r = raisedAt(x); return r ? (r.bulwark ?? 0.12) : bulwark; };
    for (const side of [-1, 1]) {
        addMesh(gridGeo(2, (x, j) => [x, deck(x) + j * bulwarkAt(x), side * breadth(x)], sideUV), mats.hull, 'given');
    }
    addMesh(gridGeo(2, (x, j) => [x, deck(x), (j ? 1 : -1) * breadth(x)], (p) => [p[0], p[2]]), mats.deck, 'given');

    // Round bars between two points, and tubes along a run of points.
    const up = new THREE.Vector3(0, 1, 0);
    const bar = (a, b, radius, material, sides = 8) => {
        const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b);
        const dir = B.clone().sub(A);
        const geo = new THREE.CylinderGeometry(radius, radius, dir.length(), sides, 1, false);
        geo.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(up, dir.clone().normalize()));
        geo.translate((A.x + B.x) / 2, (A.y + B.y) / 2, (A.z + B.z) / 2);
        return addMesh(geo, material);
    };
    const tube = (pts, radius, material, segments = 64) => {
        const curve = new THREE.CatmullRomCurve3(pts.map((q) => new THREE.Vector3(...q)));
        return addMesh(new THREE.TubeGeometry(curve, segments, radius, 8, false), material);
    };
    const along = (fn) => { const pts = []; for (let i = 0; i <= STATIONS; i += 2) pts.push(fn(xAt(i))); return pts; };

    // Rubbing strake at deck level and a timber cap rail on the bulwarks.
    for (const side of [-1, 1]) {
        tube(along((x) => [x, deck(x) - 0.12, side * (breadth(x) + 0.07)]), 0.11, mats.rubbing || mats.blackSteel, 160);
        tube(along((x) => [x, deck(x) + bulwarkAt(x) + 0.03, side * breadth(x)]), 0.06, mats.weatheredTimber, 160);
    }

    // Her name on both bows.
    const nameAt = g.name?.at ?? g.bow - 3.2, nameY = g.name?.height ?? -0.55;
    for (const side of [-1, 1]) {
        const slope = (breadth(nameAt + 0.1) - breadth(nameAt - 0.1)) / 0.2;
        const plane = new THREE.PlaneGeometry(2.6 * (mats.name.map.image.width / 512), 0.65);
        // Face out from the hull side as it narrows towards the stem.
        plane.rotateY(side > 0 ? -Math.atan(slope) : Math.PI + Math.atan(slope));
        plane.translate(nameAt, deck(nameAt) + nameY, side * (breadth(nameAt) + 0.03));
        addMesh(plane, mats.name, 'given');
    }

    const box = (x0, x1, y0, height, width, material) => {
        const geo = new THREE.BoxGeometry(x1 - x0, height, width);
        geo.translate((x0 + x1) / 2, y0 + height / 2, 0);
        return addMesh(geo, material);
    };

    // A ship's boat in chocks on a deckhouse roof, with radial davits.
    const shipsBoat = (b, top, hostWidth) => {
        const geo = new THREE.SphereGeometry(1, 28, 10, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2);
        geo.scale(b.length / 2, 0.75, (b.beam ?? 1.6) / 2);
        const bz = b.z ?? 0;
        geo.translate(b.at, top + 1.0, bz);
        addMesh(geo, mats.boat);
        const rim = new THREE.TorusGeometry(1, 0.05, 6, 40);
        rim.rotateX(Math.PI / 2);
        rim.scale(b.length / 2, 1, (b.beam ?? 1.6) / 2);
        rim.translate(b.at, top + 1.0, bz);
        addMesh(rim, mats.weatheredTimber);
        if (b.cover) {
            // Canvas cover over the boat, ridged on its strongbacks.
            const cover = new THREE.SphereGeometry(1, 28, 8, 0, Math.PI * 2, 0, Math.PI / 2);
            cover.scale(b.length / 2, 0.35, (b.beam ?? 1.6) / 2 + 0.03);
            addMesh(cover.translate(b.at, top + 1.0, bz), mats.canvas);
            for (let k = -2; k <= 2; k++) {
                const x = b.at + k * b.length * 0.17, half = ((b.beam ?? 1.6) / 2 + 0.05) * Math.sqrt(1 - (k * 0.34) ** 2);
                const arc = new THREE.TorusGeometry(1, 0.025, 6, 16, Math.PI).scale(half, 0.36 * Math.sqrt(1 - (k * 0.34) ** 2), 1).rotateY(Math.PI / 2);
                addMesh(arc.translate(x, top + 1.0, bz), mats.rope);
            }
        }
        for (const dx of [-b.length * 0.3, b.length * 0.3]) {
            const chock = new THREE.BoxGeometry(0.3, 0.45, (b.beam ?? 1.6) * 0.8).translate(b.at + dx, top + 0.225, bz);
            addMesh(chock, mats.weatheredTimber);
        }
        // Radial davits at each end, standing on the outboard side.
        if (b.davits) {
            const dh = b.davitHeight ?? 2.05;
            const sides = b.davits === 'both' ? [-1, 1] : [Math.sign(bz || 1)];
            for (const sd of sides) {
                const out = sd * (hostWidth / 2 - 0.15), reach = b.davits === 'both' ? bz + sd * 0.35 : bz;
                for (const dx of [-b.length / 2 + 0.25, b.length / 2 - 0.25]) {
                    const x = b.at + dx;
                    tube([[x, top, out], [x, top + dh * 0.7, out], [x, top + dh, out - sd * 0.3], [x, top + dh - 0.05, reach]], 0.06, mats.boat, 16);
                    bar([x, top + dh - 0.1, reach], [x, top + 1.25, reach], 0.008, mats.wire, 4);
                }
            }
        }
        // Thwarts.
        const bz2 = b.z ?? 0;
        for (let k = -1; k <= 1; k++) box(b.at + k * b.length * 0.25 - 0.1, b.at + k * b.length * 0.25 + 0.1, top + 0.72, 0.05, (b.beam ?? 1.6) * 0.85, mats.weatheredTimber).translateZ(bz2);
    };

    // Raised decks: a bulkhead at each break, and pipe rails on stanchions
    // round their edges (as drawn on the builder's plan).
    for (const r of raised) {
        for (const bx of [r.from, r.to]) {
            if (bx <= g.stern + 0.01 || bx >= g.bow - 0.01) continue;
            const low = mainDeck(bx);
            box(bx - 0.04, bx + 0.04, low - 0.05, r.height + 0.05, 2 * breadth(bx) - 0.04, mats.paint);
            // Rail across the break, with a gap for the ladder.
            for (const side of [-1, 1]) {
                const z0 = side * 0.6, z1 = side * (breadth(bx) - 0.1), y = low + r.height + 1.0, xr = bx + (bx === r.to ? -0.1 : 0.1);
                bar([xr, y, z0], [xr, y, z1], 0.025, mats.blackSteel, 6);
                bar([xr, y - 0.5, z0], [xr, y - 0.5, z1], 0.018, mats.blackSteel, 6);
                bar([xr, low + r.height, z0], [xr, y, z0], 0.025, mats.blackSteel, 6);
            }
            // Ladder down to the main deck on the centreline.
            const top = [bx, low + r.height, 0], dir = bx === r.to ? 1 : -1, foot = [bx + dir * r.height * 0.55, low, 0];
            for (const dz of [-0.3, 0.3]) bar([top[0], top[1] + 0.9, dz], [foot[0], foot[1], dz], 0.025, mats.blackSteel, 6);
            for (let k = 1; k < 8; k++) {
                const t = k / 8;
                bar([top[0] + (foot[0] - top[0]) * t, top[1] + (foot[1] - top[1]) * t, -0.3], [top[0] + (foot[0] - top[0]) * t, top[1] + (foot[1] - top[1]) * t, 0.3], 0.03, mats.weatheredTimber, 4);
            }
        }
        if (r.rails !== false) {
            const x0 = Math.max(r.from, g.stern + 0.3), x1 = Math.min(r.to, g.bow - 0.4);
            for (const side of [-1, 1]) {
                const edge = (x) => side * (breadth(x) - 0.05);
                const run = (dy) => { const pts = []; for (let k = 0; k <= 40; k++) { const x = x0 + (x1 - x0) * k / 40; pts.push([x, deck(x) + dy, edge(x)]); } return pts; };
                tube(run(1.0), 0.028, mats.blackSteel, 80);
                tube(run(0.65), 0.018, mats.blackSteel, 80);
                tube(run(0.33), 0.018, mats.blackSteel, 80);
                for (let x = x0; x <= x1 + 0.01; x += 1.4) bar([x, deck(x), edge(x)], [x, deck(x) + 1.02, edge(x)], 0.028, mats.blackSteel, 6);
            }
        }
    }
    // Portholes in the shell plating (hull.portholes: runs of from, to,
    // spacing and depth below the deck edge), brass rims facing out.
    for (const run of h.portholes || []) {
        for (let x = run.from; x <= run.to + 0.01; x += run.spacing ?? 1.6) {
            const slope = (breadth(x + 0.1) - breadth(x - 0.1)) / 0.2, y = deck(x) - (run.below ?? 0.6);
            for (const side of [-1, 1]) {
                const ang = side > 0 ? -Math.atan(slope) : Math.atan(slope);
                addMesh(new THREE.TorusGeometry(0.16, 0.035, 8, 20).rotateY(ang).translate(x, y, side * (breadth(x) + 0.015)), mats.brass);
                const glass = new THREE.CircleGeometry(0.14, 20);
                if (side < 0) glass.rotateY(Math.PI);
                addMesh(glass.rotateY(ang).translate(x, y, side * (breadth(x) + 0.012)), mats.glass);
            }
        }
    }
    // Anchors stowed in their hawse pipes on both bows (anchors: at, below
    // the deck edge): a dark rim round the pipe, a stockless anchor home in it.
    if (g.anchors) {
        const a = g.anchors, x = a.at, y = deck(x) - (a.below ?? 1.0), slope = (breadth(x + 0.1) - breadth(x - 0.1)) / 0.2;
        for (const side of [-1, 1]) {
            const ang = side > 0 ? -Math.atan(slope) : Math.atan(slope), z = side * (breadth(x) + 0.05);
            addMesh(new THREE.TorusGeometry(0.28, 0.08, 8, 20).rotateY(ang).translate(x, y, z), mats.blackSteel);
            const anchor = new THREE.Group();
            const shank = new THREE.CylinderGeometry(0.07, 0.08, 1.5, 10).translate(0, -0.75, 0);
            const crown = new THREE.BoxGeometry(0.9, 0.22, 0.2).translate(0, -1.5, 0);
            const flukeL = new THREE.BoxGeometry(0.16, 0.75, 0.32).rotateZ(0.35).translate(-0.34, -1.2, 0);
            const flukeR = new THREE.BoxGeometry(0.16, 0.75, 0.32).rotateZ(-0.35).translate(0.34, -1.2, 0);
            const parts = [shank, crown, flukeL, flukeR];
            // A stocked (Admiralty pattern) anchor has its stock across the
            // head of the shank, at right angles to the arms.
            if (a.stocked) parts.push(new THREE.CylinderGeometry(0.05, 0.05, 1.5, 8).rotateX(Math.PI / 2).translate(0, -0.08, 0));
            for (const geo of parts) addMesh(geo.rotateY(ang).translate(x - 0.15, y + 0.05, z + side * 0.12), mats.blackSteel);
        }
    }
    // Cargo hatches: coamings with tarpaulins battened down over the covers.
    for (const ht of g.hatches || []) {
        const base = deck((ht.from + ht.to) / 2), hh = ht.height ?? 0.7;
        box(ht.from, ht.to, base - 0.05, hh + 0.05, ht.width, mats.paint);
        box(ht.from + 0.03, ht.to - 0.03, base + hh, 0.08, ht.width - 0.06, mats.canvas);
        for (const side of [-1, 1]) box(ht.from, ht.to, base + hh - 0.22, 0.08, 0.04, mats.blackSteel).translateZ(side * (ht.width / 2 + 0.03));
        for (let x = ht.from + 0.6; x < ht.to - 0.3; x += 1.2) box(x - 0.04, x + 0.04, base + hh + 0.08, 0.025, ht.width - 0.05, mats.weatheredTimber);
    }

    // A strip that follows the deck's sheer: point(x, j) for j = 0 and 1.
    const sheerStrip = (x0, x1, point, material) => {
        const pos = [], uv = [], idx = [], n = Math.max(2, Math.ceil(Math.abs(x1 - x0) / 0.5));
        for (let i = 0; i <= n; i++) {
            const x = x0 + (x1 - x0) * i / n;
            for (let j = 0; j < 2; j++) { const p = point(x, j); pos.push(...p); uv.push(p[0], p[1] + p[2]); }
        }
        for (let i = 0; i < n; i++) { const q = i * 2; idx.push(q, q + 2, q + 1, q + 1, q + 2, q + 3); }
        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
        geo.setIndex(idx);
        return addMesh(geo, material, 'given');
    };

    // Hopper well (hopperWell: from, to, width, coaming): the open well
    // amidships that took the spoil, emptied through doors in the bottom.
    // It reads dark from above, inside a coaming that follows the sheer.
    if (g.hopperWell) {
        const hp = g.hopperWell, w2 = hp.width / 2, ch = hp.coaming ?? 0.5;
        sheerStrip(hp.from, hp.to, (x, j) => [x, deck(x) + 0.03, (j ? 1 : -1) * w2], mats.hold);
        for (const side of [-1, 1]) {
            for (const off of [0, 0.1]) sheerStrip(hp.from, hp.to, (x, j) => [x, deck(x) - 0.02 + j * (ch + 0.02), side * (w2 + off)], off ? mats.paint : mats.hold);
            sheerStrip(hp.from, hp.to, (x, j) => [x, deck(x) + ch, side * (w2 + j * 0.1)], mats.paint);
        }
        for (const x of [hp.from, hp.to]) {
            const out = x === hp.from ? -0.1 : 0.1;
            box(Math.min(x, x + out), Math.max(x, x + out), deck(x) - 0.02, ch + 0.02, hp.width + 0.2, mats.paint);
        }
    }

    // Gantry (gantry: archFrom, archTo, archRise, walkFrom, walkTo, walkHeight):
    // on hopper barges of the period, an arched girder on the centreline
    // spanning the hopper well, carrying the gear that worked the doors, and
    // a railed walkway along its top from the forecastle to the bridge.
    if (g.gantry) {
        const gt = g.gantry;
        const a0 = gt.archFrom, a1 = gt.archTo, rise = gt.archRise ?? 2.6, depthOf = gt.archDepth ?? 0.45;
        const walkY = deck((gt.walkFrom + gt.walkTo) / 2) + (gt.walkHeight ?? 2.8);
        const archTop = (x) => {
            if (x <= Math.min(a0, a1) || x >= Math.max(a0, a1)) return null;
            const u = (x - a0) / (a1 - a0), base = deck(a0) + (deck(a1) - deck(a0)) * u;
            return base + rise * Math.sqrt(Math.max(0, 1 - (2 * u - 1) ** 2));
        };
        const arc = (dy) => { const pts = []; for (let k = 0; k <= 48; k++) { const x = a0 + (a1 - a0) * k / 48; pts.push([x, (archTop(x) ?? deck(x)) - dy, 0]); } return pts; };
        // A plate girder: top and bottom flanges and a web between them.
        tube(arc(0), 0.09, mats.blackSteel, 96);
        tube(arc(depthOf), 0.07, mats.blackSteel, 96);
        for (const side of [-1, 1]) sheerStrip(a0, a1, (x, j) => [x, (archTop(x) ?? deck(x)) - (j ? 0 : depthOf), side * 0.04], mats.blackSteel);
        // The walkway: planks on cross beams, a rail each side.
        const ww = gt.walkWidth ?? 0.9;
        box(gt.walkTo, gt.walkFrom, walkY, 0.06, ww, mats.weatheredTimber);
        for (const side of [-1, 1]) {
            const z = side * (ww / 2);
            bar([gt.walkFrom, walkY + 1.05, z], [gt.walkTo, walkY + 1.05, z], 0.025, mats.blackSteel, 6);
            bar([gt.walkFrom, walkY + 0.55, z], [gt.walkTo, walkY + 0.55, z], 0.016, mats.blackSteel, 4);
            for (let x = gt.walkTo; x <= gt.walkFrom + 0.01; x += 0.9) bar([x, walkY, z], [x, walkY + 1.07, z], 0.018, mats.blackSteel, 4);
        }
        // Posts down to the arch where it is below, otherwise to the deck.
        const step = gt.postSpacing ?? 2.4, n = Math.round((gt.walkFrom - gt.walkTo) / step);
        for (let i = 0; i <= n; i++) {
            const x = gt.walkTo + (gt.walkFrom - gt.walkTo) * i / n, foot = archTop(x) ?? deck(x);
            box(x - 0.08, x + 0.08, walkY - 0.18, 0.18, ww + 0.1, mats.blackSteel);
            if (walkY - foot > 0.25) bar([x, foot, 0], [x, walkY - 0.18, 0], 0.07, mats.blackSteel, 8);
        }
    }

    // A breech-loading gun on a Vavasseur mounting (gun: at, z, train,
    // length, calibre, shield): a ring base bolted to the deck, a turntable
    // carrying two side cheeks with the inclined slide, and the gun on its
    // carriage. Trained ahead unless the data says otherwise.
    if (g.gun) {
        const gn = g.gun, gx = gn.at, gz = gn.z ?? 0, gy = deck(gx), train = THREE.MathUtils.degToRad(gn.train ?? 0);
        const len = gn.length ?? 4.3, bore = (gn.calibre ?? 0.152) / 2, axis = gn.height ?? 1.45;
        // Named so a finished model can swap the gun for a detailed one.
        const put = (geo, material, name = 'gun') => { const m = addMesh(geo.rotateY(train).translate(gx, gy, gz), material); m.name = name; return m; };
        put(new THREE.CylinderGeometry(1.25, 1.3, 0.22, 32).translate(0, 0.11, 0), mats.blackSteel, 'gun-ring');   // ring base
        for (let k = 0; k < 16; k++) {
            const a = (k / 16) * Math.PI * 2;
            put(new THREE.CylinderGeometry(0.045, 0.045, 0.08, 8).translate(Math.cos(a) * 1.15, 0.26, Math.sin(a) * 1.15), mats.iron);
        }
        put(new THREE.CylinderGeometry(1.05, 1.05, 0.2, 32).translate(0, 0.32, 0), mats.gunMetal);    // turntable
        // Side cheeks: the slide rises towards the rear.
        for (const side of [-1, 1]) {
            const shape = new THREE.Shape([new THREE.Vector2(-1.0, 0), new THREE.Vector2(0.9, 0), new THREE.Vector2(0.75, axis - 0.15), new THREE.Vector2(-0.7, axis + 0.15), new THREE.Vector2(-1.0, axis - 0.25)]);
            const cheek = new THREE.ExtrudeGeometry(shape, { depth: 0.08, bevelEnabled: false }).translate(0, 0.42, side * 0.42 - 0.04);
            put(cheek, mats.gunMetal);
        }
        put(new THREE.BoxGeometry(1.9, 0.12, 0.9).translate(-0.05, 0.48, 0), mats.gunMetal);
        // Barrel: a tapered chase, a reinforce over the breech and a swell at the muzzle.
        const tilt = THREE.MathUtils.degToRad(gn.elevation ?? 2);
        const barrelGeo = (geo) => geo.rotateZ(-Math.PI / 2).rotateZ(tilt).translate(-0.3, 0.42 + axis, 0);
        const muzzle = len * 0.68, breech = -len * 0.32;
        put(barrelGeo(new THREE.CylinderGeometry(bore * 1.7, bore * 2.4, muzzle - 0.2, 24).translate(0, (muzzle - 0.2) / 2 + 0.2, 0)), mats.gunMetal, 'gun-barrel');
        put(barrelGeo(new THREE.CylinderGeometry(bore * 3.2, bore * 3.2, 0.2 - breech, 24).translate(0, (breech + 0.2) / 2, 0)), mats.gunMetal);
        put(barrelGeo(new THREE.CylinderGeometry(bore * 2.05, bore * 1.75, 0.35, 24).translate(0, muzzle - 0.17, 0)), mats.gunMetal);
        put(barrelGeo(new THREE.CylinderGeometry(bore * 2.6, bore * 2.6, 0.14, 24).translate(0, breech - 0.04, 0)), mats.blackSteel);   // breech screw carrier
        put(new THREE.CylinderGeometry(0.11, 0.11, 0.98, 12).rotateX(Math.PI / 2).translate(-0.3, 0.42 + axis, 0), mats.blackSteel);   // trunnions
        if (gn.shield) {
            // A shield of curved plate across the front, with a roof plate.
            const sw = gn.shield.width ?? 2.4, sh = gn.shield.height ?? 1.7;
            const plate = new THREE.CylinderGeometry(2.2, 2.2, sh, 24, 1, true, Math.PI / 2 - sw / 4.4, sw / 2.2).translate(-1.55, 0.6 + sh / 2, 0);
            put(plate, mats.gunMetal);
            put(new THREE.CylinderGeometry(2.2, 2.2, 0.05, 24, 1, false, Math.PI / 2 - sw / 4.4, sw / 2.2).translate(-1.55, 0.6 + sh, 0), mats.gunMetal);
        }
    }

    // Engine and boiler casing, with the wheelhouse on its forward end.
    let casingTop = deckSide;
    if (g.casing) {
        const c = g.casing;
        const base = deck((c.from + c.to) / 2);
        if (!mats.deckhouse) {
            const t = new THREE.CanvasTexture(mats.deckhouseCanvas);
            t.wrapS = t.wrapT = THREE.RepeatWrapping;
            t.colorSpace = THREE.SRGBColorSpace;
            t.anisotropy = 8;
            t.repeat.set(1 / 4, 1 / (c.height + 0.3));
            t.offset.y = -(base - 0.3) / (c.height + 0.3);
            mats.deckhouse = new THREE.MeshStandardMaterial({ map: t, roughness: 0.7, metalness: 0.05, transparent: true, opacity: 0, side: THREE.DoubleSide });
        }
        box(c.from, c.to, base - 0.3, c.height + 0.3, c.width, mats.deckhouse);
        casingTop = base + c.height;
        // Brass portholes along both sides.
        for (let x = c.from + 1.2; c.portholeSpacing !== 0 && x < c.to - 0.6; x += c.portholeSpacing ?? 1.8) {
            for (const side of [-1, 1]) {
                const y = base + c.height * 0.6, z = side * (c.width / 2 + 0.02);
                const rim = new THREE.TorusGeometry(0.19, 0.035, 8, 20);
                rim.translate(x, y, z);
                addMesh(rim, mats.brass);
                const glass = new THREE.CircleGeometry(0.17, 20);
                if (side < 0) glass.rotateY(Math.PI);
                glass.translate(x, y, z);
                addMesh(glass, mats.glass);
            }
        }
        // Windows and doors on the deckhouse sides, from the data.
        for (const o of c.openings || []) {
            for (const side of o.sides || [1, -1]) {
                const z = side * (c.width / 2 + 0.012), outward = side;
                const w = o.width ?? (o.type === 'door' ? 0.75 : 0.6), hgt = o.height ?? (o.type === 'door' ? 1.75 : 0.5);
                const y0 = base + (o.type === 'door' ? 0.02 : c.height * 0.45);
                const frame = (x0, x1, ya, yb) => addMesh(new THREE.BoxGeometry(x1 - x0, yb - ya, 0.03).translate((x0 + x1) / 2, (ya + yb) / 2, z + outward * 0.005), mats.boat);
                const f = 0.05;
                frame(o.at - w / 2 - f, o.at + w / 2 + f, y0 + hgt, y0 + hgt + f);     // head
                if (o.type !== 'door') frame(o.at - w / 2 - f, o.at + w / 2 + f, y0 - f, y0); // sill
                frame(o.at - w / 2 - f, o.at - w / 2, y0, y0 + hgt);                    // jambs
                frame(o.at + w / 2, o.at + w / 2 + f, y0, y0 + hgt);
                const pane = new THREE.PlaneGeometry(w, hgt);
                if (side < 0) pane.rotateY(Math.PI);
                pane.translate(o.at, y0 + hgt / 2, z + outward * 0.003);
                if (o.type === 'door') {
                    addMesh(pane, mats.timber, 'given');
                    addMesh(new THREE.SphereGeometry(0.025, 10, 8).translate(o.at + w / 2 - 0.1, y0 + 0.95, z + outward * 0.03), mats.brass);
                    // A small light in the upper half of the door.
                    const light = new THREE.PlaneGeometry(w * 0.5, 0.35);
                    if (side < 0) light.rotateY(Math.PI);
                    addMesh(light.translate(o.at, y0 + 1.35, z + outward * 0.006), mats.glass, 'given');
                } else {
                    addMesh(pane, mats.glass, 'given');
                }
            }
        }
        // Engine room skylight: timber frame, glazed top.
        if (c.skylight) {
            const k = c.skylight;
            box(k.from, k.to, casingTop, 0.55, k.width ?? 1.8, mats.weatheredTimber);
            box(k.from + 0.08, k.to - 0.08, casingTop + 0.55, 0.04, (k.width ?? 1.8) - 0.16, mats.glass);
        }
        for (const b of [].concat(c.boat || [], c.boats || [])) shipsBoat(b, casingTop, c.width);
    }
    // Bridge house: a second tier on the casing, its roof the open bridge
    // around the wheelhouse, with a rail, and ladders down to the deck forward.
    let bridgeTop = casingTop;
    if (g.bridgeHouse) {
        const bh = g.bridgeHouse;
        box(bh.from, bh.to, casingTop - 0.05, bh.height + 0.05, bh.width, mats.deckhouse || mats.paint);
        bridgeTop = casingTop + bh.height;
        box(bh.from - 0.06, bh.to + 0.06, bridgeTop, 0.06, bh.width + 0.12, mats.deck);
        const hz = bh.width / 2 - 0.05, ry = bridgeTop + 1.0;
        const corners = [[bh.from, ry, -hz], [bh.to, ry, -hz], [bh.to, ry, hz], [bh.from, ry, hz]];
        for (let k = 0; k < 4; k++) {
            bar(corners[k], corners[(k + 1) % 4], 0.025, mats.blackSteel, 6);
            const [a, , za] = corners[k], [b2, , zb] = corners[(k + 1) % 4];
            const mid = [(a + b2) / 2, bridgeTop + 0.5, (za + zb) / 2], A = [a, bridgeTop + 0.5, za], B = [b2, bridgeTop + 0.5, zb];
            bar(A, B, 0.015, mats.blackSteel, 4);
            bar([mid[0], bridgeTop, mid[2]], [mid[0], ry, mid[2]], 0.02, mats.blackSteel, 6);
        }
        for (const [x, , z] of corners) bar([x, bridgeTop, z], [x, ry, z], 0.025, mats.blackSteel, 6);
        // Canvas dodger along the front rail.
        addMesh(new THREE.BoxGeometry(0.02, 0.9, bh.width - 0.1).translate(bh.to - 0.02, bridgeTop + 0.55, 0), mats.canvas || mats.boat);
        if (bh.ladders) {
            for (const side of [-1, 1]) {
                const z = side * (bh.width / 2 - 0.35), top = [bh.to - 0.2, bridgeTop, z];
                const footX = bh.to + (bridgeTop - deck(bh.to)) * 0.55, foot = [footX, deck(footX), z];
                for (const dz of [-0.25, 0.25]) bar([top[0], top[1] + 0.9, z + dz], [foot[0], foot[1], z + dz], 0.025, mats.blackSteel, 6);
                for (let k = 1; k < 12; k++) {
                    const t = k / 12, x = top[0] + (foot[0] - top[0]) * t, y = top[1] + (foot[1] - top[1]) * t;
                    bar([x, y, z - 0.25], [x, y, z + 0.25], 0.018, mats.blackSteel, 4);
                }
            }
        }
    }
    let roof = bridgeTop;
    let inside = null;
    if (g.wheelhouse) {
        const w = g.wheelhouse, hw = w.width / 2, floor = bridgeTop, t = 0.06;
        const H = w.height;
        roof = floor + H;
        const sill = floor + 1.05, head = floor + 1.78;
        // Panelled joinery for the walls, lined up with this floor, and a
        // reflection map of the lit wheelhouse for the brass, glass and varnish.
        Object.assign(mats, wheelhouseMaterials(renderer, mats, floor));
        // Wall materials per box face (+x, -x, +y, -y, +z, -z): painted like
        // the deckhouse outside, panelled inside.
        const wallMats = (outside) => [0, 1, 2, 3, 4, 5].map((i) => (i === outside ? mats.paint : mats.panelling));
        // A wall pierced by a row of windows. Runs along x (sides) or z (front).
        const windowWall = (fixed, from, to, panes, isFront) => {
            const len = to - from, mull = 0.09, pane = (len - mull * (panes + 1)) / panes;
            const outside = isFront ? 0 : (fixed > 0 ? 4 : 5);
            const piece = (a0, a1, y0, y1) => {
                const geo = isFront
                    ? new THREE.BoxGeometry(t, y1 - y0, a1 - a0).translate(fixed, (y0 + y1) / 2, (a0 + a1) / 2)
                    : new THREE.BoxGeometry(a1 - a0, y1 - y0, t).translate((a0 + a1) / 2, (y0 + y1) / 2, fixed);
                addMesh(geo, wallMats(outside));
            };
            piece(from, to, floor, sill);
            piece(from, to, head, roof);
            for (let k = 0; k <= panes; k++) {
                const a0 = from + k * (pane + mull);
                piece(a0, a0 + mull, sill, head);
                if (k < panes) {
                    const glass = new THREE.PlaneGeometry(pane, head - sill);
                    if (isFront) glass.rotateY(Math.PI / 2).translate(fixed, (sill + head) / 2, a0 + mull + pane / 2);
                    else glass.translate(a0 + mull + pane / 2, (sill + head) / 2, fixed);
                    addMesh(glass, mats.glass, 'given');
                }
            }
        };
        windowWall(w.to - t / 2, -hw, hw, Math.max(3, Math.round(w.width / 0.65)), true);
        for (const side of [-1, 1]) windowWall(side * (hw - t / 2), w.from, w.to, Math.max(2, Math.round((w.to - w.from) / 0.8)), false);
        // After wall with a doorway; the door stands open.
        const door = 0.38, doorTop = floor + 1.95, ax = w.from + t / 2;
        addMesh(new THREE.BoxGeometry(t, H, hw - door).translate(ax, floor + H / 2, -(hw + door) / 2), wallMats(1));
        addMesh(new THREE.BoxGeometry(t, H, hw - door).translate(ax, floor + H / 2, (hw + door) / 2), wallMats(1));
        addMesh(new THREE.BoxGeometry(t, roof - doorTop, door * 2).translate(ax, (doorTop + roof) / 2, 0), wallMats(1));
        // Door knob.
        addMesh(new THREE.SphereGeometry(0.03, 14, 10).translate(w.from - 0.03 - Math.sin(1.4) * (door * 2 - 0.12), floor + 1.0, door - Math.cos(1.4) * (door * 2 - 0.12) + 0.03), mats.brass);
        // Window sills inside, and deckhead beams.
        addMesh(new THREE.BoxGeometry(0.16, 0.035, w.width - 2 * t).translate(w.to - t - 0.08, sill + 0.0175, 0), mats.darkTimber);
        for (const side of [-1, 1]) addMesh(new THREE.BoxGeometry(w.to - w.from - 2 * t, 0.035, 0.16).translate((w.from + w.to) / 2, sill + 0.0175, side * (hw - t - 0.08)), mats.darkTimber);
        for (let k = 1; k <= 3; k++) {
            const bx = w.from + (k / 4) * (w.to - w.from);
            addMesh(new THREE.BoxGeometry(0.09, 0.11, w.width - 2 * t).translate(bx, roof - 0.055, 0), mats.deckhead);
        }
        // Hinged on the starboard side of the doorway, swung open aft.
        addMesh(new THREE.BoxGeometry(0.04, 1.93, door * 2 - 0.04).translate(0, 0, -(door - 0.02))
            .rotateY(1.4).translate(w.from - 0.03, floor + 0.98, door), mats.timber);
        // Floor, roof and ceiling.
        addMesh(new THREE.BoxGeometry(w.to - w.from - 2 * t, 0.05, w.width - 2 * t).translate((w.from + w.to) / 2, floor + 0.025, 0), mats.deck);
        box(w.from - 0.12, w.to + 0.12, roof, 0.1, w.width + 0.24, mats.deckhead);
        if (w.awning) {
            // Flat awning over the wheelhouse and the open bridge round it,
            // on stanchions from the bridge deck.
            const a = w.awning, aw = (a.width ?? w.width + 1.2) / 2, ay = roof + 0.1;
            box(a.from, a.to, ay, 0.06, aw * 2, mats.canvas || mats.boat);
            for (const x of [a.from + 0.1, a.to - 0.1]) for (const z of [-aw + 0.1, aw - 0.1]) bar([x, floor, z], [x, ay, z], 0.03, mats.blackSteel, 6);
        } else {
            // Open bridge rail on the roof.
            const r = roof + 0.1 + 0.95, corners = [[w.from, r, -hw], [w.to, r, -hw], [w.to, r, hw], [w.from, r, hw]];
            for (let k = 0; k < 4; k++) bar(corners[k], corners[(k + 1) % 4], 0.025, mats.boat, 6);
            for (const [x, , z] of corners) bar([x, roof + 0.1, z], [x, r, z], 0.025, mats.boat, 6);
        }

        inside = buildBridge({ w, hw, floor, roof, addMesh, bar, mats, fadeHooks, ship: () => shipGroup });
        inside.bounds = { x0: w.from - 0.2, x1: w.to + 0.2, y0: floor - 0.3, y1: roof + 0.3, z: hw + 0.2 };
    }

    // Open navigating bridge: a narrow platform right across the ship on
    // cross-braced trestles, with a rail, a canvas dodger, the wheel and
    // the binnacle, and a ladder up from the deck below.
    if (g.openBridge) {
        const ob = g.openBridge, mid = (ob.from + ob.to) / 2;
        const house = (g.deckhouses || []).find((d) => mid >= d.from && mid <= d.to);
        const base = house ? deck((house.from + house.to) / 2) + house.height : deck(mid);
        const top = base + ob.height, hw = (ob.width ?? 2 * breadth(mid)) / 2;
        box(ob.from, ob.to, top, 0.08, hw * 2, mats.deck);
        for (const z of [-hw + 0.3, -hw * 0.33, hw * 0.33, hw - 0.3]) {
            for (const x of [ob.from + 0.08, ob.to - 0.08]) bar([x, base, z], [x, top, z], 0.05, mats.blackSteel, 8);
            bar([ob.from + 0.08, base, z], [ob.to - 0.08, top, z], 0.025, mats.blackSteel, 6);
            bar([ob.to - 0.08, base, z], [ob.from + 0.08, top, z], 0.025, mats.blackSteel, 6);
        }
        const ry = top + 1.0, corners = [[ob.from, ry, -hw], [ob.to, ry, -hw], [ob.to, ry, hw], [ob.from, ry, hw]];
        for (let k = 0; k < 4; k++) { bar(corners[k], corners[(k + 1) % 4], 0.025, mats.blackSteel, 6); bar([corners[k][0], top + 0.5, corners[k][2]], [corners[(k + 1) % 4][0], top + 0.5, corners[(k + 1) % 4][2]], 0.015, mats.blackSteel, 4); }
        for (let z = -hw; z <= hw + 0.01; z += hw / 3) for (const x of [ob.from, ob.to]) bar([x, top, z], [x, ry, z], 0.022, mats.blackSteel, 6);
        addMesh(new THREE.BoxGeometry(0.02, 0.85, hw * 2 - 0.1).translate(ob.to + 0.03, top + 0.55, 0), mats.canvas);
        // Wheel and binnacle on the centreline.
        const wx = ob.from + 0.35;
        addMesh(new THREE.TorusGeometry(0.42, 0.035, 8, 28).rotateY(Math.PI / 2).translate(wx, top + 1.05, 0), mats.darkTimber);
        for (let k = 0; k < 8; k++) { const a = (k / 8) * Math.PI * 2; bar([wx, top + 1.05, 0], [wx, top + 1.05 + Math.sin(a) * 0.55, Math.cos(a) * 0.55], 0.02, mats.darkTimber, 5); }
        addMesh(new THREE.BoxGeometry(0.25, 0.9, 0.25).translate(wx - 0.15, top + 0.5, 0), mats.timber);
        addMesh(new THREE.CylinderGeometry(0.2, 0.2, 0.9, 14).translate(ob.to - 0.35, top + 0.5, 0), mats.timber);
        addMesh(new THREE.SphereGeometry(0.2, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2).translate(ob.to - 0.35, top + 0.95, 0), mats.brass);
        // Ladders up from the deckhouse roof (or the deck) each side.
        for (const side of [-1, 1]) {
            const z = side * (hw - 0.7), a = [ob.from, top, z], f = [ob.from - ob.height * 0.5, base, z];
            for (const dz of [-0.22, 0.22]) bar([a[0], a[1] + 0.9, z + dz], [f[0], f[1], z + dz], 0.022, mats.blackSteel, 6);
            for (let k = 1; k < 8; k++) { const t = k / 8; bar([a[0] + (f[0] - a[0]) * t, a[1] + (f[1] - a[1]) * t, z - 0.22], [a[0] + (f[0] - a[0]) * t, a[1] + (f[1] - a[1]) * t, z + 0.22], 0.018, mats.blackSteel, 4); }
        }
    }

    // Funnel over the boiler, raked aft, black topped.
    let funnelTop = roof;
    if (g.funnel) {
        const f = g.funnel;
        const rake = THREE.MathUtils.degToRad(f.rake ?? 6);
        const base = casingTop - 0.2;
        const length = deckSide + f.height - base;
        const geo = new THREE.CylinderGeometry(f.radius, f.radius, length, 32, 1, true);
        geo.translate(0, length / 2, 0);
        geo.rotateZ(rake);
        geo.translate(f.at, base, 0);
        addMesh(geo, mats.funnel, 'given');
        funnelTop = base + Math.cos(rake) * length;
        const lip = new THREE.TorusGeometry(f.radius, 0.05, 6, 32);
        lip.rotateX(Math.PI / 2);
        lip.rotateZ(rake);
        lip.translate(f.at - Math.sin(rake) * length, funnelTop, 0);
        addMesh(lip, mats.blackSteel);
        // Waste steam pipe up the after side, the whistle on the front.
        if (f.steamPipe !== false) {
            const px = f.at - f.radius - 0.16;
            bar([px, casingTop, 0], [px - Math.sin(rake) * length * 0.97, base + Math.cos(rake) * length * 0.97, 0], 0.08, mats.blackSteel, 12);
        }
        // Along the funnel at fraction t of its length, offset fore (+) or aft.
        const onFunnel = (t, ahead = 0, z = 0) => [f.at - Math.sin(rake) * length * t + ahead, base + Math.cos(rake) * length * t, z];
        if (f.whistle !== false) {
            // Steam pipe up the front of the funnel to the whistle near the top.
            const t = f.whistleAt ?? 0.84;
            const [wx, wy] = onFunnel(t, f.radius + 0.12);
            bar([f.at + f.radius + 0.12, casingTop, 0], [wx, wy - 0.25, 0], 0.035, mats.blackSteel, 8);
            addMesh(new THREE.CylinderGeometry(0.075, 0.075, 0.5, 14).translate(wx, wy, 0), mats.brass);
            addMesh(new THREE.SphereGeometry(0.085, 12, 8).translate(wx, wy + 0.28, 0), mats.brass);
            addMesh(new THREE.CylinderGeometry(0.03, 0.03, 0.12, 8).translate(wx, wy + 0.4, 0), mats.brass);
        }
        // Funnel guys: wire stays from a band near the top down to the
        // edges of the deckhouse roof, forward and aft on each side.
        if (f.guys) {
            const t = f.guyBand ?? 0.78;
            const [gx, gy] = onFunnel(t);
            addMesh(new THREE.TorusGeometry(f.radius + 0.02, 0.03, 6, 32).rotateX(Math.PI / 2).rotateZ(rake).translate(gx, gy, 0), mats.blackSteel);
            const edge = (g.casing?.width ?? 4) / 2 - 0.1;
            for (const side of [-1, 1]) {
                for (const dx of f.guys) {
                    bar([gx, gy, side * (f.radius + 0.02)], [f.at + dx, casingTop, side * edge], 0.012, mats.wire, 4);
                }
            }
        }
        // Cowl ventilators, mouths forward: from the data, or either side
        // abaft the funnel.
        const vents = g.vents || [-1, 1].map((side) => ({ at: f.at - (f.radius + 0.6), z: side * (f.radius + 0.25), height: 2.0 }));
        for (const v of vents) {
            const vh = v.height ?? 2.0, k = v.size ?? 1;
            const house = (g.deckhouses || []).find((d) => v.at >= d.from && v.at <= d.to);
            const vb = v.on === 'deck' ? deck(v.at) : v.on === 'house' && house ? deck((house.from + house.to) / 2) + house.height : casingTop;
            const pipe = new THREE.CylinderGeometry(0.2 * k, 0.2 * k, vh, 16, 1, true);
            pipe.translate(v.at, vb + vh / 2, v.z ?? 0);
            addMesh(pipe, mats.paint);
            const cowl = new THREE.CylinderGeometry(0.42 * k, 0.24 * k, 0.6 * k, 18, 1, true);
            cowl.rotateZ(Math.PI / 2);
            cowl.translate(v.at + 0.2 * k, vb + vh + 0.15 * k, v.z ?? 0);
            addMesh(cowl, mats.paint);
        }
    }

    // Masts with standing rigging. Schooner rig: a foremast and a mainmast.
    const masts = g.masts || [];
    const heads = [];
    masts.forEach((m) => {
        const base = deck(m.at), rk = THREE.MathUtils.degToRad(m.rake ?? 0);
        const along = (t) => [m.at - Math.sin(rk) * m.height * t, base + Math.cos(rk) * m.height * t, 0];
        heads.push(along(1));
        const geo = new THREE.CylinderGeometry(0.09, 0.16, m.height, 14, 1, true);
        geo.translate(0, m.height / 2, 0).rotateZ(rk).translate(m.at, base, 0);
        addMesh(geo, mats.mast);
        if (m.crosstrees !== false) {
            const ct = along(0.72);
            bar([ct[0], ct[1], -1.0], [ct[0], ct[1], 1.0], 0.05, mats.mast);   // crosstrees
        }
    });
    // Standing rigging, from the data where given: shrouds (to the rail
    // abaft the mast) with ratlines, backstays, forestays, a stay between
    // the mastheads and one from the mainmast to the funnel.
    const rail = (x, side) => [x, deck(x) + bulwark, side * breadth(x)];
    const wire = (A, B, r = 0.013) => bar(A, B, r, mats.wire, 4);
    const mastPoint = (k, t) => {
        const m = masts[k], rk = THREE.MathUtils.degToRad(m.rake ?? 0), base = deck(m.at);
        return [m.at - Math.sin(rk) * m.height * t, base + Math.cos(rk) * m.height * t, 0];
    };
    masts.forEach((m, k) => {
        const r = m.rigging || {};
        const hounds = mastPoint(k, r.hounds ?? 0.7);
        const head = heads[k];
        const shrouds = r.shrouds ?? [1.2];
        for (const side of [-1, 1]) {
            const feet = shrouds.map((dx) => rail(m.at - dx, side));
            for (const foot of feet) wire(hounds, foot);
            // Ratlines: rungs across the shrouds every 38 cm, as far up as
            // the shrouds go.
            if (r.ratlines && feet.length > 1) {
                for (let y = feet[0][1] + 0.5; y < hounds[1] - 0.4; y += 0.38) {
                    const pts = feet.map((foot) => {
                        const t = (y - foot[1]) / (hounds[1] - foot[1]);
                        return [foot[0] + (hounds[0] - foot[0]) * t, y, foot[2] + (hounds[2] - foot[2]) * t];
                    });
                    for (let i = 0; i < pts.length - 1; i++) bar(pts[i], pts[i + 1], 0.008, mats.rope, 4);
                }
            }
            for (const dx of r.backstays || []) wire(head, rail(m.at - dx, side));
        }
        for (const x of r.forestays || []) wire(x === 'stem' ? head : hounds, [g.bow, deck(g.bow) + bulwark, 0]);
        // Cargo derricks: booms heeled at the mast, topped up over the
        // hatch, each with its topping lift to the mast and a cargo block.
        for (const dk of m.derricks || []) {
            const dir = dk.toward === 'fore' ? 1 : -1, el = THREE.MathUtils.degToRad(dk.elevation ?? 50), sp = THREE.MathUtils.degToRad(dk.spread ?? 0);
            const heel = [m.at + dir * 0.35, deck(m.at) + (dk.heel ?? 2.0), 0];
            const L = dk.length ?? 9;
            const head = [heel[0] + dir * L * Math.cos(el) * Math.cos(sp), heel[1] + L * Math.sin(el), L * Math.cos(el) * Math.sin(sp)];
            const boom = new THREE.CylinderGeometry(0.09, 0.14, L, 12, 1, true);
            const A = new THREE.Vector3(...heel), B = new THREE.Vector3(...head), d = B.clone().sub(A);
            boom.translate(0, L / 2, 0).applyQuaternion(new THREE.Quaternion().setFromUnitVectors(up, d.clone().normalize())).translate(...heel);
            addMesh(boom, mats.mast);
            addMesh(new THREE.TorusGeometry(0.18, 0.05, 6, 14).translate(heel[0], heel[1], 0), mats.blackSteel);   // gooseneck band
            wire(head, mastPoint(k, r.hounds ?? 0.7), 0.014);
            // Cargo block and fall hanging from the head.
            addMesh(new THREE.BoxGeometry(0.16, 0.32, 0.12).translate(head[0], head[1] - 0.3, head[2]), mats.blackSteel);
            wire([head[0], head[1] - 0.45, head[2]], [head[0], head[1] - (dk.fall ?? 3.5), head[2]], 0.012);
            addMesh(new THREE.TorusGeometry(0.1, 0.025, 6, 12).translate(head[0], head[1] - (dk.fall ?? 3.5) - 0.1, head[2]), mats.blackSteel);
            wire([head[0], head[1] - 0.45, head[2]], [heel[0], deck(heel[0]) + 0.6, 0], 0.012);
        }
        // Masthead (steaming) light on the fore side of the mast.
        if (r.light) {
            const p = mastPoint(k, r.light);
            addMesh(new THREE.BoxGeometry(0.22, 0.32, 0.24).translate(p[0] + 0.2, p[1], 0), mats.blackSteel);
            addMesh(new THREE.CylinderGeometry(0.075, 0.075, 0.2, 12).translate(p[0] + 0.33, p[1], 0), mats.lampWhite);
            addMesh(new THREE.CylinderGeometry(0.1, 0.1, 0.04, 12).translate(p[0] + 0.25, p[1] + 0.18, 0), mats.blackSteel);
        }
    });
    if (masts.length) {
        const rig = g.rigging || {};
        if (masts.length > 1 && rig.triatic !== false) wire(heads[0], heads[masts.length - 1], 0.011);
        if (rig.mainToFunnel && g.funnel) {
            const f = g.funnel, rk = THREE.MathUtils.degToRad(f.rake ?? 0);
            const fBase = casingTop - 0.2, fLen = deckSide + f.height - fBase;
            const t = 0.82;
            const k = masts.length - 1, side = masts[k].at > f.at ? 1 : -1;
            wire(mastPoint(k, rig.mainToFunnel), [f.at - Math.sin(rk) * fLen * t + side * f.radius, fBase + Math.cos(rk) * fLen * t, 0], 0.011);
        }
    }

    // Navigation sidelights in their screens either side of the wheelhouse:
    // green to starboard, red to port.
    if (g.sidelights && g.wheelhouse) {
        const w = g.wheelhouse, bh = g.bridgeHouse;
        const x = bh ? bh.to - 0.6 : w.to - 0.35, y = bh ? bridgeTop + 1.35 : casingTop + w.height * 0.75;
        for (const side of [-1, 1]) {
            const z = side * (bh ? bh.width / 2 - 0.2 : w.width / 2 + 0.32);
            addMesh(new THREE.BoxGeometry(0.9, 0.5, 0.03).translate(x, y, z + side * 0.12), mats.paint);
            addMesh(new THREE.BoxGeometry(0.03, 0.5, 0.3).translate(x + 0.45, y, z), mats.paint);
            addMesh(new THREE.BoxGeometry(0.2, 0.28, 0.2).translate(x + 0.2, y, z), mats.blackSteel);
            addMesh(new THREE.CylinderGeometry(0.06, 0.06, 0.16, 10).rotateX(Math.PI / 2).translate(x + 0.2, y, z + side * 0.1), side > 0 ? mats.lampGreen : mats.lampRed);
            bar([x - 0.4, y - 0.25, z + side * 0.12], [x - 0.4, bh ? bridgeTop : casingTop, (bh ? z : w.width / 2 * side)], 0.02, mats.blackSteel, 6);
        }
    }

    // Spars stowed on deck (from the data: ends as [along, height above the
    // deck there, across]).
    for (const sp of g.spars || []) {
        const A = [sp.from[0], deck(sp.from[0]) + sp.from[1], sp.from[2] ?? 0];
        const B = [sp.to[0], deck(sp.to[0]) + sp.to[1], sp.to[2] ?? 0];
        bar(A, B, sp.radius ?? 0.09, mats.boat, 12);
    }

    // Lifebuoys on the sides of the deckhouse or the after casing.
    for (const lb of g.lifebuoys || []) {
        const host = lb.on === 'afterCasing' ? g.afterCasing : lb.on === 'bridgeHouse' ? g.bridgeHouse : g.casing;
        if (!host) continue;
        const hostBase = lb.on === 'bridgeHouse' ? casingTop : deck((host.from + host.to) / 2);
        for (const side of lb.sides || [1, -1]) {
            const ring = new THREE.TorusGeometry(0.31, 0.07, 10, 28);
            ring.translate(lb.at, hostBase + (lb.height ?? host.height * 0.55), side * (host.width / 2 + 0.08));
            addMesh(ring, mats.boat);
        }
    }

    // Small deckhouses on deck (a forecastle house round the foremast),
    // with brass portholes.
    for (const d of g.deckhouses || []) {
        const base = deck((d.from + d.to) / 2);
        box(d.from, d.to, base - 0.3, d.height + 0.3, d.width, mats.deckhouse || mats.paint);
        box(d.from - 0.05, d.to + 0.05, base + d.height, 0.06, d.width + 0.1, mats.deck);
        const roofY = base + d.height + 0.06;
        for (const b of d.boats || []) shipsBoat(b, roofY, d.width);
        if (d.roofRail) {
            // Boat deck rail round the roof, on stanchions.
            const hz = d.width / 2 - 0.05, cs = [[d.from, -hz], [d.to, -hz], [d.to, hz], [d.from, hz]];
            for (let k = 0; k < 4; k++) {
                const [x0, z0] = cs[k], [x1, z1] = cs[(k + 1) % 4];
                bar([x0, roofY + 1.0, z0], [x1, roofY + 1.0, z1], 0.025, mats.boat, 6);
                bar([x0, roofY + 0.5, z0], [x1, roofY + 0.5, z1], 0.016, mats.boat, 4);
                const n = Math.max(1, Math.round(Math.hypot(x1 - x0, z1 - z0) / 1.3));
                for (let i = 0; i <= n; i++) bar([x0 + (x1 - x0) * i / n, roofY, z0 + (z1 - z0) * i / n], [x0 + (x1 - x0) * i / n, roofY + 1.02, z0 + (z1 - z0) * i / n], 0.022, mats.boat, 6);
            }
        }
        for (const x of d.lifebuoys || []) {
            for (const side of [-1, 1]) addMesh(new THREE.TorusGeometry(0.31, 0.07, 10, 28).translate(x, roofY + 0.62, side * (d.width / 2 + 0.02)), mats.boat);
        }
        for (const x of d.portholes || []) {
            for (const side of [-1, 1]) {
                const y = base + d.height * 0.6, z = side * (d.width / 2 + 0.02);
                addMesh(new THREE.TorusGeometry(0.17, 0.035, 8, 20).translate(x, y, z), mats.brass);
                const glass = new THREE.CircleGeometry(0.15, 20);
                if (side < 0) glass.rotateY(Math.PI);
                addMesh(glass.translate(x, y, z), mats.glass);
            }
        }
    }
    // Anchor windlass on the foredeck: barrel, gypsies and side frames.
    if (g.windlass) {
        const x = g.windlass.at, y = deck(x) + 0.55, wz = Math.min(1.6, breadth(x) - 0.6);
        addMesh(new THREE.CylinderGeometry(0.22, 0.22, wz * 2, 18).rotateX(Math.PI / 2).translate(x, y, 0), mats.blackSteel);
        for (const side of [-1, 1]) {
            addMesh(new THREE.CylinderGeometry(0.36, 0.36, 0.22, 18).rotateX(Math.PI / 2).translate(x, y, side * wz * 0.55), mats.iron);
            addMesh(new THREE.BoxGeometry(0.7, 0.8, 0.1).translate(x, deck(x) + 0.4, side * wz * 0.85), mats.blackSteel);
            // Cable from the gypsy forward to the hawse pipe.
            bar([x + 0.3, y - 0.2, side * wz * 0.55], [x + 2.6, deck(x + 2.6) + 0.05, side * Math.min(wz, breadth(x + 2.6) - 0.5)], 0.05, mats.iron, 6);
        }
    }

    // ── Towing gear ─────────────────────────────────────────────────
    // As on British-built steam tugs of the period: the towing hook sits
    // amidships, just abaft the funnel on the after end of the deckhouse, so
    // the tug pivots about her middle under tow and a sideways pull is less
    // likely to drag her over. Aft of it the deck is kept clear for the tow
    // rope to sweep from side to side: only the low engine room casing and
    // skylight, under arched towing bows that carry the rope clear of them
    // and of the steering gear.
    if (g.afterCasing) {
        const c = g.afterCasing;
        const base = deck((c.from + c.to) / 2);
        box(c.from, c.to, base - 0.3, c.height + 0.3, c.width, mats.paint);
        if (c.skylight) {
            const k = c.skylight, top = base + c.height;
            box(k.from, k.to, top, 0.42, k.width ?? 1.8, mats.weatheredTimber);
            // Glazed lights pitched like a roof.
            for (const side of [-1, 1]) {
                const pane = new THREE.PlaneGeometry(k.to - k.from - 0.1, (k.width ?? 1.8) / 2 + 0.05);
                pane.rotateX(-Math.PI / 2 + side * 0.32).translate((k.from + k.to) / 2, top + 0.42 + 0.12, side * (k.width ?? 1.8) / 4);
                addMesh(pane, mats.glass, 'given');
            }
        }
    }
    const hook = g.towingHook;
    if (hook) {
        const y = deck(hook.at) + hook.height, x = hook.at;
        // Towing beam across the after end of the deckhouse, with a plate.
        addMesh(new THREE.BoxGeometry(0.3, 0.32, (g.casing?.width ?? 4) - 0.3).translate(x + 0.1, y, 0), mats.blackSteel);
        addMesh(new THREE.BoxGeometry(0.22, 0.5, 0.36).translate(x - 0.05, y, 0), mats.blackSteel);
        // Spring buffer and shank, then the slip hook, pointing aft.
        addMesh(new THREE.CylinderGeometry(0.11, 0.11, 0.45, 16).rotateZ(Math.PI / 2).translate(x - 0.38, y, 0), mats.blackSteel);
        for (let k = 0; k < 6; k++) {
            addMesh(new THREE.TorusGeometry(0.115, 0.018, 6, 16).rotateY(Math.PI / 2).translate(x - 0.2 - k * 0.07, y, 0), mats.iron);
        }
        bar([x - 0.6, y, 0], [x - 1.05, y, 0], 0.045, mats.blackSteel, 10);
        const curve = new THREE.TorusGeometry(0.16, 0.05, 10, 20, Math.PI * 1.35);
        curve.rotateZ(Math.PI * 0.85).translate(x - 1.2, y - 0.02, 0);
        addMesh(curve, mats.blackSteel);
        addMesh(new THREE.SphereGeometry(0.06, 10, 8).translate(x - 1.05, y, 0), mats.blackSteel);   // release toggle
    }
    // Towing bows: arched beams from bulwark to bulwark over the after deck.
    for (const x of g.towingArches || []) {
        const hw = breadth(x) - 0.1, rail = deck(x) + bulwark, top = deck(x) + (g.towingArchHeight ?? 1.9);
        const pts = [];
        for (let k = 0; k <= 20; k++) {
            const a = Math.PI * (k / 20);
            pts.push([x, rail + (top - rail) * Math.sin(a), -hw * Math.cos(a)]);
        }
        tube(pts, 0.085, mats.blackSteel, 40);
        for (const side of [-1, 1]) bar([x, deck(x), side * hw], [x, rail + 0.05, side * hw], 0.07, mats.blackSteel, 10);
    }
    // Bitts: pairs of bollards for mooring and making fast.
    const bollards = (x, z) => {
        for (const dx of [-0.32, 0.32]) {
            addMesh(new THREE.CylinderGeometry(0.15, 0.17, 0.75, 16).translate(x + dx, deck(x) + 0.375, z), mats.blackSteel);
            addMesh(new THREE.CylinderGeometry(0.22, 0.22, 0.05, 16).translate(x + dx, deck(x) + 0.77, z), mats.blackSteel);
        }
        addMesh(new THREE.BoxGeometry(1.0, 0.08, 0.42).translate(x, deck(x) + 0.04, z), mats.blackSteel);
    };
    for (const b of g.bitts || []) bollards(b, 0);

    // Fenders: a rope pudding round the stem, and rope fenders hung over
    // the bow on short lanyards.
    if (g.fenders?.bow) {
        // A horseshoe of thick rope over the stem, about a metre and a half
        // along each bow, standing just off the plating.
        const pts = [];
        const bf = typeof g.fenders.bow === 'object' ? g.fenders.bow : {};
        const r = bf.radius ?? 0.2, len = bf.length ?? 1.7, drop = bf.drop ?? 0.35;
        if (!bf.stem) {
            for (let k = -16; k <= 16; k++) {
                const u = k / 16, a = Math.abs(u);
                const x = g.bow + r - len * a ** 1.6;
                const z = Math.sign(u) * (breadth(Math.min(x, g.bow)) + r * 0.9) * Math.min(1, a * 4);
                pts.push([x, deck(Math.min(x, g.bow)) - drop - 0.1 * a, z]);
            }
            tube(pts, r, mats.rope, 96);
        } else {
            // A big woven rope pudding: a lumpy mass hung over the stem, and
            // a sausage of rope along each bow, drooping a little, as in the
            // photographs. Built from overlapping knobs so it reads as rope.
            const random = seededRandom(77);
            const knob = (x, y, z, rad) => addMesh(new THREE.IcosahedronGeometry(rad, 2)
                .scale(1 + (random() - 0.5) * 0.25, 1 + (random() - 0.5) * 0.25, 1 + (random() - 0.5) * 0.25)
                .translate(x, y, z), mats.fender || mats.rope);
            const top = deck(g.bow) - drop;
            for (let k = 0; k <= 5; k++) knob(g.bow + bf.stem * 0.35, top - k * bf.stem * 0.32, 0, bf.stem * (1 - k * 0.08));
            for (const side of [-1, 1]) {
                for (let k = 1; k <= 22; k++) {
                    const t = k / 22, x = g.bow - len * t;
                    const z = side * (breadth(x) + r * 0.75);
                    knob(x, deck(x) - drop - 0.25 * Math.sin(Math.PI * t) - 0.15 * (1 - t), z, r * (1.25 - 0.35 * t));
                }
            }
        }
    }
    for (const x of g.fenders?.hanging || []) {
        for (const side of [-1, 1]) {
            const z = side * (breadth(x) + 0.16), top = deck(x) + bulwark;
            const fender = new THREE.CapsuleGeometry(0.13, 0.42, 6, 14).translate(x, deck(x) - 0.45, z);
            addMesh(fender, mats.rope);
            bar([x, top, side * breadth(x)], [x, deck(x) - 0.15, z], 0.015, mats.rope, 4);
        }
    }
    for (const q of g.quarterBitts || []) for (const side of [-1, 1]) bollards(q, side * (breadth(q) - 0.7));

    // Steering quadrant on the rudder head, on deck at the stern, worked by
    // rods and chains led forward along the sides from the wheelhouse.
    if (g.steering?.quadrant) {
        const qx = sternpost, qy = deck(qx) + 0.3, qr = g.steering.radius ?? 1.0, span = 0.75;
        addMesh(new THREE.CylinderGeometry(0.12, 0.12, 0.55, 14).translate(qx, deck(qx) + 0.25, 0), mats.iron);   // rudder head
        const sector = new THREE.CircleGeometry(qr, 20, Math.PI - span, span * 2);
        sector.rotateX(-Math.PI / 2).translate(qx, qy, 0);
        addMesh(sector, mats.iron);
        const rim = new THREE.TorusGeometry(qr, 0.045, 8, 20, span * 2);
        rim.rotateZ(Math.PI - span).rotateX(-Math.PI / 2).translate(qx, qy, 0);
        addMesh(rim, mats.iron);
        const toX = g.casing?.from ?? g.afterCasing?.to ?? qx + 10;
        for (const side of [-1, 1]) {
            const end = [qx - Math.cos(span) * qr, qy, side * Math.sin(span) * qr];
            const lead = [qx + 1.2, deck(qx + 1.2) + 0.2, side * (breadth(qx + 1.2) - 0.35)];
            bar(end, lead, 0.022, mats.wire, 6);
            bar(lead, [toX, deck(toX) + 0.2, side * (breadth(toX) - 0.35)], 0.022, mats.wire, 6);
        }
    }

    // Rudder on the sternpost, propeller in the aperture, sole piece below.
    if (h.rudder !== false) {
        const rudderLength = h.rudderLength ?? 1.2;
        box(sternpost - rudderLength, sternpost, 0.25, counterBottom - 0.35, 0.14, mats.hull);
        box(sternpost - rudderLength - 0.3, propPost, 0, 0.2, 0.2, mats.hull);
        const px = (propPost + sternpost) / 2;
        const py = counterBottom / 2 + 0.1;
        const radius = h.propRadius ?? Math.min(1.25, counterBottom / 2 - 0.2);
        const hub = new THREE.CylinderGeometry(0.22, 0.22, 0.5, 16);
        hub.rotateZ(Math.PI / 2);
        hub.translate(px, py, 0);
        addMesh(hub, mats.bronze);
        for (let k = 0; k < 4; k++) {
            const blade = new THREE.CircleGeometry(1, 20);
            blade.scale(radius * 0.42, 0.3, 1);
            blade.translate(radius * 0.55, 0, 0);
            blade.rotateX(0.35);                       // pitch
            blade.rotateZ(Math.PI / 4 + (k * Math.PI) / 2);
            blade.rotateY(Math.PI / 2);
            blade.translate(px, py, 0);
            addMesh(blade, mats.bronze);
        }
    }

    const label = makeTextSprite(g.label || 'As built, indicative');
    label.position.fromArray(warp([g.funnel ? g.funnel.at : 0, Math.max(funnelTop, roof) + 1.4, 0]));

    const ship = shipGroup;
    ship.add(...meshes, label);

    // Ship frame to model coordinates.
    const forward = new THREE.Vector3().fromArray(g.forward).normalize();
    const shipUp = new THREE.Vector3().fromArray(g.up).normalize();
    const starboard = new THREE.Vector3().fromArray(g.starboard).normalize();
    ship.matrixAutoUpdate = false;
    ship.matrix.makeBasis(forward, shipUp, starboard).setPosition(new THREE.Vector3().fromArray(g.keel));
    group.add(ship);
    group.visible = false;

    applyExteriorEnvironment(mats, renderer);
    const materials = Object.values(mats).filter((m) => m?.isMaterial);

    // A finished model (g.model): the same ship, weathered and with its light
    // baked into its textures in Blender, so it is lit like the scan. It
    // replaces the shapes built here once it has loaded; until then, or if it
    // fails, the built ship shows. Its parts are in the ship's frame.
    let opacity = 0;
    const seeThrough = new Set();
    // The AR page takes the lighter copy (g.arModel) when there is one.
    const modelUrl = (ar && g.arModel) || g.model;
    if (modelUrl && gltfLoader) {
        // Reflections for a model with metal and gloss in its materials
        // (g.modelReflections, 0 to 1); a model with its light baked in has none.
        const env = g.modelReflections ? exteriorEnvironment(renderer) : null;
        gltfLoader.loadAsync(modelUrl).then((gltf) => {
            const model = gltf.scene;
            model.name = 'ghost-model';
            model.traverse((o) => {
                if (!o.isMesh) return;
                o.raycast = () => {};
                const m = o.material;
                m.side = THREE.DoubleSide;
                if (env && !m.envMap) { m.envMap = env; m.envMapIntensity = g.modelReflections; m.needsUpdate = true; }
                if (m.transparent && !m.alphaTest) { seeThrough.add(m); m.userData.fullOpacity = m.opacity; m.depthWrite = false; }
                if (!materials.includes(m)) materials.push(m);
            });
            for (const c of [...ship.children]) if (c !== label) c.visible = false;
            ship.add(model);
            setOpacity(opacity);
        }).catch((err) => console.warn('Reconstruction model failed to load; using the built one.', err));
    }
    function setOpacity(o) {
        opacity = o;
        // Blend while fading; fully opaque (and correctly depth sorted)
        // once it is all the way in.
        const opaque = o >= 0.999;
        for (const m of materials) {
            if (m === mats.glass) { m.opacity = 0.18 * o; continue; }   // glass stays see-through
            if (seeThrough.has(m)) { m.opacity = m.userData.fullOpacity * o; continue; }
            if (m.transparent === opaque) { m.transparent = !opaque; m.needsUpdate = true; }
            m.opacity = o;
        }
        label.material.opacity = o;
        for (const hook of fadeHooks) hook(o);
    }
    // Ship frame (metres, before the twist) to the model's coordinates.
    const toModel = (p) => new THREE.Vector3().fromArray(warp([...p])).applyMatrix4(ship.matrix);
    const fromModel = (v) => v.clone().applyMatrix4(ship.matrix.clone().invert());
    return {
        group,
        toModel,
        fromModel,
        inside,
        frame: { forward, up: shipUp, starboard },
        setOpacity
    };
}

// UVs in metres from each vertex's position, projected along its main
// normal direction: sides get (along, up), tops get (along, across).
function boxUV(geo) {
    if (!geo.attributes.normal) geo.computeVertexNormals();
    const p = geo.attributes.position, n = geo.attributes.normal;
    const uv = new Float32Array(p.count * 2);
    for (let i = 0; i < p.count; i++) {
        const ax = Math.abs(n.getX(i)), ay = Math.abs(n.getY(i)), az = Math.abs(n.getZ(i));
        if (ax >= ay && ax >= az) { uv[i * 2] = p.getZ(i); uv[i * 2 + 1] = p.getY(i); }
        else if (ay >= az) { uv[i * 2] = p.getX(i); uv[i * 2 + 1] = p.getZ(i); }
        else { uv[i * 2] = p.getX(i); uv[i * 2 + 1] = p.getY(i); }
    }
    geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
}

// ── Materials for the reconstruction ────────────────────────────────────
//
// Paint schemes follow steam tugs of the period: black topsides, red
// antifouling below the waterline, a white deckhouse, a varnished timber
// wheelhouse, a scrubbed timber deck and a black-topped buff funnel. The
// Euro's actual colours are not recorded in our sources.

let shipMaterialCache = null;
function shipMaterials(waterline, colours = {}, nameText = 'EURO') {
    const key = JSON.stringify([waterline, colours, nameText]);
    if (shipMaterialCache?.key === key) return shipMaterialCache.mats;
    const texture = (canvas, repeatU, repeatV, colour = true) => {
        const t = new THREE.CanvasTexture(canvas);
        t.wrapS = t.wrapT = THREE.RepeatWrapping;
        t.repeat.set(repeatU, repeatV);
        t.anisotropy = 8;
        if (colour) t.colorSpace = THREE.SRGBColorSpace;
        return t;
    };
    const standard = (options) => new THREE.MeshStandardMaterial({ transparent: true, opacity: 0, side: THREE.DoubleSide, ...options });

    const hull = drawWeatheredHull(waterline);
    const deck = drawWeatheredDeck();
    const paint = drawWeatheredDeckhouse(colours.deckhouse, colours.weathering ?? 1);
    const timber = drawTimber();
    const rustyBlack = drawRustyBlack();
    const grimyWhite = drawGrimyWhite();
    const mats = {
        hull: standard({ map: texture(hull.colour, 1 / 16, 1 / 8), bumpMap: texture(hull.bump, 1 / 16, 1 / 8, false), bumpScale: 2.2, roughnessMap: texture(hull.rough, 1 / 16, 1 / 8, false), roughness: 1, metalness: 0.15 }),
        deck: standard({ map: texture(deck.colour, 1 / 8, 1 / 4), bumpMap: texture(deck.bump, 1 / 8, 1 / 4, false), bumpScale: 1.4, roughness: 0.9, metalness: 0 }),
        paint: standard({ map: texture(paint, 1 / 4, 1 / 2.4), roughness: 0.7, metalness: 0.05 }),
        deckhouseCanvas: paint,
        timber: standard({ map: texture(timber, 1 / 2, 1 / 2), roughness: 0.45, metalness: 0 }),
        mast: standard({ map: texture(timber, 1 / 2, 1 / 2), color: colours.masts || '#d9b98c', roughness: 0.5, metalness: 0 }),
        funnel: standard({ map: texture(drawWeatheredFunnel(colours.funnel, colours.funnelTop, colours.weathering ?? 1), 1, 1), roughness: 0.7, metalness: 0.1 }),
        blackSteel: standard({ map: texture(rustyBlack, 1 / 2, 1 / 2), roughness: 0.65, metalness: 0.25 }),
        wire: standard({ color: '#2b2b2b', roughness: 0.6, metalness: 0.4 }),
        brass: standard({ color: '#c09444', roughness: 0.35, metalness: 0.55 }),
        bronze: standard({ color: '#a8733f', roughness: 0.4, metalness: 0.55 }),
        glass: standard({ color: '#a9c8d2', roughness: 0.04, metalness: 0.1, depthWrite: false }),
        boat: standard({ map: texture(grimyWhite, 1 / 2, 1 / 2), roughness: 0.6, metalness: 0 }),
        // Awnings and dodgers, and a painted rubbing band where the data gives a colour.
        canvas: standard({ map: texture(grimyWhite, 1 / 2, 1 / 2), color: colours.canvas || '#d8d0bc', roughness: 0.95, metalness: 0, side: THREE.DoubleSide }),
        fender: standard({ map: texture(drawRope(), 3, 3), color: '#a4a29c', roughness: 1, metalness: 0 }),
        rubbing: colours.rubbing ? standard({ map: texture(grimyWhite, 1 / 2, 1 / 2), color: colours.rubbing, roughness: 0.6, metalness: 0.05 }) : null,
        // Varnish gone grey outside: cap rails, skylights, boat gear.
        weatheredTimber: standard({ map: texture(timber, 1 / 2, 1 / 2), color: '#a69a88', roughness: 0.8, metalness: 0 }),
        rope: standard({ map: texture(drawRope(), 14, 1), roughness: 0.95, metalness: 0 }),
        lampWhite: standard({ color: '#fffbe8', emissive: '#fff2c8', emissiveIntensity: 0.8, roughness: 0.1, metalness: 0 }),
        lampGreen: standard({ color: '#4fe08a', emissive: '#1fc060', emissiveIntensity: 0.9, roughness: 0.1, metalness: 0 }),
        lampRed: standard({ color: '#ff5a4a', emissive: '#e02a1a', emissiveIntensity: 0.9, roughness: 0.1, metalness: 0 }),
        name: standard({ map: drawName(nameText), alphaTest: 0.3, roughness: 0.6, metalness: 0 }),
        darkTimber: standard({ map: texture(timber, 1 / 2, 1 / 2), color: '#7a5a44', roughness: 0.4, metalness: 0 }),
        iron: standard({ color: '#2c3a30', roughness: 0.5, metalness: 0.35 }),
        // The inside of a hopper well, and a gun's barrel and mounting.
        hold: standard({ color: '#1b1a17', roughness: 0.95, metalness: 0 }),
        gunMetal: standard({ map: texture(rustyBlack, 1 / 2, 1 / 2), color: '#7d8278', roughness: 0.4, metalness: 0.6 }),
        red: standard({ color: '#8e1d18', roughness: 0.45, metalness: 0.2 }),
        green: standard({ color: '#1f5a2a', roughness: 0.45, metalness: 0.2 }),
        telegraph: standard({ map: dialTexture('telegraph'), roughness: 0.4, metalness: 0 }),
        compass: standard({ map: dialTexture('compass'), roughness: 0.4, metalness: 0 }),
        clock: standard({ map: dialTexture('clock'), roughness: 0.4, metalness: 0 }),
        chart: standard({ map: dialTexture('chart'), roughness: 0.8, metalness: 0 }),
        lampGlass: standard({ color: '#fff1c4', emissive: '#ffcf70', emissiveIntensity: 0.9, roughness: 0.2, metalness: 0 }),
        skin: standard({ color: '#c4927a', roughness: 0.65, metalness: 0 }),
        wool: standard({ color: '#1d2333', roughness: 0.92, metalness: 0 }),
        beard: standard({ color: '#9c958c', roughness: 0.95, metalness: 0 }),
        leather: standard({ color: '#121212', roughness: 0.35, metalness: 0.1 }),
        shirt: standard({ color: '#f1efe8', roughness: 0.7, metalness: 0 }),
        eye: standard({ color: '#1a1410', roughness: 0.2, metalness: 0 })
    };
    shipMaterialCache = { key, mats };
    return mats;
}

const PX = 128; // texture pixels per metre

function seededRandom(seed) {
    return () => {
        seed = (seed * 16807) % 2147483647;
        return (seed - 1) / 2147483646;
    };
}

function noiseFill(ctx, w, h, amount, seed) {
    const random = seededRandom(seed);
    const image = ctx.getImageData(0, 0, w, h);
    const d = image.data;
    for (let i = 0; i < d.length; i += 4) {
        const n = (random() - 0.5) * amount;
        d[i] += n; d[i + 1] += n; d[i + 2] += n;
    }
    ctx.putImageData(image, 0, 0);
}

function blotches(ctx, w, h, count, colours, seed, size = [20, 120]) {
    const random = seededRandom(seed);
    for (let i = 0; i < count; i++) {
        const x = random() * w, y = random() * h, r = size[0] + random() * (size[1] - size[0]);
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, colours[Math.floor(random() * colours.length)]);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g;
        ctx.fillRect(x - r, y - r, r * 2, r * 2);
    }
}

// Hull plating 16 m long by 8 m high (v = height above the keel): black
// above the waterline, red antifouling below, riveted lapped strakes.
function drawHull(waterline) {
    const W = 16 * PX, H = 8 * PX;
    const make = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
    const colour = make(), bump = make(), rough = make();
    const c = colour.getContext('2d'), b = bump.getContext('2d'), r = rough.getContext('2d');
    const yPx = (y) => H - y * PX; // canvas rows run downwards; texture v runs up
    const wl = yPx(waterline);

    c.fillStyle = '#18191b'; c.fillRect(0, 0, W, wl);
    c.fillStyle = '#6b2419'; c.fillRect(0, wl, W, H - wl);
    blotches(c, W, wl, 160, ['rgba(70,70,72,0.10)', 'rgba(0,0,0,0.18)'], 3);
    c.save(); c.translate(0, wl);
    blotches(c, W, H - wl, 120, ['rgba(120,50,35,0.18)', 'rgba(40,14,10,0.2)'], 4);
    c.restore();
    // A little light scum and staining along the waterline.
    const scum = c.createLinearGradient(0, wl - 10, 0, wl + 14);
    scum.addColorStop(0, 'rgba(0,0,0,0)'); scum.addColorStop(0.5, 'rgba(150,140,120,0.18)'); scum.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = scum; c.fillRect(0, wl - 10, W, 24);

    b.fillStyle = '#808080'; b.fillRect(0, 0, W, H);
    r.fillStyle = '#7a7a7a'; r.fillRect(0, 0, W, wl);
    r.fillStyle = '#b4b4b4'; r.fillRect(0, wl, W, H - wl);

    const strake = 0.85, butt = 5.4, pitch = 0.075;
    const random = seededRandom(9);
    for (let k = 0, y = strake; y < 8; k++, y += strake) {
        const py = yPx(y);
        // Lap: the upper plate's edge casts a fine line and stands proud.
        c.fillStyle = 'rgba(0,0,0,0.35)'; c.fillRect(0, py, W, 2);
        c.fillStyle = 'rgba(255,255,255,0.05)'; c.fillRect(0, py - 2, W, 1);
        b.fillStyle = '#9a9a9a'; b.fillRect(0, py - 10, W, 10);
        b.fillStyle = '#5a5a5a'; b.fillRect(0, py, W, 2);
        for (let x = 0; x < W; x += pitch * PX) {
            for (const dy of [-6, -16]) {
                b.fillStyle = '#c8c8c8'; b.beginPath(); b.arc(x + (dy === -16 ? pitch * PX / 2 : 0), py + dy, 2.2, 0, Math.PI * 2); b.fill();
            }
        }
        // Butts, staggered strake to strake.
        const offset = (k % 2) * butt / 2;
        for (let x = offset; x < 16; x += butt) {
            const px = x * PX, top = yPx(y + strake);
            c.fillStyle = 'rgba(0,0,0,0.3)'; c.fillRect(px, top, 2, py - top);
            b.fillStyle = '#606060'; b.fillRect(px, top, 2, py - top);
            for (let yy = top + 6; yy < py - 6; yy += pitch * PX) {
                b.fillStyle = '#c8c8c8';
                for (const dx of [-7, 9]) { b.beginPath(); b.arc(px + dx, yy, 2.2, 0, Math.PI * 2); b.fill(); }
            }
        }
        if (random() < 0.3) { r.fillStyle = 'rgba(255,255,255,0.05)'; r.fillRect(0, yPx(y + strake), W, strake * PX); }
    }
    noiseFill(c, W, H, 10, 11);
    noiseFill(b, W, H, 14, 12);
    return { colour, bump, rough };
}

// Deck planking 8 m along by 4 m across, planks running fore and aft.
function drawDeck() {
    const W = 8 * PX, H = 4 * PX;
    const colour = document.createElement('canvas'), bump = document.createElement('canvas');
    colour.width = bump.width = W; colour.height = bump.height = H;
    const c = colour.getContext('2d'), b = bump.getContext('2d');
    const random = seededRandom(21);
    const plank = 0.14 * PX;
    b.fillStyle = '#909090'; b.fillRect(0, 0, W, H);
    for (let y = 0, k = 0; y < H; y += plank, k++) {
        let x = -random() * 5 * PX;
        while (x < W) {
            const len = (4 + random() * 3) * PX;
            const tone = 150 + random() * 40;
            c.fillStyle = `rgb(${tone + 12},${tone - 6},${tone - 38})`;
            c.fillRect(x, y, len, plank);
            // Grain.
            for (let g = 0; g < 14; g++) {
                c.strokeStyle = `rgba(${90 + random() * 40},${60 + random() * 30},${30},${0.12 + random() * 0.12})`;
                c.lineWidth = 1;
                c.beginPath();
                const gy = y + random() * plank;
                c.moveTo(x, gy);
                for (let gx = x; gx < x + len; gx += 40) c.lineTo(gx, gy + Math.sin(gx * 0.01 + g) * 1.5);
                c.stroke();
            }
            // Butt joint and caulking.
            c.fillStyle = '#2a2118'; c.fillRect(x, y, 3, plank);
            b.fillStyle = '#404040'; b.fillRect(x, y, 3, plank);
            x += len;
        }
        c.fillStyle = '#231b14'; c.fillRect(0, y, W, 3);
        b.fillStyle = '#404040'; b.fillRect(0, y, W, 3);
    }
    blotches(c, W, H, 60, ['rgba(255,250,235,0.08)', 'rgba(60,45,30,0.10)'], 22);
    noiseFill(c, W, H, 12, 23);
    noiseFill(b, W, H, 10, 24);
    return { colour, bump };
}

// White painted steel, 4 m square.
function drawPaint(colour = '#e6e2d6') {
    const W = 4 * PX;
    const canvas = document.createElement('canvas'); canvas.width = canvas.height = W;
    const c = canvas.getContext('2d');
    c.fillStyle = colour; c.fillRect(0, 0, W, W);
    blotches(c, W, W, 40, ['rgba(120,110,90,0.06)', 'rgba(255,255,255,0.06)'], 31);
    for (let x = 0; x < W; x += 1.3 * PX) { c.fillStyle = 'rgba(0,0,0,0.07)'; c.fillRect(x, 0, 2, W); }
    noiseFill(c, W, W, 6, 32);
    return canvas;
}

// Varnished tongue and groove boards, 2 m square, boards running up.
function drawTimber() {
    const W = 2 * PX;
    const canvas = document.createElement('canvas'); canvas.width = canvas.height = W * 2;
    const c = canvas.getContext('2d');
    const S = canvas.width, board = 0.1 * PX * 2;
    const random = seededRandom(41);
    for (let x = 0; x < S; x += board) {
        const tone = 0.85 + random() * 0.3;
        c.fillStyle = `rgb(${Math.round(128 * tone)},${Math.round(76 * tone)},${Math.round(38 * tone)})`;
        c.fillRect(x, 0, board, S);
        for (let g = 0; g < 10; g++) {
            c.strokeStyle = `rgba(60,30,12,${0.15 + random() * 0.15})`;
            c.lineWidth = 1 + random();
            c.beginPath();
            const gx = x + random() * board;
            c.moveTo(gx, 0);
            for (let y = 0; y < S; y += 30) c.lineTo(gx + Math.sin(y * 0.02 + g * 1.7) * 2, y);
            c.stroke();
        }
        c.fillStyle = 'rgba(30,15,5,0.6)'; c.fillRect(x, 0, 2, S);
    }
    // Varnish sheen.
    const sheen = c.createLinearGradient(0, 0, 0, S);
    sheen.addColorStop(0, 'rgba(255,220,170,0.08)'); sheen.addColorStop(1, 'rgba(0,0,0,0.05)');
    c.fillStyle = sheen; c.fillRect(0, 0, S, S);
    noiseFill(c, S, S, 8, 42);
    return canvas;
}

// Funnel: buff, black top, a little soot.
// Funnel: body colour with a black top (topFraction of the visible
// funnel), a little soot under it.
function drawFunnel(colour = '#c4a165', topFraction = 0.17) {
    const canvas = document.createElement('canvas'); canvas.width = 256; canvas.height = 1024;
    const c = canvas.getContext('2d');
    const top = Math.round(1024 * topFraction);
    c.fillStyle = colour; c.fillRect(0, 0, 256, 1024);
    c.fillStyle = '#141414'; c.fillRect(0, 0, 256, top);
    const soot = c.createLinearGradient(0, top, 0, top + 160);
    soot.addColorStop(0, 'rgba(20,20,20,0.35)'); soot.addColorStop(1, 'rgba(20,20,20,0)');
    c.fillStyle = soot; c.fillRect(0, top, 256, 160);
    for (let y = top + 130; y < 1024; y += 150) { c.fillStyle = 'rgba(0,0,0,0.12)'; c.fillRect(0, y, 256, 3); }
    noiseFill(c, 256, 1024, 8, 51);
    return canvas;
}

// ── The bridge: helm, compass, telegraph, voice pipe and the master ──────
//
// Fittings of a steam tug's wheelhouse of the 1890s, placed in the ship's
// frame (x forward, y up, z to starboard). Indicative, not from the Euro's
// plans. Returns where a visitor stands and looks.
function buildBridge({ w, hw, floor, roof, addMesh, bar, mats, fadeHooks, ship }) {
    const at = (geo, x, y, z) => geo.translate(x, y, z);
    const V2 = (r, y) => new THREE.Vector2(r, y);
    // A turned (lathe) part from a profile of [radius, height] pairs.
    const turned = (profile, segments = 28) => new THREE.LatheGeometry(profile.map(([r, y]) => V2(r, y)), segments);
    const along = (geo, dir) => geo.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize()));

    const xw = w.to - 1.0;              // plane of the wheel
    const yw = floor + 1.05;            // wheel centre height
    const R = 0.55;                     // wheel radius to the rim

    // Helmsman's grating: teak slats on bearers, where the master stands.
    const gx0 = xw - 1.05, gx1 = xw - 0.12, gz = 0.5;
    for (const z of [-gz + 0.04, 0, gz - 0.04]) addMesh(at(new THREE.BoxGeometry(gx1 - gx0, 0.04, 0.05), (gx0 + gx1) / 2, floor + 0.07, z), mats.darkTimber);
    for (let x = gx0 + 0.03; x < gx1; x += 0.075) addMesh(at(new THREE.BoxGeometry(0.045, 0.025, gz * 2), x, floor + 0.1, 0), mats.timber);

    // Steering column (cast iron, turned) with its gear box, ahead of the wheel.
    addMesh(at(turned([[0, 0], [0.17, 0], [0.17, 0.04], [0.12, 0.08], [0.1, 0.2], [0.085, 0.75], [0.11, 0.82], [0.11, 0.86], [0, 0.86]]), xw + 0.2, floor, 0), mats.iron);
    addMesh(at(new THREE.BoxGeometry(0.3, 0.3, 0.27), xw + 0.2, yw, 0), mats.iron);
    addMesh(at(new THREE.CylinderGeometry(0.035, 0.035, 0.24, 12).rotateZ(Math.PI / 2), xw + 0.07, yw, 0), mats.brass);

    // Spoked wheel: varnished rim with a brass ring, turned spokes running out
    // through the rim into handles, and a brass hub.
    addMesh(at(new THREE.TorusGeometry(R, 0.038, 12, 64).rotateY(Math.PI / 2), xw, yw, 0), mats.darkTimber);
    addMesh(at(new THREE.TorusGeometry(R, 0.012, 6, 64).rotateY(Math.PI / 2), xw - 0.035, yw, 0), mats.brass);
    addMesh(at(new THREE.TorusGeometry(R * 0.5, 0.02, 8, 40).rotateY(Math.PI / 2), xw, yw, 0), mats.brass);
    addMesh(at(turned([[0, -0.08], [0.085, -0.08], [0.1, -0.05], [0.1, 0.05], [0.07, 0.08], [0.03, 0.09], [0, 0.09]]).rotateZ(Math.PI / 2), xw, yw, 0), mats.brass);
    const spoke = turned([[0.02, 0.06], [0.024, 0.2], [0.02, 0.4], [0.026, R - 0.03], [0.02, R + 0.03], [0.022, R + 0.06],
        [0.03, R + 0.1], [0.033, R + 0.15], [0.028, R + 0.19], [0.03, R + 0.21], [0.015, R + 0.23], [0, R + 0.235]], 12);
    for (let k = 0; k < 8; k++) {
        const a = (k / 8) * Math.PI * 2;
        addMesh(at(along(spoke.clone(), new THREE.Vector3(0, Math.cos(a), Math.sin(a))), xw, yw, 0), mats.darkTimber);
    }

    // Binnacle: turned mahogany pedestal, brass bowl with the compass card
    // under glass, a brass hood over the forward half with a lamp chimney,
    // quadrantal spheres either side and a Flinders bar ahead.
    const xb = w.to - 0.42, yb = floor + 1.0;
    addMesh(at(turned([[0, 0], [0.24, 0], [0.24, 0.05], [0.2, 0.09], [0.16, 0.14], [0.13, 0.5], [0.15, 0.85], [0.2, 0.92], [0.2, 0.96], [0, 0.96]]), xb, floor, 0), mats.darkTimber);
    addMesh(at(turned([[0, 0], [0.2, 0], [0.21, 0.04], [0.2, 0.12], [0.18, 0.13], [0, 0.13]], 36), xb, yb - 0.04, 0), mats.brass);
    addMesh(at(new THREE.CircleGeometry(0.17, 40).rotateX(-Math.PI / 2).rotateY(-Math.PI / 2), xb, yb + 0.085, 0), mats.compass, 'given');
    addMesh(at(new THREE.CircleGeometry(0.18, 40).rotateX(-Math.PI / 2), xb, yb + 0.09, 0), mats.glass, 'given');
    addMesh(at(new THREE.SphereGeometry(0.205, 32, 16, Math.PI / 2, Math.PI, 0, Math.PI / 2), xb, yb + 0.09, 0), mats.brass);
    addMesh(at(turned([[0.04, 0], [0.04, 0.12], [0.055, 0.14], [0.03, 0.18], [0, 0.19]], 16), xb + 0.06, yb + 0.27, 0), mats.brass);
    for (const side of [-1, 1]) {
        bar([xb, yb, side * 0.2], [xb, yb, side * 0.31], 0.015, mats.brass, 8);
        addMesh(at(new THREE.SphereGeometry(0.075, 24, 16), xb, yb, side * 0.36), side > 0 ? mats.green : mats.red);
    }
    addMesh(at(new THREE.CylinderGeometry(0.04, 0.04, 0.45, 16), xb + 0.22, yb - 0.32, 0), mats.iron);
    addMesh(at(new THREE.SphereGeometry(0.042, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), xb + 0.22, yb - 0.095, 0), mats.brass);

    // Engine room telegraph on the starboard side: a brass column and head,
    // dial under glass, and the handle.
    const xt = w.to - 0.55, zt = Math.min(0.95, hw - 0.35), yt = floor + 1.12;
    addMesh(at(turned([[0, 0], [0.16, 0], [0.16, 0.03], [0.1, 0.07], [0.055, 0.15], [0.045, 0.85], [0.07, 0.95], [0.07, 1.0], [0, 1.0]]), xt, floor, zt), mats.brass);
    addMesh(at(turned([[0, -0.075], [0.21, -0.075], [0.225, -0.05], [0.225, 0.05], [0.21, 0.075], [0, 0.075]], 40).rotateZ(Math.PI / 2), xt, yt + 0.12, zt), mats.brass);
    addMesh(at(new THREE.CircleGeometry(0.18, 40).rotateY(-Math.PI / 2), xt - 0.077, yt + 0.12, zt), mats.telegraph, 'given');
    addMesh(at(new THREE.CircleGeometry(0.185, 40).rotateY(-Math.PI / 2), xt - 0.083, yt + 0.12, zt), mats.glass, 'given');
    bar([xt - 0.1, yt + 0.12, zt], [xt - 0.1, yt + 0.32, zt + 0.09], 0.016, mats.brass, 10);
    addMesh(at(turned([[0, 0], [0.025, 0], [0.032, 0.03], [0.028, 0.07], [0, 0.08]], 12).rotateX(-0.42), xt - 0.1, yt + 0.31, zt + 0.085), mats.darkTimber);

    // Voice pipe to the engine room, port side, with a whistle mouthpiece.
    const xv = w.to - 0.5, zv = -Math.min(0.95, hw - 0.35);
    const pipe = new THREE.CatmullRomCurve3([
        new THREE.Vector3(xv, floor, zv), new THREE.Vector3(xv, floor + 1.22, zv),
        new THREE.Vector3(xv - 0.05, floor + 1.36, zv), new THREE.Vector3(xv - 0.18, floor + 1.41, zv)
    ]);
    addMesh(new THREE.TubeGeometry(pipe, 32, 0.035, 14, false), mats.brass);
    addMesh(at(turned([[0.036, 0], [0.04, 0.02], [0.08, 0.1], [0.085, 0.12], [0.075, 0.12]], 24).rotateZ(Math.PI / 2), xv - 0.18, floor + 1.41, zv), mats.brass);
    addMesh(at(new THREE.SphereGeometry(0.022, 10, 8), xv - 0.3, floor + 1.41, zv), mats.brass);   // whistle stopper on its chain
    bar([xv - 0.2, floor + 1.38, zv], [xv - 0.29, floor + 1.4, zv], 0.004, mats.brass, 4);

    // Chart table in the after port corner, with drawers and a chart.
    const cx0 = w.from + 0.1, cx1 = w.from + 1.0, cz0 = -hw + 0.08, cz1 = -hw + 0.68;
    addMesh(new THREE.BoxGeometry(cx1 - cx0, 0.9, cz1 - cz0).translate((cx0 + cx1) / 2, floor + 0.45, (cz0 + cz1) / 2), mats.darkTimber);
    addMesh(new THREE.BoxGeometry(cx1 - cx0 + 0.06, 0.04, cz1 - cz0 + 0.06).translate((cx0 + cx1) / 2, floor + 0.92, (cz0 + cz1) / 2), mats.darkTimber);
    for (const y of [0.25, 0.5, 0.72]) {
        addMesh(new THREE.BoxGeometry(cx1 - cx0 - 0.08, 0.004, 0.006).translate((cx0 + cx1) / 2, floor + y + 0.1, cz1 + 0.002), mats.leather);
        addMesh(new THREE.SphereGeometry(0.018, 10, 8).translate((cx0 + cx1) / 2, floor + y, cz1 + 0.012), mats.brass);
    }
    addMesh(at(new THREE.PlaneGeometry(0.75, 0.5).rotateX(-Math.PI / 2).rotateY(0.08), (cx0 + cx1) / 2, floor + 0.945, (cz0 + cz1) / 2), mats.chart, 'given');
    // Dividers and a pencil on the chart.
    bar([cx0 + 0.3, floor + 0.95, cz0 + 0.25], [cx0 + 0.42, floor + 0.95, cz0 + 0.31], 0.004, mats.brass, 4);
    bar([cx0 + 0.3, floor + 0.95, cz0 + 0.25], [cx0 + 0.41, floor + 0.95, cz0 + 0.2], 0.004, mats.brass, 4);
    bar([cx0 + 0.55, floor + 0.95, cz0 + 0.35], [cx0 + 0.7, floor + 0.95, cz0 + 0.32], 0.005, mats.red, 6);

    // Clock and barometer on the after bulkhead; a framed certificate.
    for (const [z, mat] of [[0.75, mats.clock], [1.15, mats.compass]]) {
        if (z > hw - 0.15) continue;
        const x = w.from + 0.065, y = floor + 1.72;
        addMesh(at(turned([[0.105, 0], [0.13, 0], [0.135, 0.02], [0.125, 0.04], [0.105, 0.04]], 32).rotateZ(-Math.PI / 2), x - 0.02, y, z), mats.brass);
        addMesh(at(new THREE.CircleGeometry(0.11, 32).rotateY(Math.PI / 2), x + 0.004, y, z), mat, 'given');
        addMesh(at(new THREE.CircleGeometry(0.112, 32).rotateY(Math.PI / 2), x + 0.012, y, z), mats.glass, 'given');
    }
    {
        const x = w.from + 0.07, y = floor + 1.5, z = -0.95;
        if (z > -hw + 0.3) {
            addMesh(at(new THREE.BoxGeometry(0.025, 0.42, 0.34), x, y, z), mats.darkTimber);
            addMesh(at(new THREE.PlaneGeometry(0.28, 0.36).rotateY(Math.PI / 2), x + 0.014, y, z), mats.certificate, 'given');
        }
    }

    // Oil lamp hanging from the deckhead: brass smoke bell, glass chimney,
    // brass fount. It lights the wheelhouse.
    const xl = (w.from + w.to) / 2 - 0.3, ly = roof - 0.5;
    bar([xl, roof, 0], [xl, roof - 0.26, 0], 0.006, mats.brass, 4);
    addMesh(at(turned([[0, 0.1], [0.04, 0.1], [0.11, 0.03], [0.12, 0.0], [0.1, 0.0]], 28), xl, roof - 0.37, 0), mats.brass);
    addMesh(at(turned([[0.035, 0.0], [0.06, 0.03], [0.075, 0.08], [0.06, 0.15], [0.03, 0.2], [0.028, 0.24]], 24), xl, ly - 0.06, 0), mats.lampGlass);
    addMesh(at(turned([[0, 0], [0.07, 0], [0.085, 0.03], [0.07, 0.06], [0.035, 0.07], [0, 0.07]], 24), xl, ly - 0.12, 0), mats.brass);
    const lamp = new THREE.PointLight('#ffb35c', 0, 4, 2);
    lamp.position.set(xl, ly, 0);
    lamp.castShadow = false;
    const glow = makeGlowSprite();
    glow.position.set(xl, ly + 0.03, 0);
    ship().add(lamp, glow);
    fadeHooks.push((o) => { lamp.intensity = 0.8 * o; glow.material.opacity = 0.6 * o; });

    // Ship's bell outside, on the front of the wheelhouse.
    addMesh(at(turned([[0, 0.2], [0.05, 0.2], [0.07, 0.17], [0.08, 0.1], [0.095, 0.04], [0.125, 0], [0.115, 0]], 32), w.to + 0.16, floor + 1.88, hw - 0.45), mats.brass);
    bar([w.to + 0.03, floor + 2.1, hw - 0.45], [w.to + 0.16, floor + 2.1, hw - 0.45], 0.015, mats.brass, 8);

    // The master at the wheel.
    buildMaster({ x: xw - 0.47, floor: floor + 0.115, xw, yw, R, addMesh, mats });

    return {
        // Stand aft on the port side, looking past the master to the wheel
        // and through the windows. Come in through the doorway.
        eye: [w.from + 0.5, floor + 1.62, -Math.min(0.8, hw - 0.4)],
        look: [xw + 0.3, yw + 0.2, 0.15],
        door: { eye: [w.from - 1.8, floor + 1.62, 0], look: [w.from + 1.2, floor + 1.4, 0] }
    };
}

// A soft warm halo for the lamp (there is no bloom in the renderer).
function makeGlowSprite() {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 128;
    const c = canvas.getContext('2d');
    const g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, 'rgba(255,214,150,0.9)');
    g.addColorStop(0.25, 'rgba(255,190,110,0.35)');
    g.addColorStop(1, 'rgba(255,170,80,0)');
    c.fillStyle = g;
    c.fillRect(0, 0, 128, 128);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, fog: false }));
    sprite.scale.setScalar(0.55);
    sprite.raycast = () => {};
    return sprite;
}

// A master in a double breasted reefer and peaked cap, both hands on the
// wheel. Built from turned and moulded shapes in the ship's frame, facing
// forward; feet on the grating at floor.
function buildMaster({ x, floor, xw, yw, R, addMesh, mats }) {
    const V = (a, b, c) => new THREE.Vector3(a, b, c);
    const turned = (profile, segments = 32) => new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), segments);
    const limb = (a, b, r0, r1, mat) => {
        const d = b.clone().sub(a);
        const geo = new THREE.CylinderGeometry(r1, r0, d.length(), 16, 1, false);
        geo.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(V(0, 1, 0), d.clone().normalize()));
        const m = a.clone().add(b).multiplyScalar(0.5);
        addMesh(geo.translate(m.x, m.y, m.z), mat);
        addMesh(new THREE.SphereGeometry(Math.max(r0, r1) * 0.98, 16, 12).translate(b.x, b.y, b.z), mat);   // rounded joint
    };
    const f = floor;

    // Boots, trousers.
    for (const s of [-1, 1]) {
        const boot = turned([[0, 0], [0.055, 0], [0.06, 0.03], [0.05, 0.09], [0.047, 0.13], [0, 0.13]], 20);
        boot.scale(2.4, 1, 1.0).translate(x + 0.06, f, s * 0.11);
        addMesh(boot, mats.leather);
        limb(V(x, f + 0.12, s * 0.11), V(x + 0.01, f + 0.5, s * 0.105), 0.058, 0.066, mats.wool);
        limb(V(x + 0.01, f + 0.5, s * 0.105), V(x, f + 0.9, s * 0.1), 0.066, 0.078, mats.wool);
    }
    // Reefer jacket: shaped body, broad shoulders, double breasted front.
    const body = turned([[0.0, 0.78], [0.165, 0.78], [0.172, 0.86], [0.168, 0.98], [0.158, 1.08], [0.172, 1.2], [0.19, 1.32],
        [0.205, 1.42], [0.17, 1.48], [0.1, 1.52], [0.065, 1.535], [0.0, 1.54]], 40);
    body.scale(0.7, 1, 1.12);
    addMesh(body.translate(x, f, 0), mats.wool);
    // Lapels and collar.
    for (const s of [-1, 1]) {
        const lapel = new THREE.BoxGeometry(0.012, 0.2, 0.07);
        lapel.rotateX(s * 0.35).translate(x + 0.122, f + 1.39, s * 0.05);
        addMesh(lapel, mats.wool);
    }
    for (const s of [-1, 1]) for (let k = 0; k < 4; k++) {
        const y = f + 1.0 + k * 0.085;
        addMesh(new THREE.SphereGeometry(0.011, 10, 8).scale(0.6, 1, 1).translate(x + 0.122 + (k < 1 ? 0.004 : 0), y, s * 0.065), mats.brass);
    }
    addMesh(new THREE.CylinderGeometry(0.058, 0.064, 0.05, 20).translate(x, f + 1.525, 0), mats.shirt);
    addMesh(turned([[0, 0], [0.018, 0], [0.012, 0.09], [0, 0.1]], 10).rotateZ(Math.PI).translate(x + 0.064, f + 1.52, 0), mats.leather);   // tie

    // Arms to the rim at about ten to two; hands closed round the rim.
    const Lu = 0.3, Lf = 0.28;
    for (const s of [-1, 1]) {
        const th = THREE.MathUtils.degToRad(52);
        const grip = V(xw - 0.02, yw + Math.cos(th) * R, s * Math.sin(th) * R);   // on the rim
        const hand = grip.clone().add(V(-0.06, 0.01, -s * 0.0));
        const shoulder = V(x, f + 1.42, s * 0.215);
        const d = hand.clone().sub(shoulder), D = Math.min(d.length(), Lu + Lf - 0.01);
        const dn = d.clone().normalize();
        const a = (Lu * Lu - Lf * Lf + D * D) / (2 * D);
        const hgt = Math.sqrt(Math.max(0, Lu * Lu - a * a));
        const pole = V(-0.2, -1, s * 0.6);
        const perp = pole.sub(dn.clone().multiplyScalar(pole.dot(dn))).normalize();
        const elbow = shoulder.clone().addScaledVector(dn, a).addScaledVector(perp, hgt);
        const wrist = elbow.clone().addScaledVector(hand.clone().sub(elbow).normalize(), Lf - 0.02);
        limb(shoulder, elbow, 0.062, 0.056, mats.wool);
        limb(elbow, wrist, 0.056, 0.047, mats.wool);
        addMesh(new THREE.TorusGeometry(0.047, 0.007, 8, 20).lookAt(hand.clone().sub(elbow)).translate(wrist.x, wrist.y, wrist.z), mats.brass);
        addMesh(new THREE.SphereGeometry(0.07, 18, 12).scale(1, 0.78, 1).translate(shoulder.x, shoulder.y + 0.02, shoulder.z), mats.wool);
        // Palm on the near side of the rim, fingers curled over and round it,
        // thumb along it.
        const palm = new THREE.SphereGeometry(0.045, 16, 12).scale(0.75, 1.05, 0.95);
        palm.translate(grip.x - 0.05, grip.y, grip.z);
        addMesh(palm, mats.skin);
        const tangent = V(0, -Math.sin(th) * s, Math.cos(th)).multiplyScalar(s);   // along the rim at the grip
        for (let k = 0; k < 4; k++) {
            const off = (k - 1.5) * 0.02;
            const base = grip.clone().addScaledVector(tangent, off).add(V(-0.04, 0.03, 0));
            const curl = new THREE.CatmullRomCurve3([base, base.clone().add(V(0.035, 0.03, 0)), base.clone().add(V(0.075, 0.0, 0)), base.clone().add(V(0.06, -0.045, 0))]);
            addMesh(new THREE.TubeGeometry(curl, 8, 0.0095, 8, false), mats.skin);
        }
        const thumbBase = grip.clone().add(V(-0.04, -0.02, 0));
        addMesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([thumbBase, thumbBase.clone().addScaledVector(tangent, 0.035).add(V(0.02, -0.01, 0)), thumbBase.clone().addScaledVector(tangent, 0.06).add(V(0.035, -0.015, 0))]), 8, 0.011, 8, false), mats.skin);
    }

    // Neck and head, the head turned on a profile: crown, brow, cheeks, jaw.
    addMesh(new THREE.CylinderGeometry(0.048, 0.054, 0.08, 18).translate(x, f + 1.565, 0), mats.skin);
    const hy = f + 1.6;
    const head = turned([[0, 0], [0.04, 0.005], [0.062, 0.03], [0.074, 0.065], [0.083, 0.1], [0.09, 0.135], [0.094, 0.17], [0.09, 0.2], [0.075, 0.235], [0.045, 0.255], [0, 0.262]], 40);
    head.scale(1.12, 1, 0.9);
    addMesh(head.translate(x, hy, 0), mats.skin);
    for (const s of [-1, 1]) {
        addMesh(new THREE.SphereGeometry(0.024, 14, 10).scale(0.5, 1.25, 1).translate(x - 0.004, hy + 0.13, s * 0.088), mats.skin);       // ears
        addMesh(new THREE.SphereGeometry(0.0115, 12, 10).translate(x + 0.096, hy + 0.15, s * 0.033), mats.eye);                           // eyes
        addMesh(new THREE.SphereGeometry(0.016, 10, 8, 0, Math.PI * 2, 0, Math.PI / 2).scale(1, 0.45, 1.3).translate(x + 0.094, hy + 0.157, s * 0.033), mats.skin);   // lids
        addMesh(new THREE.CapsuleGeometry(0.006, 0.03, 4, 8).rotateX(Math.PI / 2).rotateY(s * 0.15).translate(x + 0.1, hy + 0.173, s * 0.035), mats.beard);   // brows
        addMesh(new THREE.SphereGeometry(0.03, 14, 10).scale(0.7, 0.6, 1).translate(x + 0.082, hy + 0.115, s * 0.045), mats.skin);         // cheeks
    }
    addMesh(turned([[0, 0], [0.016, 0.004], [0.013, 0.035], [0.006, 0.05], [0, 0.052]], 14).rotateZ(-Math.PI / 2 + 0.25).translate(x + 0.098, hy + 0.13, 0), mats.skin);   // nose
    // Grey hair at the back and sides, below the cap.
    addMesh(new THREE.SphereGeometry(0.097, 28, 12, -Math.PI * 0.75, Math.PI * 1.5, Math.PI * 0.32, Math.PI * 0.22).scale(1.08, 1, 0.92).translate(x - 0.004, hy + 0.17, 0), mats.beard);
    // Full beard along the jaw and chin, moustache, lips.
    addMesh(new THREE.SphereGeometry(0.098, 28, 16, Math.PI * 0.55, Math.PI * 0.9, Math.PI * 0.55, Math.PI * 0.42)
        .scale(1.1, 1.3, 0.94).translate(x + 0.004, hy + 0.11, 0), mats.beard);
    addMesh(new THREE.SphereGeometry(0.055, 18, 12).scale(0.8, 0.95, 1.05).translate(x + 0.055, hy + 0.035, 0), mats.beard);
    addMesh(new THREE.CapsuleGeometry(0.011, 0.055, 4, 10).rotateX(Math.PI / 2).translate(x + 0.106, hy + 0.098, 0), mats.beard);
    addMesh(new THREE.CapsuleGeometry(0.005, 0.03, 4, 8).rotateX(Math.PI / 2).translate(x + 0.103, hy + 0.083, 0), mats.lips);
    // Peaked cap: black band, navy crown with a welt, patent leather peak,
    // gilt badge.
    addMesh(new THREE.CylinderGeometry(0.1, 0.098, 0.05, 32).scale(1.1, 1, 0.92).translate(x, hy + 0.225, 0), mats.leather);
    addMesh(turned([[0, 0.05], [0.12, 0.05], [0.125, 0.04], [0.115, 0.01], [0.1, 0.0], [0, 0.0]], 40).scale(1.12, 1, 0.95).translate(x - 0.004, hy + 0.245, 0), mats.wool);
    addMesh(new THREE.CircleGeometry(0.095, 24, -Math.PI / 2, Math.PI).rotateX(-Math.PI / 2).rotateZ(-0.38)
        .scale(0.75, 1, 1).translate(x + 0.085, hy + 0.208, 0), mats.leather);
    addMesh(new THREE.BoxGeometry(0.006, 0.03, 0.045).translate(x + 0.112, hy + 0.232, 0), mats.brass);
}

// ── Wheelhouse materials: panelling, deckhead, reflections, normal maps ──
//
// The surfaces inside get relief (normal maps) and reflect a lit wheelhouse
// (an environment map rendered once from a simple room with bright windows
// and the lamp), so brass, glass and varnish catch light as they would.

let wheelhouseEnv = null;
function interiorEnvironment(renderer) {
    if (wheelhouseEnv || !renderer) return wheelhouseEnv;
    const scene = new THREE.Scene();
    const basic = (colour, k = 1) => new THREE.MeshBasicMaterial({ color: new THREE.Color(colour).multiplyScalar(k), side: THREE.DoubleSide });
    const room = new THREE.Mesh(new THREE.BoxGeometry(2.8, 2.2, 3.2), basic('#4a2a16', 1));
    room.material.side = THREE.BackSide;
    scene.add(room);
    const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(2.7, 3.1), basic('#e9e1cf', 0.9));
    ceiling.rotation.x = Math.PI / 2; ceiling.position.y = 1.09; scene.add(ceiling);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(2.7, 3.1), basic('#6b5136', 0.7));
    floor.rotation.x = -Math.PI / 2; floor.position.y = -1.09; scene.add(floor);
    const window = (w, h, x, y, z, ry) => {
        const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), basic('#8fd0d8', 2.6));
        m.position.set(x, y, z); m.rotation.y = ry; scene.add(m);
    };
    for (let k = -2; k <= 2; k++) window(0.5, 0.7, 1.39, 0.35, k * 0.62, -Math.PI / 2);
    for (const s of [-1, 1]) for (let k = -1; k <= 1; k++) window(0.7, 0.7, k * 0.85, 0.35, s * 1.59, s > 0 ? Math.PI : 0);
    const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.08, 16, 12), basic('#ffbf70', 14));
    lamp.position.set(-0.3, 0.6, 0); scene.add(lamp);
    const pmrem = new THREE.PMREMGenerator(renderer);
    wheelhouseEnv = pmrem.fromScene(scene, 0.02).texture;
    pmrem.dispose();
    return wheelhouseEnv;
}

// A tangent-space normal map from a height canvas (white is high).
function normalFromHeight(canvas, strength = 2) {
    const w = canvas.width, h = canvas.height;
    const src = canvas.getContext('2d').getImageData(0, 0, w, h).data;
    const out = document.createElement('canvas');
    out.width = w; out.height = h;
    const ctx = out.getContext('2d');
    const img = ctx.createImageData(w, h);
    const H = (x, y) => src[(((y + h) % h) * w + ((x + w) % w)) * 4] / 255;
    for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
            const dx = (H(x + 1, y) - H(x - 1, y)) * strength;
            const dy = (H(x, y + 1) - H(x, y - 1)) * strength;
            const len = Math.hypot(dx, dy, 1);
            const i = (y * w + x) * 4;
            img.data[i] = (-dx / len * 0.5 + 0.5) * 255;
            img.data[i + 1] = (dy / len * 0.5 + 0.5) * 255;
            img.data[i + 2] = (1 / len * 0.5 + 0.5) * 255;
            img.data[i + 3] = 255;
        }
    }
    ctx.putImageData(img, 0, 0);
    return out;
}

// Frame and panel joinery 1.2 m wide and 2.4 m high from the floor: a
// skirting, two raised panels below the sills, a moulded rail, vertical
// tongue and groove boards above, and a cornice. Darkened into the corners.
function drawPanelling() {
    const P = 400, W = 1.2 * P, H = 2.4 * P;
    const make = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
    const colour = make(), height = make();
    const c = colour.getContext('2d'), h = height.getContext('2d');
    const Y = (m) => H - m * P;                       // metres above the floor to canvas rows
    const random = seededRandom(71);
    const grain = (x0, y0, w, hgt, base, vertical) => {
        c.fillStyle = base; c.fillRect(x0, y0, w, hgt);
        for (let k = 0; k < (vertical ? w : hgt) / 3; k++) {
            c.strokeStyle = `rgba(40,18,6,${0.06 + random() * 0.12})`;
            c.lineWidth = 0.6 + random() * 1.4;
            c.beginPath();
            if (vertical) { const gx = x0 + random() * w; c.moveTo(gx, y0); for (let y = y0; y < y0 + hgt; y += 24) c.lineTo(gx + Math.sin(y * 0.013 + k) * 2.2, y); }
            else { const gy = y0 + random() * hgt; c.moveTo(x0, gy); for (let x = x0; x < x0 + w; x += 24) c.lineTo(x, gy + Math.sin(x * 0.013 + k) * 2.2); }
            c.stroke();
        }
    };
    h.fillStyle = '#808080'; h.fillRect(0, 0, W, H);

    // Upper boards: vertical tongue and groove, varnished teak.
    const boardW = 0.09 * P;
    for (let x = 0; x < W; x += boardW) {
        const t = 0.9 + random() * 0.2;
        grain(x, Y(2.25), boardW, Y(1.08) - Y(2.25), `rgb(${Math.round(132 * t)},${Math.round(82 * t)},${Math.round(44 * t)})`, true);
        h.fillStyle = '#3a3a3a'; h.fillRect(x, Y(2.25), 3, Y(1.08) - Y(2.25));
        h.fillStyle = '#9a9a9a'; h.fillRect(x + 3, Y(2.25), 2, Y(1.08) - Y(2.25));
    }
    // Lower framing: stiles and rails, mahogany.
    grain(0, Y(1.08), W, Y(0) - Y(1.08), '#6e3519', false);
    // Raised panels between stiles at 0 and 0.6 m.
    const stile = 0.08 * P, railLo = 0.2, railHi = 0.92;
    for (const px of [0, 0.6]) {
        const x0 = px * P + stile, w = 0.6 * P - stile;
        grain(x0, Y(railHi), w, Y(railLo) - Y(railHi), '#7d3f1f', true);
        // Height: recessed field with a bevel up to the frame.
        const bevel = 0.035 * P;
        for (let k = 0; k < bevel; k++) {
            const v = Math.round(70 + (k / bevel) * 50);
            h.strokeStyle = `rgb(${v},${v},${v})`;
            h.lineWidth = 1;
            h.strokeRect(x0 + k, Y(railHi) + k, w - 2 * k, Y(railLo) - Y(railHi) - 2 * k);
        }
        h.fillStyle = '#787878';
        h.fillRect(x0 + bevel, Y(railHi) + bevel, w - 2 * bevel, Y(railLo) - Y(railHi) - 2 * bevel);
        // Bolection moulding: a light highlight and dark shadow line on the frame.
        c.strokeStyle = 'rgba(255,220,180,0.18)'; c.lineWidth = 2; c.strokeRect(x0 - 2, Y(railHi) - 2, w + 4, Y(railLo) - Y(railHi) + 4);
        c.strokeStyle = 'rgba(20,8,2,0.45)'; c.lineWidth = 3; c.strokeRect(x0 + 2, Y(railHi) + 2, w - 4, Y(railLo) - Y(railHi) - 4);
    }
    // Rail under the sills, skirting and cornice.
    grain(0, Y(1.1), W, Y(0.98) - Y(1.1), '#5c2c14', false);
    h.fillStyle = '#b0b0b0'; h.fillRect(0, Y(1.1), W, Y(1.04) - Y(1.1)); h.fillStyle = '#909090'; h.fillRect(0, Y(1.04), W, Y(0.98) - Y(1.04));
    grain(0, Y(0.14), W, Y(0) - Y(0.14), '#3f1f0e', false);
    h.fillStyle = '#9c9c9c'; h.fillRect(0, Y(0.14), W, Y(0) - Y(0.14));
    grain(0, Y(2.4), W, Y(2.25) - Y(2.4), '#5c2c14', false);
    h.fillStyle = '#a8a8a8'; h.fillRect(0, Y(2.4), W, Y(2.25) - Y(2.4));
    // Varnish sheen and darkening into the floor and deckhead corners.
    const ao = c.createLinearGradient(0, 0, 0, H);
    ao.addColorStop(0, 'rgba(0,0,0,0.45)'); ao.addColorStop(0.1, 'rgba(0,0,0,0)');
    ao.addColorStop(0.88, 'rgba(0,0,0,0)'); ao.addColorStop(1, 'rgba(0,0,0,0.4)');
    c.fillStyle = ao; c.fillRect(0, 0, W, H);
    noiseFill(c, W, H, 7, 72);
    return { colour, normal: normalFromHeight(height, 3.2) };
}

// Fine twill for the master's wool coat, as a normal map.
function drawTwill() {
    const S = 256, canvas = document.createElement('canvas');
    canvas.width = canvas.height = S;
    const c = canvas.getContext('2d');
    c.fillStyle = '#808080'; c.fillRect(0, 0, S, S);
    for (let k = -S; k < S * 2; k += 6) {
        c.strokeStyle = 'rgba(255,255,255,0.35)'; c.lineWidth = 2;
        c.beginPath(); c.moveTo(k, 0); c.lineTo(k + S, S); c.stroke();
    }
    noiseFill(c, S, S, 30, 81);
    return normalFromHeight(canvas, 1.5);
}

// Weathered skin: slight blotching and redness on the cheeks and nose.
function drawSkin() {
    const S = 256, canvas = document.createElement('canvas');
    canvas.width = canvas.height = S;
    const c = canvas.getContext('2d');
    c.fillStyle = '#c69079'; c.fillRect(0, 0, S, S);
    blotches(c, S, S, 50, ['rgba(170,90,70,0.12)', 'rgba(230,190,160,0.10)'], 91, [8, 40]);
    noiseFill(c, S, S, 10, 92);
    return canvas;
}

// A framed certificate: handwritten lines and a seal, not legible.
function drawCertificate() {
    const canvas = document.createElement('canvas');
    canvas.width = 280; canvas.height = 360;
    const c = canvas.getContext('2d');
    c.fillStyle = '#e9dfc3'; c.fillRect(0, 0, 280, 360);
    c.strokeStyle = '#6b5a3a'; c.lineWidth = 3; c.strokeRect(12, 12, 256, 336);
    c.fillStyle = '#3b3020'; c.font = 'bold 20px Georgia, serif'; c.textAlign = 'center';
    c.fillText('CERTIFICATE', 140, 52);
    const random = seededRandom(101);
    c.strokeStyle = 'rgba(40,30,20,0.6)'; c.lineWidth = 1.2;
    for (let y = 85; y < 290; y += 16) {
        c.beginPath(); c.moveTo(30, y);
        for (let x = 30; x < 250 - random() * 50; x += 6) c.lineTo(x, y + Math.sin(x * 0.7 + y) * 1.5);
        c.stroke();
    }
    c.fillStyle = '#8e1d18'; c.beginPath(); c.arc(215, 310, 22, 0, Math.PI * 2); c.fill();
    noiseFill(c, 280, 360, 10, 102);
    return canvas;
}

function wheelhouseMaterials(renderer, mats, floor) {
    const tex = (canvas, ru, rv, colour = true) => {
        const t = new THREE.CanvasTexture(canvas);
        t.wrapS = t.wrapT = THREE.RepeatWrapping;
        t.repeat.set(ru, rv);
        t.anisotropy = 8;
        if (colour) t.colorSpace = THREE.SRGBColorSpace;
        return t;
    };
    const standard = (options) => new THREE.MeshStandardMaterial({ transparent: true, opacity: 0, side: THREE.DoubleSide, ...options });
    const env = interiorEnvironment(renderer);
    const panel = drawPanelling();
    const map = tex(panel.colour, 1 / 1.2, 1 / 2.4), normal = tex(panel.normal, 1 / 1.2, 1 / 2.4, false);
    // Line the joinery up with this floor: v = 0 at the floor.
    map.offset.y = normal.offset.y = -floor / 2.4;
    const twill = tex(drawTwill(), 40, 40, false);
    const added = {
        panelling: standard({ map, normalMap: normal, normalScale: new THREE.Vector2(0.9, 0.9), roughness: 0.36, metalness: 0, envMap: env, envMapIntensity: 0.55 }),
        deckhead: standard({ color: '#ddd5c2', roughness: 0.65, metalness: 0, envMap: env, envMapIntensity: 0.3 }),
        certificate: standard({ map: tex(drawCertificate(), 1, 1), roughness: 0.85, metalness: 0 }),
        lips: standard({ color: '#9a5a4c', roughness: 0.5, metalness: 0 })
    };
    // Give the existing fittings relief and reflections.
    const set = (m, props) => { if (m) { Object.assign(m, props); m.needsUpdate = true; } };
    // Brass in daily use: a little dulled and darkened, not polished show brass.
    set(mats.brass, { color: new THREE.Color('#a8833f'), roughness: 0.38, metalness: 0.8, envMap: env, envMapIntensity: 0.85 });
    set(mats.bronze, { envMap: env, envMapIntensity: 0.6 });
    set(mats.glass, { envMap: env, envMapIntensity: 1.4, roughness: 0.02 });
    set(mats.darkTimber, { roughness: 0.3, envMap: env, envMapIntensity: 0.6 });
    set(mats.timber, { envMap: env, envMapIntensity: 0.5 });
    set(mats.iron, { envMap: env, envMapIntensity: 0.5 });
    for (const k of ['red', 'green', 'telegraph', 'compass', 'clock', 'leather', 'shirt', 'eye']) set(mats[k], { envMap: env, envMapIntensity: 0.5 });
    set(mats.wool, { normalMap: twill, normalScale: new THREE.Vector2(0.6, 0.6), roughness: 0.95, envMap: env, envMapIntensity: 0.3 });
    set(mats.skin, { map: tex(drawSkin(), 6, 6), color: new THREE.Color('#ffffff'), roughness: 0.55, envMap: env, envMapIntensity: 0.35 });
    set(mats.beard, { roughness: 0.9, envMap: env, envMapIntensity: 0.25 });
    set(mats.eye, { roughness: 0.08, metalness: 0.1 });
    set(mats.lampGlass, { color: new THREE.Color('#fff4d8'), emissive: new THREE.Color('#ffb85c'), emissiveIntensity: 1.6, roughness: 0.05 });
    return added;
}

// Faces for the telegraph, compass card, clock and a chart.
function dialTexture(kind) {
    const S = 512, canvas = document.createElement('canvas');
    canvas.width = canvas.height = S;
    const c = canvas.getContext('2d');
    const cx = S / 2;
    c.textAlign = 'center'; c.textBaseline = 'middle';
    if (kind === 'chart') {
        c.fillStyle = '#e9e1c9'; c.fillRect(0, 0, S, S);
        c.strokeStyle = 'rgba(70,90,120,0.6)'; c.lineWidth = 2;
        const random = seededRandom(61);
        for (let k = 0; k < 7; k++) {
            c.beginPath();
            let y = 60 + k * 55;
            c.moveTo(0, y);
            for (let x = 0; x <= S; x += 32) c.lineTo(x, y + Math.sin(x * 0.02 + k) * 18 + (random() - 0.5) * 8);
            c.stroke();
        }
        c.fillStyle = '#c9b98d';
        c.beginPath(); c.moveTo(0, 0); c.lineTo(S * 0.45, 0); c.bezierCurveTo(S * 0.4, S * 0.2, S * 0.2, S * 0.25, 0, S * 0.3); c.fill();
        c.strokeStyle = 'rgba(40,40,40,0.7)'; c.lineWidth = 1;
        for (let k = 0; k < 40; k++) { c.fillStyle = 'rgba(40,40,40,0.55)'; c.font = '14px serif'; c.fillText(String(Math.floor(random() * 30) + 2), 80 + random() * 400, 140 + random() * 340); }
        c.font = 'italic 28px Georgia, serif'; c.fillStyle = 'rgba(40,40,40,0.75)'; c.fillText('Port Phillip Heads', S * 0.6, S * 0.85);
    } else {
        c.fillStyle = kind === 'telegraph' ? '#f3eedf' : '#f5f1e4';
        c.beginPath(); c.arc(cx, cx, cx, 0, Math.PI * 2); c.fill();
        c.strokeStyle = '#222'; c.lineWidth = 6; c.beginPath(); c.arc(cx, cx, cx - 8, 0, Math.PI * 2); c.stroke();
        if (kind === 'compass') {
            for (let k = 0; k < 32; k++) {
                const a = (k / 32) * Math.PI * 2;
                c.fillStyle = k % 8 === 0 ? '#111' : k % 4 === 0 ? '#333' : '#777';
                c.beginPath();
                const len = k % 8 === 0 ? 0.85 : k % 4 === 0 ? 0.62 : 0.4;
                c.moveTo(cx + Math.sin(a) * cx * len, cx - Math.cos(a) * cx * len);
                c.lineTo(cx + Math.sin(a + 0.08) * 30, cx - Math.cos(a + 0.08) * 30);
                c.lineTo(cx + Math.sin(a - 0.08) * 30, cx - Math.cos(a - 0.08) * 30);
                c.fill();
            }
            c.fillStyle = '#8e1d18'; c.font = 'bold 54px Georgia, serif';
            c.fillText('N', cx, 52);
            c.fillStyle = '#111'; c.font = 'bold 40px Georgia, serif';
            c.fillText('S', cx, S - 46); c.fillText('E', S - 44, cx); c.fillText('W', 46, cx);
        } else if (kind === 'clock') {
            c.fillStyle = '#111'; c.font = '44px Georgia, serif';
            const roman = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
            roman.forEach((t, k) => { const a = (k / 12) * Math.PI * 2; c.fillText(t, cx + Math.sin(a) * 190, cx - Math.cos(a) * 190); });
            c.lineWidth = 10; c.lineCap = 'round';
            c.beginPath(); c.moveTo(cx, cx); c.lineTo(cx + 90, cx - 60); c.stroke();
            c.lineWidth = 6; c.beginPath(); c.moveTo(cx, cx); c.lineTo(cx - 30, cx - 150); c.stroke();
        } else {
            // Engine room telegraph: ahead to one side, astern to the other.
            const labels = ['FULL', 'HALF', 'SLOW', 'STAND BY', 'STOP', 'FINISHED', 'SLOW', 'HALF', 'FULL'];
            labels.forEach((t, k) => {
                const a = -Math.PI * 0.8 + (k / (labels.length - 1)) * Math.PI * 1.6;
                c.save(); c.translate(cx, cx); c.rotate(a);
                c.fillStyle = k < 3 ? '#1f5a2a' : k > 5 ? '#8e1d18' : '#111';
                c.font = 'bold 30px Georgia, serif';
                c.fillText(t, 0, -cx * 0.72);
                c.restore();
                c.strokeStyle = '#333'; c.lineWidth = 3;
                const b = a + Math.PI * 0.1;
                c.beginPath(); c.moveTo(cx + Math.sin(b) * cx * 0.55, cx - Math.cos(b) * cx * 0.55); c.lineTo(cx + Math.sin(b) * cx * 0.9, cx - Math.cos(b) * cx * 0.9); c.stroke();
            });
            c.font = 'bold 34px Georgia, serif'; c.fillStyle = '#1f5a2a'; c.fillText('AHEAD', cx - 120, cx + 150);
            c.fillStyle = '#8e1d18'; c.fillText('ASTERN', cx + 120, cx + 150);
            c.fillStyle = '#111'; c.font = '28px Georgia, serif'; c.fillText('ENGINE ROOM', cx, cx + 40);
            c.strokeStyle = '#111'; c.lineWidth = 10; c.lineCap = 'round';
            c.beginPath(); c.moveTo(cx, cx); c.lineTo(cx, cx - 170); c.stroke();
        }
    }
    const t = new THREE.CanvasTexture(canvas);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
}

// Worn manila rope: diagonal lay of strands.
function drawRope() {
    const S = 256, canvas = document.createElement('canvas');
    canvas.width = canvas.height = S;
    const c = canvas.getContext('2d');
    c.fillStyle = '#7b6646'; c.fillRect(0, 0, S, S);
    for (let k = -S; k < S * 2; k += 16) {
        c.strokeStyle = 'rgba(40,30,18,0.55)'; c.lineWidth = 3;
        c.beginPath(); c.moveTo(k, 0); c.lineTo(k + S * 0.6, S); c.stroke();
        c.strokeStyle = 'rgba(200,180,140,0.18)'; c.lineWidth = 4;
        c.beginPath(); c.moveTo(k + 6, 0); c.lineTo(k + 6 + S * 0.6, S); c.stroke();
    }
    noiseFill(c, S, S, 18, 111);
    return canvas;
}

// ── Weathering ───────────────────────────────────────────────────────────
//
// Textures for a working steel tug some years into her life: faded and
// patched paint, rust weeping from seams, rivets and scuppers, paint chipped
// back to red lead, "hungry horse" dents between the frames, weed and slime
// along the waterline, barnacles below it, soot on the funnel, bleached and
// stained decking. All drawn in the browser.

function canvasOf(w, h) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    return c;
}

// A run of rust down the plating from (x, y), canvas pixels, y downwards.
function rustStreak(ctx, x, y, length, width, random, strength = 1) {
    const g = ctx.createLinearGradient(x, y, x, y + length);
    g.addColorStop(0, `rgba(${105 + random() * 30},${58 + random() * 16},${34 + random() * 10},${0.55 * strength})`);
    g.addColorStop(0.3, `rgba(${92 + random() * 20},${54 + random() * 12},${34},${0.3 * strength})`);
    g.addColorStop(1, 'rgba(80,48,30,0)');
    ctx.strokeStyle = g;
    ctx.lineCap = 'round';
    // A few wavering strands so it reads as a run, not a stripe.
    for (let k = 0; k < 3; k++) {
        ctx.lineWidth = width * (0.25 + random() * 0.5);
        ctx.beginPath();
        let px = x + (random() - 0.5) * width;
        ctx.moveTo(px, y);
        for (let t = 0; t <= 1; t += 0.1) {
            px += (random() - 0.5) * width * 0.35;
            ctx.lineTo(px, y + length * t);
        }
        ctx.stroke();
    }
    // The bloom at the source.
    ctx.fillStyle = `rgba(${100 + random() * 25},${55 + random() * 12},30,${0.5 * strength})`;
    ctx.beginPath(); ctx.ellipse(x, y, width * 0.6, width * 0.4, 0, 0, Math.PI * 2); ctx.fill();
}

// Paint chipped back to red lead primer with rust in the middle.
function chip(ctx, x, y, r, random, bump) {
    const pts = 9;
    const shape = () => {
        ctx.beginPath();
        for (let k = 0; k <= pts; k++) {
            const a = (k / pts) * Math.PI * 2, rr = r * (0.55 + random() * 0.6);
            const px = x + Math.cos(a) * rr * 1.4, py = y + Math.sin(a) * rr;
            k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
        }
        ctx.closePath();
    };
    shape(); ctx.fillStyle = `rgba(${96 + random() * 18},${52 + random() * 10},${38},0.75)`; ctx.fill();
    ctx.fillStyle = `rgba(${78 + random() * 20},${46},${30},0.8)`;
    ctx.beginPath(); ctx.ellipse(x, y, r * 0.5, r * 0.35, random(), 0, Math.PI * 2); ctx.fill();
    if (bump) { bump.fillStyle = 'rgba(60,60,60,0.8)'; bump.beginPath(); bump.ellipse(x, y, r * 1.2, r * 0.9, 0, 0, Math.PI * 2); bump.fill(); }
}

// Hull plating 16 m by 8 m (v = height above the keel).
function drawWeatheredHull(waterline) {
    const W = 16 * PX, H = 8 * PX;
    const colour = canvasOf(W, H), bump = canvasOf(W, H), rough = canvasOf(W, H);
    const c = colour.getContext('2d'), b = bump.getContext('2d'), r = rough.getContext('2d');
    const yPx = (y) => H - y * PX;
    const wl = yPx(waterline);
    const random = seededRandom(301);

    // Topsides: faded black, patched where she has been touched up.
    c.fillStyle = '#202122'; c.fillRect(0, 0, W, wl);
    blotches(c, W, wl, 220, ['rgba(80,78,72,0.16)', 'rgba(0,0,0,0.25)', 'rgba(60,52,44,0.14)'], 302, [30, 200]);
    for (let k = 0; k < 14; k++) {       // touched-up patches of fresher black
        c.fillStyle = `rgba(12,12,12,${0.12 + random() * 0.12})`;
        c.fillRect(random() * W, random() * wl, 60 + random() * 260, 30 + random() * 120);
    }
    // Antifouling below the waterline, faded and patchy.
    c.fillStyle = '#54281d'; c.fillRect(0, wl, W, H - wl);
    c.save(); c.translate(0, wl);
    blotches(c, W, H - wl, 200, ['rgba(140,70,50,0.18)', 'rgba(30,10,6,0.25)', 'rgba(90,80,60,0.14)'], 303, [20, 140]);
    c.restore();

    // Plating: lapped strakes, staggered butts, rivets; frames every 53 cm
    // with the plating sagging slightly between them.
    b.fillStyle = '#808080'; b.fillRect(0, 0, W, H);
    const frame = 0.53 * PX;
    for (let x = 0; x < W; x += frame) {
        const g = b.createLinearGradient(x, 0, x + frame, 0);
        g.addColorStop(0, 'rgba(255,255,255,0.10)'); g.addColorStop(0.5, 'rgba(0,0,0,0.10)'); g.addColorStop(1, 'rgba(255,255,255,0.10)');
        b.fillStyle = g; b.fillRect(x, 0, frame, H);
    }
    const strake = 0.85, butt = 5.4, pitch = 0.075;
    const seams = [];
    for (let k = 0, y = strake; y < 8; k++, y += strake) {
        const py = yPx(y);
        seams.push(py);
        c.fillStyle = 'rgba(0,0,0,0.4)'; c.fillRect(0, py, W, 2);
        b.fillStyle = '#a0a0a0'; b.fillRect(0, py - 10, W, 10);
        b.fillStyle = '#4a4a4a'; b.fillRect(0, py, W, 2);
        for (let x = 0; x < W; x += pitch * PX) {
            for (const dy of [-6, -16]) {
                b.fillStyle = '#d0d0d0'; b.beginPath(); b.arc(x + (dy === -16 ? pitch * PX / 2 : 0), py + dy, 2.3, 0, Math.PI * 2); b.fill();
                // Some rivet heads weep rust.
                if (py < wl && random() < 0.018) {
                    rustStreak(c, x, py + dy, 15 + random() * 70, 2 + random() * 2, random, 0.6);
                    r.fillStyle = 'rgba(255,255,255,0.5)'; r.fillRect(x - 3, py + dy, 6, 60);
                }
            }
        }
        const offset = (k % 2) * butt / 2;
        for (let x = offset; x < 16; x += butt) {
            const px = x * PX, top = yPx(y + strake);
            c.fillStyle = 'rgba(0,0,0,0.35)'; c.fillRect(px, top, 2, py - top);
            b.fillStyle = '#5a5a5a'; b.fillRect(px, top, 2, py - top);
            if (py < wl && random() < 0.35) rustStreak(c, px, py - 4, 30 + random() * 100, 3 + random() * 3, random, 0.7);
        }
    }
    // Scuppers and freeing ports high on the side: long rust runs.
    for (let x = random() * 200; x < W; x += 140 + random() * 260) {
        const y = yPx(3.7 + random() * 1.2);
        rustStreak(c, x, y, 100 + random() * 220, 5 + random() * 5, random, 0.75);
    }
    // Paint chipped back to primer, mostly high up where lines and fenders rub.
    for (let k = 0; k < 520; k++) {
        const nearSeam = random() < 0.6;
        const y = nearSeam ? seams[Math.floor(random() * seams.length)] - random() * 18 : yPx(3.0 + Math.pow(random(), 0.6) * 3.0);
        if (y > wl) continue;
        chip(c, random() * W, y, 1 + Math.pow(random(), 3) * 7, random, b);
    }
    // Fender scuffs: pale horizontal rubs.
    for (let k = 0; k < 30; k++) {
        const x = random() * W, y = yPx(3.0 + random() * 1.6), w = 80 + random() * 260;
        const g = c.createLinearGradient(x, 0, x + w, 0);
        g.addColorStop(0, 'rgba(160,150,135,0)'); g.addColorStop(0.5, 'rgba(160,150,135,0.22)'); g.addColorStop(1, 'rgba(160,150,135,0)');
        c.fillStyle = g; c.fillRect(x, y, w, 5 + random() * 10);
    }

    // Waterline: a band of weed and slime, a salt and scum line above it,
    // barnacles thickening towards it from below.
    const weedTop = wl - 0.14 * PX, weedBottom = wl + 0.38 * PX;
    for (let x = 0; x < W; x += 2) {
        const top = weedTop + Math.sin(x * 0.013) * 5 + (random() - 0.5) * 8;
        const g = c.createLinearGradient(0, top, 0, weedBottom + random() * 20);
        g.addColorStop(0, 'rgba(70,72,38,0)'); g.addColorStop(0.15, 'rgba(66,70,36,0.85)');
        g.addColorStop(0.6, 'rgba(48,56,30,0.8)'); g.addColorStop(1, 'rgba(48,56,30,0)');
        c.fillStyle = g; c.fillRect(x, top, 2, weedBottom - top + 20);
    }
    c.fillStyle = 'rgba(190,185,170,0.35)'; c.fillRect(0, weedTop - 10, W, 4);
    c.fillStyle = 'rgba(190,185,170,0.15)'; c.fillRect(0, weedTop - 22, W, 8);
    const slime = c.createLinearGradient(0, wl, 0, wl + 1.2 * PX);
    slime.addColorStop(0, 'rgba(58,62,40,0.55)'); slime.addColorStop(1, 'rgba(58,62,40,0)');
    c.fillStyle = slime; c.fillRect(0, wl, W, 1.2 * PX);
    for (let k = 0; k < 2600; k++) {
        const y = wl + 0.05 * PX + Math.pow(random(), 3) * (H - wl);
        const x = random() * W, rr = 0.6 + Math.pow(random(), 2) * 2.2;
        c.fillStyle = `rgba(${165 + random() * 30},${160 + random() * 25},${145},${0.18 + random() * 0.22})`;
        c.beginPath(); c.arc(x, y, rr, 0, Math.PI * 2); c.fill();
        b.fillStyle = 'rgba(210,210,210,0.6)'; b.beginPath(); b.arc(x, y, rr, 0, Math.PI * 2); b.fill();
    }

    // Roughness: paint semi-gloss, rust, weed and antifouling rough.
    r.globalCompositeOperation = 'source-over';
    r.fillStyle = '#8c8c8c'; r.fillRect(0, 0, W, wl);
    r.fillStyle = '#cfcfcf'; r.fillRect(0, wl, W, H - wl);
    r.fillStyle = '#ececec'; r.fillRect(0, weedTop, W, weedBottom - weedTop);
    noiseFill(c, W, H, 12, 304);
    noiseFill(b, W, H, 16, 305);
    noiseFill(r, W, H, 20, 306);
    return { colour, bump, rough };
}

// The deckhouse sides, 4 m long by 2.4 m from 0.3 m below the deck line:
// grime splashed up from the deck, streaks down from the roof edge, rust
// at the rivets of the lower seam.
function drawWeatheredDeckhouse(colour = '#4a4339', weathering = 1) {
    const W = 4 * PX * 2, H = Math.round(2.4 * PX * 2);
    const canvas = canvasOf(W, H), c = canvas.getContext('2d');
    const random = seededRandom(401);
    c.fillStyle = colour; c.fillRect(0, 0, W, H);
    // Everything after the base coat is wear, scaled by the data's weathering
    // (1 as before; lower for a ship photographed fresh from a refit).
    c.globalAlpha = weathering;
    blotches(c, W, H, 70, ['rgba(255,250,235,0.05)', 'rgba(0,0,0,0.14)'], 402, [30, 160]);
    // Streaks from the roof edge (canvas top).
    for (let x = 0; x < W; x += 6 + random() * 24) {
        const len = 40 + random() * H * 0.6;
        const dark = random() < 0.7;
        const g = c.createLinearGradient(0, 0, 0, len);
        g.addColorStop(0, dark ? 'rgba(10,8,6,0.35)' : 'rgba(200,195,180,0.18)');
        g.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = g; c.fillRect(x, 0, 2 + random() * 5, len);
    }
    // Splash zone at the bottom.
    const splash = c.createLinearGradient(0, H, 0, H - 0.7 * PX * 2);
    splash.addColorStop(0, 'rgba(30,22,14,0.6)'); splash.addColorStop(1, 'rgba(30,22,14,0)');
    c.fillStyle = splash; c.fillRect(0, H - 0.7 * PX * 2, W, 0.7 * PX * 2);
    // Lower seam with rivets and rust.
    const seam = H - 0.45 * PX * 2;
    c.fillStyle = 'rgba(0,0,0,0.35)'; c.fillRect(0, seam, W, 2);
    for (let x = 4; x < W; x += 0.075 * PX * 2) {
        c.fillStyle = 'rgba(20,18,16,0.6)'; c.beginPath(); c.arc(x, seam - 8, 2.4, 0, Math.PI * 2); c.fill();
        if (random() < 0.08) rustStreak(c, x, seam - 8, 20 + random() * 60, 3, random, 0.6);
    }
    for (let k = 0; k < 60; k++) chip(c, random() * W, random() * H, 1 + Math.pow(random(), 3) * 4, random);
    c.globalAlpha = 1;
    noiseFill(c, W, H, 9 * weathering, 403);
    return canvas;
}

// Funnel: heat-faded body, a sooty black top, soot and rust running down
// under it, rivet bands, grime at the foot.
function drawWeatheredFunnel(colour = '#c4a165', topFraction = 0.17, weathering = 1) {
    const W = 512, H = 1024, top = Math.round(H * topFraction);
    const canvas = canvasOf(W, H), c = canvas.getContext('2d');
    const random = seededRandom(501);
    c.fillStyle = colour; c.fillRect(0, 0, W, H);
    c.globalAlpha = weathering;
    // Faded towards the top by the heat.
    const fade = c.createLinearGradient(0, top, 0, H);
    fade.addColorStop(0, 'rgba(230,200,180,0.22)'); fade.addColorStop(0.5, 'rgba(230,200,180,0.06)'); fade.addColorStop(1, 'rgba(0,0,0,0.12)');
    c.fillStyle = fade; c.fillRect(0, top, W, H - top);
    blotches(c, W, H, 50, ['rgba(255,255,255,0.05)', 'rgba(0,0,0,0.12)'], 502, [20, 90]);
    // Black top, sooty and a little rusty.
    c.globalAlpha = 1;
    c.fillStyle = '#121212'; c.fillRect(0, 0, W, top);
    c.globalAlpha = weathering;
    blotches(c, W, top, 40, ['rgba(80,50,30,0.25)', 'rgba(40,40,40,0.3)'], 503, [10, 60]);
    // Soot and rust running down from it.
    for (let x = 0; x < W; x += 4 + random() * 14) {
        const len = 30 + random() * 260, rust = random() < 0.25;
        const g = c.createLinearGradient(0, top, 0, top + len);
        g.addColorStop(0, rust ? 'rgba(120,55,25,0.55)' : 'rgba(15,15,15,0.55)'); g.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = g; c.fillRect(x, top, 2 + random() * 6, len);
    }
    // Rivet bands where the funnel rings join.
    for (const v of [0.3, 0.52, 0.74]) {
        const y = Math.round(H * v);
        c.fillStyle = 'rgba(0,0,0,0.25)'; c.fillRect(0, y, W, 3);
        for (let x = 3; x < W; x += 9) { c.fillStyle = 'rgba(0,0,0,0.4)'; c.beginPath(); c.arc(x, y - 6, 1.8, 0, Math.PI * 2); c.fill(); }
        for (let k = 0; k < 6; k++) rustStreak(c, random() * W, y, 20 + random() * 80, 3, random, 0.6);
    }
    const foot = c.createLinearGradient(0, H, 0, H - 120);
    foot.addColorStop(0, 'rgba(20,15,10,0.5)'); foot.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = foot; c.fillRect(0, H - 120, W, 120);
    c.globalAlpha = 1;
    noiseFill(c, W, H, 9 * weathering, 504);
    return canvas;
}

// Deck planking, sun-bleached to silver grey, dirt in the seams, stains.
function drawWeatheredDeck() {
    const W = 8 * PX, H = 4 * PX;
    const colour = canvasOf(W, H), bump = canvasOf(W, H);
    const c = colour.getContext('2d'), b = bump.getContext('2d');
    const random = seededRandom(601);
    const plank = 0.14 * PX;
    b.fillStyle = '#909090'; b.fillRect(0, 0, W, H);
    for (let y = 0; y < H; y += plank) {
        let x = -random() * 5 * PX;
        while (x < W) {
            const len = (4 + random() * 3) * PX;
            const t = 128 + random() * 34;
            c.fillStyle = `rgb(${t + 6},${t + 2},${t - 8})`;
            c.fillRect(x, y, len, plank);
            for (let gk = 0; gk < 16; gk++) {
                c.strokeStyle = `rgba(${70 + random() * 30},${66 + random() * 25},${58},${0.12 + random() * 0.15})`;
                c.lineWidth = 0.8 + random();
                c.beginPath();
                const gy = y + random() * plank;
                c.moveTo(x, gy);
                for (let gx = x; gx < x + len; gx += 40) c.lineTo(gx, gy + Math.sin(gx * 0.01 + gk) * 1.4);
                c.stroke();
            }
            c.fillStyle = '#2b2620'; c.fillRect(x, y, 3, plank);
            b.fillStyle = '#404040'; b.fillRect(x, y, 3, plank);
            x += len;
        }
        c.fillStyle = '#26211b'; c.fillRect(0, y, W, 3);
        b.fillStyle = '#3c3c3c'; b.fillRect(0, y, W, 3);
    }
    // Dirt, oil and rust stains.
    blotches(c, W, H, 70, ['rgba(60,50,38,0.22)', 'rgba(110,60,30,0.16)', 'rgba(220,215,200,0.08)'], 602, [10, 90]);
    noiseFill(c, W, H, 14, 603);
    noiseFill(b, W, H, 12, 604);
    return { colour, bump };
}

// Black-painted steel fittings: bitts, bows, rails, fittings. 2 m square.
function drawRustyBlack() {
    const S = 512, canvas = canvasOf(S, S), c = canvas.getContext('2d');
    const random = seededRandom(701);
    c.fillStyle = '#1e1d1c'; c.fillRect(0, 0, S, S);
    blotches(c, S, S, 60, ['rgba(70,64,58,0.2)', 'rgba(0,0,0,0.3)'], 702, [10, 60]);
    for (let k = 0; k < 90; k++) chip(c, random() * S, random() * S, 1 + Math.pow(random(), 3) * 5, random);
    for (let k = 0; k < 18; k++) rustStreak(c, random() * S, random() * S, 20 + random() * 90, 2 + random() * 2, random, 0.55);
    noiseFill(c, S, S, 14, 703);
    return canvas;
}

// Off-white paint gone grubby: the boat, rails, lifebuoys, sidelight screens.
function drawGrimyWhite() {
    const S = 512, canvas = canvasOf(S, S), c = canvas.getContext('2d');
    const random = seededRandom(801);
    c.fillStyle = '#d9d4c6'; c.fillRect(0, 0, S, S);
    blotches(c, S, S, 60, ['rgba(120,110,90,0.14)', 'rgba(255,255,255,0.10)'], 802, [10, 80]);
    for (let x = 0; x < S; x += 6 + random() * 20) {
        const len = 20 + random() * 140, g = c.createLinearGradient(0, 0, 0, len);
        g.addColorStop(0, 'rgba(90,80,62,0.22)'); g.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = g; c.fillRect(x, random() * S, 2 + random() * 3, len);
    }
    for (let k = 0; k < 12; k++) rustStreak(c, random() * S, random() * S, 20 + random() * 70, 2 + random() * 2, random, 0.45);
    noiseFill(c, S, S, 10, 803);
    return canvas;
}

// A soft, bluish overcast all round, for some sheen on the paint and steel
// outside (the wheelhouse has its own).
let exteriorEnv = null;
function exteriorEnvironment(renderer) {
    if (exteriorEnv || !renderer) return exteriorEnv;
    const scene = new THREE.Scene();
    const canvas = canvasOf(8, 256), c = canvas.getContext('2d');
    const g = c.createLinearGradient(0, 0, 0, 256);
    g.addColorStop(0, '#cfe0e6'); g.addColorStop(0.45, '#7f9eab'); g.addColorStop(0.55, '#4d6870'); g.addColorStop(1, '#2a3330');
    c.fillStyle = g; c.fillRect(0, 0, 8, 256);
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    scene.add(new THREE.Mesh(new THREE.SphereGeometry(10, 32, 16), new THREE.MeshBasicMaterial({ map: tex, side: THREE.BackSide })));
    const pmrem = new THREE.PMREMGenerator(renderer);
    exteriorEnv = pmrem.fromScene(scene, 0.04).texture;
    pmrem.dispose();
    return exteriorEnv;
}

function applyExteriorEnvironment(mats, renderer) {
    const env = exteriorEnvironment(renderer);
    if (!env) return;
    const set = (m, k) => { if (m && !m.envMap) { m.envMap = env; m.envMapIntensity = k; m.needsUpdate = true; } };
    set(mats.hull, 0.45); set(mats.deckhouse, 0.4); set(mats.paint, 0.4); set(mats.funnel, 0.35);
    set(mats.deck, 0.3); set(mats.blackSteel, 0.5); set(mats.wire, 0.4); set(mats.boat, 0.35);
    set(mats.mast, 0.3); set(mats.rope, 0.15); set(mats.name, 0.3); set(mats.weatheredTimber, 0.2);
    set(mats.canvas, 0.2); set(mats.rubbing, 0.35); set(mats.fender, 0.1);
}

function drawName(text) {
    // 512 px for four letters, wider for a longer name (the plane on the
    // bow is sized from the canvas width).
    const step = 112, width = Math.max(512, text.length * step + 64);
    const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = 128;
    const c = canvas.getContext('2d');
    c.fillStyle = '#f2efe6';
    c.font = 'bold 92px "Helvetica Neue", Arial, sans-serif';
    c.textAlign = 'center'; c.textBaseline = 'middle';
    const x0 = width / 2 - ((text.length - 1) * step) / 2;
    [...text].forEach((ch, i) => c.fillText(ch, x0 + i * step, 68));
    const t = new THREE.CanvasTexture(canvas);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
}

function makeTextSprite(text) {
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 160;
    const ctx = canvas.getContext('2d');
    ctx.font = '600 64px -apple-system, "Segoe UI", Roboto, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineWidth = 10;
    ctx.strokeStyle = 'rgba(0, 20, 34, 0.8)';
    ctx.strokeText(text, 512, 80);
    ctx.fillStyle = '#dff7ff';
    ctx.fillText(text, 512, 80);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false, depthTest: false, fog: false }));
    sprite.scale.set(6.4, 1, 1);
    sprite.renderOrder = 21;
    return sprite;
}

// ── VR card ──────────────────────────────────────────────────────────────

function makeVrCard() {
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 1024;
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    const material = new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false, fog: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), material);
    mesh.renderOrder = 30;
    mesh.visible = false;
    mesh.raycast = () => {};
    let current = null;

    const render = (poi) => {
        current = poi;
        const height = drawCard(canvas, poi, () => { if (current === poi) render(poi); });
        // Show only the part of the canvas the card uses.
        texture.repeat.set(1, height / canvas.height);
        texture.offset.set(0, 1 - height / canvas.height);
        texture.needsUpdate = true;
        mesh.scale.set(PANEL_WIDTH, PANEL_WIDTH * height / canvas.width, 1);
        return canvas;
    };

    const right = new THREE.Vector3();
    return {
        mesh,
        render,
        show(poi, eye, forward) {
            render(poi);
            // Off to the right of where you are looking, so the marker stays
            // in view, at about the height you are looking (within reason).
            const flat = new THREE.Vector3(forward.x, 0, forward.z);
            if (flat.lengthSq() < 1e-6) flat.set(0, 0, -1);
            flat.normalize();
            right.set(-flat.z, 0, flat.x);
            const pitch = THREE.MathUtils.clamp(Math.asin(THREE.MathUtils.clamp(forward.y, -1, 1)), -0.6, 0.25);
            const direction = flat.clone().multiplyScalar(Math.cos(0.45)).addScaledVector(right, Math.sin(0.45))
                .multiplyScalar(Math.cos(pitch));
            direction.y = Math.sin(pitch);
            mesh.position.copy(eye).addScaledVector(direction, PANEL_DISTANCE);
            mesh.lookAt(eye);
            mesh.visible = true;
        },
        hide() { mesh.visible = false; current = null; }
    };
}

// Draws a card onto the canvas and returns the height used. Pictures load
// in the background and call redraw when ready.
const images = new Map();
function drawCard(canvas, poi, redraw) {
    const ctx = canvas.getContext('2d');
    const W = canvas.width;
    const pad = 48;
    ctx.clearRect(0, 0, W, canvas.height);

    let image = null;
    if (poi.photo) {
        image = images.get(poi.photo);
        if (!image) {
            image = new Image();
            image.onload = redraw;
            image.src = poi.photo;
            images.set(poi.photo, image);
        }
        if (!image.complete || !image.naturalWidth) image = null;
    }

    const imageHeight = image ? Math.round((W - pad * 2) * 9 / 16) : 0;
    ctx.font = '400 34px -apple-system, "Segoe UI", Roboto, sans-serif';
    const bodyLines = wrap(ctx, poi.text || '', W - pad * 2);
    const sourceText = `${poi.approximate ? 'Position approximate. ' : ''}${image && poi.photoCredit ? poi.photoCredit + '. ' : ''}Source: ${poi.source || ''}`;
    ctx.font = '400 26px -apple-system, "Segoe UI", Roboto, sans-serif';
    const sourceLines = wrap(ctx, sourceText, W - pad * 2);
    const height = Math.min(canvas.height,
        pad + (image ? imageHeight + 32 : 0) + 64 + 44 + 24 + bodyLines.length * 46 + 24 + sourceLines.length * 34 + pad);

    roundRect(ctx, 0, 0, W, height, 36);
    ctx.fillStyle = 'rgba(2, 22, 36, 0.92)';
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.strokeStyle = 'rgba(255, 211, 107, 0.8)';
    ctx.stroke();

    let y = pad;
    if (image) {
        ctx.save();
        roundRect(ctx, pad, y, W - pad * 2, imageHeight, 18);
        ctx.clip();
        const scale = Math.max((W - pad * 2) / image.naturalWidth, imageHeight / image.naturalHeight);
        const w = image.naturalWidth * scale;
        const h = image.naturalHeight * scale;
        ctx.drawImage(image, pad + (W - pad * 2 - w) / 2, y + (imageHeight - h) / 2, w, h);
        ctx.restore();
        y += imageHeight + 32;
    }
    ctx.fillStyle = '#ffffff';
    ctx.textBaseline = 'top';
    ctx.textAlign = 'left';
    ctx.font = '600 54px -apple-system, "Segoe UI", Roboto, sans-serif';
    ctx.fillText(`${poi.number}. ${poi.title}`, pad, y);
    y += 64;
    ctx.fillStyle = '#ffd36b';
    ctx.font = '500 30px -apple-system, "Segoe UI", Roboto, sans-serif';
    ctx.fillText(poi.built || '', pad, y);
    y += 44 + 24;
    ctx.fillStyle = '#d6e9f5';
    ctx.font = '400 34px -apple-system, "Segoe UI", Roboto, sans-serif';
    for (const line of bodyLines) { ctx.fillText(line, pad, y); y += 46; }
    y += 24;
    ctx.fillStyle = '#86a9bf';
    ctx.font = '400 26px -apple-system, "Segoe UI", Roboto, sans-serif';
    for (const line of sourceLines) { ctx.fillText(line, pad, y); y += 34; }
    return height;
}

function wrap(ctx, text, width) {
    const lines = [];
    let line = '';
    for (const word of text.split(/\s+/)) {
        const test = line ? `${line} ${word}` : word;
        if (ctx.measureText(test).width > width && line) {
            lines.push(line);
            line = word;
        } else {
            line = test;
        }
    }
    if (line) lines.push(line);
    return lines;
}

function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
}

// ── Depth gauge (VR, left wrist) ─────────────────────────────────────────

function makeGauge() {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 384;
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const material = new THREE.MeshBasicMaterial({ map: texture, transparent: true, fog: false, depthWrite: false });
    const mesh = new THREE.Mesh(new THREE.CircleGeometry(0.04, 48), material);
    mesh.renderOrder = 25;
    mesh.raycast = () => {};
    // On the back of the wrist, tilted towards you when you raise your arm.
    mesh.position.set(0, 0.035, 0.09);
    mesh.rotation.set(-Math.PI / 2 + 0.5, 0, 0);
    // Circle UVs map to the square canvas.

    return {
        mesh,
        draw({ depth, max, seconds, rate }) {
            const ctx = canvas.getContext('2d');
            const s = canvas.width;
            const cx = s / 2;
            ctx.clearRect(0, 0, s, s);
            ctx.beginPath();
            ctx.arc(cx, cx, s / 2 - 4, 0, Math.PI * 2);
            ctx.fillStyle = '#04121d';
            ctx.fill();
            ctx.lineWidth = 8;
            ctx.strokeStyle = '#ffd36b';
            ctx.stroke();

            const fast = rate > ASCENT_WARN;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillStyle = '#7fa3ba';
            ctx.font = '600 30px -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillText('DEPTH', cx, 84);
            ctx.fillStyle = '#ffffff';
            ctx.font = '700 104px -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillText(depth.toFixed(1), cx - 18, 160);
            ctx.font = '600 40px -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillText('m', cx + 118, 176);

            ctx.font = '500 32px -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillStyle = '#d6e9f5';
            const minutes = Math.floor(seconds / 60);
            const secs = Math.floor(seconds % 60);
            ctx.fillText(`MAX ${max.toFixed(1)} m`, cx, 232);
            ctx.fillText(`TIME ${minutes}:${String(secs).padStart(2, '0')}`, cx, 274);

            ctx.font = fast ? '700 34px -apple-system, "Segoe UI", Roboto, sans-serif' : '500 28px -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillStyle = fast ? '#ff5a4f' : '#7fa3ba';
            const shown = Math.abs(rate) < 0.5 ? 0 : rate;
            ctx.fillText(fast ? 'SLOW DOWN' : `${shown > 0 ? 'UP' : shown < 0 ? 'DOWN' : 'RATE'} ${Math.abs(shown).toFixed(0)} m/min`, cx, 320);
            texture.needsUpdate = true;
            return canvas;
        }
    };
}

// ── Browser panel and card ───────────────────────────────────────────────

function makeDesktopUi(parent) {
    const panel = document.createElement('div');
    panel.className = 'wx-panel';
    panel.hidden = true;
    panel.innerHTML = `
        <button type="button" class="wx-panel__toggle" aria-expanded="true">Explore the wreck</button>
        <div class="wx-panel__body">
            <ol class="wx-panel__pois"></ol>
            <div class="wx-panel__then" hidden>
                <label class="wx-panel__label" for="wx-then">Then and now</label>
                <input id="wx-then" type="range" min="0" max="1" step="0.01" value="0">
                <div class="wx-panel__scale"><span>Today</span><span class="wx-panel__built"></span></div>
                <p class="wx-panel__note"></p>
                <button type="button" class="wx-panel__inside" hidden>Step into the wheelhouse</button>
            </div>
            <p class="wx-panel__depth" title=""></p>
        </div>`;
    if (parent) parent.appendChild(panel);
    const toggle = panel.querySelector('.wx-panel__toggle');
    const list = panel.querySelector('.wx-panel__pois');
    const then = panel.querySelector('.wx-panel__then');
    const slider = panel.querySelector('#wx-then');
    const depthEl = panel.querySelector('.wx-panel__depth');
    toggle.addEventListener('click', () => {
        const open = panel.classList.toggle('is-collapsed') === false;
        toggle.setAttribute('aria-expanded', String(open));
    });
    // Start collapsed on small screens.
    if (window.matchMedia(PHONE).matches) {
        panel.classList.add('is-collapsed');
        toggle.setAttribute('aria-expanded', 'false');
    }
    let onBlend = () => {};
    let onInside = () => {};
    const insideButton = panel.querySelector('.wx-panel__inside');
    insideButton.addEventListener('click', () => onInside());
    slider.addEventListener('input', () => onBlend(Number(slider.value)));
    let lastDepth = '';

    return {
        show(state, handlers) {
            onBlend = handlers.onBlend;
            list.innerHTML = '';
            for (const m of state.markers) {
                const poi = m.userData.poi;
                const li = document.createElement('li');
                const button = document.createElement('button');
                button.type = 'button';
                button.dataset.id = poi.id;
                button.innerHTML = `<span class="wx-num">${poi.number}</span>`;
                button.append(document.createTextNode(poi.title));
                button.addEventListener('click', () => handlers.onPoi(poi));
                li.appendChild(button);
                list.appendChild(li);
            }
            list.hidden = state.markers.length === 0;
            then.hidden = !handlers.hasGhost;
            insideButton.hidden = !handlers.hasInside;
            onInside = handlers.onInside;
            if (state.data.ghost) {
                panel.querySelector('.wx-panel__built').textContent = state.data.ghost.sliderLabel
                    || (state.data.built?.match(/\d{4}/)?.[0] || 'As built') + ' (indicative)';
                panel.querySelector('.wx-panel__note').textContent = state.data.ghost.note || '';
            }
            depthEl.title = state.data.seabedDepthNote || '';
            slider.value = '0';
            panel.hidden = false;
        },
        hide() { panel.hidden = true; },
        collapse() {
            panel.classList.add('is-collapsed');
            toggle.setAttribute('aria-expanded', 'false');
        },
        select(id) {
            for (const b of list.querySelectorAll('button')) b.classList.toggle('is-active', b.dataset.id === id);
        },
        setBlend(value) { slider.value = String(value); },
        setInside(inside) { insideButton.textContent = inside ? 'Step back out' : 'Step into the wheelhouse'; },
        setDepth(depth, seabed) {
            const text = seabed ? `Depth ${depth.toFixed(1)} m (seabed ${seabed} m)` : '';
            if (text !== lastDepth) { depthEl.textContent = text; lastDepth = text; }
        }
    };
}

function makeCard(parent) {
    const card = document.createElement('aside');
    card.className = 'wx-card';
    card.hidden = true;
    card.innerHTML = `
        <button type="button" class="wx-card__close" aria-label="Close">&times;</button>
        <img class="wx-card__photo" alt="">
        <h2 class="wx-card__title"></h2>
        <p class="wx-card__built"></p>
        <p class="wx-card__text"></p>
        <p class="wx-card__source"></p>`;
    parent.appendChild(card);
    const photo = card.querySelector('.wx-card__photo');
    card.querySelector('.wx-card__close').addEventListener('click', () => { card.hidden = true; });
    return {
        show(poi) {
            photo.hidden = !poi.photo;
            if (poi.photo) {
                photo.src = poi.photo;
                photo.alt = poi.photoAlt || poi.title;
            }
            card.querySelector('.wx-card__title').textContent = `${poi.number}. ${poi.title}`;
            card.querySelector('.wx-card__built').textContent = poi.built || '';
            card.querySelector('.wx-card__text').textContent = poi.text || '';
            card.querySelector('.wx-card__source').textContent =
                `${poi.approximate ? 'Position approximate. ' : ''}${poi.photoCredit ? poi.photoCredit + '. ' : ''}Source: ${poi.source || ''}`;
            card.hidden = false;
        },
        hide() { card.hidden = true; }
    };
}
