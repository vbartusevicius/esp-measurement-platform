const API_BASE = 'api/v1';

async function apiGet(path) {
    const response = await fetch(API_BASE + path, { cache: 'no-store' });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
}

async function apiPost(path, body) {
    const options = { method: 'POST' };
    if (body !== undefined) {
        options.headers = { 'Content-Type': 'application/json' };
        options.body = JSON.stringify(body);
    }
    const response = await fetch(API_BASE + path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || `HTTP ${response.status}`);
    return data;
}

function askSheet(opts) {
    return new Promise((resolve) => {
        const bg = document.getElementById('confirm-sheet');
        const title = document.getElementById('sheet-title');
        const body = document.getElementById('sheet-body');
        const input = document.getElementById('sheet-input');
        const ok = document.getElementById('sheet-ok');
        const cancel = document.getElementById('sheet-cancel');

        title.textContent = opts.title || 'Confirm';
        body.textContent = opts.body || '';
        ok.textContent = opts.okLabel || 'Confirm';
        ok.className = `btn ${opts.danger ? 'danger' : 'primary'}`;
        input.hidden = !opts.requireText;
        input.value = '';
        input.placeholder = opts.requireText ? `Type ${opts.requireText} to confirm` : '';
        ok.disabled = !!opts.requireText;

        const onInput = () => { ok.disabled = input.value.trim() !== opts.requireText; };
        const close = (result) => {
            bg.hidden = true;
            input.removeEventListener('input', onInput);
            ok.onclick = null;
            cancel.onclick = null;
            bg.onclick = null;
            document.removeEventListener('keydown', onKey);
            resolve(result);
        };
        const onKey = (e) => {
            if (e.key === 'Escape') close(false);
            else if (e.key === 'Enter' && !ok.disabled) close(true);
        };
        input.addEventListener('input', onInput);
        ok.onclick = () => close(true);
        cancel.onclick = () => close(false);
        bg.onclick = (e) => { if (e.target === bg) close(false); };
        document.addEventListener('keydown', onKey);
        bg.hidden = false;
        (opts.requireText ? input : ok).focus();
    });
}

async function uploadBinary() {
    const fileInput = document.getElementById('upload-file');
    const status = document.getElementById('upload-status');
    const progress = document.getElementById('upload-progress');

    if (!fileInput.files.length) {
        status.textContent = 'Choose a .bin file first.';
        return;
    }
    const ok = await askSheet({
        title: 'Install firmware?',
        body: `Install ${fileInput.files[0].name}? The device restarts afterwards while keeping settings.`,
        okLabel: 'Install',
    });
    if (!ok) return;

    const form = new FormData();
    form.append('update', fileInput.files[0], fileInput.files[0].name);

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/upload`);
    progress.hidden = false;
    progress.value = 0;
    xhr.upload.onprogress = (event) => {
        if (!event.lengthComputable) return;
        progress.value = Math.round((event.loaded / event.total) * 100);
        status.textContent = `Uploading… ${progress.value}%`;
    };
    xhr.onload = () => {
        progress.hidden = true;
        let reason = '';
        try { reason = JSON.parse(xhr.responseText).message || ''; } catch (e) {}
        status.textContent = xhr.status === 200
            ? 'Installed. Device is restarting and reconnects automatically.'
            : `Upload failed: ${reason || `HTTP ${xhr.status}`}.`;
    };
    xhr.onerror = () => {
        progress.hidden = true;
        status.textContent = 'Upload failed: connection lost.';
    };
    status.textContent = 'Uploading…';
    xhr.send(form);
}

async function restartDevice() {
    const ok = await askSheet({
        title: 'Restart device?',
        body: 'The node will reboot and reconnect automatically in a few seconds.',
        okLabel: 'Restart',
    });
    if (!ok) return;
    try {
        await apiPost('/restart');
        showToast('Restarting… reconnecting automatically.');
    } catch (error) {
        showToast(`Restart failed: ${error.message}`);
    }
}

async function resetDevice() {
    const ok = await askSheet({
        title: 'Factory reset?',
        body: 'Erases WiFi, MQTT and all sensor settings. The device will reopen its setup access point.',
        okLabel: 'Erase & Reset',
        requireText: 'RESET',
        danger: true,
    });
    if (!ok) return;
    try {
        await apiPost('/reset');
        showToast('Resetting. Join the device setup WiFi to configure it again.');
    } catch (error) {
        showToast(`Reset failed: ${error.message}`);
    }
}
