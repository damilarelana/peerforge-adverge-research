// gui/frontend/calibration-badge.js — v9.8 PART 290
function initCalibrationBadge() {
    const el = document.getElementById('pf-calibration-badge');
    if (!el) return;
    function render(data) {
        el.textContent = `Benchmark: ${data.stale_count || 0} stale, ${data.noise_count || 0} noise`;
        el.style.color = (data.stale_count > 0) ? 'var(--pf-warn, #f5b53d)' : 'var(--pf-ok, #34d399)';
    }
    window.addEventListener('calibration_update', (e) => render(e.detail));
    fetch('/api/v3/calibration/report').then(r => r.json()).then(render).catch(() => {});
}
document.addEventListener('DOMContentLoaded', initCalibrationBadge);
