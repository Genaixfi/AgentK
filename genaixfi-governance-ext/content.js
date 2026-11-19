(async function injectGenaixfiBanner() {
  const BANNER_ID = 'genaixfi-governance-banner';

  function enforcePrMergeLock(slaGate) {
    const blocked = slaGate?.gate_status === 'BLOCKED_CRITICAL_SLA_RISK';
    const mergeButtons = document.querySelectorAll(
      'button.merge-box-button, button[data-details-container=".js-merge-pr"], button.hx_create-pr-button'
    );
    mergeButtons.forEach((btn) => {
      if (blocked) {
        btn.disabled = true;
        btn.style.opacity = '0.45';
        btn.style.cursor = 'not-allowed';
        btn.title = 'Blocked by Genaixfi Zero-Day Cox SLA Gate (expected_patch_speed_factor < 0.60). Sign temporary mitigation first.';
      } else {
        btn.disabled = false;
        btn.style.opacity = '1';
        btn.style.cursor = 'pointer';
      }
    });
  }

  function renderBanner(audit, slaGate) {
    let banner = document.getElementById(BANNER_ID);
    if (!banner) {
      banner = document.createElement('div');
      banner.id = BANNER_ID;
      banner.style.cssText = [
        'background:#161b22',
        'color:#e6edf3',
        'border-bottom:1px solid #30363d',
        'padding:8px 16px',
        'font-family:system-ui,sans-serif',
        'font-size:12px',
        'display:flex',
        'justify-content:space-between',
        'align-items:center',
        'z-index:9999'
      ].join(';');
      document.body.prepend(banner);
    }

    if (!audit && !slaGate) {
      banner.innerHTML = 'Genaixfi governance (quantumai): Click the extension icon to run a live Cloud Run MCP & Zero-Day SLA check.';
      return;
    }

    const bd = audit?.developer_benefit?.benefit_score_Bd ?? 'N/A';
    const ratio = ((audit?.delta_system?.compliance_ratio ?? 0) * 100).toFixed(0);
    const blocked = slaGate?.gate_status === 'BLOCKED_CRITICAL_SLA_RISK';
    const gateText = blocked ? `PR MERGE BLOCKED (${slaGate?.critical_delay_count || 1} Zero-Day speed < 0.60)` : 'ALLOW_MERGE';

    banner.innerHTML = `Genaixfi MCP | Bd: ${bd} | Branches: ${ratio}% | SLA Gate: ${gateText} | Block: ${(audit?.registry_block_hash || '').slice(0, 12)}`;
    enforcePrMergeLock(slaGate);
  }

  const { lastAudit, lastSlaGate } = await chrome.storage.local.get(['lastAudit', 'lastSlaGate']);
  renderBanner(lastAudit, lastSlaGate);

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type === 'GENAIXFI_AUDIT_UPDATE') {
      renderBanner(msg.audit, msg.slaGate);
    }
  });
})();
