// Phones and tablets: go full screen on the first tap.
//
// Browsers only allow full screen from a tap or click, never on load, so
// the page asks on the first tap on the wreck (or the page itself). Taps on
// links and buttons are left alone: a link leaves the page anyway, and the
// viewer's own full-screen button would undo it. Leaving full screen (the
// back gesture) stops it asking again until the browser tab is closed.
//
// Not on desktops (mouse), in VR headsets (taps there are for Enter VR) or
// when the site already runs full screen from the home screen. iPhone
// Safari has no full screen for pages: there, Add to Home Screen does it.

const OFF_KEY = 'soe-fullscreen-off';
const HEADSET = /OculusBrowser|Quest|Pico|Wolvic/i;

export function autoFullscreen() {
    const root = document.documentElement;
    const request = root.requestFullscreen || root.webkitRequestFullscreen;
    const current = () => document.fullscreenElement || document.webkitFullscreenElement;
    if (!request) return;
    if (!window.matchMedia('(pointer: coarse)').matches) return;
    if (window.matchMedia('(display-mode: fullscreen), (display-mode: standalone)').matches) return;
    if (HEADSET.test(navigator.userAgent)) return;
    try { if (sessionStorage.getItem(OFF_KEY)) return; } catch { /* storage blocked */ }

    // A headset browser not caught by name: one that does VR but isn't a phone.
    let headset = false;
    navigator.xr?.isSessionSupported?.('immersive-vr')
        .then((ok) => { headset = ok && !/Android|iPhone|iPad/i.test(navigator.userAgent); })
        .catch(() => {});

    let wasFull = false;
    const stop = () => {
        for (const type of ['pointerup', 'click']) document.removeEventListener(type, go, true);
    };
    const go = (e) => {
        if (headset) { stop(); return; }
        if (current()) return;
        if (e.target?.closest?.('a, button, input, select, textarea, label')) return;
        try {
            const p = request.call(root, { navigationUI: 'hide' });
            if (p?.catch) p.catch(() => {});
        } catch { /* refused: try again on the next tap */ }
    };
    for (const type of ['pointerup', 'click']) document.addEventListener(type, go, true);

    const changed = () => {
        if (current()) { wasFull = true; return; }
        if (wasFull) {
            // They left full screen themselves: don't keep pulling them back.
            try { sessionStorage.setItem(OFF_KEY, '1'); } catch { /* storage blocked */ }
            stop();
        }
    };
    document.addEventListener('fullscreenchange', changed);
    document.addEventListener('webkitfullscreenchange', changed);
}
