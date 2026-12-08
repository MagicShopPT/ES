const variantSelect = document.querySelector(".product-order #variante_id");

if (variantSelect) {
    const quantity = document.querySelector("#quantidade");
    const stockFeedback = document.querySelector("#variante-stock");
    const initialMax = quantity.max;
    const initialMessage = stockFeedback.textContent;

    function showSelectedStock() {
        const option = variantSelect.selectedOptions[0];
        const available = Number(option.dataset.stock);
        const selected = !option.disabled && available > 0;
        quantity.max = selected ? Math.min(available, Number(quantity.dataset.maxQuantity)) : initialMax;
        stockFeedback.textContent = selected
            ? `${available} ${available === 1 ? "unidade em stock" : "unidades em stock"}.`
            : initialMessage;
        stockFeedback.classList.toggle("has-stock", selected);
    }

    variantSelect.addEventListener("change", showSelectedStock);
    showSelectedStock();
}
