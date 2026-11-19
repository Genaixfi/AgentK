(function() {
    console.log('--- MISSION ACTIVE ---');
    // Locate the account picker trigger which is the anchor for identity alignment
    const picker = document.querySelector('button.account-picker-trigger');
    if (picker) {
        // Visual indicator that the mission target is identified
        picker.style.border = '5px solid #00ff00';
        // Trigger the picker to allow for switching to the correct administrative account
        picker.click();
        console.log('✔ Identity Anchor Triggered');
    } else {
        console.log('✘ Identity Anchor not found. Check if the selector matches the current UI state.');
    }
})();
