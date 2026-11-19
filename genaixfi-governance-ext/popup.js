document.addEventListener('DOMContentLoaded', async () => {
  const urlInput = document.getElementById('mcpUrl');
  const tokenInput = document.getElementById('mcpToken');
  const cadenceInput = document.getElementById('cadence');
  const outputBox = document.getElementById('output');
  const runBtn = document.getElementById('runAuditBtn');

  const saved = await chrome.storage.local.get(['mcpUrl', 'mcpToken', 'cadence', 'lastAudit', 'lastSlaGate']);
  if (saved.mcpUrl) urlInput.value = saved.mcpUrl;
  if (saved.mcpToken) tokenInput.value = saved.mcpToken;
  if (saved.cadence) cadenceInput.value = saved.cadence;

  if (saved.lastAudit || saved.lastSlaGate) {
    outputBox.textContent = formatCombinedSummary(saved.lastAudit, saved.lastSlaGate);
  }

  runBtn.addEventListener('click', async () => {
    const mcpUrl = urlInput.value.trim();
    const mcpToken = tokenInput.value.trim();
    const cadence = cadenceInput.value;

    if (!mcpUrl) {
      outputBox.textContent = 'Please enter your Cloud Run /mcp URL.';
      return;
    }

    await chrome.storage.local.set({ mcpUrl, mcpToken, cadence });
    outputBox.textContent = 'Running MCP Governance + Zero-Day Cox SLA Gate...';

    const headers = {
      'Content-Type': 'application/json',
      ...(mcpToken ? { 'Authorization': `Bearer ${mcpToken}` } : {})
    };

    try {
      const [auditRes, slaRes] = await Promise.all([
        fetch(mcpUrl, {
          method: 'POST',
          headers,
          body: JSON.stringify({
            jsonrpc: '2.0',
            id: Date.now(),
            method: 'tools/call',
            params: { name: 'genaixfi_run_cadence_audit', arguments: { cadence, org: 'Genaixfi' } }
          })
        }).then(r => r.json()),
        fetch(mcpUrl, {
          method: 'POST',
          headers,
          body: JSON.stringify({
            jsonrpc: '2.0',
            id: Date.now() + 1,
            method: 'tools/call',
            params: { name: 'zero_day_sla_gate_check', arguments: { repo_name: 'GEnXai', mitigation_signed: false } }
          })
        }).then(r => r.json())
      ]);

      const audit = JSON.parse(auditRes?.result?.content?.[0]?.text || '{}');
      const slaGate = JSON.parse(slaRes?.result?.content?.[0]?.text || '{}');

      await chrome.storage.local.set({ lastAudit: audit, lastSlaGate: slaGate });
      outputBox.textContent = formatCombinedSummary(audit, slaGate);

      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (tab?.id) {
        chrome.tabs.sendMessage(tab.id, { type: 'GENAIXFI_AUDIT_UPDATE', audit, slaGate }).catch(() => {});
      }
    } catch (err) {
      outputBox.textContent = `Error: ${err.message}`;
    }
  });
});

function formatCombinedSummary(audit, slaGate) {
  const bd = audit?.developer_benefit?.benefit_score_Bd ?? 'N/A';
  const ratio = ((audit?.delta_system?.compliance_ratio ?? 0) * 100).toFixed(0);
  const hash = (audit?.registry_block_hash || '').slice(0, 12);
  const gate = slaGate?.gate_status || 'UNCHECKED';
  const critCount = slaGate?.critical_delay_count ?? 0;
  const topCve = slaGate?.critical_cves?.[0];

  return [
    `Org: ${audit?.org || 'Genaixfi'} | Benefit (Bd): ${bd}`,
    `Branch protection: ${ratio}% compliant`,
    `Zero-Day PR Gate: ${gate} (${critCount} critical <0.60)`,
    topCve ? `Top Delay Risk: ${topCve.cve_id} (speed=${topCve.expected_patch_speed_factor}, ~${topCve.predicted_patch_days}d)` : 'No critical SLA delay risks.',
    `Sealed block: ${hash}...`
  ].join('\n');
}
