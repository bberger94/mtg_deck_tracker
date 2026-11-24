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
