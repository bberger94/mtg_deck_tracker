function previewCard(event) {
    const card = event.target.closest('.card-row');
    const preview = document.getElementById('fixed-preview-img');
    const image = card && card.getAttribute('data-image');
    if (preview && image) {
        preview.src = image;
        preview.style.display = 'block';
    }
}
document.addEventListener('mouseover', previewCard);
document.addEventListener('focusin', previewCard);

// A background click can move the browser's sequential focus starting point.
// Explicitly enter search from the page, without changing control/dialog tab order.
function focusSearchFromPage(event) {
    if (event.key !== 'Tab' || event.shiftKey || event.ctrlKey || event.metaKey ||
        event.altKey || event.isComposing || event.defaultPrevented) return;
    if (document.querySelector('.modal.show, [aria-modal="true"]')) return;
    const active = document.activeElement;
    const control = 'input, textarea, select, button, a[href], summary, [tabindex], [contenteditable]:not([contenteditable="false"]), [role="combobox"]';
    if (active && active !== document.body && active !== document.documentElement && active.closest(control)) return;
    const editorSearch = document.getElementById('add-card-input');
    const search = editorSearch && editorSearch.getClientRects().length ? editorSearch : document.getElementById('library-filter');
    if (!search || search.disabled || !search.getClientRects().length) return;
    event.preventDefault();
    search.focus();
}
document.addEventListener('keydown', focusSearchFromPage, true);

// Submit the same button action from single-line fields. Lists keep Enter for
// native selection; defer the click so the selected value reaches React first.
const enterActions = {
    'commit-msg-input': 'commit-btn',
    'add-card-input': 'add-card-btn',
    'new-branch-input': 'create-branch-btn',
    'set-cmdr-input': 'submit-cmdr-btn',
    'new-deck-name-input': 'create-deck-submit-btn',
    'new-deck-commander-input': 'create-deck-submit-btn',
    'bulk-add-textarea': 'bulk-add-submit-btn',
};
document.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.isComposing || event.repeat || event.shiftKey) return;
    const action = enterActions[event.target.id];
    if (!action) return;
    if (event.target.tagName === 'TEXTAREA' && !event.ctrlKey && !event.metaKey) return;
    if (!event.target.hasAttribute('list')) event.preventDefault();
    setTimeout(() => {
        const button = document.getElementById(action);
        if (button && !button.disabled) button.click();
    }, 0);
});

// Keep dialogs clear of the shared status bar, including wrapped messages.
if (typeof ResizeObserver !== 'undefined' && typeof MutationObserver !== 'undefined') {
    function trackStatusHeight() {
        const status = document.getElementById('status-container');
        if (!status) return false;
        const update = () => document.documentElement.style.setProperty(
            '--status-height', `${status.hidden ? 0 : status.getBoundingClientRect().height}px`
        );
        new ResizeObserver(update).observe(status);
        new MutationObserver(update).observe(status, {attributes: true, attributeFilter: ['hidden']});
        update();
        return true;
    }
    if (!trackStatusHeight()) {
        const mounted = new MutationObserver(() => {
            if (trackStatusHeight()) mounted.disconnect();
        });
        mounted.observe(document.documentElement, {childList: true, subtree: true});
    }
}
