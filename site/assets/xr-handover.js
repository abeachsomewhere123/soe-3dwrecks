// Passing the headset around. Shared by /view/ and /ar/.
//
// Taking a Quest off usually just pauses VR or AR, and putting it back on
// carries on. If the headset ends the session anyway (it went to sleep, or
// someone pressed the Meta button and quit), this:
//
//  - shows a full-screen "Back into VR" (or AR) button in the browser view,
//    so the next person needs one tap with a controller to carry on;
//  - in VR, puts you back where you were, on the same wreck, instead of at
//    the start (within RESUME_MINUTES; leaving with the wrist button starts
//    the next dive afresh).
//
// The wrist "Exit" button (vr-exit.js) fires 'soe-xr-exit' first, so a
// deliberate exit doesn't bring the button up.

const RESUME_MINUTES = 15;

const COPY = {
    vr: { heading: 'Back into VR', detail: 'The headset left VR. Tap to carry on where you were.', go: 'Back into VR', buttonId: 'VRButton' },
    ar: { heading: 'Back into AR', detail: 'The headset left AR. Tap to carry on, then put the wreck back on a table.', go: 'Back into AR', buttonId: 'ARButton' }
};

export function addXrHandover(viewer, mode) {
    const copy = COPY[mode];
    const below = viewer.belowViewer;
    const renderer = below?.renderer;
    if (!copy || !renderer) return;

    let deliberate = false;
    window.addEventListener('soe-xr-exit', () => { deliberate = true; });

    // Where the VR rig is, kept up to date while in VR (BelowJS moves the
    // camera back to the browser view as the session ends, so it can't be
    // read afterwards).
    let last = null;
    let resume = null;   // what `last` was when the session ended
    if (mode === 'vr') {
        below.on('before-render', () => {
            if (!renderer.xr.isPresenting) return;
            const rig = below.cameraManager?.camera?.parent;
            if (!rig || rig === below.sceneManager?.scene) return;
            last = {
                model: viewer.currentModelKey,
                at: Date.now(),
                position: rig.position.clone(),
                quaternion: rig.quaternion.clone()
            };
        });
        // BelowJS puts the rig at the wreck's start position when VR starts;
        // after that, put it back where it was.
        below.on('vr-session-start', () => {
            const saved = resume;
            resume = null;
            if (!saved) return;
            if (saved.model !== viewer.currentModelKey) return;
            if (Date.now() - saved.at > RESUME_MINUTES * 60000) return;
            const rig = below.cameraManager?.camera?.parent;
            if (!rig) return;
            rig.position.copy(saved.position);
            rig.quaternion.copy(saved.quaternion);
        });
        // A new wreck starts at its own start position.
        viewer.on('modelLoaded', () => {
            if (last && last.model !== viewer.currentModelKey) last = null;
            if (resume && resume.model !== viewer.currentModelKey) resume = null;
        });
    }

    const overlay = makeOverlay(copy);
    renderer.xr.addEventListener('sessionstart', () => {
        overlay.hidden = true;
    });
    renderer.xr.addEventListener('sessionend', () => {
        if (deliberate) {
            deliberate = false;
            last = resume = null;
            return;
        }
        resume = last;
        overlay.hidden = false;
    });
}

function makeOverlay(copy) {
    // Same look as the "Ready to dive" prompt (xr-prompt.js styles).
    const overlay = document.createElement('div');
    overlay.className = 'soe-xr';
    overlay.hidden = true;
    overlay.innerHTML = `
        <div class="soe-xr__card" role="dialog" aria-modal="true">
            <h2></h2>
            <p></p>
            <button class="soe-xr__go" type="button"></button>
            <button class="soe-xr__skip" type="button">Stay in browser view</button>
        </div>`;
    overlay.querySelector('h2').textContent = copy.heading;
    overlay.querySelector('p').textContent = copy.detail;
    const go = overlay.querySelector('.soe-xr__go');
    go.textContent = copy.go;
    go.style.padding = '22px';
    go.style.fontSize = '1.25rem';
    overlay.querySelector('.soe-xr__skip').addEventListener('click', () => { overlay.hidden = true; });
    go.addEventListener('click', () => {
        const button = document.getElementById(copy.buttonId);
        overlay.hidden = true;
        if (button && !button.disabled) button.click();
    });
    document.body.appendChild(overlay);
    return overlay;
}
